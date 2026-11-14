# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: NextEra Energy, Inc. (NEE)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `latest fiscal year` | Fiscal Period `2025-12-31` | Retrieved `2026-11-11 02:40:12 UTC`
- **Saved Audit Snapshot:** `data/nee_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$12,485.00M`) - CapEx (`$9,274.00M`) = Levered FCF (`$3,211.00M`) + After-Tax Interest Add-Back (`$4,114.80M`) = **Baseline UFCF_0 = `$7,325.80M`**
- **Balance Sheet & Capital Structure:** Cash = `$2,812.00M` | Total Debt = `$95,619.00M` (34.6% weight) | Market Cap = `$180,934.59M` (65.4% weight) | Diluted Shares = `2,097.31M`
- **Institutional WACC Inputs:** Beta = `0.60` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.78%` | Effective Tax Rate = `10.00%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.98%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.93% | 1.00% | 1.50% | $133,819.89 | **$19.55** | $86.27 | Overvalued (-77.33%) | $56.00 (Bank Low) | -65.08% |
| **Base** | 6.51% | 2.50% | 2.00% | $169,355.29 | **$36.50** | $86.27 | Overvalued (-57.69%) | $94.00 (Bank Mean) | -61.17% |
| **Bull** | 5.76% | 4.50% | 2.50% | $252,376.64 | **$76.08** | $86.27 | Overvalued (-11.81%) | $110.00 (Bank High) | -30.83% |

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `2.50%`, UFCF_0 = `$7,325.80M`, Cash = `$2,812.00M`, Total Debt = `$95,619.00M`, Shares = `2,097.31M`. Base WACC = `6.51%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = invalid (WACC ≤ terminal g).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $39.41 | $48.22 | $59.53 | $74.60 | $95.66 |
| **-0.50pp** | $31.02 | $37.94 | $46.58 | $57.68 | $72.46 |
| **+0.00pp** | $24.15 | $29.71 | **$36.50** | $44.98 | $55.87 |
| **+0.50pp** | $18.43 | $22.98 | $28.43 | $35.09 | $43.41 |
| **+1.00pp** | $13.58 | $17.36 | $21.82 | $27.18 | $33.71 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $7,325.80M`), a derived Base WACC of `6.51%`, and 5-year growth of `2.50%`, NEE's intrinsic share price is **$36.50** compared to the current market price of **$86.27** (Overvalued by `-57.69%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$36.50** is within `-61.17%` of the Wall Street Bank Consensus Mean Target (**$94.00**). Adding back after-tax interest (`$4,114.80M`) avoids double-counting debt service when Total Debt (`$95,619.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $95,619.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.

## 6. Verification Status
- Run `python3 final-project/scripts/verify_dcf.py --snapshot data/nee_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
