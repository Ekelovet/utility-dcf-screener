---
name: utility-dcf-screener
description: Automated Utilities Unlevered DCF (UFCF) valuation and Wall Street bank target comparison skill using bottom-up WACC and financial statement extraction.
---

# Utility Unlevered DCF (UFCF) Screener & Bank Target Benchmark Skill

## Scope & Purpose
For equity research and private equity analysts screening companies in the Utilities sector, this skill automatically extracts financial statement figures (Cash Flow Statement, Balance Sheet, Income Statement) and 10-Year U.S. Treasury yields (`^TNX`) via `yfinance`, derives true Unlevered Free Cash Flow ($\text{UFCF}_0 = \text{OCF} - |\text{CapEx}| + \text{Interest} \times (1 - \tau)$), computes objective Bear/Base/Bull bottom-up $\text{WACC}$ and growth rates, runs a 5-year Unlevered DCF, and compares the intrinsic share prices against the current market share price and Wall Street bank target prices. Every report includes a WACC × terminal-growth sensitivity table so the analyst can judge how robust the verdict is to the two most uncertain inputs before deciding whether to pursue a company.

## Configurable Inputs
- `TICKER`: Stock ticker of the target utility company (e.g., `DUK`, `NEE`).
- `SNAPSHOT_OUT`: Output path for the dated financial statement JSON snapshot (e.g., `data/nee_fy2025_run.json`).
- `REPORT_OUT`: Output path for the generated Markdown valuation report (e.g., `outputs/nee_reference_run/nee_dcf_report.md`).
- Optional `HTML_OUT`: Output path for a self-contained HTML version of the same report (e.g., `outputs/nee_reference_run/nee_dcf_report.html`); add `--html-out <HTML_OUT>` to the workflow command or use `scripts/dcf_html_report.py --snapshot <SNAPSHOT_OUT> --html-out <HTML_OUT>` to render an already-saved snapshot without changing its stored metadata.
- Optional `NORMALIZE_WINDOW`: average OCF/CapEx over the latest N fiscal years (default 1; 3 recommended for utilities).
- Optional `MARKET_GROWTH_BASE`: decimal override for Base 5-yr growth (e.g., `0.013` for the EIA AEO electricity-demand anchor).
- Optional `GROWTH_SPREAD`: decimal override for the Bear/Bull spread around Base growth (e.g., `0.0035` for the EIA AEO 0.9%–1.6% band).

## Step-by-Step Procedure
1. **Extract & Calculate Unlevered DCF:** Run the workflow script:
   ```bash
   python3 scripts/dcf_workflow_script.py --ticker <TICKER> --snapshot-out <SNAPSHOT_OUT> --report-out <REPORT_OUT>
   ```
   Default Bear/Base/Bull growth comes from the company's own historical YoY growth series (up to 5 annual rates sorted ascending $g_{(1)} \le \dots \le g_{(n)}$, Net Income preferred, Total/Operating Revenue fallback) using the **trimmed-average method** — for $n = 5$, **Bear = mean($g_{(1)}, g_{(2)}, g_{(3)}$)** (bottom 3), **Base = mean($g_{(1)}, \dots, g_{(5)}$)** (all 5), **Bull = mean($g_{(3)}, g_{(4)}, g_{(5)}$)** (median, second-highest, highest), used **raw with no enforced clamps**. When $2 \le n < 5$, the same conceptual split is applied with $k = \lceil n/2 \rceil$ (Bear = mean of bottom $k$, Base = mean of all $n$, Bull = mean of top $k$) and a labeled **sample-size advisory warning** states the exact $n$ used. The report adds **advisory flags** (not clamps) when a rate leaves loosened suggested bounds (Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`). When fewer than 2 historical YoY rates exist, fall back explicitly to raw yfinance analyst estimated **earnings growth** (unclamped) or the US EIA AEO Reference-case market-growth anchor (1.3%); Bear/Bull are then **Base ± spread with no floor/cap** using the chain: explicit `--growth-spread` override → historical revenue-growth sigma (raw; flagged, not clamped, above the 5pp suggestion) → EIA AEO band half-width (0.35pp default). Every report labels the growth source, raw provenance, and saved historical growth series. Supply `--market-growth-base` / `--growth-spread` to inject a sector market-growth anchor instead.
2. **Independent Verification Check (always runs automatically):** `dcf_workflow_script.py` **always** runs the independent verification script on the saved snapshot after every run — and `dcf_html_report.py` does the same when rendering a snapshot standalone — as a separate subprocess that re-reads the snapshot JSON from disk, so the check is a genuinely independent second implementation. The workflow exits non-zero if verification fails. The standalone command remains available for re-verifying any saved snapshot:
   ```bash
   python3 scripts/dcf_verification_script.py --snapshot <SNAPSHOT_OUT>
   ```
3. **Inspect & Report:** Confirm that `[PASS] 0.00% discrepancy confirmed` appears in the workflow's own output (auto-run verification) and that `<REPORT_OUT>` exists on disk. Confirm the report's **Section 6 (Verification Status)** shows the actual verification result: the outcome (`[PASS]` / `[FAIL]`), an arithmetic comparison table of **Workflow (Reported) vs Verifier (Recomputed) vs Diff** for UFCF_0, Base WACC, Enterprise Value, raw Implied Equity (`EV + Cash - Total Debt`), Intrinsic Share Price (asserting `N/M` if and only if recomputed `implied_equity <= 0`), and All-Scenario `N/M` status, the Growth Provenance Check (independently recomputing Bear/Base/Bull via the trimmed-average formulas from the saved historical growth series), and any non-fatal data-quality warnings. Verify the report contains the WACC × Terminal-Growth sensitivity table (Section 3) with the Base (WACC, 2.00% g) cell bolded. When an `HTML_OUT` is requested, confirm `<HTML_OUT>` exists and opens in a browser (self-contained, inline CSS, no external assets).

## Failure Handling & Boundaries
- Offline mode (`--offline`) loads the last saved run snapshot `data/<ticker>_snapshot.json` (e.g., `data/duk_snapshot.json`); pass `--offline-snapshot <path>` to load a specific saved snapshot. No company figures are hardcoded in source code; if the snapshot file is missing, halt and report the exact path to create/run.
- If `ufcf_0 <= 0`, `shares_outstanding <= 0`, or `WACC <= g_term` in any scenario, halt immediately and report the exact constraint violation.
- **Option 8 (`N/M` when `EV + Cash - Total Debt <= 0`):** If any scenario's `implied_equity = EV + Cash - Total Debt <= 0`, preserve exact raw `EV`, `Cash`, `Total Debt`, and `implied_equity` in the JSON snapshot (do **not** clamp equity to `$0.00`), set `price_status: "N/M"` / `is_nm: true`, display `Enterprise Value` as its actual dollar figure, render `N/M` (or `N/M (EV < Debt)`) for Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank (and `N/M` in Section 3 sensitivity cells where `EV + Cash - Debt <= 0`), and emit an explicit advisory flag citing exact `EV` vs. `Total Debt` figures and noting whether elevated CapEx (`CapEx > OCF`) is depressing `UFCF_0` and terminal value.
- Never invent financial statement figures or execute Git write commands (`git add`, `git commit`, `git push`).