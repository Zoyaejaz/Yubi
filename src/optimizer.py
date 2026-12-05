from market import MarketSnapshot
from models import Asset, ClientProfile, Order, Portfolio


class PortfolioOptimizationAgent:
    def target_weights(self, profile: ClientProfile, assets: list[Asset], snapshot: MarketSnapshot) -> dict[str, float]:
        eligible = [a for a in assets if a.asset_class in profile.policy.permitted_asset_classes and a.asset_id not in profile.policy.restricted_assets]
        scores = {}
        for asset in eligible:
            penalty = {"conservative": 1.5, "balanced": 0.8, "growth": 0.35}[profile.risk_tolerance]
            scores[asset.asset_id] = max(0.0001, asset.drift - penalty * snapshot.volatility.get(asset.asset_id, asset.volatility))
        total = sum(scores.values()) or 1.0
        weights = {aid: min(score / total, profile.policy.max_single_asset_weight) for aid, score in scores.items()}
        scale = sum(weights.values()) or 1.0
        return {aid: value / scale * (1.0 - profile.policy.min_cash_weight) for aid, value in weights.items()}

    def propose(self, profile: ClientProfile, portfolio: Portfolio, assets: list[Asset], snapshot: MarketSnapshot) -> list[Order]:
        nav = portfolio.value(snapshot.prices)
        if nav <= 0:
            return []
        orders = []
        candidates = []
        for aid, weight in self.target_weights(profile, assets, snapshot).items():
            current = portfolio.holdings.get(aid).quantity * snapshot.prices[aid] if aid in portfolio.holdings else 0.0
            delta_value = nav * weight - current
            if abs(delta_value) / nav < profile.policy.rebalance_band:
                continue
            asset = next(asset for asset in assets if asset.asset_id == aid)
            max_notional = nav * profile.policy.max_order_notional_weight
            if asset.liquidity < 0.75:
                max_notional = min(max_notional, nav * 0.05)
            if delta_value > 0:
                available_cash = max(0.0, portfolio.cash - nav * profile.policy.min_cash_weight)
                delta_value = min(delta_value, available_cash / (1.0 + profile.policy.transaction_cost_bps / 10_000.0), max_notional)
            else:
                delta_value = max(delta_value, -min(current, max_notional))
            if abs(delta_value) / nav < profile.policy.rebalance_band:
                continue
            candidates.append((delta_value, aid))
        # Liquidations precede purchases so cash released by sells is available atomically.
        candidates.sort(key=lambda item: item[0])
        for index, (delta_value, aid) in enumerate(candidates, 1):
            orders.append(Order(f"{profile.client_id}-{snapshot.day}-{index}", profile.client_id, aid, delta_value / snapshot.prices[aid], snapshot.prices[aid], snapshot.day, "target allocation rebalance"))
        return orders
