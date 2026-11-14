#!/usr/bin/env python3
"""
Independent Verification Script for Utilities Unlevered DCF (UFCF) Workflow
Place this file at: final-project/scripts/verify_dcf.py

Re-reads the saved statement snapshot and performs two kinds of checks:

A) DATA-QUALITY SANITY CHECKS
   Hard failures (exit 1): non-positive UFCF_0 / shares / price / market cap / debt,
   negative cash, effective tax rate outside [0,1], implausible ERP, and
   WACC <= terminal growth in the Base scenario.
   Warnings (printed, non-fatal): implausible OCF/CapEx coverage, out-of-range beta,
   TNX yields, growth rates outside the workflow's [-2%, 12%] advisory band, and
   violated Bear <= Base <= Bull growth / TNX ordering.

B) INDEPENDENT ARITHMETIC VERIFICATION (Base case)
   Independently verifies the Unlevered FCF derivation (OCF - CapEx + Interest * (1 - TaxRate)),
   bottom-up WACC, Enterprise Value, and Intrinsic Share Price.
"""

import argparse
import json
import sys

TOL_UFCF_M = 1e-2   # $0.01M
TOL_WACC = 1e-6
TOL_EV_M = 1e-2     # $0.01M
TOL_PRICE = 1e-4


def verify_snapshot(snapshot_path: str) -> None:
    with open(snapshot_path, "r", encoding="utf-8") as f:
        snap = json.load(f)

    errors = []
    warnings = []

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
             f"OCF/CapEx coverage = {coverage:.2f}x < 1.0x -> Levered FCF is negative (${ocf - capex:,.2f}M). "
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

    # =====================================================================
    # B) INDEPENDENT ARITHMETIC VERIFICATION (Base case)
    # =====================================================================
    # 1. Independently verify Unlevered Free Cash Flow (UFCF_0) from statement lines
    levered_fcf_check = ocf - capex
    after_tax_int_check = interest * (1.0 - tax_rate)
    ufcf_0_check = levered_fcf_check + after_tax_int_check
    ufcf_diff = abs(ufcf_0_check - ufcf_0)

    # 2. Independently recompute Base Case Bottom-Up WACC
    ke_base = tnx_cur + beta * erp
    kd_after_tax = kd_pretax * (1.0 - tax_rate)
    wacc_base = (w_e * ke_base) + (w_d * kd_after_tax)

    g_5yr = g_base
    g_term = 0.0200  # Federal Reserve 2.0% long-run inflation target

    if wacc_base <= g_term:
        print(f"[FAIL] WACC ({wacc_base:.4f}) <= Terminal Growth ({g_term:.4f})")
        sys.exit(1)

    # 3. Independently recompute Base Case 5-Year Unlevered DCF
    pv_ufcf_sum = 0.0
    ufcf_5 = 0.0
    for t in range(1, 6):
        ufcf_t = ufcf_0_check * ((1.0 + g_5yr) ** t)
        pv_ufcf_sum += ufcf_t / ((1.0 + wacc_base) ** t)
        if t == 5:
            ufcf_5 = ufcf_t

    tv_5 = (ufcf_5 * (1.0 + g_term)) / (wacc_base - g_term)
    pv_tv = tv_5 / ((1.0 + wacc_base) ** 5)
    ev_check = pv_ufcf_sum + pv_tv
    equity_check = ev_check + cash - d_val
    price_check = equity_check / shares

    # 4. Compare with recorded workflow output
    reported = snap["calculated_outputs"]["scenarios"]["Base"]
    wacc_diff = abs(wacc_base - float(reported["wacc"]))
    ev_diff = abs(ev_check - float(reported["enterprise_value"]))
    price_diff = abs(price_check - float(reported["intrinsic_price"]))

    print("=== INDEPENDENT UNLEVERED DCF (UFCF) VERIFICATION CHECK ===")
    print(f"Target Ticker:        {snap['ticker']} ({snap['fiscal_period']})")
    print(f"Recomputed UFCF_0:    ${ufcf_0_check:,.2f}M vs Reported: ${ufcf_0:,.2f}M (Diff: ${ufcf_diff:.4f}M)")
    print(f"Recomputed Base WACC: {wacc_base*100:.4f}% vs Reported: {reported['wacc']*100:.4f}% (Diff: {wacc_diff:.6f})")
    print(f"Recomputed Base EV:   ${ev_check:,.2f}M vs Reported: ${reported['enterprise_value']:,.2f}M (Diff: ${ev_diff:.4f}M)")
    print(f"Recomputed Price:     ${price_check:.4f} vs Reported: ${reported['intrinsic_price']:.4f} (Diff: ${price_diff:.6f})")

    # 5. Report data-quality findings
    if warnings:
        print(f"\n[DATA-QUALITY WARNINGS: {len(warnings)}]")
        for w in warnings:
            print(f"  - {w}")

    if errors:
        print(f"\n[FAIL] Data-quality validation errors: {len(errors)}")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    if ufcf_diff < TOL_UFCF_M and wacc_diff < TOL_WACC and ev_diff < TOL_EV_M and price_diff < TOL_PRICE:
        print("[PASS] 0.00% discrepancy confirmed across UFCF_0, bottom-up WACC, Enterprise Value, and Intrinsic Share Price.")
    else:
        print("[FAIL] Discrepancy detected between raw statement inputs and reported DCF output!")
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify Unlevered DCF output against raw snapshot (arithmetic + data-quality checks).")
    parser.add_argument("--snapshot", required=True, help="Path to saved JSON snapshot")
    args = parser.parse_args()
    verify_snapshot(args.snapshot)
