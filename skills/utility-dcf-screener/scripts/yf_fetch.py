#!/usr/bin/env python3
"""
Live Yahoo Finance Data Fetcher for the Utility DCF Screener Project.

A small agent-facing CLI that pulls the exact input set used by
dcf_workflow_script.py directly from yfinance and prints a compact JSON payload:

  - Currency validation (requires financialCurrency == currency == 'USD')
  - Market & analyst data: current price, market cap, beta (halts if missing/nonfinite),
    shares, Wall Street low/mean/high target prices (reported as null/unavailable when missing)
  - Latest fiscal-year statement lines (OCF, CapEx, Investing CF, Interest, Tax,
    Cash, Debt; halts if Interest Expense, Tax Provision, or positive Pretax Income is missing)
  - 10-Year US Treasury (^TNX): current / 52W high / 52W low (labeled if fallback)

Usage:
  python3 skills/utility-dcf-screener/scripts/yf_fetch.py <TICKER>
  python3 skills/utility-dcf-screener/scripts/yf_fetch.py <TICKER> --years 3
  python3 skills/utility-dcf-screener/scripts/yf_fetch.py <TICKER> --offline-only --offline-snapshot <PATH>

No company-specific figures are embedded in this script. Offline/fallback data
is loaded from a saved snapshot JSON file passed via --offline-snapshot.

Exit code 0 = live data retrieved; 2 = offline snapshot used or error.
"""

import argparse
import datetime
import json
import math
import os
import sys
from typing import Optional


def _finite_float_or_none(val) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        fv = float(val)
    except (TypeError, ValueError):
        return None
    return fv if math.isfinite(fv) else None


def _finite_positive_or_none(val) -> Optional[float]:
    fv = _finite_float_or_none(val)
    return fv if (fv is not None and fv > 0.0) else None


def _reject_nonfinite_json_constant(token: str) -> None:
    raise ValueError(f"Nonfinite JSON constant '{token}' is not allowed.")


def _avg_line(frame, label: str, window: int) -> tuple:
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


def validate_usd_currency(info: dict, ticker_symbol: str) -> tuple:
    """Validate that both financial-statement currency and quote currency are USD."""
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


def extract_live_payload_from_data(ticker_symbol: str, info: dict, cf, bs, inc,
                                   tnx_hist=None, tnx_info: Optional[dict] = None,
                                   window: int = 1, retrieval_time: str = "") -> dict:
    """Pure extraction helper (testable without live network calls)."""
    ticker_symbol = ticker_symbol.upper()
    if not retrieval_time:
        retrieval_time = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    fin_ccy, mkt_ccy = validate_usd_currency(info, ticker_symbol)

    # --- Statement lines (USD millions) ---------------------------------
    ocf_val, ocf_n = _avg_line(cf, "Operating Cash Flow", window)
    capex_raw, capex_n = _avg_line(cf, "Capital Expenditure", window)
    if ocf_val is None or capex_raw is None:
        raise ValueError("Required cash-flow lines missing from yfinance response.")

    ocf_val = float(ocf_val) / 1e6
    capex_val = abs(float(capex_raw) / 1e6)

    inv_cf_raw, _ = _avg_line(cf, "Investing Cash Flow", window)
    if inv_cf_raw is None:
        inv_cf_raw, _ = _avg_line(cf, "Cash Flow From Continuing Investing Activities", window)
    inv_cf_val = round(inv_cf_raw / 1e6, 2) if inv_cf_raw is not None else None

    net_inv_ps_raw, _ = _avg_line(cf, "Net Investment Purchase And Sale", window)
    net_inv_ps_val = round(net_inv_ps_raw / 1e6, 2) if net_inv_ps_raw is not None else None

    reinvestment_scope_warning = None
    if ((net_inv_ps_val is not None and net_inv_ps_val < 0 and abs(net_inv_ps_val) >= 0.25 * capex_val)
            or (inv_cf_val is not None and inv_cf_val < 0 and abs(inv_cf_val) >= 1.50 * capex_val)):
        reinvestment_scope_warning = (
            f"Total Investing Cash Flow ({inv_cf_val:,.2f}M avg; Net Investment Purchase & Sale = "
            f"{net_inv_ps_val if net_inv_ps_val is not None else 'N/A'}M) materially exceeds Yahoo Finance "
            f"Capital Expenditure (${capex_val:,.2f}M). Verify 10-K consolidated reinvestment scope "
            "(e.g., separate non-regulated/subsidiary project investments)."
        )

    cash_val = None
    if bs is not None and not bs.empty and "Cash And Cash Equivalents" in bs.index:
        cash_raw = _finite_float_or_none(bs.loc["Cash And Cash Equivalents", bs.columns[0]])
        if cash_raw is not None:
            cash_val = cash_raw / 1e6
    if cash_val is None:
        tc_raw = _finite_float_or_none(info.get("totalCash"))
        if tc_raw is not None:
            cash_val = tc_raw / 1e6
    if cash_val is None:
        raise ValueError("Balance-sheet cash and info.totalCash are both unavailable/NaN; refusing to invent a figure.")

    debt_val = None
    if bs is not None and not bs.empty and "Total Debt" in bs.index:
        debt_raw = _finite_float_or_none(bs.loc["Total Debt", bs.columns[0]])
        if debt_raw is not None:
            debt_val = debt_raw / 1e6
    if debt_val is None:
        td_raw = _finite_float_or_none(info.get("totalDebt"))
        if td_raw is not None:
            debt_val = td_raw / 1e6
    if debt_val is None or debt_val <= 0:
        raise ValueError("Balance-sheet Total Debt must be finite and > 0; refusing to assume a default cost of debt.")

    input_provenance = {}
    if inc is None or inc.empty or "Interest Expense" not in inc.index:
        raise ValueError("Income-statement Interest Expense is unavailable; refusing to assume a default cost of debt.")
    interest_raw = _finite_float_or_none(inc.loc["Interest Expense", inc.columns[0]])
    if interest_raw is None:
        raise ValueError("Income-statement Interest Expense is NaN/nonfinite; refusing to invent a figure.")
    interest_val = abs(interest_raw) / 1e6
    input_provenance["interest_expense"] = {
        "source": "yfinance_income_statement",
        "assumed": False,
        "note": "Reported Interest Expense from income statement",
    }

    if inc is None or inc.empty or "Tax Provision" not in inc.index:
        raise ValueError("Income-statement Tax Provision is unavailable; refusing to assume a default effective tax rate.")
    if "Pretax Income" not in inc.index:
        raise ValueError("Income-statement Pretax Income is unavailable; cannot derive effective tax rate and refusing to assume a default.")
    pretax = _finite_float_or_none(inc.loc["Pretax Income", inc.columns[0]])
    tax_prov = _finite_float_or_none(inc.loc["Tax Provision", inc.columns[0]])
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

    # --- 10-Year US Treasury (^TNX) ------------------------------------
    tnx_curr, tnx_high, tnx_low = 0.0445, 0.0495, 0.0385
    tnx_source = "assumed_fallback_rates"
    tnx_assumed = True
    if tnx_hist is not None and not tnx_hist.empty:
        c_raw = _finite_positive_or_none(tnx_hist["Close"].iloc[-1])
        h_raw = _finite_positive_or_none(tnx_hist["High"].max())
        l_raw = _finite_positive_or_none(tnx_hist["Low"].min())
        if c_raw is not None and h_raw is not None and l_raw is not None:
            tnx_curr = c_raw / 100.0
            tnx_high = h_raw / 100.0
            tnx_low = l_raw / 100.0
            tnx_source = "yfinance_tnx_history"
            tnx_assumed = False
    if tnx_assumed and tnx_info:
        c_raw = _finite_positive_or_none(tnx_info.get("regularMarketPrice"))
        h_raw = _finite_positive_or_none(tnx_info.get("fiftyTwoWeekHigh"))
        l_raw = _finite_positive_or_none(tnx_info.get("fiftyTwoWeekLow"))
        if c_raw is not None and h_raw is not None and l_raw is not None:
            tnx_curr = c_raw / 100.0
            tnx_high = h_raw / 100.0
            tnx_low = l_raw / 100.0
            tnx_source = "yfinance_tnx_info"
            tnx_assumed = False
    input_provenance["tnx"] = {
        "source": tnx_source,
        "assumed": tnx_assumed,
        "note": (
            "Live ^TNX unavailable; assumed fallback Treasury yields (4.45% / 4.95% / 3.85%)"
            if tnx_assumed else f"Retrieved from {tnx_source}"
        ),
    }

    # --- Market, beta & analyst consensus (never fabricate targets) ----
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

    t_low = _finite_positive_or_none(info.get("targetLowPrice"))
    t_mean = _finite_positive_or_none(info.get("targetMeanPrice"))
    t_high = _finite_positive_or_none(info.get("targetHighPrice"))
    n_present = sum(1 for v in (t_low, t_mean, t_high) if v is not None)
    analyst_targets_status = "available" if n_present == 3 else ("partial" if n_present > 0 else "unavailable")
    opinions_raw = _finite_positive_or_none(info.get("numberOfAnalystOpinions"))

    return {
        "ticker": ticker_symbol,
        "company_name": info.get("longName", ticker_symbol),
        "source_mode": "live_yfinance",
        "retrieval_timestamp": retrieval_time,
        "fiscal_period": str(cf.columns[0])[:10] if cf is not None and not cf.empty else "N/A",
        "financial_currency": fin_ccy,
        "market_currency": mkt_ccy,
        "currency": "USD (in millions, except per-share data)",
        "normalization_years": window,
        "statement_basis": f"{ocf_n}/{capex_n} years averaged" if window > 1 else "latest fiscal year",
        "operating_cash_flow": round(ocf_val, 2),
        "capex": round(capex_val, 2),
        "investing_cash_flow_avg": inv_cf_val,
        "net_investment_purchase_and_sale_avg": net_inv_ps_val,
        "reinvestment_scope_warning": reinvestment_scope_warning,
        "levered_fcf_0": round(ocf_val - capex_val, 2),
        "interest_expense": round(interest_val, 2),
        "effective_tax_rate": round(tax_rate, 4),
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
    }


def fetch_live(ticker_symbol: str, window: int = 1, force_offline: bool = False,
               offline_snapshot_path: str = "") -> tuple:
    """Pull live yfinance payload; fall back to a saved snapshot file only if forced or on error."""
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

            payload = extract_live_payload_from_data(
                ticker_symbol, info, cf, bs, inc,
                tnx_hist=tnx_hist, tnx_info=tnx_info,
                window=window, retrieval_time=retrieval_time,
            )
            return payload, 0
        except ValueError:
            raise
        except Exception as exc:
            print(f"[INFO] Live yfinance fetch failed ({exc}); falling back to offline snapshot file.", file=sys.stderr)

    if not offline_snapshot_path:
        skill_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        candidate = os.path.join(skill_root, "data", f"{ticker_symbol.lower()}_snapshot.json")
        if os.path.exists(candidate):
            offline_snapshot_path = candidate
        else:
            raise ValueError(
                f"Ticker {ticker_symbol}: offline snapshot not found at {candidate} and no "
                "--offline-snapshot path was provided (no company data is embedded in this script)."
            )

    with open(offline_snapshot_path, encoding="utf-8") as f:
        snap = json.load(f, parse_constant=_reject_nonfinite_json_constant)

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

    snap["source_mode"] = "verified_statement_snapshot (offline file)"
    snap["offline_loaded_at"] = retrieval_time
    snap["normalization_years"] = window
    if "retrieval_timestamp" not in snap:
        snap["retrieval_timestamp"] = retrieval_time
    ocf = _finite_float_or_none(snap.get("operating_cash_flow"))
    capex = _finite_float_or_none(snap.get("capex"))
    if ocf is None or capex is None:
        raise ValueError("Offline snapshot contains missing or nonfinite operating_cash_flow/capex.")
    snap["levered_fcf_0"] = round(ocf - capex, 2)
    return snap, 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch live Yahoo Finance data for a ticker as JSON.")
    parser.add_argument("ticker", help="Stock ticker of the target company (e.g., a utility)")
    parser.add_argument("--years", type=int, default=1,
                        help="Number of fiscal years to average for OCF/CapEx (default 1 = latest year; 3 recommended for utilities).")
    parser.add_argument("--offline-only", action="store_true",
                        help="Never touch network; uses --offline-snapshot or bundled <skill>/data/<ticker>_snapshot.json.")
    parser.add_argument("--offline-snapshot", default="",
                        help="Path to a saved snapshot JSON file for offline/fallback mode.")
    args = parser.parse_args()

    try:
        payload, code = fetch_live(args.ticker, window=max(1, args.years),
                                   force_offline=args.offline_only,
                                   offline_snapshot_path=args.offline_snapshot)
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
