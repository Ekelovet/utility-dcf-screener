# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: NextEra Energy, Inc. (NEE)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `verified_run_snapshot (offline file)`
- **Statement Basis:** `verified FY2025 reference` | Fiscal Period `FY2025` | Retrieved `2026-11-11 12:55:00 UTC (offline reference export)`
- **Saved Audit Snapshot:** `outputs/nee_reference_run/nee_fy2025_replay.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$13,200.00M`) - CapEx (`$8,200.00M`) = Levered FCF (`$5,000.00M`) + After-Tax Interest Add-Back (`$2,542.00M`) = **Baseline UFCF_0 = `$7,542.00M`**
- **Balance Sheet & Capital Structure:** Cash = `$1,850.00M` | Total Debt = `$72,400.00M` (30.1% weight) | Market Cap = `$168,500.00M` (69.9% weight) | Diluted Shares = `2,055.00M`
- **Institutional WACC Inputs:** Beta = `0.58` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.28%` | Effective Tax Rate = `18.00%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.45%` (Base) | 52W High = `4.95%` (Bear) | 52W Low = `3.85%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Verified saved snapshot` | Bear/Base/Bull = `4.00% / 6.20% / 8.00%` | Spread = `Verified saved snapshot`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.49% | 4.00% | 1.50% | $171,321.26 | **$49.04** | $82.00 | Overvalued (-40.20%) | $73.00 (Bank Low) | -32.83% |
| **Base** | 5.99% | 6.20% | 2.00% | $232,454.72 | **$78.79** | $82.00 | Overvalued (-3.92%) | $89.50 (Bank Mean) | -11.97% |
| **Bull** | 5.50% | 8.00% | 2.50% | $330,332.50 | **$126.41** | $82.00 | Undervalued (+54.16%) | $102.00 (Bank High) | +23.94% |

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `6.20%`, UFCF_0 = `$7,542.00M`, Cash = `$1,850.00M`, Total Debt = `$72,400.00M`, Shares = `2,055.00M`. Base WACC = `5.99%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = invalid (WACC ≤ terminal g).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $82.94 | $97.56 | $117.07 | $144.40 | $185.45 |
| **-0.50pp** | $69.69 | $80.84 | $95.19 | $114.33 | $141.14 |
| **+0.00pp** | $59.09 | $67.84 | **$78.79** | $92.86 | $111.65 |
| **+0.50pp** | $50.42 | $57.45 | $66.04 | $76.78 | $90.59 |
| **+1.00pp** | $43.20 | $48.95 | $55.85 | $64.28 | $74.82 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $7,542.00M`), a derived Base WACC of `5.99%`, and 5-year growth of `6.20%`, NEE's intrinsic share price is **$78.79** compared to the current market price of **$82.00** (Overvalued by `-3.92%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$78.79** is within `-11.97%` of the Wall Street Bank Consensus Mean Target (**$89.50**). Adding back after-tax interest (`$2,542.00M`) avoids double-counting debt service when Total Debt (`$72,400.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $72,400.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.

## 6. Verification Status
- Run `python3 final-project/scripts/verify_dcf.py --snapshot outputs/nee_reference_run/nee_fy2025_replay.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
