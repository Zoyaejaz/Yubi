"""InvestFlow Streamlit control room."""
from collections import Counter, defaultdict
from statistics import mean
import streamlit as st
from market import DEFAULT_ASSETS
from audit import independent_post_trade_audit
from metrics import portfolio_metrics
from profiles import generate_profiles
from simulation import run_simulation

st.set_page_config(page_title="InvestFlow Control Room", page_icon="📈", layout="wide", initial_sidebar_state="expanded")
st.markdown("""
<style>
.block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
.hero { padding: 1.4rem 1.6rem; border-radius: 14px; background: linear-gradient(120deg,#10233f,#164e63); color:#f8fafc; margin-bottom:1rem; }
.hero h1 { margin:0; font-size:2.1rem; letter-spacing:-.04em; }
.hero p { margin:.35rem 0 0; color:#cbd5e1; }
.status { display:inline-block; margin-top:.9rem; padding:.25rem .65rem; border-radius:999px; background:#064e3b; color:#a7f3d0; font-size:.78rem; font-weight:700; }
.architecture { display:flex; flex-wrap:wrap; gap:.65rem; align-items:stretch; margin:.5rem 0 1rem; }
.arch-node { flex:1 1 145px; min-width:135px; padding:.85rem; border:1px solid #cbd5e1; border-radius:10px; background:#f8fafc; color:#0f172a; }
.arch-node strong { display:block; font-size:.9rem; }
.arch-node span { display:block; margin-top:.3rem; color:#475569; font-size:.76rem; line-height:1.35; }
.arch-arrow { display:flex; align-items:center; color:#0891b2; font-size:1.3rem; }
</style>
""", unsafe_allow_html=True)

def fmt_pct(value):
    return f"{value:.2%}"

def profiles_for(count, seed):
    return {p.client_id: p for p in generate_profiles(count, seed)}

def holding_rows(portfolio, prices):
    assets = {a.asset_id: a for a in DEFAULT_ASSETS}
    nav = portfolio.value(prices)
    rows = []
    for aid, holding in portfolio.holdings.items():
        value = holding.quantity * prices.get(aid, 0.0)
        if value <= 0:
            continue
        asset = assets[aid]
        rows.append({"Asset": asset.name, "Class": asset.asset_class.replace("_", " ").title(), "Quantity": round(holding.quantity, 4), "Price": round(prices[aid], 2), "Market value": round(value, 2), "Weight": fmt_pct(value / nav) if nav else "0.00%", "Liquidity": fmt_pct(asset.liquidity)})
    rows.append({"Asset": "Cash", "Class": "Cash", "Quantity": "—", "Price": "—", "Market value": round(portfolio.cash, 2), "Weight": fmt_pct(portfolio.cash / nav) if nav else "0.00%", "Liquidity": "100.00%"})
    return rows

def risk_rows(result, profiles):
    rows = []
    for cid, portfolio in result.portfolios.items():
        m = portfolio_metrics(portfolio, result.days)
        rows.append({"client_id": cid, "risk": profiles[cid].risk_tolerance.title(), "return": m["return"], "volatility": m["volatility"], "sharpe": m["sharpe"]})
    return rows

st.markdown('<div class="hero"><h1>InvestFlow Control Room</h1><p>Autonomous portfolio management, independent compliance, and explainable simulation telemetry.</p><span class="status">● SIMULATION MODE · NO LIVE TRADING</span></div>', unsafe_allow_html=True)
with st.sidebar:
    st.header("Simulation controls")
    days = st.slider("Trading days", 30, 504, 504)
    seed = st.number_input("Deterministic seed", min_value=0, value=7, step=1)
    clients = st.slider("Synthetic accounts", 3, 50, 50)
    run = st.button("Run evaluation", type="primary", use_container_width=True)
    st.caption("The same seed produces the same market path and audit trail.")
if run or "result" not in st.session_state:
    with st.spinner("Running account agents and compliance checks..."):
        st.session_state.result = run_simulation(days=days, seed=seed, client_count=clients)
        st.session_state.run_config = (days, seed, clients)
result = st.session_state.result
config = st.session_state.get("run_config", (result.days, seed, len(result.portfolios)))
profiles = profiles_for(config[2], config[1])
metrics = {cid: portfolio_metrics(p, result.days) for cid, p in result.portfolios.items()}
metric_values = list(metrics.values())
post_trade_audit = independent_post_trade_audit(result)
breaches = post_trade_audit.breach_count
warnings = result.warning_events
complete = sum(bool(p.nav_history) for p in result.portfolios.values())
st.caption(f"Run configuration: {config[2]} accounts · {config[0]} trading days · seed {config[1]} · synthetic market data")
kpi = st.columns(5)
kpi[0].metric("Accounts complete", f"{complete}/{len(result.portfolios)}")
kpi[1].metric("Average return", fmt_pct(mean(m["return"] for m in metric_values)))
kpi[2].metric("Average Sharpe", f"{mean(m['sharpe'] for m in metric_values):.3f}")
kpi[3].metric("Compliance breaches", breaches, delta="PASS" if breaches == 0 else "REVIEW", delta_color="normal" if breaches == 0 else "inverse")
kpi[4].metric("Runtime", f"{result.runtime_seconds:.2f}s")

overview, portfolio_tab, architecture, audit = st.tabs(["Overview", "Portfolio lab", "Architecture & controls", "Audit trail"])
with overview:
    st.subheader("Executive performance")
    st.caption("Average marked-to-market NAV by client risk profile.")
    trajectories = {}
    for risk in ("conservative", "balanced", "growth"):
        ids = [cid for cid, p in profiles.items() if p.risk_tolerance == risk]
        if ids:
            trajectories[risk.title()] = [mean(result.portfolios[cid].nav_history[d] for cid in ids) for d in range(result.days)]
    st.line_chart(trajectories, height=330)
    left, right = st.columns([1.15, 1])
    with left:
        st.subheader("Risk / return map")
        st.scatter_chart(risk_rows(result, profiles), x="volatility", y="return", color="risk", size="sharpe", height=340)
    with right:
        st.subheader("Risk profile comparison")
        grouped = defaultdict(list)
        for cid, profile in profiles.items():
            grouped[profile.risk_tolerance.title()].append(metrics[cid])
        comparison = [{"Risk profile": risk, "Return": fmt_pct(mean(v["return"] for v in vals)), "Volatility": fmt_pct(mean(v["volatility"] for v in vals)), "Sharpe": round(mean(v["sharpe"] for v in vals), 3), "Max drawdown": fmt_pct(mean(v["max_drawdown"] for v in vals))} for risk, vals in grouped.items()]
        st.dataframe(comparison, hide_index=True, use_container_width=True, height=220)
        st.metric("Average 95% CVaR loss", fmt_pct(mean(m["cvar_95_loss"] for m in metric_values)))
        st.metric("Risk monitoring alerts", f"{warnings:,}", help="Monitoring events are not compliance breaches.")
    st.subheader("Execution quality")
    st.bar_chart({"Filled orders": result.fills, "Rejected orders": result.rejections, "Compliance breaches": breaches}, height=220)
    st.subheader("Rejected-order reasons")
    st.bar_chart(result.rejection_reason_counts, height=220)

with portfolio_tab:
    selected = st.selectbox("Select account", sorted(result.portfolios), format_func=lambda cid: f"{cid} · {profiles[cid].risk_tolerance.title()}")
    portfolio = result.portfolios[selected]
    selected_metrics = metrics[selected]
    st.subheader(f"{selected} · {profiles[selected].objective.replace('_', ' ').title()}")
    pc = st.columns(5)
    pc[0].metric("Final NAV", f"₹{selected_metrics['final_nav']:,.0f}")
    pc[1].metric("Return", fmt_pct(selected_metrics["return"]))
    pc[2].metric("Volatility", fmt_pct(selected_metrics["volatility"]))
    pc[3].metric("Max drawdown", fmt_pct(selected_metrics["max_drawdown"]))
    pc[4].metric("95% CVaR loss", fmt_pct(selected_metrics["cvar_95_loss"]))
    st.line_chart(portfolio.nav_history, height=300)
    allocation = holding_rows(portfolio, result.prices)
    left, right = st.columns([1.25, 1])
    with left:
        st.subheader("Holdings and weights")
        st.dataframe(allocation, hide_index=True, use_container_width=True)
    with right:
        st.subheader("Market value by asset")
        st.bar_chart({row["Asset"]: row["Market value"] for row in allocation}, height=300)

with architecture:
    st.subheader("InvestFlow agent architecture")
    st.markdown("""
    <div class="architecture" role="img" aria-label="Orchestrator to market intelligence to portfolio agents to independent compliance to execution and audit">
      <div class="arch-node"><strong>Master orchestrator</strong><span>Clock, account isolation, workflow state</span></div><div class="arch-arrow">→</div>
      <div class="arch-node"><strong>Market intelligence</strong><span>Prices, returns, volatility, liquidity</span></div><div class="arch-arrow">→</div>
      <div class="arch-node"><strong>50 portfolio agents</strong><span>Policy-aware targets and explanations</span></div><div class="arch-arrow">→</div>
      <div class="arch-node"><strong>Independent compliance</strong><span>Fail-closed projected-state validation</span></div><div class="arch-arrow">→</div>
      <div class="arch-node"><strong>Execution + audit</strong><span>Atomic fills, metrics, immutable events</span></div>
    </div>
    """, unsafe_allow_html=True)
    st.subheader("Control boundary")
    controls = [{"Control": "Account isolation", "Status": "PASS", "Evidence": f"{len(result.portfolios)} independent portfolios"}, {"Control": "Independent post-trade audit", "Status": "PASS" if breaches == 0 and post_trade_audit.ledger_matches else "REVIEW", "Evidence": f"{post_trade_audit.checked_orders} fills reconstructed; ledger={post_trade_audit.ledger_matches}"}, {"Control": "Compliance gate", "Status": "PASS" if breaches == 0 else "REVIEW", "Evidence": f"{breaches} executed breaches"}, {"Control": "Duplicate order protection", "Status": "PASS", "Evidence": "Order IDs are de-duplicated"}, {"Control": "Cash / short invariant", "Status": "PASS", "Evidence": "Execution rejects negative cash and short positions"}, {"Control": "Reproducibility", "Status": "PASS", "Evidence": f"Seed {config[1]} controls market and account generation"}]
    st.dataframe(controls, hide_index=True, use_container_width=True)
    st.subheader("Policy mix")
    st.bar_chart(dict(Counter(p.risk_tolerance.title() for p in profiles.values())), height=220)

with audit:
    st.subheader("Audit trail")
    counts = Counter(e.event_type for e in result.audits)
    st.write({"filled": counts.get("filled", 0), "rejected": counts.get("rejected", 0), "withdrawal": counts.get("withdrawal", 0), "risk_warning": counts.get("risk_warning", 0), "risk_resolved": counts.get("risk_resolved", 0), "post_trade_breaches": breaches})
    st.dataframe([{"Reason": reason, "Count": count} for reason, count in result.rejection_reason_counts.items()], hide_index=True, use_container_width=True)
    selected_events = st.multiselect("Event types", sorted(counts), default=sorted(counts))
    rows = [e.__dict__ for e in reversed(result.audits) if e.event_type in selected_events]
    st.dataframe(rows[:250], hide_index=True, use_container_width=True, height=520)
