from models import Asset, ClientProfile, ComplianceResult, Order, Portfolio


class ComplianceAgent:
    """Independent, fail-closed pre-trade policy validator."""

    def validate(self, profile: ClientProfile, portfolio: Portfolio, order: Order, prices: dict[str, float], assets: dict[str, Asset]) -> ComplianceResult:
        reasons = []
        policy = profile.policy
        if not profile.client_id or not policy.permitted_asset_classes:
            reasons.append("incomplete policy")
        asset = assets.get(order.asset_id)
        if asset is None or order.price <= 0 or abs(order.price - prices.get(order.asset_id, -1)) > 1e-6:
            reasons.append("invalid price or unknown asset")
        if order.client_id != profile.client_id:
            reasons.append("client mismatch")
        if order.quantity == 0:
            reasons.append("zero quantity")
        if asset is not None and abs(order.quantity * order.price) > portfolio.value(prices) * policy.max_order_notional_weight + 1e-9:
            reasons.append("order exceeds configured notional limit")
        if asset is not None and asset.liquidity < 0.75 and abs(order.quantity * order.price) > portfolio.value(prices) * 0.05:
            reasons.append("order exceeds liquidity limit")
        if order.quantity < 0 and not policy.allow_short_selling:
            current = portfolio.holdings.get(order.asset_id).quantity if order.asset_id in portfolio.holdings else 0.0
            if current + order.quantity < -1e-9:
                reasons.append("short selling prohibited")
        if order.asset_id in policy.restricted_assets:
            reasons.append("restricted asset")
        fee = abs(order.quantity * order.price) * policy.transaction_cost_bps / 10_000.0
        projected_cash = portfolio.cash - order.quantity * order.price - fee
        if projected_cash < -1e-8 and not policy.allow_leverage:
            reasons.append("insufficient cash")
        projected = {aid: h.quantity * prices.get(aid, 0.0) for aid, h in portfolio.holdings.items()}
        projected[order.asset_id] = projected.get(order.asset_id, 0.0) + order.quantity * order.price
        projected_nav = projected_cash + sum(max(0.0, v) for v in projected.values())
        if projected_nav <= 0:
            reasons.append("non-positive projected NAV")
        else:
            class_values = {}
            issuer_values = {}
            for aid, value in projected.items():
                if value <= 0:
                    continue
                meta = assets.get(aid)
                if meta is None:
                    reasons.append(f"unknown projected asset: {aid}")
                    continue
                class_values[meta.asset_class] = class_values.get(meta.asset_class, 0.0) + value
                issuer_values[meta.issuer] = issuer_values.get(meta.issuer, 0.0) + value
                if value / projected_nav > policy.max_single_asset_weight + 1e-9:
                    reasons.append("single asset concentration breach")
                if order.quantity > 0 and meta.asset_class not in policy.permitted_asset_classes:
                    reasons.append("asset class not permitted")
            if class_values.get("EQUITY", 0.0) / projected_nav > policy.max_equity_weight + 1e-9:
                reasons.append("equity limit breach")
            if any(v / projected_nav > policy.max_issuer_weight + 1e-9 for v in issuer_values.values()):
                reasons.append("issuer concentration breach")
            if projected_cash / projected_nav < policy.min_cash_weight - 1e-9:
                reasons.append("minimum cash breach")
        codes = tuple(self._code(reason) for reason in reasons)
        return ComplianceResult(not reasons, tuple(reasons), codes)

    @staticmethod
    def _code(reason: str) -> str:
        if "equity" in reason:
            return "EQUITY_EXPOSURE"
        if "cash" in reason or "funds" in reason:
            return "INSUFFICIENT_CASH"
        if "issuer" in reason:
            return "ISSUER_CONCENTRATION"
        if "single asset" in reason:
            return "ASSET_CONCENTRATION"
        if "restricted" in reason or "permitted" in reason:
            return "RESTRICTED_ASSET"
        if "liquidity" in reason:
            return "MINIMUM_LIQUIDITY"
        if "price" in reason or "unknown" in reason:
            return "STALE_OR_INVALID_PRICE"
        if "short" in reason or "leverage" in reason:
            return "LEVERAGE_OR_SHORTING"
        if "notional" in reason:
            return "ORDER_NOTIONAL"
        if "duplicate" in reason:
            return "DUPLICATE_ORDER"
        return "OTHER"
