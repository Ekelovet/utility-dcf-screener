# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: NextEra Energy, Inc. (NEE)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-11-10 14:18:00 UTC`
- **Saved Audit Snapshot:** `outputs/nee_live_run/nee_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$12,348.67M`) - CapEx (`$9,112.00M`) = Levered FCF (`$3,236.67M`) + After-Tax Interest Add-Back (`$4,114.80M`) = **Baseline UFCF_0 = `$7,351.47M`**
- **Balance Sheet & Capital Structure:** Cash = `$2,812.00M` | Total Debt = `$95,619.00M` (34.4% weight) | Market Cap = `$182,172.01M` (65.6% weight) | Diluted Shares = `2,097.31M`
- **Institutional WACC Inputs:** Beta = `0.60` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.78%` | Effective Tax Rate = `10.00%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.95%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.94% | 1.00% | 1.50% | $134,165.17 | **$19.72** | $86.86 | Overvalued (-77.30%) | $56.00 (Bank Low) | -64.79% |
| **Base** | 6.50% | 2.50% | 2.00% | $170,496.47 | **$37.04** | $86.86 | Overvalued (-57.35%) | $94.00 (Bank Mean) | -60.59% |
| **Bull** | 5.76% | 4.50% | 2.50% | $252,947.59 | **$76.36** | $86.86 | Overvalued (-12.09%) | $110.00 (Bank High) | -30.59% |

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `2.50%`, UFCF_0 = `$7,351.47M`, Cash = `$2,812.00M`, Total Debt = `$95,619.00M`, Shares = `2,097.31M`. Base WACC = `6.50%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = invalid (WACC ≤ terminal g).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $39.98 | $48.88 | $60.32 | $75.59 | $96.96 |
| **-0.50pp** | $31.51 | $38.49 | $47.23 | $58.46 | $73.44 |
| **+0.00pp** | $24.58 | $30.19 | **$37.04** | $45.61 | $56.64 |
| **+0.50pp** | $18.80 | $23.39 | $28.90 | $35.62 | $44.04 |
| **+1.00pp** | $13.92 | $17.73 | $22.23 | $27.63 | $34.24 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $7,351.47M`), a derived Base WACC of `6.50%`, and 5-year growth of `2.50%`, NEE's intrinsic share price is **$37.04** compared to the current market price of **$86.86** (Overvalued by `-57.35%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$37.04** is within `-60.59%` of the Wall Street Bank Consensus Mean Target (**$94.00**). Adding back after-tax interest (`$4,114.80M`) avoids double-counting debt service when Total Debt (`$95,619.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $95,619.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.

## 6. Verification Status
- Run `python3 final-project/scripts/verify_dcf.py --snapshot outputs/nee_live_run/nee_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
