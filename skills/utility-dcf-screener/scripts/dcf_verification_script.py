#!/usr/bin/env python3
"""
Independent Verification Script for Utilities Unlevered DCF (UFCF) Workflow

Re-reads the saved statement snapshot and performs three kinds of checks:

A) STRICT FINITENESS, CURRENCY & DATA-QUALITY SANITY CHECKS
   Hard failures (exit 1): any nonfinite input/output (NaN / Inf / -Inf), non-USD
   or mismatched financial/market currency, non-positive UFCF_0 / shares / price /
   market cap / debt, negative cash or capex, effective tax rate outside [0, 1],
   implausible ERP, invalid bank targets (when non-null), and WACC <= terminal
   growth in any scenario.
   Warnings (printed, non-fatal): fallback ^TNX yields, clamped tax rate,
   reinvestment-scope advisories, unavailable analyst targets, OCF/CapEx coverage,
   out-of-range beta/TNX, growth rates outside the [-2%, 12%] advisory band, and
   violated Bear <= Base <= Bull ordering.

B) INDEPENDENT ARITHMETIC VERIFICATION (All displayed intermediates & outputs)
   Independently verifies:
     - Section 1 intermediates: Levered FCF_0, After-Tax Interest Add-Back, UFCF_0,
       Capital Weights (w_e, w_d), and Pre-Tax Cost of Debt (kd_pretax).
     - Section 2 Bear / Base / Bull scenarios: Rf, Ke, after-tax Kd, WACC, g_5yr,
       g_term, UFCF Year 1 & Year 5, PV(UFCF 1-5), TV_5, PV(TV_5), Enterprise Value,
       raw Implied Equity (EV + Cash - Total Debt), Intrinsic Share Price (asserting
       reported_price == "N/M" iff recomputed implied_equity <= 0), Upside vs. Market %,
       Gap vs. Bank % (None iff N/M or bank_target is unavailable), and Verdict.
     - Section 3 Sensitivity Table: every cell of the WACC x terminal-growth grid.

C) TRI-STATE GROWTH PROVENANCE CHECK (PASS | UNVERIFIED | FAIL)
   Recomputes the documented growth rule from stored raw inputs and compares with
   recorded Bear/Base/Bull growth. Missing provenance is explicitly marked UNVERIFIED
   (never PASS) and fails by default unless --allow-missing-provenance is supplied
   for legacy snapshots (which still labels the outcome PASS_UNVERIFIED_PROVENANCE).
   Unrecognized growth_source values or missing required data on modern paths FAIL.
"""

import argparse
import datetime
import json
import math
import sys

TOL_UFCF_M = 1e-2      # $0.01M
TOL_WACC = 1e-6        # 0.0001pp
TOL_EV_M = 1e-2        # $0.01M
TOL_EQUITY_M = 1e-2    # $0.01M
TOL_PRICE = 1e-4       # $0.0001
TOL_PCT = 1e-3         # 0.001%
TOL_SENS_CELL = 0.02   # $0.02 (covers 2-decimal rounding)
TOL_GROWTH = 5e-4      # 0.05pp

# US EIA AEO electricity-demand band, mirrored from the workflow script
EIA_AEO_GROWTH_LOW = 0.009
EIA_AEO_GROWTH_REFERENCE = 0.013
EIA_AEO_GROWTH_HIGH = 0.016
EIA_AEO_BAND_HALF_WIDTH = (EIA_AEO_GROWTH_HIGH - EIA_AEO_GROWTH_LOW) / 2.0  # 0.0035


def _is_finite_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _fmt_usd(v: float) -> str:
    """Format USD amount cleanly (e.g. $1,768.22 or -$2,749.99)."""
    return f"-${abs(v):,.2f}" if v < 0 else f"${v:,.2f}"


def _reject_nonfinite_constant(token: str) -> None:
    raise ValueError(f"Nonfinite JSON constant '{token}' is not permitted in a verified snapshot.")


def _find_nonfinite_paths(obj, prefix: str = "") -> list:
    """Recursively locate any NaN/Inf numeric values anywhere in a parsed JSON object."""
    bad = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else str(k)
            bad.extend(_find_nonfinite_paths(v, p))
    elif isinstance(obj, list):
        for idx, v in enumerate(obj):
            p = f"{prefix}[{idx}]"
            bad.extend(_find_nonfinite_paths(v, p))
    elif isinstance(obj, float) and not math.isfinite(obj):
        bad.append(f"{prefix}={obj}")
    return bad


def _recompute_scenario_dcf(ufcf_0: float, wacc: float, g_5yr: float, g_term: float,
                            cash: float, debt: float, shares: float) -> dict:
    """Independently recompute 5-year Unlevered DCF for a single scenario."""
    ufcfs = [ufcf_0 * ((1.0 + g_5yr) ** t) for t in range(1, 6)]
    pv_ufcfs = [ufcfs[t - 1] / ((1.0 + wacc) ** t) for t in range(1, 6)]
    pv_ufcf_sum = sum(pv_ufcfs)
    ufcf_5 = ufcfs[-1]
    tv_5 = (ufcf_5 * (1.0 + g_term)) / (wacc - g_term)
    pv_tv = tv_5 / ((1.0 + wacc) ** 5)
    ev = pv_ufcf_sum + pv_tv
    implied_equity = ev + cash - debt
    raw_price = implied_equity / shares
    return {
        "ufcf_year1": ufcfs[0],
        "ufcf_year5": ufcf_5,
        "pv_ufcf_sum": pv_ufcf_sum,
        "tv_5": tv_5,
        "pv_tv": pv_tv,
        "ev": ev,
        "implied_equity": implied_equity,
        "raw_price": raw_price,
        "expected_nm": implied_equity <= 0,
    }


def _check_scenario_price_and_nm(rep: dict, recomp: dict) -> tuple:
    """Verify non-positive equity N/M price rule for a scenario:
    reported_price == 'N/M' if and only if recomputed implied_equity <= 0
    (otherwise run standard numeric tolerance check).
    Returns (ok, reported_str, recomputed_str, diff_str, price_diff_or_none, status_tag).
    """
    reported_price = rep.get("reported_price", rep.get("intrinsic_price"))
    is_reported_nm = (reported_price == "N/M")

    # Verify explicit flag consistency if present in snapshot
    flag_consistent = True
    if "is_nm" in rep and bool(rep["is_nm"]) != is_reported_nm:
        flag_consistent = False
    if "equity_negative" in rep and bool(rep["equity_negative"]) != is_reported_nm:
        flag_consistent = False
    if "price_status" in rep and (rep["price_status"] == "N/M") != is_reported_nm:
        flag_consistent = False
    if "raw_intrinsic_price" in rep:
        if not _is_finite_number(rep["raw_intrinsic_price"]):
            flag_consistent = False
        elif abs(float(rep["raw_intrinsic_price"]) - recomp["raw_price"]) >= TOL_PRICE:
            flag_consistent = False

    expected_nm = recomp["expected_nm"]
    if expected_nm:
        ok = is_reported_nm and flag_consistent
        rep_str = "N/M" if is_reported_nm else (
            f"{_fmt_usd(float(reported_price))}" if _is_finite_number(reported_price) else str(reported_price)
        )
        rec_str = "N/M (Equity <= 0)"
        if ok:
            diff_str = "Exact (N/M)"
        elif not is_reported_nm:
            diff_str = "MISMATCH (expected N/M)"
        else:
            diff_str = "MISMATCH (flag/raw_price inconsistent)"
        return ok, rep_str, rec_str, diff_str, (0.0 if ok else None), ("N/M" if is_reported_nm else "NUM")
    else:
        if is_reported_nm:
            return (
                False,
                "N/M",
                f"${recomp['raw_price']:.4f}",
                "MISMATCH (unexpected N/M)",
                None,
                "N/M",
            )
        if not _is_finite_number(reported_price):
            return (
                False,
                str(reported_price),
                f"${recomp['raw_price']:.4f}",
                "MISMATCH (nonfinite/non-numeric price)",
                None,
                "ERR",
            )
        rep_val = float(reported_price)
        p_diff = abs(recomp["raw_price"] - rep_val)
        ok = (p_diff < TOL_PRICE) and flag_consistent
        diff_str = f"${p_diff:.6f}" if flag_consistent else f"${p_diff:.6f} (flag/raw_price inconsistent)"
        return ok, f"${rep_val:.4f}", f"${recomp['raw_price']:.4f}", diff_str, p_diff, "OK"


def _verify_sensitivity_table(sens: dict, ufcf_0: float, wacc_base: float, g_base: float,
                              cash: float, debt: float, shares: float, price_cur: float) -> tuple:
    """Independently recompute every cell of the Section 3 WACC x g_term sensitivity table.
    Returns (ok, mismatches, total_cells).
    """
    mismatches = []
    if not isinstance(sens, dict):
        return False, ["sensitivity_table is missing or not a JSON object."], 0

    wacc_pp = sens.get("wacc_labels_pp")
    g_labels = sens.get("g_term_labels")
    matrix = sens.get("matrix")
    if not (isinstance(wacc_pp, list) and isinstance(g_labels, list) and isinstance(matrix, list)):
        return False, ["sensitivity_table is missing wacc_labels_pp / g_term_labels / matrix."], 0

    if not _is_finite_number(sens.get("base_wacc")) or abs(float(sens["base_wacc"]) - round(wacc_base, 4)) > 1e-4:
        mismatches.append(f"base_wacc reported={sens.get('base_wacc')} vs recomputed={round(wacc_base, 4)}")
    if not _is_finite_number(sens.get("base_g_5yr")) or abs(float(sens["base_g_5yr"]) - round(g_base, 4)) > 1e-4:
        mismatches.append(f"base_g_5yr reported={sens.get('base_g_5yr')} vs recomputed={round(g_base, 4)}")
    if not _is_finite_number(sens.get("current_price")) or abs(float(sens["current_price"]) - price_cur) > 1e-2:
        mismatches.append(f"current_price reported={sens.get('current_price')} vs input={price_cur}")

    # Verify bolded Base-cell indices point to (0.0pp, 2.0% g_term)
    b_wi = sens.get("base_wacc_idx")
    b_gi = sens.get("base_g_term_idx")
    if (not isinstance(b_wi, int) or isinstance(b_wi, bool)
            or not (0 <= b_wi < len(wacc_pp))
            or not _is_finite_number(wacc_pp[b_wi])
            or abs(float(wacc_pp[b_wi])) > 1e-9):
        mismatches.append(f"base_wacc_idx={b_wi!r} does not point to 0.0pp row")
    if (not isinstance(b_gi, int) or isinstance(b_gi, bool)
            or not (0 <= b_gi < len(g_labels))
            or not _is_finite_number(g_labels[b_gi])
            or abs(float(g_labels[b_gi]) - 0.020) > 1e-9):
        mismatches.append(f"base_g_term_idx={b_gi!r} does not point to 2.0% g_term column")

    if len(matrix) != len(wacc_pp):
        return False, [f"sensitivity_table row count {len(matrix)} != {len(wacc_pp)}"], 0

    total_cells = 0
    for i, pp in enumerate(wacc_pp):
        row = matrix[i]
        if not isinstance(row, list) or len(row) != len(g_labels):
            mismatches.append(f"row {i} column count mismatch")
            continue
        if not _is_finite_number(pp):
            mismatches.append(f"nonfinite wacc_labels_pp[{i}]={pp}")
            continue
        wacc = wacc_base + float(pp) / 100.0
        for j, g_t in enumerate(g_labels):
            total_cells += 1
            rep_cell = row[j]
            if not _is_finite_number(g_t):
                mismatches.append(f"nonfinite g_term_labels[{j}]={g_t}")
                continue
            g_term = float(g_t)
            if wacc <= g_term:
                if rep_cell is not None:
                    mismatches.append(f"cell[{i},{j}] (WACC<=g): reported={rep_cell!r}, expected=None")
                continue
            rec = _recompute_scenario_dcf(ufcf_0, wacc, g_base, g_term, cash, debt, shares)
            if rec["expected_nm"]:
                if rep_cell != "N/M":
                    mismatches.append(f"cell[{i},{j}] (Equity<=0): reported={rep_cell!r}, expected='N/M'")
            else:
                exp_val = round(rec["raw_price"], 2)
                if not _is_finite_number(rep_cell) or abs(float(rep_cell) - exp_val) > TOL_SENS_CELL:
                    mismatches.append(f"cell[{i},{j}]: reported={rep_cell!r}, expected={exp_val:.2f}")

    return len(mismatches) == 0, mismatches, total_cells


def verify_snapshot(snapshot_path: str, json_out: str = "",
                    allow_missing_provenance: bool = False) -> int:
    """Verify a saved snapshot. Returns an exit code (0 = PASS / PASS_UNVERIFIED_PROVENANCE, 1 = FAIL)."""
    errors = []
    warnings = []
    result = {
        "ticker": None,
        "fiscal_period": None,
        "checks": [],
        "growth_provenance": None,
        "warnings": [],
        "errors": [],
        "summary": "",
        "outcome": "FAIL",
        "exit_code": 1,
    }

    def emit(code: int, outcome_override: str = "") -> int:
        result["exit_code"] = code
        result["warnings"] = warnings
        result["errors"] = errors
        if outcome_override:
            result["outcome"] = outcome_override
        else:
            result["outcome"] = "FAIL" if code != 0 else "PASS"
        if json_out:
            try:
                with open(json_out, "w", encoding="utf-8") as f:
                    json.dump(result, f, indent=2, allow_nan=False)
            except (OSError, ValueError) as exc:
                print(f"[WARN] Could not write verification JSON {json_out}: {exc}", file=sys.stderr)
        return code

    # 0. Strict JSON loading (rejects NaN / Infinity / -Infinity immediately)
    try:
        with open(snapshot_path, "r", encoding="utf-8") as f:
            snap = json.load(f, parse_constant=_reject_nonfinite_constant)
    except ValueError as exc:
        msg = f"Invalid/nonfinite snapshot JSON: {exc}"
        errors.append(msg)
        result["summary"] = f"[FAIL] {msg}"
        print(result["summary"])
        return emit(1)
    except OSError as exc:
        msg = f"Could not read snapshot file {snapshot_path}: {exc}"
        errors.append(msg)
        result["summary"] = f"[FAIL] {msg}"
        print(result["summary"])
        return emit(1)

    if not isinstance(snap, dict):
        msg = "Snapshot root must be a JSON object."
        errors.append(msg)
        result["summary"] = f"[FAIL] {msg}"
        print(result["summary"])
        return emit(1)

    result["ticker"] = snap.get("ticker")
    result["fiscal_period"] = snap.get("fiscal_period")

    # Recursive nonfinite scan (defense-in-depth)
    nonfinite = _find_nonfinite_paths(snap)
    if nonfinite:
        for p in nonfinite:
            errors.append(f"Nonfinite numeric value detected: {p}")
        result["summary"] = f"[FAIL] Nonfinite numeric values detected ({len(nonfinite)})."
        print(result["summary"])
        for e in errors:
            print(f"  - {e}")
        return emit(1)

    def hard(cond, msg):
        if cond:
            errors.append(msg)

    def warn(cond, msg):
        if cond:
            warnings.append(msg)

    # ---- Required finite raw numeric inputs ----
    required_numeric_fields = [
        "operating_cash_flow", "capex", "levered_fcf_0", "interest_expense",
        "effective_tax_rate", "after_tax_interest_addback", "ufcf_0",
        "market_cap", "total_debt", "cash", "shares_outstanding",
        "current_price", "beta", "erp_damodaran",
        "tnx_current", "tnx_52w_high", "tnx_52w_low",
        "growth_5yr_bear", "growth_5yr_base", "growth_5yr_bull",
    ]
    parsed = {}
    for field in required_numeric_fields:
        raw_v = snap.get(field)
        if not _is_finite_number(raw_v):
            errors.append(f"Required input '{field}' is missing or nonfinite ({raw_v!r}).")
        else:
            parsed[field] = float(raw_v)

    # Optional bank target fields: must be None or finite positive
    bank_targets = {}
    for b_key in ("bank_target_low", "bank_target_mean", "bank_target_high"):
        raw_b = snap.get(b_key)
        if raw_b is None:
            bank_targets[b_key] = None
        elif not _is_finite_number(raw_b) or float(raw_b) <= 0:
            errors.append(f"Optional analyst target '{b_key}' must be null or a finite positive number (got {raw_b!r}).")
            bank_targets[b_key] = None
        else:
            bank_targets[b_key] = float(raw_b)

    if errors:
        result["summary"] = f"[FAIL] Missing or nonfinite snapshot inputs: {len(errors)}"
        print(result["summary"])
        for e in errors:
            print(f"  - {e}")
        return emit(1)

    ocf = parsed["operating_cash_flow"]
    capex = parsed["capex"]
    levered_fcf_rep = parsed["levered_fcf_0"]
    interest = parsed["interest_expense"]
    tax_rate = parsed["effective_tax_rate"]
    after_tax_int_rep = parsed["after_tax_interest_addback"]
    ufcf_0 = parsed["ufcf_0"]
    e_val = parsed["market_cap"]
    d_val = parsed["total_debt"]
    cash = parsed["cash"]
    shares = parsed["shares_outstanding"]
    price_cur = parsed["current_price"]
    beta = parsed["beta"]
    erp = parsed["erp_damodaran"]
    tnx_cur = parsed["tnx_current"]
    tnx_high = parsed["tnx_52w_high"]
    tnx_low = parsed["tnx_52w_low"]
    g_bear = parsed["growth_5yr_bear"]
    g_base = parsed["growth_5yr_base"]
    g_bull = parsed["growth_5yr_bull"]

    # =====================================================================
    # A) CURRENCY & DATA-QUALITY SANITY CHECKS
    # =====================================================================
    fin_ccy = snap.get("financial_currency")
    mkt_ccy = snap.get("market_currency")
    if fin_ccy is not None or mkt_ccy is not None:
        fin_u = str(fin_ccy or "").strip().upper()
        mkt_u = str(mkt_ccy or "").strip().upper()
        hard(fin_u != "USD" or mkt_u != "USD",
             f"Unsupported or mismatched currency (financial_currency={fin_ccy!r}, market_currency={mkt_ccy!r}); USD required.")
    else:
        legacy_ccy = str(snap.get("currency") or "").strip().upper()
        if legacy_ccy and "USD" not in legacy_ccy:
            hard(True, f"Unsupported legacy currency field ({snap.get('currency')!r}); USD required.")
        else:
            warn(True, "Snapshot omits financial_currency / market_currency metadata (legacy snapshot); verify USD statements.")

    hard(ufcf_0 <= 0, f"ufcf_0 = {_fmt_usd(ufcf_0)}M is not positive.")
    hard(shares <= 0, f"shares_outstanding = {shares:,.2f}M is not positive.")
    hard(price_cur <= 0, f"current_price = {_fmt_usd(price_cur)} is not positive.")
    hard(e_val <= 0, f"market_cap = {_fmt_usd(e_val)}M is not positive.")
    hard(d_val <= 0, f"total_debt = {_fmt_usd(d_val)}M is not positive.")
    hard(cash < 0, f"cash = {_fmt_usd(cash)}M is negative.")
    hard(capex < 0, f"capex = {_fmt_usd(capex)}M is negative (expected positive magnitude).")
    hard(interest < 0, f"interest_expense = {_fmt_usd(interest)}M is negative.")
    hard(not (0.0 <= tax_rate <= 1.0), f"effective_tax_rate = {tax_rate:.4f} is outside [0, 1].")
    hard(not (0.01 <= erp <= 0.10), f"erp_damodaran = {erp:.4f} is outside expected range [1%, 10%].")

    # Data-plausibility & assumption warnings (non-fatal)
    if capex > 0:
        coverage = ocf / capex
        warn(coverage < 1.0,
             f"OCF/CapEx coverage = {coverage:.2f}x < 1.0x -> Levered FCF is negative ({_fmt_usd(ocf - capex)}M). "
             "Common in heavy utility CapEx cycles; consider --normalize-window 3.")
        warn(coverage > 5.0,
             f"OCF/CapEx coverage = {coverage:.2f}x is unusually high; verify the CapEx figure.")
    if snap.get("reinvestment_scope_warning"):
        warn(True, f"Reinvestment scope advisory: {snap['reinvestment_scope_warning']}")

    if all(v is None for v in bank_targets.values()):
        warn(True, "Wall Street analyst consensus targets are unavailable (null) for this snapshot.")
    elif any(v is None for v in bank_targets.values()):
        warn(True, "Wall Street analyst consensus targets are only partially available (some scenarios null).")

    # Surface assumed fallback defaults and clamped tax rates from input_provenance
    prov = snap.get("input_provenance")
    if isinstance(prov, dict):
        for field_key in ("beta", "interest_expense", "kd_pretax", "effective_tax_rate", "tnx"):
            meta = prov.get(field_key)
            if isinstance(meta, dict):
                if meta.get("assumed"):
                    warn(True, f"Assumed fallback used for {field_key}: {meta.get('note', meta.get('source'))}")
                elif meta.get("clamped"):
                    warn(True, f"Clamped input used for {field_key}: {meta.get('note', meta.get('source'))}")

    warn(not (0.1 <= beta <= 3.0), f"beta = {beta:.3f} is outside the typical range [0.1, 3.0].")
    for label, v in [("tnx_current", tnx_cur), ("tnx_52w_high", tnx_high), ("tnx_52w_low", tnx_low)]:
        warn(not (0.005 <= v <= 0.10), f"{label} = {v:.4f} is outside the expected range [0.5%, 10%].")
    warn(not (tnx_low <= tnx_cur <= tnx_high),
         f"TNX ordering violated: low = {tnx_low:.4f}, current = {tnx_cur:.4f}, high = {tnx_high:.4f}.")
    warn(not (g_bear <= g_base <= g_bull),
         f"Growth ordering violated: Bear = {g_bear:.4f}, Base = {g_base:.4f}, Bull = {g_bull:.4f} (expected Bear <= Base <= Bull).")
    for label, v in [("growth_5yr_bear", g_bear), ("growth_5yr_base", g_base), ("growth_5yr_bull", g_bull)]:
        warn(not (-0.02 <= v <= 0.12), f"{label} = {v:.4f} is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).")

    hist_series = snap.get("historical_growth_series")
    if isinstance(hist_series, dict) and hist_series.get("rates_sorted"):
        hist_n = len(hist_series.get("rates_chronological") or hist_series.get("rates_sorted"))
        if hist_n < 5:
            skipped = hist_series.get("skipped_periods") or []
            skip_txt = f" (skipped: {', '.join(skipped)})" if skipped else ""
            warn(True,
                 f"Historical growth series has n={hist_n} (< 5 target YoY rates){skip_txt}; "
                 f"trimmed-average split uses k={(hist_n + 1) // 2} (no silent clamping).")
    if isinstance(hist_series, dict) and isinstance(hist_series.get("annual_values_m"), list):
        row_sources = {
            row.get("source")
            for row in hist_series["annual_values_m"]
            if isinstance(row, dict) and row.get("source")
        }
        cons_meta = hist_series.get("series_consistency")
        if len(row_sources) > 1 and not (isinstance(cons_meta, dict) and cons_meta.get("consistent") is True):
            warn(True,
                 f"Historical annual_values_m mixes multiple providers ({', '.join(sorted(row_sources))}) "
                 "without a verified series_consistency overlap check.")

    # Halt early if basic hard input errors prevent meaningful DCF arithmetic
    if errors:
        result["summary"] = f"[FAIL] Data-quality validation errors: {len(errors)}"
        print(f"\n{result['summary']}")
        for e in errors:
            print(f"  - {e}")
        return emit(1)

    # =====================================================================
    # B) INDEPENDENT ARITHMETIC VERIFICATION (All displayed intermediates)
    # =====================================================================
    calc_out = snap.get("calculated_outputs")
    if not isinstance(calc_out, dict) or not isinstance(calc_out.get("scenarios"), dict):
        errors.append("Snapshot is missing calculated_outputs.scenarios.")
        result["summary"] = "[FAIL] Snapshot is missing calculated_outputs.scenarios."
        print(result["summary"])
        return emit(1)

    # 1. Section 1 intermediates: Levered FCF, After-Tax Interest, UFCF_0, Capital Weights, kd_pretax
    levered_fcf_check = ocf - capex
    after_tax_int_check = interest * (1.0 - tax_rate)
    ufcf_0_check = levered_fcf_check + after_tax_int_check

    lfcf_diff = abs(levered_fcf_check - levered_fcf_rep)
    at_int_diff = abs(after_tax_int_check - after_tax_int_rep)
    ufcf_diff = abs(ufcf_0_check - ufcf_0)

    if lfcf_diff >= TOL_UFCF_M:
        errors.append(f"Levered FCF_0 mismatch: reported {_fmt_usd(levered_fcf_rep)}M vs recomputed {_fmt_usd(levered_fcf_check)}M.")
    if at_int_diff >= TOL_UFCF_M:
        errors.append(f"After-tax interest add-back mismatch: reported {_fmt_usd(after_tax_int_rep)}M vs recomputed {_fmt_usd(after_tax_int_check)}M.")
    if ufcf_diff >= TOL_UFCF_M:
        errors.append(f"UFCF_0 mismatch: reported {_fmt_usd(ufcf_0)}M vs recomputed {_fmt_usd(ufcf_0_check)}M.")

    w_e = e_val / (e_val + d_val)
    w_d = d_val / (e_val + d_val)
    kd_pretax = interest / d_val

    weights_rep = calc_out.get("weights")
    weights_ok = True
    weights_diff_max = 0.0
    if not isinstance(weights_rep, dict):
        weights_ok = False
        errors.append("calculated_outputs.weights is missing.")
    else:
        for wk, exp_w in (("w_e", w_e), ("w_d", w_d), ("kd_pretax", kd_pretax)):
            rv = weights_rep.get(wk)
            if not _is_finite_number(rv):
                weights_ok = False
                errors.append(f"calculated_outputs.weights.{wk} is missing or nonfinite.")
            else:
                d_w = abs(float(rv) - exp_w)
                weights_diff_max = max(weights_diff_max, d_w)
                if d_w >= TOL_WACC:
                    weights_ok = False
                    errors.append(f"weights.{wk} mismatch: reported {float(rv):.6f} vs recomputed {exp_w:.6f}.")

    # 2. Recompute Bear / Base / Bull WACC and full 5-Year Unlevered DCF
    kd_after_tax_base = kd_pretax * (1.0 - tax_rate)
    scenario_inputs = [
        ("Bear", tnx_high, kd_after_tax_base + 0.0050, g_bear, 0.0150, bank_targets["bank_target_low"], "Bank Low"),
        ("Base", tnx_cur,  kd_after_tax_base,          g_base, 0.0200, bank_targets["bank_target_mean"], "Bank Mean"),
        ("Bull", tnx_low,  kd_after_tax_base - 0.0025, g_bull, 0.0250, bank_targets["bank_target_high"], "Bank High"),
    ]

    recomputed_scenarios = {}
    for sc_name, sc_rf, sc_kd, sc_g5, sc_gt, sc_bt, sc_blbl in scenario_inputs:
        sc_ke = sc_rf + beta * erp
        sc_wacc = (w_e * sc_ke) + (w_d * sc_kd)
        if sc_wacc <= sc_gt:
            errors.append(f"WACC ({sc_wacc:.4f}) <= Terminal Growth ({sc_gt:.4f}) in {sc_name} scenario.")
            continue
        sc_rec = _recompute_scenario_dcf(ufcf_0_check, sc_wacc, sc_g5, sc_gt, cash, d_val, shares)
        sc_rec.update({
            "rf": sc_rf,
            "ke": sc_ke,
            "kd_after_tax": sc_kd,
            "wacc": sc_wacc,
            "g_5yr": sc_g5,
            "g_term": sc_gt,
            "bank_target": sc_bt,
            "bank_label": sc_blbl,
        })
        recomputed_scenarios[sc_name] = sc_rec

    if "Base" not in recomputed_scenarios:
        result["summary"] = f"[FAIL] Base scenario WACC <= terminal growth ({len(errors)} error(s))."
        print(result["summary"])
        for e in errors:
            print(f"  - {e}")
        return emit(1)

    all_reported = calc_out["scenarios"]
    if "Base" not in all_reported:
        errors.append("calculated_outputs.scenarios.Base is missing.")
        result["summary"] = "[FAIL] calculated_outputs.scenarios.Base is missing."
        print(result["summary"])
        return emit(1)

    base_rec = recomputed_scenarios["Base"]
    reported = all_reported["Base"]
    wacc_base = base_rec["wacc"]
    ev_check = base_rec["ev"]
    equity_check = base_rec["implied_equity"]
    price_check = base_rec["raw_price"]

    wacc_rep_ok = _is_finite_number(reported.get("wacc"))
    wacc_rep_val = float(reported["wacc"]) if wacc_rep_ok else None
    wacc_diff = abs(wacc_base - wacc_rep_val) if wacc_rep_ok else None

    ev_rep_ok = _is_finite_number(reported.get("enterprise_value"))
    ev_rep_val = float(reported["enterprise_value"]) if ev_rep_ok else None
    ev_diff = abs(ev_check - ev_rep_val) if ev_rep_ok else None

    eq_rep_raw = reported.get("implied_equity", reported.get("equity_value"))
    eq_rep_ok = _is_finite_number(eq_rep_raw)
    equity_reported = float(eq_rep_raw) if eq_rep_ok else None
    equity_diff = abs(equity_check - equity_reported) if eq_rep_ok else None

    base_price_ok, base_p_rep_str, base_p_rec_str, base_p_diff_str, base_p_diff, _ = (
        _check_scenario_price_and_nm(reported, base_rec)
    )

    # 3. Verify EVERY intermediate and output field across Bear, Base, Bull
    all_sc_ok = True
    all_intermediates_ok = True
    rep_status_parts = []
    rec_status_parts = []
    for sc_name in ["Bear", "Base", "Bull"]:
        if sc_name not in all_reported or sc_name not in recomputed_scenarios:
            all_sc_ok = False
            all_intermediates_ok = False
            errors.append(f"{sc_name} scenario missing from snapshot or failed WACC guardrail.")
            continue
        sc_rep = all_reported[sc_name]
        sc_rec = recomputed_scenarios[sc_name]

        # Rate intermediates (rf, ke, kd_after_tax, wacc, g_5yr, g_term)
        for rate_key in ("rf", "ke", "kd_after_tax", "wacc", "g_5yr", "g_term"):
            rv = sc_rep.get(rate_key)
            if not _is_finite_number(rv) or abs(float(rv) - sc_rec[rate_key]) >= TOL_WACC:
                all_intermediates_ok = False
                errors.append(f"{sc_name}.{rate_key} mismatch: reported={rv!r} vs recomputed={sc_rec[rate_key]:.6f}.")

        # Dollar intermediates (ufcf_year1, ufcf_year5, pv_ufcf_sum, tv_5, pv_tv)
        for dol_key in ("ufcf_year1", "ufcf_year5", "pv_ufcf_sum", "tv_5", "pv_tv"):
            rv = sc_rep.get(dol_key)
            if not _is_finite_number(rv) or abs(float(rv) - sc_rec[dol_key]) >= TOL_EV_M:
                all_intermediates_ok = False
                errors.append(f"{sc_name}.{dol_key} mismatch: reported={rv!r} vs recomputed={sc_rec[dol_key]:.4f}.")

        # EV & Implied Equity
        sc_ev_ok = _is_finite_number(sc_rep.get("enterprise_value")) and abs(sc_rec["ev"] - float(sc_rep["enterprise_value"])) < TOL_EV_M
        sc_eq_val = sc_rep.get("implied_equity", sc_rep.get("equity_value"))
        sc_eq_ok = _is_finite_number(sc_eq_val) and abs(sc_rec["implied_equity"] - float(sc_eq_val)) < TOL_EQUITY_M
        if "equity_value" in sc_rep and "implied_equity" in sc_rep:
            if not _is_finite_number(sc_rep["equity_value"]) or abs(float(sc_rep["equity_value"]) - float(sc_rep["implied_equity"])) >= TOL_EQUITY_M:
                sc_eq_ok = False
                errors.append(f"{sc_name}.equity_value disagrees with implied_equity.")

        sc_p_ok, _, _, sc_p_diff_str, _, sc_rep_tag = _check_scenario_price_and_nm(sc_rep, sc_rec)
        sc_rec_tag = "N/M" if sc_rec["expected_nm"] else "OK"
        rep_status_parts.append(f"{sc_name}={sc_rep_tag}")
        rec_status_parts.append(f"{sc_name}={sc_rec_tag}")

        # Bank target & label consistency
        exp_bt = sc_rec["bank_target"]
        rep_bt = sc_rep.get("bank_target")
        if "bank_label" in sc_rep and sc_rep.get("bank_label") != sc_rec["bank_label"]:
            all_intermediates_ok = False
            errors.append(f"{sc_name}.bank_label mismatch: reported={sc_rep.get('bank_label')!r} vs expected={sc_rec['bank_label']!r}.")
        if exp_bt is None:
            if rep_bt is not None:
                all_intermediates_ok = False
                errors.append(f"{sc_name}.bank_target mismatch: reported={rep_bt!r} vs top-level=None.")
        else:
            if not _is_finite_number(rep_bt) or abs(float(rep_bt) - exp_bt) >= 1e-2:
                all_intermediates_ok = False
                errors.append(f"{sc_name}.bank_target mismatch: reported={rep_bt!r} vs top-level={exp_bt:.2f}.")

        # Upside vs. market, Gap vs. bank, and Verdict
        rep_up = sc_rep.get("upside_vs_market_pct")
        rep_gap = sc_rep.get("gap_vs_bank_pct")
        rep_verdict = sc_rep.get("verdict")
        if sc_rec["expected_nm"]:
            exp_verdict = "N/M (EV < Debt)" if sc_rec["ev"] < d_val else "N/M (EV + Cash <= Debt)"
            if rep_up is not None:
                all_intermediates_ok = False
                errors.append(f"{sc_name}.upside_vs_market_pct must be null when N/M (got {rep_up!r}).")
            if rep_gap is not None:
                all_intermediates_ok = False
                errors.append(f"{sc_name}.gap_vs_bank_pct must be null when N/M (got {rep_gap!r}).")
        else:
            exp_verdict = "Undervalued" if sc_rec["raw_price"] >= price_cur else "Overvalued"
            exp_up = ((sc_rec["raw_price"] / price_cur) - 1.0) * 100.0
            if not _is_finite_number(rep_up) or abs(float(rep_up) - exp_up) >= TOL_PCT:
                all_intermediates_ok = False
                errors.append(f"{sc_name}.upside_vs_market_pct mismatch: reported={rep_up!r} vs recomputed={exp_up:.4f}%.")
            if exp_bt is None:
                if rep_gap is not None:
                    all_intermediates_ok = False
                    errors.append(f"{sc_name}.gap_vs_bank_pct must be null when bank_target is unavailable (got {rep_gap!r}).")
            else:
                exp_gap = ((sc_rec["raw_price"] / exp_bt) - 1.0) * 100.0
                if not _is_finite_number(rep_gap) or abs(float(rep_gap) - exp_gap) >= TOL_PCT:
                    all_intermediates_ok = False
                    errors.append(f"{sc_name}.gap_vs_bank_pct mismatch: reported={rep_gap!r} vs recomputed={exp_gap:.4f}%.")

        if rep_verdict != exp_verdict:
            all_intermediates_ok = False
            errors.append(f"{sc_name}.verdict mismatch: reported={rep_verdict!r} vs expected={exp_verdict!r}.")

        if not (sc_ev_ok and sc_eq_ok and sc_p_ok):
            all_sc_ok = False
            errors.append(
                f"{sc_name} scenario verification mismatch "
                f"(EV ok={sc_ev_ok}, Implied Equity ok={sc_eq_ok}, Price/N/M ok={sc_p_ok}: {sc_p_diff_str})."
            )

    # 4. Section 3 Sensitivity Table Verification
    sens_ok, sens_mismatches, sens_cells = _verify_sensitivity_table(
        calc_out.get("sensitivity_table"), ufcf_0_check, wacc_base, g_base, cash, d_val, shares, price_cur
    )
    if not sens_ok:
        for mm in sens_mismatches[:10]:
            errors.append(f"Sensitivity table mismatch: {mm}")
        if len(sens_mismatches) > 10:
            errors.append(f"Sensitivity table had {len(sens_mismatches) - 10} additional mismatches.")

    def _fmt_opt_pct(v, decimals: int = 4) -> str:
        return f"{float(v)*100:.{decimals}f}%" if _is_finite_number(v) else "missing/invalid"

    def _fmt_opt_usd_m(v) -> str:
        return f"{_fmt_usd(float(v))}M" if _is_finite_number(v) else "missing/invalid"

    w_e_rep_str = _fmt_opt_pct(weights_rep.get("w_e"), 2) if isinstance(weights_rep, dict) else "missing"
    w_d_rep_str = _fmt_opt_pct(weights_rep.get("w_d"), 2) if isinstance(weights_rep, dict) else "missing"
    kd_rep_str = _fmt_opt_pct(weights_rep.get("kd_pretax"), 2) if isinstance(weights_rep, dict) else "missing"
    weights_rep_summary = (
        f"W_e={w_e_rep_str}, W_d={w_d_rep_str}, Kd={kd_rep_str}"
        if isinstance(weights_rep, dict) else "missing"
    )
    wacc_diff_str = f"{wacc_diff:.6f}" if wacc_diff is not None else "N/A"
    wacc_diff_pp_str = f"{wacc_diff*100:.6f}pp" if wacc_diff is not None else "MISMATCH"
    ev_diff_str = f"${ev_diff:.4f}M" if ev_diff is not None else "MISMATCH"
    eq_diff_str = f"${equity_diff:.4f}M" if equity_diff is not None else "MISMATCH"

    print("=== INDEPENDENT UNLEVERED DCF (UFCF) VERIFICATION CHECK ===")
    print(f"Target Ticker:          {snap['ticker']} ({snap['fiscal_period']})")
    print(f"Recomputed Levered FCF: {_fmt_usd(levered_fcf_check)}M vs Reported: {_fmt_usd(levered_fcf_rep)}M (Diff: ${lfcf_diff:.4f}M)")
    print(f"Recomputed AfterTaxInt: {_fmt_usd(after_tax_int_check)}M vs Reported: {_fmt_usd(after_tax_int_rep)}M (Diff: ${at_int_diff:.4f}M)")
    print(f"Recomputed UFCF_0:      {_fmt_usd(ufcf_0_check)}M vs Reported: {_fmt_usd(ufcf_0)}M (Diff: ${ufcf_diff:.4f}M)")
    print(f"Recomputed Base WACC:   {wacc_base*100:.4f}% vs Reported: {_fmt_opt_pct(wacc_rep_val, 4)} (Diff: {wacc_diff_str})")
    print(f"Recomputed Base EV:     {_fmt_usd(ev_check)}M vs Reported: {_fmt_opt_usd_m(ev_rep_val)} (Diff: {ev_diff_str})")
    print(f"Recomputed Base Equity: {_fmt_usd(equity_check)}M vs Reported: {_fmt_opt_usd_m(equity_reported)} (Diff: {eq_diff_str})")
    print(f"Recomputed Base Price:  {base_p_rec_str} vs Reported: {base_p_rep_str} (Diff: {base_p_diff_str})")
    print(f"Scenario Intermediates: {'[PASS]' if (weights_ok and all_intermediates_ok) else '[FAIL]'} (W_e/W_d/Kd, Bear/Base/Bull WACC, PV/TV, Upside, Bank Gap, Verdict)")
    print(f"Scenario N/M Check:     Reported [{', '.join(rep_status_parts)}] vs Recomputed [{', '.join(rec_status_parts)}] -> {'[PASS]' if all_sc_ok else '[FAIL]'}")
    print(f"Sensitivity Grid Check: {sens_cells} cells -> {'[PASS]' if sens_ok else f'[FAIL] ({len(sens_mismatches)} mismatch(es))'}")

    result["checks"] = [
        {"metric": "Levered FCF_0", "unit": "$M",
         "reported": levered_fcf_rep, "recomputed": levered_fcf_check, "diff": lfcf_diff,
         "reported_str": f"{_fmt_usd(levered_fcf_rep)}M", "recomputed_str": f"{_fmt_usd(levered_fcf_check)}M",
         "diff_str": f"${lfcf_diff:.4f}M", "pass": lfcf_diff < TOL_UFCF_M},
        {"metric": "After-Tax Interest Add-Back", "unit": "$M",
         "reported": after_tax_int_rep, "recomputed": after_tax_int_check, "diff": at_int_diff,
         "reported_str": f"{_fmt_usd(after_tax_int_rep)}M", "recomputed_str": f"{_fmt_usd(after_tax_int_check)}M",
         "diff_str": f"${at_int_diff:.4f}M", "pass": at_int_diff < TOL_UFCF_M},
        {"metric": "UFCF_0", "unit": "$M",
         "reported": ufcf_0, "recomputed": ufcf_0_check, "diff": ufcf_diff,
         "reported_str": f"{_fmt_usd(ufcf_0)}M", "recomputed_str": f"{_fmt_usd(ufcf_0_check)}M",
         "diff_str": f"${ufcf_diff:.4f}M", "pass": ufcf_diff < TOL_UFCF_M},
        {"metric": "Capital Weights & Pre-Tax Kd", "unit": "max diff",
         "reported": weights_rep_summary,
         "recomputed": f"W_e={w_e*100:.2f}%, W_d={w_d*100:.2f}%, Kd={kd_pretax*100:.2f}%",
         "diff": weights_diff_max if weights_ok else None,
         "reported_str": weights_rep_summary,
         "recomputed_str": f"W_e={w_e*100:.2f}%, W_d={w_d*100:.2f}%, Kd={kd_pretax*100:.2f}%",
         "diff_str": f"{weights_diff_max*100:.6f}pp" if weights_ok else "MISMATCH", "pass": weights_ok},
        {"metric": "Base WACC", "unit": "%",
         "reported": wacc_rep_val, "recomputed": wacc_base, "diff": wacc_diff,
         "reported_str": _fmt_opt_pct(wacc_rep_val, 4), "recomputed_str": f"{wacc_base*100:.4f}%",
         "diff_str": wacc_diff_pp_str, "pass": (wacc_diff is not None and wacc_diff < TOL_WACC)},
        {"metric": "Enterprise Value (Base)", "unit": "$M",
         "reported": ev_rep_val, "recomputed": ev_check, "diff": ev_diff,
         "reported_str": _fmt_opt_usd_m(ev_rep_val), "recomputed_str": f"{_fmt_usd(ev_check)}M",
         "diff_str": ev_diff_str, "pass": (ev_diff is not None and ev_diff < TOL_EV_M)},
        {"metric": "Implied Equity (Base)", "unit": "$M",
         "reported": equity_reported, "recomputed": equity_check, "diff": equity_diff,
         "reported_str": _fmt_opt_usd_m(equity_reported), "recomputed_str": f"{_fmt_usd(equity_check)}M",
         "diff_str": eq_diff_str, "pass": (equity_diff is not None and equity_diff < TOL_EQUITY_M)},
        {"metric": "Intrinsic Share Price (Base)", "unit": "$ / N/M",
         "reported": reported.get("reported_price", reported.get("intrinsic_price")),
         "recomputed": "N/M" if base_rec["expected_nm"] else price_check,
         "diff": base_p_diff,
         "reported_str": base_p_rep_str, "recomputed_str": base_p_rec_str,
         "diff_str": base_p_diff_str, "pass": base_price_ok},
        {"metric": "All-Scenario Intermediates (Bear/Base/Bull)", "unit": "status",
         "reported": "Matched" if all_intermediates_ok else "Mismatch",
         "recomputed": "WACC, PV/TV, Upside, Bank Gap, Verdict",
         "diff": 0 if all_intermediates_ok else 1,
         "reported_str": "All matched" if all_intermediates_ok else "Mismatch detected",
         "recomputed_str": "WACC, PV/TV, Upside, Bank Gap, Verdict",
         "diff_str": "Exact" if all_intermediates_ok else "MISMATCH", "pass": all_intermediates_ok},
        {"metric": "Scenario N/M Status (Bear/Base/Bull)", "unit": "status",
         "reported": ", ".join(rep_status_parts), "recomputed": ", ".join(rec_status_parts),
         "diff": 0 if all_sc_ok else 1,
         "reported_str": ", ".join(rep_status_parts), "recomputed_str": ", ".join(rec_status_parts),
         "diff_str": "Exact" if all_sc_ok else "MISMATCH", "pass": all_sc_ok},
        {"metric": "Sensitivity Table (5x5 Grid)", "unit": "cells",
         "reported": f"{sens_cells} cells", "recomputed": f"{sens_cells} cells",
         "diff": len(sens_mismatches),
         "reported_str": f"{sens_cells} cells checked",
         "recomputed_str": f"{sens_cells - len(sens_mismatches)}/{sens_cells} exact",
         "diff_str": "Exact" if sens_ok else f"{len(sens_mismatches)} MISMATCH", "pass": sens_ok},
    ]

    # 5. Tri-State Growth Provenance Check (PASS | UNVERIFIED | FAIL)
    growth_lines, growth_status = check_growth_provenance(snap)
    print("\n=== GROWTH PROVENANCE CHECK ===")
    print(f"Growth source: {snap.get('growth_source')} | Spread source: {snap.get('spread_source')} | Status: {growth_status}")
    for ln in growth_lines:
        print(ln)
    result["growth_provenance"] = {
        "source": snap.get("growth_source"),
        "spread_source": snap.get("spread_source"),
        "lines": growth_lines,
        "status": growth_status,
        "pass": (growth_status == "PASS"),
    }

    if warnings:
        print(f"\n[DATA-QUALITY WARNINGS: {len(warnings)}]")
        for w in warnings:
            print(f"  - {w}")

    if errors:
        result["summary"] = f"[FAIL] Data-quality / arithmetic validation errors: {len(errors)}"
        print(f"\n{result['summary']}")
        for e in errors:
            print(f"  - {e}")
        return emit(1)

    if growth_status == "FAIL":
        result["summary"] = (
            "[FAIL] Growth provenance check FAILED: recorded scenario growth or growth_source "
            "does not match the documented rule recomputed from stored raw inputs."
        )
        print(f"\n{result['summary']}")
        return emit(1)

    if growth_status == "UNVERIFIED":
        if allow_missing_provenance:
            result["summary"] = (
                "[PASS - PROVENANCE UNVERIFIED] Arithmetic and sensitivity checks passed, "
                "but growth provenance is missing/unverified (--allow-missing-provenance enabled)."
            )
            print(f"\n{result['summary']}")
            return emit(0, outcome_override="PASS_UNVERIFIED_PROVENANCE")
        result["summary"] = (
            "[FAIL] Growth provenance is UNVERIFIED (missing provenance metadata). "
            "Missing provenance is not treated as a successful check; supply complete provenance "
            "or pass --allow-missing-provenance for legacy snapshots."
        )
        print(f"\n{result['summary']}")
        return emit(1, outcome_override="FAIL_UNVERIFIED_PROVENANCE")

    all_checks_passed = all(c["pass"] for c in result["checks"])
    if all_checks_passed:
        result["summary"] = (
            "[PASS] 0.00% discrepancy confirmed across Levered FCF_0, After-Tax Interest, UFCF_0, "
            "Capital Weights, Bear/Base/Bull WACC & DCF intermediates, Enterprise Value, Implied Equity, "
            "Intrinsic Share Price (incl. N/M iff Implied Equity <= 0), 5x5 Sensitivity Grid, and Growth Provenance."
        )
        print(f"\n{result['summary']}")
        return emit(0)

    result["summary"] = "[FAIL] Discrepancy detected between raw statement inputs and reported DCF output!"
    print(f"\n{result['summary']}")
    return emit(1)


def _expected_spread(snap):
    """Recompute the expected Bear/Bull spread from the recorded spread_source chain."""
    ss = snap.get("spread_source", "")
    if ss == "explicit_spread_override":
        v = snap.get("growth_spread_applied")
        return float(v) if _is_finite_number(v) else None
    if ss == "historical_revenue_growth_sigma":
        v = snap.get("historical_growth_sigma")
        return float(v) if _is_finite_number(v) else None
    if ss == "eia_aeo_band_default":
        return EIA_AEO_BAND_HALF_WIDTH
    return None


def check_growth_provenance(snap) -> tuple:
    """Recompute the documented growth rule from stored raw inputs and compare with the
    recorded Bear/Base/Bull scenario growth.

    Returns (status_lines, status) where status is strictly one of:
      - "PASS":       provenance present and recomputed rates match recorded rates
      - "UNVERIFIED": provenance missing (e.g., legacy snapshot) — NEVER treated as PASS
      - "FAIL":       mismatch, unrecognized growth_source, or corrupted/missing modern data
    """
    lines = []
    g_bear = float(snap.get("growth_5yr_bear"))
    g_base = float(snap.get("growth_5yr_base"))
    g_bull = float(snap.get("growth_5yr_bull"))
    gs = snap.get("growth_source")
    hist = snap.get("historical_growth_series")

    def cmp(rule, expected_bear, expected_base, expected_bull) -> bool:
        exp_bear = round(expected_bear, 4)
        exp_base = round(expected_base, 4)
        exp_bull = round(expected_bull, 4)
        ok = (abs(g_bear - exp_bear) <= TOL_GROWTH and
              abs(g_base - exp_base) <= TOL_GROWTH and
              abs(g_bull - exp_bull) <= TOL_GROWTH)
        lines.append(
            f"  - {rule}: expected Bear/Base/Bull = "
            f"{exp_bear*100:.2f}% / {exp_base*100:.2f}% / {exp_bull*100:.2f}% "
            f"vs recorded {g_bear*100:.2f}% / {g_base*100:.2f}% / {g_bull*100:.2f}% -> "
            + ("[PASS]" if ok else "[FAIL]"))
        return ok

    ss = snap.get("spread_source", "")
    override_spread_sources = (
        "explicit_spread_override",
        "historical_revenue_growth_sigma",
        "eia_aeo_band_default",
    )

    if isinstance(gs, str) and gs.startswith("trailing_"):
        if not isinstance(hist, dict):
            lines.append(f"  - Path A ({gs}): historical_growth_series missing -> [FAIL]")
            return lines, "FAIL"

        # Verify consistency of annual_values_m -> rates_chronological when present
        annual = hist.get("annual_values_m")
        raw_rates = hist.get("rates_chronological") or hist.get("rates_sorted") or []
        if not isinstance(raw_rates, list) or not all(_is_finite_number(r) for r in raw_rates):
            lines.append("  - Path A historical trimmed average: nonfinite or missing saved rates -> [FAIL]")
            return lines, "FAIL"

        # Check strict single-source series consistency (reject any cross-source splicing)
        consistency = hist.get("series_consistency")
        if isinstance(consistency, dict):
            mode = consistency.get("mode")
            if consistency.get("consistent") is False:
                lines.append(f"  - Historical series consistency check failed ({mode}) -> [FAIL]")
                return lines, "FAIL"
            if mode is not None and mode not in ("single_source_sec_edgar", "single_source_yfinance"):
                lines.append(f"  - Historical series uses disallowed cross-source mode ({mode}) -> [FAIL]")
                return lines, "FAIL"
        data_sources = hist.get("data_sources")
        if isinstance(data_sources, list) and len(set(data_sources)) > 1:
            lines.append(f"  - Historical series mixes multiple data_sources ({data_sources}) -> [FAIL]")
            return lines, "FAIL"
        if isinstance(annual, list):
            row_sources = {a.get("source") for a in annual if isinstance(a, dict) and a.get("source")}
            if len(row_sources) > 1:
                lines.append(f"  - Historical annual_values_m splices multiple sources ({sorted(row_sources)}) -> [FAIL]")
                return lines, "FAIL"

        # Recompute YoY rates from annual_values_m if provided
        if isinstance(annual, list) and len(annual) >= 3 and hist.get("rates_chronological"):
            recomp_rates = []
            for i in range(1, len(annual)):
                a_new = annual[i - 1]
                a_old = annual[i]
                if not (_is_finite_number(a_new.get("value_m")) and _is_finite_number(a_old.get("value_m"))):
                    continue
                v_new = float(a_new["value_m"])
                v_old = float(a_old["value_m"])
                try:
                    gap_days = (datetime.date.fromisoformat(a_new["period"]) - datetime.date.fromisoformat(a_old["period"])).days
                except (KeyError, TypeError, ValueError):
                    gap_days = 365
                if not (330 <= gap_days <= 400) or v_old <= 0 or v_new <= 0:
                    continue
                recomp_rates.append(v_new / v_old - 1.0)
            rec_ch = hist["rates_chronological"]
            if len(recomp_rates) >= len(rec_ch):
                for r_rec, r_rep in zip(recomp_rates[:len(rec_ch)], rec_ch):
                    if abs(r_rec - float(r_rep)) > 2e-3:
                        lines.append(
                            f"  - Historical annual_values_m YoY rate mismatch: recomputed {r_rec*100:.2f}% vs stored {float(r_rep)*100:.2f}% -> [FAIL]"
                        )
                        return lines, "FAIL"

        sorted_rates = sorted(float(r) for r in raw_rates)
        if len(sorted_rates) < 2:
            lines.append("  - Path A historical trimmed average: fewer than 2 saved growth rates -> [FAIL]")
            return lines, "FAIL"
        n = len(sorted_rates)
        k = (n + 1) // 2
        exp_bear = sum(sorted_rates[:k]) / k
        exp_base = sum(sorted_rates) / n
        exp_bull = sum(sorted_rates[-k:]) / k

        # Verify Section 1 displayed subfields inside historical_growth_series match recomputed values
        if "n" in hist and hist.get("n") != n:
            lines.append(f"  - historical_growth_series.n mismatch: stored={hist.get('n')!r} vs recomputed={n} -> [FAIL]")
            return lines, "FAIL"
        if "k" in hist and hist.get("k") != k:
            lines.append(f"  - historical_growth_series.k mismatch: stored={hist.get('k')!r} vs recomputed={k} -> [FAIL]")
            return lines, "FAIL"
        if "rates_sorted" in hist:
            rs = hist.get("rates_sorted")
            if (not isinstance(rs, list) or len(rs) != len(sorted_rates)
                    or not all(_is_finite_number(x) and abs(float(x) - y) <= TOL_GROWTH for x, y in zip(rs, sorted_rates))):
                lines.append("  - historical_growth_series.rates_sorted disagrees with sorted rates_chronological -> [FAIL]")
                return lines, "FAIL"
        for sub_k, exp_v in (("bear", exp_bear), ("base", exp_base), ("bull", exp_bull)):
            if sub_k in hist:
                sv = hist.get(sub_k)
                if not _is_finite_number(sv) or abs(float(sv) - exp_v) > TOL_GROWTH:
                    lines.append(
                        f"  - historical_growth_series.{sub_k} mismatch: stored={sv!r} vs recomputed={exp_v:.6f} -> [FAIL]"
                    )
                    return lines, "FAIL"

        series = hist.get("series", "?")
        spread = _expected_spread(snap)
        if ss in override_spread_sources and spread is not None:
            ok = cmp(
                f"Path A historical {series} mean (n={n}) preserved + override spread ({ss})",
                exp_base - spread, exp_base, exp_base + spread
            )
        else:
            if n == 5 and k == 3:
                desc = f"Path A historical {series} trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5))"
            else:
                desc = f"Path A historical {series} trimmed average (n={n}, k={k}: mean(bottom {k}) / mean(all {n}) / mean(top {k}))"
            ok = cmp(desc, exp_bear, exp_base, exp_bull)

        srcs = hist.get("data_sources") or []
        cons_mode = consistency.get("mode") if isinstance(consistency, dict) else None
        sec_tag = hist.get("sec_edgar_tag")
        sec_cik = hist.get("sec_edgar_cik")
        if sec_tag and sec_cik:
            detail = f"SEC EDGAR CIK {sec_cik}, {sec_tag}"
            if cons_mode:
                detail += f", mode={cons_mode}"
            lines.append(f"  - Historical series sources: {', '.join(srcs) or 'sec_edgar_10k_xbrl'} ({detail})")
        return lines, ("PASS" if ok else "FAIL")

    if gs == "analyst_earnings_growth_yfinance":
        raw = snap.get("earnings_g_raw")
        spread = _expected_spread(snap)
        if not _is_finite_number(raw) or spread is None:
            lines.append("  - UNVERIFIED: analyst path recorded but earnings_g_raw / spread provenance missing.")
            return lines, "UNVERIFIED"
        base_exp = float(raw)
        ok = cmp(f"Path B analyst earnings growth (raw {base_exp*100:.2f}%, unclamped) + spread",
                 base_exp - spread, base_exp, base_exp + spread)
        return lines, ("PASS" if ok else "FAIL")

    if gs == "eia_aeo_market_growth_fallback":
        spread = _expected_spread(snap)
        if spread is None:
            lines.append("  - UNVERIFIED: spread provenance missing for EIA fallback path.")
            return lines, "UNVERIFIED"
        base_exp = EIA_AEO_GROWTH_REFERENCE
        ok = cmp(f"Path B EIA AEO Reference anchor (raw {base_exp*100:.2f}%, unclamped) + spread",
                 base_exp - spread, base_exp, base_exp + spread)
        return lines, ("PASS" if ok else "FAIL")

    if gs == "explicit_market_growth_override":
        raw = snap.get("market_growth_base_raw")
        spread = _expected_spread(snap)
        if not _is_finite_number(raw) or spread is None:
            lines.append("  - UNVERIFIED: override path recorded but market_growth_base_raw / spread provenance missing.")
            return lines, "UNVERIFIED"
        base_exp = float(raw)
        ok = cmp(f"Path B explicit override (raw {base_exp*100:.2f}%, unclamped) + spread",
                 base_exp - spread, base_exp, base_exp + spread)
        return lines, ("PASS" if ok else "FAIL")

    if gs in (None, "", "verified_snapshot"):
        lines.append("  - UNVERIFIED: growth provenance not recorded in snapshot (missing provenance).")
        return lines, "UNVERIFIED"

    lines.append(f"  - FAIL: unrecognized growth_source {gs!r}.")
    return lines, "FAIL"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify Unlevered DCF output against raw snapshot (arithmetic, sensitivity, finiteness, currency & provenance checks).")
    parser.add_argument("--snapshot", required=True, help="Path to saved JSON snapshot")
    parser.add_argument("--json-out", default="",
                        help="Optional path to write a machine-readable verification result summary (JSON)")
    parser.add_argument("--allow-missing-provenance", action="store_true",
                        help="Allow legacy snapshots with missing growth provenance to exit 0 (still labeled UNVERIFIED, never PASS).")
    args = parser.parse_args()
    sys.exit(verify_snapshot(args.snapshot, args.json_out, allow_missing_provenance=args.allow_missing_provenance))
