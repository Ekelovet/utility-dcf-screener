# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: UGI Corporation (UGI)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2026-09-30` | Retrieved `2026-12-11 08:16:53 UTC`
- **Saved Audit Snapshot:** `data/ugi_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$1,181.33M`) - CapEx (`$832.00M`) = Levered FCF (`$349.33M`) + After-Tax Interest Add-Back (`$375.21M`) = **Baseline UFCF_0 = `$724.54M`**
- **Balance Sheet & Capital Structure:** Cash = `$483.00M` | Total Debt = `$7,216.00M` (50.8% weight) | Market Cap = `$6,983.81M` (49.2% weight) | Diluted Shares = `214.56M`
- **Institutional WACC Inputs:** Beta = `0.98` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `6.13%` | Effective Tax Rate = `15.11%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.93%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical revenue-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `-10.44% / 1.09% / 12.12%` | Method/Spread = `Historical revenue-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Historical YoY rates (n=5, series=revenue, sorted ascending, raw/unclamped): [-19.24%, -11.66%, -0.43%, 1.07%, 35.71%] | Trimmed-average (5-rate rule): Bear = mean(g_(1..3)) = -10.44% | Base = mean(g_(1..5)) = 1.09% | Bull = mean(g_(3..5)) = 12.12% | SEC EDGAR 10-K supplement (CIK 0000884614, us-gaap:Revenues): backfilled 2022-09-30, 2021-09-30
- **Growth Advisory Flags** (suggested advisory bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Bear growth -10.44% is below the suggested -2% floor — deep-decline tail scenario`
  - ⚠️ `Bull growth 12.12% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 7.70% | -10.44% | 1.50% | $6,872.03 | **$0.65** | $32.55 | Overvalued (-98.01%) | $38.00 (Bank Low) | -98.29% |
| **Base** | 7.23% | 1.09% | 2.00% | $13,558.73 | **$31.81** | $32.55 | Overvalued (-2.27%) | $41.50 (Bank Mean) | -23.34% |
| **Bull** | 6.63% | 12.12% | 2.50% | $27,337.45 | **$96.03** | $32.55 | Undervalued (+195.03%) | $46.00 (Bank High) | +108.76% |

- **Table Notes (`N/M` & Bank Target Source):** `N/M` = **Not Meaningful** — displayed for per-share equity price, implied upside/downside, and gap vs. bank whenever raw `Implied Equity = EV + Cash − Total Debt ≤ 0` (exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever `WACC ≤ terminal g` or `EV + Cash − Total Debt ≤ 0`. **Wall Street Bank Targets** (Bank Low / Mean / High) are extracted from Yahoo Finance via `yfinance` (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`), representing anonymous aggregated 12-month sell-side analyst consensus across covering brokerages.

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `1.09%`, UFCF_0 = `$724.54M`, Cash = `$483.00M`, Total Debt = `$7,216.00M`, Shares = `214.56M`. Base WACC = `7.23%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $34.05 | $39.70 | $46.68 | $55.53 | $67.12 |
| **-0.50pp** | $28.34 | $32.92 | $38.46 | $45.31 | $54.00 |
| **+0.00pp** | $23.55 | $27.32 | **$31.81** | $37.25 | $43.98 |
| **+0.50pp** | $19.47 | $22.62 | $26.32 | $30.73 | $36.07 |
| **+1.00pp** | $15.95 | $18.62 | $21.71 | $25.35 | $29.68 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $724.54M`), a derived Base WACC of `7.23%`, and 5-year growth of `1.09%`, UGI's intrinsic share price is **$31.81** compared to the current market price of **$32.55** (Overvalued by `-2.27%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$31.81** is within `-23.34%` of the Wall Street Bank Consensus Mean Target (**$41.50**). Adding back after-tax interest (`$375.21M`) avoids double-counting debt service when Total Debt (`$7,216.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $7,216.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.
3. **Non-Meaningful Valuation When Total Debt Exceeds DCF Enterprise Value + Cash (`EV + Cash <= Total Debt`):** Because an Unlevered DCF bridges to equity via `Implied Equity = EV + Cash − Total Debt`, it cannot generate a meaningful per-share equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash (equivalently, `Net Debt >= EV`). In capital-intensive utilities where heavy CapEx (`CapEx > OCF`) depresses baseline `UFCF_0`, DCF `EV` can fall below Total Debt even for solvent companies; the skill reports `N/M` rather than a negative price or `$0.00` clamp, and should be supplemented with regulated-utility metrics (e.g., forward P/E or DDM).

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, Implied Equity, and Intrinsic Share Price (incl. N/M iff Implied Equity <= 0).`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $724.54M | $724.54M | $0.0000M | ✅ |
| **Base WACC** | 7.2338% | 7.2338% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $13,558.73M | $13,558.73M | $0.0000M | ✅ |
| **Implied Equity (Base)** | $6,825.73M | $6,825.73M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | $31.8127 | $31.8127 | $0.000000 | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=OK, Base=OK, Bull=OK | Bear=OK, Base=OK, Bull=OK | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_revenue_growth_trimmed_avg` | spread source = `trailing_revenue_growth_trimmed_avg`
    - Path A historical revenue trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5)): expected Bear/Base/Bull = -10.44% / 1.09% / 12.12% vs recorded -10.44% / 1.09% / 12.12% -> [PASS]
    - Historical series sources: yfinance_financials, sec_edgar_10k_xbrl (SEC EDGAR CIK 0000884614, us-gaap:Revenues: backfilled 2022-09-30, 2021-09-30)
- **Data-quality warnings (2, non-fatal):**
  - ⚠️ growth_5yr_bear = -0.1044 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.1212 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/ugi_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
