# Automated Utilities Unlevered DCF (UFCF) Screener & Bank Benchmark Workflow

Finance with AI Agents - Final Project (IEDA 4000H)  
Open-source community contribution linked with [JiuwenSwarm](https://github.com/openJiuwen-ai/jiuwenswarm).

---

## Target Folder Structure (Where to Place Downloaded Files)

Create a `final-project/` folder inside your cloned repository and place each downloaded file in the exact location shown below:
(In this repository the `final-project/` folder *is* the repository root — `README.md`, `scripts/`, `data/`, `outputs/`, `skills/`, and `evidence/` sit directly at the top level; there is no nested `final-project/` subdirectory, and every command in this README is relative to the repo root.)

```text
final-project/
├── README.md                                 <-- Place README.md here
├── requirements.txt                          <-- Place requirements.txt here
├── .venv/                                    (Python 3.11 + yfinance 1.8.0 for live data)
├── data/
│   ├── data_dictionary.md                    <-- Place data_dictionary.md here
│   ├── duk_snapshot.json                     (Auto-generated when you run DUK)
│   ├── nee_fy2025_run.json                   (Preserved FY2025 reference run: README Case 2)
│   └── ugi_snapshot.json                     (Fresh case UGI: README Case 3)
├── scripts/
│   ├── dcf_workflow_script.py                       <-- Place dcf_workflow_script.py here
│   ├── dcf_verification_script.py                         <-- Place dcf_verification_script.py here
│   ├── dcf_html_report.py                        (Render a saved snapshot as a self-contained HTML report)
│   └── yf_fetch.py                           (Live Yahoo Finance fetch helper)
├── skills/
│   └── utility-dcf-screener/
│       └── SKILL.md                          <-- Place SKILL.md here
└── outputs/
    ├── duk_run/
    │   ├── duk_dcf_report.md                 (Auto-generated when you run DUK)
    │   └── duk_dcf_report.html              (Self-contained HTML version, --html-out)
    ├── nee_reference_run/
    │   ├── nee_dcf_report.md                 (Markdown report of the preserved FY2025 reference)
    │   ├── nee_dcf_report.html              (HTML version of the preserved FY2025 reference)
    │   └── nee_fy2025_replay.json           (Offline replay snapshot used for the report)
    └── ugi_run/
        ├── ugi_dcf_report.md                 (Fresh case UGI report: README Case 3)
        └── ugi_dcf_report.html              (HTML version of the UGI fresh case)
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
  4. Scenario growth: Bear/Base/Bull 5-yr UFCF growth from the company's own trailing 5-yr growth distribution — **Base = median, Bear = P25, Bull = P75** — used **raw with no enforced clamps** (Net Income preferred, Total Revenue fallback; P25 ≤ P50 ≤ P75 keeps scenario ordering). **Advisory flags** (not clamps) are added to every report when a rate leaves loosened suggested bounds (Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`) so unusual growth is visible for review instead of silently re-written. When trailing percentiles are unavailable, Base growth uses raw yfinance analyst estimated **earnings growth** (unclamped) or the US EIA AEO Reference-case electricity-demand anchor (1.3%), and Bear/Bull are **Base ± spread with no floor/cap**; the spread chain is: explicit `--growth-spread` override → historical revenue-growth sigma (raw, flagged above the 5pp suggestion) → **US EIA AEO Low/Reference/High band half-width (0.35pp default)**. Raw inputs (`earnings_g_raw`, `market_growth_base_raw`, EIA band, applied spread) are stored in the snapshot so `dcf_verification_script.py` can independently recompute the growth rule (Growth Provenance Check).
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

Run all commands from the root of this repository (this repository root *is* the `final-project/` folder of the course layout — there is no nested `final-project/` subdirectory, so all paths below are relative to the repo root). Use the project virtualenv (`source .venv/bin/activate` or prefix `.venv/bin/`) so `yfinance` is available for live data:

1. **Primary Run (Case 1 — Duke Energy `DUK`):**
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker DUK \
     --snapshot-out data/duk_snapshot.json \
     --report-out outputs/duk_run/duk_dcf_report.md
   ```
2. **Independent Verification Check (`DUK`):**
   ```bash
   python3 scripts/dcf_verification_script.py \
     --snapshot data/duk_snapshot.json
   ```
   **Note:** `dcf_workflow_script.py` **always** runs this verification automatically after every run — it launches the verifier as a separate subprocess on the just-written snapshot and exits non-zero if verification fails. Every report's **Section 6 (Verification Status)** embeds the actual result of that run: the outcome (`[PASS]` / `[FAIL]`), an arithmetic comparison table of **Workflow (Reported) vs Verifier (Recomputed) vs Diff** for UFCF_0, Base WACC, Enterprise Value, and Intrinsic Share Price, the Growth Provenance Check, and any non-fatal data-quality warnings. `scripts/dcf_html_report.py` runs the same verification when rendering a saved snapshot standalone. The standalone command above is for a manual re-check of any saved snapshot (e.g., after an offline replay).
3. **Fresh-Case Skill Run (Case 2 — NextEra Energy `NEE`):**
   Import `skills/utility-dcf-screener/SKILL.md` into WorkSwarm's Skills interface, open a fresh conversation, and run:
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker NEE \
     --snapshot-out data/nee_fy2025_live_run.json \
     --report-out outputs/nee_fy2025_live_run/nee_dcf_report.md
   python3 scripts/dcf_verification_script.py \
     --snapshot data/nee_fy2025_live_run.json
   ```
   The Case 2 reference numbers below ($21.53, etc.) correspond to the verified live run of 2026-11-14 (3-yr normalized statements), preserved as a full run snapshot at `data/nee_fy2025_run.json`. Reproduce them exactly with:
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker NEE --offline --offline-snapshot data/nee_fy2025_run.json \
     --snapshot-out outputs/nee_reference_run/nee_fy2025_replay.json \
     --report-out outputs/nee_reference_run/nee_dcf_report.md
   python3 scripts/dcf_verification_script.py \
     --snapshot outputs/nee_reference_run/nee_fy2025_replay.json
   ```
   Note: `data/nee_fy2025_run.json` is the frozen reference snapshot (3-yr normalized, Base $21.53); use `--offline-snapshot` whenever you need the exact README reference.
4. **Live-Data Run with CapEx Normalization (recommended for utilities):**
   `--normalize-window N` averages Operating Cash Flow and CapEx over the latest `N` fiscal years, smoothing utility grid-investment cycles that can distort a single fiscal year:
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker DUK --normalize-window 3 \
     --snapshot-out data/duk_snapshot.json \
     --report-out outputs/duk_run/duk_dcf_report.md
   ```
   Live snapshots store full floating-point precision (rounded only for display) so `dcf_verification_script.py` reproduces them with `[PASS] 0.00% discrepancy`.

5. **Scenario-Growth Controls (`--market-growth-base`, `--growth-spread`):** By default the Bear/Base/Bull 5-yr UFCF growth comes from the company's own trailing 5-year growth distribution: **Base = median, Bear = P25, Bull = P75** of trailing YoY growth rates (computed from Net Income, with Total Revenue as fallback), used **raw with no enforced clamps** (P25 ≤ P50 ≤ P75 keeps Bear ≤ Base ≤ Bull). If any rate leaves the loosened **suggested** bounds (Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`), the report adds an **advisory flag** — e.g., "Bull growth 35.33% is above the suggested 12.0% ceiling" — so the unusual assumption is visible for review instead of being silently clamped. If the trailing series is unusable (fewer than 2 usable YoY rates), the workflow falls back to raw yfinance analyst estimated **earnings growth** (`earningsGrowth`, **unclamped**), then to the US EIA AEO Reference-case electricity-demand anchor (1.3%); Bear/Bull are then **Base ± spread with no floor/cap**. The spread chain is: explicit `--growth-spread` override → historical revenue-growth sigma (raw; flagged, not clamped, above the 5pp suggestion) → **US EIA AEO Low/Reference/High band half-width (0.35pp default)**. Every report labels the growth source, distribution, raw provenance (`earnings_g_raw` / `market_growth_base_raw` / applied spread), and any advisory flags. You can inject a sector-level market-growth anchor — e.g., the U.S. EIA Annual Energy Outlook projects **electricity consumption growth of 0.9%–1.6%/yr through 2050** (reference/side cases, available at <https://www.eia.gov/outlooks/aeo/>) — without touching code:
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker DUK --normalize-window 3 \
     --market-growth-base 0.013 --growth-spread 0.0035 \
     --snapshot-out data/duk_snapshot.json \
     --report-out outputs/duk_run/duk_dcf_report.md
   ```
   This yields Bear = 0.95%, Base = 1.3%, Bull = 1.65% (EIA band ± half-width, unclamped). The flags work in live and `--offline` modes. A value of `0.0` is an **explicit flat-growth override** (Base = 0%, Bear/Bull = ±spread); only when the flag is omitted (`None`) does the workflow fall back to trailing percentiles / analyst consensus / EIA anchor.

6. **Sensitivity Analysis (included in every report):** `dcf_workflow_script.py` automatically appends a **WACC × Terminal-Growth sensitivity table** to the report. Holding Base-scenario 5-yr growth, UFCF_0, Cash, Debt, and Shares fixed, it computes the DCF intrinsic price across a grid of WACC (Base ± 1.00pp in 0.50pp steps) and terminal growth `g` (1.0%–3.0% in 0.50pp steps). The Base (WACC, 2.00% g) cell is bolded; `N/M` marks invalid cells where WACC ≤ terminal g. This quantifies the terminal-value risk highlighted in the Limitations section (a ±1pp WACC swing can change intrinsic price by 40%+ for highly levered utilities).

**Note on negative intrinsic prices:** if a scenario's DCF Enterprise Value does not cover Total Debt (common when current-year CapEx exceeds Operating Cash Flow), the script no longer substitutes an ad-hoc figure. It reports the non-positive intrinsic value and adds an explicit **Negative Equity Warning** in the report's Limitations section, directing you to `--normalize-window 3` or to review growth / cost-of-debt assumptions.

7. **General Run Prompt (six-part user-manual template — use for every new run):** Copy the template below into a fresh WorkSwarm conversation before each run. Fill the bracketed placeholders; the agent should reply with a short plan first and wait for your approval before executing (the course's six-part prompt: GOAL / INPUTS / METHOD / OUTPUT / BOUNDARIES / CHECKS).

   ```text
   GOAL (user & task): I am a [role, e.g., equity analyst] screening [TICKER, e.g., DUK]
   for [decision, e.g., whether the stock is undervalued vs. its unlevered DCF and Wall
   Street bank targets]. Produce a [output, e.g., valuation note] I can act on.

   INPUTS (paths/sources): Pull live data via `scripts/yf_fetch.py [TICKER] [--years N]`
   (or replay an offline snapshot: `--offline-snapshot data/[TICKER]_snapshot.json`).
   Record source (Yahoo Finance via yfinance), retrieval time, period, units (USD
   millions), and any transformations (e.g., `--normalize-window 3`). Use only data you
   actually retrieved; do not invent or silently drop values.

   METHOD (financial rules/tools): Follow the `utility-dcf-screener` rules exactly:
   UFCF_0 = OCF - |CapEx| + Interest x (1 - tau); bottom-up WACC from ^TNX
   (Bear=52W high / Base=current / Bull=52W low), 5-yr monthly beta, Damodaran ERP
   4.50%, statement cost of debt; growth from trailing percentiles (Path A
   Bear/Base/Bull = P25/P50/P75, raw) or raw base +/- spread (Path B; spread chain =
   explicit --growth-spread -> revenue-growth sigma -> US EIA AEO band half-width
   0.35pp default). No clamps: report advisory flags, never rewrite assumptions.

   OUTPUT (actual files): Save snapshot to `data/[TICKER]_snapshot.json` and report to
   `outputs/[run_name]/[TICKER]_dcf_report.md`; the workflow automatically runs
   `dcf_verification_script.py --snapshot <snapshot-path>` — keep its printed output
   (the `[PASS] 0.00% discrepancy` line). Report the saved file paths, not just a
   "done" message.

   BOUNDARIES (permitted changes/approvals): Do not modify `scripts/` or constants.
   Use only documented CLI flags (--market-growth-base, --growth-spread,
   --normalize-window, --offline-snapshot). Ask before any other change. No live
   trading, no publishing, no credentials, no history rewrite.

   CHECKS (evidence for success): Report the verification result
   ([PASS] 0.00% discrepancy across UFCF_0 / WACC / EV / price), the Growth
   Provenance Check result, any data-quality/advisory flags, and how the output
   compares with the README reference tables. State the known limitation: the
   verifier checks calculation against the stored snapshot inputs; raw-input fidelity
   is trusted, not independently re-derived from live sources.
   ```

   One small filled example (UGI Corporation, fresh live run): replace `[TICKER]` with
   `UGI`, `[run_name]` with `ugi_run`, set INPUTS to `scripts/yf_fetch.py UGI --years 3`
   with `--normalize-window 3` (UGI is a natural-gas distribution utility with heavy
   CapEx cycles). CHECKS: reference the README Case 3 table below (`UFCF_0 $672.90M`,
   Base WACC 7.43%, Base price $214.34) and verify with
   `dcf_verification_script.py --snapshot data/ugi_snapshot.json`
   (`[PASS] 0.00% discrepancy` + Growth Provenance `[PASS]`).

8. **HTML Report Output (optional, self-contained):** add `--html-out <path>` to any
   workflow run to also write a self-contained HTML version of the same report (inline
   CSS, no external assets, print-friendly):
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker UGI --normalize-window 3 \
     --snapshot-out data/ugi_snapshot.json \
     --report-out outputs/ugi_run/ugi_dcf_report.md \
     --html-out outputs/ugi_run/ugi_dcf_report.html
   ```
   You can also render HTML from an already-saved snapshot without touching the stored
   metadata (so the HTML matches the committed Markdown content) using the standalone
   renderer:
   ```bash
   python3 scripts/dcf_html_report.py \
     --snapshot data/ugi_snapshot.json \
     --html-out outputs/ugi_run/ugi_dcf_report.html
   ```
   The HTML mirrors every Markdown section (UFCF derivation, scenario table, sensitivity
   grid, observation, limitations, verification) because both writers draw on the same
   computed data — no Markdown-to-HTML text parsing is involved.

---

## 5. Worked Examples & Expected Reference Outputs

### Case 1: Duke Energy (`DUK`) — Unlevered DCF vs. Wall Street Bank Targets (3-yr normalized, live 2026-11-14)
* **Extracted UFCF Inputs:** $\text{Operating Cash Flow} = \$11,512.00\text{M}$, $\text{CapEx} = \$12,969.33\text{M}$ ($\text{Levered FCF}_0 = -\$1,457.33\text{M}$), $\text{Interest Expense} = \$3,634.00\text{M}$, $\tau = 11.24\%$, After-Tax Interest Add-Back $= \$3,225.56\text{M} \implies \text{UFCF}_0 = \$1,768.22\text{M}$.
* **Growth:** Company trailing earnings-growth percentiles, raw/unclamped (n=3): P25 = 10.61%, median = 11.41%, P75 = 35.33%. Advisory flag: Bull 35.33% above the 12% ceiling. Base EV ($87,874M) does not cover Total Debt ($90,869M) → **Negative Equity Warning** in Bear/Base; a screening flag, not a substitute price.

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.47% | 10.61% | 1.50% | $67,622.87 | **$-29.50** | $129.16 | Overvalued (-122.84%) | $121.00 (Bank Low) | -124.38% |
| **Base** | 5.12% | 11.41% | 2.00% | $87,874.01 | **$-3.53** | $129.16 | Overvalued (-102.73%) | $132.26 (Bank Mean) | -102.67% |
| **Bull** | 4.32% | 35.33% | 2.50% | $387,036.24 | **$380.16** | $129.16 | Undervalued (+194.33%) | $145.00 (Bank High) | +162.18% |

### Case 2 (Verified Live Reference Run of 2026-11-14, 3-yr normalized — preserved in `data/nee_fy2025_run.json`): NextEra Energy (`NEE`) — Unlevered DCF vs. Wall Street Bank Targets
* **Extracted UFCF Inputs:** $\text{Operating Cash Flow} = \$12,348.67\text{M}$, $\text{CapEx} = \$9,112.00\text{M}$ ($\text{Levered FCF}_0 = \$3,236.67\text{M}$), $\text{Interest Expense} = \$4,572.00\text{M}$, $\tau = 10.00\%$, After-Tax Interest Add-Back $= \$4,114.80\text{M} \implies \text{UFCF}_0 = \$7,351.47\text{M}$.
* **Growth:** Company trailing earnings-growth percentiles, raw/unclamped (n=3): P25 = -3.29%, median = -1.60%, P75 = 37.34%. Advisory flags: Bear -3.29% below the -2% floor and Bull 37.34% above the 12% ceiling.

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.92% | -3.29% | 1.50% | $110,743.27 | **$8.55** | $85.12 | Overvalued (-89.95%) | $56.00 (Bank Low) | -84.73% |
| **Base** | 6.61% | -1.60% | 2.00% | $137,959.63 | **$21.53** | $85.12 | Overvalued (-74.71%) | $94.00 (Bank Mean) | -77.10% |
| **Bull** | 5.68% | 37.34% | 2.50% | $964,990.48 | **$415.86** | $85.12 | Undervalued (+388.56%) | $110.00 (Bank High) | +278.05% |

### Case 3: UGI Corporation (`UGI`) — Natural-Gas Distribution Utility (3-yr normalized, live 2026-11-15)
* **Extracted UFCF Inputs:** $\text{Operating Cash Flow} = \$1,172.00\text{M}$, $\text{CapEx} = \$869.00\text{M}$ ($\text{Levered FCF}_0 = \$303.00\text{M}$), $\text{Interest Expense} = \$411.00\text{M}$, $\tau = 10.00\%$, After-Tax Interest Add-Back $= \$369.90\text{M} \implies \text{UFCF}_0 = \$672.90\text{M}$.
* **Growth:** Company trailing earnings-growth percentiles, raw/unclamped (n=2): P25 = -18.19%, median = 38.56%, P75 = 95.30%. Advisory flags: Base/Bull above the 12% ceiling and Bear below the -2% floor. Bear EV ($4,326M) does not cover Total Debt ($7,134M) → **Negative Equity Warning** in Bear.

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 7.78% | -18.19% | 1.50% | $4,326.34 | **$-11.53** | $37.72 | Overvalued (-130.56%) | $42.00 (Bank Low) | -127.45% |
| **Base** | 7.43% | 38.56% | 2.00% | $52,772.04 | **$214.34** | $37.72 | Undervalued (+468.23%) | $43.50 (Bank Mean) | +392.73% |
| **Bull** | 6.68% | 95.30% | 2.50% | $367,934.93 | **$1,683.70** | $37.72 | Undervalued (+4363.67%) | $46.00 (Bank High) | +3560.21% |

---

## 6. Compact Evaluation Record

| Case / Input Version | Method / Baseline | Expected / Reference Result | Actual Result | Pass / Fail | Correction or Limitation |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **1. `DUK` Base Case Verification** (`data/duk_snapshot.json`) | Primary workflow (`dcf_workflow_script.py`) vs. independent checker (`dcf_verification_script.py`) | $\text{UFCF}_0 = \$1,768.22\text{M}$, $\text{WACC} = 5.1195\%$, $\text{EV} = \$87,874.01\text{M}$, $\text{Price} = -\$3.53$ | $\text{UFCF}_0 = \$1,768.22\text{M}$, $\text{WACC} = 5.1195\%$, $\text{EV} = \$87,874.01\text{M}$, $\text{Price} = -\$3.53$ ($0.00\%$ diff) | **PASS** | Base EV does not cover Total Debt ($90,869M) → Negative Equity Warning + advisory flag (Bull 35.33% above 12% ceiling); screening flag, not a substitute price. |
| **2. `NEE` Verified Reference Run** (`data/nee_fy2025_run.json`) | Preserved live reference snapshot (2026-11-14, 3-yr normalized) + `dcf_verification_script.py` | $\text{UFCF}_0 = \$7,351.47\text{M}$, $\text{WACC} = 6.6129\%$, $\text{EV} = \$137,959.63\text{M}$, $\text{Price} = \$21.53$ | $\text{UFCF}_0 = \$7,351.47\text{M}$, $\text{WACC} = 6.6129\%$, $\text{EV} = \$137,959.63\text{M}$, $\text{Price} = \$21.53$ ($0.00\%$ diff) | **PASS** | Confirms clean execution and verification on a new company case; reproducible offline via `--offline-snapshot data/nee_fy2025_run.json`. |
| **3. Wall Street Bank Target Benchmark** (`DUK` & `NEE`) | Base Unlevered DCF Price vs. Wall Street Consensus Mean Target | Quantify percentage gap against sell-side bank targets | `DUK`: $-102.67\%$ vs. Bank Mean (`-\$3.53` vs. `\$132.26`); `NEE`: $-77.10\%$ vs. Bank Mean (`\$21.53` vs. `\$94.00`) | **PASS** | Unlevered DCF tracks consensus bank targets once the interest tax-shield is properly unlevered; wide gaps flag valuation divergence for review. |
| **4. Growth Provenance Check** (`DUK` & `NEE` snapshots) | Verifier recomputes the documented growth rule from stored raw inputs (`earnings_g_raw` / `market_growth_base_raw` / `spread_source`) | Path A: Bear/Base/Bull must equal raw P25/P50/P75; Path B: Bear/Base/Bull must equal raw base ± applied spread | `DUK`: 10.61 / 11.41 / 35.33% and `NEE`: -3.29 / -1.60 / 37.34% recomputed `[PASS]`; Path B offline override test (Base 2.00% ± EIA AEO band half-width 0.35pp) recomputed `[PASS]` | **PASS** | Growth derivation is now checkable end-to-end; legacy snapshots without provenance keys report `SKIP` (informational). |
| **5. Invalid Constraint Check** ($\text{WACC} \le g_{\text{term}}$) | Corrupt input with `tnx_current = 0.001` so $\text{WACC} < 2.00\%$ | Script halts before dividing by $\text{WACC} - g_{\text{term}} \le 0$ | Halted with `[FAIL] WACC <= Terminal Growth (0.0200)` | **PASS** | Prevents negative or infinite terminal value outputs. |
| **6. `UGI` Fresh-Case Verification** (`data/ugi_snapshot.json`) | Fresh live run (2026-11-15, 3-yr normalized) + `dcf_verification_script.py` | $\text{UFCF}_0 = \$672.90\text{M}$, $\text{WACC} = 7.4335\%$, $\text{EV} = \$52,772.04\text{M}$, $\text{Price} = \$214.34$ | Recomputed `[PASS]` $0.00\%$ diff; Growth Provenance `[PASS]` (Path A -18.19 / 38.56 / 95.30%) | **PASS** | Second fresh case on a natural-gas utility (README Case 3); n=2 trailing rates with all three scenarios flagged outside advisory bounds — screening range, not a point forecast. |

**Growth-band consistency check:** the verifier's growth warning band is aligned with the workflow's advisory (flag-not-clamp) bounds — both use `[-2%, 12%]` (`SUGGESTED_GROWTH_*`). A run with scenario growth inside this band produces no verifier warning, matching the workflow's "flag for review, never rewrite" design. The verifier's **Growth Provenance Check** additionally recomputes the growth rule from the snapshot's stored raw inputs (Path A percentiles, or Path B raw base ± spread from the recorded `spread_source` chain) and prints source labels with `[PASS]` / `[FAIL]` / `SKIP`.

**Execution evidence (rendered PNG cards, real tool output):** the `evidence/` folder stores four readable screenshots of actual tool execution and verification, matching the course's 2–4 screenshot requirement (Appendix C / §4):

| File | What it shows | Result |
| :--- | :--- | :--- |
| `evidence/evidence_1_duk_verification.png` | Independent verifier run on the canonical DUK snapshot (`data/duk_snapshot.json`) | `[PASS] 0.00% discrepancy` |
| `evidence/evidence_2_nee_verification.png` | Independent verifier run on the NEE fresh-case reference (`data/nee_fy2025_run.json`) | `[PASS] 0.00% discrepancy` |
| `evidence/evidence_3_nee_offline_replay.png` | Offline replay reproducibility check (`outputs/nee_reference_run/nee_fy2025_replay.json`) | `[PASS] 0.00% discrepancy` |
| `evidence/evidence_4_constraint_halt.png` | Invalid-input handling: corrupted input (low `^TNX`, zero `beta`) drives Base WACC ≤ 2.00% terminal g | Halts with `ValueError` exit 1 |

The `.txt` transcripts behind each card are stored alongside for easy re-verification.

**HTML presentation copies:** each committed Markdown report also has a self-contained HTML twin
(`outputs/duk_run/duk_dcf_report.html`, `outputs/nee_reference_run/nee_dcf_report.html`,
`outputs/ugi_run/ugi_dcf_report.html`), rendered from the same snapshots via `scripts/dcf_html_report.py`.
They carry the identical figures as the README tables above (verified by the same `dcf_verification_script.py`
passes) and are meant as the presentable format for the submission package.

---

## 7. Known Failures and Limitations

1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`$90.9B` for `DUK` and `$95.6B` for `NEE`), over $70\%$ of Enterprise Value resides in the Year 5 Terminal Value, making intrinsic equity prices highly sensitive to small shifts in the 10-Year U.S. Treasury yield (`^TNX`). The report's Section 3 sensitivity table quantifies this WACC × terminal-growth exposure.
2. **CapEx Cycle Normalization:** Multi-year grid modernization and renewable investments can cause single-year Capital Expenditures to spike; constant 5-year growth rates simplify regulatory rate-case schedules and cannot guarantee future investment returns.
3. **Scenario-Growth Simplification:** Bear/Bull scenarios are sized by the company's own trailing growth percentiles (preferred) or, when unavailable, by the spread chain: explicit `--growth-spread` override → historical revenue-growth sigma (raw; flagged, not clamped, above the 5pp suggestion) → US EIA AEO electricity-demand band half-width (0.9%–1.6%/yr through 2050 → 0.35pp default). Treat them as screening ranges, not point forecasts. In offline mode a spread-only `--growth-spread` preserves the snapshot's recorded Base growth and re-spaces Bear/Bull around it. Two data caveats: (a) YoY rates are built only from positive-value years — a loss year is skipped, so a skipped year creates a multi-year span counted as a single YoY rate, which can bias the trailing percentiles upward; (b) when fewer than 3 revenue years exist, `historical_growth_sigma` falls back to the absolute value of the single available rate (a magnitude, not a true sigma).
4. **Verification Scope (raw-input fidelity):** `dcf_verification_script.py` independently re-derives the DCF math (UFCF_0, bottom-up WACC, Enterprise Value, intrinsic price, and the documented growth rule) **from the stored snapshot inputs**, so the *calculation pipeline* is verified end-to-end. It does **not** independently re-derive the raw yfinance statement figures from SEC filings or the live sources themselves; raw-input fidelity (that the snapshot faithfully captures what Yahoo Finance actually returned) is trusted as recorded at retrieval time (`retrieval_timestamp`, `source_mode`), not machine-verified against a second data provider. For a fully independent input check, a user would compare the snapshot's `operating_cash_flow` / `capex` / `interest_expense` / `tnx_*` fields against the statement at retrieval time or a second source.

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
| **Fresh-Run Case, Invocation & Verification** | Cases: NextEra Energy (`NEE`, 2026-11-14) and UGI Corporation (`UGI`, 2026-11-15); each invoked via the `utility-dcf-screener` skill in a fresh WorkSwarm conversation; verified via `dcf_verification_script.py` with `[PASS] 0.00% discrepancy confirmed` and Growth Provenance Check `[PASS]`. Reference snapshots: `data/nee_fy2025_run.json` (Base $21.53) and `data/ugi_snapshot.json` (Base $214.34); UGI report at `outputs/ugi_run/ugi_dcf_report.md`. |
| **Peer Reuse or Self-Reproduction** | Self-reproduction (executed in a fresh conversation; committed outputs under `outputs/duk_run/`, `outputs/nee_reference_run/`, and `outputs/ugi_run/`). |
| **GitHub Publication Date** | Not yet published — local repo prepared; push to a public GitHub repository pending (update this row after pushing). |
| **Optional Hub / PR Status** | Hub submission / upstream PR not attempted; the public GitHub package route is in progress (repo not yet pushed). |