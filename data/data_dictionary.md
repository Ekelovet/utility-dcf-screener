# Data Dictionary: Automated Utilities Unlevered DCF (UFCF) Workflow

Place this file at: `final-project/data/data_dictionary.md`

## 1. Sources & Retrieval Protocol
* **Provider:** Yahoo Finance API via `yfinance` (with deterministic offline fallback from the last saved run snapshot `data/<ticker>_snapshot.json`, e.g., `data/duk_snapshot.json`, for classroom reproducibility).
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
| `bank_target_low` / `mean` / `high` | Analyst Summary | Wall Street sell-side banks' 12-month Low, Consensus Mean, and High target share prices (USD). |
| `growth_source` | Derived | Source of the 5-yr growth assumption: `trailing_{earnings\|revenue}_growth_median`, `analyst_earnings_growth_yfinance`, `eia_aeo_market_growth_fallback`, or `explicit_market_growth_override`. |
| `growth_5yr_bear` / `base` / `bull` | Derived | Scenario 5-yr UFCF growth (decimal). From the company's own trailing distribution: **Base = median, Bear = P25, Bull = P75**, used **raw with no enforced clamps** (P25 ≤ P50 ≤ P75 keeps Bear ≤ Base ≤ Bull). |
| `growth_percentiles` | Derived | Raw trailing YoY growth percentiles `{series, p25, p50, p75, n}` (Net Income preferred; Total Revenue fallback). |
| `growth_flags` | Derived | **Advisory flags** (not clamps) when a scenario growth rate leaves loosened suggested bounds (Base/Bear floor `-2.0%`, Base/Bull ceiling `12.0%`), e.g. "Bull growth 13.2% is above the suggested 12.0% ceiling". |
| `spread_source` | Derived | Source of the Bear/Bull spread: `trailing_{...}_growth_percentiles`, `historical_revenue_growth_sigma`, `explicit_spread_override`, or `fixed_default_150bp`. |