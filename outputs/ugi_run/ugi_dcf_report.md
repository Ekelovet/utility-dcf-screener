# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: UGI Corporation (UGI)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2026-09-30` | Retrieved `2026-12-11 08:00:42 UTC`
- **Saved Audit Snapshot:** `data/ugi_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$1,181.33M`) - CapEx (`$832.00M`) = Levered FCF (`$349.33M`) + After-Tax Interest Add-Back (`$375.21M`) = **Baseline UFCF_0 = `$724.54M`**
- **Balance Sheet & Capital Structure:** Cash = `$483.00M` | Total Debt = `$7,216.00M` (50.8% weight) | Market Cap = `$6,983.81M` (49.2% weight) | Diluted Shares = `214.56M`
- **Institutional WACC Inputs:** Beta = `0.98` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `6.13%` | Effective Tax Rate = `15.11%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.93%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical earnings-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `-12.40% / 42.42% / 77.05%` | Method/Spread = `Historical earnings-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Historical YoY rates (n=3 of 5, series=earnings, sorted ascending, raw/unclamped): [-26.86%, 2.06%, 152.04%] | Trimmed-average split (k=2): Bear = mean(bottom 2) = -12.40% | Base = mean(all 3) = 42.42% | Bull = mean(top 2) = 77.05% | SEC EDGAR 10-K supplement (CIK 0000884614, us-gaap:NetIncomeLoss): backfilled 2022-09-30, 2021-09-30 | Skipped non-positive/non-consecutive transitions: 2023-09-30->2024-09-30 (prior <= 0), 2022-09-30->2023-09-30 (current <= 0)
- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Sample-size advisory: only n=3 of 5 valid trailing 5-yr YoY earnings growth rates available; skipped: 2023-09-30->2024-09-30 (prior <= 0), 2022-09-30->2023-09-30 (current <= 0); applied trimmed-average split with k=2 (Bear=mean of bottom 2, Base=mean of all 3, Bull=mean of top 2) — no silent clamping`
  - ⚠️ `Base growth 42.42% is above the suggested 12% ceiling — aggressive historical average; review sustainability`
  - ⚠️ `Bear growth -12.40% is below the suggested -2% floor — deep-decline tail scenario`
  - ⚠️ `Bull growth 77.05% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 7.70% | -12.40% | 1.50% | $6,256.79 | **N/M (EV < Debt)** | $32.55 | N/M | $38.00 (Bank Low) | N/M |
| **Base** | 7.23% | 42.42% | 2.00% | $67,536.74 | **$283.39** | $32.55 | Undervalued (+770.62%) | $41.50 (Bank Mean) | +582.86% |
| **Bull** | 6.63% | 77.05% | 2.50% | $248,135.56 | **$1,125.11** | $32.55 | Undervalued (+3356.54%) | $46.00 (Bank High) | +2345.88% |

- ⚠️ **Equity Bridge Advisory Flag (`N/M` in Bear):** Bear: EV $6,256.79M + Cash $483.00M − Total Debt $7,216.00M = Implied Equity -$476.21M (<= 0). Under the affected scenario's WACC and growth assumptions, implied Enterprise Value plus Cash ($483.00M) does not cover Total Debt ($7,216.00M). Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `42.42%`, UFCF_0 = `$724.54M`, Cash = `$483.00M`, Total Debt = `$7,216.00M`, Shares = `214.56M`. Base WACC = `7.23%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $295.09 | $326.44 | $365.20 | $414.33 | $478.67 |
| **-0.50pp** | $263.77 | $289.17 | $319.94 | $357.97 | $406.20 |
| **+0.00pp** | $237.52 | $258.46 | **$283.39** | $313.59 | $350.92 |
| **+0.50pp** | $215.22 | $232.72 | $253.27 | $277.74 | $307.38 |
| **+1.00pp** | $196.05 | $210.85 | $228.02 | $248.19 | $272.22 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $724.54M`), a derived Base WACC of `7.23%`, and 5-year growth of `42.42%`, UGI's intrinsic share price is **$283.39** compared to the current market price of **$32.55** (Undervalued by `+770.62%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$283.39** is within `+582.86%` of the Wall Street Bank Consensus Mean Target (**$41.50**). Adding back after-tax interest (`$375.21M`) avoids double-counting debt service when Total Debt (`$7,216.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $7,216.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.
3. **Negative Implied Equity / `N/M` Advisory (Bear):** Bear: EV $6,256.79M + Cash $483.00M − Total Debt $7,216.00M = Implied Equity -$476.21M (<= 0). Under the affected scenario's WACC and growth assumptions, implied Enterprise Value plus Cash ($483.00M) does not cover Total Debt ($7,216.00M). Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, Implied Equity, and Intrinsic Share Price (incl. N/M iff Implied Equity <= 0).`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $724.54M | $724.54M | $0.0000M | ✅ |
| **Base WACC** | 7.2338% | 7.2338% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $67,536.74M | $67,536.74M | $0.0000M | ✅ |
| **Implied Equity (Base)** | $60,803.74M | $60,803.74M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | $283.3881 | $283.3881 | $0.000000 | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=N/M, Base=OK, Bull=OK | Bear=N/M, Base=OK, Bull=OK | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_earnings_growth_trimmed_avg` | spread source = `trailing_earnings_growth_trimmed_avg`
    - Path A historical earnings trimmed average (n=3, k=2: mean(bottom 2) / mean(all 3) / mean(top 2)): expected Bear/Base/Bull = -12.40% / 42.42% / 77.05% vs recorded -12.40% / 42.42% / 77.05% -> [PASS]
    - Historical series sources: yfinance_financials, sec_edgar_10k_xbrl (SEC EDGAR CIK 0000884614, us-gaap:NetIncomeLoss: backfilled 2022-09-30, 2021-09-30)
- **Data-quality warnings (4, non-fatal):**
  - ⚠️ growth_5yr_bear = -0.1240 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_base = 0.4242 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.7705 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ Historical growth series has n=3 (< 5 target YoY rates) (skipped: 2023-09-30->2024-09-30 (prior <= 0), 2022-09-30->2023-09-30 (current <= 0)); trimmed-average split uses k=2 (no silent clamping).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/ugi_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
