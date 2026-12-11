# Data Dictionary: Automated Utilities Unlevered DCF (UFCF) Workflow

## 1. Sources & Retrieval Protocol
* **Providers:** Yahoo Finance API via `yfinance` (latest financial statements, market data, aggregated Wall Street sell-side analyst consensus targets via `ticker.info` fields `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`, and `^TNX` 10-Year U.S. Treasury yields), supplemented by official **SEC EDGAR XBRL `companyfacts` (`10-K` filings)** when `yfinance` returns fewer than 6 annual periods (with deterministic offline fallback from the saved run snapshot `data/<ticker>_snapshot.json`, e.g., `data/duk_snapshot.json`, for classroom reproducibility).
* **Institutional Benchmarks:**
  * **Risk-Free Rate ($R_f$):** U.S. 10-Year Treasury Yield (`^TNX`) — Current yield (Base), 52-Week High (Bear), and 52-Week Low (Bull).
  * **Equity Risk Premium ($\text{ERP}$):** NYU Stern (Prof. Aswath Damodaran) U.S. Implied Equity Risk Premium ($4.50\%$).
  * **Terminal Growth Rate ($g_{\text{term}}$):** U.S. EIA baseline electricity load growth ($1.50\%$ Bear), Federal Reserve FOMC official inflation target ($2.00\%$ Base), and long-run nominal GDP cap ($2.50\%$ Bull).
* **Units & Scaling:** All monetary statement figures (`operating_cash_flow`, `capex`, `levered_fcf_0`, `interest_expense`, `after_tax_interest_addback`, `ufcf_0`, `cash`, `total_debt`, `market_cap`) are stored in **USD millions**. Share count (`shares_outstanding`) is stored in **millions of diluted shares**. Share prices are in **USD per share**, and rates/percentages are stored as decimals (e.g., `0.0445` = $4.45\%$).

---

## 2. Field Definitions & Mathematical Formulas

| Field Name | Statement / Source | Formula / Description |
| :--- | :--- | :--- |
| `operating_cash_flow` | Cash Flow Statement | Cash generated from core utility operations (USD millions). |
| `capex` | Cash Flow Statement | Absolute value of Capital Expenditures $|\text{CapEx}|$ (USD millions). |
| `levered_fcf_0` | Derived | $\text{Operating Cash Flow} - |\text{CapEx}|$ (USD millions). |
| `interest_expense` | Income Statement | Annual interest paid on total debt (USD millions). |
| `effective_tax_rate` | Income Statement | $\tau = \frac{\text{Tax Provision}}{\text{Pretax Income}}$, bounded to $[0.10, 0.30]$. |
| `after_tax_interest_addback` | Derived | $\text{Interest Expense} \times (1 - \tau)$, added back to unlever cash flows (USD millions). |
| `ufcf_0` | Derived | **Baseline Year 0 Unlevered Free Cash Flow:** $\text{Levered FCF}_0 + \text{Interest Expense} \times (1 - \tau)$ (USD millions). |
| `cash` | Balance Sheet | Cash and cash equivalents (USD millions). |
| `total_debt` | Balance Sheet | Short-term plus long-term debt $D$ (USD millions). |
| `market_cap` | Market Summary | Market value of equity $E$ (USD millions). |
| `shares_outstanding` | Market Summary | Diluted shares outstanding (millions). |
| `beta` | Market Summary | 5-Year Monthly Beta ($\beta$) regressed against the S&P 500 (`^GSPC`). |
| `current_price` | Market Summary | Latest market share price (USD). |
| `bank_target_low` / `mean` / `high` | Yahoo Finance (`yfinance` Analyst Summary) | Extracted via `yfinance` (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`) — anonymous aggregated 12-month Low, Consensus Mean, and High sell-side analyst target share prices (USD) across covering Wall Street brokerages (individual bank names are not exposed by `yfinance`). |
| `growth_source` | Derived | Source of the 5-yr growth assumption: `trailing_{earnings\|revenue}_growth_trimmed_avg` (Path A), `analyst_earnings_growth_yfinance` (raw/unclamped), `eia_aeo_market_growth_fallback` (EIA AEO Reference-case anchor 1.3%, raw), or `explicit_market_growth_override` (raw). |
| `growth_5yr_bear` / `base` / `bull` | Derived | Scenario 5-yr UFCF growth (decimal). Preferred Path A: trimmed-average method over up to 5 sorted historical YoY growth rates $g_{(1)} \le \dots \le g_{(n)}$ with $k = \lceil n/2 \rceil$ — for $n = 5$: **Bear = $\text{mean}(g_{(1)}, g_{(2)}, g_{(3)})$**, **Base = $\text{mean}(g_{(1)}, \dots, g_{(5)})$**, **Bull = $\text{mean}(g_{(3)}, g_{(4)}, g_{(5)})$**; for $2 \le n < 5$, Bear = mean of bottom $k$, Base = mean of all $n$, Bull = mean of top $k$ (with a labeled sample-size advisory warning, no silent clamping). Path B fallback: Base = raw analyst/EIA/override value, **Bear = Base − spread, Bull = Base + spread**, with no Bear floor / Bull cap. |
| `historical_growth_series` | Derived | Raw saved trailing 5-year YoY growth series `{series, statement_line, method, expected_n, data_sources, sec_edgar_cik, sec_edgar_tag, sec_edgar_years_added, annual_values_m, skipped_periods, rates_chronological, rate_periods, rates_sorted, n, k, bear, base, bull}` (**Total/Operating Revenue preferred**; Net Income fallback). When `yfinance` returns fewer than 6 annual columns, older fiscal years are supplemented from official SEC EDGAR 10-K XBRL `companyfacts` (revenue tags matched to `yfinance` overlap, or `us-gaap:NetIncomeLoss` fallback). YoY rates are strict consecutive 1-year `newer/older − 1` pairs (non-positive years recorded in `skipped_periods` rather than bridged). Used by the §6 verifier to independently recompute Bear, Base, and Bull. |
| `historical_growth_sigma` | Derived | Sample standard deviation of forward YoY Total/Operating Revenue growth over up to 5 YoY rates (raw, unclamped). `0.0` when fewer than 3 usable years exist; `abs(rate)` when only one YoY rate exists (a magnitude, not a true sigma). Years with non-positive values are skipped. |
| `growth_flags` | Derived | **Advisory flags** (not clamps) when a scenario growth rate leaves suggested advisory bounds (Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`) or when fewer than 5 valid historical YoY rates are available (`n < 5` sample-size advisory). Applied to both Path A and Path B runs. |
| `spread_source` | Derived | Source of the Bear/Bull split/spread: `trailing_{revenue\|earnings}_growth_trimmed_avg` (Path A); for Path B the chain `explicit_spread_override` (raw) → `historical_revenue_growth_sigma` (raw) → `eia_aeo_band_default` (EIA AEO band half-width 0.35pp). |
| `earnings_g_raw` | Derived | Raw yfinance `earningsGrowth` value (decimal) when the analyst path was consulted; `null` otherwise. Stored for provenance recomputation. |
| `market_growth_base_raw` | Derived | Raw `--market-growth-base` override value (decimal); `null` when not provided. Stored for provenance recomputation. |
| `eia_band_low` / `eia_band_high` | Reference | US EIA AEO electricity-demand band consulted as the documented public scenario anchor: `0.009` / `0.016` (0.9% / 1.6% per year). |
| `growth_spread_applied` | Derived | The Bear/Bull spread actually applied in Path B (decimal); `null` for Path A trimmed-average runs. Reused by the verifier for provenance checks. |
| `calculated_outputs.scenarios.*.implied_equity` | Derived | Exact raw implied equity $\text{EV} + \text{Cash} - \text{Total Debt}$ (USD millions), preserved unclamped even when $\le 0$ (aliased as `equity_value`). |
| `calculated_outputs.scenarios.*.is_nm` / `price_status` | Derived | Non-positive equity status flags (`N/M` = **Not Meaningful**): `is_nm = true` and `price_status = "N/M"` whenever `implied_equity <= 0` (`is_nm = false`, `price_status = "OK"` otherwise). When `is_nm` is true, `reported_price` / `intrinsic_price` is `"N/M"`, `upside_vs_market_pct` and `gap_vs_bank_pct` are `null`, and `raw_intrinsic_price` preserves the exact unclamped `implied_equity / shares_outstanding`. In Section 3 sensitivity tables, `N/M` likewise marks cells where `WACC <= terminal g` or `EV + Cash - Total Debt <= 0`. |