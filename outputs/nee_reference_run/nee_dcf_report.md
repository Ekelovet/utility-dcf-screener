# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: NextEra Energy, Inc. (NEE)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-12-11 08:00:15 UTC`
- **Saved Audit Snapshot:** `data/nee_fy2025_run.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$12,348.67M`) - CapEx (`$9,112.00M`) = Levered FCF (`$3,236.67M`) + After-Tax Interest Add-Back (`$4,114.80M`) = **Baseline UFCF_0 = `$7,351.47M`**
- **Balance Sheet & Capital Structure:** Cash = `$2,812.00M` | Total Debt = `$95,619.00M` (35.6% weight) | Market Cap = `$172,880.94M` (64.4% weight) | Diluted Shares = `2,097.31M`
- **Institutional WACC Inputs:** Beta = `0.59` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.78%` | Effective Tax Rate = `10.00%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.93%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical earnings-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `3.16% / 21.63% / 38.25%` | Method/Spread = `Historical earnings-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Provenance: raw yfinance earningsGrowth = 93.20% | Historical YoY rates (n=5, series=earnings, sorted ascending, raw/unclamped): [-4.98%, -1.60%, 16.06%, 22.40%, 76.27%] | Trimmed-average (5-rate rule): Bear = mean(g_(1..3)) = 3.16% | Base = mean(g_(1..5)) = 21.63% | Bull = mean(g_(3..5)) = 38.25% | SEC EDGAR 10-K supplement (CIK 0000753308, us-gaap:NetIncomeLoss): backfilled 2021-12-31, 2020-12-31
- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Base growth 21.63% is above the suggested 12% ceiling — aggressive historical average; review sustainability`
  - ⚠️ `Bull growth 38.25% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.87% | 3.16% | 1.50% | $149,680.46 | **$27.12** | $82.43 | Overvalued (-67.10%) | $57.00 (Bank Low) | -52.43% |
| **Base** | 6.41% | 21.63% | 2.00% | $387,592.70 | **$140.55** | $82.43 | Undervalued (+70.51%) | $94.57 (Bank Mean) | +48.62% |
| **Bull** | 5.70% | 38.25% | 2.50% | $990,660.27 | **$428.10** | $82.43 | Undervalued (+419.35%) | $117.00 (Bank High) | +265.90% |

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `21.63%`, UFCF_0 = `$7,351.47M`, Cash = `$2,812.00M`, Total Debt = `$95,619.00M`, Shares = `2,097.31M`. Base WACC = `6.41%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $147.41 | $169.32 | $197.65 | $235.72 | $289.58 |
| **-0.50pp** | $126.82 | $143.94 | $165.44 | $193.24 | $230.60 |
| **+0.00pp** | $110.06 | $123.75 | **$140.55** | $161.65 | $188.93 |
| **+0.50pp** | $96.15 | $107.31 | $120.75 | $137.24 | $157.95 |
| **+1.00pp** | $84.42 | $93.67 | $104.63 | $117.82 | $134.01 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $7,351.47M`), a derived Base WACC of `6.41%`, and 5-year growth of `21.63%`, NEE's intrinsic share price is **$140.55** compared to the current market price of **$82.43** (Undervalued by `+70.51%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$140.55** is within `+48.62%` of the Wall Street Bank Consensus Mean Target (**$94.57**). Adding back after-tax interest (`$4,114.80M`) avoids double-counting debt service when Total Debt (`$95,619.00M`) is deducted in the Enterprise-to-Equity bridge.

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
| **Enterprise Value (Base)** | $387,592.70M | $387,592.70M | $0.0000M | ✅ |
| **Implied Equity (Base)** | $294,785.70M | $294,785.70M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | $140.5542 | $140.5542 | $0.000000 | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=OK, Base=OK, Bull=OK | Bear=OK, Base=OK, Bull=OK | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_earnings_growth_trimmed_avg` | spread source = `trailing_earnings_growth_trimmed_avg`
    - Path A historical earnings trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5)): expected Bear/Base/Bull = 3.16% / 21.63% / 38.25% vs recorded 3.16% / 21.63% / 38.25% -> [PASS]
    - Historical series sources: yfinance_financials, sec_edgar_10k_xbrl (SEC EDGAR CIK 0000753308, us-gaap:NetIncomeLoss: backfilled 2021-12-31, 2020-12-31)
- **Data-quality warnings (2, non-fatal):**
  - ⚠️ growth_5yr_base = 0.2163 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.3825 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/nee_fy2025_run.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
