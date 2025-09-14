## Tasks: Crypto Volatility Forecasting & Trading (DVOL)

**Input**: Design documents from `/specs/001-specify-feature-crypto/`
**Prerequisites**: `plan.md` (required). `research.md`, `data-model.md`, `contracts/` are NOT present; tasks are generated from `plan.md` and `spec.md`.

Feature directory: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/specs/001-specify-feature-crypto

Checklist (requirements extracted from spec.md / plan.md)
- FR-001 ingest required feeds → covered by ETL tasks (T010)
- FR-002 freeze inputs / cut-off → validator tests & ETL (T004, T011)
- FR-003 produce 1d/7d/14d forecasts → models (T012, T013)
- FR-004 uncertainty estimates → model + ensemble tasks (T013)
- FR-005 signal JSON output → interface tasks (T014)
- FR-006 backtest & metrics → backtest tasks (T015)
- FR-007 risk guardrails → backtest + validators (T015, T011)
- FR-008 versioned artifacts + traceability → model & CI tasks (T012, T018)

Notes on available docs
- `plan.md` (present) — primary source for tech stack, file layout, entities, endpoints
- `spec.md` (present) — requirements, user stories, acceptance criteria
- `data-model.md` (missing) — entities inferred from plan (DVOL Index, Options Summary, Market Series, On-chain Summary, Feature Table)
- `contracts/` (missing) — no API contract files found; no contract-test tasks generated.

Task naming, ordering and rules used
- Numbered sequentially T001..T019
- Setup tasks first, then Tests (TDD), then Models/Services, then Endpoints/Integration, then Polish
- Mark `[P]` when the task can run in parallel with other tasks (different files, no shared-file conflicts)
- Exact absolute file paths included for each task

---

### Phase 1 — Setup

- T001 Create a pinned Python dependency manifest at repository root (requirements.txt) and list runtime/test deps.
  Path: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/requirements.txt
  Dependency notes: Python>=3.11, pandas, pyarrow, fastparquet (or pyarrow-only), polars (optional), lightgbm, torch, mlflow, papermill, nbconvert, jupyter, jupytext, pytest, black, isort, ruff, pre-commit
  Dependency output: file must be a single-line-per-package requirements.txt suitable for `pip install -r requirements.txt`.
  Dependencies: none

- T002 Create canonical source layout directories (scaffold files + __init__.py) per plan.
  Paths (create):
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/notebooks/
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/etl/
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/features/
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/backtest/
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/interface/
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/tests/unit/
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/tests/integration/
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/tests/nb/
  Purpose: scaffolding only; ensures subsequent tasks can create files at the listed paths.
  Dependencies: T001

- T003 [P] Configure code-quality tooling and developer git hooks: add `pyproject.toml` (black/isort/ruff) and `.pre-commit-config.yaml` at repo root.
  Paths:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/pyproject.toml
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/.pre-commit-config.yaml
  Rationale: ensures consistent formatting/linting for tests-then-implementation workflow.
  Dependencies: T001

---

### Phase 2 — Tests First (TDD)  ⚠️ These tests MUST be added and expected to fail before implementation

- T004 [P] Unit test: net_vega and funding aggregation (8h→daily) and rolling z-score
  Path: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/tests/unit/test_net_vega_aggregation.py
  Purpose: assert that given per-maturity greeks input, the ETL aggregator computes daily `net_vega_total`, `net_vega_zscore_5d`, and `net_vega_per_usdvol` exactly as specified in `plan.md`.
  Inputs: synthetic per-maturity records (3-5 maturities) created in test; expected outputs numeric values.
  Dependencies: none (pure unit)

- T005 [P] Unit test: feature table freeze / no-leakage test
  Path: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/tests/unit/test_no_leakage.py
  Purpose: given a time-indexed feature frame, verify features for date T do not contain values computed using data after T (labels must be computed only from prior data).
  Dependencies: none

- T006 [P] Unit test: signal JSON schema validator
  Path: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/tests/unit/test_signal_schema.py
  Purpose: implement expected schema assertions for `/data/artifacts/{date}/signal.json` (keys, types, units). This test must fail until `src/interface/signal_schema.py` exists.
  Dependencies: none

- T007 [P] Integration test: synthetic E2E headless notebook run (papermill)
  Path: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/tests/integration/test_notebook_papermill.py
  Purpose: with synthetic inputs (small local JSON/CSV fixtures), run `notebooks/vol-iv-signal.ipynb` headless via papermill and assert `data/artifacts/{date}/signal.json` exists and matches schema.
  Notes: use fixed seed to ensure bit-for-bit reproducibility.
  Dependencies: T002 (notebook scaffold) and T004/T006 recommended

- T008 [P] Integration test: cost-model P&L application
  Path: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/tests/integration/test_costs_integration.py
  Purpose: assert the backtest deducts the correct round-trip costs (Best/Base/Conservative) and DoD uses Base scenario for acceptance tests.
  Dependencies: none (test creates small synthetic trades and asserts math)

---

### Phase 3 — Core Implementation (only after tests are failing)

Note: follow RED → GREEN → REFACTOR. Implementations should make the above tests pass.

- T009 [P] Create data model modules (one file per entity)
  Files to add:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/dvol_index.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/options_summary.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/market_series.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/onchain_summary.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/feature_table.py
  Contract: each file exposes a minimal dataclass/schema + serialization helpers (to_parquet/from_parquet) and provenance metadata fields as specified in `plan.md`.
  Dependencies: T004 (unit tests defining expected shapes) and T002

- T010 [P] Implement ETL ingestion modules, one per external endpoint mapping in `plan.md` (including funding):
  Files:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/etl/dvol.py      # maps /v1/data/ohlc/deribit/volatility -> raw_dvol
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/etl/options.py   # maps greeks/maturities -> raw_options_greeks
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/etl/ohlcv.py     # maps futures/ohlcv -> raw_ohlcv
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/etl/funding.py   # maps funding/interest summary -> raw_funding
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/etl/onchain.py   # maps blockchain/blocks -> raw_onchain
  Behavior: each module provides `fetch(asof_date, out_dir)` and `to_parquet(out_dir)` helpers, schema validation, retries (max 3) and health JSON output on degraded feeds. Funding aggregation: sum `interest_8h` across the UTC day to produce daily `funding_rate`.
  Dependencies: T009 (models shape) and T004 (aggregation test)

- T011 Implement feature builder and validators
  Files:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/features/build_features.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/features/validators.py
  Purpose: build `feature_daily` per-plan, compute net_vega aggregates/zscore, imputation flags, provenance fields; validators enforce cut-off and schema and raise on critical missing feeds.
  Dependencies: T009, T010, T004

- T012 Implement baseline models and walk-forward harness
  Files:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/baselines.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/walkforward.py
  Purpose: HAR-style averages, Lasso, LightGBM baselines and a minimal expanding-window harness that writes `models/{name}/fold_{i}/metrics.json`.
  Dependencies: T011

- T013 Implement LSTM model, ensembles and uncertainty support
  Files:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/lstm.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/models/utils.py
  Purpose: training loop (PyTorch), save model.pt, support N=5 ensembles and MC dropout, and produce prediction + ensemble std.
  Dependencies: T011, T012

- T014 Implement interface for signal JSON and write utility
  Files:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/interface/signal_schema.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/interface/write_signal.py
  Purpose: produce `/data/artifacts/{date}/signal.json` with fields required by spec; include provenance and model_id.
  Dependencies: T013

---

### Phase 4 — Integration & Backtest

- T015 Implement backtest engine and risk guardrails
  Files:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/backtest/dvol_futures.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/backtest/costs.py
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/src/backtest/metrics.py
  Purpose: map signals -> trades using τ defaults [0.5,1.5,2.5], apply cost scenarios (Best/Base/Conservative), enforce liquidity & net-vega caps, compute DoD metrics net of Base costs, and write `metrics.json` and `report.html` (via nbconvert if requested).
  Dependencies: T014, T013, T012

- T016 Notebook scaffold and pairing via jupytext
  Files:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/notebooks/vol-iv-signal.ipynb
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/notebooks/vol-iv-signal.py  (jupytext pair)
  Purpose: top parameter cell (run_date, run_mode, model_id, cost_scenario, output_dir, seed) and notebook cells to run ETL->features->models->backtest->write_signal. Notebook must be runnable headless via papermill.
  Dependencies: T011, T012, T013, T014

---

### Phase 5 — Polish, CI, Docs

- T017 [P] Add additional unit tests and edge-case coverage
  Path: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/tests/unit/test_feature_provenance.py
  Purpose: assert provenance fields, imputation flags, and health JSON behavior.
  Dependencies: T011

- T018 [P] Continuous Integration: add GitHub Actions workflow to run linting, unit tests, and the papermill integration test
  Path: D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/.github/workflows/ci.yml
  Purpose: ensure tests run on PRs; include matrix python-3.11 and a step to run a quick `papermill` notebook execution for the synthetic scenario.
  Dependencies: T003, T007

- T019 [P] Documentation & Quickstart
  Files:
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/specs/001-specify-feature-crypto/quickstart.md
  - D:/Document/OneDrive/10_Works/GitHub/dvol_spec_driven_dev/README.md (update)
  Purpose: quick instructions to run the synthetic E2E locally and CI notes. Include example papermill and nbconvert commands.
  Dependencies: T016, T018

---

Parallel execution examples and Task agent commands

Group A (can run in parallel): T003, T004, T005, T006, T008, T009 — these touch different files and are independent.

Agent examples (what an LLM agent should run for each task)
- Run unit tests (example for T004):
  pytest -q tests/unit/test_net_vega_aggregation.py

- Run the notebook integration test (T007) locally (example):
  # run synthetic E2E headless via papermill
  papermill notebooks/vol-iv-signal.ipynb data/artifacts/$(date +%F)/vol-iv-signal-output.ipynb -p run_date 2025-09-11 -p run_mode batch -p model_id best -p seed 42
  nbconvert --to html data/artifacts/$(date +%F)/vol-iv-signal-output.ipynb --output data/artifacts/$(date +%F)/report.html

- Run CI locally (T018) (example: run lint and tests):
  black --check . && ruff check . && pytest -q

Dependency notes (compact)
- Setup: T001 → T002 → T003
- Tests (T004..T008) must be added before their matching implementation tasks (T009..T016). Follow TDD: tests should fail then be implemented.
- Models (T009-T013) depend on features (T011). Backtest (T015) depends on models and interface.

Validation checklist (GATE before merge)
- [ ] All tests listed in Phase 2 exist and fail initially
- [ ] Implementations make tests pass and are covered by CI (T018)
- [ ] Notebook headless run produces `data/artifacts/{date}/signal.json` and `report.html` (T007)
- [ ] DoD metrics computed net of Base costs and stored with artifacts (T015)

Requirements coverage mapping
- FR-001: T010 (ETL) — Planned
- FR-002: T011 + T004 — Planned
- FR-003: T013 + T012 — Planned
- FR-004: T013 — Planned
- FR-005: T014 + T006 — Planned
- FR-006: T015 + T012 — Planned
- FR-007: T015 + T011 — Planned
- FR-008: T012 + T018 — Planned

If anything above cannot be completed with the current repository layout, list it as a blocker here and propose alternatives:
- Blockers: none — repository currently lacks code files; tasks scaffold creation will add them.

---

Next steps (what I'll do now)
1. If you want, I can scaffold the top-level files for T001..T003 and a failing unit test (T004) to start the RED phase. Say "scaffold" and I'll create the initial files and run tests locally.

---

Generated by tasks.prompt.md logic using `plan.md` and `spec.md` as sources.
