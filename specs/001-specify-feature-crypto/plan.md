1) Summary & Assumptions

Summary
- Convert the DVOL crypto spec into a testable engineering plan that produces production-ready signals (1d/7d/14d absolute ΔDVOL points) and notebook-driven reports/artifacts.
- Architecture: ingest multiple vendor feeds → normalized feature store (per-asset/date) → model training (baselines + LSTM) → walk-forward backtest → produce signal JSON + HTML report.
- Notebook-first UX: `notebooks/vol-iv-signal.ipynb` is the operator surface; headless runs use papermill for CI and scheduled jobs; artifacts written to `/data/artifacts/{date}/`.
- DoD: reported metrics and Sharpe/Drawdown/Hit-rate must be computed net of Base costs and verified by unit and integration tests.

Assumptions
- All timestamps are normalized to UTC for ingest, joins, labeling, and as-of timestamps. If vendors supply local-zone times, ingestion converts to UTC.
- Vendor provides net_vega either directly or via per-maturity greeks that we can aggregate daily. If vendor `net_vega` semantics differ, the aggregation method below is used as fallback.
- Horizons are fixed to 1d, 7d, 14d and targets are absolute ΔDVOL points per spec. Any deviation must be explicitly approved.
- Default hyperparameters (window=60d, ensemble N=5, τ defaults) are placeholders to unblock implementation and will be tuned during validation.

2) Architecture (logical + technical)

ASCII architecture (data flow)
ingest (vendors) -> raw lake (parquet) -> normalization ETL -> feature store (feature_daily.parquet) -> model training & validation -> walk-forward backtest -> signal generator -> artifacts (signal.json, report.html)
/notebooks/vol-iv-signal.ipynb (operator)
                              └──> model registry / artifacts

Tech choices (rationale)
- Python 3.11 — modern runtime with performance and library support.
- pandas (+ optional polars for heavy ETL) — pandas as default for familiarity; polars for speed if needed.
- LightGBM + PyTorch (or Keras) — LightGBM for baselines, PyTorch for LSTM/ensembles and uncertainty methods.
- MLflow or W&B — experiment tracking and model registry; MLflow preferred for self-hosted reproducibility.
- Parquet on disk — columnar storage with explicit schema and fast IO.
- UTC time discipline — standardize all timestamps to UTC.

Execution: notebook-driven primary interface
- Primary operator surface: `notebooks/vol-iv-signal.ipynb` (paired with `vol-iv-signal.py` via jupytext).
- Headless runs: papermill to parameterize and run notebooks in CI/cron; nbconvert to produce `report.html`.

Secrets & config
- Pattern: `.env` local dev fallback; production secrets provided by a secrets manager (AWS Secrets Manager, Vault) and injected as env vars.
- Priority: process env vars > secrets manager > `.env`.
- Expected env keys: `VENDOR_API_KEY`, `MLFLOW_TRACKING_URI`, `WANDB_API_KEY`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`.

3) Data Contracts (schemas & cut-off rules)

General cut-off discipline
- All timestamps normalized to UTC. Daily as-ofs use UTC midnight for partitioning; label horizons computed using exact asof_utc timestamps with no lookahead.
- Join keys: (`asset_symbol`, `asof_date_utc`) for daily aggregates. For intraday joins use (`asset_symbol`, asof_utc rounded to feed granularity).

Table specs
- raw_dvol
  - asof_utc: timestamp (UTC)
  - asset_symbol: string
  - dvol_index: float
  - source: string
  - provenance: struct
  - confidence: float (optional)

- raw_options_greeks
  - asof_utc: timestamp (UTC)
  - asset_symbol: string
  - contract_id: string (optional)
  - expiry: date
  - strike: float
  - delta, vega, gamma, theta: float
  - implied_vol: float
  - mid_price, bid, ask: float
  - source, provenance

- raw_funding
  - asof_utc: timestamp
  - asset_symbol: string
  - funding_rate: float
  - funding_index: float
  - source, provenance

- raw_ohlcv
  - asof_utc: timestamp (period end, UTC)
  - asset_symbol: string
  - open, high, low, close: float
  - volume: float (USD or base; must be declared in provenance)
  - source, provenance

- raw_onchain
  - asof_utc: timestamp
  - asset_symbol: string
  - metric_name: string
  - metric_value: float
  - provenance

feature_daily (one row per asset-date)
- asset_symbol: string
- asof_date_utc: date (YYYY-MM-DD)
- features: struct or flattened numeric columns
- imputation_flags: struct (feature_name: bool)
- provenance: struct (feeds_used, last_updated_utc)
- net_vega: float (daily aggregated)
- net_vega_zscore_5d: float
- net_vega_per_usd_volume: float
- dvol_close: float
- target_1d_abs_dvol: float
- target_7d_abs_dvol: float
- target_14d_abs_dvol: float
- version: string

Net Vega handling
- Prefer vendor `net_vega` daily if provided. Otherwise compute: sum(vega_i * sign_i) across option surface at snapshot and aggregate to daily per-asset.
- Compute net_vega_zscore_5d = (net_vega - mean_5d) / std_5d and per-usd-volume scaling: net_vega / (usd_volume_24h + eps).

Cut-off & join rules summary
- Daily features join on (`asset_symbol`, `asof_date_utc`); labels computed strictly after asof_utc + horizon with no access to future data.

ETL: CryptoDataDownload API mapping
- Source: CryptoDataDownload public endpoints (see `CryptoDataDownloadAPI.txt`). Fetch strategy is daily EOD snapshot with retries and schema validation.
- Endpoint → raw table mapping (store raw response as parquet for provenance):
   - `/v1/data/ohlc/deribit/volatility` -> `raw_dvol` (DVOL index per asset/date). Map `date`/`unix` → `asof_utc`, `symbol`→`asset_symbol`, `close`→`dvol_index`.
   - `/v1/data/summary/deribit/options/greeks/maturities/` -> `raw_options_greeks` (per-maturity net_vega, usd_volume). Fields: `date`, `underlying`→`asset_symbol`, `maturity`, `net_vega`, `usd_volume`.
   - `/v1/data/ohlc/deribit/futures/` -> `raw_ohlcv` for futures/spot series; map `date`/`unix`, `symbol`, OHLCV, `base_volume`/`volume_usd` as provenance declares.
   - `/v1/data/summary/blockchain/blocks/` -> `raw_onchain` (on-chain summaries: total_transactions, hashrate, avg_gas, etc.). Map `date`→`asof_utc`, `symbol`→`asset_symbol` where applicable.
   - `/v1/data/ohlc/deribit/options/` -> contract-level options OHLCV (optional detailed ingestion for enrichment).

- Ingest policy & schedule:
   - Default daily run time: 00:10 UTC (configurable). This gives vendors time to publish end-of-day aggregates while ensuring deterministic as-of cut-off.
   - If endpoint latency is observed, adjust fetch window or add second-attempt at 00:30 UTC. Use exponential backoff (max 3 retries) for transient errors.
   - Store raw responses under `data/raw/cryptodatadownload/{feed}/YYYY/MM/DD/{timestamp}.{json|csv}` and also write canonical Parquet with explicit schema to `data/raw/parquet/cryptodatadownload/{feed}/asof_date=YYYY-MM-DD/`.

- Net Vega aggregation rules (implementation detail):
   - Group `/greeks/maturities/` records by `date` and `underlying` and compute `net_vega_total = sum(net_vega)` across maturities for that date and underlying.
   - Compute `net_vega_zscore_5d` and `net_vega_per_usd_volume` using the aggregated `net_vega_total` and `usd_volume` fields (use small epsilon to avoid div-by-zero).
   - Persist both per-maturity raw rows and aggregated daily row for provenance: aggregated rows go into `feature_daily.net_vega` and raw maturities remain in provenance store.

- Validation & health
   - On each fetch, validate required fields exist and types match schema. If an endpoint returns empty or malformed results for the current as-of date, set imputation flags for all affected features and write a health JSON: `data/artifacts/health/{date}/cryptodatadownload.json` with status=DEGRADED and missing_feeds list.
   - For critical missing feeds (DVOL or greeks), pipeline marks the day as no-trade (fail-closed) and records the reason in the health JSON and report.


4) Modeling Plan

Targets & loss
- Targets: absolute ΔDVOL points for horizons 1d, 7d, 14d (spec-mandated).
- Loss: MAE for point forecasts; consider Huber for robustness. For probabilistic heads use NLL or quantile/pinball loss.

Baselines
- HAR-style historical averages (1d/5d/22d), Lasso (regularized linear), LightGBM (fast non-linear baseline).

Primary sequence model
- LSTM (PyTorch preferred) or simple Transformer encoder.
- Input windows: default 60 days (experiment with 30/90).
- Multitask head predicting 1d/7d/14d absolute ΔDVOL.
- Loss: weighted MAE across horizons; tune weights by downstream net P&L sensitivity.

Uncertainty
- Ensembles (N=5) + MC Dropout; produce predictive std and quantiles; calibrate on validation fold via isotonic regression if needed.

Cross-validation & walk-forward
- Expanding-window walk-forward; initial experiments with a static split (train/val/test) then monthly rolling retrain for production.
- Fit scalers/encoders on training-only per fold and persist for reproducibility. Deterministic seeds: seed_base + fold_idx.

Saved outputs per fold
- models/{model_name}/fold_{i}/model.pt
- scaler.pkl, encoder.pkl
- metrics.json (MAE, net-P&L metrics)
- predictions.csv (asset, asof_date, pred_{h}, pred_std_{h})

5) Backtest & Trade Mapping

DVOL futures mapping
- Thresholds τ per horizon (hyperparameters). Initial defaults: τ_1d=0.5, τ_7d=1.5, τ_14d=2.5 (points).
- Signal -> trade: predicted_points > τ -> long; predicted_points < -τ -> short; otherwise no trade.

Cost model & execution
- Costs expressed in DVOL index points (per spec): spread+slippage, funding, fees. Apply costs at entry and exit; funding applied per day held.
- Liquidity filters: require 24h USD volume and open interest thresholds to allow trades; otherwise widen slippage and reduce size.

Risk guardrails
- Position caps: contract cap, max net vega, daily notional cap (fraction of 24h volume).
- Triggers: extreme funding, on-chain anomalies, or data failure → halve sizing or stop new entries.

Backtest mechanics
- Realistic execution with randomized slippage drawn from distribution, daily funding cost application, and scenario sensitivity (Best/Base/Conservative).

6) Interface & Deliverables (Notebook-driven)

Notebook contract
- Notebook: `notebooks/vol-iv-signal.ipynb` (paired via jupytext).
- Top parameter cell: run_date, run_mode (interactive|batch), model_id, cost_scenario (Best|Base|Conservative), output_dir (absolute), seed.
- Restart & Run All must be deterministic for same seed and inputs.

Artifacts
- Signal JSON: `/data/artifacts/{date}/signal.json`
  - version: string
  - generated_at_utc: ISO-8601
  - asof_utc: ISO-8601
  - asset: string
  - horizon_days: integer
  - predicted_points: float
  - tau: float
  - confidence: float
  - model_id: string
  - ensemble_std: float
  - provenance: {model_version, features_version, feeds: []}
  - recommended_action: long|short|none
  - recommended_size: float

- Report HTML: `/data/artifacts/{date}/report.html` produced via nbconvert.

Headless example (documentation only)
- papermill notebooks/vol-iv-signal.ipynb data/artifacts/{date}/vol-iv-signal-output.ipynb -p run_date 2025-09-11 -p run_mode batch -p model_id best
- nbconvert --to html data/artifacts/{date}/vol-iv-signal-output.ipynb --output data/artifacts/{date}/report.html

7) File/Folder Layout (scaffold only; no code yet)

Repository root: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev

- notebooks/vol-iv-signal.ipynb (paired with vol-iv-signal.py via jupytext)
- src/etl/{dvol.py, options.py, funding.py, onchain.py, ohlcv.py}
- src/features/{build_features.py, validators.py}
- src/models/{baselines.py, lstm.py, utils.py}
- src/backtest/{dvol_futures.py, costs.py, metrics.py}
- src/interface/{signal_schema.py, write_signal.py}
- tests/{unit/, integration/, nb/}
- data/{raw/, features/, artifacts/}
- requirements.txt (or pyproject.toml)
- README.md

8) Test Strategy & Acceptance Mapping

Unit tests
- feature_math tests (rolling windows, z-score, net_vega aggregation)
- leakage checks (no future columns)
- signal JSON schema validator

Integration tests
- Synthetic week E2E: create synthetic option/ohlcv feeds for one week, run headless notebook, assert `signal.json` schema and deterministic outputs with fixed seed.

Notebook tests
- papermill parameterized run against mocked/synthetic data and assert artifact presence.

FR → Tests mapping
- FR-001 (targets are absolute ΔDVOL 1/7/14) → test_targets_unit
- FR-002 (cost scenarios applied net) → test_costs_integration
- FR-003 (net_vega aggregation) → test_net_vega_aggregation_unit
- FR-004 (notebook primary interface & headless parity) → test_notebook_papermill_nb
- FR-005 (provenance & imputation flags) → test_feature_provenance_unit
- FR-006 (risk guardrails enforcement) → test_risk_guards_unit + test_risk_guards_integration
- FR-007 (walk-forward no leakage) → test_walkforward_leakage_unit
- FR-008 (signal JSON schema + provenance) → test_signal_schema_unit + integration E2E

DoD alignment
- DoD requires Sharpe/DD/Hit-rate computed net of Base costs on hold-out. Integration tests must assert metrics are computed net of Base costs and stored with artifacts.

9) Delivery Plan (incremental)

Milestone 1: ETL + feature_daily + data quality gates
- Outputs: ingestion scripts, `data/features/feature_daily/`, schema, validators, unit tests.
- Owner: Data Engineer
- Exit criteria: feature_daily available for sample assets, validators pass, unit tests green.

Milestone 2: baselines + walk-forward scaffold + metrics
- Outputs: HAR/Lasso/LightGBM baselines, walk-forward harness, metrics.json per fold.
- Owner: ML Engineer
- Exit criteria: baselines reproducible, walk-forward run for sample period, integration synthetic test passes.

Milestone 3: LSTM + uncertainty + model registry
- Outputs: LSTM training, ensembles/MC dropout, model registry entries.
- Owner: ML Engineer
- Exit criteria: LSTM produces calibrated uncertainty, saved artifacts, registry entry.

Milestone 4: backtest with cost scenarios + risk guardrails
- Outputs: backtest engine, cost models, risk guardrails, scenario reports.
- Owner: Quant/Trader + ML Engineer
- Exit criteria: backtest runs with Base/Best/Conservative; DoD metrics computed net of Base costs.

Milestone 5: notebook polish + papermill CI + artifacts
- Outputs: notebook with param cell, CI job, artifacts (`signal.json`, `report.html`).
- Owner: ML Engineer + DevOps
- Exit criteria: notebook headless CI runs and artifacts validated.

10) Risks & Mitigations

- Data lateness / missing feeds: fail-closed (no new trades) and publish health JSON; send alerts and fallback to previous-day features if safe.
- Thin liquidity: enforce filters, widen slippage, reduce size, or avoid trading; log and alert.
- Overfitting & leakage: baseline scoreboard, strict per-fold scalers, leakage unit tests, bootstrap CIs.
- Vendor schema changes: ingest validators, schema versioning, automated alerts.
- Model drift: scheduled retraining, monitoring, rollback to last-known-good model.
- Secrets leakage: do not store secrets in repo; use secrets manager and env injection.

11) Open Questions

- Does vendor provide daily aggregated `net_vega` or only per-maturity greeks? Default: implement per-maturity aggregation and accept vendor `net_vega` as canonical when present.
- Are numeric Base/Best/Conservative cost values provided elsewhere in the spec? Default: use spec-provided Base values; if missing, use exchange mid-spread + 0.1 pts as a placeholder.
- Are DVOL futures available for every asset? Default: map to nearest liquid DVOL future; if missing, document and consider synthetic replication.

Defaults to unblock
- Input window: 60 days; ensemble size: 5; τ defaults [0.5,1.5,2.5] for horizons [1,7,14]; Base cost scenario used for DoD and acceptance tests.

Paths referenced (absolute)
- Repo root: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev
- Spec source: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/specs/001-specify-feature-crypto/spec.md
- This plan target path: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/specs/001-specify-feature-crypto/plan.md

End of plan# Implementation Plan: [FEATURE]

**Branch**: `[###-feature-name]` | **Date**: [DATE] | **Spec**: [link]
**Input**: Feature specification from `/specs/[###-feature-name]/spec.md`

## Execution Flow (/plan command scope)
```
1. Load feature spec from Input path
   → If not found: ERROR "No feature spec at {path}"
2. Fill Technical Context (scan for NEEDS CLARIFICATION)
   → Detect Project Type from context (web=frontend+backend, mobile=app+api)
   → Set Structure Decision based on project type
3. Evaluate Constitution Check section below
   → If violations exist: Document in Complexity Tracking
   → If no justification possible: ERROR "Simplify approach first"
   → Update Progress Tracking: Initial Constitution Check
4. Execute Phase 0 → research.md
   → If NEEDS CLARIFICATION remain: ERROR "Resolve unknowns"
5. Execute Phase 1 → contracts, data-model.md, quickstart.md, agent-specific template file (e.g., `CLAUDE.md` for Claude Code, `.github/copilot-instructions.md` for GitHub Copilot, or `GEMINI.md` for Gemini CLI).
6. Re-evaluate Constitution Check section
   → If new violations: Refactor design, return to Phase 1
   → Update Progress Tracking: Post-Design Constitution Check
7. Plan Phase 2 → Describe task generation approach (DO NOT create tasks.md)
8. STOP - Ready for /tasks command
```

**IMPORTANT**: The /plan command STOPS at step 7. Phases 2-4 are executed by other commands:
- Phase 2: /tasks command creates tasks.md
- Phase 3-4: Implementation execution (manual or via tools)

## Summary
[Extract from feature spec: primary requirement + technical approach from research]

## Technical Context
**Language/Version**: [e.g., Python 3.11, Swift 5.9, Rust 1.75 or NEEDS CLARIFICATION]  
**Primary Dependencies**: [e.g., FastAPI, UIKit, LLVM or NEEDS CLARIFICATION]  
**Storage**: [if applicable, e.g., PostgreSQL, CoreData, files or N/A]  
**Testing**: [e.g., pytest, XCTest, cargo test or NEEDS CLARIFICATION]  
**Target Platform**: [e.g., Linux server, iOS 15+, WASM or NEEDS CLARIFICATION]
**Project Type**: [single/web/mobile - determines source structure]  
**Performance Goals**: [domain-specific, e.g., 1000 req/s, 10k lines/sec, 60 fps or NEEDS CLARIFICATION]  
**Constraints**: [domain-specific, e.g., <200ms p95, <100MB memory, offline-capable or NEEDS CLARIFICATION]  
**Scale/Scope**: [domain-specific, e.g., 10k users, 1M LOC, 50 screens or NEEDS CLARIFICATION]

## Constitution Check
*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

**Simplicity**:
- Projects: [#] (max 3 - e.g., api, cli, tests)
- Using framework directly? (no wrapper classes)
- Single data model? (no DTOs unless serialization differs)
- Avoiding patterns? (no Repository/UoW without proven need)

**Architecture**:
- EVERY feature as library? (no direct app code)
- Libraries listed: [name + purpose for each]
- CLI per library: [commands with --help/--version/--format]
- Library docs: llms.txt format planned?

**Testing (NON-NEGOTIABLE)**:
- RED-GREEN-Refactor cycle enforced? (test MUST fail first)
- Git commits show tests before implementation?
- Order: Contract→Integration→E2E→Unit strictly followed?
- Real dependencies used? (actual DBs, not mocks)
- Integration tests for: new libraries, contract changes, shared schemas?
- FORBIDDEN: Implementation before test, skipping RED phase

**Observability**:
- Structured logging included?
- Frontend logs → backend? (unified stream)
- Error context sufficient?

**Versioning**:
- Version number assigned? (MAJOR.MINOR.BUILD)
- BUILD increments on every change?
- Breaking changes handled? (parallel tests, migration plan)

## Project Structure

### Documentation (this feature)
```
specs/[###-feature]/
├── plan.md              # This file (/plan command output)
├── research.md          # Phase 0 output (/plan command)
├── data-model.md        # Phase 1 output (/plan command)
├── quickstart.md        # Phase 1 output (/plan command)
├── contracts/           # Phase 1 output (/plan command)
└── tasks.md             # Phase 2 output (/tasks command - NOT created by /plan)
```

### Source Code (repository root)
```
# Option 1: Single project (DEFAULT)
src/
├── models/
├── services/
├── cli/
└── lib/

tests/
├── contract/
├── integration/
└── unit/

# Option 2: Web application (when "frontend" + "backend" detected)
backend/
├── src/
│   ├── models/
│   ├── services/
│   └── api/
└── tests/

frontend/
├── src/
│   ├── components/
│   ├── pages/
│   └── services/
└── tests/

# Option 3: Mobile + API (when "iOS/Android" detected)
api/
└── [same as backend above]

ios/ or android/
└── [platform-specific structure]
```

**Structure Decision**: [DEFAULT to Option 1 unless Technical Context indicates web/mobile app]

## Phase 0: Outline & Research
1. **Extract unknowns from Technical Context** above:
   - For each NEEDS CLARIFICATION → research task
   - For each dependency → best practices task
   - For each integration → patterns task

2. **Generate and dispatch research agents**:
   ```
   For each unknown in Technical Context:
     Task: "Research {unknown} for {feature context}"
   For each technology choice:
     Task: "Find best practices for {tech} in {domain}"
   ```

3. **Consolidate findings** in `research.md` using format:
   - Decision: [what was chosen]
   - Rationale: [why chosen]
   - Alternatives considered: [what else evaluated]

**Output**: research.md with all NEEDS CLARIFICATION resolved

## Phase 1: Design & Contracts
*Prerequisites: research.md complete*

1. **Extract entities from feature spec** → `data-model.md`:
   - Entity name, fields, relationships
   - Validation rules from requirements
   - State transitions if applicable

2. **Generate API contracts** from functional requirements:
   - For each user action → endpoint
   - Use standard REST/GraphQL patterns
   - Output OpenAPI/GraphQL schema to `/contracts/`

3. **Generate contract tests** from contracts:
   - One test file per endpoint
   - Assert request/response schemas
   - Tests must fail (no implementation yet)

4. **Extract test scenarios** from user stories:
   - Each story → integration test scenario
   - Quickstart test = story validation steps

5. **Update agent file incrementally** (O(1) operation):
   - Run `/scripts/update-agent-context.sh [claude|gemini|copilot]` for your AI assistant
   - If exists: Add only NEW tech from current plan
   - Preserve manual additions between markers
   - Update recent changes (keep last 3)
   - Keep under 150 lines for token efficiency
   - Output to repository root

**Output**: data-model.md, /contracts/*, failing tests, quickstart.md, agent-specific file

## Phase 2: Task Planning Approach
*This section describes what the /tasks command will do - DO NOT execute during /plan*

**Task Generation Strategy**:
- Load `/templates/tasks-template.md` as base
- Generate tasks from Phase 1 design docs (contracts, data model, quickstart)
- Each contract → contract test task [P]
- Each entity → model creation task [P] 
- Each user story → integration test task
- Implementation tasks to make tests pass

**Ordering Strategy**:
- TDD order: Tests before implementation 
- Dependency order: Models before services before UI
- Mark [P] for parallel execution (independent files)

**Estimated Output**: 25-30 numbered, ordered tasks in tasks.md

**IMPORTANT**: This phase is executed by the /tasks command, NOT by /plan

## Phase 3+: Future Implementation
*These phases are beyond the scope of the /plan command*

**Phase 3**: Task execution (/tasks command creates tasks.md)  
**Phase 4**: Implementation (execute tasks.md following constitutional principles)  
**Phase 5**: Validation (run tests, execute quickstart.md, performance validation)

## Complexity Tracking
*Fill ONLY if Constitution Check has violations that must be justified*

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| [e.g., 4th project] | [current need] | [why 3 projects insufficient] |
| [e.g., Repository pattern] | [specific problem] | [why direct DB access insufficient] |


## Progress Tracking
*This checklist is updated during execution flow*

**Phase Status**:
- [ ] Phase 0: Research complete (/plan command)
- [ ] Phase 1: Design complete (/plan command)
- [ ] Phase 2: Task planning complete (/plan command - describe approach only)
- [ ] Phase 3: Tasks generated (/tasks command)
- [ ] Phase 4: Implementation complete
- [ ] Phase 5: Validation passed

**Gate Status**:
- [ ] Initial Constitution Check: PASS
- [ ] Post-Design Constitution Check: PASS
- [ ] All NEEDS CLARIFICATION resolved
- [ ] Complexity deviations documented

---
*Based on Constitution v2.1.1 - See `/memory/constitution.md`*

### Addendum: Funding ETL Details (CryptoDataDownload)

Endpoint and mapping
- Vendor endpoint: Deribit funding/interest summary (see `CryptoDataDownloadAPI.txt`), returning `symbol`, `date|unix`, `interest_8h`, `interest_1h`, `index_price`, `prev_index_price` for instruments like `BTC-PERPETUAL`, `ETH-PERPETUAL`.
- Map to `raw_funding`:
  - `asof_utc`: from `date|unix` (UTC-normalized)
  - `asset_symbol`: from `symbol`
  - `funding_rate_8h`: from `interest_8h`
  - `funding_rate_1h`: from `interest_1h` (optional)
  - `funding_index`: from `index_price`

Aggregation & features
- Daily funding rate: `funding_rate = sum(funding_rate_8h over UTC day)`; retain raw intervals for audits.
- Optional `funding_zscore_5d` for extreme detection in risk guardrails.

Cut-off & health
- Funding is considered non-critical; missing funding for a date triggers imputation (`0.0`), an imputation flag in `feature_daily`, and a DEGRADED entry in `data/artifacts/health/{date}/cryptodatadownload.json`.

Tasks alignment
- Update T010 to include `src/etl/funding.py` with `fetch(asof_date, out_dir)` and `to_parquet(out_dir)` plus schema validation and retries.
