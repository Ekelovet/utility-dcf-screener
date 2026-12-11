#!/usr/bin/env python3
"""
Automated Utilities Unlevered DCF (UFCF) & Bank Benchmark Workflow

Extracts financial statements and US Treasury yields via yfinance (with SEC EDGAR 10-K
XBRL backfill for 5-yr historical revenue growth and deterministic offline fallback),
computes Unlevered Free Cash Flow (UFCF_0 = OCF - |CapEx| + Interest * (1 - TaxRate)),
derives bottom-up Bear/Base/Bull WACC and trimmed-average growth rates, runs a 5-year
Unlevered DCF (reporting N/M when EV + Cash - Total Debt <= 0),
generates a source-linked Markdown valuation report (with an optional self-contained
HTML version via --html-out), then automatically runs the independent verifier
(scripts/dcf_verification_script.py) on the saved snapshot and fails loudly if the
verification does not pass.
"""

import argparse
import datetime
import html
import json
import os
import subprocess
import sys
import tempfile
from typing import Optional

# No company-specific figures are hardcoded in this script. Offline/fallback data is
# loaded from the last saved run snapshot data/<ticker>_snapshot.json (or an explicit
# --offline-snapshot path) so the skill stays fully general and every run's data
# provenance is file-based and transparent.

# Suggested ADVISORY growth bounds for the company historical trimmed-average path.
# These are NOT enforced clamps: raw trimmed-average Bear/Base/Bull rates are used as-is.
# The bounds only trigger a visible FLAG in the report when a rate sits outside
# sector-realistic ranges for regulated utilities, so the analyst sees that the
# scenario growth is unusual instead of silently re-writing it.
SUGGESTED_GROWTH_BASE_MIN = -0.02  # below: declining historical average
SUGGESTED_GROWTH_BASE_MAX = 0.12   # above: aggressive historical average
SUGGESTED_GROWTH_BEAR_MIN = -0.02  # below: deep-decline tail scenario
SUGGESTED_GROWTH_BULL_MAX = 0.12   # above: aggressive tail scenario

# Target number of historical YoY growth rates used for the trimmed-average split.
HISTORICAL_GROWTH_TARGET_N = 5

# Official SEC EDGAR XBRL Company Facts supplement (used when yfinance returns fewer
# than 6 annual fiscal periods, so U.S. filers obtain a full 5-rate trailing YoY series
# from audited 10-K filings). SEC fair-access policy requires a descriptive User-Agent
# with contact email; overridable via the SEC_EDGAR_USER_AGENT environment variable.
SEC_EDGAR_USER_AGENT = os.environ.get(
    "SEC_EDGAR_USER_AGENT",
    "UtilityDCFScreener/1.0 (ieda4000h@ust.hk)",
)
_SEC_TICKER_CIK_CACHE: Optional[dict] = None

# US EIA AEO (Annual Energy Outlook) electricity retail sales growth band — the documented
# public scenario anchor used when company historical growth rates are unavailable:
#   Reference case ~1.3%/yr, Low case 0.9%, High case 1.6%.
# The band half-width (0.35pp) is the default Bear/Bull spread when there is no
# --growth-spread override and no usable historical revenue sigma. These are reference
# figures, not clamps; the report labels their provenance whenever they are applied.
EIA_AEO_GROWTH_LOW = 0.009
EIA_AEO_GROWTH_REFERENCE = 0.013
EIA_AEO_GROWTH_HIGH = 0.016
EIA_AEO_BAND_HALF_WIDTH = (EIA_AEO_GROWTH_HIGH - EIA_AEO_GROWTH_LOW) / 2.0  # 0.0035

# Suggested advisory ceiling for the Bear/Bull spread (decimal pp). A historical revenue
# sigma above this is FLAGGED (not clamped) because utility revenue volatility is inflated
# by weather/fuel pass-through noise (e.g., NEE ~20% from one spike year).
SUGGESTED_SPREAD_MAX = 0.05


def _avg_statement_line(frame, label: str, window: int) -> tuple:
    """Average a statement line over up to `window` fiscal years (skips NaN/missing).
    Returns (average_value, n_years_used). Used to normalize utility CapEx cycles."""
    if frame is None or frame.empty:
        return None, 0
    vals = []
    for col in list(frame.columns)[:window]:
        try:
            v = float(frame.loc[label, col])
        except (KeyError, TypeError, ValueError):
            continue
        if v == v:  # NaN-safe
            vals.append(v)
    if not vals:
        return None, 0
    return sum(vals) / len(vals), len(vals)


def _historical_growth_sigma(inc, max_rates: int = 5) -> float:
    """Standard deviation of trailing YoY revenue growth (decimal) from the income statement.
    Checks 'Total Revenue' first, then 'Operating Revenue' (used by many utilities in yfinance).
    Returns 0.0 when fewer than 3 usable years exist. Used to size Bear/Bull scenario spreads."""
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
        try:
            v = float(inc.loc[rev_row, col])
        except (KeyError, TypeError, ValueError):
            continue
        if v == v and v > 0:
            revs.append(v)
        if len(revs) >= max_rates + 1:
            break
    if len(revs) < 3:
        return 0.0
    # Columns are newest-first, so the forward YoY rate from year[i] (older) to year[i-1]
    # (newer) is newer/older - 1. Reversing the ratio here would flip the sign of a
    # steadily growing company's rates and corrupt the scenario growth distribution.
    rates = [revs[i - 1] / revs[i] - 1.0 for i in range(1, len(revs)) if revs[i] > 0][:max_rates]
    if not rates:
        return 0.0
    if len(rates) < 2:
        return abs(rates[0])
    import statistics
    return statistics.stdev(rates)


def compute_trimmed_growth_scenarios(rates: list) -> Optional[dict]:
    """Compute Bear / Base / Bull growth rates via the trimmed-average method over up to 5
    historical YoY growth rates, sorted ascending as g_(1) <= ... <= g_(n):

      - When n = 5 (target):
          Bear = mean(g_(1), g_(2), g_(3))  [bottom 3, inclusive of median g_(3)]
          Base = mean(g_(1), g_(2), g_(3), g_(4), g_(5))  [all 5]
          Bull = mean(g_(3), g_(4), g_(5))  [median, second-highest, highest]
      - General clean split for n >= 2 with k = (n + 1) // 2 = ceil(n / 2):
          Bear = mean(sorted[:k])
          Base = mean(sorted)
          Bull = mean(sorted[-k:])
        For odd n (5 -> k=3, 3 -> k=2), Bear is the lower half inclusive of the median and
        Bull is the upper half inclusive of the median. For even n (4 -> k=2, 2 -> k=1),
        Bear is the lower half and Bull is the upper half. Monotonicity Bear <= Base <= Bull
        always holds for any n >= 2 with no silent clamping.

    Returns None when fewer than 2 valid rates exist.
    """
    clean = [float(r) for r in rates if r == r]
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
    """Fetch audited annual 10-K series from official SEC EDGAR XBRL Company Facts API
    to supplement yfinance when fewer than `max_years` (6) annual columns are returned.

    When `yf_by_year` (`{fy: (period_iso, val_usd, src)}`) is supplied, prefers the XBRL
    tag whose overlapping fiscal year matches yfinance's reported value (ensuring zero
    definition jump at the backfill boundary).

    Returns {cik, tag, annual: [(end_date_iso, value_usd), ...]} sorted newest-first,
    or None if unavailable / non-U.S. filer / network offline. Never raises."""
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

        best_tag = None
        best_annual = None
        best_score = None

        for tag in candidate_tags:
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
                if f_val != f_val:
                    continue
                # Full-year 10-K duration (~340-385 days excludes Q1/Q2/Q3 & 6M/9M YTD rows)
                days = (d_end - d_start).days
                if not (340 <= days <= 385):
                    continue
                filed = str(item.get("filed", ""))
                # Keep the most recently filed figure for each fiscal year-end (captures restatements)
                if e_str not in annual_by_end or filed >= annual_by_end[e_str][0]:
                    annual_by_end[e_str] = (filed, f_val)

            if not annual_by_end:
                continue
            ordered = sorted(annual_by_end.items(), reverse=True)
            latest_date = ordered[0][0]

            # Score continuity with yfinance overlapping years (exact match within 0.5% preferred)
            overlap_matches = 0
            if yf_by_year:
                for d_str, (_, sec_v) in ordered:
                    try:
                        fy = datetime.date.fromisoformat(d_str).year
                    except ValueError:
                        continue
                    if fy in yf_by_year:
                        yf_v = yf_by_year[fy][1]
                        if yf_v != 0 and abs(sec_v - yf_v) / abs(yf_v) <= 0.005:
                            overlap_matches += 1

            score = (latest_date, overlap_matches, len(ordered))
            if best_score is None or score > best_score:
                best_score = score
                best_tag = f"us-gaap:{tag}"
                best_annual = [(d, v) for d, (_, v) in ordered[:max_years + 2]]

        if not best_annual:
            return None
        return {"cik": cik, "tag": best_tag, "annual": best_annual}
    except Exception:
        return None


def _trailing_growth_trimmed_avg(inc, ticker_symbol: str = "",
                                 max_rates: int = HISTORICAL_GROWTH_TARGET_N):
    """Company-specific historical growth derivation from its own audited annual statements.
    Prefers Revenue ('Total Revenue' / 'Operating Revenue', reflecting top-line utility
    demand and rate-base expansion without one-off Net Income rebound spikes); falls back
    to 'Net Income' if Revenue is unavailable.

    Collects the `max_rates + 1` (6) most recent consecutive fiscal years from yfinance
    financials, supplementing older years from official SEC EDGAR 10-K XBRL Company Facts
    when yfinance returns fewer than 6 annual periods. Computes strict consecutive 1-year
    forward YoY rates (newer / older - 1) without bridging across loss/missing years,
    then computes Bear/Base/Bull via `compute_trimmed_growth_scenarios`.
    Returns a dict including full provenance for the JSON snapshot, or None if fewer than
    2 usable YoY rates exist."""
    if inc is None or inc.empty:
        return None
    target_years = max_rates + 1
    candidates = (
        ("Total Revenue", "revenue"),
        ("Operating Revenue", "revenue"),
        ("Net Income", "earnings"),
    )
    for row_name, series_name in candidates:
        if row_name not in inc.index:
            continue

        # 1. Extract all non-NaN annual figures from yfinance (preserving negative/loss
        #    years in calendar order so we never bridge a loss year as a 1-year YoY jump).
        by_year = {}  # fiscal_year_int -> (period_iso, value_usd, source_tag)
        for col in list(inc.columns):
            try:
                v = float(inc.loc[row_name, col])
            except (KeyError, TypeError, ValueError):
                continue
            if v != v:
                continue
            p_iso = str(col)[:10]
            try:
                fy = datetime.date.fromisoformat(p_iso).year
            except ValueError:
                continue
            if fy not in by_year:
                by_year[fy] = (p_iso, v, "yfinance")

        # 2. If yfinance returned fewer than target_years (6) fiscal years, supplement older
        #    years from official SEC EDGAR 10-K XBRL filings (labeled explicitly in provenance).
        data_sources = ["yfinance_financials"]
        sec_cik = None
        sec_tag = None
        sec_years_added = []
        if len(by_year) < target_years and ticker_symbol:
            sec_data = _fetch_sec_edgar_annual_series(
                ticker_symbol, series_name, max_years=target_years, yf_by_year=by_year
            )
            if sec_data and sec_data.get("annual"):
                for p_iso, v in sec_data["annual"]:
                    try:
                        fy = datetime.date.fromisoformat(p_iso).year
                    except ValueError:
                        continue
                    if fy not in by_year and len(by_year) < target_years:
                        by_year[fy] = (p_iso, v, "sec_edgar_10k")
                        sec_years_added.append(p_iso)
                if sec_years_added:
                    data_sources.append("sec_edgar_10k_xbrl")
                    sec_cik = sec_data["cik"]
                    sec_tag = sec_data["tag"]

        # Sort newest-first and keep strictly the most recent target_years (6) fiscal years
        ordered_annual = [by_year[fy] for fy in sorted(by_year.keys(), reverse=True)][:target_years]
        if len(ordered_annual) < 3:
            continue

        # 3. Compute strict consecutive 1-year forward YoY rates (newer / older - 1).
        #    Skip any pair touching a non-positive year or non-consecutive gap; never bridge.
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
            if r == r:
                rates.append(float(r))
                rate_periods.append(f"{p_old}->{p_new}")

        rates = rates[:max_rates]
        rate_periods = rate_periods[:max_rates]
        trimmed = compute_trimmed_growth_scenarios(rates)
        if trimmed is None:
            continue
        return {
            "series": series_name,
            "statement_line": row_name,
            "method": "trimmed_average",
            "expected_n": max_rates,
            "data_sources": data_sources,
            "sec_edgar_cik": sec_cik,
            "sec_edgar_tag": sec_tag,
            "sec_edgar_years_added": sec_years_added,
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
    """Advisory flags (NOT clamps) for scenario growth outside suggested advisory bounds.

    Applies to BOTH growth paths: the company historical trimmed-average path (Path A)
    and the Path B analyst/EIA/override path (raw values, Bear = Base - spread,
    Bull = Base + spread). The bounds only *flag* unusual rates in the report so the
    analyst can review them; values are never rewritten.
    """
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
    """Human-readable label for where the Base 5-yr growth rate came from."""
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
    """Human-readable label for where the Bear/Bull growth spread came from."""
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


def extract_live_or_fallback(ticker_symbol: str, force_offline: bool = False,
                             normalize_window: int = 1,
                             market_growth_base: Optional[float] = None,
                             growth_spread: Optional[float] = None,
                             offline_snapshot_path: str = "") -> dict:
    """Attempts live extraction from yfinance statements and ^TNX; falls back cleanly if unavailable.
    normalize_window: number of fiscal years to average for OCF/CapEx (1 = latest year only).
    market_growth_base: optional decimal override for Base 5-yr growth (e.g., EIA AEO sector anchor).
    growth_spread: optional decimal override for the Bear/Bull spread around Base growth."""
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

            if cf is not None and not cf.empty and bs is not None and not bs.empty:
                latest_col = cf.columns[0]
                fiscal_period = str(latest_col)[:10]

                # 1. Extract Operating Cash Flow & CapEx (USD millions), with multi-year normalization
                ocf_avg, ocf_n = _avg_statement_line(cf, "Operating Cash Flow", normalize_window)
                capex_avg, capex_n = _avg_statement_line(cf, "Capital Expenditure", normalize_window)
                if ocf_avg is None or capex_avg is None:
                    raise ValueError("Required cash-flow lines missing from yfinance response.")
                ocf_val = float(ocf_avg) / 1e6
                capex_val = abs(float(capex_avg) / 1e6)
                levered_fcf = ocf_val - capex_val

                # 2. Extract Balance Sheet Cash & Total Debt (in USD millions).
                #    NaN-safe: never silently invent figures; missing/NaN critical
                #    lines raise so the live branch falls back to the offline snapshot.
                bs_col = bs.columns[0]
                if "Cash And Cash Equivalents" in bs.index:
                    cash_raw = float(bs.loc["Cash And Cash Equivalents", bs_col])
                    if cash_raw != cash_raw:
                        raise ValueError("Balance-sheet Cash And Cash Equivalents is NaN in the latest column; refusing to invent a figure.")
                    cash_val = cash_raw / 1e6
                elif info.get("totalCash"):
                    cash_val = float(info.get("totalCash")) / 1e6
                else:
                    raise ValueError("Balance-sheet Cash And Cash Equivalents and info.totalCash are both unavailable; refusing to invent a figure.")
                if "Total Debt" in bs.index:
                    debt_raw = float(bs.loc["Total Debt", bs_col])
                    if debt_raw != debt_raw:
                        raise ValueError("Balance-sheet Total Debt is NaN in the latest column; refusing to invent a figure.")
                    debt_val = debt_raw / 1e6
                elif info.get("totalDebt"):
                    debt_val = float(info.get("totalDebt")) / 1e6
                else:
                    raise ValueError("Balance-sheet Total Debt and info.totalDebt are both unavailable; refusing to invent a figure.")

                # 3. Extract Income Statement Interest & Effective Tax Rate
                inc_col = inc.columns[0]
                if inc is not None and "Interest Expense" in inc.index:
                    interest_raw = float(inc.loc["Interest Expense", inc_col])
                    if interest_raw != interest_raw:
                        raise ValueError("Income-statement Interest Expense is NaN in the latest column; refusing to invent a figure.")
                    interest_val = abs(interest_raw) / 1e6
                else:
                    # Documented fallback: 4.50% pre-tax cost of debt when the
                    # Interest Expense line is unavailable (flagged in the report).
                    interest_val = debt_val * 0.045
                if inc is not None and "Tax Provision" in inc.index and "Pretax Income" in inc.index:
                    pretax = float(inc.loc["Pretax Income", inc_col])
                    tax_prov = float(inc.loc["Tax Provision", inc_col])
                    if pretax != pretax or tax_prov != tax_prov:
                        tax_rate = 0.18  # documented default when tax lines are unusable/NaN
                    else:
                        tax_rate = max(0.10, min(0.30, tax_prov / pretax)) if pretax > 0 else 0.18
                else:
                    tax_rate = 0.18

                # 4. Calculate True Unlevered Free Cash Flow (UFCF_0)
                after_tax_interest = interest_val * (1.0 - tax_rate)
                ufcf_val = levered_fcf + after_tax_interest

                # 5. Fetch 10-Year US Treasury Yield (^TNX). History first (same live
                #    method as scripts/yf_fetch.py); .info fallback only if history fails.
                tnx_curr = 0.0445
                tnx_high = 0.0495
                tnx_low = 0.0385
                try:
                    tnx_hist = yf.Ticker("^TNX").history(period="1y")
                    if tnx_hist is not None and not tnx_hist.empty:
                        tnx_curr = float(tnx_hist["Close"].iloc[-1]) / 100.0
                        tnx_high = float(tnx_hist["High"].max()) / 100.0
                        tnx_low = float(tnx_hist["Low"].min()) / 100.0
                except Exception:
                    tnx_info = (yf.Ticker("^TNX").info or {})
                    tnx_curr = float(tnx_info.get("regularMarketPrice") or 4.45) / 100.0
                    tnx_high = float(tnx_info.get("fiftyTwoWeekHigh") or 4.95) / 100.0
                    tnx_low = float(tnx_info.get("fiftyTwoWeekLow") or 3.85) / 100.0

                # 6. Extract Analyst Consensus Growth & Target Prices
                #    Base growth uses RAW values with NO enforced clamps:
                #      1) explicit --market-growth-base override (used as given),
                #      2) yfinance analyst estimated earnings growth (used as given),
                #      3) US EIA AEO Reference-case electricity-demand anchor (1.3%) when
                #         analyst growth is unavailable.
                #    The chosen source and the raw input are stored in the snapshot
                #    (earnings_g_raw / market_growth_base_raw / EIA band) so the verifier
                #    can independently recompute the rule. Advisory flags fire in the
                #    report when a rate leaves suggested advisory bounds; values are
                #    never rewritten.
                earnings_g_raw = None
                market_growth_base_raw = None
                if market_growth_base is not None:
                    base_g = market_growth_base
                    market_growth_base_raw = market_growth_base
                    growth_source = "explicit_market_growth_override"
                else:
                    earnings_g = info.get("earningsGrowth")
                    try:
                        base_g = float(earnings_g)
                        earnings_g_raw = base_g
                        growth_source = "analyst_earnings_growth_yfinance"
                    except (TypeError, ValueError):
                        # Fallback: US EIA AEO electricity-demand market growth (Reference ~1.3%)
                        base_g = EIA_AEO_GROWTH_REFERENCE
                        growth_source = "eia_aeo_market_growth_fallback"

                # 6b. Bear/Base/Bull growth: company historical trimmed-average method over
                #     up to 5 sorted YoY growth rates g_(1) <= ... <= g_(n) when available:
                #       n = 5: Bear = mean(g_(1..3)), Base = mean(g_(1..5)), Bull = mean(g_(3..5))
                #       2 <= n < 5: clean conceptual split with k = (n + 1) // 2:
                #         Bear = mean(bottom k), Base = mean(all n), Bull = mean(top k),
                #         plus an explicit advisory warning stating exact sample size n.
                #     Otherwise (or with explicit --market-growth-base override), fall back
                #     to Path B (+/- spread around Base):
                #       1) explicit --growth-spread override (used as given, no clamp),
                #       2) historical revenue-growth sigma (raw, NOT capped),
                #       3) US EIA AEO Low/Reference/High band default (0.9%-1.6% ->
                #          half-width 0.35pp).
                #     No Bear floor / Bull cap: bear = base - spread, bull = base + spread.
                hist_sigma = _historical_growth_sigma(inc)
                hist_growth = _trailing_growth_trimmed_avg(inc, ticker_symbol=ticker_symbol)
                growth_flags = []
                spread = None
                if market_growth_base is not None or hist_growth is None:
                    if hist_growth is None and market_growth_base is None:
                        growth_flags.append(
                            "Sample-size advisory: fewer than 2 valid historical YoY earnings/revenue "
                            "growth rates available — fell back explicitly to Path B "
                            f"({growth_source}) without silent clamping"
                        )
                    if growth_spread is not None:
                        spread = growth_spread
                        spread_source = "explicit_spread_override"
                    elif hist_sigma > 0:
                        # Utilities' revenue sigma is inflated by weather/fuel pass-through
                        # noise (e.g., NEE ~20% from one spike year); the value is used raw
                        # but a SUGGESTED_SPREAD_MAX flag is raised instead of capping it.
                        spread = hist_sigma
                        spread_source = "historical_revenue_growth_sigma"
                        if spread > SUGGESTED_SPREAD_MAX:
                            growth_flags.append(
                                f"Bear/Bull spread {spread*100:.2f}pp exceeds suggested "
                                f"{SUGGESTED_SPREAD_MAX*100:.0f}pp ceiling (historical revenue sigma "
                                "inflated by weather/fuel pass-through noise) — value NOT clamped")
                    else:
                        # US EIA AEO electricity-demand band (0.9%-1.6%/yr) as the documented
                        # public scenario anchor; default spread = band half-width (0.35pp).
                        spread = EIA_AEO_BAND_HALF_WIDTH
                        spread_source = "eia_aeo_band_default"
                    bear_g = base_g - spread
                    bull_g = base_g + spread
                    growth_flags += _growth_advisory_flags(bear_g, base_g, bull_g)
                else:
                    # Raw trimmed-average Bear/Base/Bull from saved historical YoY rates
                    # with NO enforced clamps. Advisory flags only.
                    bear_g = hist_growth["bear"]
                    base_g = hist_growth["base"]
                    bull_g = hist_growth["bull"]
                    growth_source = f"trailing_{hist_growth['series']}_growth_trimmed_avg"
                    spread_source = f"trailing_{hist_growth['series']}_growth_trimmed_avg"
                    if hist_growth["n"] < HISTORICAL_GROWTH_TARGET_N:
                        k = hist_growth["k"]
                        n = hist_growth["n"]
                        skip_list = hist_growth.get("skipped_periods") or []
                        skip_note = f"; skipped: {', '.join(skip_list)}" if skip_list else ""
                        growth_flags.append(
                            f"Sample-size advisory: only n={n} of {HISTORICAL_GROWTH_TARGET_N} "
                            f"valid trailing 5-yr YoY {hist_growth['series']} growth rates available"
                            f"{skip_note}; applied trimmed-average split with k={k} "
                            f"(Bear=mean of bottom {k}, Base=mean of all {n}, Bull=mean of top {k}) "
                            "— no silent clamping"
                        )
                    growth_flags += _growth_advisory_flags(bear_g, base_g, bull_g)

                price_raw = info.get("currentPrice") or info.get("regularMarketPrice")
                if not price_raw or price_raw != price_raw:
                    raise ValueError("Market currentPrice / regularMarketPrice is missing or NaN; refusing to invent a price.")
                curr_price = float(price_raw)
                shares_raw = info.get("sharesOutstanding")
                if not shares_raw or shares_raw != shares_raw:
                    raise ValueError("Market sharesOutstanding is missing or NaN; refusing to invent share count.")
                shares_m = float(shares_raw) / 1e6
                mcap_raw = info.get("marketCap")
                if mcap_raw and mcap_raw == mcap_raw:
                    mcap_m = float(mcap_raw) / 1e6
                else:
                    mcap_m = curr_price * shares_m

                return {
                    "ticker": ticker_symbol,
                    "company_name": info.get("longName", ticker_symbol),
                    "source_mode": "live_yfinance_statements_and_TNX",
                    "retrieval_timestamp": retrieval_time,
                    "fiscal_period": fiscal_period,
                    "currency": "USD (in millions, except per-share data)",
                    "normalization_years": normalize_window,
                    "statement_basis": f"{ocf_n}/{capex_n} years averaged" if normalize_window > 1 else "latest fiscal year",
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
                    "beta": round(float(info.get("beta") or 0.55), 3),
                    "current_price": round(curr_price, 2),
                    "bank_target_low": round(float(info.get("targetLowPrice") or curr_price * 0.90), 2),
                    "bank_target_mean": round(float(info.get("targetMeanPrice") or curr_price * 1.08), 2),
                    "bank_target_high": round(float(info.get("targetHighPrice") or curr_price * 1.20), 2),
                    "tnx_current": round(tnx_curr, 4),
                    "tnx_52w_high": round(tnx_high, 4),
                    "tnx_52w_low": round(tnx_low, 4),
                    "erp_damodaran": 0.0450,
                    "growth_5yr_bear": round(bear_g, 4),
                    "growth_5yr_base": round(base_g, 4),
                    "growth_5yr_bull": round(bull_g, 4),
                }
        except Exception as exc:
            print(f"[INFO] Live yfinance extraction fell back to verified snapshot ({exc}).")

    if not offline_snapshot_path:
        # Resolve relative to the script location (repo root), not the caller's cwd,
        # so offline replay works from any working directory.
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        offline_snapshot_path = os.path.join(repo_root, "data", f"{ticker_symbol.lower()}_snapshot.json")
    if not os.path.exists(offline_snapshot_path):
        raise ValueError(
            f"Ticker {ticker_symbol}: offline snapshot file not found at {offline_snapshot_path}. "
            "Run a live fetch first (the run saves data/<ticker>_snapshot.json) or pass "
            "--offline-snapshot <path> (no company data is embedded in this script)."
        )
    with open(offline_snapshot_path, encoding="utf-8") as f:
        snap = json.load(f)

    # Preserve the saved run's own retrieval_timestamp / statement_basis / growth metadata.
    snap.setdefault("statement_basis", "saved run snapshot")
    snap.setdefault("growth_source", "verified_snapshot")
    snap.setdefault("spread_source", "verified_snapshot")
    snap.setdefault("historical_growth_sigma", 0.015)
    # Old snapshots may lack growth_flags: derive advisory flags from the stored
    # scenario growth values so offline reproductions show the same review notes.
    # Values are never changed (this path only ever reads growth_5yr_*).
    snap.setdefault("growth_flags", _growth_advisory_flags(
        float(snap.get("growth_5yr_bear", 0.010)),
        float(snap.get("growth_5yr_base", 0.020)),
        float(snap.get("growth_5yr_bull", 0.030))))
    snap["source_mode"] = "verified_run_snapshot (offline file)"
    snap["offline_loaded_at"] = retrieval_time
    # Preserve the snapshot's own normalization window (e.g., a 3-yr averaged run);
    # only default to the CLI window when the saved snapshot lacks the field.
    snap.setdefault("normalization_years", normalize_window)
    # Apply optional growth overrides (e.g., EIA AEO sector anchor) in offline mode too.
    # Values are used RAW with no enforced clamps; Bear/Bull = Base +/- spread with no
    # Bear floor / Bull cap. Spread chain mirrors the live path.
    if market_growth_base is not None or growth_spread is not None:
        # Spread chain first (mirrors the live path): explicit --growth-spread
        # -> saved revenue sigma (if real, not a legacy default) -> EIA AEO band.
        if growth_spread is not None:
            spread_override = growth_spread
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
            # Explicit Base override: used raw/unclamped and recorded for provenance.
            base_g_override = market_growth_base
            snap["growth_source"] = "explicit_market_growth_override"
            snap["market_growth_base_raw"] = round(base_g_override, 4)
        else:
            # Spread-only override: keep the snapshot's recorded Base growth (raw,
            # unclamped) and re-space Bear/Bull around it. Never zero the base.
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
    if snap["shares_outstanding"] <= 0 or snap["ufcf_0"] <= 0 or snap["current_price"] <= 0:
        raise ValueError("Validation Error: ufcf_0, shares_outstanding, and current_price must be > 0.")

    e_val = snap["market_cap"]
    d_val = snap["total_debt"]
    total_cap = e_val + d_val
    w_e = e_val / total_cap
    w_d = d_val / total_cap

    kd_pretax = snap["interest_expense"] / d_val if d_val > 0 else 0.045
    kd_after_tax_base = kd_pretax * (1.0 - snap["effective_tax_rate"])

    scenario_specs = [
        ("Bear", snap["tnx_52w_high"], kd_after_tax_base + 0.0050, snap["growth_5yr_bear"], 0.0150, snap["bank_target_low"], "Bank Low"),
        ("Base", snap["tnx_current"],  kd_after_tax_base,          snap["growth_5yr_base"], 0.0200, snap["bank_target_mean"], "Bank Mean"),
        ("Bull", snap["tnx_52w_low"],  kd_after_tax_base - 0.0025, snap["growth_5yr_bull"], 0.0250, snap["bank_target_high"], "Bank High"),
    ]

    results = {}
    for name, rf, kd_at, g_5yr, g_term, bank_target, bank_label in scenario_specs:
        ke = rf + snap["beta"] * snap["erp_damodaran"]
        wacc = (w_e * ke) + (w_d * kd_at)

        if wacc <= g_term:
            raise ValueError(f"Financial Constraint Violation in {name}: WACC ({wacc:.4f}) <= g_term ({g_term:.4f}).")

        # 5-Step Unlevered DCF Calculation
        ufcfs = [snap["ufcf_0"] * ((1.0 + g_5yr) ** t) for t in range(1, 6)]
        pv_ufcfs = [ufcfs[t - 1] / ((1.0 + wacc) ** t) for t in range(1, 6)]
        sum_pv_ufcf = sum(pv_ufcfs)

        tv_5 = (ufcfs[-1] * (1.0 + g_term)) / (wacc - g_term)
        pv_tv = tv_5 / ((1.0 + wacc) ** 5)

        ev = sum_pv_ufcf + pv_tv
        implied_equity = ev + snap["cash"] - snap["total_debt"]
        is_nm = implied_equity <= 0
        raw_intrinsic_price = implied_equity / snap["shares_outstanding"]
        price_status = "N/M" if is_nm else "OK"

        if is_nm:
            reported_price = "N/M"
            upside_vs_market_pct = None
            gap_vs_bank_pct = None
            verdict = "N/M (EV < Debt)" if ev < snap["total_debt"] else "N/M (EV + Cash <= Debt)"
        else:
            reported_price = raw_intrinsic_price
            upside_vs_market_pct = ((raw_intrinsic_price / snap["current_price"]) - 1.0) * 100.0
            gap_vs_bank_pct = ((raw_intrinsic_price / bank_target) - 1.0) * 100.0
            verdict = "Undervalued" if raw_intrinsic_price >= snap["current_price"] else "Overvalued"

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
            "bank_target": bank_target,
            "bank_label": bank_label,
            "upside_vs_market_pct": upside_vs_market_pct,
            "gap_vs_bank_pct": gap_vs_bank_pct,
            "verdict": verdict,
        }

    return {"weights": {"w_e": w_e, "w_d": w_d, "kd_pretax": kd_pretax}, "scenarios": results}


def build_sensitivity_table(snap: dict, calc: dict, wacc_grid_pp=None, g_term_grid=None) -> dict:
    """Builds a WACC x terminal-growth sensitivity grid of intrinsic share price.

    Uses the Base-scenario 5-yr UFCF growth and UFCF_0 as fixed inputs, then varies
    WACC (rows) and terminal growth g (columns). Cells are DCF intrinsic prices ($),
    None when WACC <= terminal g, or 'N/M' when EV + Cash - Total Debt <= 0.
    Returns grid labels plus the matrix, with the Base (WACC, g) cell marked.
    """
    base = calc["scenarios"]["Base"]
    wacc_base = base["wacc"]
    g_5yr = base["g_5yr"]
    ufcf_0 = float(snap["ufcf_0"])
    cash = float(snap["cash"])
    debt = float(snap["total_debt"])
    shares = float(snap["shares_outstanding"])

    if wacc_grid_pp is None:
        wacc_grid_pp = [-1.00, -0.50, 0.00, +0.50, +1.00]  # pp around Base WACC
    if g_term_grid is None:
        g_term_grid = [0.010, 0.015, 0.020, 0.025, 0.030]  # terminal growth rates

    rows_wacc = [wacc_base + pp / 100.0 for pp in wacc_grid_pp]
    cols_g = list(g_term_grid)

    matrix = []
    for wacc in rows_wacc:
        row = []
        for g_term in cols_g:
            if wacc <= g_term:
                row.append(None)  # invalid: WACC must exceed terminal growth
                continue
            # 5-Step Unlevered DCF at (wacc, g_term), same formula as compute_wacc_and_ufcf_dcf
            ufcfs = [ufcf_0 * ((1.0 + g_5yr) ** t) for t in range(1, 6)]
            pv_ufcfs = [ufcfs[t - 1] / ((1.0 + wacc) ** t) for t in range(1, 6)]
            sum_pv_ufcf = sum(pv_ufcfs)
            tv_5 = (ufcfs[-1] * (1.0 + g_term)) / (wacc - g_term)
            pv_tv = tv_5 / ((1.0 + wacc) ** 5)
            ev = sum_pv_ufcf + pv_tv
            equity_val = ev + cash - debt
            if equity_val <= 0:
                row.append("N/M")  # EV + Cash - Total Debt <= 0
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


def _verification_md_lines(verification: dict, snapshot_path: str) -> list:
    """Standard Section 6 body (Markdown): outcome, reported vs recomputed vs diff
    comparison table, growth provenance, non-fatal warnings, manual re-run command."""
    ok = verification.get("exit_code", 1) == 0 and verification.get("outcome", "FAIL") == "PASS"
    summary = verification.get("summary", "")
    lines = [f"- **Verification outcome ({'PASS' if ok else 'FAIL'}):** `{summary}`"]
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
        gp_status = "PASS" if gp.get("pass") else "FAIL"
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
        f"- Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot {snapshot_path}` "
        "to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic."
    )
    return lines


def _verification_html(verification: dict, snapshot_path: str) -> str:
    """Standard Section 6 body (HTML): outcome, comparison table, provenance, warnings."""
    ok = verification.get("exit_code", 1) == 0 and verification.get("outcome", "FAIL") == "PASS"
    summary = html.escape(str(verification.get("summary", "")))
    parts = [f"<p><strong>Verification outcome ({'PASS' if ok else 'FAIL'}):</strong> <code>{summary}</code></p>"]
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
        gp_status = "PASS" if gp.get("pass") else "FAIL"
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
        f"<p>Re-run it manually with <code>python3 scripts/dcf_verification_script.py "
        f"--snapshot {html.escape(snapshot_path)}</code> to independently verify UFCF_0, bottom-up WACC, "
        "and Base Case DCF arithmetic.</p>"
    )
    return "".join(parts)


def _fmt_usd(v: float) -> str:
    """Format a USD dollar figure cleanly (e.g., $1,768.22 or -$2,749.99)."""
    return f"-${abs(v):,.2f}" if v < 0 else f"${v:,.2f}"


def _scenario_is_nm(r: dict) -> bool:
    """True when a scenario has non-positive implied equity (report N/M)."""
    return bool(
        r.get("is_nm")
        or r.get("equity_negative")
        or r.get("price_status") == "N/M"
        or r.get("reported_price") == "N/M"
        or r.get("intrinsic_price") == "N/M"
    )


def _nm_scenario_label(r: dict, total_debt: float) -> str:
    """Compact display label for an N/M scenario price cell."""
    return "N/M (EV < Debt)" if float(r["enterprise_value"]) < float(total_debt) else "N/M (EV + Cash <= Debt)"


def _nm_advisory_details(snap: dict, sc: dict) -> Optional[dict]:
    """Build structured advisory text when any scenario has EV + Cash - Total Debt <= 0.
    Cites exact EV vs. Total Debt figures and explicitly notes if elevated CapEx
    (CapEx > OCF) is depressing UFCF_0 and terminal value."""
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
    """Plain-text summary of the saved historical growth series (trimmed average or legacy),
    explicitly labeling any SEC EDGAR 10-K XBRL supplement and skipped loss-year periods."""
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
        sec_added = hist.get("sec_edgar_years_added") or []
        if sec_added:
            text += (
                f" | SEC EDGAR 10-K supplement (CIK {hist.get('sec_edgar_cik')}, "
                f"{hist.get('sec_edgar_tag')}): backfilled {', '.join(sec_added)}"
            )
        skipped = hist.get("skipped_periods") or []
        if skipped:
            text += f" | Skipped non-positive/non-consecutive transitions: {', '.join(skipped)}"
        return text
    return ""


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

    # Prominent fallback-usage notes: every non-primary input source must be visible
    # in the report instead of being silently assumed.
    fallback_lines = []
    if snap.get("growth_source") == "eia_aeo_market_growth_fallback":
        fallback_lines.append(
            "- ⚠️ **US EIA AEO fallback applied:** yfinance analyst earnings growth was unavailable, "
            "so Base 5-yr growth uses the EIA AEO Reference-case electricity-demand anchor "
            f"({EIA_AEO_GROWTH_REFERENCE*100:.1f}%, used raw/unclamped; band Low "
            f"{EIA_AEO_GROWTH_LOW*100:.1f}% – High {EIA_AEO_GROWTH_HIGH*100:.1f}%). "
            "Refresh by fetching the current EIA AEO figure and passing `--market-growth-base <rate>`."
        )
    if snap.get("spread_source") == "eia_aeo_band_default":
        fallback_lines.append(
            "- ⚠️ **US EIA AEO band spread applied (default):** no `--growth-spread` override and no "
            "usable historical revenue-growth sigma (fewer than 3 usable years), so Bear/Bull use the "
            f"US EIA AEO electricity-demand band (Low {EIA_AEO_GROWTH_LOW*100:.1f}% – High "
            f"{EIA_AEO_GROWTH_HIGH*100:.1f}%/yr) half-width {EIA_AEO_BAND_HALF_WIDTH*100:.2f}pp around Base. "
            "Pass `--growth-spread <rate>` to override."
        )
    if float(snap.get("total_debt", 0.0)) <= 0:
        fallback_lines.append(
            "- ⚠️ **Pre-tax cost of debt assumed 4.50%:** Total Debt is missing/zero, so "
            "Interest Expense / Total Debt is unavailable; `kd_pretax` uses the fixed 4.50% "
            "default. Verify the balance-sheet data."
        )

    lines = [
        f"# Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: {snap['company_name']} ({snap['ticker']})",
        "",
        "## 1. Statement Extraction & Unlevered FCF (UFCF) Derivation",
        f"- **Data Source Mode:** `{snap['source_mode']}`",
        f"- **Statement Basis:** `{snap.get('statement_basis', 'saved run snapshot')}` | Fiscal Period `{snap['fiscal_period']}` | Retrieved `{snap['retrieval_timestamp']}`",
        f"- **Saved Audit Snapshot:** `{snapshot_path}` ({snap['currency']})",
        f"- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`{_fmt_usd(snap['operating_cash_flow'])}M`) - CapEx (`{_fmt_usd(snap['capex'])}M`) = Levered FCF (`{_fmt_usd(snap['levered_fcf_0'])}M`) + After-Tax Interest Add-Back (`{_fmt_usd(snap['after_tax_interest_addback'])}M`) = **Baseline UFCF_0 = `{_fmt_usd(snap['ufcf_0'])}M`**",
        f"- **Balance Sheet & Capital Structure:** Cash = `{_fmt_usd(snap['cash'])}M` | Total Debt = `{_fmt_usd(snap['total_debt'])}M` ({w['w_d']*100:.1f}% weight) | Market Cap = `{_fmt_usd(snap['market_cap'])}M` ({w['w_e']*100:.1f}% weight) | Diluted Shares = `{snap['shares_outstanding']:,.2f}M`",
        f"- **Institutional WACC Inputs:** Beta = `{snap['beta']:.2f}` | NYU Stern Implied ERP = `{snap['erp_damodaran']*100:.2f}%` | Pre-tax Cost of Debt = `{w['kd_pretax']*100:.2f}%` | Effective Tax Rate = `{snap['effective_tax_rate']*100:.2f}%`",
        f"- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `{snap['tnx_current']*100:.2f}%` (Base) | 52W High = `{snap['tnx_52w_high']*100:.2f}%` (Bear) | 52W Low = `{snap['tnx_52w_low']*100:.2f}%` (Bull)",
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
        if _scenario_is_nm(r):
            nm_lbl = _nm_scenario_label(r, snap["total_debt"])
            price_cell = f"**{nm_lbl}**"
            verdict_cell = "N/M"
            gap_cell = "N/M"
        else:
            price_cell = f"**{_fmt_usd(float(r['intrinsic_price']))}**"
            verdict_cell = f"{r['verdict']} ({r['upside_vs_market_pct']:+.2f}%)"
            gap_cell = f"{r['gap_vs_bank_pct']:+.2f}%"
        lines.append(
            f"| **{name}** | {r['wacc']*100:.2f}% | {r['g_5yr']*100:.2f}% | {r['g_term']*100:.2f}% | "
            f"{_fmt_usd(r['enterprise_value'])} | {price_cell} | {_fmt_usd(snap['current_price'])} | "
            f"{verdict_cell} | {_fmt_usd(r['bank_target'])} ({r['bank_label']}) | {gap_cell} |"
        )

    lines.append("")
    lines.append(
        "- **Table Notes (`N/M` & Bank Target Source):** `N/M` = **Not Meaningful** — displayed for per-share equity price, implied upside/downside, and gap vs. bank whenever raw `Implied Equity = EV + Cash − Total Debt ≤ 0` (exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever `WACC ≤ terminal g` or `EV + Cash − Total Debt ≤ 0`. **Wall Street Bank Targets** (Bank Low / Mean / High) are extracted from Yahoo Finance via `yfinance` (`ticker.info`: `targetLowPrice`, `targetMeanPrice`, `targetHighPrice`), representing anonymous aggregated 12-month sell-side analyst consensus across covering brokerages."
    )

    nm_adv = _nm_advisory_details(snap, sc)
    if nm_adv:
        lines.append(
            f"- ⚠️ **Equity Bridge Advisory Flag (`N/M` in {', '.join(nm_adv['scenarios'])}):** "
            + " | ".join(nm_adv["bridges"])
            + f". {nm_adv['capex_note']} {nm_adv['policy_note']}"
        )

    # Section 3: WACC x Terminal-Growth Sensitivity Table (intrinsic price)
    if sensitivity is not None:
        lines.extend([
            "",
            "## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)",
            f"- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `{sensitivity['base_g_5yr']*100:.2f}%`, UFCF_0 = `{_fmt_usd(snap['ufcf_0'])}M`, Cash = `{_fmt_usd(snap['cash'])}M`, Total Debt = `{_fmt_usd(snap['total_debt'])}M`, Shares = `{snap['shares_outstanding']:,.2f}M`. Base WACC = `{sensitivity['base_wacc']*100:.2f}%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = not meaningful (`WACC ≤ terminal g`, or `EV + Cash − Total Debt ≤ 0`).",
        ])
        g_labels = sensitivity["g_term_labels"]
        header = "| WACC (pp vs Base) | " + " | ".join(f"g = {g*100:.1f}%" for g in g_labels) + " |"
        sep = "| :--- | " + " | ".join([":---:"] * len(g_labels)) + " |"
        lines.append(header)
        lines.append(sep)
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
        s4_md = [
            f"- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = {_fmt_usd(snap['ufcf_0'])}M`), a derived Base WACC of `{base['wacc']*100:.2f}%`, and 5-year growth of `{base['g_5yr']*100:.2f}%`, {snap['ticker']}'s Base Enterprise Value is **{_fmt_usd(base['enterprise_value'])}M**. After adding Cash (`{_fmt_usd(snap['cash'])}M`) and deducting Total Debt (`{_fmt_usd(snap['total_debt'])}M`), raw Implied Equity is `{_fmt_usd(base_eq)}M` (`<= 0`), so Intrinsic Share Price and Implied Upside/Downside vs. the current market price (**{_fmt_usd(snap['current_price'])}**) are reported as **{base_nm_lbl}** rather than a negative share price.",
            f"- **Comparison with Wall Street Bank Targets:** Because Base Implied Equity is non-positive (Intrinsic Share Price = **N/M**), the percentage gap vs. the Wall Street Bank Consensus Mean Target (**{_fmt_usd(base['bank_target'])}**) is reported as **N/M**. Adding back after-tax interest (`{_fmt_usd(snap['after_tax_interest_addback'])}M`) avoids double-counting debt service when Total Debt (`{_fmt_usd(snap['total_debt'])}M`) is deducted in the Enterprise-to-Equity bridge.",
        ]
    else:
        s4_md = [
            f"- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = {_fmt_usd(snap['ufcf_0'])}M`), a derived Base WACC of `{base['wacc']*100:.2f}%`, and 5-year growth of `{base['g_5yr']*100:.2f}%`, {snap['ticker']}'s intrinsic share price is **{_fmt_usd(float(base['intrinsic_price']))}** compared to the current market price of **{_fmt_usd(snap['current_price'])}** ({base['verdict']} by `{base['upside_vs_market_pct']:+.2f}%`).",
            f"- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **{_fmt_usd(float(base['intrinsic_price']))}** is within `{base['gap_vs_bank_pct']:+.2f}%` of the Wall Street Bank Consensus Mean Target (**{_fmt_usd(base['bank_target'])}**). Adding back after-tax interest (`{_fmt_usd(snap['after_tax_interest_addback'])}M`) avoids double-counting debt service when Total Debt (`{_fmt_usd(snap['total_debt'])}M`) is deducted in the Enterprise-to-Equity bridge.",
        ]

    lines.extend([
        "",
        "## 4. Analytical Observation & Benchmark Comparison",
        *s4_md,
        "",
        "## 5. Model Limitations",
        f"1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = {_fmt_usd(snap['total_debt'])}M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.",
        "2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.",
        "3. **Non-Meaningful Valuation When Total Debt Exceeds DCF Enterprise Value + Cash (`EV + Cash <= Total Debt`):** Because an Unlevered DCF bridges to equity via `Implied Equity = EV + Cash − Total Debt`, it cannot generate a meaningful per-share equity valuation whenever Total Debt exceeds DCF Enterprise Value plus Cash (equivalently, `Net Debt >= EV`). In capital-intensive utilities where heavy CapEx (`CapEx > OCF`) depresses baseline `UFCF_0`, DCF `EV` can fall below Total Debt even for solvent companies; the skill reports `N/M` rather than a negative price or `$0.00` clamp, and should be supplemented with regulated-utility metrics (e.g., forward P/E or DDM).",
    ])

    if nm_adv:
        lines.append(
            f"4. **Negative Implied Equity / `N/M` Advisory ({', '.join(nm_adv['scenarios'])}):** "
            + "; ".join(nm_adv["bridges"])
            + f". {nm_adv['capex_note']} {nm_adv['policy_note']}"
        )

    lines.extend([
        "",
        "## 6. Verification Status",
    ])
    if verification:
        lines.extend(_verification_md_lines(verification, snapshot_path))
    else:
        lines.append(
            f"- The workflow automatically runs the independent verifier on the saved snapshot after every run. Re-run it manually with `python3 scripts/dcf_verification_script.py --snapshot {snapshot_path}` to independently verify UFCF_0, bottom-up WACC, and Base Case DCF arithmetic."
        )

    os.makedirs(os.path.dirname(os.path.abspath(report_path)), exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def write_html_report(snap: dict, calc: dict, snapshot_path: str, report_path: str,
                      sensitivity: dict = None, verification: dict = None) -> None:
    """Writes a self-contained HTML valuation report (same data, inline CSS only).

    Mirrors the Markdown report's sections (UFCF derivation, scenario table, sensitivity
    grid, observation, limitations, verification) without parsing Markdown text, so both
    outputs always agree with the snapshot data. No external assets are referenced.
    """
    import html as _html

    w = calc["weights"]
    sc = calc["scenarios"]

    def esc(v) -> str:
        return _html.escape(str(v))

    def pct(v: float) -> str:
        return f"{v * 100:.2f}%"

    def usd(v: float) -> str:
        return _fmt_usd(float(v))

    # --- Section 1 bullets (mirror the Markdown writer's content) ---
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

    flag_lines = []
    for fl in (snap.get("growth_flags") or []):
        flag_lines.append(f"<li class='warn'>⚠️ <code>{esc(fl)}</code></li>")

    fallback_lines = []
    if snap.get("growth_source") == "eia_aeo_market_growth_fallback":
        fallback_lines.append(
            f"<li class='warn'>⚠️ <strong>US EIA AEO fallback applied:</strong> yfinance analyst earnings "
            f"growth was unavailable, so Base 5-yr growth uses the EIA AEO Reference-case "
            f"electricity-demand anchor ({EIA_AEO_GROWTH_REFERENCE * 100:.1f}%, used raw/unclamped; band "
            f"Low {EIA_AEO_GROWTH_LOW * 100:.1f}% – High {EIA_AEO_GROWTH_HIGH * 100:.1f}%). Refresh by "
            f"fetching the current EIA AEO figure and passing <code>--market-growth-base &lt;rate&gt;</code>.</li>"
        )
    if snap.get("spread_source") == "eia_aeo_band_default":
        fallback_lines.append(
            f"<li class='warn'>⚠️ <strong>US EIA AEO band spread applied (default):</strong> no "
            f"<code>--growth-spread</code> override and no usable historical revenue-growth sigma "
            f"(fewer than 3 usable years), so Bear/Bull use the US EIA AEO electricity-demand band "
            f"(Low {EIA_AEO_GROWTH_LOW * 100:.1f}% – High {EIA_AEO_GROWTH_HIGH * 100:.1f}%/yr) half-width "
            f"{EIA_AEO_BAND_HALF_WIDTH * 100:.2f}pp around Base. Pass "
            f"<code>--growth-spread &lt;rate&gt;</code> to override.</li>"
        )
    if float(snap.get("total_debt", 0.0)) <= 0:
        fallback_lines.append(
            "<li class='warn'>⚠️ <strong>Pre-tax cost of debt assumed 4.50%:</strong> Total Debt is "
            "missing/zero, so Interest Expense / Total Debt is unavailable; <code>kd_pretax</code> uses "
            "the fixed 4.50% default. Verify the balance-sheet data.</li>"
        )

    s1_items = [
        f"<li><strong>Data Source Mode:</strong> <code>{esc(snap['source_mode'])}</code></li>",
        f"<li><strong>Statement Basis:</strong> <code>{esc(snap.get('statement_basis', 'saved run snapshot'))}</code> "
        f"| Fiscal Period <code>{esc(snap['fiscal_period'])}</code> | Retrieved <code>{esc(snap['retrieval_timestamp'])}</code></li>",
        f"<li><strong>Saved Audit Snapshot:</strong> <code>{esc(snapshot_path)}</code> ({esc(snap['currency'])})</li>",
        f"<li><strong>Unlevered Free Cash Flow (UFCF_0) Derivation:</strong> Operating Cash Flow "
        f"(<code>{usd(snap['operating_cash_flow'])}M</code>) - CapEx (<code>{usd(snap['capex'])}M</code>) = "
        f"Levered FCF (<code>{usd(snap['levered_fcf_0'])}M</code>) + After-Tax Interest Add-Back "
        f"(<code>{usd(snap['after_tax_interest_addback'])}M</code>) = "
        f"<strong>Baseline UFCF_0 = <code>{usd(snap['ufcf_0'])}M</code></strong></li>",
        f"<li><strong>Balance Sheet &amp; Capital Structure:</strong> Cash = <code>{usd(snap['cash'])}M</code> | "
        f"Total Debt = <code>{usd(snap['total_debt'])}M</code> ({w['w_d'] * 100:.1f}% weight) | "
        f"Market Cap = <code>{usd(snap['market_cap'])}M</code> ({w['w_e'] * 100:.1f}% weight) | "
        f"Diluted Shares = <code>{snap['shares_outstanding']:,.2f}M</code></li>",
        f"<li><strong>Institutional WACC Inputs:</strong> Beta = <code>{snap['beta']:.2f}</code> | "
        f"NYU Stern Implied ERP = <code>{pct(snap['erp_damodaran'])}</code> | Pre-tax Cost of Debt = "
        f"<code>{pct(w['kd_pretax'])}</code> | Effective Tax Rate = <code>{pct(snap['effective_tax_rate'])}</code></li>",
        f"<li><strong>10-Year US Treasury (^TNX) Benchmarks:</strong> Current = <code>{pct(snap['tnx_current'])}</code> "
        f"(Base) | 52W High = <code>{pct(snap['tnx_52w_high'])}</code> (Bear) | 52W Low = "
        f"<code>{pct(snap['tnx_52w_low'])}</code> (Bull)</li>",
        growth_line,
    ]

    # --- Section 2: scenario table ---
    s2_rows = []
    for name in ["Bear", "Base", "Bull"]:
        r = sc[name]
        if _scenario_is_nm(r):
            nm_lbl = esc(_nm_scenario_label(r, snap["total_debt"]))
            s2_rows.append(
                f"<tr><td><strong>{name}</strong></td><td>{pct(r['wacc'])}</td><td>{pct(r['g_5yr'])}</td>"
                f"<td>{pct(r['g_term'])}</td><td>{usd(r['enterprise_value'])}</td>"
                f"<td class='nm'><strong>{nm_lbl}</strong></td>"
                f"<td>{usd(snap['current_price'])}</td>"
                f"<td class='nm'>N/M</td>"
                f"<td>{usd(r['bank_target'])} ({esc(r['bank_label'])})</td>"
                f"<td class='nm'>N/M</td></tr>"
            )
        else:
            price_val = float(r["intrinsic_price"])
            cls = "up" if price_val >= snap["current_price"] else "down"
            s2_rows.append(
                f"<tr><td><strong>{name}</strong></td><td>{pct(r['wacc'])}</td><td>{pct(r['g_5yr'])}</td>"
                f"<td>{pct(r['g_term'])}</td><td>{usd(r['enterprise_value'])}</td>"
                f"<td class='{cls}'><strong>{usd(price_val)}</strong></td>"
                f"<td>{usd(snap['current_price'])}</td>"
                f"<td class='{cls}'>{esc(r['verdict'])} ({r['upside_vs_market_pct']:+.2f}%)</td>"
                f"<td>{usd(r['bank_target'])} ({esc(r['bank_label'])})</td>"
                f"<td>{r['gap_vs_bank_pct']:+.2f}%</td></tr>"
            )

    s2_note_html = (
        "<p class='muted'><strong>Table Notes (<code>N/M</code> &amp; Bank Target Source):</strong> "
        "<span class='nm'>N/M</span> = <strong>Not Meaningful</strong> — displayed for per-share equity price, "
        "implied upside/downside, and gap vs. bank whenever raw <code>Implied Equity = EV + Cash − Total Debt ≤ 0</code> "
        "(exact Enterprise Value is still reported), and in Section 3 sensitivity cells whenever "
        "<code>WACC ≤ terminal g</code> or <code>EV + Cash − Total Debt ≤ 0</code>. "
        "<strong>Wall Street Bank Targets</strong> (Bank Low / Mean / High) are extracted from Yahoo Finance via "
        "<code>yfinance</code> (<code>ticker.info</code>: <code>targetLowPrice</code>, <code>targetMeanPrice</code>, "
        "<code>targetHighPrice</code>), representing anonymous aggregated 12-month sell-side analyst consensus across covering brokerages.</p>"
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

    # --- Section 3: sensitivity table ---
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
            f"<p><strong>Comparison with Wall Street Bank Targets:</strong> Because Base Implied Equity is "
            f"non-positive (Intrinsic Share Price = <strong>N/M</strong>), the percentage gap vs. the Wall Street "
            f"Bank Consensus Mean Target (<strong>{usd(base['bank_target'])}</strong>) is reported as "
            f"<strong>N/M</strong>. Adding back after-tax interest (<code>{usd(snap['after_tax_interest_addback'])}M</code>) "
            f"avoids double-counting debt service when Total Debt (<code>{usd(snap['total_debt'])}M</code>) is "
            f"deducted in the Enterprise-to-Equity bridge.</p>"
        )
    else:
        base_p = float(base["intrinsic_price"])
        s4_html = (
            f"<p><strong>Base Case Valuation vs. Market:</strong> Using true Unlevered Free Cash Flow "
            f"(<code>UFCF_0 = {usd(snap['ufcf_0'])}M</code>), a derived Base WACC of "
            f"<code>{pct(base['wacc'])}</code>, and 5-year growth of <code>{pct(base['g_5yr'])}</code>, "
            f"{esc(snap['ticker'])}'s intrinsic share price is <strong>{usd(base_p)}</strong> "
            f"compared to the current market price of <strong>{usd(snap['current_price'])}</strong> "
            f"({esc(base['verdict'])} by <code>{base['upside_vs_market_pct']:+.2f}%</code>).</p>"
            f"<p><strong>Comparison with Wall Street Bank Targets:</strong> The Base Unlevered DCF value of "
            f"<strong>{usd(base_p)}</strong> is within <code>{base['gap_vs_bank_pct']:+.2f}%</code> "
            f"of the Wall Street Bank Consensus Mean Target (<strong>{usd(base['bank_target'])}</strong>). "
            f"Adding back after-tax interest (<code>{usd(snap['after_tax_interest_addback'])}M</code>) avoids "
            f"double-counting debt service when Total Debt (<code>{usd(snap['total_debt'])}M</code>) is deducted "
            f"in the Enterprise-to-Equity bridge.</p>"
        )

    s5_items = [
        f"<li><strong>Terminal Value Sensitivity &amp; Leverage:</strong> Because utilities carry substantial "
        f"regulated debt (<code>Total Debt = {usd(snap['total_debt'])}M</code>), small shifts in the 10-Year "
        f"US Treasury yield (^TNX) and WACC produce large percentage swings in Equity Value.</li>",
        "<li><strong>CapEx Cycle Normalization:</strong> Utility capital expenditure schedules fluctuate across "
        "regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles "
        "and cannot guarantee future market performance.</li>",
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
            f"every run. Re-run it manually with <code>python3 scripts/dcf_verification_script.py "
            f"--snapshot {esc(snapshot_path)}</code> to independently verify UFCF_0, bottom-up WACC, "
            f"and Base Case DCF arithmetic.</p>"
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
                        help="Path to a saved snapshot JSON file for offline mode (default: data/<ticker>_snapshot.json)")
    parser.add_argument("--normalize-window", type=int, default=1,
                        help="Number of fiscal years to average for OCF/CapEx (default 1 = latest year; 3 recommended for utilities to smooth CapEx cycles)")
    parser.add_argument("--market-growth-base", type=float, default=None,
                        help="Optional decimal override for Base 5-yr growth (e.g., 0.013 for EIA AEO 1.3%% electricity-demand anchor; 0.0 = flat); used as given with NO clamp; default = historical trimmed-average / analyst consensus")
    parser.add_argument("--growth-spread", type=float, default=None,
                        help="Optional decimal override for Bear/Bull spread around Base growth (e.g., 0.004 for EIA AEO 0.9%%-1.6%% band); used as given with NO clamp; default = historical revenue-growth sigma, else EIA AEO band half-width")
    args = parser.parse_args()

    try:
        snap = extract_live_or_fallback(args.ticker, force_offline=args.offline,
                                        normalize_window=max(1, args.normalize_window),
                                        market_growth_base=args.market_growth_base,
                                        growth_spread=args.growth_spread,
                                        offline_snapshot_path=args.offline_snapshot)
        calc = compute_wacc_and_ufcf_dcf(snap)
        snap["calculated_outputs"] = calc
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)

    sensitivity = build_sensitivity_table(snap, calc)
    snap["calculated_outputs"]["sensitivity_table"] = sensitivity

    os.makedirs(os.path.dirname(os.path.abspath(args.snapshot_out)), exist_ok=True)
    with open(args.snapshot_out, "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2)

    # Automatically run the independent verifier on the snapshot just written, BEFORE
    # writing the reports, so Section 6 can embed the actual result (reported vs
    # recomputed vs diff). It is kept as a separate subprocess (separate script,
    # separate process) so the check stays a genuinely independent second
    # implementation: it re-reads the saved JSON snapshot from disk and re-derives
    # UFCF_0 / WACC / EV / Implied Equity / Price, rather than trusting this process's
    # in-memory results. The workflow exits non-zero if verification fails.
    verifier_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dcf_verification_script.py")
    verification = None
    verify_result = None
    fd, verify_json_path = tempfile.mkstemp(suffix=".json", prefix="dcf_verify_")
    os.close(fd)
    try:
        print("\n[VERIFY] Running independent verification on saved snapshot...")
        verify_result = subprocess.run(
            [sys.executable, verifier_path, "--snapshot", args.snapshot_out, "--json-out", verify_json_path],
            check=False,
        )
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
    print(f"[SUCCESS] Ticker: {snap['ticker']} | Saved Snapshot: {args.snapshot_out} | Saved Report: {args.report_out}" +
          (f" | Saved HTML: {args.html_out}" if args.html_out else ""))
    print(f"[SUMMARY] UFCF_0: {_fmt_usd(snap['ufcf_0'])}M | Base WACC: {base['wacc']*100:.2f}% | Base EV: {_fmt_usd(base['enterprise_value'])}M | Base Intrinsic Price: {base_price_str} | Bank Mean Target: {_fmt_usd(base['bank_target'])}")
    growth_flags = snap.get("growth_flags") or []
    if growth_flags:
        print("[FLAG] Growth advisory (values NOT clamped): " + " | ".join(growth_flags))


if __name__ == "__main__":
    main()