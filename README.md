# Automated DCF Modelling Skill for Utility Companies in the US

Finance with AI Agents - Final Project (IEDA 4000H)  
Open-source community contribution linked with [JiuwenSwarm](https://github.com/openJiuwen-ai/jiuwenswarm).

---

## Repository Structure

All paths and commands in this README are relative to the repository root:

```text
.
├── README.md                                 # Project overview, methodology, and worked examples
├── LICENSE                                   # MIT license
├── requirements.txt                          # Python dependency (yfinance>=0.2.40)
├── data/
│   ├── data_dictionary.md                    # Complete snapshot field & formula definitions
│   ├── duk_snapshot.json                     # Verified DUK 3-yr normalized snapshot (Case 1)
│   ├── nee_fy2025_run.json                   # Verified NEE FY2025 reference snapshot (Case 2)
│   ├── ugi_snapshot.json                     # Verified UGI FY2026 fresh-case snapshot (Case 3)
│   └── so_snapshot.json                      # Verified SO FY2025 WorkSwarm self-reproduction snapshot
├── scripts/
│   ├── dcf_workflow_script.py                # Main UFCF / WACC / DCF engine & MD/HTML report writer
│   ├── dcf_verification_script.py            # Independent §6 verifier (arithmetic, N/M iff, provenance)
│   ├── dcf_html_report.py                    # Standalone self-contained HTML renderer from snapshot
│   └── yf_fetch.py                           # Optional standalone Yahoo Finance JSON inspection CLI
├── skills/
│   └── utility-dcf-screener/
│       └── SKILL.md                          # Reusable WorkSwarm Regular Skill package definition
├── evidence/
│   ├── evidence_1_duk_verification.png       # Rendered card: DUK verification & N/M equity check [PASS]
│   ├── evidence_2_nee_verification.png       # Rendered card: NEE 5-yr revenue verification [PASS]
│   ├── evidence_3_nee_offline_replay.png     # Rendered card: NEE offline replay reproducibility [PASS]
│   ├── evidence_4_constraint_halt.png        # Rendered card: WACC <= g_term guardrail halt (exit 1)
│   └── ev1..ev4_*.txt                        # Raw execution transcripts behind each PNG card
└── outputs/
    ├── duk_run/
    │   ├── duk_dcf_report.md                 # DUK Markdown valuation report (Case 1)
    │   └── duk_dcf_report.html               # DUK self-contained HTML valuation report
    ├── nee_reference_run/
    │   ├── nee_dcf_report.md                 # NEE Markdown valuation report (Case 2)
    │   ├── nee_dcf_report.html               # NEE self-contained HTML valuation report
    │   └── nee_fy2025_replay.json            # Offline replay snapshot verifying reproducibility
    ├── ugi_run/
    │   ├── ugi_dcf_report.md                 # UGI Markdown valuation report (Case 3)
    │   └── ugi_dcf_report.html               # UGI self-contained HTML valuation report
    └── so_fresh_run/
        ├── so_dcf_report.md                  # SO Markdown valuation report (WorkSwarm self-reproduction)
        └── so_dcf_report.html                # SO self-contained HTML valuation report
```

---

## 1. Project, User, and Supported Scope

* **Project / Capability Name:** `utility-dcf-screener`
* **Finance User & Task:** Private equity and fundamental equity analysts screening companies in the Utilities sector (e.g., Duke Energy `DUK`, NextEra Energy `NEE`, UGI Corporation `UGI`, The Southern Company `SO`) to determine whether a stock is undervalued or overvalued relative to its intrinsic cash flows and Wall Street sell-side bank consensus targets.
* **Supported Scope:**
  1. Automated extraction of financial statement lines (Cash Flow Statement, Balance Sheet, Income Statement) and 10-Year U.S. Treasury yields (`^TNX`) via `yfinance`, supplemented by official **SEC EDGAR XBRL `companyfacts` (`10-K` filings)** when `yfinance` returns fewer than 6 annual periods, saved to a dated JSON audit snapshot.
  2. True **Unlevered Free Cash Flow ($\text{UFCF}_0$)** derivation by adding back after-tax interest expense to Levered Free Cash Flow:
     $$\text{UFCF}_0 = (\text{Operating Cash Flow} - |\text{CapEx}|) + \text{Interest Expense} \times (1 - \tau)$$
  3. Objective bottom-up $\text{WACC}$ derivation across Bear, Base, and Bull scenarios using 10-Year U.S. Treasury yields (`^TNX` 52W High, Current, and 52W Low), 5-year monthly $\beta$, NYU Stern (Prof. Aswath Damodaran) U.S. Implied ERP ($4.50\%$), and actual statement cost of debt.
  4. Scenario growth: Bear/Base/Bull 5-yr UFCF growth from the company's own historical YoY growth series (up to 5 annual rates sorted ascending $g_{(1)} \le \dots \le g_{(n)}$, **Total/Operating Revenue preferred** with SEC EDGAR 10-K backfill for full 5-yr coverage, Net Income fallback) via the **trimmed-average method** — for $n = 5$, **Bear = $\text{mean}(g_{(1)}, g_{(2)}, g_{(3)})$** (bottom 3), **Base = $\text{mean}(g_{(1)}, \dots, g_{(5)})$** (all 5), **Bull = $\text{mean}(g_{(3)}, g_{(4)}, g_{(5)})$** (median, second-highest, highest), used **raw with no enforced clamps**. When $2 \le n < 5$, the same conceptual split is applied cleanly with $k = \lceil n/2 \rceil$ (Bear = mean of bottom $k$, Base = mean of all $n$, Bull = mean of top $k$) and a labeled **sample-size advisory warning** states the exact $n$ used. **Advisory flags** (not clamps) are added to every report when a rate leaves suggested advisory bounds (Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`) so unusual growth is visible for review instead of silently re-written. When fewer than 2 valid historical YoY rates exist, Base growth falls back explicitly to raw yfinance analyst estimated **earnings growth** (unclamped) or the US EIA AEO Reference-case electricity-demand anchor (1.3%), and Bear/Bull are **Base ± spread with no floor/cap**; the spread chain is: explicit `--growth-spread` override → historical revenue-growth sigma (raw, flagged above the 5pp suggestion) → **US EIA AEO Low/Reference/High band half-width (0.35pp default)**. Raw inputs (`historical_growth_series`, `earnings_g_raw`, `market_growth_base_raw`, EIA band, applied spread) are stored in the snapshot so `dcf_verification_script.py` can independently recompute the growth rule (Growth Provenance Check).
  5. 5-year Unlevered DCF valuation (Perpetuity Growth Method) bridged to Intrinsic Share Price and benchmarked against current market prices and Wall Street Bank Low, Mean, and High target prices.
  6. Built-in **WACC × Terminal-Growth sensitivity table** in every report so analysts can see how intrinsic price moves with the two most uncertain inputs before committing to a deeper review.

---

## 2. Required Software & Model Access

* **Python Version:** Python 3.10+ (offline replay, standalone HTML rendering, SEC EDGAR backfill, and independent verification use the standard library only; `yfinance>=0.2.40` is used for live Yahoo Finance extraction).
* **Local Virtual Environment (recommended):** Create a local `.venv/` (gitignored; not tracked in the repository) so live Yahoo Finance data can be pulled:
  ```bash
  python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt
  source .venv/bin/activate        # then use `python3`
  ```
* **Optional Live Data Inspection Helper:** `scripts/yf_fetch.py` is an optional standalone CLI that prints a compact Yahoo Finance JSON payload (price, market cap, beta, Wall Street targets, latest statement lines, and `^TNX`) for quick ad-hoc inspection (`dcf_workflow_script.py` fetches directly from `yfinance` and SEC EDGAR without requiring `yf_fetch.py`):
  ```bash
  .venv/bin/python3 scripts/yf_fetch.py DUK            # latest fiscal year
  .venv/bin/python3 scripts/yf_fetch.py NEE --years 3  # 3-yr averaged OCF/CapEx
  ```
* **WorkSwarm Version:** WorkSwarm v0.2.5.beta+ (Single-Agent mode).
* **Model Service:** OpenAI-compatible gateway (`deepseek-v4-flash-0731`).

---

## 3. Input Files, Units, Sources, and Data-Access Instructions

* **Primary Data Sources:** Extracted programmatically via `yfinance` from official financial statements (Cash Flow Statement, Balance Sheet, Income Statement), summary market statistics, Yahoo Finance sell-side analyst consensus target prices (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice` — anonymous aggregated Low / Mean / High consensus across covering Wall Street brokerages; individual bank names are not exposed by `yfinance`), and the U.S. 10-Year Treasury Yield index (`^TNX`), supplemented by official **SEC EDGAR XBRL `companyfacts` (`10-K` filings)** to obtain a full 5-year historical revenue growth series.
* **Offline Fallback Snapshot:** no company figures are hardcoded in source code; offline mode loads the last saved run snapshot `data/<ticker>_snapshot.json` (e.g., `data/duk_snapshot.json`), or any specific snapshot via `--offline-snapshot <path>` (e.g., the preserved FY2025 NEE reference run `data/nee_fy2025_run.json`), so the workflow remains 100% reproducible offline or under API rate limits.
* **Units & Currency:** All dollar figures in snapshots and tables are scaled to **USD millions** (except per-share prices in USD and rates in decimals/percentages). Full floating-point precision is retained internally and rounded to two decimal places for display. See `data/data_dictionary.md` for full field definitions.

---

## 4. How to Start (Exact Commands & Skill Invocation — `DUK`/`NEE` shown as worked examples; substitute any utility ticker)

Run all commands from the root of this repository. Activate your virtual environment (`source .venv/bin/activate` or prefix `.venv/bin/`) so `yfinance` is available for live data:

1. **Primary Run (Case 1 — Duke Energy `DUK`, 3-yr normalized):**
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker DUK --normalize-window 3 \
     --snapshot-out data/duk_snapshot.json \
     --report-out outputs/duk_run/duk_dcf_report.md \
     --html-out outputs/duk_run/duk_dcf_report.html
   ```
2. **Independent Verification Check (`DUK`):**
   ```bash
   python3 scripts/dcf_verification_script.py \
     --snapshot data/duk_snapshot.json
   ```
   **Note:** `dcf_workflow_script.py` **always** runs this verification automatically after every run — it launches the verifier as a separate subprocess on the just-written snapshot and exits non-zero if verification fails. Every report's **Section 6 (Verification Status)** embeds the actual result of that run: the outcome (`[PASS]` / `[FAIL]`), an arithmetic comparison table of **Workflow (Reported) vs Verifier (Recomputed) vs Diff** for `UFCF_0`, `Base WACC`, `Enterprise Value (Base)`, raw `Implied Equity (Base)`, `Intrinsic Share Price (Base)` (asserting `N/M` if and only if recomputed `Implied Equity <= 0`), and `Scenario N/M Status (Bear/Base/Bull)`, the Growth Provenance Check, and any non-fatal data-quality warnings. `scripts/dcf_html_report.py` runs the same verification when rendering a saved snapshot standalone. The standalone command above is for a manual re-check of any saved snapshot (e.g., after an offline replay).
3. **Fresh-Case Skill Run (Case 2 — NextEra Energy `NEE`):**
   Import `skills/utility-dcf-screener/SKILL.md` into WorkSwarm's Skills interface, open a fresh conversation, and run:
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker NEE --normalize-window 3 \
     --snapshot-out data/nee_fy2025_run.json \
     --report-out outputs/nee_reference_run/nee_dcf_report.md \
     --html-out outputs/nee_reference_run/nee_dcf_report.html
   ```
   The Case 2 reference numbers below ($71.36, etc.) correspond to the verified live run of 2026-12-11 (3-yr normalized statements, 5-yr revenue trimmed-average growth via `yfinance` + SEC EDGAR 10-K), preserved at `data/nee_fy2025_run.json` (used directly for `outputs/nee_reference_run/nee_dcf_report.{md,html}`). Reproduce them deterministically offline into the replay snapshot `outputs/nee_reference_run/nee_fy2025_replay.json` with:
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker NEE --offline --offline-snapshot data/nee_fy2025_run.json \
     --snapshot-out outputs/nee_reference_run/nee_fy2025_replay.json \
     --report-out /tmp/nee_replay_report.md
   python3 scripts/dcf_verification_script.py \
     --snapshot outputs/nee_reference_run/nee_fy2025_replay.json
   ```
   Note: `data/nee_fy2025_run.json` is the frozen reference snapshot (3-yr normalized, Base $71.36); use `--offline-snapshot` whenever you need the exact README reference.
4. **Live-Data Run with CapEx Normalization (recommended for utilities):**
   `--normalize-window N` averages Operating Cash Flow and CapEx over the latest `N` fiscal years, smoothing utility grid-investment cycles that can distort a single fiscal year:
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker DUK --normalize-window 3 \
     --snapshot-out data/duk_snapshot.json \
     --report-out outputs/duk_run/duk_dcf_report.md
   ```
   Live snapshots store full floating-point precision (rounded only for display) so `dcf_verification_script.py` reproduces them with `[PASS] 0.00% discrepancy`.

5. **Scenario-Growth Controls (`--market-growth-base`, `--growth-spread`):** By default the Bear/Base/Bull 5-yr UFCF growth comes from the company's own historical YoY growth series (up to 5 annual rates sorted ascending $g_{(1)} \le \dots \le g_{(n)}$, computed from **Total/Operating Revenue** with SEC EDGAR 10-K backfill for full 5-yr coverage and Net Income as fallback) via the **trimmed-average method**: for $n = 5$, **Bear = $\text{mean}(g_{(1)}, g_{(2)}, g_{(3)})$**, **Base = $\text{mean}(g_{(1)}, \dots, g_{(5)})$**, **Bull = $\text{mean}(g_{(3)}, g_{(4)}, g_{(5)})$**, used **raw with no enforced clamps** (for $2 \le n < 5$, $k = \lceil n/2 \rceil$: Bear = mean of bottom $k$, Base = mean of all $n$, Bull = mean of top $k$, with a labeled sample-size advisory warning). If any rate leaves the suggested advisory bounds (Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`), the report adds an **advisory flag** so the unusual assumption is visible for review instead of being silently clamped. If fewer than 2 valid historical YoY rates exist, the workflow falls back explicitly to raw yfinance analyst estimated **earnings growth** (`earningsGrowth`, **unclamped**), then to the US EIA AEO Reference-case electricity-demand anchor (1.3%); Bear/Bull are then **Base ± spread with no floor/cap**. The spread chain is: explicit `--growth-spread` override → historical revenue-growth sigma (raw; flagged, not clamped, above the 5pp suggestion) → **US EIA AEO Low/Reference/High band half-width (0.35pp default)**. Every report labels the growth source, saved historical growth series, raw provenance (`earnings_g_raw` / `market_growth_base_raw` / applied spread), and any advisory flags. You can inject a sector-level market-growth anchor — e.g., the U.S. EIA Annual Energy Outlook projects **electricity consumption growth of 0.9%–1.6%/yr through 2050** (reference/side cases, available at <https://www.eia.gov/outlooks/aeo/>) — without touching code:
   ```bash
   python3 scripts/dcf_workflow_script.py \
     --ticker DUK --normalize-window 3 \
     --market-growth-base 0.013 --growth-spread 0.0035 \
     --snapshot-out data/duk_snapshot.json \
     --report-out outputs/duk_run/duk_dcf_report.md
   ```
   This yields Bear = 0.95%, Base = 1.3%, Bull = 1.65% (EIA band ± half-width, unclamped). The flags work in live and `--offline` modes. A value of `0.0` is an **explicit flat-growth override** (Base = 0%, Bear/Bull = ±spread); only when the flag is omitted (`None`) does the workflow fall back to historical trimmed averages / analyst consensus / EIA anchor.

6. **Sensitivity Analysis (included in every report):** `dcf_workflow_script.py` automatically appends a **WACC × Terminal-Growth sensitivity table** to the report. Holding Base-scenario 5-yr growth, UFCF_0, Cash, Debt, and Shares fixed, it computes the DCF intrinsic price across a grid of WACC (Base ± 1.00pp in 0.50pp steps) and terminal growth `g` (1.0%–3.0% in 0.50pp steps). The Base (WACC, 2.00% g) cell is bolded; `N/M` (**Not Meaningful**) marks cells where `WACC ≤ terminal g` (undefined Gordon Growth denominator) or `EV + Cash − Total Debt ≤ 0` (non-positive implied equity). This quantifies the terminal-value risk highlighted in the Limitations section (a ±1pp WACC swing can change intrinsic price by 40%+ for highly levered utilities).

**What `N/M` means (Not Meaningful — non-positive implied equity or invalid terminal denominator):** In financial analysis and throughout this project's reports, **`N/M` stands for "Not Meaningful."** It is shown in two mathematically well-defined cases: (1) in Section 2 scenario tables and Section 3 sensitivity cells whenever raw `implied_equity = EV + Cash − Total Debt <= 0` (common when heavy utility CapEx exceeds Operating Cash Flow, depressing `UFCF_0` and DCF Enterprise Value below Net Debt), and (2) in Section 3 sensitivity cells where `WACC <= terminal g` (where the perpetuity formula denominator is zero or negative). When `implied_equity <= 0`, the workflow preserves exact unclamped `EV`, `Cash`, `Total Debt`, and `implied_equity` in the JSON snapshot with `price_status: "N/M"` / `is_nm: true` (never clamping equity to `$0.00`), displays `Enterprise Value` as its actual dollar figure, renders `N/M` (`N/M (EV < Debt)`) for Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank, and emits an explicit **Equity Bridge Advisory Flag** citing exact `EV` vs. `Total Debt` figures and noting whether elevated CapEx (`CapEx > OCF`) is depressing `UFCF_0` and terminal value. The §6 verifier numerically verifies raw `implied_equity` and asserts `reported_price == "N/M"` if and only if `recomputed_implied_equity <= 0`.

7. **General Run Prompt (six-part user-manual template — use for every new run):** Copy the template below into a fresh WorkSwarm conversation before each run. Fill the bracketed placeholders; the agent should reply with a short plan first and wait for your approval before executing (structured six-part prompt: GOAL / INPUTS / METHOD / OUTPUT / BOUNDARIES / CHECKS).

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
   4.50%, statement cost of debt; growth from 5-yr historical Revenue trimmed average
   (Path A: Bear=mean(g_1..3), Base=mean(g_1..5), Bull=mean(g_3..5), raw, with SEC
   EDGAR 10-K backfill and Net Income fallback) or raw base +/- spread (Path B; spread
   chain = explicit --growth-spread -> revenue-growth sigma -> US EIA AEO band
   half-width 0.35pp default). Report N/M when EV + Cash - Total Debt <= 0.
   No clamps: report advisory flags, never rewrite assumptions.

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
   ([PASS] 0.00% discrepancy across UFCF_0 / WACC / EV / Implied Equity / Price incl.
   N/M iff Equity <= 0), the Growth Provenance Check result, any data-quality/advisory
   flags, and how the output compares with the README reference tables. State the known
   limitation: the verifier checks calculation against the stored snapshot inputs;
   raw-input fidelity is trusted, not independently re-derived from live sources.
   ```

   One small filled example (UGI Corporation, fresh live run): replace `[TICKER]` with
   `UGI`, `[run_name]` with `ugi_run`, set INPUTS to `scripts/yf_fetch.py UGI --years 3`
   with `--normalize-window 3` (UGI is a natural-gas distribution utility with heavy
   CapEx cycles). CHECKS: reference the README Case 3 table below (`UFCF_0 $724.54M`,
   Base WACC 7.23%, Base price $31.81) and verify with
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

### Case 1: Duke Energy (`DUK`) — Unlevered DCF vs. Wall Street Bank Targets (3-yr normalized, live 2026-12-11)
* **Extracted UFCF Inputs:** $\text{Operating Cash Flow} = \$11,512.00\text{M}$, $\text{CapEx} = \$12,969.33\text{M}$ ($\text{Levered FCF}_0 = -\$1,457.33\text{M}$), $\text{Interest Expense} = \$3,634.00\text{M}$, $\tau = 11.24\%$, After-Tax Interest Add-Back $= \$3,225.56\text{M} \implies \text{UFCF}_0 = \$1,768.22\text{M}$.
* **Growth:** Historical **revenue-growth** trimmed average, raw/unclamped (`n=5`, `k=3`; `yfinance` + SEC EDGAR 10-K supplement CIK `0001326160`, `us-gaap:RegulatedAndUnregulatedOperatingRevenue`, backfilling `2021-12-31, 2020-12-31`; sorted YoY `[1.02%, 4.46%, 5.37%, 6.19%, 16.84%]`): Bear = 3.62%, Base = 6.78%, Bull = 9.47% (all within `[-2%, 12%]` suggested band). Bear EV (`$50,169.11M`) and Base EV (`$75,324.03M`) plus Cash (`$245.00M`) do not cover Total Debt (`$90,869.00M`) → reported as **`N/M (EV < Debt)`** with an Equity Bridge Advisory Flag citing elevated CapEx (`CapEx > OCF`).

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.44% | 3.62% | 1.50% | $50,169.11 | **N/M (EV < Debt)** | $129.09 | N/M | $121.00 (Bank Low) | N/M |
| **Base** | 4.98% | 6.78% | 2.00% | $75,324.03 | **N/M (EV < Debt)** | $129.09 | N/M | $135.03 (Bank Mean) | N/M |
| **Bull** | 4.35% | 9.47% | 2.50% | $134,952.94 | **$56.85** | $129.09 | Overvalued (-55.96%) | $145.00 (Bank High) | -60.79% |

### Case 2 (Verified Live Reference Run of 2026-12-11, 3-yr normalized — preserved in `data/nee_fy2025_run.json`): NextEra Energy (`NEE`) — Unlevered DCF vs. Wall Street Bank Targets
* **Extracted UFCF Inputs:** $\text{Operating Cash Flow} = \$12,348.67\text{M}$, $\text{CapEx} = \$9,112.00\text{M}$ ($\text{Levered FCF}_0 = \$3,236.67\text{M}$), $\text{Interest Expense} = \$4,572.00\text{M}$, $\tau = 10.00\%$, After-Tax Interest Add-Back $= \$4,114.80\text{M} \implies \text{UFCF}_0 = \$7,351.47\text{M}$.
* **Growth:** Historical **revenue-growth** trimmed average, raw/unclamped (`n=5`, `k=3`; `yfinance` + SEC EDGAR 10-K supplement CIK `0000753308`, `us-gaap:RegulatedAndUnregulatedOperatingRevenue`, backfilling `2021-12-31, 2020-12-31`; sorted YoY `[-11.95%, -5.16%, 10.74%, 22.77%, 34.16%]`): Bear = -2.12%, Base = 10.11%, Bull = 22.56%. Advisory flags: Bear -2.12% below `-2%` and Bull 22.56% above `12%`.

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.87% | -2.12% | 1.50% | $118,104.57 | **$12.06** | $82.43 | Overvalued (-85.37%) | $57.00 (Bank Low) | -78.84% |
| **Base** | 6.41% | 10.11% | 2.00% | $242,468.20 | **$71.36** | $82.43 | Overvalued (-13.43%) | $94.57 (Bank Mean) | -24.54% |
| **Bull** | 5.70% | 22.56% | 2.50% | $552,648.22 | **$219.25** | $82.43 | Undervalued (+165.99%) | $117.00 (Bank High) | +87.40% |

### Case 3: UGI Corporation (`UGI`) — Natural-Gas Distribution Utility (3-yr normalized, live 2026-12-11, FY2026)
* **Extracted UFCF Inputs:** $\text{Operating Cash Flow} = \$1,181.33\text{M}$, $\text{CapEx} = \$832.00\text{M}$ ($\text{Levered FCF}_0 = \$349.33\text{M}$), $\text{Interest Expense} = \$442.00\text{M}$, $\tau = 15.11\%$, After-Tax Interest Add-Back $= \$375.21\text{M} \implies \text{UFCF}_0 = \$724.54\text{M}$.
* **Growth:** Historical **revenue-growth** trimmed average, raw/unclamped (`n=5`, `k=3`; `yfinance` + SEC EDGAR 10-K supplement CIK `0000884614`, `us-gaap:Revenues`, backfilling `2022-09-30, 2021-09-30`; sorted YoY `[-19.24%, -11.66%, -0.43%, 1.07%, 35.71%]`): Bear = -10.44%, Base = 1.09%, Bull = 12.12%. Advisory flags: Bear -10.44% below `-2%` and Bull 12.12% above `12%`.

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 7.70% | -10.44% | 1.50% | $6,872.03 | **$0.65** | $32.55 | Overvalued (-98.01%) | $38.00 (Bank Low) | -98.29% |
| **Base** | 7.23% | 1.09% | 2.00% | $13,558.73 | **$31.81** | $32.55 | Overvalued (-2.27%) | $41.50 (Bank Mean) | -23.34% |
| **Bull** | 6.63% | 12.12% | 2.50% | $27,337.45 | **$96.03** | $32.55 | Undervalued (+195.03%) | $46.00 (Bank High) | +108.76% |

### Case 4: The Southern Company (`SO`) — Fresh WorkSwarm Self-Reproduction (3-yr normalized, live 2026-12-11, FY2025)
* **Extracted UFCF Inputs:** $\text{Operating Cash Flow} = \$9,047.67\text{M}$, $\text{CapEx} = \$10,262.33\text{M}$ ($\text{Levered FCF}_0 = -\$1,214.67\text{M}$), $\text{Interest Expense} = \$3,238.00\text{M}$, $\tau = 16.56\%$, After-Tax Interest Add-Back $= \$2,701.68\text{M} \implies \text{UFCF}_0 = \$1,487.01\text{M}$.
* **Growth:** Historical **revenue-growth** trimmed average, raw/unclamped (`n=5`, `k=3`; `yfinance` + SEC EDGAR 10-K supplement CIK `0000092122`, `us-gaap:Revenues`, backfilling `2021-12-31, 2020-12-31`; sorted YoY `[-14.86%, 5.22%, 10.54%, 13.44%, 23.51%]`): Bear = 0.30%, Base = 7.57%, Bull = 15.83% (advisory flag: Bull above `12%`). Bear EV (`$34,596.54M`) and Base EV (`$61,497.38M`) plus Cash (`$1,639.00M`) do not cover Total Debt (`$74,075.00M`) → reported as **`N/M (EV < Debt)`** with an Equity Bridge Advisory Flag citing elevated CapEx (`CapEx > OCF`).

| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal $g$ (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.63% | 0.30% | 1.50% | $34,596.54 | **N/M (EV < Debt)** | $93.93 | N/M | $80.00 (Bank Low) | N/M |
| **Base** | 5.17% | 7.57% | 2.00% | $61,497.38 | **N/M (EV < Debt)** | $93.93 | N/M | $98.45 (Bank Mean) | N/M |
| **Bull** | 4.49% | 15.83% | 2.50% | $138,305.15 | **$56.58** | $93.93 | Overvalued (-39.77%) | $115.00 (Bank High) | -50.80% |

---

## 6. Compact Evaluation Record

| Case / Input Version | Method / Baseline | Expected / Reference Result | Actual Result | Pass / Fail | Correction or Limitation |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **1. `DUK` Base Case & `N/M` Equity Verification** (`data/duk_snapshot.json`) | Primary workflow (`dcf_workflow_script.py`) vs. independent checker (`dcf_verification_script.py`) | $\text{UFCF}_0 = \$1,768.22\text{M}$, $\text{WACC} = 4.9751\%$, $\text{EV} = \$75,324.03\text{M}$, $\text{Implied Equity} = -\$15,299.97\text{M}$, $\text{Price} = \text{N/M}$ | Exact match ($0.00\%$ diff); `Base Price = N/M (Exact)`; `Scenario N/M Status: Bear=N/M, Base=N/M, Bull=OK` | **PASS** | Full `n=5` revenue YoY rates (`3.62 / 6.78 / 9.47%`); Bear & Base `EV + Cash <= Debt` cleanly reported as `N/M (EV < Debt)` + Equity Bridge Advisory Flag citing `CapEx > OCF` (zero negative share prices). |
| **2. `NEE` Verified Reference Run** (`data/nee_fy2025_run.json`) | Live 3-yr normalized run (2026-12-11) + `dcf_verification_script.py` | $\text{UFCF}_0 = \$7,351.47\text{M}$, $\text{WACC} = 6.4105\%$, $\text{EV} = \$242,468.20\text{M}$, $\text{Implied Equity} = \$149,661.20\text{M}$, $\text{Price} = \$71.36$ | Exact match ($0.00\%$ diff); `Scenario N/M Status: Bear=OK, Base=OK, Bull=OK` | **PASS** | Full `n=5` revenue YoY rates (`-2.12 / 10.11 / 22.56%`); Base `$71.36` aligns closely with market `$82.43` (`-13.43%`) and Bank Mean `$94.57` (`-24.54%`). |
| **3. Wall Street Bank Target Benchmark** (`DUK`, `NEE`, `UGI`, `SO`) | Base Unlevered DCF Price vs. Wall Street Consensus Mean Target | Quantify percentage gap against sell-side bank targets | `DUK` & `SO`: `N/M` (`EV < Debt` due to `CapEx > OCF`); `NEE`: $-24.54\%$ (`$71.36` vs. `$94.57`); `UGI`: $-23.34\%$ (`$31.81` vs. `$41.50`) | **PASS** | Top-line 5-yr revenue growth aligns NEE and UGI valuations closely with Wall Street consensus while flagging CapEx-depressed `UFCF_0` in DUK and SO. |
| **4. Growth Provenance Check** (`DUK`, `NEE`, `UGI`, `SO` snapshots) | Verifier recomputes trimmed-average Bear/Base/Bull directly from saved `historical_growth_series` (`yfinance` + SEC EDGAR 10-K) | Path A: Bear = mean(bottom 3), Base = mean(all 5), Bull = mean(top 3) | `DUK`: 3.62/6.78/9.47%, `NEE`: -2.12/10.11/22.56%, `UGI`: -10.44/1.09/12.12%, `SO`: 0.30/7.57/15.83% (all `n=5`) recomputed `[PASS]` | **PASS** | Full 5-yr revenue series verified end-to-end across all four tickers with explicit SEC EDGAR CIK/tag/backfill provenance. |
| **5. Invalid Constraint Check** ($\text{WACC} \le g_{\text{term}}$) | Corrupt input with `tnx_current = 0.001, beta = 0.0` so $\text{WACC} < 2.00\%$ | Script halts before dividing by $\text{WACC} - g_{\text{term}} \le 0$ | Halted (exit 1) with `[ERROR] Financial Constraint Violation in Base: WACC (0.0174) <= g_term (0.0200).` | **PASS** | Prevents negative or infinite terminal value outputs (see `evidence/ev4_constraint_halt.txt`). |
| **6. `UGI` Fresh-Case Verification** (`data/ugi_snapshot.json`) | Live FY2026 run (2026-12-11, 3-yr normalized) + `dcf_verification_script.py` | $\text{UFCF}_0 = \$724.54\text{M}$, $\text{WACC} = 7.2338\%$, $\text{EV} = \$13,558.73\text{M}$, $\text{Implied Equity} = \$6,825.73\text{M}$, $\text{Price} = \$31.81$ | Recomputed `[PASS]` $0.00\%$ diff; Growth Provenance `[PASS]`; `Bear=OK, Base=OK, Bull=OK` | **PASS** | Full `n=5` revenue YoY rates (`2021–2026`); Base `$31.81` sits within `-2.27%` of market `$32.55` and `-23.34%` of Bank Mean `$41.50`. |
| **7. `SO` Fresh WorkSwarm Self-Reproduction** (`data/so_snapshot.json`) | Fresh WorkSwarm conversation loading `SKILL.md` (plan → user approval → live 3-yr normalized run, 2026-12-11) + `dcf_verification_script.py` | $\text{UFCF}_0 = \$1,487.01\text{M}$, $\text{WACC} = 5.1712\%$, $\text{EV} = \$61,497.38\text{M}$, $\text{Implied Equity} = -\$10,938.62\text{M}$, $\text{Price} = \text{N/M}$ | Recomputed `[PASS]` $0.00\%$ diff; Growth Provenance `[PASS]` (`n=5`); `Bear=N/M, Base=N/M, Bull=OK` (Bull `$56.58`) | **PASS** | Demonstrates end-to-end reusable skill invocation in a clean WorkSwarm chat; SEC EDGAR CIK `0000092122` backfilled `2021, 2020` (`0.30 / 7.57 / 15.83%`); Bear & Base cleanly report `N/M (EV < Debt)` with `CapEx > OCF` advisory flag. |

**Growth-band consistency check:** the verifier's growth warning band is aligned with the workflow's advisory (flag-not-clamp) bounds — both use `[-2%, 12%]` (`SUGGESTED_GROWTH_*`). A run with scenario growth inside this band produces no verifier warning, matching the workflow's "flag for review, never rewrite" design. The verifier's **Growth Provenance Check** additionally recomputes the growth rule directly from the snapshot's saved raw inputs (Path A trimmed averages from `historical_growth_series`, or Path B raw base ± spread from the recorded `spread_source` chain) and prints source labels with `[PASS]` / `[FAIL]` / `SKIP`.

**Execution evidence (rendered PNG cards, real tool output):** the `evidence/` folder stores four readable execution and verification cards generated directly from live and offline runs:

| File | What it shows | Result |
| :--- | :--- | :--- |
| `evidence/evidence_1_duk_verification.png` | Independent verifier run on the canonical DUK snapshot (`data/duk_snapshot.json`) | `[PASS] 0.00% discrepancy` |
| `evidence/evidence_2_nee_verification.png` | Independent verifier run on the NEE fresh-case reference (`data/nee_fy2025_run.json`) | `[PASS] 0.00% discrepancy` |
| `evidence/evidence_3_nee_offline_replay.png` | Offline replay reproducibility check (`outputs/nee_reference_run/nee_fy2025_replay.json`) | `[PASS] 0.00% discrepancy` |
| `evidence/evidence_4_constraint_halt.png` | Invalid-input handling: corrupted input (low `^TNX`, zero `beta`) drives Base WACC ≤ 2.00% terminal g | Halts with `ValueError` exit 1 |

The `.txt` transcripts behind each card are stored alongside for easy re-verification.

**HTML presentation copies:** each committed Markdown report also has a self-contained HTML twin
(`outputs/duk_run/duk_dcf_report.html`, `outputs/nee_reference_run/nee_dcf_report.html`,
`outputs/ugi_run/ugi_dcf_report.html`, and `outputs/so_fresh_run/so_dcf_report.html`), rendered from the same snapshots via `--html-out` / `scripts/dcf_html_report.py`.
They carry the identical figures as the Markdown reports (verified by the same `dcf_verification_script.py`
passes) and provide a clean, self-contained format for browser viewing and printing.

---

## 7. Known Failures and Limitations

1. **No Meaningful Equity Valuation When Total Debt Exceeds DCF Enterprise Value + Cash (`EV + Cash <= Total Debt`):** Because an Unlevered DCF computes `Implied Equity = EV + Cash − Total Debt` (equivalently `EV − Net Debt`), the skill cannot produce a meaningful per-share equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash — that is what generates non-positive implied equity (note: this depends on **DCF Enterprise Value vs. Net Debt**, not Debt vs. Market Cap; e.g., `UGI` has Debt `$7.22B > Market Cap $6.98B` yet yields a valid `$31.81` valuation because its DCF EV `$13.56B` covers debt, whereas `DUK` has Debt `$90.87B < Market Cap $100.65B` yet yields `N/M` because heavy CapEx `CapEx > OCF` depresses `UFCF_0` and drives Base DCF EV `$75.32B` below Total Debt). When `EV + Cash <= Total Debt`, the skill reports `N/M` ("Not Meaningful") with an explicit advisory flag rather than publishing a negative share price or clamping equity to `$0.00`, and analysts should supplement with regulated-utility valuation methods (forward P/E, Dividend Discount Model, or multi-year CapEx normalization).
2. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`$90.9B` for `DUK` and `$95.6B` for `NEE`), over $70\%$ of Enterprise Value resides in the Year 5 Terminal Value, making intrinsic equity prices highly sensitive to small shifts in the 10-Year U.S. Treasury yield (`^TNX`). The report's Section 3 sensitivity table quantifies this WACC × terminal-growth exposure.
3. **CapEx Cycle Normalization:** Multi-year grid modernization and renewable investments can cause single-year Capital Expenditures to spike; constant 5-year growth rates simplify regulatory rate-case schedules and cannot guarantee future investment returns.
4. **Scenario-Growth Simplification & Fuel Pass-Through Volatility:** Bear/Base/Bull scenarios are sized by the company's own 5-year historical **Revenue** trimmed average (preferred, supplemented via SEC EDGAR 10-K XBRL filings for full 5-rate coverage; Net Income fallback) or, when unavailable, by the spread chain: explicit `--growth-spread` override → historical revenue-growth sigma (raw; flagged, not clamped, above the 5pp suggestion) → US EIA AEO electricity-demand band half-width (0.9%–1.6%/yr through 2050 → 0.35pp default). Treat them as screening ranges, not point forecasts. Two data caveats: (a) regulated utility top-line revenue includes **fuel and purchased-power pass-through clauses** that transmit commodity spikes directly into revenue at near-zero incremental margin, which can still widen Bear/Bull spreads (mitigated by the trimmed-average split and `[-2%, 12%]` advisory flags); (b) consecutive 1-year YoY pairs touching a non-positive year are skipped without multi-year bridging and emit an explicit sample-size advisory when `n < 5`, and when fewer than 3 revenue years exist, `historical_growth_sigma` falls back to the absolute value of the single available rate (a magnitude, not a true sigma).
5. **Verification Scope (raw-input fidelity):** `dcf_verification_script.py` independently re-derives the DCF math (UFCF_0, bottom-up WACC, Enterprise Value, raw Implied Equity, non-positive equity `N/M` status, Intrinsic Share Price, and the documented growth rule) **from the stored snapshot inputs**, so the *calculation pipeline* is verified end-to-end. It does **not** independently re-derive the raw yfinance statement figures from SEC filings or the live sources themselves (though SEC EDGAR 10-K CIK/tag provenance is recorded for backfilled historical revenue years); raw-input fidelity is trusted as recorded at retrieval time (`retrieval_timestamp`, `source_mode`).

---

## 8. Reused Work, AI Assistance, License, and Attribution

* **Reused Work:** Built upon the HKUST IEDA 4000H Tutorials 1–3 Git and WorkSwarm verification workflows.
* **AI Assistance:** WorkSwarm (`deepseek-v4-flash-0731`) and Gemini were used to structure the Python scripts, `SKILL.md` packaging, and documentation; all mathematical formulas and outputs were independently verified via `dcf_verification_script.py`.
* **Institutional Benchmark Attribution:** U.S. Department of the Treasury 10-Year Yield (`^TNX`), SEC EDGAR XBRL Company Facts (`10-K` filings), NYU Stern (Prof. Aswath Damodaran) U.S. Implied ERP ($4.50\%$), Federal Reserve long-run inflation target ($2.00\%$), and U.S. Energy Information Administration (EIA) Annual Energy Outlook electricity-demand growth projections (optional sector anchor: <https://www.eia.gov/outlooks/aeo/>).
* **OpenJiuwen Repository Link:** <https://github.com/openJiuwen-ai/jiuwenswarm>
* **License:** MIT (see `LICENSE`).

---

## 9. Community Contribution Record

| Field | Detail |
| :--- | :--- |
| **Contribution Type / Title** | Reusable Regular Skill: `utility-dcf-screener` (Automated Utilities Unlevered DCF & Bank Benchmark Workflow) |
| **What Another Person Can Reuse** | `skills/utility-dcf-screener/SKILL.md`, `scripts/dcf_workflow_script.py` (automated statement extraction + UFCF & bottom-up WACC engine + MD/HTML reports), `scripts/dcf_html_report.py` (standalone HTML renderer), and `scripts/dcf_verification_script.py` (independent checker). |
| **Public GitHub URL** | <https://github.com/Ekelovet/utility-dcf-screener> (branch `main`, release `v1.1.0`) |
| **Package Version** | `v1.1.0` |
| **README Link to OpenJiuwen** | <https://github.com/openJiuwen-ai/jiuwenswarm> |
| **Fresh-Run Case, Invocation & Verification** | **Primary fresh WorkSwarm self-reproduction:** The Southern Company (`SO`, 2026-12-11, FY2025) — loaded `skills/utility-dcf-screener/SKILL.md` in a brand-new WorkSwarm conversation, proposed plan & awaited user approval, then executed `scripts/dcf_workflow_script.py --ticker SO --normalize-window 3 --snapshot-out data/so_snapshot.json --report-out outputs/so_fresh_run/so_dcf_report.md --html-out outputs/so_fresh_run/so_dcf_report.html`. Auto-verified via `dcf_verification_script.py` with `[PASS] 0.00% discrepancy confirmed`, 5-yr Revenue Growth Provenance `[PASS]` (`n=5`, SEC EDGAR CIK `0000092122`), and `Bear=N/M, Base=N/M, Bull=OK` (Bull `$56.58`). Additional verified cases: `NEE` (`data/nee_fy2025_run.json`, Base `$71.36`) and `UGI` (`data/ugi_snapshot.json`, Base `$31.81`) under `outputs/nee_reference_run/` and `outputs/ugi_run/`. |
| **Peer Reuse or Self-Reproduction** | **Self-reproduction** (executed in a fresh WorkSwarm conversation using the packaged `utility-dcf-screener` skill with a new ticker `SO` and new output folder `outputs/so_fresh_run/`; verified outputs committed alongside `duk_run/`, `nee_reference_run/`, and `ugi_run/`). |
| **GitHub Publication Date** | `2026-12-12` (Public Repository) |
| **Optional Hub / PR Status** | Public GitHub package route completed; Swarm Skills Hub submission and upstream openJiuwen PR not attempted (optional). |

