# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: Duke Energy Corporation (DUK)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `verified_statement_snapshot (FY2025/2026 10-K & Yahoo Finance)`
- **Fiscal Period & Retrieval Timestamp:** `FY2025` | Retrieved `2026-11-10 08:00:30 UTC`
- **Saved Audit Snapshot:** `data/duk_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$11,850.00M`) - CapEx (`$9,450.00M`) = Levered FCF (`$2,400.00M`) + After-Tax Interest Add-Back (`$2,797.25M`) = **Baseline UFCF_0 = `$5,197.25M`**
- **Balance Sheet & Capital Structure:** Cash = `$450.00M` | Total Debt = `$78,200.00M` (46.8% weight) | Market Cap = `$88,780.00M` (53.2% weight) | Diluted Shares = `772.00M`
- **Institutional WACC Inputs:** Beta = `0.52` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.28%` | Effective Tax Rate = `16.50%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.45%` (Base) | 52W High = `4.95%` (Bear) | 52W Low = `3.85%` (Bull)

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.79% | 2.50% | 1.50% | $128,798.69 | **$66.13** | $115.00 | Overvalued (-42.50%) | $106.00 (Bank Low) | -37.62% |
| **Base** | 5.29% | 4.20% | 2.00% | $178,407.08 | **$130.38** | $115.00 | Undervalued (+13.38%) | $124.00 (Bank Mean) | +5.15% |
| **Bull** | 4.85% | 5.80% | 2.50% | $263,935.04 | **$241.17** | $115.00 | Undervalued (+109.72%) | $138.00 (Bank High) | +74.76% |

## 3. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $5,197.25M`), a derived Base WACC of `5.29%`, and 5-year growth of `4.20%`, DUK's intrinsic share price is **$130.38** compared to the current market price of **$115.00** (Undervalued by `+13.38%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$130.38** is within `+5.15%` of the Wall Street Bank Consensus Mean Target (**$124.00**). Adding back after-tax interest (`$2,797.25M`) avoids double-counting debt service when Total Debt (`$78,200.00M`) is deducted in the Enterprise-to-Equity bridge.

## 4. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $78,200.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.

## 5. Verification Status
- Run `python3 final-project/scripts/verify_dcf.py --snapshot data/duk_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
