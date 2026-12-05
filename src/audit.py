"""Independent post-trade verification for executed orders."""
from dataclasses import dataclass
from invariants import order_violations
from models import Asset, Holding, Portfolio
from simulation import SimulationResult


@dataclass(frozen=True)
class PostTradeAudit:
    checked_orders: int
    violations: tuple[str, ...]
    ledger_matches: bool

    @property
    def breach_count(self) -> int:
        return len(self.violations)


def independent_post_trade_audit(result: SimulationResult, assets: tuple[Asset, ...] = ()) -> PostTradeAudit:
    assets = assets or tuple(__import__("market").DEFAULT_ASSETS)
    asset_map = {asset.asset_id: asset for asset in assets}
    reconstructed = {cid: Portfolio(cid, profile.starting_capital) for cid, profile in result.profiles.items()}
    orders_by_day: dict[int, list] = {}
    for order in result.executed_orders:
        orders_by_day.setdefault(order.day, []).append(order)
    violations: list[str] = []
    for day in range(result.days):
        snapshot = result.snapshots[day]
        for cid, portfolio in reconstructed.items():
            flow = result.portfolios[cid].cash_flow_history[day] if day < len(result.portfolios[cid].cash_flow_history) else 0.0
            portfolio.cash += flow
        for order in orders_by_day.get(day, []):
            profile = result.profiles.get(order.client_id)
            portfolio = reconstructed.get(order.client_id)
            asset = asset_map.get(order.asset_id)
            if profile is None or portfolio is None:
                violations.append(f"{order.order_id}: unknown client")
                continue
            violations.extend(f"{order.order_id}: {v}" for v in order_violations(profile, portfolio, order, snapshot.prices, asset_map))
            fee = abs(order.quantity * order.price) * profile.policy.transaction_cost_bps / 10_000.0
            holding = portfolio.holdings.setdefault(order.asset_id, Holding())
            portfolio.cash -= order.quantity * order.price + fee
            holding.quantity += order.quantity
            if holding.quantity <= 1e-12:
                portfolio.holdings.pop(order.asset_id, None)
            portfolio.total_fees += fee
    ledger_matches = True
    for cid, expected in reconstructed.items():
        actual = result.portfolios[cid]
        if abs(expected.cash - actual.cash) > 1e-6:
            ledger_matches = False
            violations.append(f"{cid}: cash ledger mismatch")
        for aid in set(expected.holdings) | set(actual.holdings):
            if abs(expected.holdings.get(aid, Holding()).quantity - actual.holdings.get(aid, Holding()).quantity) > 1e-6:
                ledger_matches = False
                violations.append(f"{cid}: holding ledger mismatch for {aid}")
    return PostTradeAudit(len(result.executed_orders), tuple(violations), ledger_matches)
