# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: NextEra Energy, Inc. (NEE)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-12-11 08:16:02 UTC`
- **Saved Audit Snapshot:** `data/nee_fy2025_run.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$12,348.67M`) - CapEx (`$9,112.00M`) = Levered FCF (`$3,236.67M`) + After-Tax Interest Add-Back (`$4,114.80M`) = **Baseline UFCF_0 = `$7,351.47M`**
- **Balance Sheet & Capital Structure:** Cash = `$2,812.00M` | Total Debt = `$95,619.00M` (35.6% weight) | Market Cap = `$172,880.94M` (64.4% weight) | Diluted Shares = `2,097.31M`
- **Institutional WACC Inputs:** Beta = `0.59` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.78%` | Effective Tax Rate = `10.00%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.93%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical revenue-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `-2.12% / 10.11% / 22.56%` | Method/Spread = `Historical revenue-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Historical YoY rates (n=5, series=revenue, sorted ascending, raw/unclamped): [-11.95%, -5.16%, 10.74%, 22.77%, 34.16%] | Trimmed-average (5-rate rule): Bear = mean(g_(1..3)) = -2.12% | Base = mean(g_(1..5)) = 10.11% | Bull = mean(g_(3..5)) = 22.56% | SEC EDGAR 10-K supplement (CIK 0000753308, us-gaap:RegulatedAndUnregulatedOperatingRevenue): backfilled 2021-12-31, 2020-12-31
- **Growth Advisory Flags** (suggested advisory bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Bear growth -2.12% is below the suggested -2% floor — deep-decline tail scenario`
  - ⚠️ `Bull growth 22.56% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 6.87% | -2.12% | 1.50% | $118,104.57 | **$12.06** | $82.43 | Overvalued (-85.37%) | $57.00 (Bank Low) | -78.84% |
| **Base** | 6.41% | 10.11% | 2.00% | $242,468.20 | **$71.36** | $82.43 | Overvalued (-13.43%) | $94.57 (Bank Mean) | -24.54% |
| **Bull** | 5.70% | 22.56% | 2.50% | $552,648.22 | **$219.25** | $82.43 | Undervalued (+165.99%) | $117.00 (Bank High) | +87.40% |

- **Table Notes (`N/M` & Bank Target Source):** `N/M` = **Not Meaningful** — displayed for per-share equity price, implied upside/downside, and gap vs. bank whenever raw `Implied Equity = EV + Cash − Total Debt ≤ 0` (exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever `WACC ≤ terminal g` or `EV + Cash − Total Debt ≤ 0`. **Wall Street Bank Targets** (Bank Low / Mean / High) are extracted from Yahoo Finance via `yfinance` (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`), representing anonymous aggregated 12-month sell-side analyst consensus across covering brokerages.

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `10.11%`, UFCF_0 = `$7,351.47M`, Cash = `$2,812.00M`, Total Debt = `$95,619.00M`, Shares = `2,097.31M`. Base WACC = `6.41%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $75.59 | $88.91 | $106.14 | $129.29 | $162.04 |
| **-0.50pp** | $63.04 | $73.45 | $86.52 | $103.43 | $126.14 |
| **+0.00pp** | $52.82 | $61.14 | **$71.36** | $84.19 | $100.78 |
| **+0.50pp** | $44.33 | $51.12 | $59.29 | $69.31 | $81.90 |
| **+1.00pp** | $37.16 | $42.79 | $49.45 | $57.48 | $67.32 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $7,351.47M`), a derived Base WACC of `6.41%`, and 5-year growth of `10.11%`, NEE's intrinsic share price is **$71.36** compared to the current market price of **$82.43** (Overvalued by `-13.43%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$71.36** is within `-24.54%` of the Wall Street Bank Consensus Mean Target (**$94.57**). Adding back after-tax interest (`$4,114.80M`) avoids double-counting debt service when Total Debt (`$95,619.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $95,619.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.
3. **Non-Meaningful Valuation When Total Debt Exceeds DCF Enterprise Value + Cash (`EV + Cash <= Total Debt`):** Because an Unlevered DCF bridges to equity via `Implied Equity = EV + Cash − Total Debt`, it cannot generate a meaningful per-share equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash (equivalently, `Net Debt >= EV`). In capital-intensive utilities where heavy CapEx (`CapEx > OCF`) depresses baseline `UFCF_0`, DCF `EV` can fall below Total Debt even for solvent companies; the skill reports `N/M` rather than a negative price or `$0.00` clamp, and should be supplemented with regulated-utility metrics (e.g., forward P/E or DDM).

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, Implied Equity, and Intrinsic Share Price (incl. N/M iff Implied Equity <= 0).`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $7,351.47M | $7,351.47M | $0.0000M | ✅ |
| **Base WACC** | 6.4105% | 6.4105% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $242,468.20M | $242,468.20M | $0.0000M | ✅ |
| **Implied Equity (Base)** | $149,661.20M | $149,661.20M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | $71.3586 | $71.3586 | $0.000000 | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=OK, Base=OK, Bull=OK | Bear=OK, Base=OK, Bull=OK | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_revenue_growth_trimmed_avg` | spread source = `trailing_revenue_growth_trimmed_avg`
    - Path A historical revenue trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5)): expected Bear/Base/Bull = -2.12% / 10.11% / 22.56% vs recorded -2.12% / 10.11% / 22.56% -> [PASS]
    - Historical series sources: yfinance_financials, sec_edgar_10k_xbrl (SEC EDGAR CIK 0000753308, us-gaap:RegulatedAndUnregulatedOperatingRevenue: backfilled 2021-12-31, 2020-12-31)
- **Data-quality warnings (2, non-fatal):**
  - ⚠️ growth_5yr_bear = -0.0212 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.2256 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/nee_fy2025_run.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
