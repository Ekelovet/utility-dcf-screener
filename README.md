# Automated Utilities Unlevered DCF (UFCF) Screener & Bank Benchmark Workflow

Finance with AI Agents - Final Project (IEDA 4000H)  
Open-source community contribution linked with [JiuwenSwarm](https://github.com/openJiuwen-ai/jiuwenswarm).

---

## Target Folder Structure (Where to Place Downloaded Files)

Create a `final-project/` folder inside your cloned repository and place each downloaded file in the exact location shown below:

```text
final-project/
├── README.md                                 <-- Place README.md here
├── requirements.txt                          <-- Place requirements.txt here
├── .venv/                                    (Python 3.11 + yfinance 1.8.0 for live data)
├── data/
│   ├── data_dictionary.md                    <-- Place data_dictionary.md here
│   ├── duk_snapshot.json                     (Auto-generated when you run DUK)
│   ├── nee_snapshot.json                     (Auto-generated when you run NEE)
│   └── nee_fy2025_run.json                   (Preserved FY2025 reference run: README Case 2)
├── scripts/
│   ├── dcf_workflow_script.py                       <-- Place dcf_workflow_script.py here
│   ├── dcf_verification_script.py                         <-- Place dcf_verification_script.py here
│   └── yf_fetch.py                           (Live Yahoo Finance fetch helper)
├── skills/
│   └── utility-dcf-screener/
│       └── SKILL.md                          <-- Place SKILL.md here
└── outputs/
    ├── duk_run/
    │   └── duk_dcf_report.md                 (Auto-generated when you run DUK)
    └── nee_fresh_run/
        └── nee_dcf_report.md                 (Auto-generated when you run NEE)
```

---

## 1. Project, User, and Supported Scope

* **Project / Capability Name:** `utility-dcf-screener`
* **Finance User & Task:** Private equity and fundamental equity analysts screening companies in the Utilities sector (e.g., Duke Energy `DUK`, NextEra Energy `NEE`) to determine whether a stock is undervalued or overvalued relative to its intrinsic cash flows and Wall Street sell-side bank consensus targets.
* **Supported Scope:**
  1. Automated extraction of financial statement lines (Cash Flow Statement, Balance Sheet, Income Statement) and 10-Year U.S. Treasury yields (`^TNX`) via `yfinance`, saved to a dated JSON audit snapshot.
  2. True **Unlevered Free Cash Flow ($\text{UFCF}_0$)** derivation by adding back after-tax interest expense to Levered Free Cash Flow:
     $$\text{UFCF}_0 = (\text{Operating Cash Flow} - |\text{CapEx}|) + \text{Interest Expense} \times (1 - \tau)$$
  3. Objective bottom-up $\text{WACC}$ derivation across Bear, Base, and Bull scenarios using 10-Year U.S. Treasury yields (`^TNX` 52W High, Current, and 52W Low), 5-year monthly $\beta$, NYU Stern (Prof. Aswath Damodaran) U.S. Implied ERP ($4.50\%$), and actual statement cost of debt.
  4. Scenario growth: Bear/Base/Bull 5-yr UFCF growth from the company's own trailing 5-yr growth distribution — **Base = median, Bear = P25, Bull = P75**, used **raw with no enforced clamps** (Net Income preferred, Total Revenue fallback; P25 ≤ P50 ≤ P75 keeps scenario ordering). **Advisory flags** (not clamps) are added to every report when a rate leaves loosened suggested bounds (Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`) so unusual growth is visible for review instead of silently re-written. Falls back to yfinance analyst estimated **earnings growth** (closest FCF-growth proxy, sanity-clamped 2.5%–7.5%) or the US EIA AEO market-growth anchor (~1.3%) when trailing data is unavailable; optionally overridden with a sector market-growth anchor via `--market-growth-base` / `--growth-spread`.
  5. 5-year Unlevered DCF valuation (Perpetuity Growth Method) bridged to Intrinsic Share Price and benchmarked against current market prices and Wall Street Bank Low, Mean, and High target prices.
  6. Built-in **WACC × Terminal-Growth sensitivity table** in every report so analysts can see how intrinsic price moves with the two most uncertain inputs before committing to a deeper review.

---

## 2. Required Software & Model Access

* **Python Version:** Python 3.10+ (uses standard library; `yfinance>=0.2.40` supported for live extraction with automatic offline fallback).
* **Project Virtual Environment (recommended):** This project includes a `.venv/` (Python 3.11 + `yfinance 1.8.0`) so the agent can pull **live** Yahoo Finance data on this machine. Activate or call it directly:
  ```bash
  source .venv/bin/activate        # then use `python` / `pip`
  # or call directly:
  .venv/bin/python3 scripts/yf_fetch.py DUK
  ```
  If you rebuild the environment from scratch: `python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt`.
* **Live Data Fetch Helper:** `scripts/yf_fetch.py` returns a compact JSON payload (price, market cap, beta, Wall Street low/mean/high targets, latest statement lines, and `^TNX` 10-Year Treasury current/52W high/low) for any ticker:
  ```bash
  .venv/bin/python3 scripts/yf_fetch.py DUK            # latest fiscal year
  .venv/bin/python3 scripts/yf_fetch.py NEE --years 3  # 3-yr averaged OCF/CapEx
  ```
* **WorkSwarm Version:** Classroom version v0.2.5.beta+ (Single-Agent mode).
* **Model Service:** Course OpenAI-compatible gateway (`deepseek-v4-flash-0731`).

---

## 3. Input Files, Units, Sources, and Data-Access Instructions

* **Primary Data Source:** Extracted programmatically via `yfinance` from official financial statements (Cash Flow Statement, Balance Sheet, Income Statement), summary market statistics, sell-side analyst consensus target prices, and the U.S. 10-Year Treasury Yield index (`^TNX`).
* **Offline Fallback Snapshot:** no company figures are hardcoded in source code; offline mode loads the last saved run snapshot `data/<ticker>_snapshot.json` (e.g., `data/duk_snapshot.json`), or any specific snapshot via `--offline-snapshot <path>` (e.g., the preserved FY2025 NEE reference run `data/nee_fy2025_run.json`), so the workflow remains 100% reproducible offline or under classroom rate limits.
* **Units & Currency:** All dollar figures in snapshots and tables are scaled to **USD millions** (except per-share prices in USD and rates in decimals/percentages). Full floating-point precision is retained internally and rounded to two decimal places for display. See `data/data_dictionary.md` for full field definitions.

---

## 4. How to Start (Exact Commands & Skill Invocation — `DUK`/`NEE` shown as worked examples; substitute any utility ticker)

Run all commands from the root of your repository (or from inside `final-project/`). Use the project virtualenv (`source .venv/bin/activate` or prefix `.venv/bin/`) so `yfinance` is available for live data:

1. **Primary Run (Case 1 — Duke Energy `DUK`):**
   ```bash
   python3 final-project/scripts/dcf_workflow_script.py \
     --ticker DUK \
     --snapshot-out final-project/data/duk_snapshot.json \
     --report-out final-project/outputs/duk_run/duk_dcf_report.md
   ```
2. **Independent Verification Check (`DUK`):**
   ```bash
   python3 final-project/scripts/dcf_verification_script.py \
     --snapshot final-project/data/duk_snapshot.json
   ```
3. **Fresh-Case Skill Run (Case 2 — NextEra Energy `NEE`):**
   Import `final-project/skills/utility-dcf-screener/SKILL.md` into WorkSwarm's Skills interface, open a fresh conversation, and run:
   ```bash
   python3 final-project/scripts/dcf_workflow_script.py \
     --ticker NEE \
     --snapshot-out final-project/data/nee_snapshot.json \
     --report-out final-project/outputs/nee_fresh_run/nee_dcf_report.md
   python3 final-project/scripts/dcf_verification_script.py \
     --snapshot final-project/data/nee_snapshot.json
   ```
   The Case 2 reference numbers below ($78.79, etc.) correspond to the verified FY2025 data, preserved as a full run snapshot at `data/nee_fy2025_run.json`. Reproduce them exactly with:
   ```bash
   python3 final-project/scripts/dcf_workflow_script.py \
     --ticker NEE --offline --offline-snapshot final-project/data/nee_fy2025_run.json \
     --snapshot-out final-project/data/nee_fy2025_replay.json \
     --report-out final-project/outputs/nee_reference_run/nee_dcf_report.md
   python3 final-project/scripts/dcf_verification_script.py \
     --snapshot final-project/data/nee_fy2025_replay.json
   ```
   Note: `data/nee_snapshot.json` holds the most recent live run (today: Base $36.50), so use `--offline-snapshot` whenever you need the exact README reference.
4. **Live-Data Run with CapEx Normalization (recommended for utilities):**
   `--normalize-window N` averages Operating Cash Flow and CapEx over the latest `N` fiscal years, smoothing utility grid-investment cycles that can distort a single fiscal year:
   ```bash
   python3 final-project/scripts/dcf_workflow_script.py \
     --ticker DUK --normalize-window 3 \
     --snapshot-out final-project/data/duk_snapshot.json \
     --report-out final-project/outputs/duk_run/duk_dcf_report.md
   ```
   Live snapshots store full floating-point precision (rounded only for display) so `dcf_verification_script.py` reproduces them with `[PASS] 0.00% discrepancy`.

5. **Scenario-Growth Controls (`--market-growth-base`, `--growth-spread`):** By default the Bear/Base/Bull 5-yr UFCF growth comes from the company's own trailing 5-year growth distribution: **Base = median, Bear = P25, Bull = P75** of trailing YoY growth rates (computed from Net Income, with Total Revenue as fallback), used **raw with no enforced clamps** (P25 ≤ P50 ≤ P75 keeps Bear ≤ Base ≤ Bull). If any rate leaves the loosened **suggested** bounds (Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`), the report adds an **advisory flag** — e.g., "Bull growth 13.2% is above the suggested 12.0% ceiling" — so the unusual assumption is visible for review instead of being silently clamped. If the trailing series is unusable (fewer than 2 usable YoY rates), the workflow falls back to yfinance analyst estimated **earnings growth** (`earningsGrowth`, sanity-clamped 2.5%–7.5%), then to the US EIA AEO electricity-demand anchor (~1.3%). Every report labels the growth source and distribution it used (e.g., "Company trailing 5-yr earnings-growth median" plus the raw trailing P25/median/P75 rates). You can instead inject a sector-level market-growth anchor — e.g., the U.S. EIA Annual Energy Outlook projects **electricity consumption growth of 0.9%–1.6%/yr through 2050** (reference/side cases, available at <https://www.eia.gov/outlooks/aeo/>) — without touching code:
   ```bash
   python3 final-project/scripts/dcf_workflow_script.py \
     --ticker DUK --normalize-window 3 \
     --market-growth-base 0.013 --growth-spread 0.0035 \
     --snapshot-out final-project/data/duk_snapshot.json \
     --report-out final-project/outputs/duk_run/duk_dcf_report.md
   ```
   This yields Bear ≈ 1.0%, Base ≈ 1.3%, Bull ≈ 1.65% (the EIA demand band; the 0.9% low case is floored at 1.0%). The flags work in live and `--offline` modes.

6. **Sensitivity Analysis (included in every report):** `dcf_workflow_script.py` automatically appends a **WACC × Terminal-Growth sensitivity table** to the report. Holding Base-scenario 5-yr growth, UFCF_0, Cash, Debt, and Shares fixed, it computes the DCF intrinsic price across a grid of WACC (Base ± 1.00pp in 0.50pp steps) and terminal growth `g` (1.0%–3.0% in 0.50pp steps). The Base (WACC, 2.00% g) cell is bolded; `N/M` marks invalid cells where WACC ≤ terminal g. This quantifies the terminal-value risk highlighted in the Limitations section (a ±1pp WACC swing can change intrinsic price by 40%+ for highly levered utilities).

**Note on negative intrinsic prices:** if a scenario's DCF Enterprise Value does not cover Total Debt (common when current-year CapEx exceeds Operating Cash Flow), the script no longer substitutes an ad-hoc figure. It reports the non-positive intrinsic value and adds an explicit **Negative Equity Warning** in the report's Limitations section, directing you to `--normalize-window 3` or to review growth / cost-of-debt assumptions.

---

## 5. Worked Examples & Expected Reference Outputs

### Case 1: Duke Energy (`DUK`) — Unlevered DCF vs. Wall Street Bank Targets
* **Extracted UFCF Inputs:** $\text{Operating Cash Flow} = \$11,850.00\text{M}$, $\text{CapEx} = \$9,450.00\text{M}$ ($\text{Levered FCF}_0 = \$2,400.00\text{M}$), $\text{Interest Expense} = \$3,350.00\text{M}$, $\tau = 16.50\%$, After-Tax Interest Add-Back $= \$2,797.25\text{M} \implies \text{UFCF}_0 = \$5,197.25\text{M}$.

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.79% | 2.50% | 1.50% | $128,802.96 | **$66.13** | $115.00 | Overvalued (-42.49%) | $106.00 (Bank Low) | -37.61% |
| **Base** | 5.29% | 4.20% | 2.00% | $178,407.61 | **$130.39** | $115.00 | Undervalued (+13.38%) | $124.00 (Bank Mean) | +5.15% |
| **Bull** | 4.85% | 5.80% | 2.50% | $263,936.51 | **$241.17** | $115.00 | Undervalued (+109.72%) | $138.00 (Bank High) | +74.76% |

### Case 2 (Verified FY2025 Reference Run — preserved in `data/nee_fy2025_run.json`): NextEra Energy (`NEE`) — Unlevered DCF vs. Wall Street Bank Targets
* **Extracted UFCF Inputs:** $\text{Operating Cash Flow} = \$13,200.00\text{M}$, $\text{CapEx} = \$8,200.00\text{M}$ ($\text{Levered FCF}_0 = \$5,000.00\text{M}$), $\text{Interest Expense} = \$3,100.00\text{M}$, $\tau = 18.00\%$, After-Tax Interest Add-Back $= \$2,542.00\text{M} \implies \text{UFCF}_0 = \$7,542.00\text{M}$.

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.49% | 4.00% | 1.50% | $171,320.99 | **$49.04** | $82.00 | Overvalued (-40.20%) | $73.00 (Bank Low) | -32.83% |
| **Base** | 5.99% | 6.20% | 2.00% | $232,454.64 | **$78.79** | $82.00 | Overvalued (-3.92%) | $89.50 (Bank Mean) | -11.97% |
| **Bull** | 5.50% | 8.00% | 2.50% | $330,339.04 | **$126.42** | $82.00 | Undervalued (+54.17%) | $102.00 (Bank High) | +23.94% |

---

## 6. Compact Evaluation Record

| Case / Input Version | Method / Baseline | Expected / Reference Result | Actual Result | Pass / Fail | Correction or Limitation |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **1. `DUK` Base Case Verification** (`data/duk_snapshot.json`) | Primary workflow (`dcf_workflow_script.py`) vs. independent checker (`dcf_verification_script.py`) | $\text{UFCF}_0 = \$5,197.25\text{M}$, $\text{WACC} = 5.2853\%$, $\text{EV} = \$178,407.61\text{M}$, $\text{Price} = \$130.39$ | $\text{UFCF}_0 = \$5,197.25\text{M}$, $\text{WACC} = 5.2853\%$, $\text{EV} = \$178,407.61\text{M}$, $\text{Price} = \$130.39$ ($0.00\%$ diff) | **PASS** | Adding back after-tax interest prevents double-counting debt service. |
| **2. `NEE` Verified FY2025 Reference Run** (`data/nee_fy2025_run.json`) | Preserved FY2025 reference snapshot + `dcf_verification_script.py` | $\text{UFCF}_0 = \$7,542.00\text{M}$, $\text{WACC} = 5.9934\%$, $\text{EV} = \$232,454.64\text{M}$, $\text{Price} = \$78.79$ | $\text{UFCF}_0 = \$7,542.00\text{M}$, $\text{WACC} = 5.9934\%$, $\text{EV} = \$232,454.64\text{M}$, $\text{Price} = \$78.79$ ($0.00\%$ diff) | **PASS** | Confirms clean execution and verification on a new company case; reproducible offline via `--offline-snapshot data/nee_fy2025_run.json`. |
| **3. Wall Street Bank Target Benchmark** (`DUK` & `NEE`) | Base Unlevered DCF Price vs. Wall Street Consensus Mean Target | Quantify percentage gap against sell-side bank targets | `DUK`: $+5.15\%$ vs. Bank Mean (`$130.39` vs. `$124.00`); `NEE`: $-11.97\%$ vs. Bank Mean (`$78.79` vs. `$89.50`) | **PASS** | Unlevered DCF closely tracks consensus bank targets once interest tax-shield is properly unlevered. |
| **4. Invalid Constraint Check** ($\text{WACC} \le g_{\text{term}}$) | Corrupt input with `tnx_current = 0.001` so $\text{WACC} < 2.00\%$ | Script halts before dividing by $\text{WACC} - g_{\text{term}} \le 0$ | Halted with `[FAIL] WACC <= Terminal Growth (0.0200)` | **PASS** | Prevents negative or infinite terminal value outputs. |

**Growth-band consistency check:** the verifier's growth warning band is aligned with the workflow's advisory (flag-not-clamp) bounds — both use `[-2%, 12%]` (`SUGGESTED_GROWTH_*`). A run with scenario growth inside this band produces no verifier warning, matching the workflow's "flag for review, never rewrite" design.

---

## 7. Known Failures and Limitations

1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`$78.2B` for `DUK` and `$72.4B` for `NEE`), over $70\%$ of Enterprise Value resides in the Year 5 Terminal Value, making intrinsic equity prices highly sensitive to small shifts in the 10-Year U.S. Treasury yield (`^TNX`). The report's Section 3 sensitivity table quantifies this WACC × terminal-growth exposure.
2. **CapEx Cycle Normalization:** Multi-year grid modernization and renewable investments can cause single-year Capital Expenditures to spike; constant 5-year growth rates simplify regulatory rate-case schedules and cannot guarantee future investment returns.
3. **Scenario-Growth Simplification:** Bull/Bear spreads are driven by historical revenue volatility or an explicit sector anchor (e.g., EIA AEO electricity demand growth of 0.9%–1.6%/yr through 2050) rather than by a full scenario model; treat them as screening ranges, not point forecasts.

---

## 8. Reused Work, AI Assistance, License, and Attribution

* **Reused Work:** Built upon the HKUST IEDA 4000H Tutorials 1–3 Git and WorkSwarm verification workflows.
* **AI Assistance:** WorkSwarm (`deepseek-v4-flash-0731`) and Gemini were used to structure the Python scripts, `SKILL.md` packaging, and documentation; all mathematical formulas and outputs were independently verified via `dcf_verification_script.py`.
* **Institutional Benchmark Attribution:** U.S. Department of the Treasury 10-Year Yield (`^TNX`), NYU Stern (Prof. Aswath Damodaran) U.S. Implied ERP ($4.50\%$), Federal Reserve long-run inflation target ($2.00\%$), and U.S. Energy Information Administration (EIA) Annual Energy Outlook electricity-demand growth projections (optional sector anchor: <https://www.eia.gov/outlooks/aeo/>).
* **OpenJiuwen Repository Link:** <https://github.com/openJiuwen-ai/jiuwenswarm>
* **License:** MIT (see `LICENSE`).

---

## 9. Community Contribution Record

| Field | Detail |
| :--- | :--- |
| **Contribution Type / Title** | Reusable Regular Skill: `utility-dcf-screener` (Automated Utilities Unlevered DCF & Bank Benchmark Workflow) |
| **What Another Person Can Reuse** | `skills/utility-dcf-screener/SKILL.md`, `scripts/dcf_workflow_script.py` (automated statement extraction + UFCF & bottom-up WACC engine), and `scripts/dcf_verification_script.py` (independent checker). |
| **Public GitHub URL + Exact Commit** | `https://github.com/YOUR_GITHUB_USERNAME/finance-ai-mini-demo/commit/YOUR_COMMIT_HASH` *(Update after pushing)* |
| **Package Version** | `v1.0.0` |
| **README Link to OpenJiuwen** | <https://github.com/openJiuwen-ai/jiuwenswarm> |
| **Fresh-Run Case, Invocation & Verification** | Case: NextEra Energy (`NEE`); invoked via `utility-dcf-screener` skill in a fresh WorkSwarm conversation; verified via `dcf_verification_script.py` with `[PASS] 0.00% discrepancy confirmed`. |
| **Peer Reuse or Self-Reproduction** | Self-reproduction (executed in a fresh conversation and clean output directory `outputs/nee_fresh_run/`). |
| **GitHub Publication Date** | Not yet published — local repo prepared; push to a public GitHub repository pending (update this row after pushing). |
| **Optional Hub / PR Status** | Hub submission / upstream PR not attempted; the public GitHub package route is in progress (repo not yet pushed). |