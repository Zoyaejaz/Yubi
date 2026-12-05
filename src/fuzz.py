"""Adversarial compliance fuzzer (differential + invariant testing).

Random accounts and hostile random orders (oversized, short, stale-priced, wrong-client, zero,
restricted, duplicate) are pushed through the real ExecutionAgent. We then check, against the
independent oracle in ``invariants.py``:

  INV-01  no order fills without passing compliance (every fill is clean under the oracle)
  INV-03  cash never negative after any fill
  INV-04  holdings never negative after any fill
  INV-09  replaying a filled order id never fills twice
  INV-10  a rejected order leaves cash and holdings bit-for-bit unchanged
"""
import copy
import random
import time
from execution import ExecutionAgent
from invariants import order_violations
from market import DEFAULT_ASSETS
from models import Holding, Order, Portfolio
from profiles import generate_profiles

INVARIANTS = (
    ("INV-01", "No execution without approval (fills are policy-clean)"),
    ("INV-03", "No negative cash after any fill"),
    ("INV-04", "No negative holdings after any fill"),
    ("INV-09", "Duplicate order ids never fill twice"),
    ("INV-10", "Rejected orders leave account state unchanged"),
)


def _snapshot(portfolio: Portfolio):
    return portfolio.cash, {k: (h.quantity, h.average_cost) for k, h in portfolio.holdings.items()}


def run_fuzz(trials: int = 5000, seed: int = 1, compliance=None) -> dict:
    started = time.perf_counter()
    rng = random.Random(seed)
    assets = list(DEFAULT_ASSETS)
    asset_map = {a.asset_id: a for a in assets}
    profiles = generate_profiles(30, seed)
    executor = ExecutionAgent(assets, compliance)
    checked = {code: 0 for code, _ in INVARIANTS}
    broken = {code: 0 for code, _ in INVARIANTS}
    samples: list[str] = []
    reasons: dict[str, int] = {}
    fills = rejects = 0

    def flag(code: str, text: str) -> None:
        broken[code] += 1
        if len(samples) < 8:
            samples.append(f"{code}: {text}")

    for t in range(trials):
        profile = rng.choice(profiles)
        prices = {a.asset_id: round(rng.uniform(60, 140), 4) for a in assets}
        nav = profile.starting_capital * rng.uniform(0.3, 1.5)
        cash_frac = rng.choice((rng.uniform(0.0, 0.05), rng.uniform(0.05, 0.6), rng.uniform(0.2, 0.9)))
        portfolio = Portfolio(profile.client_id, nav * cash_frac)
        invested = nav * (1 - cash_frac)
        picks = rng.sample(assets, rng.randint(0, 5))
        cuts = [rng.random() for _ in picks]
        for asset, c in zip(picks, cuts):
            value = invested * c / sum(cuts)
            portfolio.holdings[asset.asset_id] = Holding(value / prices[asset.asset_id], prices[asset.asset_id])
        target = rng.choice(assets)
        if picks and rng.random() < 0.35:
            target = rng.choice(picks)
        notional = min(0.6, rng.expovariate(1 / 0.05)) * nav
        price = prices[target.asset_id]
        qty = rng.choice((-1, 1)) * notional / price
        quote = price
        roll = rng.random()
        if roll < 0.08:
            quote = price * rng.uniform(0.9, 1.1)        # stale / manipulated price
        elif roll < 0.11:
            qty = 0.0
        client = profile.client_id if rng.random() > 0.03 else "CLIENT_999"
        order = Order(f"fz-{seed}-{t}", client, target.asset_id, qty, quote, t, "fuzz")

        before = _snapshot(portfolio)
        violations = order_violations(profile, portfolio, order, prices, asset_map)
        filled, event = executor.execute(profile, portfolio, order, prices)
        if filled:
            fills += 1
            checked["INV-01"] += 1
            if violations:
                flag("INV-01", f"{order.order_id} filled but oracle says {violations}")
            checked["INV-03"] += 1
            if portfolio.cash < -1e-8:
                flag("INV-03", f"{order.order_id} cash={portfolio.cash:.4f}")
            checked["INV-04"] += 1
            if any(h.quantity < -1e-8 for h in portfolio.holdings.values()):
                flag("INV-04", f"{order.order_id} negative holding")
            checked["INV-09"] += 1
            again, _ = executor.execute(profile, portfolio, order, prices)
            if again:
                flag("INV-09", f"{order.order_id} filled twice")
        else:
            rejects += 1
            reasons[event.reason_code or "OTHER"] = reasons.get(event.reason_code or "OTHER", 0) + 1
            checked["INV-10"] += 1
            if _snapshot(portfolio) != before:
                flag("INV-10", f"{order.order_id} rejected but state changed")
    total = sum(broken.values())
    return {
        "trials": trials, "seed": seed, "fills": fills, "rejections": rejects, "violations": total,
        "rejection_reasons": dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
        "invariants": [{"id": code, "name": name, "checked": checked[code], "violations": broken[code]} for code, name in INVARIANTS],
        "samples": samples, "runtime_seconds": round(time.perf_counter() - started, 3),
    }
