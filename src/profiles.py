from dataclasses import replace
from models import ClientProfile, Policy


def generate_profiles(count: int = 50, seed: int = 7) -> list[ClientProfile]:
    profiles = []
    bands = (("conservative", 0.20, 0.10), ("balanced", 0.55, 0.06), ("growth", 0.85, 0.04))
    for i in range(count):
        risk, equity_cap, min_cash = bands[i % len(bands)]
        capital = 500_000.0 + (i % 5) * 250_000.0
        permitted = ("GOVERNMENT_BOND", "CORPORATE_BOND", "CASH_EQUIVALENT", "GOLD")
        if risk != "conservative":
            permitted += ("EQUITY", "REAL_ASSET")
        profiles.append(ClientProfile(
            client_id=f"CLIENT_{i + 1:03d}", objective={"conservative": "capital_preservation", "balanced": "balanced_growth", "growth": "capital_appreciation"}[risk],
            risk_tolerance=risk, risk_capacity=risk, horizon_days=504, starting_capital=capital,
            policy=Policy(permitted, max_equity_weight=equity_cap, min_cash_weight=min_cash,
                          max_single_asset_weight=0.15 if risk == "conservative" else 0.25,
                          max_issuer_weight=0.30 if risk == "conservative" else 0.45,
                          rebalance_band=0.04 if risk == "conservative" else 0.06)))
    return profiles


def apply_overrides(profiles: list[ClientProfile], cost_bps: float | None = None, min_cash: float | None = None, equity_cap: float | None = None) -> list[ClientProfile]:
    """Live constraint changes (e.g. a regulator tightening limits). Overrides are tighten-only:
    min cash can only rise and the equity cap can only fall, so an override never loosens a mandate."""
    out = []
    for prof in profiles:
        changes = {}
        if cost_bps is not None:
            changes["transaction_cost_bps"] = cost_bps
        if min_cash is not None:
            changes["min_cash_weight"] = max(prof.policy.min_cash_weight, min_cash)
        if equity_cap is not None:
            changes["max_equity_weight"] = min(prof.policy.max_equity_weight, equity_cap)
        out.append(replace(prof, policy=replace(prof.policy, **changes)) if changes else prof)
    return out
