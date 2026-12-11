#!/usr/bin/env python3
"""
Independent Verification Script for Utilities Unlevered DCF (UFCF) Workflow
Place this file at: final-project/scripts/dcf_verification_script.py

Re-reads the saved statement snapshot and performs two kinds of checks:

A) DATA-QUALITY SANITY CHECKS
   Hard failures (exit 1): non-positive UFCF_0 / shares / price / market cap / debt,
   negative cash, effective tax rate outside [0,1], implausible ERP, and
   WACC <= terminal growth in the Base scenario.
   Warnings (printed, non-fatal): implausible OCF/CapEx coverage, out-of-range beta,
   TNX yields, growth rates outside the workflow's [-2%, 12%] advisory band, and
   violated Bear <= Base <= Bull growth / TNX ordering.

B) INDEPENDENT ARITHMETIC VERIFICATION (Base case + all-scenario N/M check)
   Independently verifies the Unlevered FCF derivation (OCF - CapEx + Interest * (1 - TaxRate)),
   bottom-up WACC, Enterprise Value, raw Implied Equity (EV + Cash - Total Debt), and
   Intrinsic Share Price. Under Option 8, asserts that reported_price == "N/M" if and only if
   recomputed implied_equity <= 0 (otherwise runs the standard numeric tolerance check), across
   Base as well as Bear and Bull scenarios.

C) GROWTH PROVENANCE CHECK
   Recomputes the documented growth rule from the stored raw inputs and compares with the
   recorded Bear/Base/Bull scenario growth. Path A (historical trimmed average over up to 5
   sorted YoY rates g_(1) <= ... <= g_(n), k = (n + 1) // 2) recomputes Bear = mean(bottom k),
   Base = mean(all n), Bull = mean(top k) directly from the saved historical growth series;
   Path B (analyst / EIA / explicit override) must equal the stored raw input with
   Bear = Base - spread, Bull = Base + spread, spread from the recorded spread_source chain
   (explicit override -> historical revenue sigma -> EIA AEO band half-width).
   Snapshots without provenance keys are reported as SKIP (legacy), not a failure.
"""

import argparse
import json
import sys

TOL_UFCF_M = 1e-2   # $0.01M
TOL_WACC = 1e-6
TOL_EV_M = 1e-2     # $0.01M
TOL_EQUITY_M = 1e-2 # $0.01M
TOL_PRICE = 1e-4
TOL_GROWTH = 5e-4   # growth provenance recompute tolerance (0.05pp)

# US EIA AEO electricity-demand band, mirrored from the workflow script
EIA_AEO_GROWTH_LOW = 0.009
EIA_AEO_GROWTH_REFERENCE = 0.013
EIA_AEO_GROWTH_HIGH = 0.016
EIA_AEO_BAND_HALF_WIDTH = (EIA_AEO_GROWTH_HIGH - EIA_AEO_GROWTH_LOW) / 2.0  # 0.0035


def _fmt_usd(v: float) -> str:
    """Format USD amount cleanly (e.g. $1,768.22 or -$2,749.99)."""
    return f"-${abs(v):,.2f}" if v < 0 else f"${v:,.2f}"


def _recompute_scenario_dcf(ufcf_0: float, wacc: float, g_5yr: float, g_term: float,
                            cash: float, debt: float, shares: float) -> dict:
    """Independently recompute 5-year Unlevered DCF for a single scenario."""
    pv_ufcf_sum = 0.0
    ufcf_5 = 0.0
    for t in range(1, 6):
        ufcf_t = ufcf_0 * ((1.0 + g_5yr) ** t)
        pv_ufcf_sum += ufcf_t / ((1.0 + wacc) ** t)
        if t == 5:
            ufcf_5 = ufcf_t
    tv_5 = (ufcf_5 * (1.0 + g_term)) / (wacc - g_term)
    pv_tv = tv_5 / ((1.0 + wacc) ** 5)
    ev = pv_ufcf_sum + pv_tv
    implied_equity = ev + cash - debt
    raw_price = implied_equity / shares
    return {
        "ev": ev,
        "implied_equity": implied_equity,
        "raw_price": raw_price,
        "expected_nm": implied_equity <= 0,
    }


def _check_scenario_price_and_nm(rep: dict, recomp: dict) -> tuple:
    """Verify Option 8 price rule for a scenario:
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
    if "price_status" in rep and (rep["price_status"] == "N/M") != is_reported_nm:
        flag_consistent = False

    expected_nm = recomp["expected_nm"]
    if expected_nm:
        ok = is_reported_nm and flag_consistent
        rep_str = "N/M" if is_reported_nm else (
            f"{_fmt_usd(float(reported_price))}" if isinstance(reported_price, (int, float)) else str(reported_price)
        )
        rec_str = "N/M (Equity <= 0)"
        if ok:
            diff_str = "Exact (N/M)"
        elif not is_reported_nm:
            diff_str = "MISMATCH (expected N/M)"
        else:
            diff_str = "MISMATCH (flag inconsistent)"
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
        rep_val = float(reported_price)
        p_diff = abs(recomp["raw_price"] - rep_val)
        ok = (p_diff < TOL_PRICE) and flag_consistent
        diff_str = f"${p_diff:.6f}" if flag_consistent else f"${p_diff:.6f} (flag inconsistent)"
        return ok, f"${rep_val:.4f}", f"${recomp['raw_price']:.4f}", diff_str, p_diff, "OK"


def verify_snapshot(snapshot_path: str, json_out: str = "") -> int:
    """Verify a saved snapshot. Returns an exit code (0 = PASS, 1 = FAIL).

    If json_out is non-empty, writes a machine-readable result summary (reported vs
    recomputed vs diff, growth provenance, warnings, outcome) to that path before
    returning, so the workflow can embed the actual result in the report's Section 6.
    """
    with open(snapshot_path, "r", encoding="utf-8") as f:
        snap = json.load(f)

    errors = []
    warnings = []
    result = {
        "ticker": snap.get("ticker"),
        "fiscal_period": snap.get("fiscal_period"),
        "checks": [],
        "growth_provenance": None,
        "warnings": [],
        "errors": [],
        "summary": "",
        "outcome": "PASS",
        "exit_code": 0,
    }

    def emit(code: int) -> int:
        result["exit_code"] = code
        result["outcome"] = "FAIL" if code != 0 else "PASS"
        if json_out:
            try:
                with open(json_out, "w", encoding="utf-8") as f:
                    json.dump(result, f, indent=2)
            except OSError as exc:
                print(f"[WARN] Could not write verification JSON {json_out}: {exc}", file=sys.stderr)
        return code

    def hard(cond, msg):
        if cond:
            errors.append(msg)

    def warn(cond, msg):
        if cond:
            warnings.append(msg)

    # ---- Raw inputs shared by both sections ----
    ocf = float(snap["operating_cash_flow"])
    capex = float(snap["capex"])
    interest = float(snap["interest_expense"])
    tax_rate = float(snap["effective_tax_rate"])
    e_val = float(snap["market_cap"])
    d_val = float(snap["total_debt"])
    cash = float(snap["cash"])
    shares = float(snap["shares_outstanding"])
    price_cur = float(snap["current_price"])
    beta = float(snap["beta"])
    erp = float(snap["erp_damodaran"])
    tnx_cur = float(snap["tnx_current"])
    tnx_high = float(snap["tnx_52w_high"])
    tnx_low = float(snap["tnx_52w_low"])
    g_bear = float(snap["growth_5yr_bear"])
    g_base = float(snap["growth_5yr_base"])
    g_bull = float(snap["growth_5yr_bull"])
    ufcf_0 = float(snap["ufcf_0"])

    # =====================================================================
    # A) DATA-QUALITY SANITY CHECKS
    # =====================================================================
    # Hard failures: inputs that make the DCF invalid or meaningless
    hard(ufcf_0 <= 0, f"ufcf_0 = ${ufcf_0:,.2f}M is not positive.")
    hard(shares <= 0, f"shares_outstanding = {shares:,.2f}M is not positive.")
    hard(price_cur <= 0, f"current_price = ${price_cur:.2f} is not positive.")
    hard(e_val <= 0, f"market_cap = ${e_val:,.2f}M is not positive.")
    hard(d_val <= 0, f"total_debt = ${d_val:,.2f}M is not positive.")
    hard(cash < 0, f"cash = ${cash:,.2f}M is negative.")
    hard(not (0.0 <= tax_rate <= 1.0), f"effective_tax_rate = {tax_rate:.4f} is outside [0, 1].")
    hard(not (0.01 <= erp <= 0.10), f"erp_damodaran = {erp:.4f} is outside expected range [1%, 10%].")

    # WACC vs terminal growth guardrail (Base scenario; matches original check)
    kd_pretax = interest / d_val if d_val > 0 else 0.045
    kd_base = kd_pretax * (1.0 - tax_rate)
    w_e = e_val / (e_val + d_val)
    w_d = d_val / (e_val + d_val)
    ke_base = tnx_cur + beta * erp
    wacc_base = (w_e * ke_base) + (w_d * kd_base)
    g_term = 0.0200  # Federal Reserve 2.0% long-run inflation target
    hard(wacc_base <= g_term, f"WACC ({wacc_base:.4f}) <= Terminal Growth ({g_term:.4f}) in Base scenario.")

    # Data-plausibility warnings (informational; do not fail the run)
    if capex > 0:
        coverage = ocf / capex
        warn(coverage < 1.0,
             f"OCF/CapEx coverage = {coverage:.2f}x < 1.0x -> Levered FCF is negative ({_fmt_usd(ocf - capex)}M). "
             "Common in heavy utility CapEx cycles; consider --normalize-window 3.")
        warn(coverage > 5.0,
             f"OCF/CapEx coverage = {coverage:.2f}x is unusually high; verify the CapEx figure.")
    warn(not (0.1 <= beta <= 3.0), f"beta = {beta:.3f} is outside the typical range [0.1, 3.0].")
    for label, v in [("tnx_current", tnx_cur), ("tnx_52w_high", tnx_high), ("tnx_52w_low", tnx_low)]:
        warn(not (0.005 <= v <= 0.10), f"{label} = {v:.4f} is outside the expected range [0.5%, 10%].")
    warn(not (tnx_low <= tnx_cur <= tnx_high),
         f"TNX ordering violated: low = {tnx_low:.4f}, current = {tnx_cur:.4f}, high = {tnx_high:.4f}.")
    warn(not (g_bear <= g_base <= g_bull),
         f"Growth ordering violated: Bear = {g_bear:.4f}, Base = {g_base:.4f}, Bull = {g_bull:.4f} (expected Bear <= Base <= Bull).")
    # Growth advisory band aligned with the workflow's SUGGESTED_GROWTH_* constants
    # ([-2%, 12%]): the workflow flags (not clamps) values outside this sector-realistic
    # range, so the verifier must use the same band instead of a stricter one.
    for label, v in [("growth_5yr_bear", g_bear), ("growth_5yr_base", g_base), ("growth_5yr_bull", g_bull)]:
        warn(not (-0.02 <= v <= 0.12), f"{label} = {v:.4f} is outside the suggested advisory range [-2%, 12%] (workflow flags, not clamps).")

    # Sample-size advisory warning for historical trimmed-average growth when n < 5
    hist_series = snap.get("historical_growth_series")
    if isinstance(hist_series, dict) and hist_series.get("rates_sorted"):
        hist_n = len(hist_series.get("rates_chronological") or hist_series.get("rates_sorted"))
        if hist_n < 5:
            skipped = hist_series.get("skipped_periods") or []
            skip_txt = f" (skipped: {', '.join(skipped)})" if skipped else ""
            warn(True,
                 f"Historical growth series has n={hist_n} (< 5 target YoY rates){skip_txt}; "
                 f"trimmed-average split uses k={(hist_n + 1) // 2} (no silent clamping).")

    # =====================================================================
    # B) INDEPENDENT ARITHMETIC VERIFICATION (Base case + all-scenario N/M)
    # =====================================================================
    # 1. Independently verify Unlevered Free Cash Flow (UFCF_0) from statement lines
    levered_fcf_check = ocf - capex
    after_tax_int_check = interest * (1.0 - tax_rate)
    ufcf_0_check = levered_fcf_check + after_tax_int_check
    ufcf_diff = abs(ufcf_0_check - ufcf_0)

    # 2. Independently recompute Bear / Base / Bull Bottom-Up WACC and 5-Year Unlevered DCF
    kd_after_tax_base = kd_pretax * (1.0 - tax_rate)
    scenario_inputs = [
        ("Bear", tnx_high, kd_after_tax_base + 0.0050, g_bear, 0.0150),
        ("Base", tnx_cur,  kd_after_tax_base,          g_base, 0.0200),
        ("Bull", tnx_low,  kd_after_tax_base - 0.0025, g_bull, 0.0250),
    ]

    recomputed_scenarios = {}
    for sc_name, sc_rf, sc_kd, sc_g5, sc_gt in scenario_inputs:
        sc_ke = sc_rf + beta * erp
        sc_wacc = (w_e * sc_ke) + (w_d * sc_kd)
        if sc_wacc <= sc_gt:
            if sc_name == "Base":
                result["summary"] = f"[FAIL] WACC ({sc_wacc:.4f}) <= Terminal Growth ({sc_gt:.4f})"
                print(result["summary"])
                return emit(1)
            errors.append(f"WACC ({sc_wacc:.4f}) <= Terminal Growth ({sc_gt:.4f}) in {sc_name} scenario.")
            continue
        sc_rec = _recompute_scenario_dcf(ufcf_0_check, sc_wacc, sc_g5, sc_gt, cash, d_val, shares)
        sc_rec["wacc"] = sc_wacc
        recomputed_scenarios[sc_name] = sc_rec

    base_rec = recomputed_scenarios["Base"]
    wacc_base = base_rec["wacc"]
    ev_check = base_rec["ev"]
    equity_check = base_rec["implied_equity"]
    price_check = base_rec["raw_price"]

    # 3. Compare Base case with recorded workflow output
    all_reported = snap["calculated_outputs"]["scenarios"]
    reported = all_reported["Base"]
    wacc_diff = abs(wacc_base - float(reported["wacc"]))
    ev_diff = abs(ev_check - float(reported["enterprise_value"]))
    equity_reported = float(reported.get("implied_equity", reported["equity_value"]))
    equity_diff = abs(equity_check - equity_reported)

    base_price_ok, base_p_rep_str, base_p_rec_str, base_p_diff_str, base_p_diff, _ = (
        _check_scenario_price_and_nm(reported, base_rec)
    )

    # 3b. Verify Option 8 (EV, Implied Equity, and N/M iff Implied Equity <= 0) across all scenarios
    all_sc_ok = True
    rep_status_parts = []
    rec_status_parts = []
    for sc_name in ["Bear", "Base", "Bull"]:
        if sc_name not in all_reported or sc_name not in recomputed_scenarios:
            all_sc_ok = False
            continue
        sc_rep = all_reported[sc_name]
        sc_rec = recomputed_scenarios[sc_name]
        sc_ev_ok = abs(sc_rec["ev"] - float(sc_rep["enterprise_value"])) < TOL_EV_M
        sc_eq_rep = float(sc_rep.get("implied_equity", sc_rep["equity_value"]))
        sc_eq_ok = abs(sc_rec["implied_equity"] - sc_eq_rep) < TOL_EQUITY_M
        sc_p_ok, _, _, sc_p_diff_str, _, sc_rep_tag = _check_scenario_price_and_nm(sc_rep, sc_rec)
        sc_rec_tag = "N/M" if sc_rec["expected_nm"] else "OK"
        rep_status_parts.append(f"{sc_name}={sc_rep_tag}")
        rec_status_parts.append(f"{sc_name}={sc_rec_tag}")
        if not (sc_ev_ok and sc_eq_ok and sc_p_ok):
            all_sc_ok = False
            errors.append(
                f"{sc_name} scenario verification mismatch "
                f"(EV ok={sc_ev_ok}, Implied Equity ok={sc_eq_ok}, Price/N/M ok={sc_p_ok}: {sc_p_diff_str})."
            )

    print("=== INDEPENDENT UNLEVERED DCF (UFCF) VERIFICATION CHECK ===")
    print(f"Target Ticker:          {snap['ticker']} ({snap['fiscal_period']})")
    print(f"Recomputed UFCF_0:      {_fmt_usd(ufcf_0_check)}M vs Reported: {_fmt_usd(ufcf_0)}M (Diff: ${ufcf_diff:.4f}M)")
    print(f"Recomputed Base WACC:   {wacc_base*100:.4f}% vs Reported: {reported['wacc']*100:.4f}% (Diff: {wacc_diff:.6f})")
    print(f"Recomputed Base EV:     {_fmt_usd(ev_check)}M vs Reported: {_fmt_usd(float(reported['enterprise_value']))}M (Diff: ${ev_diff:.4f}M)")
    print(f"Recomputed Base Equity: {_fmt_usd(equity_check)}M vs Reported: {_fmt_usd(equity_reported)}M (Diff: ${equity_diff:.4f}M)")
    print(f"Recomputed Base Price:  {base_p_rec_str} vs Reported: {base_p_rep_str} (Diff: {base_p_diff_str})")
    print(f"Scenario N/M Check:     Reported [{', '.join(rep_status_parts)}] vs Recomputed [{', '.join(rec_status_parts)}] -> {'[PASS]' if all_sc_ok else '[FAIL]'}")

    result["checks"] = [
        {"metric": "UFCF_0", "unit": "$M",
         "reported": ufcf_0, "recomputed": ufcf_0_check, "diff": ufcf_diff,
         "reported_str": f"{_fmt_usd(ufcf_0)}M", "recomputed_str": f"{_fmt_usd(ufcf_0_check)}M",
         "diff_str": f"${ufcf_diff:.4f}M", "pass": ufcf_diff < TOL_UFCF_M},
        {"metric": "Base WACC", "unit": "%",
         "reported": float(reported["wacc"]), "recomputed": wacc_base, "diff": wacc_diff,
         "reported_str": f"{float(reported['wacc'])*100:.4f}%", "recomputed_str": f"{wacc_base*100:.4f}%",
         "diff_str": f"{wacc_diff*100:.6f}pp", "pass": wacc_diff < TOL_WACC},
        {"metric": "Enterprise Value (Base)", "unit": "$M",
         "reported": float(reported["enterprise_value"]), "recomputed": ev_check, "diff": ev_diff,
         "reported_str": f"{_fmt_usd(float(reported['enterprise_value']))}M", "recomputed_str": f"{_fmt_usd(ev_check)}M",
         "diff_str": f"${ev_diff:.4f}M", "pass": ev_diff < TOL_EV_M},
        {"metric": "Implied Equity (Base)", "unit": "$M",
         "reported": equity_reported, "recomputed": equity_check, "diff": equity_diff,
         "reported_str": f"{_fmt_usd(equity_reported)}M", "recomputed_str": f"{_fmt_usd(equity_check)}M",
         "diff_str": f"${equity_diff:.4f}M", "pass": equity_diff < TOL_EQUITY_M},
        {"metric": "Intrinsic Share Price (Base)", "unit": "$ / N/M",
         "reported": reported.get("reported_price", reported.get("intrinsic_price")),
         "recomputed": "N/M" if base_rec["expected_nm"] else price_check,
         "diff": base_p_diff,
         "reported_str": base_p_rep_str, "recomputed_str": base_p_rec_str,
         "diff_str": base_p_diff_str, "pass": base_price_ok},
        {"metric": "Scenario N/M Status (Bear/Base/Bull)", "unit": "status",
         "reported": ", ".join(rep_status_parts), "recomputed": ", ".join(rec_status_parts),
         "diff": 0 if all_sc_ok else 1,
         "reported_str": ", ".join(rep_status_parts), "recomputed_str": ", ".join(rec_status_parts),
         "diff_str": "Exact" if all_sc_ok else "MISMATCH", "pass": all_sc_ok},
    ]

    # 4b. Growth-provenance check: recompute the documented growth rule from stored raw
    #     inputs and compare with the recorded Bear/Base/Bull scenario growth. This makes
    #     "how was growth calculated" checkable end-to-end instead of arithmetic-only.
    growth_lines, growth_ok = check_growth_provenance(snap)
    print("\n=== GROWTH PROVENANCE CHECK ===")
    print(f"Growth source: {snap.get('growth_source')} | Spread source: {snap.get('spread_source')}")
    for ln in growth_lines:
        print(ln)
    result["growth_provenance"] = {
        "source": snap.get("growth_source"),
        "spread_source": snap.get("spread_source"),
        "lines": growth_lines,
        "pass": growth_ok,
    }

    # 5. Report data-quality findings
    result["warnings"] = warnings
    if warnings:
        print(f"\n[DATA-QUALITY WARNINGS: {len(warnings)}]")
        for w in warnings:
            print(f"  - {w}")

    if errors:
        result["errors"] = errors
        result["summary"] = f"[FAIL] Data-quality / arithmetic validation errors: {len(errors)}"
        print(f"\n{result['summary']}")
        for e in errors:
            print(f"  - {e}")
        return emit(1)

    if not growth_ok:
        result["summary"] = ("[FAIL] Growth provenance mismatch: recorded scenario growth does not match "
                             "the documented rule recomputed from stored raw inputs.")
        print(result["summary"])
        return emit(1)

    if (ufcf_diff < TOL_UFCF_M and wacc_diff < TOL_WACC and ev_diff < TOL_EV_M
            and equity_diff < TOL_EQUITY_M and base_price_ok and all_sc_ok):
        result["summary"] = (
            "[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, "
            "Implied Equity, and Intrinsic Share Price (incl. N/M iff Implied Equity <= 0)."
        )
        print(result["summary"])
        return emit(0)
    result["summary"] = "[FAIL] Discrepancy detected between raw statement inputs and reported DCF output!"
    print(result["summary"])
    return emit(1)


def _expected_spread(snap):
    """Recompute the expected Bear/Bull spread from the recorded spread_source chain."""
    ss = snap.get("spread_source", "")
    if ss == "explicit_spread_override":
        v = snap.get("growth_spread_applied")
        return float(v) if v is not None else None
    if ss == "historical_revenue_growth_sigma":
        v = snap.get("historical_growth_sigma")
        return float(v) if v is not None else None
    if ss == "eia_aeo_band_default":
        return EIA_AEO_BAND_HALF_WIDTH
    return None


def check_growth_provenance(snap):
    """Recompute the documented growth rule from stored raw inputs and compare with the
    recorded Bear/Base/Bull scenario growth. Returns (status_lines, ok).

    - Path A (historical trimmed average over saved YoY rates g_(1) <= ... <= g_(n),
      with k = (n + 1) // 2):
        n = 5: Bear = mean(g_(1..3)), Base = mean(g_(1..5)), Bull = mean(g_(3..5))
        n >= 2: Bear = mean(bottom k), Base = mean(all n), Bull = mean(top k)
      Recomputed directly from the raw saved historical growth series in the snapshot.
    - Legacy Path A (trailing percentiles): Bear/Base/Bull must equal raw P25/P50/P75.
    - Path B (analyst / EIA / override): Base must equal the stored raw input and
      Bear = Base - spread, Bull = Base + spread, with spread from the recorded
      spread_source chain (explicit override -> historical sigma -> EIA AEO band).
    Snapshots without the required provenance keys are reported as SKIP (legacy),
    which is informational, not a failure.
    """
    lines = []
    g_bear = float(snap.get("growth_5yr_bear", float("nan")))
    g_base = float(snap.get("growth_5yr_base", float("nan")))
    g_bull = float(snap.get("growth_5yr_bull", float("nan")))
    gs = snap.get("growth_source", "")
    hist = snap.get("historical_growth_series") or {}
    pcts = snap.get("growth_percentiles") or {}

    def cmp(rule, expected_bear, expected_base, expected_bull):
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

    ok_all = True
    ss = snap.get("spread_source", "")
    override_spread_sources = ("explicit_spread_override",
                               "historical_revenue_growth_sigma",
                               "eia_aeo_band_default")
    if gs.startswith("trailing_") and hist:
        raw_rates = hist.get("rates_chronological") or hist.get("rates_sorted") or []
        sorted_rates = sorted(float(r) for r in raw_rates if float(r) == float(r))
        if len(sorted_rates) < 2:
            lines.append("  - Path A historical trimmed average: fewer than 2 saved growth rates -> [FAIL]")
            return lines, False
        n = len(sorted_rates)
        k = (n + 1) // 2
        exp_bear = sum(sorted_rates[:k]) / k
        exp_base = sum(sorted_rates) / n
        exp_bull = sum(sorted_rates[-k:]) / k
        series = hist.get("series", "?")
        spread = _expected_spread(snap)
        if ss in override_spread_sources and spread is not None:
            ok_all = cmp(
                f"Path A historical {series} mean (n={n}) preserved + override spread ({ss})",
                exp_base - spread, exp_base, exp_base + spread
            ) and ok_all
        else:
            if n == 5 and k == 3:
                desc = f"Path A historical {series} trimmed average (n=5: mean(g_1..3) / mean(g_1..5) / mean(g_3..5))"
            else:
                desc = f"Path A historical {series} trimmed average (n={n}, k={k}: mean(bottom {k}) / mean(all {n}) / mean(top {k}))"
            ok_all = cmp(desc, exp_bear, exp_base, exp_bull) and ok_all
        sec_added = hist.get("sec_edgar_years_added") or []
        if sec_added:
            lines.append(
                f"  - Historical series sources: {', '.join(hist.get('data_sources') or ['yfinance_financials', 'sec_edgar_10k_xbrl'])} "
                f"(SEC EDGAR CIK {hist.get('sec_edgar_cik')}, {hist.get('sec_edgar_tag')}: backfilled {', '.join(sec_added)})"
            )
    elif gs.startswith("trailing_") and pcts:
        spread = _expected_spread(snap)
        if ss in override_spread_sources and spread is not None:
            ok_all = cmp(f"Legacy Path A base preserved + override spread ({ss})",
                         pcts["p50"] - spread, pcts["p50"], pcts["p50"] + spread) and ok_all
        else:
            ok_all = cmp(f"Legacy Path A trailing {pcts.get('series', '?')} percentiles (raw P25/P50/P75)",
                         pcts["p25"], pcts["p50"], pcts["p75"]) and ok_all
    elif gs == "analyst_earnings_growth_yfinance":
        raw = snap.get("earnings_g_raw")
        spread = _expected_spread(snap)
        if raw is None or spread is None:
            lines.append("  - SKIP: analyst path recorded but earnings_g_raw / spread provenance missing (legacy snapshot).")
        else:
            base_exp = float(raw)
            ok_all = cmp(f"Path B analyst earnings growth (raw {base_exp*100:.2f}%, unclamped) + spread",
                         base_exp - spread, base_exp, base_exp + spread) and ok_all
    elif gs == "eia_aeo_market_growth_fallback":
        spread = _expected_spread(snap)
        if spread is None:
            lines.append("  - SKIP: spread provenance missing for EIA fallback path (legacy snapshot).")
        else:
            base_exp = EIA_AEO_GROWTH_REFERENCE
            ok_all = cmp(f"Path B EIA AEO Reference anchor (raw {base_exp*100:.2f}%, unclamped) + spread",
                         base_exp - spread, base_exp, base_exp + spread) and ok_all
    elif gs == "explicit_market_growth_override":
        raw = snap.get("market_growth_base_raw")
        spread = _expected_spread(snap)
        if raw is None or spread is None:
            lines.append("  - SKIP: override path recorded but market_growth_base_raw / spread provenance missing (legacy snapshot).")
        else:
            base_exp = float(raw)
            ok_all = cmp(f"Path B explicit override (raw {base_exp*100:.2f}%, unclamped) + spread",
                         base_exp - spread, base_exp, base_exp + spread) and ok_all
    elif gs == "verified_snapshot":
        lines.append("  - SKIP: growth provenance not recorded in legacy verified snapshot.")
    else:
        lines.append(f"  - SKIP: unrecognized growth_source '{gs}'.")
    return lines, ok_all


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify Unlevered DCF output against raw snapshot (arithmetic + data-quality checks).")
    parser.add_argument("--snapshot", required=True, help="Path to saved JSON snapshot")
    parser.add_argument("--json-out", default="",
                        help="Optional path to write a machine-readable verification result summary (JSON)")
    args = parser.parse_args()
    sys.exit(verify_snapshot(args.snapshot, args.json_out))
