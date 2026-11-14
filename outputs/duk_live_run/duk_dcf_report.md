# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: Duke Energy Corporation (DUK)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Fiscal Period & Retrieval Timestamp:** `2025-12-31` | Retrieved `2026-11-10 13:05:46 UTC`
- **Saved Audit Snapshot:** `outputs/duk_live_run/duk_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$12,330.00M`) - CapEx (`$14,024.00M`) = Levered FCF (`$-1,694.00M`) + After-Tax Interest Add-Back (`$3,225.56M`) = **Baseline UFCF_0 = `$1,531.56M`**
- **Balance Sheet & Capital Structure:** Cash = `$245.00M` | Total Debt = `$90,869.00M` (47.6% weight) | Market Cap = `$99,880.64M` (52.4% weight) | Diluted Shares = `779.71M`
- **Institutional WACC Inputs:** Beta = `0.31` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.00%` | Effective Tax Rate = `11.24%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.86%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.85%` (Bull)

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.46% | 5.10% | 1.50% | $46,152.24 | **$-57.04** | $128.10 | Overvalued (-144.52%) | $121.00 (Bank Low) | -147.14% |
| **Base** | 4.96% | 6.60% | 2.00% | $65,021.35 | **$-32.84** | $128.10 | Overvalued (-125.63%) | $132.26 (Bank Mean) | -124.83% |
| **Bull** | 4.31% | 8.10% | 2.50% | $111,987.44 | **$27.40** | $128.10 | Overvalued (-78.61%) | $145.00 (Bank High) | -81.10% |

## 3. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $1,531.56M`), a derived Base WACC of `4.96%`, and 5-year growth of `6.60%`, DUK's intrinsic share price is **$-32.84** compared to the current market price of **$128.10** (Overvalued by `-125.63%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$-32.84** is within `-124.83%` of the Wall Street Bank Consensus Mean Target (**$132.26**). Adding back after-tax interest (`$3,225.56M`) avoids double-counting debt service when Total Debt (`$90,869.00M`) is deducted in the Enterprise-to-Equity bridge.

## 4. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $90,869.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.

## 5. Verification Status
- Run `python3 final-project/scripts/verify_dcf.py --snapshot outputs/duk_live_run/duk_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
