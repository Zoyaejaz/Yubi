"""Hypothetical shock testing of live portfolios (what would a day like this do to each account?)."""
from market import DEFAULT_ASSETS
from models import ClientProfile, Portfolio

ASSET_MAP = {a.asset_id: a for a in DEFAULT_ASSETS}

# Instantaneous price shocks by asset class (fractions). Asset-specific overrides win over class shocks.
SHOCKS: dict[str, dict] = {
    "equity_crash": {"label": "Equity crash (-20%)", "classes": {"EQUITY": -0.20, "REAL_ASSET": -0.10, "CORPORATE_BOND": -0.03, "GOLD": 0.03, "GOVERNMENT_BOND": 0.01}, "assets": {"EQ04": -0.28}},
    "rate_shock": {"label": "Rates +100bp", "classes": {"GOVERNMENT_BOND": -0.03, "CORPORATE_BOND": -0.04, "REAL_ASSET": -0.05, "EQUITY": -0.04, "GOLD": -0.02}, "assets": {}},
    "credit_event": {"label": "Credit event", "classes": {"CORPORATE_BOND": -0.08, "EQUITY": -0.05, "GOVERNMENT_BOND": 0.015}, "assets": {"CORP02": -0.11}},
    "stagflation": {"label": "Stagflation", "classes": {"EQUITY": -0.12, "GOVERNMENT_BOND": -0.04, "CORPORATE_BOND": -0.05, "REAL_ASSET": -0.06, "GOLD": 0.08}, "assets": {}},
    "liquidity_crunch": {"label": "Liquidity crunch", "classes": {"REAL_ASSET": -0.12, "CORPORATE_BOND": -0.02, "EQUITY": -0.06}, "assets": {"EQ04": -0.15}},
}


def _shock_for(asset_id: str, shock: dict) -> float:
    if asset_id in shock["assets"]:
        return shock["assets"][asset_id]
    return shock["classes"].get(ASSET_MAP[asset_id].asset_class, 0.0)


def stress_account(profile: ClientProfile, portfolio: Portfolio, prices: dict[str, float], shock: dict) -> dict:
    nav = portfolio.value(prices)
    stressed_cash = portfolio.cash
    values = {aid: h.quantity * prices[aid] * (1 + _shock_for(aid, shock)) for aid, h in portfolio.holdings.items() if h.quantity > 0}
    stressed_nav = stressed_cash + sum(values.values())
    equity = sum(v for aid, v in values.items() if ASSET_MAP[aid].asset_class == "EQUITY")
    top = max(values.values(), default=0.0)
    policy = profile.policy
    flags = []
    if stressed_nav > 0:
        if equity / stressed_nav > policy.max_equity_weight + 1e-9:
            flags.append("equity weight above cap")
        if top / stressed_nav > policy.max_single_asset_weight + 1e-9:
            flags.append("single-asset weight above cap")
        if stressed_cash / stressed_nav < policy.min_cash_weight - 1e-9:
            flags.append("cash below minimum")
    return {"client_id": profile.client_id, "risk": profile.risk_tolerance, "nav": nav, "stressed_nav": stressed_nav,
            "loss_pct": (stressed_nav / nav - 1.0) if nav else 0.0, "flags": flags}


def run_stress(profiles: dict[str, ClientProfile], portfolios: dict[str, Portfolio], prices: dict[str, float]) -> dict:
    out = []
    for key, shock in SHOCKS.items():
        rows = [stress_account(profiles[cid], p, prices, shock) for cid, p in portfolios.items()]
        by_risk = {}
        for risk in ("conservative", "balanced", "growth"):
            group = [r for r in rows if r["risk"] == risk]
            if group:
                by_risk[risk] = sum(r["loss_pct"] for r in group) / len(group)
        worst = min(rows, key=lambda r: r["loss_pct"])
        out.append({"id": key, "label": shock["label"], "avg_loss_pct": sum(r["loss_pct"] for r in rows) / len(rows), "by_risk": by_risk,
                    "worst_account": worst["client_id"], "worst_loss_pct": worst["loss_pct"], "accounts_flagged": sum(bool(r["flags"]) for r in rows),
                    "total_loss": sum(r["stressed_nav"] - r["nav"] for r in rows), "flag_examples": [dict(client_id=r["client_id"], flags=r["flags"]) for r in rows if r["flags"]][:5]})
    return {"scenarios": out}
