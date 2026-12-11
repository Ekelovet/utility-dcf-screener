# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: NextEra Energy, Inc. (NEE)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-12-11 07:49:46 UTC`
- **Saved Audit Snapshot:** `data/nee_fy2025_run.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$12,348.67M`) - CapEx (`$9,112.00M`) = Levered FCF (`$3,236.67M`) + After-Tax Interest Add-Back (`$4,114.80M`) = **Baseline UFCF_0 = `$7,351.47M`**
- **Balance Sheet & Capital Structure:** Cash = `$2,812.00M` | Total Debt = `$95,619.00M` (35.6% weight) | Market Cap = `$172,880.94M` (64.4% weight) | Diluted Shares = `2,097.31M`
- **Institutional WACC Inputs:** Beta = `0.59` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.78%` | Effective Tax Rate = `10.00%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.93%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical earnings-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `-3.29% / 23.23% / 37.34%` | Method/Spread = `Historical earnings-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Provenance: raw yfinance earningsGrowth = 93.20% | Historical YoY rates (n=3 of 5, series=earnings, sorted ascending, raw/unclamped): [-4.98%, -1.60%, 76.27%] | Trimmed-average split (k=2): Bear = mean(bottom 2) = -3.29% | Base = mean(all 3) = 23.23% | Bull = mean(top 2) = 37.34%
- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Sample-size advisory: only n=3 of 5 valid historical YoY earnings growth rates available; applied trimmed-average split with k=2 (Bear=mean of bottom 2, Base=mean of all 3, Bull=mean of top 2) — no silent clamping`
  - ⚠️ `Base growth 23.23% is above the suggested 12% ceiling — aggressive historical average; review sustainability`
  - ⚠️ `Bear growth -3.29% is below the suggested -2% floor — deep-decline tail scenario`
  - ⚠️ `Bull growth 37.34% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.87% | -3.29% | 1.50% | $111,926.75 | **$9.12** | $82.43 | Overvalued (-88.94%) | $57.00 (Bank Low) | -84.01% |
| **Base** | 6.41% | 23.23% | 2.00% | $412,438.13 | **$152.40** | $82.43 | Undervalued (+84.88%) | $94.57 (Bank Mean) | +61.15% |
| **Bull** | 5.70% | 37.34% | 2.50% | $959,324.74 | **$413.16** | $82.43 | Undervalued (+401.22%) | $117.00 (Bank High) | +253.13% |

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `23.23%`, UFCF_0 = `$7,351.47M`, Cash = `$2,812.00M`, Total Debt = `$95,619.00M`, Shares = `2,097.31M`. Base WACC = `6.41%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $159.71 | $183.10 | $213.34 | $253.98 | $311.48 |
| **-0.50pp** | $137.74 | $156.01 | $178.96 | $208.64 | $248.52 |
| **+0.00pp** | $119.84 | $134.47 | **$152.40** | $174.92 | $204.05 |
| **+0.50pp** | $105.00 | $116.92 | $131.27 | $148.87 | $170.98 |
| **+1.00pp** | $92.49 | $102.36 | $114.06 | $128.15 | $145.42 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $7,351.47M`), a derived Base WACC of `6.41%`, and 5-year growth of `23.23%`, NEE's intrinsic share price is **$152.40** compared to the current market price of **$82.43** (Undervalued by `+84.88%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$152.40** is within `+61.15%` of the Wall Street Bank Consensus Mean Target (**$94.57**). Adding back after-tax interest (`$4,114.80M`) avoids double-counting debt service when Total Debt (`$95,619.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $95,619.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, Implied Equity, and Intrinsic Share Price (incl. N/M iff Implied Equity <= 0).`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $7,351.47M | $7,351.47M | $0.0000M | ✅ |
| **Base WACC** | 6.4105% | 6.4105% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $412,438.13M | $412,438.13M | $0.0000M | ✅ |
| **Implied Equity (Base)** | $319,631.13M | $319,631.13M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | $152.4005 | $152.4005 | $0.000000 | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=OK, Base=OK, Bull=OK | Bear=OK, Base=OK, Bull=OK | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_earnings_growth_trimmed_avg` | spread source = `trailing_earnings_growth_trimmed_avg`
    - Path A historical earnings trimmed average (n=3, k=2: mean(bottom 2) / mean(all 3) / mean(top 2)): expected Bear/Base/Bull = -3.29% / 23.23% / 37.34% vs recorded -3.29% / 23.23% / 37.34% -> [PASS]
- **Data-quality warnings (4, non-fatal):**
  - ⚠️ growth_5yr_bear = -0.0329 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_base = 0.2323 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.3734 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ Historical growth series has n=3 (< 5 target YoY rates); trimmed-average split uses k=2 (no silent clamping).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/nee_fy2025_run.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
