import argparse
from audit import independent_post_trade_audit
from auditchain import build_chain
from fuzz import run_fuzz
from metrics import portfolio_metrics
from profiles import generate_profiles
from simulation import run_simulation


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the InvestFlow autonomous portfolio simulation")
    parser.add_argument("--days", type=int, default=504)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--clients", type=int, default=50)
    parser.add_argument("--scenario", default="baseline", choices=("baseline", "equity_crash", "interest_rate_shock", "credit_downgrade", "liquidity_crisis", "sudden_withdrawal"))
    args = parser.parse_args()
    result = run_simulation(args.days, args.seed, args.clients, args.scenario)
    metrics = [portfolio_metrics(p, args.days) for p in result.portfolios.values()]
    profiles = {p.client_id: p for p in generate_profiles(args.clients, args.seed)}
    post_trade = independent_post_trade_audit(result)
    print(f"InvestFlow simulation complete: {args.clients} accounts / {args.days} days")
    warnings = sum(e.event_type == "risk_warning" for e in result.audits)
    print(f"fills={result.fills} rejected={result.rejections} post_trade_breaches={post_trade.breach_count} ledger_matches={post_trade.ledger_matches} risk_warnings={warnings} runtime={result.runtime_seconds:.3f}s")
    print(f"average_final_nav={sum(m['final_nav'] for m in metrics) / len(metrics):.2f} average_return={sum(m['return'] for m in metrics) / len(metrics):.4%} average_annualized_return={sum(m['annualized_return'] for m in metrics) / len(metrics):.4%}")
    print(f"average_volatility={sum(m['volatility'] for m in metrics) / len(metrics):.4%} average_sharpe={sum(m['sharpe'] for m in metrics) / len(metrics):.3f} average_cvar95_loss={sum(m['cvar_95_loss'] for m in metrics) / len(metrics):.4%} average_max_drawdown={sum(m['max_drawdown'] for m in metrics) / len(metrics):.4%}")
    print(f"total_fees={sum(p.total_fees for p in result.portfolios.values()):.2f} accounts_completed={sum(bool(p.nav_history) for p in result.portfolios.values())}/{args.clients}")
    print(f"rejection_reasons={result.rejection_reason_counts}")
    fz = run_fuzz(5000, 1)
    print(f"adversarial_fuzz orders={fz['trials']} fills={fz['fills']} rejected={fz['rejections']} invariant_violations={fz['violations']}")
    print(f"audit_chain events={len(result.audits)} head={build_chain(result.audits)[-1][:16]}")
    for risk in ("conservative", "balanced", "growth"):
        group = [portfolio_metrics(result.portfolios[cid], args.days) for cid, profile in profiles.items() if profile.risk_tolerance == risk]
        if group:
            print(f"{risk}: avg_return={sum(m['return'] for m in group) / len(group):.4%} avg_sharpe={sum(m['sharpe'] for m in group) / len(group):.3f} avg_max_drawdown={sum(m['max_drawdown'] for m in group) / len(group):.4%}")


if __name__ == "__main__":
    main()
