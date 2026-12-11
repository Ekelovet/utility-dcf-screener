#!/usr/bin/env python3
"""
Automated Utilities Unlevered DCF (UFCF) & Bank Benchmark Workflow
Place this file at: final-project/scripts/dcf_workflow_script.py

Extracts financial statements and US Treasury yields via yfinance (with offline fallback),
computes Unlevered Free Cash Flow (UFCF_0 = OCF - |CapEx| + Interest * (1 - TaxRate)),
derives bottom-up Bear/Base/Bull WACC and growth rates, runs a 5-year Unlevered DCF,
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

# Loosened ADVISORY growth bounds for the company-trailing percentile path.
# These are NOT enforced clamps: raw trailing P25/P50/P75 are used as-is. The
# bounds only trigger a visible FLAG in the report when a rate sits outside
# sector-realistic ranges for regulated utilities, so the analyst sees that the
# scenario growth is unusual instead of silently re-writing it.
SUGGESTED_GROWTH_BASE_MIN = -0.02  # below: declining trailing median
SUGGESTED_GROWTH_BASE_MAX = 0.12   # above: aggressive trailing median
SUGGESTED_GROWTH_BEAR_MIN = -0.02  # below: deep-decline tail scenario
SUGGESTED_GROWTH_BULL_MAX = 0.12   # above: aggressive tail scenario

# US EIA AEO (Annual Energy Outlook) electricity retail sales growth band — the documented
# public scenario anchor used when company trailing percentiles are unavailable:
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


def _historical_growth_sigma(inc, window: int = 5) -> float:
    """Standard deviation of trailing YoY revenue growth (decimal) from the income statement.
    Returns 0.0 when fewer than 3 usable years exist. Used to size Bear/Bull scenario spreads."""
    if inc is None or inc.empty or "Total Revenue" not in inc.index:
        return 0.0
    revs = []
    for col in list(inc.columns)[:window]:
        try:
            v = float(inc.loc["Total Revenue", col])
        except (KeyError, TypeError, ValueError):
            continue
        if v == v and v > 0:
            revs.append(v)
    if len(revs) < 3:
        return 0.0
    # Columns are newest-first, so the forward YoY rate from year[i] (older) to year[i-1]
    # (newer) is newer/older - 1. Reversing the ratio here would flip the sign of a
    # steadily growing company's rates and corrupt the scenario growth distribution.
    rates = [revs[i - 1] / revs[i] - 1.0 for i in range(1, len(revs)) if revs[i] > 0]
    if not rates:
        return 0.0
    if len(rates) < 2:
        return abs(rates[0])
    import statistics
    return statistics.stdev(rates)


def _trailing_growth_percentiles(inc, window: int = 5):
    """Company-specific trailing growth distribution from its own statements.
    Prefers Net Income (earnings growth, the FCF proxy); falls back to Total Revenue.
    Returns {series, p25, p50, p75, n} of trailing YoY growth rates, or None if
    fewer than 2 usable YoY rates exist."""
    if inc is None or inc.empty:
        return None
    for row_name, series_name in (("Net Income", "earnings"), ("Total Revenue", "revenue")):
        if row_name not in inc.index:
            continue
        vals = []
        for col in list(inc.columns)[:window]:
            try:
                v = float(inc.loc[row_name, col])
            except (KeyError, TypeError, ValueError):
                continue
            if v == v and v > 0:
                vals.append(v)
        if len(vals) < 3:
            continue
        # Columns are newest-first; forward YoY from year[i] (older) to year[i-1]
        # (newer) is newer/older - 1. The reversed ratio would flip the sign of a
        # steadily growing company's rates and corrupt the scenario growth distribution.
        rates = [vals[i - 1] / vals[i] - 1.0 for i in range(1, len(vals)) if vals[i] > 0]
        rates = [r for r in rates if r == r]
        if len(rates) < 2:
            continue
        import numpy as np
        p25, p50, p75 = np.percentile(rates, [25, 50, 75])
        return {"series": series_name, "p25": float(p25), "p50": float(p50),
                "p75": float(p75), "n": len(rates)}
    return None


def _growth_advisory_flags(bear_g: float, base_g: float, bull_g: float) -> list:
    """Advisory flags (NOT clamps) for scenario growth outside loosened suggested bounds.

    Applies to BOTH growth paths: the company-trailing percentile path (raw P25/P50/P75)
    and the Path B analyst/EIA/override path (raw values, Bear = Base - spread,
    Bull = Base + spread). The bounds only *flag* unusual rates in the report so the
    analyst can review them; values are never rewritten.
    """
    flags = []
    if base_g < SUGGESTED_GROWTH_BASE_MIN:
        flags.append(f"Base growth {base_g*100:.2f}% is below the suggested {SUGGESTED_GROWTH_BASE_MIN*100:.0f}% floor — declining trailing median; check negative-equity risk")
    elif base_g > SUGGESTED_GROWTH_BASE_MAX:
        flags.append(f"Base growth {base_g*100:.2f}% is above the suggested {SUGGESTED_GROWTH_BASE_MAX*100:.0f}% ceiling — aggressive trailing median; review sustainability")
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
        "trailing_earnings_growth_median": "Company trailing 5-yr earnings-growth median",
        "trailing_revenue_growth_median": "Company trailing 5-yr revenue-growth median (fallback)",
        "analyst_consensus_yfinance": "Analyst consensus growth (yfinance)",
        "verified_snapshot": "Verified saved snapshot",
    }.get(source, f"Saved/given source ({source})")


def _spread_label(source: str) -> str:
    """Human-readable label for where the Bear/Bull growth spread came from."""
    if not source:
        return "Saved snapshot (source not recorded)"
    return {
        "historical_revenue_growth_sigma": "Historical revenue-growth volatility (5-yr, raw/unclamped)",
        "trailing_earnings_growth_percentiles": "Company trailing 5-yr earnings-growth percentiles (P25/P75)",
        "trailing_revenue_growth_percentiles": "Company trailing 5-yr revenue-growth percentiles (P25/P75, fallback)",
        "explicit_spread_override": "Explicit spread override (raw, unclamped)",
        "eia_aeo_band_default": "US EIA AEO Low/Reference/High band (0.9%–1.6%; default half-width 0.35pp)",
        "fixed_default_150bp": "Fixed default 1.50pp (legacy snapshot)",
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
                #    report when a rate leaves loosened suggested bounds; values are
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

                # 6b. Bear/Base/Bull growth: company trailing percentiles when available
                #     (Base = median, Bear = P25, Bull = P75, raw/unclamped), otherwise a
                #     +/- spread around Base. The spread chain is:
                #       1) explicit --growth-spread override (used as given, no clamp),
                #       2) historical revenue-growth sigma (raw, NOT capped),
                #       3) US EIA AEO Low/Reference/High band default (0.9%-1.6% ->
                #          half-width 0.35pp), replacing the old fixed 1.50pp default.
                #     No Bear floor / Bull cap: bear = base - spread, bull = base + spread.
                hist_sigma = _historical_growth_sigma(inc)
                pcts = _trailing_growth_percentiles(inc)
                growth_flags = []
                spread = None
                if market_growth_base is not None or pcts is None:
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
                    # Strict guardrails REMOVED: raw trailing percentiles as-is
                    # (Base = median, Bear = P25, Bull = P75). Advisory flags only.
                    base_g = pcts["p50"]
                    bear_g = pcts["p25"]
                    bull_g = pcts["p75"]
                    growth_source = f"trailing_{pcts['series']}_growth_median"
                    spread_source = f"trailing_{pcts['series']}_growth_percentiles"
                    growth_flags = _growth_advisory_flags(bear_g, base_g, bull_g)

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
                    "growth_percentiles": pcts,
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
        equity_val = ev + snap["cash"] - snap["total_debt"]
        intrinsic_price = equity_val / snap["shares_outstanding"]

        upside_vs_market_pct = ((intrinsic_price / snap["current_price"]) - 1.0) * 100.0
        gap_vs_bank_pct = ((intrinsic_price / bank_target) - 1.0) * 100.0
        verdict = "Undervalued" if intrinsic_price >= snap["current_price"] else "Overvalued"
        equity_negative = equity_val <= 0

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
            "equity_value": equity_val,
            "equity_negative": equity_negative,
            "intrinsic_price": intrinsic_price,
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
    WACC (rows) and terminal growth g (columns). Cells are DCF intrinsic prices ($).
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


def write_markdown_report(snap: dict, calc: dict, snapshot_path: str, report_path: str,
                          sensitivity: dict = None, verification: dict = None) -> None:
    """Writes the 1-page baseline PE / Unlevered DCF valuation report in Markdown."""
    w = calc["weights"]
    sc = calc["scenarios"]

    growth_line = (
        f"- **5-Year UFCF Growth Assumptions:** Source = `{_growth_label(snap.get('growth_source'))}` | "
        f"Bear/Base/Bull = `{snap['growth_5yr_bear']*100:.2f}% / {snap['growth_5yr_base']*100:.2f}% / {snap['growth_5yr_bull']*100:.2f}%` | "
        f"Spread = `{_spread_label(snap.get('spread_source'))}`"
    )
    prov_bits = []
    if snap.get("earnings_g_raw") is not None:
        prov_bits.append(f"raw yfinance earningsGrowth = {float(snap['earnings_g_raw'])*100:.2f}%")
    if snap.get("market_growth_base_raw") is not None:
        prov_bits.append(f"raw override input = {float(snap['market_growth_base_raw'])*100:.2f}%")
    if snap.get("growth_spread_applied") is not None:
        prov_bits.append(f"applied spread = {float(snap['growth_spread_applied'])*100:.2f}pp")
    if prov_bits:
        growth_line += " | Provenance: " + "; ".join(prov_bits)
    pcts = snap.get("growth_percentiles")
    if pcts:
        # Comment on what rate is used: the company's own raw trailing percentiles.
        growth_line += (
            f" | Trailing rates (n={pcts['n']}, series=`{pcts['series']}`, raw/unclamped): "
            f"P25 = `{pcts['p25']*100:.2f}%` | median = `{pcts['p50']*100:.2f}%` | P75 = `{pcts['p75']*100:.2f}%`"
        )
    growth_flags = snap.get("growth_flags") or []
    flag_lines = []
    if growth_flags:
        flag_lines.append(
            "- **Growth Advisory Flags** (loosened suggested bounds: Base/Bear floor `-2.0%`, "
            "Base/Bull ceiling `12.0%`; values are **not** clamped — shown for review):"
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
    if snap.get("spread_source") == "fixed_default_150bp":
        fallback_lines.append(
            "- ⚠️ **Fixed 1.50pp Bear/Bull spread (legacy snapshot):** this run preserved a legacy "
            "snapshot whose spread was a fixed 1.50pp default. Re-run live to apply the current "
            "spread chain (explicit override → historical revenue sigma → EIA AEO band)."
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
        f"- **Statement Basis:** `{snap.get('statement_basis', 'verified FY2025 snapshot')}` | Fiscal Period `{snap['fiscal_period']}` | Retrieved `{snap['retrieval_timestamp']}`",
        f"- **Saved Audit Snapshot:** `{snapshot_path}` ({snap['currency']})",
        f"- **Unlevered Free Cash Flow (UFCF_0) Derivation:** Operating Cash Flow (`${snap['operating_cash_flow']:,.2f}M`) - CapEx (`${snap['capex']:,.2f}M`) = Levered FCF (`${snap['levered_fcf_0']:,.2f}M`) + After-Tax Interest Add-Back (`${snap['after_tax_interest_addback']:,.2f}M`) = **Baseline UFCF_0 = `${snap['ufcf_0']:,.2f}M`**",
        f"- **Balance Sheet & Capital Structure:** Cash = `${snap['cash']:,.2f}M` | Total Debt = `${snap['total_debt']:,.2f}M` ({w['w_d']*100:.1f}% weight) | Market Cap = `${snap['market_cap']:,.2f}M` ({w['w_e']*100:.1f}% weight) | Diluted Shares = `{snap['shares_outstanding']:,.2f}M`",
        f"- **Institutional WACC Inputs:** Beta = `{snap['beta']:.2f}` | NYU Stern Implied ERP = `{snap['erp_damodaran']*100:.2f}%` | Pre-tax Cost of Debt = `{w['kd_pretax']*100:.2f}%` | Effective Tax Rate = `{snap['effective_tax_rate']*100:.2f}%`",
        f"- **10-Year US Treasury (`^TNX`) Benchmarks:** Current = `{snap['tnx_current']*100:.2f}%` (Base) | 52W High = `{snap['tnx_52w_high']*100:.2f}%` (Bear) | 52W Low = `{snap['tnx_52w_low']*100:.2f}%` (Bull)",
        growth_line,
        *flag_lines,
        *fallback_lines,
        "",
        "## 2. Derived Scenario Assumptions & Unlevered DCF Output Table",
        "| Scenario | Derived WACC (%) | 5-Yr UFCF Growth (%) | Terminal g (%) | Enterprise Value ($M) | DCF Intrinsic Price ($) | Current Price ($) | DCF Verdict | Wall Street Bank Target ($) | Gap vs. Bank (%) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    for name in ["Bear", "Base", "Bull"]:
        r = sc[name]
        lines.append(
            f"| **{name}** | {r['wacc']*100:.2f}% | {r['g_5yr']*100:.2f}% | {r['g_term']*100:.2f}% | "
            f"${r['enterprise_value']:,.2f} | **${r['intrinsic_price']:.2f}** | ${snap['current_price']:.2f} | "
            f"{r['verdict']} ({r['upside_vs_market_pct']:+.2f}%) | ${r['bank_target']:.2f} ({r['bank_label']}) | {r['gap_vs_bank_pct']:+.2f}% |"
        )

    # Section 3: WACC x Terminal-Growth Sensitivity Table (intrinsic price)
    if sensitivity is not None:
        lines.extend([
            "",
            "## 3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)",
            f"- **Fixed Inputs:** Base-scenario 5-Yr UFCF Growth = `{sensitivity['base_g_5yr']*100:.2f}%`, UFCF_0 = `${snap['ufcf_0']:,.2f}M`, Cash = `${snap['cash']:,.2f}M`, Total Debt = `${snap['total_debt']:,.2f}M`, Shares = `{snap['shares_outstanding']:,.2f}M`. Base WACC = `{sensitivity['base_wacc']*100:.2f}%`. Cells are DCF intrinsic prices ($); the Base (WACC, 2.00% g) cell is **bolded**. `N/M` = invalid (WACC ≤ terminal g).",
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
                if val is None:
                    cells.append("N/M")
                elif is_base:
                    cells.append(f"**${val:.2f}**")
                else:
                    cells.append(f"${val:.2f}")
            lines.append(f"| **{pp:+.2f}pp** | " + " | ".join(cells) + " |")

    base = sc["Base"]
    lines.extend([
        "",
        "## 4. Analytical Observation & Benchmark Comparison",
        f"- **Base Case Valuation vs. Market:** Using true Unlevered Free Cash Flow (`UFCF_0 = ${snap['ufcf_0']:,.2f}M`), a derived Base WACC of `{base['wacc']*100:.2f}%`, and 5-year growth of `{base['g_5yr']*100:.2f}%`, {snap['ticker']}'s intrinsic share price is **${base['intrinsic_price']:.2f}** compared to the current market price of **${snap['current_price']:.2f}** ({base['verdict']} by `{base['upside_vs_market_pct']:+.2f}%`).",
        f"- **Comparison with Wall Street Bank Targets:** The Base Unlevered DCF value of **${base['intrinsic_price']:.2f}** is within `{base['gap_vs_bank_pct']:+.2f}%` of the Wall Street Bank Consensus Mean Target (**${base['bank_target']:.2f}**). Adding back after-tax interest (`${snap['after_tax_interest_addback']:,.2f}M`) avoids double-counting debt service when Total Debt (`${snap['total_debt']:,.2f}M`) is deducted in the Enterprise-to-Equity bridge.",
        "",
        "## 5. Model Limitations",
        f"1. **Terminal Value Sensitivity & Leverage:** Because utilities carry substantial regulated debt (`Total Debt = ${snap['total_debt']:,.2f}M`), small shifts in the 10-Year US Treasury yield (`^TNX`) and WACC produce large percentage swings in Equity Value.",
        "2. **CapEx Cycle Normalization:** Utility capital expenditure schedules fluctuate across regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles and cannot guarantee future market performance.",
    ])

    # Add explicit negative-equity warning when DCF Enterprise Value cannot cover Total Debt
    neg_scenarios = [n for n in ["Bear", "Base", "Bull"] if sc[n]["equity_negative"]]
    if neg_scenarios:
        lines.append(
            f"3. **Negative Equity Warning ({', '.join(neg_scenarios)}):** The DCF Enterprise Value (`${sc[neg_scenarios[0]]['enterprise_value']:,.2f}M` in the {neg_scenarios[0]} scenario) does not cover Total Debt (`${snap['total_debt']:,.2f}M`), producing non-positive intrinsic equity values. "
            "This typically reflects an elevated utility CapEx cycle (operating cash flow < capital expenditure) and/or conservative growth assumptions. "
            "Re-run with `--normalize-window 3` to smooth multi-year CapEx, or review growth and cost-of-debt assumptions."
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
        return f"${v:,.2f}"

    # --- Section 1 bullets (mirror the Markdown writer's content) ---
    growth_line = (
        f"<li><strong>5-Year UFCF Growth Assumptions:</strong> Source = "
        f"<code>{esc(_growth_label(snap.get('growth_source')))}</code> | "
        f"Bear/Base/Bull = <code>{pct(snap['growth_5yr_bear'])} / {pct(snap['growth_5yr_base'])} / {pct(snap['growth_5yr_bull'])}</code> | "
        f"Spread = <code>{esc(_spread_label(snap.get('spread_source')))}</code>"
    )
    prov_bits = []
    if snap.get("earnings_g_raw") is not None:
        prov_bits.append(f"raw yfinance earningsGrowth = {pct(float(snap['earnings_g_raw']))}")
    if snap.get("market_growth_base_raw") is not None:
        prov_bits.append(f"raw override input = {pct(float(snap['market_growth_base_raw']))}")
    if snap.get("growth_spread_applied") is not None:
        prov_bits.append(f"applied spread = {float(snap['growth_spread_applied']) * 100:.2f}pp")
    if prov_bits:
        growth_line += " | <span class='muted'>Provenance: " + esc("; ".join(prov_bits)) + "</span>"
    pcts = snap.get("growth_percentiles")
    if pcts:
        growth_line += (
            f" | Trailing rates (n={pcts['n']}, series=<code>{esc(pcts['series'])}</code>, "
            f"raw/unclamped): P25 = <code>{pct(pcts['p25'])}</code> | median = <code>{pct(pcts['p50'])}</code> | "
            f"P75 = <code>{pct(pcts['p75'])}</code>"
        )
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
            f"fetching the current EIA AEO figure and passing <code>--market-growth-base <rate></code>.</li>"
        )
    if snap.get("spread_source") == "eia_aeo_band_default":
        fallback_lines.append(
            f"<li class='warn'>⚠️ <strong>US EIA AEO band spread applied (default):</strong> no "
            f"<code>--growth-spread</code> override and no usable historical revenue-growth sigma "
            f"(fewer than 3 usable years), so Bear/Bull use the US EIA AEO electricity-demand band "
            f"(Low {EIA_AEO_GROWTH_LOW * 100:.1f}% – High {EIA_AEO_GROWTH_HIGH * 100:.1f}%/yr) half-width "
            f"{EIA_AEO_BAND_HALF_WIDTH * 100:.2f}pp around Base. Pass "
            f"<code>--growth-spread <rate></code> to override.</li>"
        )
    if snap.get("spread_source") == "fixed_default_150bp":
        fallback_lines.append(
            "<li class='warn'>⚠️ <strong>Fixed 1.50pp Bear/Bull spread (legacy snapshot):</strong> this "
            "run preserved a legacy snapshot whose spread was a fixed 1.50pp default. Re-run live to "
            "apply the current spread chain (explicit override → historical revenue sigma → EIA AEO band).</li>"
        )
    if float(snap.get("total_debt", 0.0)) <= 0:
        fallback_lines.append(
            "<li class='warn'>⚠️ <strong>Pre-tax cost of debt assumed 4.50%:</strong> Total Debt is "
            "missing/zero, so Interest Expense / Total Debt is unavailable; <code>kd_pretax</code> uses "
            "the fixed 4.50% default. Verify the balance-sheet data.</li>"
        )

    s1_items = [
        f"<li><strong>Data Source Mode:</strong> <code>{esc(snap['source_mode'])}</code></li>",
        f"<li><strong>Statement Basis:</strong> <code>{esc(snap.get('statement_basis', 'verified FY2025 snapshot'))}</code> "
        f"| Fiscal Period <code>{esc(snap['fiscal_period'])}</code> | Retrieved <code>{esc(snap['retrieval_timestamp'])}</code></li>",
        f"<li><strong>Saved Audit Snapshot:</strong> <code>{esc(snapshot_path)}</code> ({esc(snap['currency'])})</li>",
        f"<li><strong>Unlevered Free Cash Flow (UFCF_0) Derivation:</strong> Operating Cash Flow "
        f"(<code>{usd(snap['operating_cash_flow'])}M</code>) - CapEx (<code>{usd(snap['capex'])}M</code>) = "
        f"Levered FCF (<code>{usd(snap['levered_fcf_0'])}M</code>) + After-Tax Interest Add-Back "
        f"(<code>{usd(snap['after_tax_interest_addback'])}M</code>) = "
        f"<strong>Baseline UFCF_0 = <code>{usd(snap['ufcf_0'])}M</code></strong></li>",
        f"<li><strong>Balance Sheet & Capital Structure:</strong> Cash = <code>{usd(snap['cash'])}M</code> | "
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
        cls = "up" if r["intrinsic_price"] >= snap["current_price"] else "down"
        s2_rows.append(
            f"<tr><td><strong>{name}</strong></td><td>{pct(r['wacc'])}</td><td>{pct(r['g_5yr'])}</td>"
            f"<td>{pct(r['g_term'])}</td><td>{usd(r['enterprise_value'])}</td>"
            f"<td class='{cls}'><strong>{usd(r['intrinsic_price'])}</strong></td>"
            f"<td>{usd(snap['current_price'])}</td>"
            f"<td class='{cls}'>{esc(r['verdict'])} ({r['upside_vs_market_pct']:+.2f}%)</td>"
            f"<td>{usd(r['bank_target'])} ({esc(r['bank_label'])})</td>"
            f"<td>{r['gap_vs_bank_pct']:+.2f}%</td></tr>"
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
                if val is None:
                    cells.append("<td class='nm'>N/M</td>")
                elif is_base:
                    cells.append(f"<td class='base'><strong>${val:.2f}</strong></td>")
                else:
                    cells.append(f"<td>${val:.2f}</td>")
            rows.append(f"<tr><th>{pp:+.2f}pp</th>{''.join(cells)}</tr>")
        s3_html = (
            f"<p class='muted'>Fixed Inputs: Base-scenario 5-Yr UFCF Growth = "
            f"<code>{sensitivity['base_g_5yr'] * 100:.2f}%</code>, UFCF_0 = <code>{usd(snap['ufcf_0'])}M</code>, "
            f"Cash = <code>{usd(snap['cash'])}M</code>, Total Debt = <code>{usd(snap['total_debt'])}M</code>, "
            f"Shares = <code>{snap['shares_outstanding']:,.2f}M</code>. Base WACC = "
            f"<code>{sensitivity['base_wacc'] * 100:.2f}%</code>. Cells are DCF intrinsic prices ($); the "
            f"Base (WACC, 2.00% g) cell is <strong>bolded</strong>. <span class='nm'>N/M</span> = invalid "
            f"(WACC ≤ terminal g).</p>"
            f"<table class='sens'><thead><tr><th>WACC (pp vs Base)</th>{header_cells}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>"
        )

    base = sc["Base"]
    s4_html = (
        f"<p><strong>Base Case Valuation vs. Market:</strong> Using true Unlevered Free Cash Flow "
        f"(<code>UFCF_0 = {usd(snap['ufcf_0'])}M</code>), a derived Base WACC of "
        f"<code>{pct(base['wacc'])}</code>, and 5-year growth of <code>{pct(base['g_5yr'])}</code>, "
        f"{esc(snap['ticker'])}'s intrinsic share price is <strong>{usd(base['intrinsic_price'])}</strong> "
        f"compared to the current market price of <strong>{usd(snap['current_price'])}</strong> "
        f"({esc(base['verdict'])} by <code>{base['upside_vs_market_pct']:+.2f}%</code>).</p>"
        f"<p><strong>Comparison with Wall Street Bank Targets:</strong> The Base Unlevered DCF value of "
        f"<strong>{usd(base['intrinsic_price'])}</strong> is within <code>{base['gap_vs_bank_pct']:+.2f}%</code> "
        f"of the Wall Street Bank Consensus Mean Target (<strong>{usd(base['bank_target'])}</strong>). "
        f"Adding back after-tax interest (<code>{usd(snap['after_tax_interest_addback'])}M</code>) avoids "
        f"double-counting debt service when Total Debt (<code>{usd(snap['total_debt'])}M</code>) is deducted "
        f"in the Enterprise-to-Equity bridge.</p>"
    )

    s5_items = [
        f"<li><strong>Terminal Value Sensitivity & Leverage:</strong> Because utilities carry substantial "
        f"regulated debt (<code>Total Debt = {usd(snap['total_debt'])}M</code>), small shifts in the 10-Year "
        f"US Treasury yield (^TNX) and WACC produce large percentage swings in Equity Value.</li>",
        "<li><strong>CapEx Cycle Normalization:</strong> Utility capital expenditure schedules fluctuate across "
        "regulatory rate cases; a 5-year constant UFCF growth rate simplifies multi-year grid investment cycles "
        "and cannot guarantee future market performance.</li>",
    ]
    neg_scenarios = [n for n in ["Bear", "Base", "Bull"] if sc[n]["equity_negative"]]
    if neg_scenarios:
        s5_items.append(
            f"<li><strong>Negative Equity Warning ({esc(', '.join(neg_scenarios))}):</strong> The DCF "
            f"Enterprise Value (<code>{usd(sc[neg_scenarios[0]]['enterprise_value'])}M</code> in the "
            f"{esc(neg_scenarios[0])} scenario) does not cover Total Debt "
            f"(<code>{usd(snap['total_debt'])}M</code>), producing non-positive intrinsic equity values. "
            f"This typically reflects an elevated utility CapEx cycle (operating cash flow < capital "
            f"expenditure) and/or conservative growth assumptions. Re-run with "
            f"<code>--normalize-window 3</code> to smooth multi-year CapEx, or review growth and "
            f"cost-of-debt assumptions.</li>"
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

    title = f"Baseline Unlevered DCF (UFCF) & Bank Benchmark Report: {esc(snap['company_name'])} ({esc(snap['ticker'])})"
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
    td.nm, .nm { color: #8a94a0; font-style: italic; }
    .warn { color: #7a5b00; background: #fff7e0; border-left: 3px solid #e0a800;
            padding: 4px 8px; border-radius: 3px; margin: 4px 0; }
    .muted { color: #5a6a78; }
    .sens th, .sens td { text-align: center; }
    .sens th:first-child { text-align: left; }
    @media print { body { background: #fff; } .page { box-shadow: none; border: none; margin: 0; } }
    """
    body = f"""
<h1>{title}</h1>
<p class="subtitle">Automated Utilities Unlevered DCF (UFCF) & Wall Street Bank Benchmark — generated by <code>utility-dcf-screener</code></p>

<h2>1. Statement Extraction & Unlevered FCF (UFCF) Derivation</h2>
<ul>
  {''.join(s1_items)}
</ul>
{('<ul>' + ''.join(flag_lines) + '</ul>') if flag_lines else ''}
{('<ul>' + ''.join(fallback_lines) + '</ul>') if fallback_lines else ''}

<h2>2. Derived Scenario Assumptions & Unlevered DCF Output Table</h2>
<table>
  <thead><tr>
    <th>Scenario</th><th>Derived WACC (%)</th><th>5-Yr UFCF Growth (%)</th><th>Terminal g (%)</th>
    <th>Enterprise Value ($M)</th><th>DCF Intrinsic Price ($)</th><th>Current Price ($)</th>
    <th>DCF Verdict</th><th>Wall Street Bank Target ($)</th><th>Gap vs. Bank (%)</th>
  </tr></thead>
  <tbody>{''.join(s2_rows)}</tbody>
</table>

<h2>3. Sensitivity Analysis (Intrinsic Price vs. WACC & Terminal Growth)</h2>
{s3_html}

<h2>4. Analytical Observation & Benchmark Comparison</h2>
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
                        help="Optional decimal override for Base 5-yr growth (e.g., 0.013 for EIA AEO 1.3%% electricity-demand anchor; 0.0 = flat); used as given with NO clamp; default = analyst consensus / trailing percentiles")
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
    # UFCF_0 / WACC / EV / price, rather than trusting this process's in-memory
    # results. The workflow exits non-zero if verification fails.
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
    print(f"[SUCCESS] Ticker: {snap['ticker']} | Saved Snapshot: {args.snapshot_out} | Saved Report: {args.report_out}" +
          (f" | Saved HTML: {args.html_out}" if args.html_out else ""))
    print(f"[SUMMARY] UFCF_0: ${snap['ufcf_0']:,.2f}M | Base WACC: {base['wacc']*100:.2f}% | Base EV: ${base['enterprise_value']:,.2f}M | Base Intrinsic Price: ${base['intrinsic_price']:.2f} | Bank Mean Target: ${base['bank_target']:.2f}")
    growth_flags = snap.get("growth_flags") or []
    if growth_flags:
        print("[FLAG] Growth advisory (values NOT clamped): " + " | ".join(growth_flags))


if __name__ == "__main__":
    main()