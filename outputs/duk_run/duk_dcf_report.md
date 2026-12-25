# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: Duke Energy Corporation (DUK)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-12-16 04:21:42 UTC`
- **Saved Audit Snapshot:** `skills/utility-dcf-screener/data/duk_snapshot.json` (Validated: financialCurrency=`USD`, marketCurrency=`USD`; USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$11,512.00M`) - CapEx (`$12,969.33M` [Scope: `Yahoo Finance Capital Expenditure line`]) = Levered FCF (`-$1,457.33M`) + After-Tax Interest Add-Back (`$3,225.56M`) = **Baseline UFCF_0 = `$1,768.22M`**
- **Balance Sheet & Capital Structure:** Cash = `$245.00M` | Total Debt = `$90,869.00M` (48.2% weight) | Market Cap = `$97,767.62M` (51.8% weight) | Diluted Shares = `779.71M`
- **Institutional WACC Inputs:** Beta = `0.30` | NYU Stern Implied ERP = `4.50%` *(Assumed benchmark)* | Pre-tax Cost of Debt = `4.00%` | Effective Tax Rate = `11.24%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.84%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical revenue-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `3.62% / 6.78% / 9.47%` | Method/Spread = `Historical revenue-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Historical YoY rates (n=5, series=revenue, sorted ascending, raw/unclamped): [1.02%, 4.46%, 5.37%, 6.19%, 16.84%] | Trimmed-average (5-rate rule): Bear = mean(g_(1..3)) = 3.62% | Base = mean(g_(1..5)) = 6.78% | Bull = mean(g_(3..5)) = 9.47% | Single-source SEC EDGAR 10-K (CIK 0001326160, us-gaap:RegulatedAndUnregulatedOperatingRevenue, all years consistent)

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.42% | 3.62% | 1.50% | $50,416.20 | **N/M (EV < Debt)** | $125.39 | N/M | $121.00 (Bank Low) | N/M |
| **Base** | 4.91% | 6.78% | 2.00% | $77,060.93 | **N/M (EV < Debt)** | $125.39 | N/M | $134.76 (Bank Mean) | N/M |
| **Bull** | 4.33% | 9.47% | 2.50% | $136,028.49 | **$58.23** | $125.39 | Overvalued (-53.56%) | $145.00 (Bank High) | -59.84% |

- **Table Notes (`N/M` & Bank Target Source):** `N/M` = **Not Meaningful** — displayed for per-share equity price, implied upside/downside, and gap vs. bank whenever raw `Implied Equity = EV + Cash − Total Debt ≤ 0` (exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever `WACC ≤ terminal g` or `EV + Cash − Total Debt ≤ 0`. **Wall Street Bank Targets** (Bank Low / Mean / High) are extracted from Yahoo Finance via `yfinance` (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`); when unavailable, they are reported explicitly as `Unavailable`. Assumed model inputs include ERP (`4.50%`), scenario debt spreads (`+50bps / 0 / -25bps`), and terminal growth (`1.5% / 2.0% / 2.5%`).
- ⚠️ **Equity Bridge Advisory Flag (`N/M` in Bear, Base):** Bear: EV $50,416.20M + Cash $245.00M − Total Debt $90,869.00M = Implied Equity -$40,207.80M (<= 0) | Base: EV $77,060.93M + Cash $245.00M − Total Debt $90,869.00M = Implied Equity -$13,563.07M (<= 0). Elevated CapEx (CapEx $12,969.33M > OCF $11,512.00M; Levered FCF = -$1,457.33M) is depressing baseline UFCF_0 ($1,768.22M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `6.78%`, UFCF_0 = `$1,768.22M`, Cash = `$245.00M`, Total Debt = `$90,869.00M`, Shares = `779.71M`. Base WACC = `4.91%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | N/M | $5.60 | $34.96 | $85.18 | $190.64 |
| **-0.50pp** | N/M | N/M | $3.35 | $32.16 | $81.41 |
| **+0.00pp** | N/M | N/M | **N/M** | $1.15 | $29.41 |
| **+0.50pp** | N/M | N/M | N/M | N/M | N/M |
| **+1.00pp** | N/M | N/M | N/M | N/M | N/M |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $1,768.22M`), a derived Base WACC of `4.91%`, and 5-year growth of `6.78%`, DUK's Base Enterprise Value is **$77,060.93M**. After adding Cash (`$245.00M`) and deducting Total Debt (`$90,869.00M`), raw Implied Equity is `-$13,563.07M` (`<= 0`), so Intrinsic Share Price and Implied Upside/Downside vs. the current market price (**$125.39**) are reported as **N/M (EV < Debt)** rather than a negative share price.
- **Comparison with Wall Street Bank Targets:** Because Base Implied Equity is non-positive (Intrinsic Share Price = **N/M**), the percentage gap vs. the Wall Street Bank Consensus Mean Target (**$134.76**) is reported as **N/M**. Adding back after-tax interest (`$3,225.56M`) avoids double-counting debt service when Total Debt (`$90,869.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $90,869.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization & Reinvestment Scope:** Utility capital expenditure schedules fluctuate across regulatory rate cases, and holding companies with non-regulated project investments may split capital outflows across multiple investing lines; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles.
3. **Non-Meaningful Valuation When Total Debt Exceeds DCF Enterprise Value + Cash (`EV + Cash <= Total Debt`):** Because an Unlevered DCF bridges to equity via `Implied Equity = EV + Cash − Total Debt`, it cannot generate a meaningful per-share equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash (equivalently, `Net Debt >= EV`). In capital-intensive utilities where heavy CapEx (`CapEx > OCF`) depresses baseline `UFCF_0`, DCF `EV` can fall below Total Debt even for solvent companies; the skill reports `N/M` rather than a negative price or `$0.00` clamp, and should be supplemented with regulated-utility metrics (e.g., forward P/E or DDM).
4. **Negative Implied Equity / `N/M` Advisory (Bear, Base):** Bear: EV $50,416.20M + Cash $245.00M − Total Debt $90,869.00M = Implied Equity -$40,207.80M (<= 0); Base: EV $77,060.93M + Cash $245.00M − Total Debt $90,869.00M = Implied Equity -$13,563.07M (<= 0). Elevated CapEx (CapEx $12,969.33M > OCF $11,512.00M; Levered FCF = -$1,457.33M) is depressing baseline UFCF_0 ($1,768.22M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across Levered FCF_0, After-Tax Interest, UFCF_0, Capital Weights, Bear/Base/Bull WACC & DCF intermediates, Enterprise Value, Implied Equity, Intrinsic Share Price (incl. N/M iff Implied Equity <= 0), 5x5 Sensitivity Grid, and Growth Provenance.`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **Levered FCF_0** | -$1,457.33M | -$1,457.33M | $0.0000M | ✅ |
| **After-Tax Interest Add-Back** | $3,225.56M | $3,225.56M | $0.0000M | ✅ |
| **UFCF_0** | $1,768.22M | $1,768.22M | $0.0000M | ✅ |
| **Capital Weights & Pre-Tax Kd** | W_e=51.83%, W_d=48.17%, Kd=4.00% | W_e=51.83%, W_d=48.17%, Kd=4.00% | 0.000000pp | ✅ |
| **Base WACC** | 4.9088% | 4.9088% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $77,060.93M | $77,060.93M | $0.0000M | ✅ |
| **Implied Equity (Base)** | -$13,563.07M | -$13,563.07M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | N/M | N/M (Equity <= 0) | Exact (N/M) | ✅ |
| **All-Scenario Intermediates (Bear/Base/Bull)** | All matched | WACC, PV/TV, Upside, Bank Gap, Verdict | Exact | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=N/M, Base=N/M, Bull=OK | Bear=N/M, Base=N/M, Bull=OK | Exact | ✅ |
| **Sensitivity Table (5x5 Grid)** | 25 cells checked | 25/25 exact | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_revenue_growth_trimmed_avg` | spread source = `trailing_revenue_growth_trimmed_avg`
    - Path A historical revenue trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5)): expected Bear/Base/Bull = 3.62% / 6.78% / 9.47% vs recorded 3.62% / 6.78% / 9.47% -> [PASS]
    - Historical series sources: sec_edgar_10k_xbrl (SEC EDGAR CIK 0001326160, us-gaap:RegulatedAndUnregulatedOperatingRevenue, mode=single_source_sec_edgar)
- **Data-quality warnings (1, non-fatal):**
  - ⚠️ OCF/CapEx coverage = 0.89x < 1.0x -> Levered FCF is negative (-$1,457.33M). Common in heavy utility CapEx cycles; consider --normalize-window 3.
- Re-run it manually with `python3 skills/utility-dcf-screener/scripts/dcf_verification_script.py --snapshot skills/utility-dcf-screener/data/duk_snapshot.json` to independently verify UFCF_0, bottom-up WACC, scenario intermediates, sensitivity grid, and growth provenance.
