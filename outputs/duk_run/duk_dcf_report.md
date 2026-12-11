# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: Duke Energy Corporation (DUK)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-11-14 07:45:38 UTC`
- **Saved Audit Snapshot:** `data/duk_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$11,512.00M`) - CapEx (`$12,969.33M`) = Levered FCF (`$-1,457.33M`) + After-Tax Interest Add-Back (`$3,225.56M`) = **Baseline UFCF_0 = `$1,768.22M`**
- **Balance Sheet & Capital Structure:** Cash = `$245.00M` | Total Debt = `$90,869.00M` (47.4% weight) | Market Cap = `$100,707.12M` (52.6% weight) | Diluted Shares = `779.71M`
- **Institutional WACC Inputs:** Beta = `0.31` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.00%` | Effective Tax Rate = `11.24%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `5.15%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.85%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company trailing 5-yr earnings-growth median` | Bear/Base/Bull = `10.61% / 11.41% / 35.33%` | Spread = `Company trailing 5-yr earnings-growth percentiles (P25/P75)` | Provenance: raw yfinance earningsGrowth = 10.00% | Trailing rates (n=3, series=`earnings`, raw/unclamped): P25 = `10.61%` | median = `11.41%` | P75 = `35.33%`
- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`; values are **not** clamped — shown for review):
  - ⚠️ `Bull growth 35.33% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.47% | 10.61% | 1.50% | $67,622.87 | **$-29.50** | $129.16 | Overvalued (-122.84%) | $121.00 (Bank Low) | -124.38% |
| **Base** | 5.12% | 11.41% | 2.00% | $87,874.01 | **$-3.53** | $129.16 | Overvalued (-102.73%) | $132.26 (Bank Mean) | -102.67% |
| **Bull** | 4.32% | 35.33% | 2.50% | $387,036.24 | **$380.16** | $129.16 | Undervalued (+194.33%) | $145.00 (Bank High) | +162.18% |

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `11.41%`, UFCF_0 = `$1,768.22M`, Cash = `$245.00M`, Total Debt = `$90,869.00M`, Shares = `779.71M`. Base WACC = `5.12%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = invalid (WACC ≤ terminal g).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $0.72 | $20.98 | $50.81 | $99.05 | $190.39 |
| **-0.50pp** | $-15.82 | $-1.43 | $18.45 | $47.71 | $95.04 |
| **+0.00pp** | $-28.33 | $-17.64 | **$-3.53** | $15.98 | $44.69 |
| **+0.50pp** | $-38.13 | $-29.92 | $-19.43 | $-5.58 | $13.56 |
| **+1.00pp** | $-46.01 | $-39.53 | $-31.46 | $-21.17 | $-7.58 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $1,768.22M`), a derived Base WACC of `5.12%`, and 5-year growth of `11.41%`, DUK's intrinsic share price is **$-3.53** compared to the current market price of **$129.16** (Overvalued by `-102.73%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$-3.53** is within `-102.67%` of the Wall Street Bank Consensus Mean Target (**$132.26**). Adding back after-tax interest (`$3,225.56M`) avoids double-counting debt service when Total Debt (`$90,869.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $90,869.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.
3. **Negative Equity Warning (Bear, Base):** The DCF Enterprise Value (`$87,874.01M`) does not cover Total Debt (`$90,869.00M`), producing non-positive intrinsic equity values. This typically reflects an elevated utility CapEx cycle (operating cash flow < capital expenditure) and/or conservative growth assumptions. Re-run with `--normalize-window 3` to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, and Intrinsic Share Price.`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $1,768.22M | $1,768.22M | $0.0000M | ✅ |
| **Base WACC** | 5.1195% | 5.1195% | 0.000000pp | ✅ |
| **Enterprise Value** | $87,874.01M | $87,874.01M | $0.0000M | ✅ |
| **Intrinsic Share Price** | $-3.5269 | $-3.5269 | $0.000000 | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_earnings_growth_median` | spread source = `trailing_earnings_growth_percentiles`
    - Path A trailing earnings percentiles (raw P25/P50/P75): expected Bear/Base/Bull = 10.61% / 11.41% / 35.33% vs recorded 10.61% / 11.41% / 35.33% -> [PASS]
- **Data-quality warnings (2, non-fatal):**
  - ⚠️ OCF/CapEx coverage = 0.89x < 1.0x -> Levered FCF is negative ($-1,457.33M). Common in heavy utility CapEx cycles; consider --normalize-window 3.
  - ⚠️ growth_5yr_bull = 0.3533 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/duk_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
