#!/usr/bin/env python3
"""
Automated Utilities Unlevered DCF (UFCF) & Bank Benchmark Workflow

Extracts USD-validated financial statements and US Treasury yields via yfinance,
pulls consistent single-source 6-year audited revenue history from official SEC EDGAR
10-K XBRL Company Facts (zero cross-provider splicing; falls back to single-source yfinance),
checks reinvestment/CapEx completeness against total investing outflows, halts on missing
beta/Interest Expense/Tax Provision rather than inventing defaults, never fabricates
missing Wall Street analyst targets, explicitly labels clamped/benchmark rates,
computes Unlevered Free Cash Flow (UFCF_0 = OCF - |CapEx| + Interest * (1 - TaxRate)),
derives bottom-up Bear/Base/Bull WACC and trimmed-average growth rates, runs a 5-year
Unlevered DCF (reporting N/M when EV + Cash - Total Debt <= 0), generates source-linked
Markdown and optional self-contained HTML reports, and automatically runs the independent
verifier (dcf_verification_script.py) on the saved snapshot.
"""

import argparse
import datetime
import html
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
from typing import Callable, Optional

# No company-specific figures are hardcoded in this script. Offline/fallback data is
# loaded from the bundled/saved snapshot data/<ticker>_snapshot.json (or an explicit
# --offline-snapshot path) so the skill stays fully general and portable.

# Suggested ADVISORY growth bounds (NOT enforced clamps; trigger visible FLAGs only).
SUGGESTED_GROWTH_BASE_MIN = -0.02
SUGGESTED_GROWTH_BASE_MAX = 0.12
SUGGESTED_GROWTH_BEAR_MIN = -0.02
SUGGESTED_GROWTH_BULL_MAX = 0.12

HISTORICAL_GROWTH_TARGET_N = 5

SEC_EDGAR_USER_AGENT = os.environ.get(
    "SEC_EDGAR_USER_AGENT",
    "UtilityDCFScreener/1.2 (ieda4000h@ust.hk)",
)
_SEC_TICKER_CIK_CACHE: Optional[dict] = None

# US EIA AEO (Annual Energy Outlook) electricity retail sales growth band
EIA_AEO_GROWTH_LOW = 0.009
EIA_AEO_GROWTH_REFERENCE = 0.013
EIA_AEO_GROWTH_HIGH = 0.016
EIA_AEO_BAND_HALF_WIDTH = (EIA_AEO_GROWTH_HIGH - EIA_AEO_GROWTH_LOW) / 2.0  # 0.0035

SUGGESTED_SPREAD_MAX = 0.05


def _is_finite_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _finite_float_or_none(v) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return None
    return fv if math.isfinite(fv) else None


def _finite_positive_or_none(v) -> Optional[float]:
    fv = _finite_float_or_none(v)
    return fv if (fv is not None and fv > 0.0) else None


def _reject_nonfinite_constant(token: str) -> None:
    raise ValueError(f"Nonfinite JSON constant '{token}' is not permitted.")


def validate_usd_currency(info: dict, ticker_symbol: str) -> tuple:
    """Require both financial-statement currency and quote currency to be USD."""
    fin_ccy = str(info.get("financialCurrency") or "").strip().upper()
    mkt_ccy = str(info.get("currency") or "").strip().upper()
    if not fin_ccy:
        raise ValueError(
            f"Ticker {ticker_symbol}: financialCurrency is missing from Yahoo Finance metadata; "
            "refusing to assume USD."
        )
    if not mkt_ccy:
        raise ValueError(
            f"Ticker {ticker_symbol}: market currency is missing from Yahoo Finance metadata; "
            "refusing to assume USD."
        )
    if fin_ccy != "USD" or mkt_ccy != "USD":
        raise ValueError(
            f"Ticker {ticker_symbol}: unsupported currency (financialCurrency={fin_ccy}, "
            f"market_currency={mkt_ccy}). This skill uses USD ^TNX and US ERP and supports "
            "USD-reporting US utilities only."
        )
    return fin_ccy, mkt_ccy


def _avg_statement_line(frame, label: str, window: int) -> tuple:
    """Average a statement line over up to `window` fiscal years (skips NaN/missing)."""
    if frame is None or frame.empty or label not in frame.index:
        return None, 0
    vals = []
    for col in list(frame.columns)[:window]:
        fv = _finite_float_or_none(frame.loc[label, col])
        if fv is not None:
            vals.append(fv)
    if not vals:
        return None, 0
    return sum(vals) / len(vals), len(vals)


def _historical_growth_sigma(inc, max_rates: int = 5, rates_override: Optional[list] = None) -> float:
    """Standard deviation of trailing YoY revenue growth (decimal).
    Uses `rates_override` (from the consistent historical series) when supplied so sigma
    always reflects the same consistent series as the trimmed-average growth rates."""
    if rates_override is not None:
        clean = [float(r) for r in rates_override if _is_finite_number(r)][:max_rates]
        if not clean:
            return 0.0
        if len(clean) < 2:
            return abs(clean[0])
        return statistics.stdev(clean)

    if inc is None or inc.empty:
        return 0.0
    rev_row = None
    for candidate in ("Total Revenue", "Operating Revenue"):
        if candidate in inc.index:
            rev_row = candidate
            break
    if rev_row is None:
        return 0.0
    revs = []
    for col in list(inc.columns):
        v = _finite_float_or_none(inc.loc[rev_row, col])
        if v is not None and v > 0:
            revs.append(v)
        if len(revs) >= max_rates + 1:
            break
    if len(revs) < 3:
        return 0.0
    rates = [revs[i - 1] / revs[i] - 1.0 for i in range(1, len(revs)) if revs[i] > 0][:max_rates]
    if not rates:
        return 0.0
    if len(rates) < 2:
        return abs(rates[0])
    return statistics.stdev(rates)


def compute_trimmed_growth_scenarios(rates: list) -> Optional[dict]:
    """Compute Bear / Base / Bull growth rates via the trimmed-average method over up to 5
    historical YoY growth rates, sorted ascending as g_(1) <= ... <= g_(n):
      k = (n + 1) // 2 = ceil(n / 2):
        Bear = mean(sorted[:k]), Base = mean(sorted), Bull = mean(sorted[-k:])
    Returns None when fewer than 2 valid finite rates exist.
    """
    clean = [float(r) for r in rates if _is_finite_number(r)]
    if len(clean) < 2:
        return None
    sorted_rates = sorted(clean)
    n = len(sorted_rates)
    k = (n + 1) // 2
    bear = sum(sorted_rates[:k]) / k
    base = sum(sorted_rates) / n
    bull = sum(sorted_rates[-k:]) / k
    return {
        "rates_sorted": sorted_rates,
        "n": n,
        "k": k,
        "bear": bear,
        "base": base,
        "bull": bull,
    }


def _sec_edgar_get_json(url: str, timeout: int = 15) -> dict:
    """Fetch a JSON payload from SEC EDGAR using the required descriptive User-Agent."""
    import urllib.request
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": SEC_EDGAR_USER_AGENT,
            "Accept-Encoding": "identity",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_sec_edgar_annual_series(ticker_symbol: str, series_name: str,
                                   max_years: int = HISTORICAL_GROWTH_TARGET_N + 1,
                                   yf_by_year: Optional[dict] = None) -> Optional[dict]:
    """Fetch audited annual 10-K series from official SEC EDGAR XBRL Company Facts API.

    Evaluates candidate GAAP tags in standard hierarchy order so callers can use a complete
    single-source 6-year audited SEC EDGAR series with zero cross-provider splicing.
    """
    global _SEC_TICKER_CIK_CACHE
    if not ticker_symbol:
        return None
    sym = ticker_symbol.upper().strip()
    try:
        if _SEC_TICKER_CIK_CACHE is None:
            raw_tickers = _sec_edgar_get_json("https://www.sec.gov/files/company_tickers.json")
            _SEC_TICKER_CIK_CACHE = {
                str(v.get("ticker", "")).upper(): str(v["cik_str"]).zfill(10)
                for v in raw_tickers.values()
                if "ticker" in v and "cik_str" in v
            }
        cik = _SEC_TICKER_CIK_CACHE.get(sym)
        if not cik:
            return None

        facts_doc = _sec_edgar_get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
        us_gaap = (facts_doc.get("facts") or {}).get("us-gaap") or {}

        if series_name == "revenue":
            candidate_tags = (
                "RegulatedAndUnregulatedOperatingRevenue",
                "Revenues",
                "RevenueFromContractWithCustomerExcludingAssessedTax",
                "SalesRevenueNet",
            )
        else:
            candidate_tags = ("NetIncomeLoss", "ProfitLoss")

        latest_yf_fy = max(yf_by_year.keys()) if yf_by_year else None
        best = None
        best_score = None

        for idx, tag in enumerate(candidate_tags):
            if tag not in us_gaap:
                continue
            units = (us_gaap[tag].get("units") or {}).get("USD") or []
            annual_by_end = {}
            for item in units:
                if item.get("form") not in ("10-K", "10-K/A"):
                    continue
                s_str, e_str = item.get("start"), item.get("end")
                val = item.get("val")
                if not s_str or not e_str or val is None:
                    continue
                try:
                    d_start = datetime.date.fromisoformat(s_str)
                    d_end = datetime.date.fromisoformat(e_str)
                    f_val = float(val)
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(f_val):
                    continue
                days = (d_end - d_start).days
                if not (340 <= days <= 385):
                    continue
                filed = str(item.get("filed", ""))
                if e_str not in annual_by_end or filed >= annual_by_end[e_str][0]:
                    annual_by_end[e_str] = (filed, f_val)

            if not annual_by_end:
                continue
            ordered = sorted(annual_by_end.items(), reverse=True)
            latest_date = ordered[0][0]
            try:
                latest_sec_fy = datetime.date.fromisoformat(latest_date).year
            except ValueError:
                continue

            has_latest = (latest_yf_fy is None) or (latest_sec_fy >= latest_yf_fy)
            has_full_window = len(ordered) >= max_years
            priority = len(candidate_tags) - idx

            # Prioritize: (1) covers latest FY, (2) has full 6-year window,
            # (3) GAAP tag priority (broader total revenue before narrower contract-only revenue),
            # (4) latest fiscal period date, (5) series length.
            score = (
                int(has_latest),
                int(has_full_window),
                priority,
                latest_date,
                len(ordered),
            )
            if best_score is None or score > best_score:
                best_score = score
                best = {
                    "cik": cik,
                    "tag": f"us-gaap:{tag}",
                    "annual": [(d, v) for d, (_, v) in ordered[:max_years + 2]],
                    "latest_fy": latest_sec_fy,
                    "has_latest": has_latest,
                }

        return best
    except Exception:
        return None


def _compute_consecutive_yoy(ordered_annual: list, max_rates: int) -> tuple:
    """Compute strict consecutive 1-year forward YoY rates (newer / older - 1) without bridging."""
    rates = []
    rate_periods = []
    skipped_periods = []
    for i in range(1, len(ordered_annual)):
        p_new, v_new, _ = ordered_annual[i - 1]
        p_old, v_old, _ = ordered_annual[i]
        try:
            gap_days = (datetime.date.fromisoformat(p_new) - datetime.date.fromisoformat(p_old)).days
        except ValueError:
            gap_days = 365
        if not (330 <= gap_days <= 400):
            skipped_periods.append(f"{p_old}->{p_new} (non-consecutive {gap_days}d gap)")
            continue
        if v_old <= 0 or v_new <= 0:
            reason = "prior <= 0" if v_old <= 0 else "current <= 0"
            skipped_periods.append(f"{p_old}->{p_new} ({reason})")
            continue
        r = v_new / v_old - 1.0
        if math.isfinite(r):
            rates.append(float(r))
            rate_periods.append(f"{p_old}->{p_new}")
    return rates[:max_rates], rate_periods[:max_rates], skipped_periods


def _trailing_growth_trimmed_avg(inc, ticker_symbol: str = "",
                                 max_rates: int = HISTORICAL_GROWTH_TARGET_N,
                                 sec_fetcher: Optional[Callable] = None):
    """Company-specific historical growth derivation using strictly one consistent source.

    Strict single-source policy (zero cross-provider splicing):
      1) Prefer a single consistent 6-year audited SEC EDGAR 10-K XBRL series when SEC EDGAR
         covers the latest fiscal year.
      2) Otherwise fall back to a strictly single-source yfinance series (never splice SEC
         EDGAR years onto yfinance).
    """
    if inc is None or inc.empty:
        return None
    if sec_fetcher is None:
        sec_fetcher = _fetch_sec_edgar_annual_series

    target_years = max_rates + 1
    candidates = (
        ("Total Revenue", "revenue"),
        ("Operating Revenue", "revenue"),
        ("Net Income", "earnings"),
    )
    for row_name, series_name in candidates:
        if row_name not in inc.index:
            continue

        yf_by_year = {}
        for col in list(inc.columns):
            v = _finite_float_or_none(inc.loc[row_name, col])
            if v is None:
                continue
            p_iso = str(col)[:10]
            try:
                fy = datetime.date.fromisoformat(p_iso).year
            except ValueError:
                continue
            if fy not in yf_by_year:
                yf_by_year[fy] = (p_iso, v, "yfinance")

        if not yf_by_year:
            continue

        latest_yf_fy = max(yf_by_year.keys())
        sec_data = sec_fetcher(
            ticker_symbol, series_name, max_years=target_years, yf_by_year=yf_by_year
        ) if ticker_symbol else None

        by_year = {}
        data_sources = []
        sec_cik = None
        sec_tag = None
        statement_line_used = row_name
        consistency_meta = {
            "mode": "single_source_yfinance",
            "consistent": True,
            "note": "Single-source Yahoo Finance annual series (zero cross-source splicing)",
        }

        # Evaluate whether SEC EDGAR provides a complete, up-to-date single-source series
        sec_by_year = {}
        if sec_data and sec_data.get("annual"):
            for p_iso, v in sec_data["annual"]:
                try:
                    fy = datetime.date.fromisoformat(p_iso).year
                except ValueError:
                    continue
                if fy not in sec_by_year and _is_finite_number(v):
                    sec_by_year[fy] = (p_iso, float(v), "sec_edgar_10k")

        sec_covers_latest = bool(sec_by_year) and (max(sec_by_year.keys()) >= latest_yf_fy)

        if sec_covers_latest and len(sec_by_year) >= max(3, len(yf_by_year)):
            # Preferred path: 100% single-source audited SEC EDGAR 10-K series (zero splicing)
            by_year = sec_by_year
            data_sources = ["sec_edgar_10k_xbrl"]
            sec_cik = sec_data.get("cik")
            sec_tag = sec_data.get("tag")
            statement_line_used = sec_tag or row_name
            consistency_meta = {
                "mode": "single_source_sec_edgar",
                "consistent": True,
                "note": f"All {min(len(sec_by_year), target_years)} fiscal years sourced consistently from SEC EDGAR 10-K ({sec_tag})",
            }
        else:
            # Strict single-source fallback: keep yfinance only (never splice SEC EDGAR onto yfinance)
            by_year = dict(yf_by_year)
            data_sources = ["yfinance_financials"]
            if sec_by_year:
                consistency_meta = {
                    "mode": "single_source_yfinance",
                    "consistent": True,
                    "note": (
                        f"SEC EDGAR ({sec_data.get('tag')}) did not cover latest FY {latest_yf_fy}; "
                        "kept strictly single-source yfinance without cross-source splicing."
                    ),
                }

        ordered_annual = [by_year[fy] for fy in sorted(by_year.keys(), reverse=True)][:target_years]
        if len(ordered_annual) < 3:
            continue

        rates, rate_periods, skipped_periods = _compute_consecutive_yoy(ordered_annual, max_rates)
        trimmed = compute_trimmed_growth_scenarios(rates)
        if trimmed is None:
            continue
        return {
            "series": series_name,
            "statement_line": statement_line_used,
            "method": "trimmed_average",
            "expected_n": max_rates,
            "data_sources": data_sources,
            "sec_edgar_cik": sec_cik,
            "sec_edgar_tag": sec_tag,
            "series_consistency": consistency_meta,
            "annual_values_m": [
                {"period": p, "value_m": round(v / 1e6, 2), "source": src}
                for p, v, src in ordered_annual
            ],
            "skipped_periods": skipped_periods,
            "rates_chronological": rates,
            "rate_periods": rate_periods,
            **trimmed,
        }
    return None


def _growth_advisory_flags(bear_g: float, base_g: float, bull_g: float) -> list:
    flags = []
    if base_g < SUGGESTED_GROWTH_BASE_MIN:
        flags.append(f"Base growth {base_g*100:.2f}% is below the suggested {SUGGESTED_GROWTH_BASE_MIN*100:.0f}% floor — declining historical average; check negative-equity risk")
    elif base_g > SUGGESTED_GROWTH_BASE_MAX:
        flags.append(f"Base growth {base_g*100:.2f}% is above the suggested {SUGGESTED_GROWTH_BASE_MAX*100:.0f}% ceiling — aggressive historical average; review sustainability")
    if bear_g < SUGGESTED_GROWTH_BEAR_MIN:
        flags.append(f"Bear growth {bear_g*100:.2f}% is below the suggested {SUGGESTED_GROWTH_BEAR_MIN*100:.0f}% floor — deep-decline tail scenario")
    if bull_g > SUGGESTED_GROWTH_BULL_MAX:
        flags.append(f"Bull growth {bull_g*100:.2f}% is above the suggested {SUGGESTED_GROWTH_BULL_MAX*100:.0f}% ceiling — aggressive tail scenario")
    return flags


def _growth_label(source: str) -> str:
    if not source:
        return "Saved snapshot (source not recorded)"
    return {
        "analyst_earnings_growth_yfinance": "Analyst estimated earnings growth (yfinance, raw/unclamped)",
        "eia_aeo_market_growth_fallback": "US EIA AEO Reference-case electricity-demand anchor (~1.3%, unclamped)",
        "explicit_market_growth_override": "Explicit market-growth override (raw, unclamped)",
        "trailing_revenue_growth_trimmed_avg": "Company historical revenue-growth trimmed average (Bear=bottom 3, Base=all 5, Bull=top 3)",
        "trailing_earnings_growth_trimmed_avg": "Company historical earnings-growth trimmed average (fallback; Bear=bottom 3, Base=all 5, Bull=top 3)",
        "verified_snapshot": "Verified saved snapshot",
    }.get(source, f"Saved/given source ({source})")


def _spread_label(source: str) -> str:
    if not source:
        return "Saved snapshot (source not recorded)"
    return {
        "historical_revenue_growth_sigma": "Historical revenue-growth volatility (5-yr, raw/unclamped)",
        "trailing_revenue_growth_trimmed_avg": "Historical revenue-growth trimmed-average split (Bear=bottom k, Base=all n, Bull=top k)",
        "trailing_earnings_growth_trimmed_avg": "Historical earnings-growth trimmed-average split (fallback; Bear=bottom k, Base=all n, Bull=top k)",
        "explicit_spread_override": "Explicit spread override (raw, unclamped)",
        "eia_aeo_band_default": "US EIA AEO Low/Reference/High band (0.9%–1.6%; default half-width 0.35pp)",
        "verified_snapshot": "Verified saved snapshot",
    }.get(source, f"Saved/given source ({source})")


def build_snapshot_from_raw(ticker_symbol: str, info: dict, cf, bs, inc,
                            tnx_hist=None, tnx_info: Optional[dict] = None,
                            normalize_window: int = 1,
                            market_growth_base: Optional[float] = None,
                            growth_spread: Optional[float] = None,
                            capex_override: Optional[float] = None,
                            capex_scope: str = "",
                            sec_fetcher: Optional[Callable] = None,
                            retrieval_time: str = "") -> dict:
    """Pure extraction and assembly of a raw input snapshot (testable without network calls)."""
    ticker_symbol = ticker_symbol.upper()
    if not retrieval_time:
        retrieval_time = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    fin_ccy, mkt_ccy = validate_usd_currency(info, ticker_symbol)

    if cf is None or cf.empty or bs is None or bs.empty:
        raise ValueError("Required cash-flow or balance-sheet tables are empty.")

    latest_col = cf.columns[0]
    fiscal_period = str(latest_col)[:10]

    # 1. Operating Cash Flow, CapEx & Investing Completeness Check (USD millions)
    ocf_avg, ocf_n = _avg_statement_line(cf, "Operating Cash Flow", normalize_window)
    capex_avg, capex_n = _avg_statement_line(cf, "Capital Expenditure", normalize_window)
    if ocf_avg is None or capex_avg is None:
        raise ValueError("Required cash-flow lines missing from yfinance response.")
    ocf_val = float(ocf_avg) / 1e6
    capex_yf_val = abs(float(capex_avg) / 1e6)

    inv_cf_avg, _ = _avg_statement_line(cf, "Investing Cash Flow", normalize_window)
    if inv_cf_avg is None:
        inv_cf_avg, _ = _avg_statement_line(cf, "Cash Flow From Continuing Investing Activities", normalize_window)
    inv_cf_val = round(inv_cf_avg / 1e6, 2) if inv_cf_avg is not None else None

    net_inv_ps_avg, _ = _avg_statement_line(cf, "Net Investment Purchase And Sale", normalize_window)
    net_inv_ps_val = round(net_inv_ps_avg / 1e6, 2) if net_inv_ps_avg is not None else None

    reinvestment_scope_warning = None
    if capex_override is not None:
        if not _is_finite_number(capex_override) or float(capex_override) <= 0:
            raise ValueError(f"--capex-override must be a finite positive number in USD millions (got {capex_override!r}).")
        capex_val = float(capex_override)
        capex_source = "explicit_reconciled_override"
        capex_scope_str = capex_scope.strip() or "Explicit 10-K reconciled consolidated reinvestment override"
    else:
        capex_val = capex_yf_val
        capex_source = "yfinance_capital_expenditure"
        capex_scope_str = capex_scope.strip() or "Yahoo Finance Capital Expenditure line"
        if ((net_inv_ps_val is not None and net_inv_ps_val < 0 and abs(net_inv_ps_val) >= 0.25 * capex_val)
                or (inv_cf_val is not None and inv_cf_val < 0 and abs(inv_cf_val) >= 1.50 * capex_val)):
            reinvestment_scope_warning = (
                f"Total Investing Cash Flow ({_fmt_usd(inv_cf_val)}M avg; Net Investment Purchase & Sale = "
                f"{_fmt_usd(net_inv_ps_val) + 'M' if net_inv_ps_val is not None else 'N/A'}) materially exceeds "
                f"Yahoo Finance Capital Expenditure ({_fmt_usd(capex_val)}M). Verify 10-K consolidated "
                "reinvestment scope (e.g., separate non-regulated/subsidiary project investments) and pass "
                "--capex-override / --capex-scope if needed."
            )

    levered_fcf = ocf_val - capex_val

    # 2. Balance Sheet Cash & Total Debt (USD millions, NaN-safe)
    bs_col = bs.columns[0]
    cash_val = None
    if "Cash And Cash Equivalents" in bs.index:
        cash_raw = _finite_float_or_none(bs.loc["Cash And Cash Equivalents", bs_col])
        if cash_raw is None:
            raise ValueError("Balance-sheet Cash And Cash Equivalents is NaN/nonfinite; refusing to invent a figure.")
        cash_val = cash_raw / 1e6
    else:
        tc_raw = _finite_float_or_none(info.get("totalCash"))
        if tc_raw is not None:
            cash_val = tc_raw / 1e6
    if cash_val is None:
        raise ValueError("Balance-sheet Cash And Cash Equivalents and info.totalCash are both unavailable; refusing to invent a figure.")

    debt_val = None
    if "Total Debt" in bs.index:
        debt_raw = _finite_float_or_none(bs.loc["Total Debt", bs_col])
        if debt_raw is None:
            raise ValueError("Balance-sheet Total Debt is NaN/nonfinite; refusing to invent a figure.")
        debt_val = debt_raw / 1e6
    else:
        td_raw = _finite_float_or_none(info.get("totalDebt"))
        if td_raw is not None:
            debt_val = td_raw / 1e6
    if debt_val is None or debt_val <= 0:
        raise ValueError("Balance-sheet Total Debt must be finite and > 0; refusing to assume a default cost of debt.")

    # 3. Income Statement Interest & Effective Tax Rate (halt if missing; clamp extreme reported tax rates)
    input_provenance = {}
    inc_col = inc.columns[0] if (inc is not None and not inc.empty) else None
    if inc is None or inc.empty or "Interest Expense" not in inc.index:
        raise ValueError("Income-statement Interest Expense is unavailable; refusing to assume a default cost of debt.")
    interest_raw = _finite_float_or_none(inc.loc["Interest Expense", inc_col])
    if interest_raw is None:
        raise ValueError("Income-statement Interest Expense is NaN/nonfinite; refusing to invent a figure.")
    interest_val = abs(interest_raw) / 1e6
    input_provenance["interest_expense"] = {
        "source": "yfinance_income_statement",
        "assumed": False,
        "note": "Reported Interest Expense from income statement",
    }
    input_provenance["kd_pretax"] = {
        "source": "derived_interest_over_debt",
        "assumed": False,
        "note": "Derived as Interest Expense / Total Debt",
    }

    if inc is None or inc.empty or "Tax Provision" not in inc.index:
        raise ValueError("Income-statement Tax Provision is unavailable; refusing to assume a default effective tax rate.")
    if "Pretax Income" not in inc.index:
        raise ValueError("Income-statement Pretax Income is unavailable; cannot derive effective tax rate and refusing to assume a default.")
    pretax = _finite_float_or_none(inc.loc["Pretax Income", inc_col])
    tax_prov = _finite_float_or_none(inc.loc["Tax Provision", inc_col])
    if tax_prov is None:
        raise ValueError("Income-statement Tax Provision is NaN/nonfinite; refusing to assume a default effective tax rate.")
    if pretax is None or pretax <= 0:
        raise ValueError("Income-statement Pretax Income is missing, nonfinite, or non-positive; cannot derive effective tax rate and refusing to assume a default.")
    raw_tax = tax_prov / pretax
    tax_rate = max(0.10, min(0.30, raw_tax))
    clamped = abs(tax_rate - raw_tax) > 1e-9
    tax_prov_meta = {
        "source": "yfinance_income_statement_clamped" if clamped else "yfinance_income_statement",
        "assumed": False,
        "clamped": clamped,
        "raw_rate": round(raw_tax, 4),
        "note": (
            f"Raw effective tax rate ({raw_tax*100:.2f}%) clamped to [10.00%, 30.00%] band"
            if clamped else "Reported Tax Provision / Pretax Income"
        ),
    }
    input_provenance["effective_tax_rate"] = tax_prov_meta

    # 4. True Unlevered Free Cash Flow (UFCF_0)
    after_tax_interest = interest_val * (1.0 - tax_rate)
    ufcf_val = levered_fcf + after_tax_interest

    # 5. 10-Year US Treasury Yield (^TNX) with explicit fallback labeling
    tnx_curr, tnx_high, tnx_low = 0.0445, 0.0495, 0.0385
    tnx_source = "assumed_fallback_rates"
    tnx_assumed = True
    if tnx_hist is not None and not tnx_hist.empty:
        c_raw = _finite_positive_or_none(tnx_hist["Close"].iloc[-1])
        h_raw = _finite_positive_or_none(tnx_hist["High"].max())
        l_raw = _finite_positive_or_none(tnx_hist["Low"].min())
        if c_raw is not None and h_raw is not None and l_raw is not None:
            tnx_curr, tnx_high, tnx_low = c_raw / 100.0, h_raw / 100.0, l_raw / 100.0
            tnx_source = "yfinance_tnx_history"
            tnx_assumed = False
    if tnx_assumed and tnx_info:
        c_raw = _finite_positive_or_none(tnx_info.get("regularMarketPrice"))
        h_raw = _finite_positive_or_none(tnx_info.get("fiftyTwoWeekHigh"))
        l_raw = _finite_positive_or_none(tnx_info.get("fiftyTwoWeekLow"))
        if c_raw is not None and h_raw is not None and l_raw is not None:
            tnx_curr, tnx_high, tnx_low = c_raw / 100.0, h_raw / 100.0, l_raw / 100.0
            tnx_source = "yfinance_tnx_info"
            tnx_assumed = False
    input_provenance["tnx"] = {
        "source": tnx_source,
        "assumed": tnx_assumed,
        "note": (
            "Live ^TNX unavailable; assumed fallback Treasury yields (4.45% / 4.95% / 3.85%)"
            if tnx_assumed else f"Live 10-Year US Treasury yields from {tnx_source}"
        ),
    }

    # 6. Scenario Growth (consistent single-source SEC EDGAR preferred)
    earnings_g_raw = None
    market_growth_base_raw = None
    if market_growth_base is not None:
        if not _is_finite_number(market_growth_base):
            raise ValueError(f"--market-growth-base must be finite (got {market_growth_base!r}).")
        base_g = float(market_growth_base)
        market_growth_base_raw = base_g
        growth_source = "explicit_market_growth_override"
    else:
        eg = _finite_float_or_none(info.get("earningsGrowth"))
        if eg is not None:
            base_g = eg
            earnings_g_raw = eg
            growth_source = "analyst_earnings_growth_yfinance"
        else:
            base_g = EIA_AEO_GROWTH_REFERENCE
            growth_source = "eia_aeo_market_growth_fallback"

    hist_growth = _trailing_growth_trimmed_avg(inc, ticker_symbol=ticker_symbol, sec_fetcher=sec_fetcher)
    hist_sigma = _historical_growth_sigma(
        inc,
        rates_override=(hist_growth.get("rates_chronological") if hist_growth else None),
    )

    growth_flags = []
    spread = None
    if growth_spread is not None and not _is_finite_number(growth_spread):
        raise ValueError(f"--growth-spread must be finite (got {growth_spread!r}).")

    if market_growth_base is not None or hist_growth is None:
        if hist_growth is None and market_growth_base is None:
            growth_flags.append(
                "Sample-size advisory: fewer than 2 valid historical YoY earnings/revenue "
                f"growth rates available — fell back explicitly to Path B ({growth_source}) without silent clamping"
            )
        if growth_spread is not None:
            spread = float(growth_spread)
            spread_source = "explicit_spread_override"
        elif hist_sigma > 0:
            spread = hist_sigma
            spread_source = "historical_revenue_growth_sigma"
            if spread > SUGGESTED_SPREAD_MAX:
                growth_flags.append(
                    f"Bear/Bull spread {spread*100:.2f}pp exceeds suggested "
                    f"{SUGGESTED_SPREAD_MAX*100:.0f}pp ceiling (historical revenue sigma "
                    "inflated by weather/fuel pass-through noise) — value NOT clamped")
        else:
            spread = EIA_AEO_BAND_HALF_WIDTH
            spread_source = "eia_aeo_band_default"
        bear_g = base_g - spread
        bull_g = base_g + spread
        growth_flags += _growth_advisory_flags(bear_g, base_g, bull_g)
    else:
        bear_g = hist_growth["bear"]
        base_g = hist_growth["base"]
        bull_g = hist_growth["bull"]
        growth_source = f"trailing_{hist_growth['series']}_growth_trimmed_avg"
        spread_source = f"trailing_{hist_growth['series']}_growth_trimmed_avg"
        if growth_spread is not None:
            spread = float(growth_spread)
            spread_source = "explicit_spread_override"
            bear_g = base_g - spread
            bull_g = base_g + spread
        if hist_growth["n"] < HISTORICAL_GROWTH_TARGET_N:
            k = hist_growth["k"]
            n = hist_growth["n"]
            skip_list = hist_growth.get("skipped_periods") or []
            skip_note = f"; skipped: {', '.join(skip_list)}" if skip_list else ""
            growth_flags.append(
                f"Sample-size advisory: only n={n} of {HISTORICAL_GROWTH_TARGET_N} "
                f"valid trailing 5-yr YoY {hist_growth['series']} growth rates available"
                f"{skip_note}; applied trimmed-average split with k={k} "
                f"(Bear=mean of bottom {k}, Base=mean of all {n}, Bull=mean of top {k}) — no silent clamping"
            )
        growth_flags += _growth_advisory_flags(bear_g, base_g, bull_g)

    # 7. Market Data, Beta & Wall Street Analyst Targets (never fabricate missing targets!)
    price_raw = _finite_positive_or_none(info.get("currentPrice"))
    if price_raw is None:
        price_raw = _finite_positive_or_none(info.get("regularMarketPrice"))
    if price_raw is None:
        raise ValueError("Market currentPrice / regularMarketPrice is missing or nonfinite; refusing to invent a price.")
    curr_price = float(price_raw)

    shares_raw = _finite_positive_or_none(info.get("sharesOutstanding"))
    if shares_raw is None:
        raise ValueError("Market sharesOutstanding is missing or nonfinite; refusing to invent share count.")
    shares_m = float(shares_raw) / 1e6

    mcap_raw = _finite_positive_or_none(info.get("marketCap"))
    mcap_m = (float(mcap_raw) / 1e6) if mcap_raw is not None else (curr_price * shares_m)

    beta_raw = _finite_float_or_none(info.get("beta"))
    if beta_raw is None:
        raise ValueError("Market beta is missing or nonfinite from Yahoo Finance; refusing to assume a default beta.")
    beta_val = round(beta_raw, 3)
    input_provenance["beta"] = {
        "source": "yfinance_info",
        "assumed": False,
        "note": "5-year monthly beta from Yahoo Finance",
    }

    input_provenance["erp_damodaran"] = {
        "source": "assumed_nyu_stern_benchmark",
        "assumed": True,
        "note": "Fixed 4.50% NYU Stern (Damodaran) US Implied ERP benchmark assumption",
    }
    input_provenance["terminal_growth"] = {
        "source": "assumed_macro_benchmarks",
        "assumed": True,
        "note": "Assumed Bear 1.50% (EIA load) / Base 2.00% (Fed target) / Bull 2.50% (long-run GDP)",
    }
    input_provenance["debt_spread_adjustments"] = {
        "source": "assumed_scenario_spreads",
        "assumed": True,
        "note": "Assumed Bear +50 bps / Base +0 bps / Bull -25 bps on after-tax cost of debt",
    }

    t_low = _finite_positive_or_none(info.get("targetLowPrice"))
    t_mean = _finite_positive_or_none(info.get("targetMeanPrice"))
    t_high = _finite_positive_or_none(info.get("targetHighPrice"))
    n_present = sum(1 for v in (t_low, t_mean, t_high) if v is not None)
    analyst_targets_status = "available" if n_present == 3 else ("partial" if n_present > 0 else "unavailable")
    opinions_raw = _finite_positive_or_none(info.get("numberOfAnalystOpinions"))

    return {
        "ticker": ticker_symbol,
        "company_name": info.get("longName", ticker_symbol),
        "source_mode": "live_yfinance_statements_and_TNX",
        "retrieval_timestamp": retrieval_time,
        "fiscal_period": fiscal_period,
        "financial_currency": fin_ccy,
        "market_currency": mkt_ccy,
        "currency": "USD (in millions, except per-share data)",
        "normalization_years": normalize_window,
        "statement_basis": f"{ocf_n}/{capex_n} years averaged" if normalize_window > 1 else "latest fiscal year",
        "capex_source": capex_source,
        "capex_scope": capex_scope_str,
        "capex_yfinance_reported": round(capex_yf_val, 2),
        "investing_cash_flow_avg": inv_cf_val,
        "net_investment_purchase_and_sale_avg": net_inv_ps_val,
        "reinvestment_scope_warning": reinvestment_scope_warning,
        "growth_source": growth_source,
        "spread_source": spread_source,
        "historical_growth_sigma": round(hist_sigma, 4),
        "historical_growth_series": hist_growth,
        "growth_flags": growth_flags,
        "earnings_g_raw": earnings_g_raw,
        "market_growth_base_raw": market_growth_base_raw,
        "eia_band_low": EIA_AEO_GROWTH_LOW,
        "eia_band_high": EIA_AEO_GROWTH_HIGH,
        "growth_spread_applied": round(spread, 4) if spread is not None else None,
        "operating_cash_flow": ocf_val,
        "capex": capex_val,
        "levered_fcf_0": levered_fcf,
        "interest_expense": interest_val,
        "effective_tax_rate": tax_rate,
        "after_tax_interest_addback": after_tax_interest,
        "ufcf_0": ufcf_val,
        "cash": round(cash_val, 2),
        "total_debt": round(debt_val, 2),
        "market_cap": round(mcap_m, 2),
        "shares_outstanding": round(shares_m, 2),
        "beta": beta_val,
        "current_price": round(curr_price, 2),
        "bank_target_low": round(t_low, 2) if t_low is not None else None,
        "bank_target_mean": round(t_mean, 2) if t_mean is not None else None,
        "bank_target_high": round(t_high, 2) if t_high is not None else None,
        "analyst_targets_status": analyst_targets_status,
        "analyst_opinion_count": int(opinions_raw) if opinions_raw is not None else None,
        "tnx_current": round(tnx_curr, 4),
        "tnx_52w_high": round(tnx_high, 4),
        "tnx_52w_low": round(tnx_low, 4),
        "erp_damodaran": 0.0450,
        "input_provenance": input_provenance,
        "growth_5yr_bear": round(bear_g, 4),
        "growth_5yr_base": round(base_g, 4),
        "growth_5yr_bull": round(bull_g, 4),
    }


def extract_live_or_fallback(ticker_symbol: str, force_offline: bool = False,
                             normalize_window: int = 1,
                             market_growth_base: Optional[float] = None,
                             growth_spread: Optional[float] = None,
                             offline_snapshot_path: str = "",
                             capex_override: Optional[float] = None,
                             capex_scope: str = "") -> dict:
    """Attempts live extraction from yfinance statements, SEC EDGAR 10-K XBRL, and ^TNX;
    falls back cleanly to a saved snapshot file if forced offline or on transient network errors."""
    ticker_symbol = ticker_symbol.upper()
    retrieval_time = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    if not force_offline:
        try:
            import yfinance as yf
            tk = yf.Ticker(ticker_symbol)
            info = tk.info or {}
            cf = tk.cashflow
            bs = tk.balance_sheet
            inc = tk.financials

            tnx_hist = None
            tnx_info = None
            try:
                tnx_hist = yf.Ticker("^TNX").history(period="1y")
            except Exception:
                tnx_hist = None
            if tnx_hist is None or tnx_hist.empty:
                try:
                    tnx_info = yf.Ticker("^TNX").info or {}
                except Exception:
                    tnx_info = None

            return build_snapshot_from_raw(
                ticker_symbol, info, cf, bs, inc,
                tnx_hist=tnx_hist, tnx_info=tnx_info,
                normalize_window=normalize_window,
                market_growth_base=market_growth_base,
                growth_spread=growth_spread,
                capex_override=capex_override,
                capex_scope=capex_scope,
                retrieval_time=retrieval_time,
            )
        except ValueError:
            # Hard validation errors (e.g., non-USD currency, invalid CLI override,
            # missing/NaN required price/shares) must halt loudly rather than silently
            # falling back to an offline snapshot.
            raise
        except Exception as exc:
            print(f"[INFO] Live yfinance extraction fell back to verified snapshot ({exc}).")

    if not offline_snapshot_path:
        # Resolve relative to this skill's directory (works both standalone and in-repo).
        skill_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        offline_snapshot_path = os.path.join(skill_root, "data", f"{ticker_symbol.lower()}_snapshot.json")
    if not os.path.exists(offline_snapshot_path):
        raise ValueError(
            f"Ticker {ticker_symbol}: offline snapshot file not found at {offline_snapshot_path}. "
            "Run a live fetch first or pass --offline-snapshot <path> (no company data is embedded in this script)."
        )
    with open(offline_snapshot_path, encoding="utf-8") as f:
        snap = json.load(f, parse_constant=_reject_nonfinite_constant)

    # Validate currency if recorded in snapshot (including legacy currency string)
    fin_ccy = snap.get("financial_currency")
    mkt_ccy = snap.get("market_currency")
    if fin_ccy is not None or mkt_ccy is not None:
        if str(fin_ccy or "").strip().upper() != "USD" or str(mkt_ccy or "").strip().upper() != "USD":
            raise ValueError(
                f"Offline snapshot has unsupported currency (financial_currency={fin_ccy!r}, "
                f"market_currency={mkt_ccy!r}); USD required."
            )
    else:
        legacy_ccy = str(snap.get("currency") or "").strip().upper()
        if legacy_ccy and "USD" not in legacy_ccy:
            raise ValueError(f"Offline snapshot has unsupported legacy currency ({snap.get('currency')!r}); USD required.")

    # Optional CapEx override in offline mode (recomputes Levered FCF & UFCF_0 cleanly)
    if capex_override is not None:
        if not _is_finite_number(capex_override) or float(capex_override) <= 0:
            raise ValueError(f"--capex-override must be a finite positive number in USD millions (got {capex_override!r}).")
        snap.setdefault("capex_yfinance_reported", snap.get("capex"))
        snap["capex"] = float(capex_override)
        snap["capex_source"] = "explicit_reconciled_override"
        snap["capex_scope"] = capex_scope.strip() or "Explicit 10-K reconciled consolidated reinvestment override"
        snap["reinvestment_scope_warning"] = None
        ocf = float(snap["operating_cash_flow"])
        interest = float(snap["interest_expense"])
        tax_rate = float(snap["effective_tax_rate"])
        snap["levered_fcf_0"] = ocf - float(capex_override)
        snap["after_tax_interest_addback"] = interest * (1.0 - tax_rate)
        snap["ufcf_0"] = snap["levered_fcf_0"] + snap["after_tax_interest_addback"]

    snap.setdefault("statement_basis", "saved run snapshot")
    snap.setdefault("growth_source", "verified_snapshot")
    snap.setdefault("spread_source", "verified_snapshot")
    snap.setdefault("historical_growth_sigma", None)
    snap.setdefault("growth_flags", _growth_advisory_flags(
        float(snap.get("growth_5yr_bear", 0.010)),
        float(snap.get("growth_5yr_base", 0.020)),
        float(snap.get("growth_5yr_bull", 0.030))))
    snap["source_mode"] = "verified_run_snapshot (offline file)"
    snap["offline_loaded_at"] = retrieval_time
    snap.setdefault("normalization_years", normalize_window)

    if market_growth_base is not None or growth_spread is not None:
        if market_growth_base is not None and not _is_finite_number(market_growth_base):
            raise ValueError(f"--market-growth-base must be finite (got {market_growth_base!r}).")
        if growth_spread is not None and not _is_finite_number(growth_spread):
            raise ValueError(f"--growth-spread must be finite (got {growth_spread!r}).")
        if growth_spread is not None:
            spread_override = float(growth_spread)
            spread_src = "explicit_spread_override"
        else:
            hist_sigma_saved = float(snap.get("historical_growth_sigma", 0.0) or 0.0)
            if hist_sigma_saved > 0 and snap.get("spread_source") != "verified_snapshot":
                spread_override = hist_sigma_saved
                spread_src = "historical_revenue_growth_sigma"
            else:
                spread_override = EIA_AEO_BAND_HALF_WIDTH
                spread_src = "eia_aeo_band_default"

        if market_growth_base is not None:
            base_g_override = float(market_growth_base)
            snap["growth_source"] = "explicit_market_growth_override"
            snap["market_growth_base_raw"] = round(base_g_override, 4)
        else:
            base_g_override = float(snap.get("growth_5yr_base", 0.020))
            snap.pop("market_growth_base_raw", None)

        snap["growth_5yr_base"] = round(base_g_override, 4)
        snap["growth_5yr_bear"] = round(base_g_override - spread_override, 4)
        snap["growth_5yr_bull"] = round(base_g_override + spread_override, 4)
        snap["spread_source"] = spread_src
        snap["growth_spread_applied"] = round(spread_override, 4)
        snap["eia_band_low"] = EIA_AEO_GROWTH_LOW
        snap["eia_band_high"] = EIA_AEO_GROWTH_HIGH
        flags = _growth_advisory_flags(
            float(snap.get("growth_5yr_bear")),
            float(snap.get("growth_5yr_base")),
            float(snap.get("growth_5yr_bull")))
        if spread_src == "historical_revenue_growth_sigma" and spread_override > SUGGESTED_SPREAD_MAX:
            flags.append(
                f"Bear/Bull spread {spread_override*100:.2f}pp exceeds suggested "
                f"{SUGGESTED_SPREAD_MAX*100:.0f}pp ceiling (historical revenue sigma "
                "inflated by weather/fuel pass-through noise) — value NOT clamped")
        snap["growth_flags"] = flags
    return snap


def compute_wacc_and_ufcf_dcf(snap: dict) -> dict:
    """Computes bottom-up WACC and 5-year Unlevered DCF (UFCF) across Bear, Base, and Bull scenarios."""
    required_fields = [
        "operating_cash_flow", "capex", "interest_expense", "effective_tax_rate",
        "ufcf_0", "cash", "total_debt", "market_cap", "shares_outstanding",
        "current_price", "beta", "erp_damodaran",
        "tnx_current", "tnx_52w_high", "tnx_52w_low",
        "growth_5yr_bear", "growth_5yr_base", "growth_5yr_bull",
    ]
    for f_name in required_fields:
        if not _is_finite_number(snap.get(f_name)):
            raise ValueError(f"Validation Error: input '{f_name}' is missing or nonfinite ({snap.get(f_name)!r}).")

    for b_key in ("bank_target_low", "bank_target_mean", "bank_target_high"):
        bv = snap.get(b_key)
        if bv is not None and (not _is_finite_number(bv) or float(bv) <= 0):
            raise ValueError(f"Validation Error: analyst target '{b_key}' must be null or a finite positive number (got {bv!r}).")

    fin_ccy = snap.get("financial_currency")
    mkt_ccy = snap.get("market_currency")
    if fin_ccy is not None or mkt_ccy is not None:
        if str(fin_ccy or "").strip().upper() != "USD" or str(mkt_ccy or "").strip().upper() != "USD":
            raise ValueError(
                f"Validation Error: unsupported currency (financial_currency={fin_ccy!r}, market_currency={mkt_ccy!r}); USD required."
            )
    else:
        legacy_ccy = str(snap.get("currency") or "").strip().upper()
        if legacy_ccy and "USD" not in legacy_ccy:
            raise ValueError(f"Validation Error: unsupported legacy currency ({snap.get('currency')!r}); USD required.")

    if snap["ufcf_0"] <= 0:
        scope_note = f" ({snap['capex_scope']})" if snap.get("capex_scope") else ""
        raise ValueError(
            f"Validation Error: ufcf_0 ({_fmt_usd(float(snap['ufcf_0']))}M) must be > 0 "
            f"[OCF {_fmt_usd(float(snap['operating_cash_flow']))}M - CapEx {_fmt_usd(float(snap['capex']))}M"
            f"{scope_note} + After-Tax Interest {_fmt_usd(float(snap.get('after_tax_interest_addback', 0.0)))}M]. "
            "Single-stage positive-UFCF Unlevered DCF is not applicable when baseline UFCF_0 <= 0."
        )
    if snap["shares_outstanding"] <= 0 or snap["current_price"] <= 0:
        raise ValueError("Validation Error: shares_outstanding and current_price must be > 0.")
    if snap["market_cap"] <= 0 or snap["total_debt"] <= 0 or snap["cash"] < 0 or snap["capex"] < 0 or snap["interest_expense"] < 0:
        raise ValueError("Validation Error: market_cap and total_debt must be > 0, and cash/capex/interest_expense must be >= 0.")
    if not (0.0 <= snap["effective_tax_rate"] <= 1.0):
        raise ValueError("Validation Error: effective_tax_rate must lie in [0, 1].")

    e_val = float(snap["market_cap"])
    d_val = float(snap["total_debt"])
    total_cap = e_val + d_val
    w_e = e_val / total_cap
    w_d = d_val / total_cap

    kd_pretax = float(snap["interest_expense"]) / d_val
    kd_after_tax_base = kd_pretax * (1.0 - float(snap["effective_tax_rate"]))

    scenario_specs = [
        ("Bear", float(snap["tnx_52w_high"]), kd_after_tax_base + 0.0050, float(snap["growth_5yr_bear"]), 0.0150, snap.get("bank_target_low"), "Bank Low"),
        ("Base", float(snap["tnx_current"]),  kd_after_tax_base,          float(snap["growth_5yr_base"]), 0.0200, snap.get("bank_target_mean"), "Bank Mean"),
        ("Bull", float(snap["tnx_52w_low"]),  kd_after_tax_base - 0.0025, float(snap["growth_5yr_bull"]), 0.0250, snap.get("bank_target_high"), "Bank High"),
    ]

    results = {}
    for name, rf, kd_at, g_5yr, g_term, bank_target, bank_label in scenario_specs:
        ke = rf + float(snap["beta"]) * float(snap["erp_damodaran"])
        wacc = (w_e * ke) + (w_d * kd_at)

        if wacc <= g_term:
            raise ValueError(f"Financial Constraint Violation in {name}: WACC ({wacc:.4f}) <= g_term ({g_term:.4f}).")

        ufcfs = [float(snap["ufcf_0"]) * ((1.0 + g_5yr) ** t) for t in range(1, 6)]
        pv_ufcfs = [ufcfs[t - 1] / ((1.0 + wacc) ** t) for t in range(1, 6)]
        sum_pv_ufcf = sum(pv_ufcfs)

        tv_5 = (ufcfs[-1] * (1.0 + g_term)) / (wacc - g_term)
        pv_tv = tv_5 / ((1.0 + wacc) ** 5)

        ev = sum_pv_ufcf + pv_tv
        implied_equity = ev + float(snap["cash"]) - d_val
        is_nm = implied_equity <= 0
        raw_intrinsic_price = implied_equity / float(snap["shares_outstanding"])
        price_status = "N/M" if is_nm else "OK"

        bt_val = float(bank_target) if bank_target is not None else None
        if is_nm:
            reported_price = "N/M"
            upside_vs_market_pct = None
            gap_vs_bank_pct = None
            verdict = "N/M (EV < Debt)" if ev < d_val else "N/M (EV + Cash <= Debt)"
        else:
            reported_price = raw_intrinsic_price
            upside_vs_market_pct = ((raw_intrinsic_price / float(snap["current_price"])) - 1.0) * 100.0
            gap_vs_bank_pct = (((raw_intrinsic_price / bt_val) - 1.0) * 100.0) if bt_val is not None else None
            verdict = "Undervalued" if raw_intrinsic_price >= float(snap["current_price"]) else "Overvalued"

        results[name] = {
            "rf": rf,
            "ke": ke,
            "kd_after_tax": kd_at,
            "wacc": wacc,
            "g_5yr": g_5yr,
            "g_term": g_term,
            "ufcf_year1": ufcfs[0],
            "ufcf_year5": ufcfs[-1],
            "pv_ufcf_sum": sum_pv_ufcf,
            "tv_5": tv_5,
            "pv_tv": pv_tv,
            "enterprise_value": ev,
            "equity_value": implied_equity,
            "implied_equity": implied_equity,
            "equity_negative": is_nm,
            "is_nm": is_nm,
            "price_status": price_status,
            "raw_intrinsic_price": raw_intrinsic_price,
            "intrinsic_price": reported_price,
            "reported_price": reported_price,
            "bank_target": bt_val,
            "bank_label": bank_label,
            "upside_vs_market_pct": upside_vs_market_pct,
            "gap_vs_bank_pct": gap_vs_bank_pct,
            "verdict": verdict,
        }

    return {"weights": {"w_e": w_e, "w_d": w_d, "kd_pretax": kd_pretax}, "scenarios": results}


def build_sensitivity_table(snap: dict, calc: dict, wacc_grid_pp=None, g_term_grid=None) -> dict:
    """Builds a WACC x terminal-growth sensitivity grid of intrinsic share price."""
    base = calc["scenarios"]["Base"]
    wacc_base = base["wacc"]
    g_5yr = base["g_5yr"]
    ufcf_0 = float(snap["ufcf_0"])
    cash = float(snap["cash"])
    debt = float(snap["total_debt"])
    shares = float(snap["shares_outstanding"])

    if wacc_grid_pp is None:
        wacc_grid_pp = [-1.00, -0.50, 0.00, +0.50, +1.00]
    if g_term_grid is None:
        g_term_grid = [0.010, 0.015, 0.020, 0.025, 0.030]

    rows_wacc = [wacc_base + pp / 100.0 for pp in wacc_grid_pp]
    cols_g = list(g_term_grid)

    matrix = []
    for wacc in rows_wacc:
        row = []
        for g_term in cols_g:
            if wacc <= g_term:
                row.append(None)
                continue
            ufcfs = [ufcf_0 * ((1.0 + g_5yr) ** t) for t in range(1, 6)]
            pv_ufcfs = [ufcfs[t - 1] / ((1.0 + wacc) ** t) for t in range(1, 6)]
            sum_pv_ufcf = sum(pv_ufcfs)
            tv_5 = (ufcfs[-1] * (1.0 + g_term)) / (wacc - g_term)
            pv_tv = tv_5 / ((1.0 + wacc) ** 5)
            ev = sum_pv_ufcf + pv_tv
            equity_val = ev + cash - debt
            if equity_val <= 0:
                row.append("N/M")
            else:
                row.append(round(equity_val / shares, 2))
        matrix.append(row)

    return {
        "wacc_labels_pp": wacc_grid_pp,
        "g_term_labels": g_term_grid,
        "base_wacc": round(wacc_base, 4),
        "base_g_5yr": round(g_5yr, 4),
        "base_wacc_idx": wacc_grid_pp.index(0.0) if 0.0 in wacc_grid_pp else 2,
        "base_g_term_idx": g_term_grid.index(0.020) if 0.020 in g_term_grid else 2,
        "current_price": float(snap["current_price"]),
        "matrix": matrix,
    }


def _verifier_cli_hint() -> str:
    """Return a clean path hint for the verifier script relative to CWD when inside it."""
    verifier_abs = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dcf_verification_script.py")
    try:
        rel = os.path.relpath(verifier_abs, os.getcwd())
        if not rel.startswith(".."):
            return rel
    except ValueError:
        pass
    return verifier_abs


def _verification_outcome_label(verification: dict) -> str:
    outcome = str(verification.get("outcome") or "").strip()
    if outcome:
        return outcome
    return "PASS" if verification.get("exit_code", 1) == 0 else "FAIL"


def _growth_provenance_status_label(gp: dict) -> str:
    st = str(gp.get("status") or "").strip().upper()
    if st in ("PASS", "UNVERIFIED", "FAIL"):
        return st
    return "PASS" if gp.get("pass") else "FAIL"


def _verification_md_lines(verification: dict, snapshot_path: str) -> list:
    outcome_lbl = _verification_outcome_label(verification)
    summary = verification.get("summary", "")
    lines = [f"- **Verification outcome ({outcome_lbl}):** `{summary}`"]
    checks = verification.get("checks") or []
    if checks:
        lines.append("- **Independent arithmetic check** (workflow-computed vs verifier recomputed from the raw snapshot):")
        lines.append("| Metric | Workflow (Reported) | Verifier (Recomputed) | Diff | Match |")
        lines.append("| :--- | :---: | :---: | :---: | :---: |")
        for c in checks:
            mark = "✅" if c.get("pass") else "❌"
            lines.append(
                f"| **{c['metric']}** | {c['reported_str']} | {c['recomputed_str']} | {c['diff_str']} | {mark} |"
            )
    gp = verification.get("growth_provenance")
    if gp:
        gp_status = _growth_provenance_status_label(gp)
        lines.append(
            f"- **Growth Provenance Check ({gp_status}):** source = `{gp.get('source')}` | "
            f"spread source = `{gp.get('spread_source')}`"
        )
        for gl in gp.get("lines") or []:
            lines.append("  " + gl)
    warns = verification.get("warnings") or []
    if warns:
        lines.append(f"- **Data-quality warnings ({len(warns)}, non-fatal):**")
        for w in warns:
            lines.append(f"  - ⚠️ {w}")
    lines.append(
        f"- Re-run it manually with `python3 {_verifier_cli_hint()} --snapshot {snapshot_path}` "
        "to independently verify UFCF_0, bottom-up WACC, scenario intermediates, sensitivity grid, and growth provenance."
    )
    return lines


def _verification_html(verification: dict, snapshot_path: str) -> str:
    outcome_lbl = html.escape(_verification_outcome_label(verification))
    summary = html.escape(str(verification.get("summary", "")))
    parts = [f"<p><strong>Verification outcome ({outcome_lbl}):</strong> <code>{summary}</code></p>"]
    checks = verification.get("checks") or []
    if checks:
        rows = []
        for c in checks:
            mark = "✅" if c.get("pass") else "❌"
            rows.append(
                f"<tr><td><strong>{html.escape(c['metric'])}</strong></td>"
                f"<td><code>{html.escape(c['reported_str'])}</code></td>"
                f"<td><code>{html.escape(c['recomputed_str'])}</code></td>"
                f"<td><code>{html.escape(c['diff_str'])}</code></td>"
                f"<td>{mark}</td></tr>"
            )
        parts.append(
            "<p><strong>Independent arithmetic check</strong> (workflow-computed vs verifier recomputed "
            "from the raw snapshot):</p>"
            "<table><thead><tr><th>Metric</th><th>Workflow (Reported)</th><th>Verifier (Recomputed)</th>"
            "<th>Diff</th><th>Match</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table>"
        )
    gp = verification.get("growth_provenance")
    if gp:
        gp_status = html.escape(_growth_provenance_status_label(gp))
        parts.append(
            f"<p><strong>Growth Provenance Check ({gp_status}):</strong> source = "
            f"<code>{html.escape(str(gp.get('source')))}</code> | spread source = "
            f"<code>{html.escape(str(gp.get('spread_source')))}</code></p><ul>"
            + "".join(f"<li><code>{html.escape(gl)}</code></li>" for gl in (gp.get("lines") or [])) + "</ul>"
        )
    warns = verification.get("warnings") or []
    if warns:
        parts.append(
            f"<p><strong>Data-quality warnings ({len(warns)}, non-fatal):</strong></p><ul>"
            + "".join(f"<li class='warn'>⚠️ {html.escape(w)}</li>" for w in warns) + "</ul>"
        )
    parts.append(
        f"<p>Re-run it manually with <code>python3 {html.escape(_verifier_cli_hint())} "
        f"--snapshot {html.escape(snapshot_path)}</code> to independently verify UFCF_0, bottom-up WACC, "
        "scenario intermediates, sensitivity grid, and growth provenance.</p>"
    )
    return "".join(parts)


def _fmt_usd(v: float) -> str:
    return f"-${abs(v):,.2f}" if v < 0 else f"${v:,.2f}"


def _scenario_is_nm(r: dict) -> bool:
    return bool(
        r.get("is_nm")
        or r.get("equity_negative")
        or r.get("price_status") == "N/M"
        or r.get("reported_price") == "N/M"
        or r.get("intrinsic_price") == "N/M"
    )


def _nm_scenario_label(r: dict, total_debt: float) -> str:
    return "N/M (EV < Debt)" if float(r["enterprise_value"]) < float(total_debt) else "N/M (EV + Cash <= Debt)"


def _nm_advisory_details(snap: dict, sc: dict) -> Optional[dict]:
    nm_scenarios = [n for n in ["Bear", "Base", "Bull"] if _scenario_is_nm(sc[n])]
    if not nm_scenarios:
        return None
    cash = float(snap["cash"])
    debt = float(snap["total_debt"])
    ocf = float(snap["operating_cash_flow"])
    capex = float(snap["capex"])
    lfcf = float(snap["levered_fcf_0"])
    ufcf_0 = float(snap["ufcf_0"])
    bridges = []
    for n in nm_scenarios:
        r = sc[n]
        ev = float(r["enterprise_value"])
        eq = float(r.get("implied_equity", r["equity_value"]))
        bridges.append(
            f"{n}: EV {_fmt_usd(ev)}M + Cash {_fmt_usd(cash)}M − Total Debt {_fmt_usd(debt)}M "
            f"= Implied Equity {_fmt_usd(eq)}M (<= 0)"
        )
    capex_elevated = capex > ocf
    if capex_elevated:
        capex_note = (
            f"Elevated CapEx (CapEx {_fmt_usd(capex)}M > OCF {_fmt_usd(ocf)}M; "
            f"Levered FCF = {_fmt_usd(lfcf)}M) is depressing baseline UFCF_0 ({_fmt_usd(ufcf_0)}M) "
            "and Year 5 Terminal Value."
        )
    else:
        capex_note = (
            f"Under the affected scenario's WACC and growth assumptions, implied Enterprise Value plus "
            f"Cash ({_fmt_usd(cash)}M) does not cover Total Debt ({_fmt_usd(debt)}M)."
        )
    policy_note = (
        "Intrinsic Share Price, Implied Upside/Downside, and Gap vs. Bank are reported as N/M "
        "(rather than clamping equity to $0.00 or publishing a negative share price); exact raw EV "
        "and Implied Equity figures are preserved in the JSON snapshot. Re-run with "
        "--normalize-window 3 to smooth multi-year CapEx, or review growth and cost-of-debt assumptions."
    )
    return {
        "scenarios": nm_scenarios,
        "bridges": bridges,
        "capex_elevated": capex_elevated,
        "capex_note": capex_note,
        "policy_note": policy_note,
    }


def _hist_growth_provenance_text(snap: dict) -> str:
    hist = snap.get("historical_growth_series")
    if hist and hist.get("rates_sorted"):
        sorted_str = ", ".join(f"{float(r)*100:.2f}%" for r in hist["rates_sorted"])
        n = int(hist["n"])
        k = int(hist["k"])
        exp_n = int(hist.get("expected_n", HISTORICAL_GROWTH_TARGET_N))
        series = hist.get("series", "earnings")
        sample_desc = f"n={n}" if n == exp_n else f"n={n} of {exp_n}"
        if n == 5 and k == 3:
            formula_desc = (
                f"Trimmed-average (5-rate rule): Bear = mean(g_(1..3)) = {float(hist['bear'])*100:.2f}% | "
                f"Base = mean(g_(1..5)) = {float(hist['base'])*100:.2f}% | "
                f"Bull = mean(g_(3..5)) = {float(hist['bull'])*100:.2f}%"
            )
        else:
            formula_desc = (
                f"Trimmed-average split (k={k}): Bear = mean(bottom {k}) = {float(hist['bear'])*100:.2f}% | "
                f"Base = mean(all {n}) = {float(hist['base'])*100:.2f}% | "
                f"Bull = mean(top {k}) = {float(hist['bull'])*100:.2f}%"
            )
        text = (
            f"Historical YoY rates ({sample_desc}, series={series}, sorted ascending, raw/unclamped): "
            f"[{sorted_str}] | {formula_desc}"
        )
        cons = hist.get("series_consistency") or {}
        if cons.get("mode") == "single_source_sec_edgar":
            text += (
                f" | Single-source SEC EDGAR 10-K (CIK {hist.get('sec_edgar_cik')}, "
                f"{hist.get('sec_edgar_tag')}, all years consistent)"
            )
        elif cons.get("note"):
            text += f" | {cons['note']}"
        skipped = hist.get("skipped_periods") or []
        if skipped:
            text += f" | Skipped non-positive/non-consecutive transitions: {', '.join(skipped)}"
        return text
    return ""


def _input_tag(snap: dict, field_key: str) -> str:
    """Return a concise inline provenance tag for assumed or clamped inputs."""
    prov = snap.get("input_provenance")
    if not isinstance(prov, dict):
        return ""
    meta = prov.get(field_key)
    if not isinstance(meta, dict):
        return ""
    if meta.get("assumed"):
        return " *(Assumed default)*"
    if meta.get("clamped"):
        raw = meta.get("raw_rate")
        if _is_finite_number(raw):
            return f" *(Clamped from {float(raw)*100:.2f}% to 10%–30% band)*"
        return " *(Clamped to 10%–30% band)*"
    return ""


def _input_tag_html(snap: dict, field_key: str) -> str:
    prov = snap.get("input_provenance")
    if not isinstance(prov, dict):
        return ""
    meta = prov.get(field_key)
    if not isinstance(meta, dict):
        return ""
    if meta.get("assumed"):
        return " <em>(Assumed default)</em>"
    if meta.get("clamped"):
        raw = meta.get("raw_rate")
        if _is_finite_number(raw):
            return f" <em>(Clamped from {float(raw)*100:.2f}% to 10%–30% band)</em>"
        return " <em>(Clamped to 10%–30% band)</em>"
    return ""


def _collect_fallback_notes(snap: dict) -> list:
    """Collect prominent advisory notes for every assumed, clamped, unavailable, or flagged input."""
    notes = []
    if snap.get("reinvestment_scope_warning"):
        notes.append(("Reinvestment Scope Advisory", str(snap["reinvestment_scope_warning"])))
    if snap.get("capex_source") == "explicit_reconciled_override":
        notes.append((
            "Reconciled Consolidated CapEx Scope Applied",
            f"CapEx uses explicit 10-K reconciled figure ({_fmt_usd(float(snap['capex']))}M; "
            f"scope: {snap.get('capex_scope')}) instead of Yahoo Finance Capital Expenditure "
            f"({_fmt_usd(float(snap.get('capex_yfinance_reported', snap['capex'])))}M).",
        ))
    if snap.get("growth_source") == "eia_aeo_market_growth_fallback":
        notes.append((
            "US EIA AEO fallback applied",
            "yfinance analyst earnings growth was unavailable, so Base 5-yr growth uses the EIA AEO "
            f"Reference-case electricity-demand anchor ({EIA_AEO_GROWTH_REFERENCE*100:.1f}%, used raw/unclamped; "
            f"band Low {EIA_AEO_GROWTH_LOW*100:.1f}% – High {EIA_AEO_GROWTH_HIGH*100:.1f}%). "
            "Pass --market-growth-base <rate> to override.",
        ))
    if snap.get("spread_source") == "eia_aeo_band_default":
        notes.append((
            "US EIA AEO band spread applied (default)",
            "No --growth-spread override and no usable historical revenue-growth sigma, so Bear/Bull use the "
            f"US EIA AEO band half-width ({EIA_AEO_BAND_HALF_WIDTH*100:.2f}pp) around Base.",
        ))

    prov = snap.get("input_provenance")
    if isinstance(prov, dict):
        if isinstance(prov.get("beta"), dict) and prov["beta"].get("assumed"):
            notes.append(("Assumed Beta Applied", str(prov["beta"].get("note", "Assumed beta recorded in snapshot provenance."))))
        if isinstance(prov.get("interest_expense"), dict) and prov["interest_expense"].get("assumed"):
            notes.append(("Assumed Cost of Debt / Interest Applied", str(prov["interest_expense"].get("note", "Assumed interest recorded in snapshot provenance."))))
        elif isinstance(prov.get("kd_pretax"), dict) and prov["kd_pretax"].get("assumed"):
            notes.append(("Assumed Pre-Tax Cost of Debt Applied", str(prov["kd_pretax"].get("note", "Assumed pre-tax cost of debt recorded in snapshot provenance."))))
        if isinstance(prov.get("effective_tax_rate"), dict):
            et = prov["effective_tax_rate"]
            if et.get("assumed"):
                notes.append(("Assumed Effective Tax Rate Applied", str(et.get("note", "Assumed effective tax rate recorded in snapshot provenance."))))
            elif et.get("clamped"):
                notes.append(("Clamped Effective Tax Rate", str(et.get("note", "Tax rate clamped to [10%, 30%]."))))
        if isinstance(prov.get("tnx"), dict) and prov["tnx"].get("assumed"):
            notes.append(("Assumed Treasury Yields (^TNX Fallback)", str(prov["tnx"].get("note", "Fallback ^TNX yields used."))))

    if any(snap.get(k) is None for k in ("bank_target_low", "bank_target_mean", "bank_target_high")):
        status = snap.get("analyst_targets_status") or "unavailable"
        notes.append((
            f"Wall Street Analyst Targets ({status.title()})",
            "One or more Wall Street consensus target prices (targetLowPrice / targetMeanPrice / targetHighPrice) "
            "were unavailable from Yahoo Finance and are reported explicitly as Unavailable.",
        ))
    return notes


def write_markdown_report(snap: dict, calc: dict, snapshot_path: str, report_path: str,
                          sensitivity: dict = None, verification: dict = None) -> None:
    """Writes the 1-page baseline PE / Unlevered DCF valuation report in Markdown."""
    w = calc["weights"]
    sc = calc["scenarios"]

    growth_line = (
        f"- **5-Year UFCF Growth Assumptions:** Source = `{_growth_label(snap.get('growth_source'))}` | "
        f"Bear/Base/Bull = `{snap['growth_5yr_bear']*100:.2f}% / {snap['growth_5yr_base']*100:.2f}% / {snap['growth_5yr_bull']*100:.2f}%` | "
        f"Method/Spread = `{_spread_label(snap.get('spread_source'))}`"
    )
    prov_bits = []
    if snap.get("growth_source") == "analyst_earnings_growth_yfinance" and snap.get("earnings_g_raw") is not None:
        prov_bits.append(f"raw yfinance earningsGrowth = {float(snap['earnings_g_raw'])*100:.2f}%")
    if snap.get("market_growth_base_raw") is not None:
        prov_bits.append(f"raw override input = {float(snap['market_growth_base_raw'])*100:.2f}%")
    if snap.get("growth_spread_applied") is not None:
        prov_bits.append(f"applied spread = {float(snap['growth_spread_applied'])*100:.2f}pp")
    if prov_bits:
        growth_line += " | Provenance: " + "; ".join(prov_bits)
    hist_prov = _hist_growth_provenance_text(snap)
    if hist_prov:
        growth_line += f" | {hist_prov}"

    growth_flags = snap.get("growth_flags") or []
    flag_lines = []
    if growth_flags:
        flag_lines.append(
            "- **Growth Advisory Flags** (suggested advisory bounds: Base/Bear floor `-2.0%`, "
            "Base/Bull ceiling `12.0%`, plus sample-size advisories when `n < 5`; values are **not** clamped — shown for review):"
        )
        flag_lines += [f"  - ⚠️ `{fl}`" for fl in growth_flags]

    fallback_lines = [f"- ⚠️ **{title}:** {body}" for title, body in _collect_fallback_notes(snap)]

    ccy_detail = snap.get("currency", "USD (in millions, except per-share data)")
    if snap.get("financial_currency") and snap.get("market_currency"):
        ccy_detail = f"Validated: financialCurrency=`{snap['financial_currency']}`, marketCurrency=`{snap['market_currency']}`; {ccy_detail}"

    capex_scope_txt = f" [Scope: `{snap['capex_scope']}`]" if snap.get("capex_scope") else ""
    tnx_tag = _input_tag(snap, "tnx")

    lines = [
        f"# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: {snap['company_name']} ({snap['ticker']})",
        "",
        "## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation",
        f"- **Data Source Mode:** `{snap['source_mode']}`",
        f"- **Statement Basis:** `{snap.get('statement_basis', 'saved run snapshot')}` | Fiscal Period `{snap['fiscal_period']}` | Retrieved `{snap['retrieval_timestamp']}`",
        f"- **Saved Audit Snapshot:** `{snapshot_path}` ({ccy_detail})",
        f"- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`{_fmt_usd(snap['operating_cash_flow'])}M`) - CapEx (`{_fmt_usd(snap['capex'])}M`{capex_scope_txt}) = Levered FCF (`{_fmt_usd(snap['levered_fcf_0'])}M`) + After-Tax Interest Add-Back (`{_fmt_usd(snap['after_tax_interest_addback'])}M`) = **Baseline UFCF_0 = `{_fmt_usd(snap['ufcf_0'])}M`**",
        f"- **Balance Sheet & Capital Structure:** Cash = `{_fmt_usd(snap['cash'])}M` | Total Debt = `{_fmt_usd(snap['total_debt'])}M` ({w['w_d']*100:.1f}% weight) | Market Cap = `{_fmt_usd(snap['market_cap'])}M` ({w['w_e']*100:.1f}% weight) | Diluted Shares = `{snap['shares_outstanding']:,.2f}M`",
        f"- **Institutional WACC Inputs:** Beta = `{snap['beta']:.2f}`{_input_tag(snap, 'beta')} | NYU Stern Implied ERP = `{snap['erp_damodaran']*100:.2f}%` *(Assumed benchmark)* | Pre-tax Cost of Debt = `{w['kd_pretax']*100:.2f}%`{_input_tag(snap, 'kd_pretax')} | Effective Tax Rate = `{snap['effective_tax_rate']*100:.2f}%`{_input_tag(snap, 'effective_tax_rate')}",
        f"- **10-Year US Treasury (`^TNX`) Benchmarks{tnx_tag}:** Current = `{snap['tnx_current']*100:.2f}%` (Base) | 52W High = `{snap['tnx_52w_high']*100:.2f}%` (Bear) | 52W Low = `{snap['tnx_52w_low']*100:.2f}%` (Bull)",
        growth_line,
        *flag_lines,
        *fallback_lines,
        "",
        "## 2. Derived Scenario Assumptions & Unlevered DCF Output Table",
        "| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict / Implied Upside | Wall Street Bank Target ($) | Gap vs. Bank (%) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    for name in ["Bear", "Base", "Bull"]:
        r = sc[name]
        bt_cell = (
            f"{_fmt_usd(float(r['bank_target']))} ({r['bank_label']})"
            if r.get("bank_target") is not None
            else f"Unavailable ({r['bank_label']})"
        )
        if _scenario_is_nm(r):
            nm_lbl = _nm_scenario_label(r, snap["total_debt"])
            price_cell = f"**{nm_lbl}**"
            verdict_cell = "N/M"
            gap_cell = "N/M" if r.get("bank_target") is not None else "N/A"
        else:
            price_cell = f"**{_fmt_usd(float(r['intrinsic_price']))}**"
            verdict_cell = f"{r['verdict']} ({r['upside_vs_market_pct']:+.2f}%)"
            gap_cell = f"{r['gap_vs_bank_pct']:+.2f}%" if r.get("gap_vs_bank_pct") is not None else "N/A"
        lines.append(
            f"| **{name}** | {r['wacc']*100:.2f}% | {r['g_5yr']*100:.2f}% | {r['g_term']*100:.2f}% | "
            f"{_fmt_usd(r['enterprise_value'])} | {price_cell} | {_fmt_usd(snap['current_price'])} | "
            f"{verdict_cell} | {bt_cell} | {gap_cell} |"
        )

    lines.append("")
    lines.append(
        "- **Table Notes (`N/M` & Bank Target Source):** `N/M` = **Not Meaningful** — displayed for per-share equity price, implied upside/downside, and gap vs. bank whenever raw `Implied Equity = EV + Cash − Total Debt ≤ 0` (exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever `WACC ≤ terminal g` or `EV + Cash − Total Debt ≤ 0`. **Wall Street Bank Targets** (Bank Low / Mean / High) are extracted from Yahoo Finance via `yfinance` (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`); when unavailable, they are reported explicitly as `Unavailable`. Assumed model inputs include ERP (`4.50%`), scenario debt spreads (`+50bps / 0 / -25bps`), and terminal growth (`1.5% / 2.0% / 2.5%`)."
    )

    nm_adv = _nm_advisory_details(snap, sc)
    if nm_adv:
        lines.append(
            f"- ⚠️ **Equity Bridge Advisory Flag (`N/M` in {', '.join(nm_adv['scenarios'])}):** "
            + " | ".join(nm_adv["bridges"])
            + f". {nm_adv['capex_note']} {nm_adv['policy_note']}"
        )

    if sensitivity is not None:
        lines.extend([
            "",
            "## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)",
            f"- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `{sensitivity['base_g_5yr']*100:.2f}%`, UFCF_0 = `{_fmt_usd(snap['ufcf_0'])}M`, Cash = `{_fmt_usd(snap['cash'])}M`, Total Debt = `{_fmt_usd(snap['total_debt'])}M`, Shares = `{snap['shares_outstanding']:,.2f}M`. Base WACC = `{sensitivity['base_wacc']*100:.2f}%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).",
        ])
        g_labels = sensitivity["g_term_labels"]
        lines.append("| WACC (pp vs Base) | " + " | ".join(f"g = {g*100:.1f}%" for g in g_labels) + " |")
        lines.append("| :--- | " + " | ".join([":---:"] * len(g_labels)) + " |")
        for i, row in enumerate(sensitivity["matrix"]):
            pp = sensitivity["wacc_labels_pp"][i]
            cells = []
            for j, val in enumerate(row):
                is_base = (i == sensitivity["base_wacc_idx"] and j == sensitivity["base_g_term_idx"])
                is_cell_nm = (val is None or val == "N/M" or (isinstance(val, (int, float)) and val <= 0))
                if is_cell_nm:
                    cells.append("**N/M**" if is_base else "N/M")
                elif is_base:
                    cells.append(f"**{_fmt_usd(float(val))}**")
                else:
                    cells.append(_fmt_usd(float(val)))
            lines.append(f"| **{pp:+.2f}pp** | " + " | ".join(cells) + " |")

    base = sc["Base"]
    if _scenario_is_nm(base):
        base_eq = float(base.get("implied_equity", base["equity_value"]))
        base_nm_lbl = _nm_scenario_label(base, snap["total_debt"])
        if base.get("bank_target") is not None:
            bank_cmp_md = (
                f"Because Base Implied Equity is non-positive (Intrinsic Share Price = **N/M**), "
                f"the percentage gap vs. the Wall Street Bank Consensus Mean Target (**{_fmt_usd(float(base['bank_target']))}**) "
                "is reported as **N/M**."
            )
        else:
            bank_cmp_md = "Wall Street Bank Consensus Mean Target is **Unavailable** from Yahoo Finance for this ticker."
        s4_md = [
            f"- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = {_fmt_usd(snap['ufcf_0'])}M`), a derived Base WACC of `{base['wacc']*100:.2f}%`, and 5-year growth of `{base['g_5yr']*100:.2f}%`, {snap['ticker']}'s Base Enterprise Value is **{_fmt_usd(base['enterprise_value'])}M**. After adding Cash (`{_fmt_usd(snap['cash'])}M`) and deducting Total Debt (`{_fmt_usd(snap['total_debt'])}M`), raw Implied Equity is `{_fmt_usd(base_eq)}M` (`<= 0`), so Intrinsic Share Price and Implied Upside/Downside vs. the current market price (**{_fmt_usd(snap['current_price'])}**) are reported as **{base_nm_lbl}** rather than a negative share price.",
            f"- **Comparison with Wall Street Bank Targets:** {bank_cmp_md} Adding back after-tax interest (`{_fmt_usd(snap['after_tax_interest_addback'])}M`) avoids double-counting debt service when Total Debt (`{_fmt_usd(snap['total_debt'])}M`) is deducted in the Enterprise-to-Equity bridge.",
        ]
    else:
        if base.get("bank_target") is not None and base.get("gap_vs_bank_pct") is not None:
            bank_cmp_md = (
                f"The Base Unlevered DCF value of **{_fmt_usd(float(base['intrinsic_price']))}** is within "
                f"`{base['gap_vs_bank_pct']:+.2f}%` of the Wall Street Bank Consensus Mean Target (**{_fmt_usd(float(base['bank_target']))}**)."
            )
        else:
            bank_cmp_md = "Wall Street Bank Consensus Mean Target is **Unavailable** from Yahoo Finance for this ticker."
        s4_md = [
            f"- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = {_fmt_usd(snap['ufcf_0'])}M`), a derived Base WACC of `{base['wacc']*100:.2f}%`, and 5-year growth of `{base['g_5yr']*100:.2f}%`, {snap['ticker']}'s intrinsic share price is **{_fmt_usd(float(base['intrinsic_price']))}** compared to the current market price of **{_fmt_usd(snap['current_price'])}** ({base['verdict']} by `{base['upside_vs_market_pct']:+.2f}%`).",
            f"- **Comparison with Wall Street Bank Targets:** {bank_cmp_md} Adding back after-tax interest (`{_fmt_usd(snap['after_tax_interest_addback'])}M`) avoids double-counting debt service when Total Debt (`{_fmt_usd(snap['total_debt'])}M`) is deducted in the Enterprise-to-Equity bridge.",
        ]

    lines.extend([
        "",
        "## 4. Analytical Observation & Benchmark Comparison",
        *s4_md,
        "",
        "## 5. Model Limitations",
        f"1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = {_fmt_usd(snap['total_debt'])}M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.",
        "2. **CapEx Cycle Normalization & Reinvestment Scope:** Utility capital expenditure schedules fluctuate across regulatory rate cases, and holding companies with non-regulated project investments may split capital outflows across multiple investing lines; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles.",
        "3. **Non-Meaningful Valuation When Total Debt Exceeds DCF Enterprise Value + Cash (`EV + Cash <= Total Debt`):** Because an Unlevered DCF bridges to equity via `Implied Equity = EV + Cash − Total Debt`, it cannot generate a meaningful per-share equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash (equivalently, `Net Debt >= EV`). In capital-intensive utilities where heavy CapEx (`CapEx > OCF`) depresses baseline `UFCF_0`, DCF `EV` can fall below Total Debt even for solvent companies; the skill reports `N/M` rather than a negative price or `$0.00` clamp, and should be supplemented with regulated-utility metrics (e.g., forward P/E or DDM).",
    ])

    if nm_adv:
        lines.append(
            f"4. **Negative Implied Equity / `N/M` Advisory ({', '.join(nm_adv['scenarios'])}):** "
            + "; ".join(nm_adv["bridges"])
            + f". {nm_adv['capex_note']} {nm_adv['policy_note']}"
        )

    lines.extend(["", "## 6. Verification Status"])
    if verification:
        lines.extend(_verification_md_lines(verification, snapshot_path))
    else:
        lines.append(
            f"- The workflow automatically runs the independent verifier on the saved snapshot after every run. Re-run it manually with `python3 {_verifier_cli_hint()} --snapshot {snapshot_path}`."
        )

    os.makedirs(os.path.dirname(os.path.abspath(report_path)), exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def write_html_report(snap: dict, calc: dict, snapshot_path: str, report_path: str,
                      sensitivity: dict = None, verification: dict = None) -> None:
    """Writes a self-contained HTML valuation report (same data, inline CSS only)."""
    import html as _html

    w = calc["weights"]
    sc = calc["scenarios"]

    def esc(v) -> str:
        return _html.escape(str(v))

    def pct(v: float) -> str:
        return f"{v * 100:.2f}%"

    def usd(v: float) -> str:
        return _fmt_usd(float(v))

    growth_line = (
        f"<li><strong>5-Year UFCF Growth Assumptions:</strong> Source = "
        f"<code>{esc(_growth_label(snap.get('growth_source')))}</code> | "
        f"Bear/Base/Bull = <code>{pct(snap['growth_5yr_bear'])} / {pct(snap['growth_5yr_base'])} / {pct(snap['growth_5yr_bull'])}</code> | "
        f"Method/Spread = <code>{esc(_spread_label(snap.get('spread_source')))}</code>"
    )
    prov_bits = []
    if snap.get("growth_source") == "analyst_earnings_growth_yfinance" and snap.get("earnings_g_raw") is not None:
        prov_bits.append(f"raw yfinance earningsGrowth = {pct(float(snap['earnings_g_raw']))}")
    if snap.get("market_growth_base_raw") is not None:
        prov_bits.append(f"raw override input = {pct(float(snap['market_growth_base_raw']))}")
    if snap.get("growth_spread_applied") is not None:
        prov_bits.append(f"applied spread = {float(snap['growth_spread_applied']) * 100:.2f}pp")
    if prov_bits:
        growth_line += " | <span class='muted'>Provenance: " + esc("; ".join(prov_bits)) + "</span>"
    hist_prov = _hist_growth_provenance_text(snap)
    if hist_prov:
        growth_line += f" | <span class='muted'>{esc(hist_prov)}</span>"
    growth_line += "</li>"

    flag_lines = [f"<li class='warn'>⚠️ <code>{esc(fl)}</code></li>" for fl in (snap.get("growth_flags") or [])]
    fallback_lines = [
        f"<li class='warn'>⚠️ <strong>{esc(title)}:</strong> {esc(body)}</li>"
        for title, body in _collect_fallback_notes(snap)
    ]

    ccy_detail = esc(snap.get("currency", "USD (in millions, except per-share data)"))
    if snap.get("financial_currency") and snap.get("market_currency"):
        ccy_detail = (
            f"Validated: financialCurrency=<code>{esc(snap['financial_currency'])}</code>, "
            f"marketCurrency=<code>{esc(snap['market_currency'])}</code>; {ccy_detail}"
        )
    capex_scope_html = f" [Scope: <code>{esc(snap['capex_scope'])}</code>]" if snap.get("capex_scope") else ""

    s1_items = [
        f"<li><strong>Data Source Mode:</strong> <code>{esc(snap['source_mode'])}</code></li>",
        f"<li><strong>Statement Basis:</strong> <code>{esc(snap.get('statement_basis', 'saved run snapshot'))}</code> "
        f"| Fiscal Period <code>{esc(snap['fiscal_period'])}</code> | Retrieved <code>{esc(snap['retrieval_timestamp'])}</code></li>",
        f"<li><strong>Saved Audit Snapshot:</strong> <code>{esc(snapshot_path)}</code> ({ccy_detail})</li>",
        f"<li><strong>Unlevered Free Cash Flow (UFCF_0) Derivation:</strong> Operating Cash Flow "
        f"(<code>{usd(snap['operating_cash_flow'])}M</code>) - CapEx (<code>{usd(snap['capex'])}M</code>{capex_scope_html}) = "
        f"Levered FCF (<code>{usd(snap['levered_fcf_0'])}M</code>) + After-Tax Interest Add-Back "
        f"(<code>{usd(snap['after_tax_interest_addback'])}M</code>) = "
        f"<strong>Baseline UFCF_0 = <code>{usd(snap['ufcf_0'])}M</code></strong></li>",
        f"<li><strong>Balance Sheet &amp; Capital Structure:</strong> Cash = <code>{usd(snap['cash'])}M</code> | "
        f"Total Debt = <code>{usd(snap['total_debt'])}M</code> ({w['w_d'] * 100:.1f}% weight) | "
        f"Market Cap = <code>{usd(snap['market_cap'])}M</code> ({w['w_e'] * 100:.1f}% weight) | "
        f"Diluted Shares = <code>{snap['shares_outstanding']:,.2f}M</code></li>",
        f"<li><strong>Institutional WACC Inputs:</strong> Beta = <code>{snap['beta']:.2f}</code>{_input_tag_html(snap, 'beta')} | "
        f"NYU Stern Implied ERP = <code>{pct(snap['erp_damodaran'])}</code> <em>(Assumed benchmark)</em> | Pre-tax Cost of Debt = "
        f"<code>{pct(w['kd_pretax'])}</code>{_input_tag_html(snap, 'kd_pretax')} | Effective Tax Rate = "
        f"<code>{pct(snap['effective_tax_rate'])}</code>{_input_tag_html(snap, 'effective_tax_rate')}</li>",
        f"<li><strong>10-Year US Treasury (^TNX) Benchmarks{_input_tag_html(snap, 'tnx')}:</strong> Current = <code>{pct(snap['tnx_current'])}</code> "
        f"(Base) | 52W High = <code>{pct(snap['tnx_52w_high'])}</code> (Bear) | 52W Low = <code>{pct(snap['tnx_52w_low'])}</code> (Bull)</li>",
        growth_line,
    ]

    s2_rows = []
    for name in ["Bear", "Base", "Bull"]:
        r = sc[name]
        bt_cell = (
            f"<td>{usd(r['bank_target'])} ({esc(r['bank_label'])})</td>"
            if r.get("bank_target") is not None
            else f"<td class='nm'>Unavailable ({esc(r['bank_label'])})</td>"
        )
        if _scenario_is_nm(r):
            nm_lbl = esc(_nm_scenario_label(r, snap["total_debt"]))
            gap_td = "<td class='nm'>N/M</td>" if r.get("bank_target") is not None else "<td class='nm'>N/A</td>"
            s2_rows.append(
                f"<tr><td><strong>{name}</strong></td><td>{pct(r['wacc'])}</td><td>{pct(r['g_5yr'])}</td>"
                f"<td>{pct(r['g_term'])}</td><td>{usd(r['enterprise_value'])}</td>"
                f"<td class='nm'><strong>{nm_lbl}</strong></td>"
                f"<td>{usd(snap['current_price'])}</td>"
                f"<td class='nm'>N/M</td>"
                f"{bt_cell}{gap_td}</tr>"
            )
        else:
            price_val = float(r["intrinsic_price"])
            cls = "up" if price_val >= snap["current_price"] else "down"
            gap_td = (
                f"<td>{r['gap_vs_bank_pct']:+.2f}%</td>"
                if r.get("gap_vs_bank_pct") is not None
                else "<td class='nm'>N/A</td>"
            )
            s2_rows.append(
                f"<tr><td><strong>{name}</strong></td><td>{pct(r['wacc'])}</td><td>{pct(r['g_5yr'])}</td>"
                f"<td>{pct(r['g_term'])}</td><td>{usd(r['enterprise_value'])}</td>"
                f"<td class='{cls}'><strong>{usd(price_val)}</strong></td>"
                f"<td>{usd(snap['current_price'])}</td>"
                f"<td class='{cls}'>{esc(r['verdict'])} ({r['upside_vs_market_pct']:+.2f}%)</td>"
                f"{bt_cell}{gap_td}</tr>"
            )

    s2_note_html = (
        "<p class='muted'><strong>Table Notes (<code>N/M</code> &amp; Bank Target Source):</strong> "
        "<span class='nm'>N/M</span> = <strong>Not Meaningful</strong> — displayed for per-share equity price, "
        "implied upside/downside, and gap vs. bank whenever raw <code>Implied Equity = EV + Cash − Total Debt ≤ 0</code> "
        "(exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever "
        "<code>WACC ≤ terminal g</code> or <code>EV + Cash − Total Debt ≤ 0</code>. "
        "<strong>Wall Street Bank Targets</strong> (Bank Low / Mean / High) are extracted from Yahoo Finance via "
        "<code>yfinance</code>; when unavailable, they are displayed explicitly as <code>Unavailable</code>. "
        "Assumed model inputs include ERP (<code>4.50%</code>), "
        "scenario debt spreads (<code>+50bps / 0 / -25bps</code>), and terminal growth (<code>1.5% / 2.0% / 2.5%</code>).</p>"
    )

    nm_adv = _nm_advisory_details(snap, sc)
    s2_nm_html = s2_note_html
    if nm_adv:
        s2_nm_html += (
            f"<div class='warn'>⚠️ <strong>Equity Bridge Advisory Flag (<code>N/M</code> in "
            f"{esc(', '.join(nm_adv['scenarios']))}):</strong> "
            f"{esc(' | '.join(nm_adv['bridges']))}. {esc(nm_adv['capex_note'])} "
            f"{esc(nm_adv['policy_note'])}</div>"
        )

    s3_html = ""
    if sensitivity is not None:
        g_labels = sensitivity["g_term_labels"]
        header_cells = "".join(f"<th>g = {g * 100:.1f}%</th>" for g in g_labels)
        rows = []
        for i, row in enumerate(sensitivity["matrix"]):
            pp = sensitivity["wacc_labels_pp"][i]
            cells = []
            for j, val in enumerate(row):
                is_base = (i == sensitivity["base_wacc_idx"] and j == sensitivity["base_g_term_idx"])
                is_cell_nm = (val is None or val == "N/M" or (isinstance(val, (int, float)) and val <= 0))
                if is_cell_nm:
                    cells.append("<td class='base nm'><strong>N/M</strong></td>" if is_base else "<td class='nm'>N/M</td>")
                elif is_base:
                    cells.append(f"<td class='base'><strong>{usd(float(val))}</strong></td>")
                else:
                    cells.append(f"<td>{usd(float(val))}</td>")
            rows.append(f"<tr><th>{pp:+.2f}pp</th>{''.join(cells)}</tr>")
        s3_html = (
            f"<p class='muted'>Fixed Inputs: Base-scenario 5-Yr UFCF Growth = "
            f"<code>{sensitivity['base_g_5yr'] * 100:.2f}%</code>, UFCF_0 = <code>{usd(snap['ufcf_0'])}M</code>, "
            f"Cash = <code>{usd(snap['cash'])}M</code>, Total Debt = <code>{usd(snap['total_debt'])}M</code>, "
            f"Shares = <code>{snap['shares_outstanding']:,.2f}M</code>. Base WACC = "
            f"<code>{sensitivity['base_wacc'] * 100:.2f}%</code>. Cells are DCF intrinsic prices ($); the "
            f"Base (WACC, 2.00% g) cell is <strong>bolded</strong>. <span class='nm'>N/M</span> = not meaningful "
            f"(WACC ≤ terminal g, or EV + Cash − Total Debt ≤ 0).</p>"
            f"<table class='sens'><thead><tr><th>WACC (pp vs Base)</th>{header_cells}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>"
        )

    base = sc["Base"]
    if _scenario_is_nm(base):
        base_eq = float(base.get("implied_equity", base["equity_value"]))
        base_nm_lbl = esc(_nm_scenario_label(base, snap["total_debt"]))
        if base.get("bank_target") is not None:
            bank_cmp_html = (
                f"Because Base Implied Equity is non-positive (Intrinsic Share Price = <strong>N/M</strong>), "
                f"the percentage gap vs. the Wall Street Bank Consensus Mean Target (<strong>{usd(base['bank_target'])}</strong>) "
                "is reported as <strong>N/M</strong>."
            )
        else:
            bank_cmp_html = "Wall Street Bank Consensus Mean Target is <strong>Unavailable</strong> from Yahoo Finance for this ticker."
        s4_html = (
            f"<p><strong>Base Case Valuation vs. Market:</strong> Using true Unlevered Free Cash Flow "
            f"(<code>UFCF_0 = {usd(snap['ufcf_0'])}M</code>), a derived Base WACC of "
            f"<code>{pct(base['wacc'])}</code>, and 5-year growth of <code>{pct(base['g_5yr'])}</code>, "
            f"{esc(snap['ticker'])}'s Base Enterprise Value is <strong>{usd(base['enterprise_value'])}M</strong>. "
            f"After adding Cash (<code>{usd(snap['cash'])}M</code>) and deducting Total Debt "
            f"(<code>{usd(snap['total_debt'])}M</code>), raw Implied Equity is <code>{usd(base_eq)}M</code> "
            f"(<code>&lt;= 0</code>), so Intrinsic Share Price and Implied Upside/Downside vs. the current "
            f"market price (<strong>{usd(snap['current_price'])}</strong>) are reported as "
            f"<strong>{base_nm_lbl}</strong> rather than a negative share price.</p>"
            f"<p><strong>Comparison with Wall Street Bank Targets:</strong> {bank_cmp_html} "
            f"Adding back after-tax interest (<code>{usd(snap['after_tax_interest_addback'])}M</code>) "
            f"avoids double-counting debt service when Total Debt (<code>{usd(snap['total_debt'])}M</code>) is "
            f"deducted in the Enterprise-to-Equity bridge.</p>"
        )
    else:
        base_p = float(base["intrinsic_price"])
        if base.get("bank_target") is not None and base.get("gap_vs_bank_pct") is not None:
            bank_cmp_html = (
                f"The Base Unlevered DCF value of <strong>{usd(base_p)}</strong> is within "
                f"<code>{base['gap_vs_bank_pct']:+.2f}%</code> of the Wall Street Bank Consensus Mean Target "
                f"(<strong>{usd(base['bank_target'])}</strong>)."
            )
        else:
            bank_cmp_html = "Wall Street Bank Consensus Mean Target is <strong>Unavailable</strong> from Yahoo Finance for this ticker."
        s4_html = (
            f"<p><strong>Base Case Valuation vs. Market:</strong> Using true Unlevered Free Cash Flow "
            f"(<code>UFCF_0 = {usd(snap['ufcf_0'])}M</code>), a derived Base WACC of "
            f"<code>{pct(base['wacc'])}</code>, and 5-year growth of <code>{pct(base['g_5yr'])}</code>, "
            f"{esc(snap['ticker'])}'s intrinsic share price is <strong>{usd(base_p)}</strong> "
            f"compared to the current market price of <strong>{usd(snap['current_price'])}</strong> "
            f"({esc(base['verdict'])} by <code>{base['upside_vs_market_pct']:+.2f}%</code>).</p>"
            f"<p><strong>Comparison with Wall Street Bank Targets:</strong> {bank_cmp_html} "
            f"Adding back after-tax interest (<code>{usd(snap['after_tax_interest_addback'])}M</code>) avoids "
            f"double-counting debt service when Total Debt (<code>{usd(snap['total_debt'])}M</code>) is deducted "
            f"in the Enterprise-to-Equity bridge.</p>"
        )

    s5_items = [
        f"<li><strong>Terminal Value Sensitivity &amp; Leverage:</strong> Because utilities carry substantial "
        f"regulated debt (<code>Total Debt = {usd(snap['total_debt'])}M</code>), small shifts in the 10-Year "
        f"US Treasury yield (^TNX) and WACC produce large percentage swings in Equity Value.</li>",
        "<li><strong>CapEx Cycle Normalization &amp; Reinvestment Scope:</strong> Utility capital expenditure schedules fluctuate across "
        "regulatory rate cases, and holding companies with non-regulated project investments may split capital outflows across multiple investing lines; "
        "a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles.</li>",
        "<li><strong>Non-Meaningful Valuation When Total Debt Exceeds DCF Enterprise Value + Cash "
        "(<code>EV + Cash &lt;= Total Debt</code>):</strong> Because an Unlevered DCF bridges to equity via "
        "<code>Implied Equity = EV + Cash − Total Debt</code>, it cannot generate a meaningful per-share "
        "equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash (equivalently, "
        "<code>Net Debt &gt;= EV</code>). In capital-intensive utilities where heavy CapEx "
        "(<code>CapEx &gt; OCF</code>) depresses baseline <code>UFCF_0</code>, DCF <code>EV</code> can fall "
        "below Total Debt even for solvent companies; the skill reports <code>N/M</code> rather than a "
        "negative price or <code>$0.00</code> clamp, and should be supplemented with regulated-utility metrics "
        "(e.g., forward P/E or DDM).</li>",
    ]
    if nm_adv:
        s5_items.append(
            f"<li><strong>Negative Implied Equity / <code>N/M</code> Advisory ({esc(', '.join(nm_adv['scenarios']))}):</strong> "
            f"{esc('; '.join(nm_adv['bridges']))}. {esc(nm_adv['capex_note'])} {esc(nm_adv['policy_note'])}</li>"
        )

    if verification:
        s6_html = _verification_html(verification, snapshot_path)
    else:
        s6_html = (
            f"<p>The workflow automatically runs the independent verifier on the saved snapshot after "
            f"every run. Re-run it manually with <code>python3 {esc(_verifier_cli_hint())} "
            f"--snapshot {esc(snapshot_path)}</code>.</p>"
        )

    title = f"Baseline Unlevered DCF (UFCF) &amp; Bank Benchmark Report: {esc(snap['company_name'])} ({esc(snap['ticker'])})"
    css = """
    :root { color-scheme: light; }
    * { box-sizing: border-box; }
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
           color: #1a1d21; margin: 0; background: #f4f6f8; line-height: 1.55; }
    .page { max-width: 1020px; margin: 24px auto; background: #fff; padding: 36px 44px;
            border: 1px solid #dde3e8; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,.05); }
    h1 { font-size: 1.55rem; margin: 0 0 4px; color: #0b3d66; }
    .subtitle { color: #5a6a78; font-size: .92rem; margin: 0 0 22px; }
    h2 { font-size: 1.12rem; color: #0b3d66; border-bottom: 2px solid #d7e3ee; padding-bottom: 5px;
         margin: 28px 0 12px; }
    ul { margin: 8px 0; padding-left: 22px; }
    li { margin: 5px 0; }
    code { background: #eef2f6; border: 1px solid #dfe6ec; border-radius: 4px; padding: 0 5px;
           font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: .88em; }
    table { border-collapse: collapse; width: 100%; margin: 10px 0; font-size: .9rem; }
    th, td { border: 1px solid #d4dce3; padding: 7px 10px; text-align: right; }
    th { background: #0b3d66; color: #fff; font-weight: 600; }
    td:first-child, th:first-child { text-align: left; }
    td.up { color: #116b2f; background: #e9f7ee; font-weight: 600; }
    td.down { color: #9c2c1d; background: #fdeeec; font-weight: 600; }
    td.base { background: #fff6d9; }
    td.nm, .nm { color: #6c7682; font-style: italic; background: #f5f7f9; }
    td.base.nm { background: #fff6d9; }
    .warn { color: #7a5b00; background: #fff7e0; border-left: 3px solid #e0a800;
            padding: 6px 10px; border-radius: 3px; margin: 6px 0; }
    .muted { color: #5a6a78; }
    .sens th, .sens td { text-align: center; }
    .sens th:first-child { text-align: left; }
    @media print { body { background: #fff; } .page { box-shadow: none; border: none; margin: 0; } }
    """
    body = f"""
<h1>{title}</h1>
<p class="subtitle">Automated Utilities Unlevered DCF (UFCF) &amp; Wall Street Bank Benchmark — generated by <code>utility-dcf-screener</code></p>

<h2>1. Statement Extraction &amp; Unlevered FCF (UFCF) Derivation</h2>
<ul>
  {''.join(s1_items)}
</ul>
{('<ul>' + ''.join(flag_lines) + '</ul>') if flag_lines else ''}
{('<ul>' + ''.join(fallback_lines) + '</ul>') if fallback_lines else ''}

<h2>2. Derived Scenario Assumptions &amp; Unlevered DCF Output Table</h2>
<table>
  <thead><tr>
    <th>Scenario</th><th>Derived WACC (%)</th><th>5-Yr UFCF Growth (%)</th><th>Terminal g (%)</th>
    <th>Enterprise Value ($M)</th><th>DCF Intrinsic Price ($)</th><th>Current Price ($)</th>
    <th>DCF Verdict / Implied Upside</th><th>Wall Street Bank Target ($)</th><th>Gap vs. Bank (%)</th>
  </tr></thead>
  <tbody>{''.join(s2_rows)}</tbody>
</table>
{s2_nm_html}

<h2>3. Sensitivity Analysis (Intrinsic Price vs. WACC &amp; Terminal Growth)</h2>
{s3_html}

<h2>4. Analytical Observation &amp; Benchmark Comparison</h2>
{s4_html}

<h2>5. Model Limitations</h2>
<ol>{''.join(s5_items)}</ol>

<h2>6. Verification Status</h2>
{s6_html}
"""
    html_doc = (
        "<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{title}</title>"
        f"<style>{css}</style></head><body><div class=\"page\">{body}</div></body></html>\n"
    )
    os.makedirs(os.path.dirname(os.path.abspath(report_path)), exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html_doc)


def main():
    parser = argparse.ArgumentParser(description="Run automated Utilities Unlevered DCF workflow.")
    parser.add_argument("--ticker", required=True, help="Utility stock ticker (e.g., DUK, NEE)")
    parser.add_argument("--snapshot-out", required=True, help="Path to save extracted JSON snapshot")
    parser.add_argument("--report-out", required=True, help="Path to save Markdown valuation report")
    parser.add_argument("--html-out", default="",
                        help="Optional path to also save a self-contained HTML version of the valuation report")
    parser.add_argument("--offline", action="store_true", help="Use saved run snapshot without calling yfinance")
    parser.add_argument("--offline-snapshot", default="",
                        help="Path to a saved snapshot JSON file for offline mode (default: <skill>/data/<ticker>_snapshot.json)")
    parser.add_argument("--normalize-window", type=int, default=1,
                        help="Number of fiscal years to average for OCF/CapEx (default 1 = latest year; 3 recommended for utilities)")
    parser.add_argument("--market-growth-base", type=float, default=None,
                        help="Optional decimal override for Base 5-yr growth (used raw/unclamped)")
    parser.add_argument("--growth-spread", type=float, default=None,
                        help="Optional decimal override for Bear/Bull spread around Base growth (used raw/unclamped)")
    parser.add_argument("--capex-override", type=float, default=None,
                        help="Optional 10-K reconciled consolidated CapEx magnitude in USD millions (replaces Yahoo Capital Expenditure)")
    parser.add_argument("--capex-scope", default="",
                        help="Optional description of reconciled CapEx line items (used with --capex-override)")
    parser.add_argument("--allow-missing-provenance", action="store_true",
                        help="Forward --allow-missing-provenance to verifier for legacy snapshots (still labeled UNVERIFIED)")
    args = parser.parse_args()

    try:
        snap = extract_live_or_fallback(
            args.ticker,
            force_offline=args.offline,
            normalize_window=max(1, args.normalize_window),
            market_growth_base=args.market_growth_base,
            growth_spread=args.growth_spread,
            offline_snapshot_path=args.offline_snapshot,
            capex_override=args.capex_override,
            capex_scope=args.capex_scope,
        )
        calc = compute_wacc_and_ufcf_dcf(snap)
        snap["calculated_outputs"] = calc
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)

    sensitivity = build_sensitivity_table(snap, calc)
    snap["calculated_outputs"]["sensitivity_table"] = sensitivity

    os.makedirs(os.path.dirname(os.path.abspath(args.snapshot_out)), exist_ok=True)
    with open(args.snapshot_out, "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2, allow_nan=False)

    verifier_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dcf_verification_script.py")
    verification = None
    verify_result = None
    fd, verify_json_path = tempfile.mkstemp(suffix=".json", prefix="dcf_verify_")
    os.close(fd)
    try:
        print("\n[VERIFY] Running independent verification on saved snapshot...")
        cmd = [sys.executable, verifier_path, "--snapshot", args.snapshot_out, "--json-out", verify_json_path]
        if args.allow_missing_provenance:
            cmd.append("--allow-missing-provenance")
        verify_result = subprocess.run(cmd, check=False)
        if os.path.exists(verify_json_path):
            with open(verify_json_path, "r", encoding="utf-8") as f:
                verification = json.load(f)
    finally:
        try:
            os.unlink(verify_json_path)
        except OSError:
            pass

    write_markdown_report(snap, calc, args.snapshot_out, args.report_out,
                          sensitivity=sensitivity, verification=verification)
    if args.html_out:
        write_html_report(snap, calc, args.snapshot_out, args.html_out,
                          sensitivity=sensitivity, verification=verification)

    if verification is None or (verify_result is not None and verify_result.returncode != 0):
        rc = verify_result.returncode if verify_result is not None and verify_result.returncode != 0 else 1
        print(f"[ERROR] Independent verification FAILED (exit {rc}); review the snapshot and rerun.", file=sys.stderr)
        sys.exit(rc)

    base = calc["scenarios"]["Base"]
    base_price_str = _nm_scenario_label(base, snap["total_debt"]) if _scenario_is_nm(base) else _fmt_usd(float(base["intrinsic_price"]))
    bank_mean_str = _fmt_usd(float(base["bank_target"])) if base.get("bank_target") is not None else "Unavailable"
    print(f"[SUCCESS] Ticker: {snap['ticker']} | Saved Snapshot: {args.snapshot_out} | Saved Report: {args.report_out}" +
          (f" | Saved HTML: {args.html_out}" if args.html_out else ""))
    print(f"[SUMMARY] UFCF_0: {_fmt_usd(snap['ufcf_0'])}M | Base WACC: {base['wacc']*100:.2f}% | Base EV: {_fmt_usd(base['enterprise_value'])}M | Base Intrinsic Price: {base_price_str} | Bank Mean Target: {bank_mean_str}")
    growth_flags = snap.get("growth_flags") or []
    if growth_flags:
        print("[FLAG] Growth advisory (values NOT clamped): " + " | ".join(growth_flags))
    if snap.get("reinvestment_scope_warning"):
        print("[FLAG] Reinvestment scope advisory: " + str(snap["reinvestment_scope_warning"]))


if __name__ == "__main__":
    main()
