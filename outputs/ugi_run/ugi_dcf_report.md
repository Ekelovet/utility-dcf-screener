# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: UGI Corporation (UGI)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2026-09-30` | Retrieved `2026-12-11 07:50:14 UTC`
- **Saved Audit Snapshot:** `data/ugi_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$1,181.33M`) - CapEx (`$832.00M`) = Levered FCF (`$349.33M`) + After-Tax Interest Add-Back (`$375.21M`) = **Baseline UFCF_0 = `$724.54M`**
- **Balance Sheet & Capital Structure:** Cash = `$483.00M` | Total Debt = `$7,216.00M` (50.8% weight) | Market Cap = `$6,983.81M` (49.2% weight) | Diluted Shares = `214.56M`
- **Institutional WACC Inputs:** Beta = `0.98` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `6.13%` | Effective Tax Rate = `15.11%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.93%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical earnings-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `2.06% / 77.05% / 152.04%` | Method/Spread = `Historical earnings-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Historical YoY rates (n=2 of 5, series=earnings, sorted ascending, raw/unclamped): [2.06%, 152.04%] | Trimmed-average split (k=1): Bear = mean(bottom 1) = 2.06% | Base = mean(all 2) = 77.05% | Bull = mean(top 1) = 152.04%
- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Sample-size advisory: only n=2 of 5 valid historical YoY earnings growth rates available; applied trimmed-average split with k=1 (Bear=mean of bottom 1, Base=mean of all 2, Bull=mean of top 1) — no silent clamping`
  - ⚠️ `Base growth 77.05% is above the suggested 12% ceiling — aggressive historical average; review sustainability`
  - ⚠️ `Bull growth 152.04% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 7.70% | 2.06% | 1.50% | $12,157.44 | **$25.28** | $32.55 | Overvalued (-22.33%) | $38.00 (Bank Low) | -33.47% |
| **Base** | 7.23% | 77.05% | 2.00% | $193,955.08 | **$872.59** | $32.55 | Undervalued (+2580.76%) | $41.50 (Bank Mean) | +2002.62% |
| **Bull** | 6.63% | 152.04% | 2.50% | $1,418,278.32 | **$6,578.79** | $32.55 | Undervalued (+20111.34%) | $46.00 (Bank High) | +14201.72% |

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `77.05%`, UFCF_0 = `$724.54M`, Cash = `$483.00M`, Total Debt = `$7,216.00M`, Shares = `214.56M`. Base WACC = `7.23%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $906.62 | $999.71 | $1,114.78 | $1,260.68 | $1,451.68 |
| **-0.50pp** | $813.98 | $889.41 | $980.76 | $1,093.69 | $1,236.87 |
| **+0.00pp** | $736.41 | $798.56 | **$872.59** | $962.25 | $1,073.09 |
| **+0.50pp** | $670.54 | $722.49 | $783.49 | $856.15 | $944.16 |
| **+1.00pp** | $613.95 | $657.89 | $708.88 | $768.77 | $840.09 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $724.54M`), a derived Base WACC of `7.23%`, and 5-year growth of `77.05%`, UGI's intrinsic share price is **$872.59** compared to the current market price of **$32.55** (Undervalued by `+2580.76%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$872.59** is within `+2002.62%` of the Wall Street Bank Consensus Mean Target (**$41.50**). Adding back after-tax interest (`$375.21M`) avoids double-counting debt service when Total Debt (`$7,216.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $7,216.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, Implied Equity, and Intrinsic Share Price (incl. N/M iff Implied Equity <= 0).`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $724.54M | $724.54M | $0.0000M | ✅ |
| **Base WACC** | 7.2338% | 7.2338% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $193,955.08M | $193,955.08M | $0.0000M | ✅ |
| **Implied Equity (Base)** | $187,222.08M | $187,222.08M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | $872.5861 | $872.5861 | $0.000000 | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=OK, Base=OK, Bull=OK | Bear=OK, Base=OK, Bull=OK | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_earnings_growth_trimmed_avg` | spread source = `trailing_earnings_growth_trimmed_avg`
    - Path A historical earnings trimmed average (n=2, k=1: mean(bottom 1) / mean(all 2) / mean(top 1)): expected Bear/Base/Bull = 2.06% / 77.05% / 152.04% vs recorded 2.06% / 77.05% / 152.04% -> [PASS]
- **Data-quality warnings (3, non-fatal):**
  - ⚠️ growth_5yr_base = 0.7705 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 1.5204 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ Historical growth series has n=2 (< 5 target YoY rates); trimmed-average split uses k=1 (no silent clamping).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/ugi_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
