# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: Duke Energy Corporation (DUK)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-12-11 07:59:48 UTC`
- **Saved Audit Snapshot:** `data/duk_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$11,512.00M`) - CapEx (`$12,969.33M`) = Levered FCF (`-$1,457.33M`) + After-Tax Interest Add-Back (`$3,225.56M`) = **Baseline UFCF_0 = `$1,768.22M`**
- **Balance Sheet & Capital Structure:** Cash = `$245.00M` | Total Debt = `$90,869.00M` (47.4% weight) | Market Cap = `$100,652.54M` (52.6% weight) | Diluted Shares = `779.71M`
- **Institutional WACC Inputs:** Beta = `0.30` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.00%` | Effective Tax Rate = `11.24%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.93%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical earnings-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `-4.51% / 45.90% / 84.82%` | Method/Spread = `Historical earnings-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Provenance: raw yfinance earningsGrowth = 10.00% | Historical YoY rates (n=5, series=earnings, sorted ascending, raw/unclamped): [-34.75%, 9.81%, 11.41%, 59.24%, 183.81%] | Trimmed-average (5-rate rule): Bear = mean(g_(1..3)) = -4.51% | Base = mean(g_(1..5)) = 45.90% | Bull = mean(g_(3..5)) = 84.82% | SEC EDGAR 10-K supplement (CIK 0001326160, us-gaap:NetIncomeLoss): backfilled 2021-12-31, 2020-12-31
- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Base growth 45.90% is above the suggested 12% ceiling — aggressive historical average; review sustainability`
  - ⚠️ `Bear growth -4.51% is below the suggested -2% floor — deep-decline tail scenario`
  - ⚠️ `Bull growth 84.82% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.44% | -4.51% | 1.50% | $34,396.35 | **N/M (EV < Debt)** | $129.09 | N/M | $121.00 (Bank Low) | N/M |
| **Base** | 4.98% | 45.90% | 2.00% | $340,785.52 | **$320.84** | $129.09 | Undervalued (+148.54%) | $135.03 (Bank Mean) | +137.61% |
| **Bull** | 4.35% | 84.82% | 2.50% | $1,777,570.44 | **$2,163.56** | $129.09 | Undervalued (+1576.01%) | $145.00 (Bank High) | +1392.11% |

- ⚠️ **Equity Bridge Advisory Flag (`N/M` in Bear):** Bear: EV $34,396.35M + Cash $245.00M − Total Debt $90,869.00M = Implied Equity -$56,227.65M (<= 0). Elevated CapEx (CapEx $12,969.33M > OCF $11,512.00M; Levered FCF = -$1,457.33M) is depressing baseline UFCF_0 ($1,768.22M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `45.90%`, UFCF_0 = `$1,768.22M`, Cash = `$245.00M`, Total Debt = `$90,869.00M`, Shares = `779.71M`. Base WACC = `4.98%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $337.66 | $424.76 | $555.96 | $776.11 | $1,222.03 |
| **-0.50pp** | $268.29 | $329.15 | $414.60 | $543.31 | $759.27 |
| **+0.00pp** | $216.44 | $261.13 | **$320.84** | $404.67 | $530.95 |
| **+0.50pp** | $176.25 | $210.29 | $254.14 | $312.72 | $394.98 |
| **+1.00pp** | $144.18 | $170.88 | $204.29 | $247.31 | $304.80 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $1,768.22M`), a derived Base WACC of `4.98%`, and 5-year growth of `45.90%`, DUK's intrinsic share price is **$320.84** compared to the current market price of **$129.09** (Undervalued by `+148.54%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$320.84** is within `+137.61%` of the Wall Street Bank Consensus Mean Target (**$135.03**). Adding back after-tax interest (`$3,225.56M`) avoids double-counting debt service when Total Debt (`$90,869.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $90,869.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.
3. **Negative Implied Equity / `N/M` Advisory (Bear):** Bear: EV $34,396.35M + Cash $245.00M − Total Debt $90,869.00M = Implied Equity -$56,227.65M (<= 0). Elevated CapEx (CapEx $12,969.33M > OCF $11,512.00M; Levered FCF = -$1,457.33M) is depressing baseline UFCF_0 ($1,768.22M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, Implied Equity, and Intrinsic Share Price (incl. N/M iff Implied Equity <= 0).`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $1,768.22M | $1,768.22M | $0.0000M | ✅ |
| **Base WACC** | 4.9751% | 4.9751% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $340,785.52M | $340,785.52M | $0.0000M | ✅ |
| **Implied Equity (Base)** | $250,161.52M | $250,161.52M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | $320.8392 | $320.8392 | $0.000000 | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=N/M, Base=OK, Bull=OK | Bear=N/M, Base=OK, Bull=OK | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_earnings_growth_trimmed_avg` | spread source = `trailing_earnings_growth_trimmed_avg`
    - Path A historical earnings trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5)): expected Bear/Base/Bull = -4.51% / 45.90% / 84.82% vs recorded -4.51% / 45.90% / 84.82% -> [PASS]
    - Historical series sources: yfinance_financials, sec_edgar_10k_xbrl (SEC EDGAR CIK 0001326160, us-gaap:NetIncomeLoss: backfilled 2021-12-31, 2020-12-31)
- **Data-quality warnings (4, non-fatal):**
  - ⚠️ OCF/CapEx coverage = 0.89x < 1.0x -> Levered FCF is negative (-$1,457.33M). Common in heavy utility CapEx cycles; consider --normalize-window 3.
  - ⚠️ growth_5yr_bear = -0.0451 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_base = 0.4590 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.8482 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/duk_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
