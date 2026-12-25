# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: UGI Corporation (UGI)

## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation
- **Data Source Mode:** `live_yfinance_statements_and_TNX`
- **Statement Basis:** `3/3 years averaged` | Fiscal Period `2026-09-30` | Retrieved `2026-12-16 04:22:37 UTC`
- **Saved Audit Snapshot:** `skills/utility-dcf-screener/data/ugi_snapshot.json` (Validated: financialCurrency=`USD`, marketCurrency=`USD`; USD (in millions, except per-share data))
- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`$1,181.33M`) - CapEx (`$832.00M` [Scope: `Yahoo Finance Capital Expenditure line`]) = Levered FCF (`$349.33M`) + After-Tax Interest Add-Back (`$375.21M`) = **Baseline UFCF_0 = `$724.54M`**
- **Balance Sheet & Capital Structure:** Cash = `$483.00M` | Total Debt = `$7,216.00M` (52.0% weight) | Market Cap = `$6,666.27M` (48.0% weight) | Diluted Shares = `214.56M`
- **Institutional WACC Inputs:** Beta = `0.98` | NYU Stern Implied ERP = `4.50%` *(Assumed benchmark)* | Pre-tax Cost of Debt = `6.13%` | Effective Tax Rate = `15.11%`
- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `4.84%` (Base) | 52W High = `5.36%` (Bear) | 52W Low = `3.96%` (Bull)
- **5-Year UFCF Growth Assumptions:** Source = `Company historical revenue-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)` | Bear/Base/Bull = `-10.44% / 1.09% / 12.12%` | Method/Spread = `Historical revenue-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)` | Historical YoY rates (n=5, series=revenue, sorted ascending, raw/unclamped): [-19.24%, -11.66%, -0.43%, 1.07%, 35.71%] | Trimmed-average (5-rate rule): Bear = mean(g_(1..3)) = -10.44% | Base = mean(g_(1..5)) = 1.09% | Bull = mean(g_(3..5)) = 12.12% | Single-source SEC EDGAR 10-K (CIK 0000884614, us-gaap:Revenues, all years consistent)
- **Growth Advisory Flags** (suggested advisory bounds: Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):
  - ⚠️ `Bear growth -10.44% is below the suggested -2% floor — deep-decline tail scenario`
  - ⚠️ `Bull growth 12.12% is above the suggested 12% ceiling — aggressive tail scenario`

## 2. Derived Scenario Assumptions & Unlevered DCF Output Table
| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bear** | 7.65% | -10.44% | 1.50% | $6,921.21 | **$0.88** | $31.07 | Overvalued (-97.18%) | $38.00 (Bank Low) | -97.69% |
| **Base** | 7.14% | 1.09% | 2.00% | $13,798.52 | **$32.93** | $31.07 | Undervalued (+5.99%) | $41.50 (Bank Mean) | -20.65% |
| **Bull** | 6.59% | 12.12% | 2.50% | $27,610.23 | **$97.30** | $31.07 | Undervalued (+213.17%) | $46.00 (Bank High) | +111.53% |

- **Table Notes (`N/M` & Bank Target Source):** `N/M` = **Not Meaningful** — displayed for per-share equity price, implied upside/downside, and gap vs. bank whenever raw `Implied Equity = EV + Cash − Total Debt ≤ 0` (exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever `WACC ≤ terminal g` or `EV + Cash − Total Debt ≤ 0`. **Wall Street Bank Targets** (Bank Low / Mean / High) are extracted from Yahoo Finance via `yfinance` (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`); when unavailable, they are reported explicitly as `Unavailable`. Assumed model inputs include ERP (`4.50%`), scenario debt spreads (`+50bps / 0 / -25bps`), and terminal growth (`1.5% / 2.0% / 2.5%`).

## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)
- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `1.09%`, UFCF_0 = `$724.54M`, Cash = `$483.00M`, Total Debt = `$7,216.00M`, Shares = `214.56M`. Base WACC = `7.14%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).
| WACC (pp vs Base) | g = 1.0% | g = 1.5% | g = 2.0% | g = 2.5% | g = 3.0% |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **-1.00pp** | $35.21 | $41.09 | $48.40 | $57.70 | $69.97 |
| **-0.50pp** | $29.31 | $34.06 | $39.83 | $47.00 | $56.13 |
| **+0.00pp** | $24.37 | $28.27 | **$32.93** | $38.60 | $45.63 |
| **+0.50pp** | $20.17 | $23.42 | $27.25 | $31.83 | $37.39 |
| **+1.00pp** | $16.56 | $19.30 | $22.50 | $26.26 | $30.75 |

## 4. Analytical Observation & Benchmark Comparison
- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = $724.54M`), a derived Base WACC of `7.14%`, and 5-year growth of `1.09%`, UGI's intrinsic share price is **$32.93** compared to the current market price of **$31.07** (Undervalued by `+5.99%`).
- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **$32.93** is within `-20.65%` of the Wall Street Bank Consensus Mean Target (**$41.50**). Adding back after-tax interest (`$375.21M`) avoids double-counting debt service when Total Debt (`$7,216.00M`) is deducted in the Enterprise-to-Equity bridge.

## 5. Model Limitations
1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = $7,216.00M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.
2. **CapEx Cycle Normalization & Reinvestment Scope:** Utility capital expenditure schedules fluctuate across regulatory rate cases, and holding companies with non-regulated project investments may split capital outflows across multiple investing lines; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles.
3. **Non-Meaningful Valuation When Total Debt Exceeds DCF Enterprise Value + Cash (`EV + Cash <= Total Debt`):** Because an Unlevered DCF bridges to equity via `Implied Equity = EV + Cash − Total Debt`, it cannot generate a meaningful per-share equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash (equivalently, `Net Debt >= EV`). In capital-intensive utilities where heavy CapEx (`CapEx > OCF`) depresses baseline `UFCF_0`, DCF `EV` can fall below Total Debt even for solvent companies; the skill reports `N/M` rather than a negative price or `$0.00` clamp, and should be supplemented with regulated-utility metrics (e.g., forward P/E or DDM).

## 6. Verification Status
- **Verification outcome (PASS):** `[PASS] 0.00% discrepancy confirmed across Levered FCF_0, After-Tax Interest, UFCF_0, Capital Weights, Bear/Base/Bull WACC & DCF intermediates, Enterprise Value, Implied Equity, Intrinsic Share Price (incl. N/M iff Implied Equity <= 0), 5x5 Sensitivity Grid, and Growth Provenance.`
- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):
| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |
| :--- | :---: | :---: | :---: | :---: |
| **Levered FCF_0** | $349.33M | $349.33M | $0.0000M | ✅ |
| **After-Tax Interest Add-Back** | $375.21M | $375.21M | $0.0000M | ✅ |
| **UFCF_0** | $724.54M | $724.54M | $0.0000M | ✅ |
| **Capital Weights & Pre-Tax Kd** | W_e=48.02%, W_d=51.98%, Kd=6.13% | W_e=48.02%, W_d=51.98%, Kd=6.13% | 0.000000pp | ✅ |
| **Base WACC** | 7.1425% | 7.1425% | 0.000000pp | ✅ |
| **Enterprise Value (Base)** | $13,798.52M | $13,798.52M | $0.0000M | ✅ |
| **Implied Equity (Base)** | $7,065.52M | $7,065.52M | $0.0000M | ✅ |
| **Intrinsic Share Price (Base)** | $32.9303 | $32.9303 | $0.000000 | ✅ |
| **All-Scenario Intermediates (Bear/Base/Bull)** | All matched | WACC, PV/TV, Upside, Bank Gap, Verdict | Exact | ✅ |
| **Scenario N/M Status (Bear/Base/Bull)** | Bear=OK, Base=OK, Bull=OK | Bear=OK, Base=OK, Bull=OK | Exact | ✅ |
| **Sensitivity Table (5x5 Grid)** | 25 cells checked | 25/25 exact | Exact | ✅ |
- **Growth Provenance Check (PASS):** source = `trailing_revenue_growth_trimmed_avg` | spread source = `trailing_revenue_growth_trimmed_avg`
    - Path A historical revenue trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5)): expected Bear/Base/Bull = -10.44% / 1.09% / 12.12% vs recorded -10.44% / 1.09% / 12.12% -> [PASS]
    - Historical series sources: sec_edgar_10k_xbrl (SEC EDGAR CIK 0000884614, us-gaap:Revenues, mode=single_source_sec_edgar)
- **Data-quality warnings (2, non-fatal):**
  - ⚠️ growth_5yr_bear = -0.1044 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
  - ⚠️ growth_5yr_bull = 0.1212 is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).
- Re-run it manually with `python3 skills/utility-dcf-screener/scripts/dcf_verification_script.py --snapshot skills/utility-dcf-screener/data/ugi_snapshot.json` to independently verify UFCF_0, bottom-up WACC, scenario intermediates, sensitivity grid, and growth provenance.
