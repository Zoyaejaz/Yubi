"""Evaluation harness for benchmarks, seeds, and adversarial market scenarios."""
import argparse
import csv
import json
import time
import tracemalloc
from pathlib import Path
from statistics import mean
from audit import independent_post_trade_audit
from metrics import portfolio_metrics
from simulation import run_simulation
from strategies import run_strategy_benchmarks


def summary(result):
    values = [portfolio_metrics(p, result.days) for p in result.portfolios.values()]
    post_trade = independent_post_trade_audit(result)
    return {"return": mean(x["return"] for x in values), "annualized_return": mean(x["annualized_return"] for x in values), "sharpe": mean(x["sharpe"] for x in values), "drawdown": mean(x["max_drawdown"] for x in values), "cvar": mean(x["cvar_95_loss"] for x in values), "fees": sum(p.total_fees for p in result.portfolios.values()), "turnover": mean(x["turnover"] for x in values), "fills": result.fills, "rejections": result.rejections, "post_trade_breaches": post_trade.breach_count, "ledger_matches": post_trade.ledger_matches}


def print_benchmarks(days, seed, clients):
    print("STRATEGY BENCHMARKS")
    print("strategy    return    annualized  sharpe  drawdown  cvar95  turnover  fees       fills  rejects  breaches")
    for name, result in run_strategy_benchmarks(days, seed, clients).items():
        m = summary(result)
        print(f"{name:<10} {m['return']:>8.3%} {m['annualized_return']:>11.3%} {m['sharpe']:>7.3f} {m['drawdown']:>9.3%} {m['cvar']:>7.3%} {m['turnover']:>8.3f} {m['fees']:>9.2f} {m['fills']:>7} {m['rejections']:>8} {m['post_trade_breaches']:>8}")


def seed_matrix(days, clients, seeds):
    rows = []
    for seed in seeds:
        result = run_simulation(days, seed, clients)
        m = summary(result)
        rows.append({"seed": seed, "return": m["return"], "annualized_return": m["annualized_return"], "sharpe": m["sharpe"], "drawdown": m["drawdown"], "cvar95_loss": m["cvar"], "fills": m["fills"], "rejections": m["rejections"], "post_trade_breaches": m["post_trade_breaches"], "ledger_matches": m["ledger_matches"]})
    return rows


def print_seed_matrix(days, clients, seeds, output=None):
    rows = seed_matrix(days, clients, seeds)
    print("SEED GENERALIZATION")
    print("seed  return    sharpe  drawdown  fills  rejects  post_trade_breaches  ledger")
    for row in rows:
        print(f"{row['seed']:>4} {row['return']:>8.3%} {row['sharpe']:>7.3f} {row['drawdown']:>9.3%} {row['fills']:>6} {row['rejections']:>8} {row['post_trade_breaches']:>19} {str(row['ledger_matches']):>7}")
    if output:
        write_report(rows, output)


def write_report(rows, output):
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".json":
        path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    else:
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(f"report_written={path}")


def print_scale(days, seed):
    print("SCALABILITY")
    print("clients  days  runtime_seconds  peak_megabytes  accounts_per_second")
    for clients in (50, 100, 250, 500):
        tracemalloc.start()
        started = time.perf_counter()
        result = run_simulation(days, seed, clients)
        runtime = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"{clients:>7} {days:>5} {runtime:>16.3f} {peak / 1024 / 1024:>15.2f} {clients / runtime:>19.2f}")


def print_scenarios(days, seed, clients):
    scenarios = ("baseline", "equity_crash", "interest_rate_shock", "credit_downgrade", "liquidity_crisis", "sudden_withdrawal")
    print("ADVERSARIAL SCENARIOS")
    print("scenario              return    drawdown  fills  rejects  post_trade_breaches  ledger")
    for scenario in scenarios:
        result = run_simulation(days, seed, clients, scenario)
        m = summary(result)
        print(f"{scenario:<21} {m['return']:>8.3%} {m['drawdown']:>9.3%} {m['fills']:>6} {m['rejections']:>8} {m['post_trade_breaches']:>19} {str(m['ledger_matches']):>7}")


def main():
    parser = argparse.ArgumentParser(description="Run InvestFlow evaluation suites")
    parser.add_argument("--days", type=int, default=504)
    parser.add_argument("--clients", type=int, default=50)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--benchmarks", action="store_true")
    parser.add_argument("--scenarios", action="store_true")
    parser.add_argument("--seeds", default="7,21,42,100,999")
    parser.add_argument("--output", help="Write seed results to CSV or JSON")
    parser.add_argument("--scale", action="store_true", help="Run 50/100/250/500-account scale suite")
    args = parser.parse_args()
    if not any((args.benchmarks, args.scenarios, args.scale)):
        print_seed_matrix(args.days, args.clients, [int(value) for value in args.seeds.split(",") if value.strip()], args.output)
    if args.benchmarks:
        print_benchmarks(args.days, args.seed, args.clients)
    if args.scenarios:
        print_scenarios(args.days, args.seed, args.clients)
    if args.scale:
        print_scale(args.days, args.seed)


if __name__ == "__main__":
    main()
