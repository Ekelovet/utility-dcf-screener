---
name: utility-dcf-screener
description: Portable automated Utilities Unlevered DCF (UFCF) valuation and Wall Street bank target comparison skill using bottom-up WACC, USD-validated financial statements, consistent SEC EDGAR 10-K historical revenue series, and independent verification.
---

# Utility Unlevered DCF (UFCF) Screener & Bank Target Benchmark Skill

## Scope & Purpose
For equity research and private equity analysts screening USD-reporting companies in the U.S. Utilities sector, this self-contained skill:
1. Extracts USD-validated financial statement lines, live market data, sell-side analyst consensus target prices (`targetLowPrice`, `targetMeanPrice`, `targetHighPrice` — reported as **`Unavailable`** when missing), and 10-Year U.S. Treasury yields (`^TNX`) via `yfinance`.
2. Pulls a **single-source consistent 6-year audited revenue series** from official **SEC EDGAR 10-K XBRL `companyfacts`** (falling back to strictly single-source `yfinance` if SEC EDGAR is unavailable or lags the latest fiscal year).
3. Derives true Unlevered Free Cash Flow ($\text{UFCF}_0 = \text{OCF} - |\text{CapEx}| + \text{Interest} \times (1 - \tau)$), flags material investing outflows outside Yahoo's `Capital Expenditure` line, and supports auditable 10-K consolidated CapEx reconciliation via `--capex-override` / `--capex-scope`.
4. Computes objective Bear/Base/Bull bottom-up $\text{WACC}$ and trimmed-average growth rates, halts on missing core inputs (`beta`, `Interest Expense`, `Tax Provision`, or non-positive `Pretax Income`) rather than assuming defaults, explicitly labels clamped/benchmark inputs (tax clamp `[10%, 30%]`, fallback `^TNX`, ERP, terminal growth), runs a 5-year Unlevered DCF (reporting `N/M` when `EV + Cash - Total Debt <= 0` and halting cleanly when `UFCF_0 <= 0` or `WACC <= g_term`), appends a 5×5 WACC × terminal-growth sensitivity table, and runs an independent verifier on every saved snapshot.

## Bundled Package Layout (Self-Contained & Portable)
All code, dependency specifications, offline reference snapshots, and regression tests live inside this skill directory (`<SKILL_DIR>`):

```text
<SKILL_DIR>/
├── SKILL.md
├── requirements.txt
├── scripts/
│   ├── dcf_workflow_script.py       # Main UFCF / WACC / DCF engine & MD/HTML writer
│   ├── dcf_verification_script.py   # Independent verifier (finiteness, currency, intermediates, 5x5 grid, provenance)
│   ├── dcf_html_report.py           # Standalone self-contained HTML renderer
│   └── yf_fetch.py                  # Optional live Yahoo Finance JSON inspection CLI
├── data/
│   ├── data_dictionary.md           # Field definitions & formulas
│   ├── duk_snapshot.json            # Verified DUK 3-yr normalized snapshot (Bear/Base N/M, Bull OK)
│   ├── so_snapshot.json             # Verified SO 3-yr normalized snapshot (consistent SEC 10-K revenue)
│   ├── ugi_snapshot.json            # Verified UGI 3-yr normalized snapshot (all scenarios positive)
│   └── nee_fy2025_run.json          # Reconciled NEE consolidated CapEx (FPL+NEER) boundary halt snapshot
└── tests/
    └── test_dcf_screener.py         # Bundled regression test suite (26 stdlib unittest tests)
```

## Prerequisites & Setup (Clean Workspace)
1. **Python 3.10+** is required.
2. **Offline replay, HTML rendering, verification, and the bundled regression test suite require only the Python standard library** (zero third-party packages).
3. **Verify your installation immediately (offline, stdlib only):**
   ```bash
   python3 -m unittest discover -s <SKILL_DIR>/tests -v
   ```
4. **For live Yahoo Finance fetches (`yfinance`)**, create a virtual environment and install the bundled `requirements.txt`:
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r <SKILL_DIR>/requirements.txt
   source .venv/bin/activate
   ```
   *(Replace `<SKILL_DIR>` with the path to this folder, e.g., `skills/utility-dcf-screener` inside the source repo, or wherever you copied/installed this skill.)*

## Configurable Inputs
- `TICKER`: Stock ticker of the target U.S. utility company (e.g., `DUK`, `SO`, `UGI`, `NEE`).
- `SNAPSHOT_OUT`: Output path for the extracted JSON audit snapshot.
- `REPORT_OUT`: Output path for the generated Markdown valuation report.
- Optional `--html-out <HTML_OUT>`: Output path for a self-contained HTML version of the report (or render later via `<SKILL_DIR>/scripts/dcf_html_report.py --snapshot <SNAPSHOT_OUT> --html-out <HTML_OUT>`).
- Optional `--normalize-window <N>`: Average OCF/CapEx over the latest `N` fiscal years (default `1`; `3` recommended for utilities).
- Optional `--capex-override <USD_M>` and `--capex-scope "<DESCRIPTION>"`: Supply a 10-K-reconciled consolidated CapEx figure in USD millions when Yahoo Finance `Capital Expenditure` omits material consolidated project investments (such as NEE's NEER investment line).
- Optional `--market-growth-base <RATE>` and `--growth-spread <RATE>`: Decimal overrides for Base 5-yr growth and Bear/Bull spread (used raw/unclamped).
- Optional `--offline` / `--offline-snapshot <PATH>`: Replay a saved snapshot without network access (defaults to `<SKILL_DIR>/data/<ticker>_snapshot.json`).

## Step-by-Step Procedure
1. **Extract & Calculate Unlevered DCF:**
   - **Live run:**
     ```bash
     python3 <SKILL_DIR>/scripts/dcf_workflow_script.py \
       --ticker <TICKER> --normalize-window 3 \
       --snapshot-out <SNAPSHOT_OUT> \
       --report-out <REPORT_OUT> \
       --html-out <HTML_OUT>
     ```
   - **Offline replay (works in any clean workspace with Python stdlib only):**
     ```bash
     python3 <SKILL_DIR>/scripts/dcf_workflow_script.py \
       --ticker UGI --offline \
       --offline-snapshot <SKILL_DIR>/data/ugi_snapshot.json \
       --snapshot-out outputs/ugi_replay.json \
       --report-out outputs/ugi_replay.md \
       --html-out outputs/ugi_replay.html
     ```
   - Growth defaults to the company's trailing 5-year YoY Revenue series (6 consecutive fiscal years pulled from a single consistent audited SEC EDGAR 10-K GAAP tag when available, else strictly single-source `yfinance`) via the raw/unclamped trimmed-average split: Bear = mean(bottom $k$), Base = mean(all $n$), Bull = mean(top $k$) with $k = \lceil n/2 \rceil$. Advisory flags (never clamps) appear outside `[-2%, 12%]` or when `n < 5`.
2. **Independent Verification Check (runs automatically after every run):**
   `dcf_workflow_script.py` (and `dcf_html_report.py`) automatically invokes `<SKILL_DIR>/scripts/dcf_verification_script.py` as a separate subprocess on the saved JSON snapshot and exits non-zero if verification fails. To re-run manually:
   ```bash
   python3 <SKILL_DIR>/scripts/dcf_verification_script.py --snapshot <SNAPSHOT_OUT>
   ```
   The verifier enforces:
   - Strict finiteness (`NaN` / `Infinity` in any input or output fails with exit `1`).
   - Currency validation (`financial_currency == market_currency == "USD"`).
   - Independent recomputation of **all displayed intermediates and outputs**: `Levered FCF_0`, `After-Tax Interest Add-Back`, `UFCF_0`, `w_e`/`w_d`/`kd_pretax`, Bear/Base/Bull `WACC`, `PV(UFCF)`, `TV_5`, `PV(TV_5)`, `Enterprise Value`, `Implied Equity`, `Intrinsic Share Price` (`N/M` iff `implied_equity <= 0`), `Upside vs. Market %`, `Gap vs. Bank %` (`null` when `N/M` or analyst target unavailable), `Verdict`, and all 25 cells of the 5×5 `Sensitivity Table`.
   - Tri-state Growth Provenance Check (`PASS` / `UNVERIFIED` / `FAIL`): missing provenance is explicitly distinguished as `UNVERIFIED` (fails by default; never reported as `PASS`).
3. **Inspect & Report:** Confirm `[PASS] 0.00% discrepancy confirmed`, `Growth Provenance Check (PASS)`, and all generated report paths (`<REPORT_OUT>`, `<HTML_OUT>`). Review any `Reinvestment Scope Advisory`, assumed-rate labels, or `Equity Bridge Advisory Flag (N/M)`.

## Failure Handling & Boundaries
- **Non-USD / Mismatched Currency:** Halts immediately with `ValueError` if `financialCurrency` or `currency` is missing or not `"USD"`.
- **Nonfinite Inputs (`NaN` / `Inf`):** Rejected by workflow, fetcher, and verifier (exit `1`).
- **Missing Analyst Targets:** Stored as `null` and reported as `Unavailable` / `N/A`.
- **Missing Core WACC / UFCF Inputs (`beta`, `Interest Expense`, `Tax Provision`, or non-positive `Pretax Income`):** Halts immediately with `ValueError` rather than substituting assumed defaults.
- **Clamped & Benchmark Rates:** Clamped effective tax rates (`[10%, 30%]`, preserving `raw_rate`) and model benchmark assumptions (fallback `^TNX`, fixed `4.50%` ERP, scenario debt spreads, terminal growth) are tracked in `input_provenance` and labeled in Section 1 and fallback callouts.
- **Invalid Financial Constraints (`UFCF_0 <= 0` or `WACC <= g_term`):** Halts immediately with exit `1` and a descriptive message (e.g., reconciled consolidated `NEE` where FPL + NEER CapEx exceeds consolidated OCF + after-tax interest).
- **Non-Positive Implied Equity (`EV + Cash <= Total Debt`):** Preserves exact raw `EV` and `implied_equity` in JSON, reports `N/M` (`N/M (EV < Debt)`) for per-share price, upside, and bank gap, and emits an explicit Equity Bridge Advisory Flag.
- Never invent financial statement figures.
