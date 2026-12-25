# Automated DCF Modelling Skill for Utility Companies in the US

Finance with AI Agents - Final Project (IEDA 4000H)  
Open-source community contribution linked with [JiuwenSwarm](https://github.com/openJiuwen-ai/jiuwenswarm).

---

## Repository Structure

All skill code, bundled dependencies, reference snapshots, and regression tests live in a **single, self-contained, portable Skill folder** under `skills/utility-dcf-screener/`. Copying just `skills/utility-dcf-screener/` into any clean workspace works out of the box with zero external repo dependencies:

```text
.
├── README.md                                 # Project overview, methodology, and worked examples
├── LICENSE                                   # MIT license
├── skills/
│   └── utility-dcf-screener/                 # Self-contained portable WorkSwarm / Agent Skill folder
│       ├── SKILL.md                          # Skill definition with setup, paths, and boundaries
│       ├── requirements.txt                  # Bundled dependency spec for standalone installation
│       ├── scripts/
│       │   ├── dcf_workflow_script.py        # Main UFCF / WACC / DCF engine & MD/HTML writer
│       │   ├── dcf_verification_script.py    # Independent verifier (finiteness, currency, intermediates, 5x5 grid, provenance)
│       │   ├── dcf_html_report.py            # Standalone self-contained HTML renderer
│       │   └── yf_fetch.py                   # Optional standalone Yahoo Finance JSON inspection CLI
│       ├── data/
│       │   ├── data_dictionary.md            # Complete snapshot field & formula definitions
│       │   ├── duk_snapshot.json             # Verified DUK 3-yr normalized snapshot (Case 1)
│       │   ├── nee_fy2025_run.json           # Reconciled NEE consolidated CapEx (FPL+NEER) halt snapshot (Case 2)
│       │   ├── ugi_snapshot.json             # Verified UGI FY2026 positive-equity snapshot (Case 3)
│       │   └── so_snapshot.json              # Verified SO FY2025 single-source SEC revenue snapshot (Case 4)
│       └── tests/
│           └── test_dcf_screener.py          # Bundled regression test suite (26 stdlib unittest tests)
├── evidence/
│   ├── evidence_1_duk_verification.png       # Rendered card: DUK full verification & N/M equity check [PASS]
│   ├── evidence_2_so_verification.png        # Rendered card: SO single-source SEC 10-K revenue verification [PASS]
│   ├── evidence_3_ugi_offline_replay.png     # Rendered card: UGI offline replay & full verification [PASS]
│   ├── evidence_4_constraint_halt.png        # Rendered card: Reconciled NEE (UFCF_0 <= 0) & WACC <= g_term halts (exit 1)
│   └── ev1..ev4_*.txt                        # Raw execution transcripts behind each PNG card
└── outputs/
    ├── duk_run/
    │   ├── duk_dcf_report.md                 # DUK Markdown valuation report (Case 1)
    │   └── duk_dcf_report.html               # DUK self-contained HTML valuation report
    ├── nee_reference_run/
    │   └── nee_reconciliation_halt.md        # NEE FY2025 10-K FPL+NEER reconciliation & UFCF_0 <= 0 halt record (Case 2)
    ├── ugi_run/
    │   ├── ugi_dcf_report.md                 # UGI Markdown valuation report (Case 3)
    │   └── ugi_dcf_report.html               # UGI self-contained HTML valuation report
    └── so_fresh_run/
        ├── so_dcf_report.md                  # SO Markdown valuation report (Case 4)
        └── so_dcf_report.html                # SO self-contained HTML valuation report
```

---

## 1. Project, User, and Supported Scope

* **Project / Capability Name:** `utility-dcf-screener`
* **Finance User & Task:** Private equity and fundamental equity analysts screening USD-reporting companies in the U.S. Utilities sector (e.g., Duke Energy `DUK`, NextEra Energy `NEE`, UGI Corporation `UGI`, The Southern Company `SO`) to evaluate intrinsic unlevered cash-flow value against current market prices and Wall Street sell-side analyst consensus targets.
* **Supported Scope & Data Hygiene (v1.2.0):**
  1. **Consistent Source Policy (Zero Mixed Definitions):**
     * **6-Year Historical Revenue Growth Series:** Official **SEC EDGAR XBRL `companyfacts` (`10-K` filings)** preferred as a **single consistent audited GAAP source** across all 6 fiscal years. Falls back to strictly single-source `yfinance` if SEC EDGAR is unavailable or does not cover the latest fiscal year (zero cross-source splicing).
     * **Statement Totals & Live Market/Benchmark Data:** `yfinance` extracts Cash Flow Statement, Balance Sheet, Income Statement, market statistics, sell-side analyst targets, and `^TNX` 10-Year U.S. Treasury yields, **strictly validating `financialCurrency == market_currency == "USD"`** (non-USD or mismatched currencies halt with `ValueError`).
  2. **Reinvestment Scope Completeness Check & 10-K Override:** Automatically compares total `Investing Cash Flow` and `Net Investment Purchase And Sale` against Yahoo Finance's `Capital Expenditure` line, emitting a prominent `Reinvestment Scope Advisory` whenever material investing outflows sit outside `Capital Expenditure` (e.g., holding companies with separate non-regulated project investments such as `NEE`'s NEER line). Supports auditable 10-K reconciliation via `--capex-override <USD_M>` and `--capex-scope "<desc>"`.
  3. **Explicit Missing Data & Assumed-Input Labeling:**
     * Missing Wall Street analyst targets (`targetLowPrice`, `targetMeanPrice`, `targetHighPrice`) are stored as `null` and reported as **`Unavailable`** / **`N/A`**.
     * Missing core WACC / UFCF inputs (`beta`, `Interest Expense`, `Tax Provision`, or missing/non-positive `Pretax Income`) **halt with `ValueError`** rather than substituting silent defaults.
     * Clamped or benchmark model inputs (reported effective tax rate clamped to `[10%, 30%]` with raw rate preserved, fallback `^TNX` yields if live Treasury feed is unavailable, fixed `4.50%` ERP, scenario debt spreads, terminal growth) are recorded in `input_provenance` and explicitly labeled in Markdown and HTML reports.
  4. **True Unlevered Free Cash Flow ($\text{UFCF}_0$)** and **Bottom-Up WACC:**
     $$\text{UFCF}_0 = (\text{Operating Cash Flow} - |\text{CapEx}|) + \text{Interest Expense} \times (1 - \tau)$$
     Bear/Base/Bull bottom-up WACC uses `^TNX` (52W High / Current / 52W Low), 5-yr monthly $\beta$, NYU Stern Damodaran ERP (`4.50%`), and statement cost of debt. Halts cleanly whenever `UFCF_0 <= 0` or `WACC <= g_term`.
  5. **Trimmed-Average Growth, 5-Year Unlevered DCF, `N/M` Equity Rule & 5×5 Sensitivity Grid:** Computes raw/unclamped trimmed-average growth (`Bear = mean(bottom k)`, `Base = mean(all n)`, `Bull = mean(top k)`, $k = \lceil n/2 \rceil$) with `[-2%, 12%]` advisory flags, reports `N/M` ("Not Meaningful") when `EV + Cash - Total Debt <= 0`, and includes a 5×5 WACC × terminal-growth sensitivity matrix.
  6. **Strict Independent Verification:** `dcf_verification_script.py` rejects `NaN`/`Infinity` in any input or output, validates USD currency, independently verifies all displayed intermediates (`Levered FCF_0`, `After-Tax Interest Add-Back`, `UFCF_0`, `w_e`/`w_d`/`kd_pretax`, Bear/Base/Bull `WACC`/`PV`/`TV`/`EV`/`Implied Equity`/`Price`/`Upside %`/`Bank Gap %`/`Verdict`, Section 1 `historical_growth_series` subfields, and all 25 sensitivity grid cells + bold-cell indices), and uses a **tri-state Growth Provenance Check** (`PASS` / `UNVERIFIED` / `FAIL`) so missing provenance can never pass as `PASS`.

---

## 2. Portable Installation, Setup & Tests

* **Python Version:** Python 3.10+ (offline replay, HTML rendering, independent verification, and the full bundled regression test suite require **only the Python standard library**; `yfinance>=0.2.40` is used for live Yahoo Finance extraction).
* **Standalone Skill Installation (Clean Workspace):** Copy `skills/utility-dcf-screener/` into any empty workspace and run directly from there:
  ```bash
  # Verify installation immediately (stdlib Python only, zero dependencies)
  python3 -m unittest discover -s utility-dcf-screener/tests -v

  # Optional: create venv for live yfinance fetches
  python3 -m venv .venv && .venv/bin/pip install -r utility-dcf-screener/requirements.txt

  # Offline replay works immediately with stdlib Python only
  python3 utility-dcf-screener/scripts/dcf_workflow_script.py \
    --ticker UGI --offline \
    --snapshot-out out/ugi_replay.json \
    --report-out out/ugi_replay.md \
    --html-out out/ugi_replay.html
  ```
* **Repository-Root Setup (Local Development):**
  ```bash
  python3.11 -m venv .venv && .venv/bin/pip install -r skills/utility-dcf-screener/requirements.txt
  source .venv/bin/activate
  ```
* **Run Bundled Regression Tests (26 tests, stdlib `unittest`, zero extra dependencies):**
  ```bash
  python3 -m unittest discover -s skills/utility-dcf-screener/tests -v
  ```

---

## 3. How to Run (Worked Commands)

All commands below use the single canonical skill path `skills/utility-dcf-screener/` (replace with `utility-dcf-screener/` when installed standalone in a clean workspace):

1. **Primary Live Run (Duke Energy `DUK`, 3-yr normalized):**
   ```bash
   python3 skills/utility-dcf-screener/scripts/dcf_workflow_script.py \
     --ticker DUK --normalize-window 3 \
     --snapshot-out skills/utility-dcf-screener/data/duk_snapshot.json \
     --report-out outputs/duk_run/duk_dcf_report.md \
     --html-out outputs/duk_run/duk_dcf_report.html
   ```
2. **Independent Verification Check:**
   ```bash
   python3 skills/utility-dcf-screener/scripts/dcf_verification_script.py \
     --snapshot skills/utility-dcf-screener/data/duk_snapshot.json
   ```
   *(Automatically run as a separate subprocess by `dcf_workflow_script.py` and `dcf_html_report.py`. Legacy snapshots lacking growth provenance fail by default as `UNVERIFIED`; pass `--allow-missing-provenance` only when intentionally checking a legacy snapshot, which still labels the outcome `PASS_UNVERIFIED_PROVENANCE`.)*
3. **Offline Reproduction of All Four Examples (no network required):**
   ```bash
   # Passing valuation cases (DUK, SO, UGI)
   python3 skills/utility-dcf-screener/scripts/dcf_workflow_script.py --ticker DUK --offline --snapshot-out /tmp/duk.json --report-out /tmp/duk.md --html-out /tmp/duk.html
   python3 skills/utility-dcf-screener/scripts/dcf_workflow_script.py --ticker SO  --offline --snapshot-out /tmp/so.json  --report-out /tmp/so.md  --html-out /tmp/so.html
   python3 skills/utility-dcf-screener/scripts/dcf_workflow_script.py --ticker UGI --offline --snapshot-out /tmp/ugi.json --report-out /tmp/ugi.md --html-out /tmp/ugi.html

   # Reconciled consolidated NEE boundary case (intentionally halts exit 1: UFCF_0 = -$8,352.53M <= 0)
   python3 skills/utility-dcf-screener/scripts/dcf_workflow_script.py --ticker NEE --offline --offline-snapshot skills/utility-dcf-screener/data/nee_fy2025_run.json --snapshot-out /tmp/nee.json --report-out /tmp/nee.md
   ```
4. **Standalone HTML Renderer (from any verified snapshot without altering stored metadata):**
   ```bash
   python3 skills/utility-dcf-screener/scripts/dcf_html_report.py \
     --snapshot skills/utility-dcf-screener/data/ugi_snapshot.json \
     --html-out outputs/ugi_run/ugi_dcf_report.html
   ```
5. **Optional Live Inspection CLI (`yf_fetch.py`):**
   ```bash
   .venv/bin/python3 skills/utility-dcf-screener/scripts/yf_fetch.py DUK --years 3
   ```

---

## 4. Worked Examples & Expected Reference Outputs (v1.2.0)

### Case 1: Duke Energy (`DUK`) — Regulated Utility with Heavy CapEx (`N/M` Base, Live 2026-12-16, FY2025)
* **Extracted UFCF Inputs (3-yr avg, USD validated):** $\text{OCF} = \$11,512.00\text{M}$, $\text{CapEx} = \$12,969.33\text{M}$ ($\text{Levered FCF}_0 = -\$1,457.33\text{M}$), $\text{Interest} = \$3,634.00\text{M}$, $\tau = 11.24\%$, After-Tax Interest $= \$3,225.56\text{M} \implies \text{UFCF}_0 = \$1,768.22\text{M}$.
* **Growth (Single-Source SEC EDGAR 10-K):** CIK `0001326160`, `us-gaap:RegulatedAndUnregulatedOperatingRevenue` (`n=5`, sorted YoY `[1.02%, 4.46%, 5.37%, 6.19%, 16.84%]`): Bear = `3.62%`, Base = `6.78%`, Bull = `9.47%`.

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.42% | 3.62% | 1.50% | $50,416.20 | **N/M (EV < Debt)** | $125.39 | N/M | $121.00 (Bank Low) | N/M |
| **Base** | 4.91% | 6.78% | 2.00% | $77,060.93 | **N/M (EV < Debt)** | $125.39 | N/M | $134.76 (Bank Mean) | N/M |
| **Bull** | 4.33% | 9.47% | 2.50% | $136,028.49 | **$58.23** | $125.39 | Overvalued (-53.56%) | $145.00 (Bank High) | -59.84% |

### Case 2: NextEra Energy (`NEE`) — Reconciled Consolidated Reinvestment Scope (`UFCF_0 <= 0` Boundary Halt, FY2025 10-K)
* **Reinvestment Scope Reconciliation:** In `v1.1.0`, Yahoo Finance's `Capital Expenditure` (`$9,112.00M` 3-yr avg) captured only FPL CapEx (`$8,671.00M`), nuclear fuel (`$379.00M`), and other CapEx (`$62.00M`) while omitting NEER's separate `"Independent power and other investments of NEER"` investing line (`$15,704.00M` 3-yr avg from NEE's FY2025 Form 10-K, SEC Accession `0000753308-26-000015`). Pairing consolidated OCF (`$12,348.67M`) with consolidated CapEx (`$24,816.00M` gross; `$22,930.33M` net of `$1,885.67M`/yr NEER asset-sale recycling proceeds) yields:
  * **Consolidated Levered FCF:** `-$12,467.33M`
  * **After-Tax Interest Add-Back:** `$4,114.80M` (Interest `$4,572.00M`, effective tax rate `10.00%` *clamped from raw `-17.70%` due to FY2025 renewable tax credit benefit*)
  * **Consolidated Baseline `UFCF_0`:** **`-$8,352.53M` (`<= 0`)** (and `-$6,466.87M` even net of NEER asset sales).
* **Outcome:** The workflow **intentionally halts (exit 1)** with `Validation Error: ufcf_0 (-$8,352.53M) must be > 0` rather than publishing an inflated positive DCF valuation. Live runs without `--capex-override` also automatically emit a `Reinvestment Scope Advisory` flagging that `Investing Cash Flow` (`-$23,198.67M` avg) materially exceeds Yahoo `Capital Expenditure` (`$9,112.00M`). See [outputs/nee_reference_run/nee_reconciliation_halt.md](outputs/nee_reference_run/nee_reconciliation_halt.md) and `skills/utility-dcf-screener/data/nee_fy2025_run.json`.

### Case 3: UGI Corporation (`UGI`) — Natural-Gas Distribution Utility (Positive Equity Across All Scenarios, Live 2026-12-16, FY2026)
* **Extracted UFCF Inputs (3-yr avg, USD validated):** $\text{OCF} = \$1,181.33\text{M}$, $\text{CapEx} = \$832.00\text{M}$ ($\text{Levered FCF}_0 = \$349.33\text{M}$), $\text{Interest} = \$442.00\text{M}$, $\tau = 15.11\%$, After-Tax Interest $= \$375.21\text{M} \implies \text{UFCF}_0 = \$724.54\text{M}$.
* **Growth (Single-Source SEC EDGAR 10-K):** CIK `0000884614`, `us-gaap:Revenues` (`n=5`, sorted YoY `[-19.24%, -11.66%, -0.43%, 1.07%, 35.71%]`): Bear = `-10.44%`, Base = `1.09%`, Bull = `12.12%` (advisory flags on Bear `< -2%` and Bull `> 12%`).

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 7.65% | -10.44% | 1.50% | $6,921.21 | **$0.88** | $31.07 | Overvalued (-97.18%) | $38.00 (Bank Low) | -97.69% |
| **Base** | 7.14% | 1.09% | 2.00% | $13,798.52 | **$32.93** | $31.07 | Undervalued (+5.99%) | $41.50 (Bank Mean) | -20.65% |
| **Bull** | 6.59% | 12.12% | 2.50% | $27,610.23 | **$97.30** | $31.07 | Undervalued (+213.17%) | $46.00 (Bank High) | +111.53% |

### Case 4: The Southern Company (`SO`) — Consistent Single-Source SEC 10-K Revenue Series (Live 2026-12-16, FY2025)
* **Extracted UFCF Inputs (3-yr avg, USD validated):** $\text{OCF} = \$9,047.67\text{M}$, $\text{CapEx} = \$10,262.33\text{M}$ ($\text{Levered FCF}_0 = -\$1,214.67\text{M}$), $\text{Interest} = \$3,238.00\text{M}$, $\tau = 16.56\%$, After-Tax Interest $= \$2,701.68\text{M} \implies \text{UFCF}_0 = \$1,487.01\text{M}$.
* **Growth (Reconciled Single-Source SEC EDGAR 10-K):** All 6 fiscal years (`2020–2025`: `$20,375M / $23,113M / $29,279M / $25,253M / $26,724M / $29,553M`) pulled consistently from SEC EDGAR CIK `0000092122`, `us-gaap:Revenues` (resolving `v1.1.0`'s Yahoo `Operating Revenue` vs. SEC `Revenues` mismatch; sorted YoY `[-13.75%, 5.83%, 10.59%, 13.44%, 26.68%]`): Bear = `0.89%`, Base = `8.56%`, Bull = `16.90%` (advisory flag on Bull `> 12%`).

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.61% | 0.89% | 1.50% | $35,681.38 | **N/M (EV < Debt)** | $91.50 | N/M | $80.00 (Bank Low) | N/M |
| **Base** | 5.10% | 8.56% | 2.00% | $65,689.57 | **N/M (EV < Debt)** | $91.50 | N/M | $98.30 (Bank Mean) | N/M |
| **Bull** | 4.48% | 16.90% | 2.50% | $145,503.15 | **$62.76** | $91.50 | Overvalued (-31.41%) | $115.00 (Bank High) | -45.43% |

---

## 5. Compact Evaluation & Regression Test Record

| Case / Check | Method / Verification | Result | Pass / Fail | Key Note |
| :--- | :--- | :--- | :---: | :--- |
| **1. `DUK` Full Verification** (`skills/utility-dcf-screener/data/duk_snapshot.json`) | Workflow vs. `dcf_verification_script.py` | 0.00% diff across Levered FCF, After-Tax Int, `UFCF_0` (`$1,768.22M`), Weights, Base WACC (`4.9088%`), EV (`$77,060.93M`), Bear/Base/Bull intermediates, 25/25 sensitivity cells, SEC 10-K growth (`PASS`) | **PASS** | `Bear=N/M, Base=N/M, Bull=OK ($58.23)`. |
| **2. `NEE` Reconciled Consolidated CapEx Halt** (`skills/utility-dcf-screener/data/nee_fy2025_run.json`) | Consolidated FY2025 10-K CapEx (`$24,816.00M` incl. NEER `$15,704.00M`) | Halts cleanly (exit 1): `ufcf_0 (-$8,352.53M) must be > 0`; raw yfinance run emits `Reinvestment Scope Advisory` | **PASS** | Prevents inflated FPL-only CapEx valuation against consolidated OCF. |
| **3. `UGI` Positive-Equity Valuation & Replay** (`skills/utility-dcf-screener/data/ugi_snapshot.json`) | Live run + clean-workspace offline replay + verifier | 0.00% diff: `UFCF_0 = $724.54M`, WACC `7.1425%`, Base `$32.93` (+5.99% vs. market `$31.07`, -20.65% vs. Bank Mean `$41.50`), 25/25 sensitivity cells, SEC 10-K growth (`PASS`) | **PASS** | `Bear=OK, Base=OK, Bull=OK`. |
| **4. `SO` Consistent SEC Revenue Series** (`skills/utility-dcf-screener/data/so_snapshot.json`) | Single-source SEC EDGAR `us-gaap:Revenues` (all 6 years) + verifier | 0.00% diff: `UFCF_0 = $1,487.01M`, WACC `5.1020%`, EV `$65,689.57M`, Bull `$62.76`, 25/25 sensitivity cells, `mode=single_source_sec_edgar` (`PASS`) | **PASS** | Eliminates Yahoo/SEC definition jump at `2021 -> 2022`. |
| **5. Verification Hardening & Bundled Regression Suite** (`skills/utility-dcf-screener/tests/test_dcf_screener.py`) | `python3 -m unittest discover -s skills/utility-dcf-screener/tests -v` (26 tests) | Rejects `NaN`/`Inf` prices, negative `interest_expense`, `null` calculated outputs, and cross-source spliced revenue series, halts on missing `beta`/`Interest Expense`/`Tax Provision`/non-positive `Pretax Income`, detects tampering on every displayed intermediate (incl. Section 1 growth subfields, sensitivity grid & bold-cell indices), distinguishes `UNVERIFIED` provenance from `PASS`, rejects non-USD currency (explicit & legacy), reports missing/partial targets as `Unavailable`, labels clamped tax rates & benchmark assumptions (no silent offline sigma injection), and passes clean-workspace portability test | **PASS (26/26)** | Runs with Python stdlib only in `< 1s` (in-repo or standalone). |

**Execution evidence (`evidence/`):**

| File | What it shows | Result |
| :--- | :--- | :--- |
| `evidence/evidence_1_duk_verification.png` | Independent verifier on `skills/utility-dcf-screener/data/duk_snapshot.json` (11 checks + 25/25 sensitivity + SEC 10-K growth) | `[PASS] 0.00% discrepancy` |
| `evidence/evidence_2_so_verification.png` | Independent verifier on `skills/utility-dcf-screener/data/so_snapshot.json` (single-source SEC 10-K revenue consistency) | `[PASS] 0.00% discrepancy` |
| `evidence/evidence_3_ugi_offline_replay.png` | Offline replay + verification of `UGI` (`$32.93` Base) | `[PASS] 0.00% discrepancy` |
| `evidence/evidence_4_constraint_halt.png` | Financial guardrails: reconciled `NEE` consolidated `UFCF_0 <= 0` halt & `WACC <= g_term` halt | Halts cleanly (exit 1) |

---

## 6. Known Failures and Limitations

1. **Negative Consolidated `UFCF_0` in High-Growth Holding Companies (`NEE`):** When consolidated capital reinvestment (including non-regulated renewable project investments funded via tax equity / project finance) exceeds consolidated OCF plus after-tax interest, a single-stage positive-UFCF DCF is inapplicable and intentionally halts. Analysts should use sum-of-the-parts (SOTP) or multi-stage project-level models for developer/utility hybrids.
2. **No Meaningful Equity Valuation When `EV + Cash <= Total Debt` (`DUK`, `SO`):** Heavy regulated CapEx (`CapEx > OCF`) can depress baseline `UFCF_0` so DCF `EV` falls below Total Debt even for solvent utilities. The skill preserves exact raw `EV` and `implied_equity`, reports `N/M` instead of negative prices or `$0.00` clamps, and emits an Equity Bridge Advisory Flag.
3. **Terminal Value Sensitivity & Leverage:** Over 70% of Enterprise Value typically resides in Year 5 Terminal Value; Section 3's 5×5 WACC × terminal-growth sensitivity grid quantifies this exposure.
4. **USD U.S. Utility Scope Only:** Because the model anchors $R_f$ to U.S. 10-Year Treasury yields (`^TNX`) and U.S. ERP (`4.50%`), non-USD statements or mismatched quote/statement currencies are rejected rather than mixed without FX translation.
5. **Verification Scope:** `dcf_verification_script.py` verifies finiteness, currency metadata, all displayed intermediates/outputs, the 5×5 sensitivity matrix, and growth provenance from the saved snapshot; raw statement fidelity relative to primary SEC filings still relies on retrieval provenance and the investing-outflow completeness advisory.

---

## 7. Reused Work, AI Assistance, License, and Attribution

* **Reused Work:** Built upon the HKUST IEDA 4000H Tutorials 1–3 Git and WorkSwarm verification workflows.
* **AI Assistance:** WorkSwarm (`deepseek-v4-flash-0731`) and Gemini were used to structure and harden the Python scripts, bundled tests, portable Skill package, and documentation; all calculations are independently verified by `dcf_verification_script.py` and `skills/utility-dcf-screener/tests/test_dcf_screener.py`.
* **Institutional Benchmark Attribution:** U.S. Department of the Treasury 10-Year Yield (`^TNX`), SEC EDGAR XBRL Company Facts (`10-K` filings), NYU Stern (Prof. Aswath Damodaran) U.S. Implied ERP (`4.50%`), Federal Reserve long-run inflation target (`2.00%`), and U.S. Energy Information Administration (EIA) Annual Energy Outlook (<https://www.eia.gov/outlooks/aeo/>).
* **OpenJiuwen Repository Link:** <https://github.com/openJiuwen-ai/jiuwenswarm>
* **License:** MIT (see `LICENSE`).

---

## 8. Community Contribution Record

| Field | Detail |
| :--- | :--- |
| **Contribution Type / Title** | Portable Reusable Skill: `utility-dcf-screener` (Automated Utilities Unlevered DCF & Bank Benchmark Workflow) |
| **What Another Person Can Reuse** | Single self-contained `skills/utility-dcf-screener/` folder (`SKILL.md`, `requirements.txt`, `scripts/`, `data/`, `tests/`). |
| **Public GitHub URL** | <https://github.com/Ekelovet/utility-dcf-screener> (branch `main`, release `v1.2.0`) |
| **Package Version** | `v1.2.0` |
| **README Link to OpenJiuwen** | <https://github.com/openJiuwen-ai/jiuwenswarm> |
| **Verification & Portability** | 26/26 bundled regression tests pass (`python3 -m unittest discover -s skills/utility-dcf-screener/tests -v`), including clean-workspace standalone installation verification (stdlib offline + fresh `venv` install of bundled `requirements.txt`), `NaN`/`Inf` & `null` rejection, hard halts on missing `beta`/`Interest Expense`/`Tax Provision`, strict single-source enforcement (zero cross-source splicing), full intermediate + Section 1 growth subfield + 5×5 sensitivity verification, tri-state provenance checks, USD currency validation, unavailable/partial analyst target handling, reconciled `NEE` consolidated CapEx boundary halt, and consistent single-source SEC 10-K revenue for `SO`, `DUK`, `UGI`, and `NEE`. |
| **Peer Reuse or Self-Reproduction** | Self-reproduction + clean-workspace standalone installation verification. |
| **Optional Hub / PR Status** | Public GitHub tagged release route (`v1.2.0`). |
