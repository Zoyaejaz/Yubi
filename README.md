# InvestFlow

**Deterministic, Policy-Aware, Multi-Agent Autonomous Portfolio Management with Independent Compliance Verification**

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/Runtime%20Dependencies-0-brightgreen?style=flat-square)](#technology-stack)
[![Tests](https://img.shields.io/badge/Tests-27%20passing-brightgreen?style=flat-square)](#testing)
[![Executed Breaches](https://img.shields.io/badge/Executed%20Breaches-0-brightgreen?style=flat-square)](#reference-results)
[![Docker](https://img.shields.io/badge/Docker-Supported-2496ED?style=flat-square)](https://docs.docker.com/)

---

## Overview

InvestFlow is a simulated asset-management system that autonomously manages **50 independent client portfolios over a two-year horizon (504 trading days)** while guaranteeing **zero executed compliance breaches and zero unsuitable trades**.

Every client has a machine-readable Investment Policy Statement (IPS) covering permitted asset classes, equity cap, single-asset and issuer caps, minimum cash, order-size limit, and a ban on leverage and short selling. Portfolio agents *propose* trades; only an independent, fail-closed compliance gate can *authorise* them, and only the execution agent can change account state. Every decision is re-verified after the fact by a separately written rule oracle, a ledger replay, and a hash-chained audit log.

> **Scope:** InvestFlow is a simulation on seeded synthetic market data. It never connects to a brokerage or moves real money. "Zero breaches" means zero *executed* trades that violate the encoded policies.

**Intended Use Cases:**
- Demonstrating safe autonomous portfolio management where recommendation, authorisation and execution are strictly separated.
- Stress-testing policy engines with adversarial order flow, market shocks and live constraint changes.
- Auditable, reproducible portfolio simulation (same seed produces an identical audit trail).

---

## Key Features

- **Multi-Agent Portfolio Management:** One isolated agent per account (cash, holdings, IPS, history), a shared market-intelligence agent, a policy-aware optimizer, a compliance agent, an execution agent and an audit agent, coordinated by a master orchestrator.
- **Policy-Aware Optimization and Rebalancing:** Risk-profile-specific target weights (conservative, balanced, growth), drift-band triggered rebalancing, liquidity-aware order sizing, sells before buys.
- **Independent Fail-Closed Compliance Gate:** Projects the full post-trade portfolio (fees included) and checks eligibility, restricted assets, order size, liquidity, cash, leverage, shorting, single-asset, issuer, equity and minimum-cash limits. Missing or invalid data rejects the order.
- **Atomic, Idempotent Execution:** Post-trade state is computed before commit, duplicate order ids never fill twice, and a rejected order leaves cash and holdings untouched.
- **Defence in Depth Verification:** A second rule oracle replays every fill, reconciles the rebuilt cash/holdings ledger against final state, and a SHA-256 hash chain makes the audit log tamper-evident.
- **Adversarial Invariant Fuzzer:** Thousands of hostile orders (oversized, short, stale-priced, wrong-client, zero-quantity, restricted, duplicate) checked against the oracle, with a mutation test proving the fuzzer fails when the gate is broken.
- **Market Scenarios and Stress Tests:** Baseline, equity crash, interest-rate shock, credit downgrade, liquidity crisis and sudden withdrawal replays, plus instant shocks on live books.
- **Live Constraint Changes:** Tighten-only overrides for fees, minimum cash and equity cap, available from both the UI and the API.
- **Risk Analytics:** Time-weighted return, annualised return, volatility, Sharpe, historical and parametric VaR/CVaR, maximum drawdown, turnover and fees.
- **Control Room Web UI:** Dependency-free single-page app with an overview dashboard, account drill-down, compliance lab, stress tests, audit explorer and fuzzer runner.

---

## UI Preview

Views available in the Control Room (`http://localhost:8000`):
- **Overview:** Executed-breach banner, NAV / return / Sharpe / drawdown KPIs, growth chart vs an equal-weight market index with regime bands, rejection reasons, profile comparison and static / monthly / adaptive strategy comparison.
- **Accounts:** Sortable, filterable table of all accounts. Drill-down shows growth and drawdown charts, allocation donut, holdings with unrealised P&L, policy-limit gauges, VaR/CVaR, executed orders, rejections and the full IPS.
- **Compliance Lab:** Dry-run any order through the real compliance gate with optional live rule overrides. Shows every blocking rule and the before/after cash, equity and asset weights. Nothing is executed.
- **Stress & Scenarios:** Instant shocks (equity crash, +100 bp rates, credit event, stagflation, liquidity crunch) on current books and full replays of all six scenarios with re-audit.
- **Audit Trail:** Filterable decision log with per-event hashes, chain verification and a tamper simulation that pinpoints the edited event.
- **Invariants:** Adversarial fuzzer runner and an invariant, enforcement and proof table.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Core Engine** | Python 3.11, standard library only (`dataclasses`, `random`, `hashlib`) |
| **API** | `http.server.ThreadingHTTPServer`, JSON, thread-safe LRU cache of simulation runs |
| **Frontend** | Vanilla JavaScript (ES2020), hand-built SVG charts, CSS variables (light/dark), no build step, no CDN |
| **Verification** | Independent rule oracle, ledger-replay auditor, SHA-256 hash chain, adversarial fuzzer |
| **Legacy dashboard** | Streamlit (optional, `src/dashboard.py`) |
| **Testing** | `unittest` (27 tests including live HTTP tests) |
| **DevOps** | Dockerfile (pinned `python:3.11.11-slim-bookworm`, tests run at build time), Makefile |

Nothing is installed at build or run time: the engine, API and UI are pure standard library, so builds are fully reproducible.

---

## Architecture

```mermaid
flowchart LR
    Browser["Browser (Control Room SPA)"] -->|"/api/*"| Server["HTTP Server (server.py)"]
    Server --> Service["SimulationService (LRU cache, analytics)"]
    Service --> Sim["Master Orchestrator (simulation.py)"]
    Sim --> Market["Market Intelligence Agent"]
    Sim --> Opt["Portfolio Optimizer"]
    Opt -->|"trade proposals"| Gate{"Independent Compliance Gate"}
    Gate -->|"approved"| Exec["Execution Agent (atomic, idempotent)"]
    Gate -->|"rejected + reason"| Audit
    Exec --> Ledger["Per-account Ledger"]
    Exec --> Audit["Audit Log (SHA-256 chained)"]
    Audit --> Verify["Verification: rule oracle, ledger replay, fuzzer"]
```

### Simulation Loop (one trading day)

```mermaid
flowchart TD
    START([Start Simulation]) --> ORCH["Master Orchestrator<br/>simulation clock"]
    ORCH --> MARKET["Market Intelligence Agent<br/>prices, returns, volatility, regime"]
    MARKET --> SNAP["Immutable Daily Market Snapshot"]
    ORCH --> PROFILE["Client Profiles and IPS"]
    PROFILE --> AGENTS["50 Isolated Portfolio Agents"]
    SNAP --> AGENTS
    AGENTS --> OPT["Portfolio Optimizer<br/>target weights, drift bands"]
    OPT --> PROP["Trade Proposals<br/>sells before buys"]
    PROP --> GATE{"Independent Compliance Gate"}
    GATE -->|approved| EXEC["Execution Agent"]
    GATE -->|rejected| REJ["Reject and record reason"]
    EXEC --> LEDGER["Ledger Update<br/>cash, holdings, fees"]
    LEDGER --> MON["Monitoring<br/>NAV, drawdown, cash-reserve warnings"]
    MON --> AUDIT["Hash-chained Audit Log"]
    REJ --> AUDIT
    AUDIT --> NEXT{"Next trading day?"}
    NEXT -->|yes| ORCH
    NEXT -->|no| DONE([Metrics, post-trade audit, fuzz])
```

### Account-Level Isolation

```mermaid
flowchart TD
    M["Shared Market Snapshot (read-only)"]
    M --> A1["Agent CLIENT_001"]
    M --> A2["Agent CLIENT_002"]
    M --> A3["Agent CLIENT_003"]
    M --> AN["Agent CLIENT_050"]
    A1 --> P1["Portfolio 001<br/>cash, holdings, IPS, history"]
    A2 --> P2["Portfolio 002<br/>cash, holdings, IPS, history"]
    A3 --> P3["Portfolio 003<br/>cash, holdings, IPS, history"]
    AN --> PN["Portfolio 050<br/>cash, holdings, IPS, history"]
    style P1 fill:#d1fae5,color:#065f46
    style P2 fill:#dbeafe,color:#1e40af
    style P3 fill:#fef3c7,color:#92400e
    style PN fill:#d1fae5,color:#065f46
```

All accounts read the same market snapshot, but portfolio state and decisions never cross account boundaries.

### Trade Lifecycle

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> VALIDATING
    VALIDATING --> REJECTED: any rule fails
    VALIDATING --> APPROVED: all rules pass
    APPROVED --> EXECUTING
    EXECUTING --> EXECUTED: atomic commit
    EXECUTING --> GUARD_REJECTED: execution guard fails
    REJECTED --> [*]
    GUARD_REJECTED --> [*]
    EXECUTED --> [*]
```

Rejection never touches account state.

**Separation of duties:**
- The optimizer can recommend but cannot authorise.
- The compliance gate can approve but cannot execute.
- The execution agent is the only component allowed to mutate cash and holdings.
- The verifiers are written independently of the gate, so a bug in one is caught by another.

---

## Core Engine

Located under `src/`:

- **Models and Profiles (`models.py`, `profiles.py`):** Immutable `Asset`, `Policy`, `ClientProfile`, `Order`, `ComplianceResult`, `AuditEvent`. Fifty clients are generated across conservative, balanced and growth mandates with differing caps and starting capital.
- **Market (`market.py`):** Seeded generator for 12 instruments across government bonds, corporate bonds, equities, gold, real assets and cash equivalents. Models drift, volatility, liquidity, a high-volatility window (days 160 to 189), a day-252 shock and scenario-specific shocks.
- **Optimizer (`optimizer.py`):** Scores eligible assets by drift minus a risk-profile-dependent volatility penalty, caps at the single-asset limit, reserves minimum cash, and emits sells before buys when drift exceeds the client band.
- **Compliance (`compliance.py`):** Projects the post-trade portfolio and returns every violated rule with a reason code.
- **Execution (`execution.py`):** Duplicate protection, fee accounting, weighted-average cost, atomic commit.
- **Verification (`invariants.py`, `audit.py`, `auditchain.py`, `fuzz.py`):** Rule oracle, post-trade replay with ledger reconciliation, hash-chained log, adversarial fuzzer.
- **Analytics (`metrics.py`, `stress.py`, `strategies.py`, `evaluate.py`):** Return and risk metrics, shock tests, strategy benchmarks, seed and scenario suites.

### Rebalancing Workflow

```mermaid
flowchart TD
    A["Client Portfolio"] --> B["Read IPS"]
    B --> C["Read Market Snapshot"]
    C --> D["Compute Current Weights"]
    D --> E["Compute Target Weights<br/>(eligible assets, risk-adjusted score, caps, cash reserve)"]
    E --> F["Measure Drift"]
    F --> G{"Drift above client band?"}
    G -->|no| H["Hold"]
    G -->|yes| I["Size order<br/>(liquidity, order-size cap, available cash)"]
    I --> J["Sort: sells first, then buys"]
    J --> K["Submit to Compliance Gate"]
```

### Compliance Gate

```mermaid
flowchart TD
    A["Order Proposal"] --> B{"Policy complete and client matches?"}
    B -->|no| R["Reject"]
    B -->|yes| C{"Price equals snapshot and asset known?"}
    C -->|no| R
    C -->|yes| D{"Quantity valid, notional and liquidity within limits?"}
    D -->|no| R
    D -->|yes| E{"Asset permitted and not restricted?"}
    E -->|no| R
    E -->|yes| F["Project post-trade cash and holdings (fees included)"]
    F --> G{"No negative cash, no unauthorised short?"}
    G -->|no| R
    G -->|yes| H{"Single-asset, issuer, equity and minimum-cash limits hold?"}
    H -->|no| R
    H -->|yes| OK["Approve"]
    R --> AUD["Audit: reason codes"]
    OK --> EX["Execution Agent"]
```

### Execution Sequence

```mermaid
sequenceDiagram
    participant O as Optimizer
    participant C as Compliance Gate
    participant E as Execution Agent
    participant L as Account Ledger
    participant A as Audit Log
    O->>C: Order proposal
    C->>C: Project post-trade portfolio
    alt approved
        C-->>E: Approved order
        E->>E: Duplicate-id check
        E->>E: Compute new cash and quantity, validate
        E->>L: Commit atomically
        E->>A: Record fill
    else rejected
        C->>A: Record rejection and reason codes
    end
```

**Formulation:**

```
NAV_t   = Cash_t + sum_i (q_i,t * P_i,t)
w_i,t   = q_i,t * P_i,t / NAV_t
Drift   = w_i,t - w_i,target
```

Rebalance when `|Drift|` exceeds the client's band. Metrics use cash-flow-adjusted time-weighted returns, 252-day annualisation, a zero risk-free rate for Sharpe, historical 95% CVaR and daily-NAV drawdown.

---

## Project Structure

```text
.
├── README.md  SUBMISSION.md  Dockerfile  Makefile  pyproject.toml  requirements.txt
├── src/
│   ├── cli.py            # Headless evaluator: simulation + audit + fuzz + chain hash
│   ├── server.py         # HTTP server: JSON API + static UI
│   ├── service.py        # Cached runs, analytics, what-if, scenarios, stress
│   ├── web/              # index.html, styles.css, app.js (frontend)
│   ├── models.py  profiles.py  market.py  optimizer.py
│   ├── compliance.py     # Independent fail-closed pre-trade gate
│   ├── execution.py      # Atomic, idempotent execution
│   ├── invariants.py     # Second, independent rule oracle
│   ├── audit.py          # Post-trade replay and ledger reconciliation
│   ├── auditchain.py     # SHA-256 hash-chained audit log
│   ├── fuzz.py           # Adversarial invariant fuzzer
│   ├── stress.py         # Instant shock tests on live books
│   ├── simulation.py  metrics.py  strategies.py  evaluate.py  dashboard.py
└── tests/
    ├── test_invariants.py   # Core compliance and execution invariants
    └── test_platform.py     # Fuzzer, hash chain, overrides, service, HTTP API
```

---

## Getting Started

### Option 1: One-Command Evaluation (Docker)

**Prerequisites:** Docker.

```bash
make run
# equivalent: docker build -t investflow . && docker run --rm investflow
```

The image build runs the full test suite. The container then simulates 50 accounts over 504 days, audits every fill, fuzzes 5,000 hostile orders and hashes the audit log, in about one second.

### Option 2: Web UI

```bash
make docker-ui     # Docker, then open http://localhost:8000
# or without Docker:
make ui            # PYTHONPATH=src python3 src/server.py --port 8000
```

### Option 3: Local, No Docker

**Prerequisites:** Python 3.11 or newer.

```bash
PYTHONPATH=src python3 src/cli.py --days 504 --seed 7 --clients 50
```

On Windows PowerShell:

```powershell
$env:PYTHONPATH="src"
python src/cli.py --days 504 --seed 7 --clients 50
```

**Expected output (abridged):**

```text
InvestFlow simulation complete: 50 accounts / 504 days
fills=515 rejected=50 post_trade_breaches=0 ledger_matches=True risk_warnings=267 ...
adversarial_fuzz orders=5000 fills=650 rejected=4350 invariant_violations=0
audit_chain events=1099 head=1b7784424c545ec2
```

### Other Commands

```bash
make test      # all 27 tests
make bench     # strategy benchmarks, adversarial scenarios, scale suite
PYTHONPATH=src python3 src/evaluate.py --seeds 1,2,3,4,5 --output report.csv
```

---

## Configuration

**CLI (`src/cli.py`):**

| Flag | Default | Description |
|---|---|---|
| `--days` | `504` | Trading days to simulate |
| `--clients` | `50` | Number of client accounts |
| `--seed` | `7` | Deterministic random seed |
| `--scenario` | `baseline` | `baseline`, `equity_crash`, `interest_rate_shock`, `credit_downgrade`, `liquidity_crisis`, `sudden_withdrawal` |

**Server (`src/server.py`):**

| Flag | Default | Description |
|---|---|---|
| `--host` | `127.0.0.1` | Bind address (use `0.0.0.0` inside Docker) |
| `--port` | `8000` | HTTP port |

**API run parameters (also exposed in the UI top bar):**

| Parameter | Range | Description |
|---|---|---|
| `days` | 30 to 1008 | Simulation length |
| `clients` | 1 to 250 | Number of accounts |
| `seed` | 0 to 2^31-1 | Random seed |
| `scenario` | see above | Market scenario |
| `cost_bps` | 0 to 100 | Override transaction cost (basis points) |
| `min_cash` | 0 to 0.5 | Raise minimum cash weight (tighten-only) |
| `equity_cap` | 0 to 1 | Lower equity cap (tighten-only) |

---

## REST API Documentation

All responses are JSON. Invalid input returns `400` with `{"error": ...}`, unknown resources `404`, and unexpected failures a generic `500` with no internals leaked.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Liveness check |
| `GET` | `/api/overview` | Headline KPIs, profile stats, growth series, regimes, rejection reasons, all accounts |
| `GET` | `/api/account/{client_id}` | Full account view: metrics, allocation, limit usage, VaR/CVaR, orders, events, IPS |
| `GET` | `/api/audit` | Paginated audit events (`client`, `type`, `code`, `offset`, `limit`) |
| `GET` | `/api/audit/verify` | Verify the hash chain (`tamper=<index>` simulates an edit) |
| `POST` | `/api/whatif` | Dry-run an order through the real gate with optional overrides |
| `GET` | `/api/scenarios` | Replay all six scenarios with breach re-audit |
| `GET` | `/api/stress` | Instant shocks on current books |
| `GET` | `/api/strategies` | Static vs monthly vs adaptive rebalancing |
| `GET` | `/api/fuzz` | Run the adversarial fuzzer (`trials`, `seed`) |

**Example what-if request (`POST /api/whatif?days=504&seed=7&clients=50`):**

```json
{
  "client_id": "CLIENT_002",
  "asset_id": "EQ04",
  "side": "buy",
  "notional": 200000,
  "overrides": { "max_equity_weight": 0.40 },
  "restrict_asset": ""
}
```

Returns `approved`, every violated rule with its reason code, the order details and fee, and the before/after cash, equity and asset weights. The request never mutates any account.

**Request flow:**

```mermaid
sequenceDiagram
    participant U as Control Room (browser)
    participant S as HTTP Server
    participant V as SimulationService
    participant C as LRU Run Cache
    participant G as Compliance Gate
    U->>S: GET /api/overview?days&seed&clients&scenario
    S->>S: Validate and clamp parameters
    S->>V: overview(params)
    V->>C: lookup(params)
    alt cache miss
        V->>V: run simulation, post-trade audit, hash chain
        V->>C: store bundle
    end
    V-->>S: JSON payload
    S-->>U: 200 OK
    U->>S: POST /api/whatif
    S->>V: whatif(params, body)
    V->>G: validate(order) on a read-only account
    G-->>V: verdict and reasons
    V-->>U: approved or rejected, weights before and after
```

**Server hardening:** range-validated inputs, request body size cap, path-traversal-safe static serving, `X-Content-Type-Options: nosniff`, localhost bind by default.

---

## Verification Architecture

```mermaid
flowchart LR
    SIM["Simulation run"] --> LOG["Executed order log"]
    SIM --> FINAL["Final account state"]
    LOG --> REPLAY["Post-trade replay auditor"]
    ORACLE["Independent rule oracle<br/>(invariants.py)"] --> REPLAY
    REPLAY --> REBUILT["Rebuilt cash and holdings"]
    REBUILT --> RECON{"Ledger reconciles?"}
    FINAL --> RECON
    REPLAY --> VIOL["Per-fill violations (must be 0)"]
    FUZZ["Adversarial fuzzer<br/>hostile random orders"] --> GATE["Real compliance and execution path"]
    GATE --> ORACLE
    SIM --> CHAIN["SHA-256 audit chain"]
    CHAIN --> TAMPER{"Chain intact?"}
```

The gate, the replay auditor and the fuzzer's oracle are written independently, so one shared bug cannot silently pass all three.

## Invariants

| ID | Invariant | Enforced by | Proven by |
|---|---|---|---|
| INV-01 | No execution without approval | Execution runs only after compliance approves | Fuzzer, post-trade audit |
| INV-02 | Account isolation | Per-client portfolios, client-id check | Unit test, wrong-client fuzz |
| INV-03 | No negative cash | Fee-inclusive projected cash check | Fuzzer, simulation guard |
| INV-04 | No unauthorised shorts | Projected-holdings check | Fuzzer |
| INV-05 | Asset eligibility | Permitted classes and restricted list | Unit tests, oracle |
| INV-06 | Allocation bounds | Projected single-asset and equity limits | Oracle on every fill |
| INV-07 | Issuer concentration | Projected issuer exposure | Oracle on every fill |
| INV-08 | Minimum cash | Projected cash weight | Oracle on every fill |
| INV-09 | No duplicate fills | Order-id idempotency | Fuzzer replay |
| INV-10 | Atomic execution | State changes only after validation | Fuzzer state diff |
| INV-11 | Stale data blocks trading | Order price must equal snapshot price | Fuzzer, unit test |
| INV-12 | Auditability | Every decision logged and hash-chained | Chain verification |

---

## Testing

```bash
make test
# or
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

**27 tests passing** (Python 3.11 and 3.13), covering:
- **Core invariants:** deterministic replay, account isolation, negative cash, shorting, duplicate orders, concentration, restricted assets, missing policy, stale prices, compliance outage (fail-closed), fee reservation, weighted-average cost, and all market shocks with post-trade re-audit.
- **Adversarial fuzzing:** every fill is policy-clean under the independent oracle, and rejected orders never change state.
- **Fuzzer mutation test:** an approve-everything gate is detected, proving the fuzzer can fail.
- **Hash chain:** edit, insertion, deletion and reorder of audit events are all detected.
- **Overrides:** tighten-only semantics and breach-free tightened runs.
- **Service and HTTP:** what-if never mutates state, input validation, path traversal blocked, malformed bodies rejected.

---

## Reference Results

`python src/cli.py --days 504 --seed 7 --clients 50` (synthetic data, single thread):

| Metric | Result |
|---|---:|
| Accounts completed | 50 / 50 |
| Filled orders | 515 |
| Rejected orders | 50 (all `INSUFFICIENT_CASH`, minimum-cash projection) |
| Executed breaches (independent auditor) | **0** |
| Ledger reconciliation | Passed |
| Adversarial fuzz (5,000 hostile orders) | **0 violations** |
| Average return (time-weighted) | 6.1371% (3.017% annualised) |
| Average volatility / Sharpe | 3.6138% / 0.821 |
| Average 95% CVaR loss (daily) | 0.4776% |
| Average maximum drawdown | -3.3663% |
| Total fees | ₹23,311.82 |

| Profile | Avg Return | Sharpe | Avg Max Drawdown |
|---|---:|---:|---:|
| Conservative | 2.9991% | 0.721 | -2.6035% |
| Balanced | 7.6752% | 0.872 | -3.7222% |
| Growth | 7.8370% | 0.872 | -3.7985% |

Across 30 seeds and all six scenarios: zero breaches and zero ledger mismatches.

> Results are synthetic benchmark outputs, not predictions of live performance.

---

## Performance and Scalability

| Measurement | Result |
|---|---|
| Engine runtime (50 accounts, 504 days) | ~0.35 s |
| Full CLI incl. audit, fuzz and chain | ~0.65 s |
| API what-if latency (p50 / p99) | 0.02 ms / 0.05 ms |
| API account view latency (p50 / p99) | 11 ms / 13 ms |
| Scale suite, 50 to 500 accounts (tracemalloc on) | 2.5 s to 23.6 s, linear, 15.6 MB peak |

> Scale-suite times include `tracemalloc` overhead. Measurements are single-threaded, in-process.

**At 10x scale** the bottlenecks are the single-threaded account loop, repeated portfolio valuation, the post-trade replay and in-memory audit storage. Proposed remediation: shard accounts across worker processes (accounts are independent given a shared market snapshot), cache per-account-day NAV, vectorise valuation, and stream audit events to an append-only store with periodic chain anchors.

**Proposed 10x architecture:**

```mermaid
flowchart LR
    ORCH["Orchestrator"] --> SNAP["Shared market snapshot"]
    SNAP --> W1["Worker 1: accounts 1-125"]
    SNAP --> W2["Worker 2: accounts 126-250"]
    SNAP --> W3["Worker 3: accounts 251-375"]
    SNAP --> W4["Worker 4: accounts 376-500"]
    W1 --> STORE["Append-only audit store"]
    W2 --> STORE
    W3 --> STORE
    W4 --> STORE
    STORE --> ANCHOR["Periodic hash-chain anchors"]
    STORE --> VERIFY["Replay verifiers"]
```

---

## Engineering Decisions and Design Considerations

- **Deterministic rules instead of an LLM for authorisation:** Reproducibility and auditability over flexibility. The same seed always yields the same audit trail.
- **Independent verifiers:** The oracle, replay auditor and fuzzer are written separately from the gate, so correlated bugs are unlikely to pass unnoticed.
- **Fail-closed gate:** Missing or invalid data rejects a trade. This can block a valid trade, which is the safer failure mode.
- **Atomic execution:** Post-trade state is computed and validated before commit, so a failure can never leave a half-updated account.
- **Tighten-only overrides:** A live constraint change can make a mandate stricter but never looser.
- **Standard-library only:** No dependency risk and fully reproducible builds, at the cost of NumPy-level numeric speed.
- **Daily bars:** Efficient two-year evaluation, no intraday microstructure.
- **Known limitation:** Market drift can push a weight past a limit without any trade (shown as "passive drift" in the UI). Because the gate blocks any trade that leaves a limit breached, a risk-reducing exemption for de-risking sells is the natural next step.
