"""Service layer: cached simulation runs and JSON-ready analytics for the web API/UI."""
import threading
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass, replace
from statistics import mean
from audit import independent_post_trade_audit
from auditchain import build_chain, verify_chain
from compliance import ComplianceAgent
from fuzz import run_fuzz
from market import DEFAULT_ASSETS
from metrics import daily_returns, drawdown_series, portfolio_metrics, twr_series
from models import AuditEvent, Holding, Order, Portfolio
from profiles import apply_overrides, generate_profiles
from simulation import SimulationResult, run_simulation
from strategies import run_strategy_benchmarks
from stress import run_stress

ASSET_MAP = {a.asset_id: a for a in DEFAULT_ASSETS}
SCENARIOS = ("baseline", "equity_crash", "interest_rate_shock", "credit_downgrade", "liquidity_crisis", "sudden_withdrawal")
RISKS = ("conservative", "balanced", "growth")


class ParamError(ValueError):
    pass


@dataclass(frozen=True)
class RunParams:
    days: int = 504
    seed: int = 7
    clients: int = 50
    scenario: str = "baseline"
    cost_bps: float | None = None
    min_cash: float | None = None
    equity_cap: float | None = None

    @staticmethod
    def from_query(q: dict) -> "RunParams":
        def num(name, cast, lo, hi, default):
            raw = q.get(name, "")
            if raw in ("", None):
                return default
            try:
                value = cast(raw)
            except (TypeError, ValueError):
                raise ParamError(f"{name} must be a number")
            if not lo <= value <= hi:
                raise ParamError(f"{name} must be between {lo} and {hi}")
            return value
        scenario = q.get("scenario") or "baseline"
        if scenario not in SCENARIOS:
            raise ParamError(f"scenario must be one of {', '.join(SCENARIOS)}")
        return RunParams(num("days", int, 30, 1008, 504), num("seed", int, 0, 2**31 - 1, 7), num("clients", int, 1, 250, 50), scenario,
                         num("cost_bps", float, 0.0, 100.0, None), num("min_cash", float, 0.0, 0.5, None), num("equity_cap", float, 0.0, 1.0, None))


@dataclass
class Bundle:
    params: RunParams
    result: SimulationResult
    metrics: dict
    post_trade: object
    chain: list
    per_client: dict


class SimulationService:
    """Thread-safe LRU cache of simulation runs. One compute at a time keeps the box predictable."""

    def __init__(self, capacity: int = 12):
        self._cache: OrderedDict[RunParams, Bundle] = OrderedDict()
        self._lock = threading.Lock()
        self._capacity = capacity

    # ------------------------------------------------------------------ core
    def bundle(self, params: RunParams) -> Bundle:
        with self._lock:
            if params in self._cache:
                self._cache.move_to_end(params)
                return self._cache[params]
            profiles = generate_profiles(params.clients, params.seed)
            if (params.cost_bps, params.min_cash, params.equity_cap) != (None, None, None):
                profiles = apply_overrides(profiles, params.cost_bps, params.min_cash, params.equity_cap)
            result = run_simulation(params.days, params.seed, params.clients, params.scenario, profiles)
            metrics = {cid: portfolio_metrics(p, params.days) for cid, p in result.portfolios.items()}
            per_client: dict[str, dict] = {cid: {"fills": 0, "rejections": 0, "warnings": 0} for cid in result.portfolios}
            for e in result.audits:
                row = per_client.get(e.client_id)
                if row is not None:
                    key = {"filled": "fills", "rejected": "rejections", "risk_warning": "warnings"}.get(e.event_type)
                    if key:
                        row[key] += 1
            bundle = Bundle(params, result, metrics, independent_post_trade_audit(result), build_chain(result.audits), per_client)
            self._cache[params] = bundle
            while len(self._cache) > self._capacity:
                self._cache.popitem(last=False)
            return bundle

    # -------------------------------------------------------------- overview
    def overview(self, params: RunParams) -> dict:
        b = self.bundle(params)
        r, m = b.result, b.metrics
        vals = list(m.values())
        start = sum(p.starting_capital for p in r.profiles.values())
        final = sum(x["final_nav"] for x in vals)
        groups = []
        for risk in RISKS:
            ids = [cid for cid, p in r.profiles.items() if p.risk_tolerance == risk]
            if ids:
                g = [m[c] for c in ids]
                groups.append({"risk": risk, "accounts": len(ids), "avg_return": mean(x["return"] for x in g), "avg_sharpe": mean(x["sharpe"] for x in g),
                               "avg_volatility": mean(x["volatility"] for x in g), "avg_drawdown": mean(x["max_drawdown"] for x in g), "avg_nav": mean(x["final_nav"] for x in g)})
        series = {risk: _avg_series([twr_series(r.portfolios[c]) for c, p in r.profiles.items() if p.risk_tolerance == risk]) for risk in RISKS}
        series["all"] = _avg_series([twr_series(p) for p in r.portfolios.values()])
        series["benchmark"] = self._benchmark(r)
        accounts = []
        for cid, prof in r.profiles.items():
            x, c = m[cid], b.per_client[cid]
            accounts.append({"client_id": cid, "risk": prof.risk_tolerance, "objective": prof.objective, "start": prof.starting_capital, "final_nav": x["final_nav"], "return": x["return"],
                             "sharpe": x["sharpe"], "volatility": x["volatility"], "drawdown": x["max_drawdown"], "cvar": x["cvar_95_loss"], "fees": r.portfolios[cid].total_fees, **c})
        return {
            "params": asdict(params),
            "headline": {"accounts": len(r.portfolios), "days": r.days, "fills": r.fills, "rejections": r.rejections, "warnings": r.warning_events,
                         "post_trade_breaches": b.post_trade.breach_count, "ledger_matches": b.post_trade.ledger_matches, "runtime_seconds": r.runtime_seconds,
                         "start_nav": start, "final_nav": final, "avg_return": mean(x["return"] for x in vals), "avg_annualized": mean(x["annualized_return"] for x in vals),
                         "avg_volatility": mean(x["volatility"] for x in vals), "avg_sharpe": mean(x["sharpe"] for x in vals), "avg_cvar": mean(x["cvar_95_loss"] for x in vals),
                         "avg_drawdown": mean(x["max_drawdown"] for x in vals), "fees": sum(p.total_fees for p in r.portfolios.values()), "events": len(r.audits),
                         "chain_head": b.chain[-1] if b.chain else ""},
            "profiles": groups, "rejection_reasons": r.rejection_reason_counts, "series": series, "regimes": _regimes(r), "accounts": accounts,
        }

    @staticmethod
    def _benchmark(r: SimulationResult) -> list[float]:
        """Equal-weight, daily-rebalanced index over all 12 instruments (policy-blind passive baseline)."""
        level, out = 100.0, []
        for day in range(r.days):
            snap = r.snapshots[day]
            level *= 1.0 + mean(snap.returns.values())
            out.append(level)
        return out

    # --------------------------------------------------------------- account
    def account(self, params: RunParams, client_id: str) -> dict:
        b = self.bundle(params)
        r = b.result
        if client_id not in r.portfolios:
            raise KeyError(client_id)
        prof, port, prices = r.profiles[client_id], r.portfolios[client_id], r.prices
        nav = port.value(prices)
        rets = daily_returns(port)
        allocation = _allocation(port, prices)
        pol = prof.policy
        classes = allocation["classes"]
        issuers: dict[str, float] = {}
        for h in allocation["holdings"]:
            issuers[ASSET_MAP[h["asset_id"]].issuer] = issuers.get(ASSET_MAP[h["asset_id"]].issuer, 0.0) + h["weight"]
        top = max((h["weight"] for h in allocation["holdings"]), default=0.0)
        limits = [
            {"name": "Equity exposure", "used": classes.get("EQUITY", 0.0), "limit": pol.max_equity_weight, "kind": "max"},
            {"name": "Largest single asset", "used": top, "limit": pol.max_single_asset_weight, "kind": "max"},
            {"name": "Largest issuer", "used": max(issuers.values(), default=0.0), "limit": pol.max_issuer_weight, "kind": "max"},
            {"name": "Cash reserve", "used": allocation["cash_weight"], "limit": pol.min_cash_weight, "kind": "min"},
        ]
        orders = [{"order_id": o.order_id, "day": o.day, "asset_id": o.asset_id, "side": "BUY" if o.quantity > 0 else "SELL", "quantity": abs(o.quantity), "price": o.price, "notional": abs(o.quantity * o.price)}
                  for o in r.executed_orders if o.client_id == client_id]
        events = [_event(i, e) for i, e in enumerate(r.audits) if e.client_id == client_id and e.event_type != "filled"][-40:]
        return {"client_id": client_id, "profile": {"objective": prof.objective, "risk": prof.risk_tolerance, "capital": prof.starting_capital, "horizon_days": prof.horizon_days},
                "policy": asdict(pol), "metrics": b.metrics[client_id], "nav": port.nav_history, "growth": twr_series(port), "drawdown": drawdown_series(port.nav_history),
                "benchmark": self._benchmark(r), "allocation": allocation, "limits": limits, "var": _var(rets), "nav_now": nav, "orders": orders[-60:], "order_count": len(orders), "events": events,
                "fees": port.total_fees, "turnover": port.total_turnover}

    # ----------------------------------------------------------------- audit
    def audit(self, params: RunParams, client: str = "", event_type: str = "", code: str = "", offset: int = 0, limit: int = 100) -> dict:
        b = self.bundle(params)
        rows = [(i, e) for i, e in enumerate(b.result.audits)
                if (not client or e.client_id == client) and (not event_type or e.event_type == event_type) and (not code or e.reason_code == code)]
        counts: dict[str, int] = {}
        for _, e in rows:
            counts[e.event_type] = counts.get(e.event_type, 0) + 1
        limit = max(1, min(500, limit))
        page = rows[max(0, offset): max(0, offset) + limit]
        return {"total": len(rows), "counts": counts, "offset": offset, "limit": limit, "events": [_event(i, e, b.chain[i]) for i, e in page]}

    def verify(self, params: RunParams, tamper: int | None = None) -> dict:
        b = self.bundle(params)
        events = list(b.result.audits)
        tampered = None
        if tamper is not None and 0 <= tamper < len(events):
            e = events[tamper]
            events[tamper] = AuditEvent(e.day, e.client_id, e.event_type, e.message + " [edited]", e.order_id, e.reason_code)
            tampered = tamper
        ok, bad = verify_chain(events, b.chain)
        return {"ok": ok, "first_broken_index": bad, "events": len(events), "head": b.chain[-1] if b.chain else "", "tampered_index": tampered}

    # --------------------------------------------------------------- what-if
    def whatif(self, params: RunParams, body: dict) -> dict:
        """Dry-run an order against an account's final state. Never mutates anything."""
        b = self.bundle(params)
        r = b.result
        cid = str(body.get("client_id", ""))
        if cid not in r.portfolios:
            raise ParamError("unknown client_id")
        asset_id = str(body.get("asset_id", ""))
        if asset_id not in ASSET_MAP:
            raise ParamError("unknown asset_id")
        side = body.get("side", "buy")
        if side not in ("buy", "sell"):
            raise ParamError("side must be buy or sell")
        try:
            notional = float(body.get("notional", 0))
        except (TypeError, ValueError):
            raise ParamError("notional must be a number")
        if not 0 < notional <= 1e9:
            raise ParamError("notional must be positive")
        prof = r.profiles[cid]
        overrides = body.get("overrides") or {}
        allowed = {"max_equity_weight": float, "min_cash_weight": float, "max_single_asset_weight": float, "max_issuer_weight": float,
                   "max_order_notional_weight": float, "transaction_cost_bps": float, "allow_short_selling": bool, "allow_leverage": bool}
        changes = {}
        for key, value in overrides.items():
            if key not in allowed:
                raise ParamError(f"cannot override {key}")
            try:
                changes[key] = allowed[key](value)
            except (TypeError, ValueError):
                raise ParamError(f"bad value for {key}")
        restricted = body.get("restrict_asset")
        if restricted:
            changes["restricted_assets"] = tuple(prof.policy.restricted_assets) + (str(restricted),)
        if changes:
            prof = replace(prof, policy=replace(prof.policy, **changes))
        prices = r.prices
        price = prices[asset_id]
        qty = (1 if side == "buy" else -1) * notional / price
        order = Order("whatif-1", cid, asset_id, qty, price, r.days, "what-if")
        port = r.portfolios[cid]
        verdict = ComplianceAgent().validate(prof, port, order, prices, ASSET_MAP)
        fee = notional * prof.policy.transaction_cost_bps / 10_000.0
        cash_after = port.cash - qty * price - fee
        values = {aid: h.quantity * prices[aid] for aid, h in port.holdings.items()}
        values[asset_id] = values.get(asset_id, 0.0) + qty * price
        nav_after = cash_after + sum(max(0.0, v) for v in values.values())
        equity_after = sum(v for aid, v in values.items() if ASSET_MAP[aid].asset_class == "EQUITY" and v > 0)
        return {"approved": verdict.approved, "reasons": list(verdict.reasons), "codes": list(verdict.reason_codes),
                "order": {"client_id": cid, "asset_id": asset_id, "side": side.upper(), "quantity": abs(qty), "price": price, "notional": notional, "fee": fee},
                "before": {"nav": port.value(prices), "cash_weight": port.cash / port.value(prices), "equity_weight": _equity_weight(port, prices)},
                "after": {"nav": nav_after, "cash_weight": cash_after / nav_after if nav_after > 0 else 0.0, "equity_weight": equity_after / nav_after if nav_after > 0 else 0.0,
                          "asset_weight": max(0.0, values.get(asset_id, 0.0)) / nav_after if nav_after > 0 else 0.0},
                "limits": {"max_equity_weight": prof.policy.max_equity_weight, "min_cash_weight": prof.policy.min_cash_weight, "max_single_asset_weight": prof.policy.max_single_asset_weight,
                           "max_order_notional_weight": prof.policy.max_order_notional_weight}}

    # ----------------------------------------------------------------- misc
    def scenarios(self, params: RunParams) -> dict:
        rows = []
        for sc in SCENARIOS:
            b = self.bundle(replace(params, scenario=sc))
            vals = list(b.metrics.values())
            rows.append({"scenario": sc, "avg_return": mean(x["return"] for x in vals), "avg_drawdown": mean(x["max_drawdown"] for x in vals), "worst_drawdown": min(x["max_drawdown"] for x in vals),
                         "avg_sharpe": mean(x["sharpe"] for x in vals), "fills": b.result.fills, "rejections": b.result.rejections, "breaches": b.post_trade.breach_count,
                         "ledger_matches": b.post_trade.ledger_matches, "nav_growth": _avg_series([twr_series(p) for p in b.result.portfolios.values()])})
        return {"scenarios": rows}

    def stress(self, params: RunParams) -> dict:
        r = self.bundle(params).result
        return run_stress(r.profiles, r.portfolios, r.prices)

    def strategies(self, params: RunParams) -> dict:
        out = []
        for name, res in run_strategy_benchmarks(params.days, params.seed, params.clients).items():
            vals = [portfolio_metrics(p, res.days) for p in res.portfolios.values()]
            out.append({"strategy": name, "avg_return": mean(x["return"] for x in vals), "avg_sharpe": mean(x["sharpe"] for x in vals), "avg_drawdown": mean(x["max_drawdown"] for x in vals),
                        "turnover": mean(x["turnover"] for x in vals), "fees": sum(p.total_fees for p in res.portfolios.values()), "fills": res.fills,
                        "growth": _avg_series([twr_series(p) for p in res.portfolios.values()])})
        return {"strategies": out}

    def fuzz(self, trials: int, seed: int) -> dict:
        if not 100 <= trials <= 50_000:
            raise ParamError("trials must be between 100 and 50000")
        return run_fuzz(trials, seed)


# ------------------------------------------------------------------ helpers
def _avg_series(series: list[list[float]]) -> list[float]:
    series = [s for s in series if s]
    return [sum(col) / len(col) for col in zip(*series)] if series else []


def _regimes(r: SimulationResult) -> list[dict]:
    out: list[dict] = []
    for day in range(r.days):
        regime = r.snapshots[day].regime
        if regime in ("normal", "baseline"):
            continue
        if out and out[-1]["regime"] == regime and out[-1]["end"] == day - 1:
            out[-1]["end"] = day
        else:
            out.append({"regime": regime, "start": day, "end": day})
    return out


def _equity_weight(port: Portfolio, prices: dict[str, float]) -> float:
    nav = port.value(prices)
    return sum(h.quantity * prices[a] for a, h in port.holdings.items() if ASSET_MAP[a].asset_class == "EQUITY") / nav if nav else 0.0


def _allocation(port: Portfolio, prices: dict[str, float]) -> dict:
    nav = port.value(prices)
    holdings, classes = [], {}
    for aid, h in sorted(port.holdings.items()):
        value = h.quantity * prices[aid]
        if value <= 1e-9:
            continue
        a = ASSET_MAP[aid]
        holdings.append({"asset_id": aid, "name": a.name, "asset_class": a.asset_class, "issuer": a.issuer, "quantity": h.quantity, "price": prices[aid], "value": value, "weight": value / nav,
                         "avg_cost": h.average_cost, "unrealized": (prices[aid] - h.average_cost) * h.quantity, "liquidity": a.liquidity})
        classes[a.asset_class] = classes.get(a.asset_class, 0.0) + value / nav
    classes["CASH"] = port.cash / nav
    weights = [h["weight"] for h in holdings]
    invested = sum(weights)
    hhi = sum((w / invested) ** 2 for w in weights) if invested else 0.0
    return {"holdings": sorted(holdings, key=lambda h: -h["value"]), "classes": classes, "cash": port.cash, "cash_weight": port.cash / nav, "hhi": hhi, "effective_positions": 1 / hhi if hhi else 0.0}


def _var(returns: list[float]) -> dict:
    if len(returns) < 20:
        return {}
    s = sorted(returns)
    n = len(s)
    mu = sum(s) / n
    sd = (sum((x - mu) ** 2 for x in s) / (n - 1)) ** 0.5
    def hist(level):
        k = max(1, int(n * (1 - level)))
        return -s[k - 1], -sum(s[:k]) / k
    v95, c95 = hist(0.95)
    v99, c99 = hist(0.99)
    return {"hist_var_95": v95, "hist_cvar_95": c95, "hist_var_99": v99, "hist_cvar_99": c99, "param_var_95": 1.645 * sd - mu, "param_var_99": 2.326 * sd - mu, "daily_vol": sd, "worst_day": -s[0], "best_day": s[-1]}


def _event(index: int, e: AuditEvent, digest: str = "") -> dict:
    return {"index": index, "day": e.day, "client_id": e.client_id, "type": e.event_type, "message": e.message, "order_id": e.order_id, "code": e.reason_code, "hash": digest[:16]}
