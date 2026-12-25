# Data Dictionary: Automated Utilities Unlevered DCF (UFCF) Workflow

## 1. Sources & Retrieval Protocol
* **Consistent Source Policy (Zero Mixed Definitions):**
  * **6-Year Historical Revenue / Growth Series:** Official **SEC EDGAR XBRL `companyfacts` (`10-K` filings)** preferred as a **single consistent audited GAAP source** across all 6 fiscal years (zero cross-provider splicing). Falls back to strictly single-source `yfinance` if SEC EDGAR is unavailable or does not cover the latest fiscal year.
  * **Statement Totals & Live Market/Benchmark Data:** Yahoo Finance API via `yfinance` (single-period statement totals, market cap, share price, shares outstanding, beta, Wall Street analyst targets `targetLowPrice` / `targetMeanPrice` / `targetHighPrice`, and `^TNX` 10-Year U.S. Treasury yields), with strict `financialCurrency == market_currency == "USD"` validation and automatic investing-outflow / CapEx completeness checks.
  * **Offline Reproducibility:** No company figures are hardcoded in source code; offline mode loads bundled/saved snapshots under `skills/utility-dcf-screener/data/` (or `--offline-snapshot <path>`).
* **Institutional Benchmarks (Explicitly Labeled as Assumed Inputs):**
  * **Risk-Free Rate ($R_f$):** U.S. 10-Year Treasury Yield (`^TNX`) — Current yield (Base), 52-Week High (Bear), and 52-Week Low (Bull). If live `^TNX` is unavailable, fallback yields (`4.45% / 4.95% / 3.85%`) are explicitly labeled in `input_provenance.tnx`.
  * **Equity Risk Premium ($\text{ERP}$):** NYU Stern (Prof. Aswath Damodaran) U.S. Implied Equity Risk Premium (`4.50%`, labeled as assumed benchmark).
  * **Terminal Growth Rate ($g_{\text{term}}$):** Assumed macro benchmarks — `1.50%` (Bear, EIA baseline load growth), `2.00%` (Base, Federal Reserve FOMC inflation target), and `2.50%` (Bull, long-run nominal GDP).
  * **Scenario Debt-Spread Adjustments:** Assumed Bear `+50 bps`, Base `0 bps`, Bull `-25 bps` on after-tax cost of debt.
* **Units & Currency Validation:** Both `financial_currency` (`ticker.info.financialCurrency`) and `market_currency` (`ticker.info.currency`) are validated to equal `"USD"` (non-USD or mismatched currencies halt loudly). All monetary figures are stored in **USD millions**, share counts in **millions of diluted shares**, per-share prices in **USD**, and rates as decimals. All numeric values are checked for finiteness (`math.isfinite`; `NaN`/`Infinity` are rejected).

---

## 2. Field Definitions & Mathematical Formulas

### A. Snapshot Metadata & Currency Validation
| Field Name | Source | Description |
| :--- | :--- | :--- |
| `ticker` / `company_name` | Yahoo Finance (`ticker.info`) | Stock ticker symbol and company legal name (`longName`). |
| `source_mode` | Workflow | Extraction mode (`live_yfinance_statements_and_TNX` or `verified_run_snapshot (offline file)`). |
| `retrieval_timestamp` | Workflow | UTC timestamp when live data was retrieved (`YYYY-MM-DD HH:MM:SS UTC`). |
| `fiscal_period` | Cash Flow Statement | Latest fiscal year-end date (`YYYY-MM-DD`). |
| `normalization_years` / `statement_basis` | Workflow | Number of fiscal years averaged for OCF/CapEx (e.g., `3` / `"3/3 years averaged"`). |
| `financial_currency` / `market_currency` / `currency` | Yahoo Finance (`ticker.info`) | Validated `"USD"` for both statement reporting currency (`financialCurrency`) and quote currency (`currency`), plus display unit label `"USD (in millions, except per-share data)"`. Non-USD or mismatched currencies halt with `ValueError`. |

### B. Financial Statement & Reinvestment-Scope Inputs
| Field Name | Statement / Source | Formula / Description |
| :--- | :--- | :--- |
| `operating_cash_flow` | Cash Flow Statement | Consolidated cash generated from operations (USD millions; averaged over `normalization_years`). |
| `capex` | Cash Flow Statement / 10-K Override | Positive magnitude of Capital Expenditures $|\text{CapEx}|$ (USD millions). |
| `capex_source` / `capex_scope` / `capex_yfinance_reported` | Derived / CLI | Source (`yfinance_capital_expenditure` or `explicit_reconciled_override`), documented scope description, and the original Yahoo Finance `Capital Expenditure` magnitude (USD millions). |
| `investing_cash_flow_avg` / `net_investment_purchase_and_sale_avg` | Cash Flow Statement | Multi-year average `Investing Cash Flow` and `Net Investment Purchase And Sale` (USD millions) used to check CapEx completeness. |
| `reinvestment_scope_warning` | Derived Completeness Check | Non-null advisory whenever net investing outflows materially exceed Yahoo Finance `Capital Expenditure` (e.g., holding companies splitting non-regulated project investments such as NEE's NEER line). |
| `capex_components_3yr_avg_m` | 10-K Reconciliation (optional) | Audited 10-K line-item breakdown for reconciled consolidated reinvestment scope snapshots (e.g., `skills/utility-dcf-screener/data/nee_fy2025_run.json`: FPL CapEx, nuclear fuel, other CapEx, NEER independent power & other investments, and NEER asset-sale recycling memo). |
| `model_status` / `expected_halt_reason` | Boundary Metadata (optional) | Present on intentional guardrail-halt snapshots (e.g., `"HALTED_NEGATIVE_UFCF"` on consolidated `NEE` where `UFCF_0 <= 0`) explaining the expected exit-1 boundary condition. |
| `levered_fcf_0` | Derived | $\text{Operating Cash Flow} - |\text{CapEx}|$ (USD millions). Independently verified in §6. |
| `interest_expense` | Income Statement | Annual interest expense (USD millions, must be $\ge 0$). Required on live runs; halts with `ValueError` if missing or nonfinite (no assumed cost-of-debt fallback). |
| `effective_tax_rate` | Income Statement | $\tau = \frac{\text{Tax Provision}}{\text{Pretax Income}}$, bounded to $[0.10, 0.30]$. Halts with `ValueError` if `Tax Provision` is missing/nonfinite or `Pretax Income` is missing/non-positive. Exact status (`yfinance_income_statement` or `yfinance_income_statement_clamped` with `raw_rate`) is recorded in `input_provenance.effective_tax_rate` and labeled in reports. |
| `after_tax_interest_addback` | Derived | $\text{Interest Expense} \times (1 - \tau)$ (USD millions). Independently verified in §6. |
| `ufcf_0` | Derived | **Baseline Year 0 Unlevered Free Cash Flow:** $\text{Levered FCF}_0 + \text{Interest Expense} \times (1 - \tau)$ (USD millions). Must be `> 0`; otherwise the workflow halts cleanly. |
| `cash` / `total_debt` | Balance Sheet | Cash & cash equivalents ($\ge 0$) and Total Debt $D$ ($> 0$, USD millions). |

### C. Market, Benchmark, Analyst Target & Assumption Provenance Inputs
| Field Name | Source | Formula / Description |
| :--- | :--- | :--- |
| `market_cap` / `shares_outstanding` / `current_price` | Market Summary | Equity market value $E$ (USD millions), diluted shares (millions), and latest share price (USD). Must be finite and `> 0`. |
| `beta` | Market Summary | 5-Year Monthly Beta ($\beta$). Required on live runs; halts with `ValueError` if missing or nonfinite from Yahoo Finance (no assumed beta fallback). |
| `tnx_current` / `tnx_52w_high` / `tnx_52w_low` | Yahoo Finance (`^TNX`) | 10-Year U.S. Treasury yield benchmarks (decimals): Current (Base), 52-Week High (Bear), 52-Week Low (Bull). Fallback values (`0.0445 / 0.0495 / 0.0385`) are flagged in `input_provenance.tnx`. |
| `erp_damodaran` | Benchmark Assumption | Fixed NYU Stern (Prof. Aswath Damodaran) U.S. Implied Equity Risk Premium (`0.0450` = `4.50%`), explicitly labeled as assumed benchmark. |
| `bank_target_low` / `bank_target_mean` / `bank_target_high` | Yahoo Finance (`ticker.info`) | Sell-side analyst consensus target prices (`targetLowPrice`, `targetMeanPrice`, `targetHighPrice`). Stored as `null` and reported as **`Unavailable`** when missing. |
| `analyst_targets_status` / `analyst_opinion_count` | Yahoo Finance (`ticker.info`) | Availability status (`available`, `partial`, or `unavailable`) and covering analyst count (`numberOfAnalystOpinions`, or `null`). |
| `input_provenance` | Derived Metadata | Structured provenance object documenting actual vs. clamped vs. assumed status for `beta`, `interest_expense`, `kd_pretax`, `effective_tax_rate`, `tnx`, `erp_damodaran`, `terminal_growth`, and `debt_spread_adjustments`. |

### D. Scenario Growth & Provenance Fields
| Field Name | Source | Formula / Description |
| :--- | :--- | :--- |
| `growth_source` / `spread_source` | Derived | Source of 5-yr growth and Bear/Bull split (`trailing_{revenue\|earnings}_growth_trimmed_avg`, `analyst_earnings_growth_yfinance`, `eia_aeo_market_growth_fallback`, `explicit_market_growth_override`, `explicit_spread_override`, `historical_revenue_growth_sigma`, `eia_aeo_band_default`). |
| `growth_5yr_bear` / `growth_5yr_base` / `growth_5yr_bull` | Derived | Scenario 5-yr UFCF growth rates (decimals, raw/unclamped): trimmed-average split from `historical_growth_series` (Path A) or `Base +/- spread` (Path B). |
| `historical_growth_series` | SEC EDGAR 10-K XBRL (preferred) / `yfinance` | Trailing 5-yr YoY growth series with `series_consistency` (`mode`: `single_source_sec_edgar` or `single_source_yfinance`, `consistent`), `annual_values_m`, `rates_chronological`, `rates_sorted`, `n`, `k`, and trimmed-average `bear`/`base`/`bull`. Strictly single-source (cross-source splicing is rejected by both workflow and verifier). Re-verified end-to-end in §6. |
| `historical_growth_sigma` | Derived | Sample standard deviation of trailing YoY revenue growth from the consistent historical series (decimal; `null` if unavailable in a legacy offline snapshot — never silently injected). |
| `growth_flags` | Derived | Advisory flags (never clamps) for scenario growth outside `[-2%, 12%]`, spread `> 5pp`, or historical sample size `n < 5`. |
| `earnings_g_raw` / `market_growth_base_raw` / `growth_spread_applied` | Derived | Raw Path B inputs (`yfinance` `earningsGrowth`, explicit `--market-growth-base`, and applied spread) preserved for independent provenance recomputation (`null` when unused). |
| `eia_band_low` / `eia_band_high` | Reference | U.S. EIA Annual Energy Outlook electricity-demand reference band (`0.009` / `0.016`, i.e., `0.9%–1.6%/yr`). |

### E. Calculated Valuation & Sensitivity Outputs (`calculated_outputs`)
| Field Name | Description |
| :--- | :--- |
| `calculated_outputs.weights` | Capital structure weights `w_e`, `w_d`, and `kd_pretax`. Independently verified in §6. |
| `calculated_outputs.scenarios.*` | Bear, Base, and Bull DCF intermediates (`rf`, `ke`, `kd_after_tax`, `wacc`, `g_5yr`, `g_term`, `ufcf_year1`, `ufcf_year5`, `pv_ufcf_sum`, `tv_5`, `pv_tv`, `enterprise_value`, `implied_equity`, `equity_value`, `is_nm`, `price_status`, `raw_intrinsic_price`, `reported_price`, `intrinsic_price`, `bank_target`, `bank_label`, `upside_vs_market_pct`, `gap_vs_bank_pct`, `verdict`). All intermediates and outputs are independently verified in §6. |
| `calculated_outputs.sensitivity_table` | 5×5 WACC × terminal-growth intrinsic share price grid (`wacc_labels_pp`, `g_term_labels`, `base_wacc`, `base_g_5yr`, `base_wacc_idx`, `base_g_term_idx`, `current_price`, `matrix`). Every cell and bold-cell index is independently verified in §6. |
