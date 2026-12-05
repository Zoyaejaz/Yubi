import time
from dataclasses import dataclass, field
from execution import ExecutionAgent
from market import DEFAULT_ASSETS, MarketIntelligenceAgent, MarketSnapshot
from models import AuditEvent, ClientProfile, Order, Portfolio
from optimizer import PortfolioOptimizationAgent
from profiles import generate_profiles


@dataclass
class SimulationResult:
    days: int
    portfolios: dict[str, Portfolio]
    audits: list[AuditEvent]
    prices: dict[str, float]
    runtime_seconds: float
    profiles: dict[str, ClientProfile] = field(default_factory=dict)
    snapshots: dict[int, MarketSnapshot] = field(default_factory=dict)
    executed_orders: list[Order] = field(default_factory=list)
    strategy_name: str = "adaptive"

    @property
    def fills(self) -> int:
        return sum(e.event_type == "filled" for e in self.audits)

    @property
    def rejections(self) -> int:
        return sum(e.event_type == "rejected" for e in self.audits)

    @property
    def warning_events(self) -> int:
        return sum(e.event_type == "risk_warning" for e in self.audits)

    @property
    def rejection_reason_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for event in self.audits:
            if event.event_type == "rejected":
                counts[event.reason_code or "OTHER"] = counts.get(event.reason_code or "OTHER", 0) + 1
        return counts


def run_simulation(days: int = 504, seed: int = 7, client_count: int = 50, scenario: str = "baseline", profiles: list[ClientProfile] | None = None) -> SimulationResult:
    started = time.perf_counter()
    assets = list(DEFAULT_ASSETS)
    profiles = profiles if profiles is not None else generate_profiles(client_count, seed)
    portfolios = {p.client_id: Portfolio(p.client_id, p.starting_capital, high_water_mark=p.starting_capital) for p in profiles}
    market = MarketIntelligenceAgent(assets, seed, scenario)
    optimizer = PortfolioOptimizationAgent()
    executor = ExecutionAgent(assets)
    audits: list[AuditEvent] = []
    snapshots: dict[int, MarketSnapshot] = {}
    executed_orders: list[Order] = []
    active_warnings: set[tuple[str, str]] = set()
    for day in range(days):
        snapshot = market.snapshot(day)
        snapshots[day] = snapshot
        for profile in profiles:
            portfolio = portfolios[profile.client_id]
            cash_flow = 0.0
            if day == 252:
                withdrawal_rate = 0.20 if scenario == "sudden_withdrawal" else 0.02
                withdrawal_cap = 50_000.0 if scenario == "sudden_withdrawal" else 5_000.0
                withdrawal = min(portfolio.cash * withdrawal_rate, withdrawal_cap)
                portfolio.cash -= withdrawal
                cash_flow = -withdrawal
                audits.append(AuditEvent(day, profile.client_id, "withdrawal", f"simulated withdrawal {withdrawal:.2f}"))
            for order in optimizer.propose(profile, portfolio, assets, snapshot):
                filled, event = executor.execute(profile, portfolio, order, snapshot.prices)
                audits.append(event)
                if filled:
                    executed_orders.append(order)
            nav = portfolio.value(snapshot.prices)
            portfolio.nav_history.append(nav)
            portfolio.cash_flow_history.append(cash_flow)
            portfolio.high_water_mark = max(portfolio.high_water_mark, nav)
            if portfolio.cash < -1e-7 or any(h.quantity < -1e-7 for h in portfolio.holdings.values()):
                raise RuntimeError(f"account invariant violated: {profile.client_id}")
            if nav > 0 and portfolio.cash / nav < profile.policy.min_cash_weight - 1e-6:
                warning_key = (profile.client_id, "CASH_RESERVE_WARNING")
                if warning_key not in active_warnings:
                    audits.append(AuditEvent(day, profile.client_id, "risk_warning", "cash reserve below policy target after market movement", reason_code="CASH_RESERVE_WARNING"))
                    active_warnings.add(warning_key)
            else:
                warning_key = (profile.client_id, "CASH_RESERVE_WARNING")
                if warning_key in active_warnings:
                    audits.append(AuditEvent(day, profile.client_id, "risk_resolved", "cash reserve returned to policy target", reason_code="CASH_RESERVE_WARNING"))
                    active_warnings.remove(warning_key)
    return SimulationResult(days, portfolios, audits, snapshot.prices, time.perf_counter() - started, {p.client_id: p for p in profiles}, snapshots, executed_orders)
