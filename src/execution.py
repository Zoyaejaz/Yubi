from compliance import ComplianceAgent
from models import Asset, AuditEvent, ClientProfile, Holding, Order, Portfolio


class ExecutionAgent:
    def __init__(self, assets: list[Asset], compliance: ComplianceAgent | None = None):
        self.assets = {a.asset_id: a for a in assets}
        self.compliance = compliance or ComplianceAgent()
        self.seen_orders: set[str] = set()

    def execute(self, profile: ClientProfile, portfolio: Portfolio, order: Order, prices: dict[str, float]) -> tuple[bool, AuditEvent]:
        if order.order_id in self.seen_orders:
            return False, AuditEvent(order.day, profile.client_id, "rejected", "duplicate order", order.order_id, "DUPLICATE_ORDER")
        try:
            check = self.compliance.validate(profile, portfolio, order, prices, self.assets)
        except Exception as exc:
            return False, AuditEvent(order.day, profile.client_id, "rejected", f"compliance service unavailable: {exc}", order.order_id, "COMPLIANCE_SERVICE_UNAVAILABLE")
        if not check.approved:
            code = check.reason_codes[0] if check.reason_codes else "OTHER"
            return False, AuditEvent(order.day, profile.client_id, "rejected", "; ".join(check.reasons), order.order_id, code)
        fee = abs(order.quantity * order.price) * profile.policy.transaction_cost_bps / 10_000.0
        # Atomic: compute the post-trade state first, commit only if it is sound (defence in depth).
        existing = portfolio.holdings.get(order.asset_id)
        new_quantity = (existing.quantity if existing else 0.0) + order.quantity
        new_cash = portfolio.cash - (order.quantity * order.price + fee)
        if new_quantity < -1e-8 or new_cash < -1e-8:
            return False, AuditEvent(order.day, profile.client_id, "rejected", "execution guard: post-trade state invalid", order.order_id, "EXECUTION_GUARD")
        holding = portfolio.holdings.setdefault(order.asset_id, Holding())
        portfolio.cash = new_cash
        portfolio.total_fees += fee
        portfolio.total_turnover += abs(order.quantity * order.price)
        holding.quantity = new_quantity
        if holding.quantity > 1e-12:
            if order.quantity > 0:
                prior_cost = max(0.0, holding.average_cost) * max(0.0, holding.quantity - order.quantity)
                holding.average_cost = (prior_cost + order.quantity * order.price) / holding.quantity
        else:
            holding.quantity = 0.0
            holding.average_cost = 0.0
        self.seen_orders.add(order.order_id)
        return True, AuditEvent(order.day, profile.client_id, "filled", f"filled {order.quantity:.4f} {order.asset_id} at {order.price:.2f}", order.order_id, "FILLED")
