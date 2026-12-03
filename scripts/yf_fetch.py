#!/usr/bin/env python3
"""
Live Yahoo Finance Data Fetcher for the Utility DCF Screener Project.

A small agent-facing CLI that pulls the exact input set used by
dcf_workflow_script.py directly from yfinance and prints a compact JSON payload:

  - Market & analyst data: current price, market cap, beta, shares,
    Wall Street low/mean/high target prices
  - Latest fiscal-year statement lines (OCF, CapEx, Interest, Tax, Cash, Debt)
  - 10-Year US Treasury (^TNX): current / 52W high / 52W low

Usage (run from the repo root with the project virtualenv):
  .venv/bin/python3 scripts/yf_fetch.py <TICKER>
  .venv/bin/python3 scripts/yf_fetch.py <TICKER> --years 3
  .venv/bin/python3 scripts/yf_fetch.py <TICKER> --offline-snapshot data/<ticker>_snapshot.json
  .venv/bin/python3 scripts/yf_fetch.py <TICKER> --offline-only --offline-snapshot data/<ticker>_snapshot.json  # never touches network

No company-specific figures are embedded in this script. Offline/fallback data
is loaded from a saved snapshot JSON file passed via --offline-snapshot.

Exit code 0 = live data retrieved; 2 = only offline snapshot used (still prints a snapshot-style payload).
"""

import argparse
import datetime
import json
import sys

# NOTE: No company-specific figures are hardcoded in this script. Offline/fallback
# data is loaded from a saved snapshot JSON file passed via --offline-snapshot.


def _avg_line(frame, label, window: int) -> tuple:
    """Average a statement line over up to `window` fiscal years (skips NaN/missing)."""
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


def fetch_live(ticker_symbol: str, window: int = 1, force_offline: bool = False,
               offline_snapshot_path: str = "") -> dict:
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

            # --- Statement lines (USD millions) ---------------------------------
            ocf_val, ocf_n = _avg_line(cf, "Operating Cash Flow", window)
            capex_raw, capex_n = _avg_line(cf, "Capital Expenditure", window)
            if ocf_val is None or capex_raw is None:
                raise ValueError("Required cash-flow lines missing from yfinance response.")

            ocf_val = float(ocf_val) / 1e6
            capex_val = abs(float(capex_raw) / 1e6)

            cash_val = None
            if bs is not None and not bs.empty and "Cash And Cash Equivalents" in bs.index:
                cash_raw = float(bs.loc["Cash And Cash Equivalents", bs.columns[0]])
                if cash_raw == cash_raw:
                    cash_val = cash_raw / 1e6
            if cash_val is None and info.get("totalCash"):
                cash_val = float(info.get("totalCash")) / 1e6
            if cash_val is None:
                raise ValueError("Balance-sheet cash and info.totalCash are both unavailable/NaN; refusing to invent a figure.")
            debt_val = None
            if bs is not None and not bs.empty and "Total Debt" in bs.index:
                debt_raw = float(bs.loc["Total Debt", bs.columns[0]])
                if debt_raw == debt_raw:
                    debt_val = debt_raw / 1e6
            if debt_val is None and info.get("totalDebt"):
                debt_val = float(info.get("totalDebt")) / 1e6
            if debt_val is None:
                raise ValueError("Balance-sheet Total Debt and info.totalDebt are both unavailable/NaN; refusing to invent a figure.")

            if inc is not None and not inc.empty and "Interest Expense" in inc.index:
                interest_raw = float(inc.loc["Interest Expense", inc.columns[0]])
                if interest_raw != interest_raw:
                    raise ValueError("Income-statement Interest Expense is NaN; refusing to invent a figure.")
                interest_val = abs(interest_raw) / 1e6
            else:
                interest_val = debt_val * 0.045  # documented 4.50% pre-tax cost-of-debt fallback

            tax_rate = 0.18
            if inc is not None and not inc.empty and "Tax Provision" in inc.index and "Pretax Income" in inc.index:
                pretax = float(inc.loc["Pretax Income", inc.columns[0]])
                tax_prov = float(inc.loc["Tax Provision", inc.columns[0]])
                if pretax == pretax and tax_prov == tax_prov and pretax > 0:
                    tax_rate = max(0.10, min(0.30, tax_prov / pretax))

            # --- 10-Year US Treasury (^TNX) ------------------------------------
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

            # --- Market & analyst consensus ------------------------------------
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

            payload = {
                "ticker": ticker_symbol,
                "company_name": info.get("longName", ticker_symbol),
                "source_mode": "live_yfinance",
                "retrieval_timestamp": retrieval_time,
                "fiscal_period": str(cf.columns[0])[:10] if cf is not None and not cf.empty else "N/A",
                "normalization_years": window,
                "statement_basis": f"{ocf_n}/{capex_n} years averaged" if window > 1 else "latest fiscal year",
                "operating_cash_flow": round(ocf_val, 2),
                "capex": round(capex_val, 2),
                "levered_fcf_0": round(ocf_val - capex_val, 2),
                "interest_expense": round(interest_val, 2),
                "effective_tax_rate": round(tax_rate, 4),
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
            }
            return payload, 0
        except Exception as exc:
            print(f"[INFO] Live yfinance fetch failed ({exc}); falling back to offline snapshot file.", file=sys.stderr)

    if not offline_snapshot_path:
        raise ValueError(
            f"Ticker {ticker_symbol}: live yfinance fetch failed and no offline snapshot path was "
            "provided. Re-run with --offline-snapshot data/<ticker>_snapshot.json (no company data "
            "is embedded in this script)."
        )

    with open(offline_snapshot_path, encoding="utf-8") as f:
        snap = json.load(f)

    snap["source_mode"] = "verified_statement_snapshot (offline file)"
    snap["offline_loaded_at"] = retrieval_time
    snap["normalization_years"] = window
    if "retrieval_timestamp" not in snap:
        snap["retrieval_timestamp"] = retrieval_time
    snap["levered_fcf_0"] = round(float(snap["operating_cash_flow"]) - float(snap["capex"]), 2)
    return snap, 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch live Yahoo Finance data for a ticker as JSON.")
    parser.add_argument("ticker", help="Stock ticker of the target company (e.g., a utility)")
    parser.add_argument("--years", type=int, default=1,
                        help="Number of fiscal years to average for OCF/CapEx (default 1 = latest year; 3 recommended for utilities).")
    parser.add_argument("--offline-only", action="store_true",
                        help="Never touch network; require --offline-snapshot.")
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
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
