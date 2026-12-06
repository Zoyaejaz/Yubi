# InvestFlow

- **Submission Header:** Problem 5 — Autonomous Portfolio Management System
- **Candidate Name:** Zoya Ejaz
- **Institution & Roll Identifier:** Vellore Institute of Technology | 23BAI11394
- **GitHub Repository Link:** https://github.com/Zoyaejaz/Yubi
- **Target Commit Hash:** 474886caf0add0362c48ad8f1d1599dac93fc23e

## 1. Problem Definition

Manage 50 client accounts over a simulated two years (504 trading days) with zero compliance breaches. Each client has an Investment Policy Statement (IPS): permitted asset classes, equity, single-asset and issuer caps, minimum cash, order-size limit, no leverage or shorting. A breach means an *executed* trade violating the IPS.

## 2. Solution Approach with usecase

Recommendation, authorisation and execution are separated: a seeded market agent and policy-aware optimizer propose orders, an independent fail-closed gate authorises them, and an atomic execution agent alone mutates account state.

**Use case:** A reviewer picks days, accounts, seed and scenario (optionally tightening fees, minimum cash or equity cap) and runs. They inspect account books, dry-run orders in the Compliance Lab while changing rules live, replay stress scenarios, run the fuzzer, and verify the hash-chained audit trail.

**Trade-offs:** deterministic rules, not an LLM, authorise trades (auditability over flexibility); fail-closed gating (may block valid trades); daily bars; standard-library only (no dependency risk, no NumPy speed).

## 3. User Interface Design wherever applicable

A dependency-free single-page Control Room (`src/web/`: vanilla JS, hand-built SVG, offline, light/dark, responsive) served by `server.py`. Tabs: **Overview** (breach banner, KPIs, growth vs market index), **Accounts** (holdings, allocation, policy-limit gauges, VaR/CVaR), **Compliance Lab** (dry-run orders through the real gate with live overrides), **Stress & Scenarios**, **Audit Trail** (hash verification, tamper demo), **Invariants** (fuzzer).

## 4. System Architecture & Technical Approach

Modular monolith: `market.py` → `optimizer.py` → `compliance.py` → `execution.py` → audit, orchestrated by `simulation.py`; `service.py` adds an LRU run cache and JSON analytics behind a `ThreadingHTTPServer`.

**Formulation:** NAV = cash + Σ qᵢPᵢ; wᵢ = qᵢPᵢ/NAV; drift = wᵢ − targetᵢ. Targets score eligible assets by μ − λ·σ (λ by risk profile), capped at the single-asset limit and scaled to (1 − minimum cash); rebalance when |drift| exceeds the client band, sells first. Metrics: time-weighted return, Sharpe (rf = 0), historical and parametric VaR/CVaR, daily-NAV drawdown.

**Data structures:** frozen dataclasses; asset-keyed dicts (O(1)); SHA-256 hash chain over audit events.

## 5. Invariants, Concurrency & Edge Conditions

- **Invariants:** no fill without approval; no negative cash or holdings; no unauthorised short; no restricted or ineligible buy; projected single-asset, issuer, equity and minimum-cash limits hold; stale prices rejected; duplicate order ids never fill twice; rejected orders leave state unchanged; account isolation; every decision logged and hash-chained.
- **Defence in depth:** `invariants.py` is an independently written second rule set; the post-trade auditor replays every fill through it and reconciles the rebuilt ledger.
- **Adversarial fuzzer:** hostile random orders (oversized, short, stale, wrong client, zero quantity, restricted, duplicate) through the real execution path, checked by the oracle; a mutation test proves a broken gate is caught.
- **Edge cases tested:** six market scenarios, withdrawal shock, missing policy, compliance outage, audit tampering, tighten-only overrides, API validation, path traversal.
- **Concurrency:** runs serialised by a lock; cached bundles read-only; what-if never mutates.
- **Tests:** `27` pass (`unittest`, Python 3.11 and 3.13).

## 6. Empirical Benchmarks & Performance Metrics

Reference: Python 3.11, seed 7, 50 accounts, 12 synthetic instruments, 504 days, single thread.

| Metric | Result |
|---|---|
| Fills / rejections | 515 / 50 |
| Executed breaches / ledger | 0 / reconciled |
| Fuzz (5,000 orders, seed 1) | 650 fills, 4,350 rejects, 0 violations |
| Avg return / Sharpe / max drawdown | 6.14% / 0.82 / −3.37% |
| Engine runtime (full CLI incl. fuzz) | 0.35 s (≈0.65 s) |
| 30 seeds; 6 scenarios | 0 breaches each |

Static rebalancing: 3.79% (Sharpe 0.43) vs adaptive 6.14% (0.82). Scale (`tracemalloc` on): 50→500 accounts 2.5→23.6 s, linear, 15.6 MB peak.

## 7. Trade-Off Analysis & Scalability Limits

At 10× (linear in accounts × days) the bottlenecks are the single-threaded loop, repeated `Portfolio.value()` calls, post-trade replay and in-memory audit. **Proposed (not implemented):** shard accounts across worker processes, cache per-account-day NAV, vectorise valuation, stream audit events to an append-only store with chain anchors. **Known limitation:** market drift can leave a weight over a limit and the gate blocks any trade leaving a limit breached, so a risk-reducing exemption for de-risking sells is next.

## 8. AI Assistance Audit Log (Mandatory)

Claude Sonnet 5.5 assisted with the API, web UI, fuzzer, hash chain, tests and documentation. [Add any other tools, contributors and the base engine's origin.] Three verified flaws diagnosed and fixed:
1. **Non-atomic execution:** the fuzzer's mutation test crashed with `execution invariant violated`: `ExecutionAgent` mutated state *before* its safety check, risking a half-updated account. Fixed by computing post-trade state first and committing only if valid, else returning an `EXECUTION_GUARD` rejection.
2. **Override semantics:** the first `min_cash` override could loosen a mandate. Fixed to tighten-only (`max` for cash, `min` for equity cap), with a test.
3. **Stale docs:** README figures (3,243 rejections, 5.75%) disagreed with actual output (50, 6.14%); replaced with measured numbers.