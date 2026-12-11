# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: Duke Energy Corporation (DUK)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-12-11 07:49:17 UTC`
- **Saved Audit Snapshot:** `data/duk_snapshot.json` (USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$11,512.00M`) - CapEx (`$12,969.33M`) = Levered FCF (`-$1,457.33M`) + After-Tax Interest Add-Back (`$3,225.56M`) = **Baseline UFCF_0 = `$1,768.22M`**
- **Balance Sheet & Capital Structure:** Cash = `$245.00M` | Total Debt = `$90,869.00M` (47.4% weight) | Market Cap = `$100,652.54M` (52.6% weight) | Diluted Shares = `779.71M`
- **Institutional WACC Inputs:** Beta = `0.30` | NYU Stern Implied ERP = `4.50%` | Pre-tax Cost of Debt = `4.00%` | Effective Tax Rate = `11.24%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.93%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical earnings-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `10.61% / 26.82% / 35.33%` | Method/Spread = `Historical earnings-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Provenance: raw yfinance earningsGrowth = 10.00% | Historical YoY rates (n=3 of 5, series=earnings, sorted ascending, raw/unclamped): [9.81%, 11.41%, 59.24%] | Trimmed-average split (k=2): Bear = mean(bottom 2) = 10.61% | Base = mean(all 3) = 26.82% | Bull = mean(top 2) = 35.33%
- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Sample-size advisory: only n=3 of 5 valid historical YoY earnings growth rates available; applied trimmed-average split with k=2 (Bear=mean of bottom 2, Base=mean of all 3, Bull=mean of top 2) — no silent clamping`
  - ⚠️ `Base growth 26.82% is above the suggested 12% ceiling — aggressive historical average; review sustainability`
  - ⚠️ `Bull growth 35.33% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.44% | 10.61% | 1.50% | $68,129.29 | **N/M (EV < Debt)** | $129.09 | N/M | $121.00 (Bank Low) | N/M |
| **Base** | 4.98% | 26.82% | 2.00% | $172,157.18 | **$104.57** | $129.09 | Overvalued (-19.00%) | $135.03 (Bank Mean) | -22.56% |
| **Bull** | 4.35% | 35.33% | 2.50% | $380,725.08 | **$372.06** | $129.09 | Undervalued (+188.22%) | $145.00 (Bank High) | +156.60% |

- ⚠️ **Equity Bridge Advisory Flag (`N/M` in Bear):** Bear: EV $68,129.29M + Cash $245.00M − Total Debt $90,869.00M = Implied Equity -$22,494.71M (<= 0). Elevated CapEx (CapEx $12,969.33M > OCF $11,512.00M; Levered FCF = -$1,457.33M) is depressing baseline UFCF_0 ($1,768.22M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `26.82%`, UFCF_0 = `$1,768.22M`, Cash = `$245.00M`, Total Debt = `$90,869.00M`, Shares = `779.71M`. Base WACC = `4.98%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $113.00 | $156.22 | $221.33 | $330.56 | $551.83 |
| **-0.50pp** | $78.54 | $108.73 | $151.13 | $215.00 | $322.16 |
| **+0.00pp** | $52.77 | $74.94 | **$104.57** | $146.17 | $208.82 |
| **+0.50pp** | $32.78 | $49.67 | $71.43 | $100.50 | $141.31 |
| **+1.00pp** | $16.83 | $30.07 | $46.65 | $68.00 | $96.53 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $1,768.22M`), a derived Base WACC of `4.98%`, and 5-year growth of `26.82%`, DUK's intrinsic share price is **$104.57** compared to the current market price of **$129.09** (Overvalued by `-19.00%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$104.57** is within `-22.56%` of the Wall Street Bank Consensus Mean Target (**$135.03**). Adding back after-tax interest (`$3,225.56M`) avoids double-counting debt service when Total Debt (`$90,869.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $90,869.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.
3. **Negative Implied Equity / `N/M` Advisory (Bear):** Bear: EV $68,129.29M + Cash $245.00M − Total Debt $90,869.00M = Implied Equity -$22,494.71M (<= 0). Elevated CapEx (CapEx $12,969.33M > OCF $11,512.00M; Levered FCF = -$1,457.33M) is depressing baseline UFCF_0 ($1,768.22M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, Implied Equity, and Intrinsic Share Price (incl. N/M iff Implied Equity <= 0).`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **UFCF_0** | $1,768.22M | $1,768.22M | $0.0000M | ✅ |
| **Base WACC** | 4.9751% | 4.9751% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $172,157.18M | $172,157.18M | $0.0000M | ✅ |
| **Implied Equity (Base)** | $81,533.18M | $81,533.18M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | $104.5686 | $104.5686 | $0.000000 | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=N/M, Base=OK, Bull=OK | Bear=N/M, Base=OK, Bull=OK | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_earnings_growth_trimmed_avg` | spread source = `trailing_earnings_growth_trimmed_avg`
    - Path A historical earnings trimmed average (n=3, k=2: mean(bottom 2) / mean(all 3) / mean(top 2)): expected Bear/Base/Bull = 10.61% / 26.82% / 35.33% vs recorded 10.61% / 26.82% / 35.33% -> [PASS]
- **Data-quality warnings (4, non-fatal):**
  - ⚠️ OCF/CapEx coverage = 0.89x < 1.0x -> Levered FCF is negative (-$1,457.33M). Common in heavy utility CapEx cycles; consider --normalize-window 3.
  - ⚠️ growth_5yr_base = 0.2682 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.3533 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ Historical growth series has n=3 (< 5 target YoY rates); trimmed-average split uses k=2 (no silent clamping).
- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot data/duk_snapshot.json` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic.
