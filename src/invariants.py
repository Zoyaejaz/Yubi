"""Independent invariant oracle.

This is a second, separately written statement of the policy rules. It is used by the post-trade
auditor, the adversarial fuzzer and the tests to *differentially* check the pre-trade
ComplianceAgent: every order that compliance approves must produce zero violations here.
"""
from models import Asset, ClientProfile, Holding, Order, Portfolio


def order_violations(profile: ClientProfile, portfolio: Portfolio, order: Order, prices: dict[str, float], asset_map: dict[str, Asset]) -> list[str]:
    """Return every policy rule the order would break if filled against ``portfolio`` right now."""
    policy = profile.policy
    out: list[str] = []
    asset = asset_map.get(order.asset_id)
    if asset is None or abs(prices.get(order.asset_id, -1.0) - order.price) > 1e-6:
        out.append("stale or unknown price")
    if order.client_id != profile.client_id:
        out.append("client mismatch")
    if order.quantity == 0:
        out.append("zero quantity")
    nav = portfolio.value(prices)
    notional = abs(order.quantity * order.price)
    if nav > 0 and notional > nav * policy.max_order_notional_weight + 1e-9:
        out.append("order notional")
    if asset is not None and asset.liquidity < 0.75 and nav > 0 and notional > nav * 0.05 + 1e-9:
        out.append("liquidity limit")
    if order.quantity > 0 and (asset is None or asset.asset_class not in policy.permitted_asset_classes or order.asset_id in policy.restricted_assets):
        out.append("prohibited asset")
    current = portfolio.holdings.get(order.asset_id, Holding()).quantity
    if current + order.quantity < -1e-8 and not policy.allow_short_selling:
        out.append("short position")
    fee = notional * policy.transaction_cost_bps / 10_000.0
    projected_cash = portfolio.cash - order.quantity * order.price - fee
    if projected_cash < -1e-8 and not policy.allow_leverage:
        out.append("negative projected cash")
    values = {aid: h.quantity * prices.get(aid, 0.0) for aid, h in portfolio.holdings.items()}
    values[order.asset_id] = values.get(order.asset_id, 0.0) + order.quantity * order.price
    projected_nav = projected_cash + sum(max(0.0, v) for v in values.values())
    if projected_nav > 0:
        classes: dict[str, float] = {}
        issuers: dict[str, float] = {}
        for aid, value in values.items():
            if value <= 0 or aid not in asset_map:
                continue
            meta = asset_map[aid]
            classes[meta.asset_class] = classes.get(meta.asset_class, 0.0) + value
            issuers[meta.issuer] = issuers.get(meta.issuer, 0.0) + value
            if value / projected_nav > policy.max_single_asset_weight + 1e-9:
                out.append("single asset concentration")
        if classes.get("EQUITY", 0.0) / projected_nav > policy.max_equity_weight + 1e-9:
            out.append("equity exposure")
        if any(v / projected_nav > policy.max_issuer_weight + 1e-9 for v in issuers.values()):
            out.append("issuer concentration")
        if projected_cash / projected_nav < policy.min_cash_weight - 1e-9:
            out.append("minimum cash")
    return out
