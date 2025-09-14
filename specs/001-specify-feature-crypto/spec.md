# Feature Specification: [FEATURE NAME]
# Feature Specification: Crypto Volatility Forecasting & Trading (DVOL)

**Feature Branch**: `001-specify-feature-crypto`  
**Created**: 2025-09-11  
**Status**: Draft  
**Input**: User description (source: repository `spec.md`):

> Feature: Crypto Volatility Forecasting & Trading (BTC primary, ETH optional)
>
> Problem we're solving (plain English)
>
> * Build a daily end-of-day (EOD) forecasting system for the 30-day implied volatility index (DVOL) and monetize it via DVOL futures or delta-hedged options structures.
> * Strictly avoid data leakage: all inputs must be known before the DVOL close used as the target.
>
> Users & outcomes
>
> * Quant researcher/trader: wants robust out-of-sample forecasts and a costed backtest.
> * Execution operator: wants clear, rule-based trade mapping with guardrails.
>
> (full description preserved in repo `spec.md`)

## Execution Flow (main)
```
1. Parse user description from Input
   -> If empty: ERROR "No feature description provided"
2. Extract key concepts from description
   -> Identify: actors, actions, data, constraints
3. For each unclear aspect:
   -> Mark with [NEEDS CLARIFICATION: specific question]
4. Fill User Scenarios & Testing section
   -> If no clear user flow: ERROR "Cannot determine user scenarios"
5. Generate Functional Requirements
   -> Each requirement must be testable
   -> Mark ambiguous requirements
6. Identify Key Entities (if data involved)
7. Run Review Checklist
   -> If any [NEEDS CLARIFICATION]: WARN "Spec has uncertainties"
   -> If implementation details found: ERROR "Remove tech details"
8. Return: SUCCESS (spec ready for planning)
```

---

## ⚡ Quick Guidelines
- ✅ Focus on WHAT users need and WHY
- ❌ Avoid HOW to implement (no low-level APIs, languages, or infrastructure choices)
- 👥 Write for business stakeholders and operators; include tester-checkable criteria

### Section Requirements
- **Mandatory sections**: Must be completed for every feature
- **Optional sections**: Include only when relevant to the feature

### Notable generation rules applied
1. All ambiguities from the original description are marked with [NEEDS CLARIFICATION: ...].
2. Where the original text suggests modeling approaches, those are kept as intent-level (baseline vs sequence) and not as implementation steps.
3. The operator-facing notebook is treated as the primary execution interface per the original description.

---

## User Scenarios & Testing (mandatory)

### Primary User Story
As a quant researcher or execution operator, I want a reproducible daily notebook-driven pipeline that ingests timestamp-safe inputs, produces out-of-sample DVOL forecasts for 1d/7d/14d horizons with uncertainty estimates, and maps those forecasts to rule-based trade signals (DVOL futures primary, options secondary), so I can evaluate and execute strategies with guardrails.

### Acceptance Scenarios
1. Given a completed daily run of `vol-iv-signal.ipynb` with parameter cell set, When the notebook finishes, Then it produces `/artifacts/{date}/signal.json` containing {omega, direction, confidence} and `/artifacts/{date}/report.html` with the backtest and forecast metrics.
2. Given the same inputs and random seed, When the notebook is executed headlessly (papermill/CLI), Then results (forecast metrics and `/signal` JSON) are bit-for-bit reproducible.
3. Given a forecast above (+tau) or below (-tau) threshold for a horizon, When trade mapping rules apply, Then the computed position sizing respects risk caps, jump-proxy reductions, and daily stop rules.

### Edge Cases
- Missing data for a given day: pipeline must flag the date, skip forecasts for that horizon, and record imputation flags in the feature table.
- Jump event detected by jump proxy: size reduction rules trigger; if jump proxy persists for multiple days, strategy may go to zero exposure per risk rules.
- Funding or basis extreme values: if funding/std is in top decile, reduce position sizing according to risk policy.

## Requirements (mandatory)

### Functional Requirements
- **FR-001**: System MUST ingest daily DVOL index, Deribit options summaries (or equivalent), spot/futures OHLCV, funding, and on-chain summaries, with timestamps and source provenance.
- **FR-002**: System MUST freeze all inputs at a single fixed daily cut-off (document the cut-off time) so features contain no leakage into the target DVOL close.
- **FR-003**: System MUST produce point forecasts for ΔDVOL over 1d, 7d, 14d horizons and optional categorical direction labels (Up/Flat/Down) using a dead-zone band.
- **FR-004**: System MUST provide uncertainty estimates for forecasts (e.g., prediction intervals or ensemble spread) that can be used to threshold signals and size positions.
- **FR-005**: System MUST output an operator-ready JSON signal per asset at `/signal/{asset}.json` with keys {omega, direction, confidence} and a documented schema.
- **FR-006**: System MUST generate a backtest report with forecast metrics (RMSE, MAE, Spearman, hit-rate) and trading metrics (Sharpe, Sortino, max drawdown, turnover) accounting for fees, slippage, and DVOL futures settlement rules.
- **FR-007**: System MUST implement risk guardrails in the trade mapping: contract caps, net-vega caps, size reductions when jump proxy or funding/std rules trigger, daily stop, and a kill-switch.
- **FR-008**: System MUST version walk-forward artifacts and provide experiment traceability (models, parameters, seeds, run logs).

*Marked clarifications*
*Resolved Clarifications*
- **FR-CLAR-01 — Net Vega source and calculation**

   **Decision.** Use **Net Vega provided by CryptoDataDownload** via:
   `/v1/data/summary/deribit/options/greeks/maturities/` (per date, per maturity).

   **Spec text.**

   * **Primary field:** `net_vega` (vendor-supplied), aggregated to **daily total** by summing across maturities for each `date, underlying`.
   * **Derived features (daily):**

      * `net_vega_total` = Σ_maturity(net_vega)
      * `net_vega_z5` = z-score of `net_vega_total` over a 5-day rolling window
      * `net_vega_per_usdvol` = `net_vega_total / usd_volume_total` (scale control)
   * **Data quality:** if the endpoint is missing for a date → set features to `NaN` and **do not trade** that day; log an imputation flag.

   **Rationale (brief).** Vendor-level net vega avoids chain-level reconstruction noise and gives a stable “vol demand” proxy.

- **FR-CLAR-02 — Costs, slippage, and liquidity filters for DVOL futures (research defaults)**

   **Decision.** Adopt a three-scenario cost model in **DVOL index points**, plus hard liquidity filters. Use *Base* for DoD, and report sensitivity across all three.

   **Spec text.**

   * **Round-trip cost scenarios (per entry+exit, in DVOL points):**

      * **Best:** spread = 1.0, slippage = 0.5×spread = 0.5, commissions = 0.2 → **1.7 pts**
      * **Base (DoD):** spread = 1.5, slippage = 0.75, commissions = 0.3 → **2.55 pts**
      * **Conservative:** spread = 2.5, slippage = 1.25, commissions = 0.4 → **4.15 pts**
   * **Execution rule:** model P&L in DVOL points; deduct the corresponding scenario’s **round-trip cost** per completed trade. (If holding >1 day, charge half the round-trip on entry and half on exit.)
   * **Liquidity filters (skip trade if violated at the decision time):**

      * Top-of-book **bid-ask spread ≤ 2.0 pts**
      * **Depth ≥ 5 contracts** on both bid and ask at top of book
      * **5-minute average spread ≤ 2.5 pts** prior to decision
   * **Regime adjustments:** on **jump days** (jump proxy > 90th pct) or **stress funding** (funding std > 90th pct):

      * **Widen slippage by +50%** and **halve size**; if both triggers fire → **no trade**.
   * **DoD criteria:** Must pass DoD metrics under **Base** costs; additionally report Sharpe under **Conservative** ≥ 0.7 as robustness.

   **Rationale (brief).** Point-based costs keep research portable when contract multipliers/fees vary; scenario testing guards against optimistic fills.

- **FR-CLAR-03 — Target definition (absolute vs. percentage)**

   **Decision.** Forecast **absolute ΔDVOL in index points** for all horizons; classification thresholds are in **points**.

   **Spec text.**

   * **Targets (float32):**

      * `dvol_d1 = DVOL_close[t] − DVOL_close[t−1]` (points)
      * `dvol_d7 = DVOL_close[t+7] − DVOL_close[t]` (points)
      * `dvol_d14 = DVOL_close[t+14] − DVOL_close[t]` (points)
   * **Direction labels:**

      * **Up** if ΔDVOL ≥ +2.0 pts; **Down** if ≤ −2.0 pts; else **Flat**.
      * (Option: use ±0.25×σ(ΔDVOL) if you prefer adaptive bands; keep one choice consistent.)
   * **Signal JSON (units fixed to points):**

      {
         "horizon": "1d|7d|14d",
         "forecast_dvol": 3.2,
         "direction": "up|flat|down",
         "confidence": 0.78,
         "tau": 1.5,
         "units": "index_points",
         "asof_utc": "YYYY-MM-DDTHH:MM:SSZ",
         "version": "v1"
      }

   **Rationale (brief).** DVOL futures exposure is linear in index points; point targets align trade mapping, thresholds, and P&L.

### Key Entities
- **DVOL Index**: daily 30-day implied volatility index for BTC (required) and ETH (optional). Key attributes: date, close, open, high, low, volume (if available), provenance.
- **Options Summary**: per-day aggregated metrics from Deribit (or equivalent): net_vega (or proxies), avg_iv, volume, open_interest, vega_zscore_5d.
- **Market Series**: spot/futures OHLCV and funding rates with timestamps and aggregation intervals.
- **On-chain Summary**: daily tx count, fees, hashrate (where applicable) and 5-day deltas.
- **Feature Table**: feature-level dataset with date, frozen-cutoff timestamp, feature values, imputation flags, and provenance metadata.

## ETL: CryptoDataDownload API (implementation guidance)

Source: CryptoDataDownload public endpoints (see `CryptoDataDownloadAPI.txt`). The pipeline will fetch daily EOD aggregates and store both raw responses and canonical Parquet.

Endpoint mappings
- `/v1/data/ohlc/deribit/volatility` → DVOL index (`raw_dvol`)
   - Map `date`/`unix` → `asof_utc`, `symbol` → `asset_symbol` (e.g., BTC), `close` → `dvol_close`.
- `/v1/data/summary/deribit/options/greeks/maturities/` → options greeks per maturity (`raw_options_greeks`)
   - Fields: `date`, `underlying` → `asset_symbol`, `maturity`, `net_vega`, `usd_volume`, `net_delta`, `avg_iv`.
- `/v1/data/ohlc/deribit/futures/` → futures/spot OHLCV (`raw_ohlcv`)
   - Map OHLCV fields and `base_volume`/`volume_usd`.
- `/v1/data/summary/blockchain/blocks/` → on-chain summaries (`raw_onchain`)
- `/v1/data/ohlc/deribit/options/` → contract-level options OHLCV (optional enrichment)

Fetch schedule & cut-off
- Daily fetch window: scheduled at 00:10 UTC with a secondary attempt at 00:30 UTC if feeds are delayed. The pipeline's freeze time (cut-off) is 00:00 UTC of the run_date (i.e., features are built using data up to and including the previous UTC day’s close).

Aggregation rules
- net_vega_total = sum(net_vega) across maturities for a given date and underlying.
- net_vega_z5 = z-score of net_vega_total over a 5-day rolling window.
- net_vega_per_usdvol = net_vega_total / (usd_volume + eps).

Validation & health
- Validate schema presence and types for required endpoints. If DVOL or options greeks are missing for a date, mark the day's data as DEGRADED in `data/artifacts/health/{date}/cryptodatadownload.json` and set imputation flags in `feature_daily`.
- Critical missing feeds cause a fail-closed trading decision for that day; non-critical missing feeds log warnings and attempt imputation.

Provenance
- Store raw JSON/CSV under `data/raw/cryptodatadownload/{feed}/YYYY/MM/DD/` and canonical Parquet under `data/raw/parquet/cryptodatadownload/{feed}/asof_date=YYYY-MM-DD/`.


---

## Review & Acceptance Checklist
*GATE: Used by planners and reviewers during review*

### Content Quality
- [x] Focused on user value and business needs
- [x] High-level modeling intent included (baselines + sequence model) but no low-level infra/API code
- [x] All mandatory sections completed

### Requirement Completeness
- [ ] No [NEEDS CLARIFICATION] markers remain (see FR-CLAR-01..03)
- [x] Requirements are testable and measurable where numbers exist (metrics listed)
- [x] Dependencies and assumptions documented (data availability, single cut-off requirement)

---

## Execution Status
*Updated during spec creation*

- [x] User description parsed
- [x] Key concepts extracted
- [x] Ambiguities marked (see FR-CLAR-01..03)
- [x] User scenarios defined
- [x] Requirements generated
- [x] Entities identified
- [ ] Review checklist passed

---

## Next steps
1. Reviewer: answer the clarification items (FR-CLAR-01..03) or approve assumptions.
2. Planner: prioritize and convert this spec into a sprint/plan with acceptance test owners and data owners.
3. Implementation: create `vol-iv-signal.ipynb` scaffold, add ETL jobs to write raw parquet and feature table, and wire experiment tracking.

---

*End of spec*  
Preserved source: repo `spec.md` (original feature description).

### Addendum: Funding ETL Mapping

To complete FR-001 coverage for funding data, add a funding ETL using the CryptoDataDownload Deribit funding/interest summary documented in `CryptoDataDownloadAPI.txt`.

- Endpoint (per vendor docs): Deribit funding/interest summary with fields `interest_8h`, `interest_1h`, `index_price`, `prev_index_price` for symbols like `BTC-PERPETUAL`.
- Mapping to `raw_funding`:
  - `date`/`unix` → `asof_utc` (UTC)
  - `symbol` → `asset_symbol` (e.g., BTC-PERPETUAL)
  - `interest_8h` → `funding_rate_8h`
  - `interest_1h` → `funding_rate_1h` (optional)
  - `index_price` → `funding_index`
- Daily aggregation rule: `funding_rate = sum(funding_rate_8h over the UTC day)`; store both the aggregated daily rate and original intraday fields when available.
- Validation & health: funding is non-critical. If missing for a date, impute (`funding_rate = 0.0` by default), set `imputation_flags.funding_missing = true`, and log DEGRADED status in `data/artifacts/health/{date}/cryptodatadownload.json`.
