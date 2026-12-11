# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: UGI Corporation (UGI)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-09-30` | Retrieved `2026-11-15 07:30:22 UTC`
- **Saved Audit Snapshot:** `data/ugi_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$1,172.00M`) - CapEx (`$869.00M`) = Levered FCF (`$303.00M`) + After-Tax Interest Add-Back (`$369.90M`) = **Baseline UFCF_0 = `$672.90M`**
- **Balance Sheet & Capital Structure:** Cash = `$335.00M` | Total Debt = `$7,134.00M` (46.9% weight) | Market Cap = `$8,090.75M` (53.1% weight) | Diluted Shares = `214.49M`
- **Institutional WACC Inputs:** Beta = `0.95` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `5.76%` | Effective Tax Rate = `10.00%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `5.15%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company trailing 5-yr earnings-growth median` | Bear/Base/Bull = `-18.19% / 38.56% / 95.30%` | Spread = `Company trailing 5-yr earnings-growth percentiles (P25/P75)` | Trailing rates (n=2, series=`earnings`, raw/unclamped): P25 = `-18.19%` | median = `38.56%` | P75 = `95.30%`
- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`; values are **not** clamped — shown for review):
  - ⚠️ `Base growth 38.56% is above the suggested 12% ceiling — aggressive trailing median; review sustainability`
  - ⚠️ `Bear growth -18.19% is below the suggested -2% floor — deep-decline tail scenario`
  - ⚠️ `Bull growth 95.30% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 7.78% | -18.19% | 1.50% | $4,326.34 | **$-11.53** | $37.72 | Overvalued (-130.56%) | $42.00 (Bank Low) | -127.45% |
| **Base** | 7.43% | 38.56% | 2.00% | $52,772.04 | **$214.34** | $37.72 | Undervalued (+468.23%) | $43.50 (Bank Mean) | +392.73% |
| **Bull** | 6.68% | 95.30% | 2.50% | $367,934.93 | **$1683.70** | $37.72 | Undervalued (+4363.67%) | $46.00 (Bank High) | +3560.21% |

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `38.56%`, UFCF_0 = `$672.90M`, Cash = `$335.00M`, Total Debt = `$7,134.00M`, Shares = `214.49M`. Base WACC = `7.43%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = invalid (WACC ≤ terminal g).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $223.43 | $246.72 | $275.27 | $311.06 | $357.29 |
| **-0.50pp** | $199.83 | $218.83 | $241.69 | $269.70 | $304.84 |
| **+0.00pp** | $179.93 | $195.68 | **$214.34** | $236.77 | $264.27 |
| **+0.50pp** | $162.94 | $176.17 | $191.63 | $209.94 | $231.97 |
| **+1.00pp** | $148.26 | $159.50 | $172.49 | $187.67 | $205.65 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $672.90M`), a derived Base WACC of `7.43%`, and 5-year growth of `38.56%`, UGI's intrinsic share price is **$214.34** compared to the current market price of **$37.72** (Undervalued by `+468.23%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$214.34** is within `+392.73%` of the Wall Street Bank Consensus Mean Target (**$43.50**). Adding back after-tax interest (`$369.90M`) avoids double-counting debt service when Total Debt (`$7,134.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $7,134.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.
3. **Negative Equity Warning (Bear):** The DCF Enterprise Value (`$4,326.34M` in the Bear scenario) does not cover Total Debt (`$7,134.00M`), producing non-positive intrinsic equity values. This typically reflects an elevated utility CapEx cycle (operating cash flow < capital expenditure) and/or conservative growth assumptions. Re-run with `--normalize-window 3` to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, and Intrinsic Share Price.`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $672.90M | $672.90M | $0.0000M | ✅ |
| **Base WACC** | 7.4335% | 7.4335% | 0.000000pp | ✅ |
| **Enterprise Value** | $52,772.04M | $52,772.04M | $0.0000M | ✅ |
| **Intrinsic Share Price** | $214.3365 | $214.3365 | $0.000000 | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_earnings_growth_median` | spread source = `trailing_earnings_growth_percentiles`
    - Path A trailing earnings percentiles (raw P25/P50/P75): expected Bear/Base/Bull = -18.19% / 38.56% / 95.30% vs recorded -18.19% / 38.56% / 95.30% -> [PASS]
- **Data-quality warnings (3, non-fatal):**
  - ⚠️ growth_5yr_bear = -0.1819 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_base = 0.3856 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.9530 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/ugi_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
