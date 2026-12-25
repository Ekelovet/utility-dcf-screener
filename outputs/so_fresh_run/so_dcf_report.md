# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: The Southern Company (SO)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2025-12-31` | Retrieved `2026-12-16 04:22:19 UTC`
- **Saved Audit Snapshot:** `skills/utility-dcf-screener/data/so_snapshot.json` (Validated: financialCurrency=`USD`, marketCurrency=`USD`; USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$9,047.67M`) - CapEx (`$10,262.33M` [Scope: `Yahoo Finance Capital Expenditure line`]) = Levered FCF (`-$1,214.67M`) + After-Tax Interest Add-Back (`$2,701.68M`) = **Baseline UFCF_0 = `$1,487.01M`**
- **Balance Sheet & Capital Structure:** Cash = `$1,639.00M` | Total Debt = `$74,075.00M` (41.0% weight) | Market Cap = `$106,529.88M` (59.0% weight) | Diluted Shares = `1,164.26M`
- **Institutional WACC Inputs:** Beta = `0.28` | NYU Stern Implied ERP = `4.50%` *(Assumed benchmark)* | Pre-tax Cost of Debt = `4.37%` | Effective Tax Rate = `16.56%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.84%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical revenue-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `0.89% / 8.56% / 16.90%` | Method/Spread = `Historical revenue-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Historical YoY rates (n=5, series=revenue, sorted ascending, raw/unclamped): [-13.75%, 5.83%, 10.59%, 13.44%, 26.68%] | Trimmed-average (5-rate rule): Bear = mean(g_(1..3)) = 0.89% | Base = mean(g_(1..5)) = 8.56% | Bull = mean(g_(3..5)) = 16.90% | Single-source SEC EDGAR 10-K (CIK 0000092122, us-gaap:Revenues, all years consistent)
- **Growth Advisory Flags** (suggested advisory bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Bull growth 16.90% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 5.61% | 0.89% | 1.50% | $35,681.38 | **N/M (EV < Debt)** | $91.50 | N/M | $80.00 (Bank Low) | N/M |
| **Base** | 5.10% | 8.56% | 2.00% | $65,689.57 | **N/M (EV < Debt)** | $91.50 | N/M | $98.30 (Bank Mean) | N/M |
| **Bull** | 4.48% | 16.90% | 2.50% | $145,503.15 | **$62.76** | $91.50 | Overvalued (-31.41%) | $115.00 (Bank High) | -45.43% |

- **Table Notes (`N/M` & Bank Target Source):** `N/M` = **Not Meaningful** — displayed for per-share equity price, implied upside/downside, and gap vs. bank whenever raw `Implied Equity = EV + Cash − Total Debt ≤ 0` (exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever `WACC ≤ terminal g` or `EV + Cash − Total Debt ≤ 0`. **Wall Street Bank Targets** (Bank Low / Mean / High) are extracted from Yahoo Finance via `yfinance` (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`); when unavailable, they are reported explicitly as `Unavailable`. Assumed model inputs include ERP (`4.50%`), scenario debt spreads (`+50bps / 0 / -25bps`), and terminal growth (`1.5% / 2.0% / 2.5%`).
- ⚠️ **Equity Bridge Advisory Flag (`N/M` in Bear, Base):** Bear: EV $35,681.38M + Cash $1,639.00M − Total Debt $74,075.00M = Implied Equity -$36,754.62M (<= 0) | Base: EV $65,689.57M + Cash $1,639.00M − Total Debt $74,075.00M = Implied Equity -$6,746.43M (<= 0). Elevated CapEx (CapEx $10,262.33M > OCF $9,047.67M; Levered FCF = -$1,214.67M) is depressing baseline UFCF_0 ($1,487.01M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `8.56%`, UFCF_0 = `$1,487.01M`, Cash = `$1,639.00M`, Total Debt = `$74,075.00M`, Shares = `1,164.26M`. Base WACC = `5.10%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | N/M | $6.48 | $21.47 | $45.82 | $92.27 |
| **-0.50pp** | N/M | N/M | $5.22 | $19.92 | $43.81 |
| **+0.00pp** | N/M | N/M | **N/M** | $3.98 | $18.41 |
| **+0.50pp** | N/M | N/M | N/M | N/M | $2.78 |
| **+1.00pp** | N/M | N/M | N/M | N/M | N/M |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $1,487.01M`), a derived Base WACC of `5.10%`, and 5-year growth of `8.56%`, SO's Base Enterprise Value is **$65,689.57M**. After adding Cash (`$1,639.00M`) and deducting Total Debt (`$74,075.00M`), raw Implied Equity is `-$6,746.43M` (`<= 0`), so Intrinsic Share Price and Implied Upside/Downside vs. the current market price (**$91.50**) are reported as **N/M (EV < Debt)** rather than a negative share price.
- **Comparison with Wall Street Bank Targets:** Because Base Implied Equity is non-positive (Intrinsic Share Price = **N/M**), the percentage gap vs. the Wall Street Bank Consensus Mean Target (**$98.30**) is reported as **N/M**. Adding back after-tax interest (`$2,701.68M`) avoids double-counting debt service when Total Debt (`$74,075.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $74,075.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization & Reinvestment Scope:** Utility capital expenditure schedules fluctuate across regulatory rate cases, and holding companies with non-regulated project investments may split capital outflows across multiple investing lines; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles.
3. **Non-Meaningful Valuation When Total Debt Exceeds DCF Enterprise Value + Cash (`EV + Cash <= Total Debt`):** Because an Unlevered DCF bridges to equity via `Implied Equity = EV + Cash − Total Debt`, it cannot generate a meaningful per-share equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash (equivalently, `Net Debt >= EV`). In capital-intensive utilities where heavy CapEx (`CapEx > OCF`) depresses baseline `UFCF_0`, DCF `EV` can fall below Total Debt even for solvent companies; the skill reports `N/M` rather than a negative price or `$0.00` clamp, and should be supplemented with regulated-utility metrics (e.g., forward P/E or DDM).
4. **Negative Implied Equity / `N/M` Advisory (Bear, Base):** Bear: EV $35,681.38M + Cash $1,639.00M − Total Debt $74,075.00M = Implied Equity -$36,754.62M (<= 0); Base: EV $65,689.57M + Cash $1,639.00M − Total Debt $74,075.00M = Implied Equity -$6,746.43M (<= 0). Elevated CapEx (CapEx $10,262.33M > OCF $9,047.67M; Levered FCF = -$1,214.67M) is depressing baseline UFCF_0 ($1,487.01M) and Year 5 Terminal Value. Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M (rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV and Implied Equity figures are preserved in the JSON snapshot. Re-run with --normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions.

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across Levered FCF_0, After-Tax Interest, UFCF_0, Capital Weights, Bear/Base/Bull WACC & DCF intermediates, Enterprise Value, Implied Equity, Intrinsic Share Price (incl. N/M iff Implied Equity <= 0), 5x5 Sensitivity Grid, and Growth Provenance.`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **Levered FCF_0** | -$1,214.67M | -$1,214.67M | $0.0000M | ✅ |
| **After-Tax Interest Add-Back** | $2,701.68M | $2,701.68M | $0.0000M | ✅ |
| **UFCF_0** | $1,487.01M | $1,487.01M | $0.0000M | ✅ |
| **Capital Weights & Pre-Tax Kd** | W_e=58.99%, W_d=41.01%, Kd=4.37% | W_e=58.99%, W_d=41.01%, Kd=4.37% | 0.000000pp | ✅ |
| **Base WACC** | 5.1020% | 5.1020% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $65,689.57M | $65,689.57M | $0.0000M | ✅ |
| **Implied Equity (Base)** | -$6,746.43M | -$6,746.43M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | N/M | N/M (Equity <= 0) | Exact (N/M) | ✅ |
| **All-Scenario Intermediates (Bear/Base/Bull)** | All matched | WACC, PV/TV, Upside, Bank Gap, Verdict | Exact | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=N/M, Base=N/M, Bull=OK | Bear=N/M, Base=N/M, Bull=OK | Exact | ✅ |
| **Sensitivity Table (5x5 Grid)** | 25 cells checked | 25/25 exact | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_revenue_growth_trimmed_avg` | spread source = `trailing_revenue_growth_trimmed_avg`
    - Path A historical revenue trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5)): expected Bear/Base/Bull = 0.89% / 8.56% / 16.90% vs recorded 0.89% / 8.56% / 16.90% -> [PASS]
    - Historical series sources: sec_edgar_10k_xbrl (SEC EDGAR CIK 0000092122, us-gaap:Revenues, mode=single_source_sec_edgar)
- **Data-quality warnings (2, non-fatal):**
  - ⚠️ OCF/CapEx coverage = 0.88x < 1.0x -> Levered FCF is negative (-$1,214.67M). Common in heavy utility CapEx cycles; consider --normalize-window 3.
  - ⚠️ growth_5yr_bull = 0.1690 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 skills/utility-dcf-screener/scripts/dcf_verification_script.py --snapshot skills/utility-dcf-screener/data/so_snapshot.json` to independently verify UFCF_0, bottom-up WACC, scenario intermediates, sensitivity grid, and growth provenance.
