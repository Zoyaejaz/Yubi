import math
from models import Portfolio


def portfolio_metrics(portfolio: Portfolio, days: int) -> dict[str, float]:
    """Return daily-NAV metrics using a zero risk-free rate and 252-day annualization.

    ``return`` is cash-flow-adjusted cumulative time-weighted return. ``annualized_return``
    is CAGR over the supplied trading-day horizon. Volatility and Sharpe use daily returns;
    CVaR is historical 95% expected loss and drawdown uses daily marked-to-market NAV.
    """
    values = portfolio.nav_history
    if not values:
        return {"final_nav": portfolio.cash, "return": 0.0, "annualized_return": 0.0, "volatility": 0.0, "sharpe": 0.0, "cvar_95_loss": 0.0, "max_drawdown": 0.0, "turnover": 0.0}
    returns = []
    for i in range(1, len(values)):
        flow = portfolio.cash_flow_history[i] if i < len(portfolio.cash_flow_history) else 0.0
        capital_base = values[i - 1] + flow
        if capital_base > 0:
            returns.append(values[i] / capital_base - 1.0)
    mean = sum(returns) / len(returns) if returns else 0.0
    variance = sum((x - mean) ** 2 for x in returns) / max(1, len(returns) - 1)
    vol = variance ** 0.5 * math.sqrt(252)
    sorted_losses = sorted(returns)
    tail = sorted_losses[:max(1, int(len(sorted_losses) * 0.05))]
    peak, drawdown = values[0], 0.0
    for value in values:
        peak = max(peak, value)
        drawdown = min(drawdown, value / peak - 1.0)
    cumulative = math.prod(1.0 + value for value in returns) - 1.0 if returns else 0.0
    annualized = (1.0 + cumulative) ** (252.0 / max(1, days)) - 1.0 if cumulative > -1.0 else -1.0
    return {"final_nav": values[-1], "return": cumulative, "annualized_return": annualized, "volatility": vol, "sharpe": mean / (variance ** 0.5) * math.sqrt(252) if variance else 0.0, "cvar_95_loss": -sum(tail) / len(tail), "max_drawdown": drawdown, "turnover": portfolio.total_turnover / max(1.0, values[0])}


def daily_returns(portfolio: Portfolio) -> list[float]:
    """Cash-flow-adjusted daily returns (same definition used by ``portfolio_metrics``)."""
    values = portfolio.nav_history
    out = []
    for i in range(1, len(values)):
        flow = portfolio.cash_flow_history[i] if i < len(portfolio.cash_flow_history) else 0.0
        base = values[i - 1] + flow
        if base > 0:
            out.append(values[i] / base - 1.0)
    return out


def twr_series(portfolio: Portfolio) -> list[float]:
    """Time-weighted growth index (starts at 100), aligned one point per trading day."""
    values = portfolio.nav_history
    if not values:
        return []
    index, out = 100.0, [100.0]
    for i in range(1, len(values)):
        flow = portfolio.cash_flow_history[i] if i < len(portfolio.cash_flow_history) else 0.0
        base = values[i - 1] + flow
        if base > 0:
            index *= values[i] / base
        out.append(index)
    return out


def drawdown_series(values: list[float]) -> list[float]:
    peak, out = (values[0] if values else 0.0), []
    for v in values:
        peak = max(peak, v)
        out.append(v / peak - 1.0 if peak > 0 else 0.0)
    return out
