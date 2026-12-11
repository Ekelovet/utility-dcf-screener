# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: NextEra Energy, Inc. (NEE)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `verified_run_snapshot (offline file)`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-11-14 07:40:16 UTC`
- **Saved Audit Snapshot:** `outputs/nee_reference_run/nee_fy2025_replay.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$12,348.67M`) - CapEx (`$9,112.00M`) = Levered FCF (`$3,236.67M`) + After-Tax Interest Add-Back (`$4,114.80M`) = **Baseline UFCF_0 = `$7,351.47M`**
- **Balance Sheet & Capital Structure:** Cash = `$2,812.00M` | Total Debt = `$95,619.00M` (34.9% weight) | Market Cap = `$178,522.70M` (65.1% weight) | Diluted Shares = `2,097.31M`
- **Institutional WACC Inputs:** Beta = `0.60` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.78%` | Effective Tax Rate = `10.00%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `5.15%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.85%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company trailing 5-yr earnings-growth median` | Bear/Base/Bull = `-3.29% / -1.60% / 37.34%` | Spread = `Company trailing 5-yr earnings-growth percentiles (P25/P75)` | Provenance: raw yfinance earningsGrowth = 93.20% | Trailing rates (n=3, series=`earnings`, raw/unclamped): P25 = `-3.29%` | median = `-1.60%` | P75 = `37.34%`
- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`; values are **not** clamped — shown for review):
  - ⚠️ `Bear growth -3.29% is below the suggested -2% floor — deep-decline tail scenario`
  - ⚠️ `Bull growth 37.34% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.92% | -3.29% | 1.50% | $110,743.27 | **$8.55** | $85.12 | Overvalued (-89.95%) | $56.00 (Bank Low) | -84.73% |
| **Base** | 6.61% | -1.60% | 2.00% | $137,959.63 | **$21.53** | $85.12 | Overvalued (-74.71%) | $94.00 (Bank Mean) | -77.10% |
| **Bull** | 5.68% | 37.34% | 2.50% | $964,990.48 | **$415.86** | $85.12 | Undervalued (+388.56%) | $110.00 (Bank High) | +278.05% |

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `-1.60%`, UFCF_0 = `$7,351.47M`, Cash = `$2,812.00M`, Total Debt = `$95,619.00M`, Shares = `2,097.31M`. Base WACC = `6.61%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = invalid (WACC ≤ terminal g).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $23.88 | $30.73 | $39.47 | $51.03 | $67.00 |
| **-0.50pp** | $17.28 | $22.69 | $29.41 | $37.99 | $49.33 |
| **+0.00pp** | $11.86 | $16.22 | **$21.53** | $28.12 | $36.55 |
| **+0.50pp** | $7.33 | $10.91 | $15.19 | $20.39 | $26.87 |
| **+1.00pp** | $3.48 | $6.46 | $9.97 | $14.17 | $19.29 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $7,351.47M`), a derived Base WACC of `6.61%`, and 5-year growth of `-1.60%`, NEE's intrinsic share price is **$21.53** compared to the current market price of **$85.12** (Overvalued by `-74.71%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$21.53** is within `-77.10%` of the Wall Street Bank Consensus Mean Target (**$94.00**). Adding back after-tax interest (`$4,114.80M`) avoids double-counting debt service when Total Debt (`$95,619.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $95,619.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, and Intrinsic Share Price.`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $7,351.47M | $7,351.47M | $0.0000M | ✅ |
| **Base WACC** | 6.6129% | 6.6129% | 0.000000pp | ✅ |
| **Enterprise Value** | $137,959.63M | $137,959.63M | $0.0000M | ✅ |
| **Intrinsic Share Price** | $21.5288 | $21.5288 | $0.000000 | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_earnings_growth_median` | spread source = `trailing_earnings_growth_percentiles`
    - Path A trailing earnings percentiles (raw P25/P50/P75): expected Bear/Base/Bull = -3.29% / -1.60% / 37.34% vs recorded -3.29% / -1.60% / 37.34% -> [PASS]
- **Data-quality warnings (2, non-fatal):**
  - ⚠️ growth_5yr_bear = -0.0329 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.3734 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot outputs/nee_reference_run/nee_fy2025_replay.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
