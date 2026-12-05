"""Comparable portfolio strategies using the same market path and policies."""
import time
from execution import ExecutionAgent
from market import DEFAULT_ASSETS, MarketIntelligenceAgent
from models import AuditEvent, ClientProfile, Order, Portfolio
from optimizer import PortfolioOptimizationAgent
from profiles import generate_profiles
from simulation import SimulationResult


def run_strategy(strategy: str, days: int = 504, seed: int = 7, client_count: int = 50) -> SimulationResult:
    started = time.perf_counter()
    assets = list(DEFAULT_ASSETS)
    profiles = generate_profiles(client_count, seed)
    portfolios = {p.client_id: Portfolio(p.client_id, p.starting_capital, high_water_mark=p.starting_capital) for p in profiles}
    market = MarketIntelligenceAgent(assets, seed)
    optimizer = PortfolioOptimizationAgent()
    executor = ExecutionAgent(assets)
    audits: list[AuditEvent] = []
    snapshots = {}
    executed_orders: list[Order] = []
    active_warnings: set[tuple[str, str]] = set()
    for day in range(days):
        snapshot = market.snapshot(day)
        snapshots[day] = snapshot
        for profile in profiles:
            portfolio = portfolios[profile.client_id]
            cash_flow = 0.0
            if day == 252:
                withdrawal = min(portfolio.cash * 0.02, 5_000.0)
                portfolio.cash -= withdrawal
                cash_flow = -withdrawal
                audits.append(AuditEvent(day, profile.client_id, "withdrawal", f"simulated withdrawal {withdrawal:.2f}"))
            should_trade = strategy == "adaptive" or day == 0 or (strategy == "monthly" and day % 21 == 0)
            if should_trade:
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
            warning_key = (profile.client_id, "CASH_RESERVE_WARNING")
            if nav > 0 and portfolio.cash / nav < profile.policy.min_cash_weight - 1e-6 and warning_key not in active_warnings:
                audits.append(AuditEvent(day, profile.client_id, "risk_warning", "cash reserve below policy target after market movement", reason_code="CASH_RESERVE_WARNING"))
                active_warnings.add(warning_key)
            elif nav > 0 and portfolio.cash / nav >= profile.policy.min_cash_weight - 1e-6 and warning_key in active_warnings:
                audits.append(AuditEvent(day, profile.client_id, "risk_resolved", "cash reserve returned to policy target", reason_code="CASH_RESERVE_WARNING"))
                active_warnings.remove(warning_key)
    return SimulationResult(days, portfolios, audits, snapshot.prices, time.perf_counter() - started, {p.client_id: p for p in profiles}, snapshots, executed_orders, strategy)


def run_strategy_benchmarks(days: int = 504, seed: int = 7, client_count: int = 50) -> dict[str, SimulationResult]:
    return {name: run_strategy(name, days, seed, client_count) for name in ("static", "monthly", "adaptive")}
