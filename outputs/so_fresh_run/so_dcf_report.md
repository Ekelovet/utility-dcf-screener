# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: The Southern Company (SO)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-12-11 10:40:31 UTC`
- **Saved Audit Snapshot:** `data/so_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$9,047.67M`) - CapEx (`$10,262.33M`) = Levered FCF (`-$1,214.67M`) + After-Tax Interest Add-Back (`$2,701.68M`) = **Baseline UFCF_0 = `$1,487.01M`**
- **Balance Sheet & Capital Structure:** Cash = `$1,639.00M` | Total Debt = `$74,075.00M` (40.4% weight) | Market Cap = `$109,359.04M` (59.6% weight) | Diluted Shares = `1,164.26M`
- **Institutional WACC Inputs:** Beta = `0.28` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.37%` | Effective Tax Rate = `16.56%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.93%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical revenue-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `0.30% / 7.57% / 15.83%` | Method/Spread = `Historical revenue-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Historical YoY rates (n=5, series=revenue, sorted ascending, raw/unclamped): [-14.86%, 5.22%, 10.54%, 13.44%, 23.51%] | Trimmed-average (5-rate rule): Bear = mean(g_(1..3)) = 0.30% | Base = mean(g_(1..5)) = 7.57% | Bull = mean(g_(3..5)) = 15.83% | SEC EDGAR 10-K supplement (CIK 0000092122, us-gaap:Revenues): backfilled 2021-12-31, 2020-12-31
- **Growth Advisory Flags** (suggested advisory bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Bull growth 15.83% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.63% | 0.30% | 1.50% | $34,596.54 | **N/M (EV < Debt)** | $93.93 | N/M | $80.00 (Bank Low) | N/M |
| **Base** | 5.17% | 7.57% | 2.00% | $61,497.38 | **N/M (EV < Debt)** | $93.93 | N/M | $98.45 (Bank Mean) | N/M |
| **Bull** | 4.49% | 15.83% | 2.50% | $138,305.15 | **$56.58** | $93.93 | Overvalued (-39.77%) | $115.00 (Bank High) | -50.80% |

- **Table Notes (`N/M` & Bank Target Source):** `N/M` = **Not Meaningful** — displayed for per-share equity price, implied upside/downside, and gap vs. bank whenever raw `Implied Equity = EV + Cash − Total Debt ≤ 0` (exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever `WACC ≤ terminal g` or `EV + Cash − Total Debt ≤ 0`. **Wall Street Bank Targets** (Bank Low / Mean / High) are extracted from Yahoo Finance via `yfinance` (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`), representing anonymous aggregated 12-month sell-side analyst consensus across covering brokerages.
- ⚠️ **Equity Bridge Advisory Flag (`N/M` in Bear, Base):** Bear: EV $34,596.54M + Cash $1,639.00M − Total Debt $74,075.00M = Implied Equity -$37,839.46M (<= 0) | Base: EV $61,497.38M + Cash $1,639.00M − Total Debt $74,075.00M = Implied Equity -$10,938.62M (<= 0). Elevated CapEx (CapEx $10,262.33M > OCF $9,047.67M; Levered FCF = -$1,214.67M) is depressing baseline UFCF_0 ($1,487.01M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `7.57%`, UFCF_0 = `$1,487.01M`, Cash = `$1,639.00M`, Total Debt = `$74,075.00M`, Shares = `1,164.26M`. Base WACC = `5.17%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | N/M | $1.80 | $15.27 | $36.80 | $76.70 |
| **-0.50pp** | N/M | N/M | $0.63 | $13.84 | $34.96 |
| **+0.00pp** | N/M | N/M | **N/M** | N/M | $12.44 |
| **+0.50pp** | N/M | N/M | N/M | N/M | N/M |
| **+1.00pp** | N/M | N/M | N/M | N/M | N/M |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $1,487.01M`), a derived Base WACC of `5.17%`, and 5-year growth of `7.57%`, SO's Base Enterprise Value is **$61,497.38M**. After adding Cash (`$1,639.00M`) and deducting Total Debt (`$74,075.00M`), raw Implied Equity is `-$10,938.62M` (`<= 0`), so Intrinsic Share Price and Implied Upside/Downside vs. the current market price (**$93.93**) are reported as **N/M (EV < Debt)** rather than a negative share price.
- **Comparison with Wall Street Bank Targets:** Because Base Implied Equity is non-positive (Intrinsic Share Price = **N/M**), the percentage gap vs. the Wall Street Bank Consensus Mean Target (**$98.45**) is reported as **N/M**. Adding back after-tax interest (`$2,701.68M`) avoids double-counting debt service when Total Debt (`$74,075.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $74,075.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.
3. **Non-Meaningful Valuation When Total Debt Exceeds DCF Enterprise Value + Cash (`EV + Cash <= Total Debt`):** Because an Unlevered DCF bridges to equity via `Implied Equity = EV + Cash − Total Debt`, it cannot generate a meaningful per-share equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash (equivalently, `Net Debt >= EV`). In capital-intensive utilities where heavy CapEx (`CapEx > OCF`) depresses baseline `UFCF_0`, DCF `EV` can fall below Total Debt even for solvent companies; the skill reports `N/M` rather than a negative price or `$0.00` clamp, and should be supplemented with regulated-utility metrics (e.g., forward P/E or DDM).
4. **Negative Implied Equity / `N/M` Advisory (Bear, Base):** Bear: EV $34,596.54M + Cash $1,639.00M − Total Debt $74,075.00M = Implied Equity -$37,839.46M (<= 0); Base: EV $61,497.38M + Cash $1,639.00M − Total Debt $74,075.00M = Implied Equity -$10,938.62M (<= 0). Elevated CapEx (CapEx $10,262.33M > OCF $9,047.67M; Levered FCF = -$1,214.67M) is depressing baseline UFCF_0 ($1,487.01M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, Implied Equity, and Intrinsic Share Price (incl. N/M iff Implied Equity <= 0).`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $1,487.01M | $1,487.01M | $0.0000M | ✅ |
| **Base WACC** | 5.1712% | 5.1712% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $61,497.38M | $61,497.38M | $0.0000M | ✅ |
| **Implied Equity (Base)** | -$10,938.62M | -$10,938.62M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | N/M | N/M (Equity <= 0) | Exact (N/M) | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=N/M, Base=N/M, Bull=OK | Bear=N/M, Base=N/M, Bull=OK | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_revenue_growth_trimmed_avg` | spread source = `trailing_revenue_growth_trimmed_avg`
    - Path A historical revenue trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5)): expected Bear/Base/Bull = 0.30% / 7.57% / 15.83% vs recorded 0.30% / 7.57% / 15.83% -> [PASS]
    - Historical series sources: yfinance_financials, sec_edgar_10k_xbrl (SEC EDGAR CIK 0000092122, us-gaap:Revenues: backfilled 2021-12-31, 2020-12-31)
- **Data-quality warnings (2, non-fatal):**
  - ⚠️ OCF/CapEx coverage = 0.88x < 1.0x -> Levered FCF is negative (-$1,214.67M). Common in heavy utility CapEx cycles; consider --normalize-window 3.
  - ⚠️ growth_5yr_bull = 0.1583 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/so_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
