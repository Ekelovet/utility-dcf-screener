#!/usr/bin/env python3
"""
Regression Test Suite for utility-dcf-screener (stdlib unittest; pytest-compatible).

Covers:
  1. Nonfinite input/output rejection (NaN / Inf / -Inf in current_price and all fields)
  2. Intermediate-figure & 5x5 sensitivity-table verification tampering detection
  3. Tri-state growth provenance (PASS / UNVERIFIED / FAIL; missing provenance != PASS)
  4. Missing Wall Street analyst targets reported as Unavailable (never % of price)
  5. Assumed rates & beta labeling in snapshots, Markdown, and HTML reports
  6. Financial-statement & market currency validation (USD only)
  7. Revenue series single-source consistency (no Yahoo/SEC definition mixing) & CapEx scope check
  8. Reconciled NEE consolidated CapEx boundary halt (UFCF_0 <= 0) & negative interest rejection
  9. All offline examples (DUK, SO, UGI, NEE) and standalone clean-workspace portability
"""

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_SCRIPTS = os.path.join(SKILL_DIR, "scripts")
SKILL_DATA = os.path.join(SKILL_DIR, "data")

if SKILL_SCRIPTS not in sys.path:
    sys.path.insert(0, SKILL_SCRIPTS)

import dcf_verification_script as verifier  # noqa: E402
import dcf_workflow_script as workflow  # noqa: E402
import yf_fetch  # noqa: E402


class _MiniFrame:
    """Minimal pandas-DataFrame-like test double (zero pandas dependency required)."""

    def __init__(self, rows: dict, columns: list):
        self._rows = rows
        self.columns = list(columns)
        self.index = list(rows.keys())
        self.empty = (len(rows) == 0 or len(columns) == 0)
        self.loc = _MiniLoc(rows, self.columns)


class _MiniLoc:
    def __init__(self, rows: dict, columns: list):
        self._rows = rows
        self._cols = columns

    def __getitem__(self, key):
        row, col = key
        if row not in self._rows:
            raise KeyError(row)
        idx = self._cols.index(col)
        return self._rows[row][idx]


def _make_sample_frames(
    include_interest: bool = True,
    include_tax: bool = True,
    include_pretax: bool = True,
    tax_prov: float = 180e6,
    pretax: float = 1000e6,
    net_inv_ps: float = 0.0,
    inv_cf: float = -800e6,
):
    cols = ["2025-12-31", "2024-12-31", "2023-12-31", "2022-12-31"]
    cf = _MiniFrame(
        {
            "Operating Cash Flow": [1500e6, 1450e6, 1400e6, 1300e6],
            "Capital Expenditure": [-800e6, -800e6, -800e6, -750e6],
            "Investing Cash Flow": [inv_cf, inv_cf, inv_cf, inv_cf],
            "Net Investment Purchase And Sale": [net_inv_ps, net_inv_ps, net_inv_ps, net_inv_ps],
        },
        cols,
    )
    bs = _MiniFrame(
        {
            "Cash And Cash Equivalents": [500e6, 450e6, 400e6, 350e6],
            "Total Debt": [5000e6, 4900e6, 4800e6, 4700e6],
        },
        cols,
    )
    inc_rows = {
        "Operating Revenue": [4000e6, 3800e6, 3600e6, 3400e6],
    }
    if include_pretax:
        inc_rows["Pretax Income"] = [pretax, 950e6, 900e6, 850e6]
    if include_tax:
        inc_rows["Tax Provision"] = [tax_prov, 170e6, 160e6, 150e6]
    if include_interest:
        inc_rows["Interest Expense"] = [250e6, 240e6, 230e6, 220e6]
    inc = _MiniFrame(inc_rows, cols)
    return cf, bs, inc


def _make_sample_info(**overrides):
    info = {
        "longName": "Sample Regulated Utility Corp.",
        "financialCurrency": "USD",
        "currency": "USD",
        "currentPrice": 50.0,
        "sharesOutstanding": 200e6,
        "marketCap": 10000e6,
        "beta": 0.65,
        "targetLowPrice": 45.0,
        "targetMeanPrice": 55.0,
        "targetHighPrice": 62.0,
        "numberOfAnalystOpinions": 12,
        "earningsGrowth": 0.05,
    }
    info.update(overrides)
    return info


def _load_valid_ugi_snapshot() -> dict:
    with open(os.path.join(SKILL_DATA, "ugi_snapshot.json"), encoding="utf-8") as f:
        return json.load(f)


class TestVerificationHardening(unittest.TestCase):
    """Tests for nonfinite rejection, intermediate-figure checks, and provenance distinction."""

    def _run_verifier_on_dict(self, snap: dict, raw_text: str = None, allow_missing_provenance: bool = False):
        with tempfile.TemporaryDirectory() as tmp:
            snap_path = os.path.join(tmp, "snap.json")
            out_path = os.path.join(tmp, "verify.json")
            with open(snap_path, "w", encoding="utf-8") as f:
                if raw_text is not None:
                    f.write(raw_text)
                else:
                    json.dump(snap, f, indent=2)
            rc = verifier.verify_snapshot(
                snap_path, json_out=out_path, allow_missing_provenance=allow_missing_provenance
            )
            with open(out_path, encoding="utf-8") as f:
                res = json.load(f)
            return rc, res

    def test_rejects_nan_current_price(self):
        snap = _load_valid_ugi_snapshot()
        raw = json.dumps(snap, indent=2).replace(
            f'"current_price": {snap["current_price"]}', '"current_price": NaN'
        )
        rc, res = self._run_verifier_on_dict(snap, raw_text=raw)
        self.assertEqual(rc, 1)
        self.assertEqual(res["outcome"], "FAIL")

    def test_rejects_infinity_in_inputs(self):
        snap = _load_valid_ugi_snapshot()
        raw = json.dumps(snap, indent=2).replace(
            f'"beta": {snap["beta"]}', '"beta": Infinity'
        )
        rc, res = self._run_verifier_on_dict(snap, raw_text=raw)
        self.assertEqual(rc, 1)
        self.assertEqual(res["outcome"], "FAIL")

    def test_workflow_compute_rejects_nan_price(self):
        snap = _load_valid_ugi_snapshot()
        snap["current_price"] = float("nan")
        with self.assertRaises(ValueError):
            workflow.compute_wacc_and_ufcf_dcf(snap)

    def test_workflow_compute_rejects_negative_interest_expense(self):
        snap = _load_valid_ugi_snapshot()
        snap["interest_expense"] = -10.0
        with self.assertRaises(ValueError):
            workflow.compute_wacc_and_ufcf_dcf(snap)

    def test_offline_fallback_does_not_inject_unlabelled_sigma(self):
        snap = _load_valid_ugi_snapshot()
        snap.pop("historical_growth_sigma", None)
        with tempfile.TemporaryDirectory() as tmp:
            sp = os.path.join(tmp, "no_sigma.json")
            with open(sp, "w", encoding="utf-8") as f:
                json.dump(snap, f)
            loaded = workflow.extract_live_or_fallback("UGI", force_offline=True, offline_snapshot_path=sp)
            self.assertIsNone(loaded["historical_growth_sigma"])

    def test_detects_tampered_intermediate_figures(self):
        base_snap = _load_valid_ugi_snapshot()
        mutations = [
            ("levered_fcf_0", lambda s: s.__setitem__("levered_fcf_0", s["levered_fcf_0"] + 50.0)),
            ("after_tax_interest_addback", lambda s: s.__setitem__("after_tax_interest_addback", s["after_tax_interest_addback"] + 25.0)),
            ("weights.w_e", lambda s: s["calculated_outputs"]["weights"].__setitem__("w_e", 0.90)),
            ("weights.kd_pretax", lambda s: s["calculated_outputs"]["weights"].__setitem__("kd_pretax", 0.09)),
            ("Bear.wacc", lambda s: s["calculated_outputs"]["scenarios"]["Bear"].__setitem__("wacc", 0.095)),
            ("Bull.wacc", lambda s: s["calculated_outputs"]["scenarios"]["Bull"].__setitem__("wacc", 0.085)),
            ("Base.pv_tv", lambda s: s["calculated_outputs"]["scenarios"]["Base"].__setitem__("pv_tv", 9999.0)),
            ("Base.upside_vs_market_pct", lambda s: s["calculated_outputs"]["scenarios"]["Base"].__setitem__("upside_vs_market_pct", 99.0)),
            ("Base.gap_vs_bank_pct", lambda s: s["calculated_outputs"]["scenarios"]["Base"].__setitem__("gap_vs_bank_pct", 12.34)),
            ("Base.verdict", lambda s: s["calculated_outputs"]["scenarios"]["Base"].__setitem__(
                "verdict",
                "Overvalued" if s["calculated_outputs"]["scenarios"]["Base"]["verdict"] == "Undervalued" else "Undervalued"
            )),
            ("Base.bank_label", lambda s: s["calculated_outputs"]["scenarios"]["Base"].__setitem__("bank_label", "Bank High")),
            ("sensitivity_table.matrix[2][2]", lambda s: s["calculated_outputs"]["sensitivity_table"]["matrix"][2].__setitem__(2, 999.99)),
            ("sensitivity_table.base_wacc_idx", lambda s: s["calculated_outputs"]["sensitivity_table"].__setitem__("base_wacc_idx", 0)),
            ("sensitivity_table.base_g_term_idx", lambda s: s["calculated_outputs"]["sensitivity_table"].__setitem__("base_g_term_idx", 4)),
            ("historical_growth_series.bear", lambda s: s["historical_growth_series"].__setitem__("bear", 0.05)),
            ("historical_growth_series.rates_sorted", lambda s: s["historical_growth_series"].__setitem__("rates_sorted", [0.01, 0.02, 0.03, 0.04, 0.05])),
            ("historical_growth_series.n", lambda s: s["historical_growth_series"].__setitem__("n", 4)),
            ("historical_growth_series.annual_values_m[0]", lambda s: s["historical_growth_series"]["annual_values_m"][0].__setitem__("value_m", 99999.0)),
        ]
        for label, mutate in mutations:
            with self.subTest(mutated_field=label):
                snap = copy.deepcopy(base_snap)
                mutate(snap)
                rc, res = self._run_verifier_on_dict(snap)
                self.assertEqual(rc, 1, f"Expected failure when {label} is tampered")
                self.assertEqual(res["outcome"], "FAIL")

    def test_missing_provenance_is_not_pass(self):
        snap = _load_valid_ugi_snapshot()
        snap["growth_source"] = "verified_snapshot"
        snap["spread_source"] = "verified_snapshot"
        snap["historical_growth_series"] = None

        rc_default, res_default = self._run_verifier_on_dict(snap, allow_missing_provenance=False)
        self.assertEqual(rc_default, 1)
        self.assertEqual(res_default["outcome"], "FAIL_UNVERIFIED_PROVENANCE")
        self.assertEqual(res_default["growth_provenance"]["status"], "UNVERIFIED")
        self.assertFalse(res_default["growth_provenance"]["pass"])

        rc_legacy, res_legacy = self._run_verifier_on_dict(snap, allow_missing_provenance=True)
        self.assertEqual(rc_legacy, 0)
        self.assertEqual(res_legacy["outcome"], "PASS_UNVERIFIED_PROVENANCE")
        self.assertEqual(res_legacy["growth_provenance"]["status"], "UNVERIFIED")
        self.assertFalse(res_legacy["growth_provenance"]["pass"])

        md_lines = "\n".join(workflow._verification_md_lines(res_legacy, "legacy.json"))
        html_str = workflow._verification_html(res_legacy, "legacy.json")
        self.assertIn("Growth Provenance Check (UNVERIFIED)", md_lines)
        self.assertNotIn("Growth Provenance Check (PASS)", md_lines)
        self.assertIn("Growth Provenance Check (UNVERIFIED)", html_str)
        self.assertNotIn("Growth Provenance Check (PASS)", html_str)

    def test_unrecognized_growth_source_always_fails(self):
        snap = _load_valid_ugi_snapshot()
        snap["growth_source"] = "bogus_source"
        rc, res = self._run_verifier_on_dict(snap, allow_missing_provenance=True)
        self.assertEqual(rc, 1)
        self.assertEqual(res["growth_provenance"]["status"], "FAIL")

    def test_null_calculated_outputs_fail_cleanly_without_crashing(self):
        base_snap = _load_valid_ugi_snapshot()
        null_mutations = [
            ("weights.w_e", lambda s: s["calculated_outputs"]["weights"].__setitem__("w_e", None)),
            ("Base.wacc", lambda s: s["calculated_outputs"]["scenarios"]["Base"].__setitem__("wacc", None)),
            ("Base.enterprise_value", lambda s: s["calculated_outputs"]["scenarios"]["Base"].__setitem__("enterprise_value", None)),
            ("Base.implied_equity", lambda s: (
                s["calculated_outputs"]["scenarios"]["Base"].__setitem__("implied_equity", None),
                s["calculated_outputs"]["scenarios"]["Base"].__setitem__("equity_value", None),
            )),
        ]
        for label, mutate in null_mutations:
            with self.subTest(null_field=label):
                snap = copy.deepcopy(base_snap)
                mutate(snap)
                rc, res = self._run_verifier_on_dict(snap)
                self.assertEqual(rc, 1)
                self.assertEqual(res["outcome"], "FAIL")

    def test_path_b_missing_raw_provenance_is_unverified(self):
        snap = _load_valid_ugi_snapshot()
        snap["growth_source"] = "analyst_earnings_growth_yfinance"
        snap["spread_source"] = "explicit_spread_override"
        snap["earnings_g_raw"] = None
        snap["growth_spread_applied"] = None
        rc, res = self._run_verifier_on_dict(snap, allow_missing_provenance=False)
        self.assertEqual(rc, 1)
        self.assertEqual(res["growth_provenance"]["status"], "UNVERIFIED")
        self.assertFalse(res["growth_provenance"]["pass"])

    def test_mixed_annual_sources_without_consistency_meta_fails(self):
        snap = _load_valid_ugi_snapshot()
        snap["historical_growth_series"].pop("series_consistency", None)
        snap["historical_growth_series"]["annual_values_m"][0]["source"] = "yfinance"
        rc, res = self._run_verifier_on_dict(snap)
        self.assertEqual(rc, 1)
        self.assertEqual(res["growth_provenance"]["status"], "FAIL")
        self.assertTrue(any("mixes multiple providers" in w for w in res["warnings"]))


class TestMissingDataAssumptionsAndCurrency(unittest.TestCase):
    """Tests for unavailable analyst targets, assumed rate/beta labels, and currency validation."""

    def test_missing_analyst_targets_are_unavailable_not_fabricated(self):
        cf, bs, inc = _make_sample_frames()
        info = _make_sample_info(
            targetLowPrice=None,
            targetMeanPrice=float("nan"),
            targetHighPrice=0.0,
            numberOfAnalystOpinions=None,
        )
        tnx_info = {"regularMarketPrice": 4.5, "fiftyTwoWeekHigh": 5.0, "fiftyTwoWeekLow": 4.0}
        snap = workflow.build_snapshot_from_raw(
            "TEST", info, cf, bs, inc, tnx_info=tnx_info, normalize_window=3, sec_fetcher=lambda *a, **k: None
        )
        self.assertIsNone(snap["bank_target_low"])
        self.assertIsNone(snap["bank_target_mean"])
        self.assertIsNone(snap["bank_target_high"])
        self.assertEqual(snap["analyst_targets_status"], "unavailable")

        yf_payload = yf_fetch.extract_live_payload_from_data("TEST", info, cf, bs, inc, tnx_info=tnx_info, window=3)
        self.assertIsNone(yf_payload["bank_target_low"])
        self.assertIsNone(yf_payload["bank_target_mean"])
        self.assertIsNone(yf_payload["bank_target_high"])
        self.assertEqual(yf_payload["analyst_targets_status"], "unavailable")

        calc = workflow.compute_wacc_and_ufcf_dcf(snap)
        snap["calculated_outputs"] = calc
        sens = workflow.build_sensitivity_table(snap, calc)
        snap["calculated_outputs"]["sensitivity_table"] = sens
        for sc in ("Bear", "Base", "Bull"):
            self.assertIsNone(calc["scenarios"][sc]["bank_target"])
            self.assertIsNone(calc["scenarios"][sc]["gap_vs_bank_pct"])

        with tempfile.TemporaryDirectory() as tmp:
            sp = os.path.join(tmp, "test_snap.json")
            md = os.path.join(tmp, "test.md")
            hp = os.path.join(tmp, "test.html")
            vj = os.path.join(tmp, "v.json")
            with open(sp, "w", encoding="utf-8") as f:
                json.dump(snap, f, indent=2, allow_nan=False)
            rc = verifier.verify_snapshot(sp, json_out=vj)
            self.assertEqual(rc, 0)
            with open(vj, encoding="utf-8") as f:
                vdata = json.load(f)
            workflow.write_markdown_report(snap, calc, sp, md, sensitivity=sens, verification=vdata)
            workflow.write_html_report(snap, calc, sp, hp, sensitivity=sens, verification=vdata)
            with open(md, encoding="utf-8") as f_md, open(hp, encoding="utf-8") as f_hp:
                md_txt = f_md.read()
                html_txt = f_hp.read()
            self.assertIn("Unavailable (Bank Mean)", md_txt)
            self.assertIn("Unavailable (Bank Mean)", html_txt)
            self.assertNotIn("$54.00", md_txt)

    def test_missing_beta_interest_or_tax_halts_with_error(self):
        tnx_info = {"regularMarketPrice": 4.4, "fiftyTwoWeekHigh": 4.9, "fiftyTwoWeekLow": 3.8}

        # 1. Missing beta -> ValueError in both workflow and yf_fetch
        cf, bs, inc = _make_sample_frames()
        info_no_beta = _make_sample_info(beta=None)
        with self.assertRaisesRegex(ValueError, "beta"):
            workflow.build_snapshot_from_raw(
                "NOBETA", info_no_beta, cf, bs, inc, tnx_info=tnx_info, normalize_window=3, sec_fetcher=lambda *a, **k: None
            )
        with self.assertRaisesRegex(ValueError, "beta"):
            yf_fetch.extract_live_payload_from_data("NOBETA", info_no_beta, cf, bs, inc, tnx_info=tnx_info, window=3)

        # 2. Missing Interest Expense -> ValueError in both workflow and yf_fetch
        cf_ni, bs_ni, inc_ni = _make_sample_frames(include_interest=False)
        info_ok = _make_sample_info()
        with self.assertRaisesRegex(ValueError, "Interest Expense"):
            workflow.build_snapshot_from_raw(
                "NOINT", info_ok, cf_ni, bs_ni, inc_ni, tnx_info=tnx_info, normalize_window=3, sec_fetcher=lambda *a, **k: None
            )
        with self.assertRaisesRegex(ValueError, "Interest Expense"):
            yf_fetch.extract_live_payload_from_data("NOINT", info_ok, cf_ni, bs_ni, inc_ni, tnx_info=tnx_info, window=3)

        # 3. Missing Tax Provision -> ValueError in both workflow and yf_fetch
        cf_nt, bs_nt, inc_nt = _make_sample_frames(include_tax=False)
        with self.assertRaisesRegex(ValueError, "Tax Provision"):
            workflow.build_snapshot_from_raw(
                "NOTAX", info_ok, cf_nt, bs_nt, inc_nt, tnx_info=tnx_info, normalize_window=3, sec_fetcher=lambda *a, **k: None
            )
        with self.assertRaisesRegex(ValueError, "Tax Provision"):
            yf_fetch.extract_live_payload_from_data("NOTAX", info_ok, cf_nt, bs_nt, inc_nt, tnx_info=tnx_info, window=3)

        # 4. Non-positive Pretax Income -> ValueError in both workflow and yf_fetch
        cf_np, bs_np, inc_np = _make_sample_frames(pretax=-250e6)
        with self.assertRaisesRegex(ValueError, "Pretax Income"):
            workflow.build_snapshot_from_raw(
                "NOPRE", info_ok, cf_np, bs_np, inc_np, tnx_info=tnx_info, normalize_window=3, sec_fetcher=lambda *a, **k: None
            )
        with self.assertRaisesRegex(ValueError, "Pretax Income"):
            yf_fetch.extract_live_payload_from_data("NOPRE", info_ok, cf_np, bs_np, inc_np, tnx_info=tnx_info, window=3)

    def test_clamped_tax_and_assumed_benchmarks_are_labeled(self):
        cf, bs, inc = _make_sample_frames(tax_prov=-100e6, pretax=1000e6)
        info = _make_sample_info()
        snap = workflow.build_snapshot_from_raw(
            "CLMP", info, cf, bs, inc, tnx_hist=None, tnx_info=None, normalize_window=3, sec_fetcher=lambda *a, **k: None
        )
        prov = snap["input_provenance"]
        self.assertFalse(prov["beta"]["assumed"])
        self.assertFalse(prov["interest_expense"]["assumed"])
        self.assertFalse(prov["kd_pretax"]["assumed"])
        self.assertTrue(prov["effective_tax_rate"]["clamped"])
        self.assertEqual(snap["effective_tax_rate"], 0.10)
        self.assertAlmostEqual(prov["effective_tax_rate"]["raw_rate"], -0.10, places=4)
        self.assertTrue(prov["tnx"]["assumed"])

        calc = workflow.compute_wacc_and_ufcf_dcf(snap)
        snap["calculated_outputs"] = calc
        sens = workflow.build_sensitivity_table(snap, calc)
        with tempfile.TemporaryDirectory() as tmp:
            md = os.path.join(tmp, "a.md")
            hp = os.path.join(tmp, "a.html")
            workflow.write_markdown_report(snap, calc, "snap.json", md, sensitivity=sens)
            workflow.write_html_report(snap, calc, "snap.json", hp, sensitivity=sens)
            with open(md, encoding="utf-8") as f_md, open(hp, encoding="utf-8") as f_hp:
                md_txt = f_md.read()
                html_txt = f_hp.read()
            for txt in (md_txt, html_txt):
                self.assertIn("Clamped from -10.00%", txt)
                self.assertIn("Clamped Effective Tax Rate", txt)
                self.assertIn("Assumed Treasury Yields", txt)
                self.assertIn("Assumed model inputs include ERP", txt)

    def test_partial_analyst_targets_and_nm_with_unavailable_targets(self):
        cf, bs, inc = _make_sample_frames()
        info = _make_sample_info(targetLowPrice=None, targetMeanPrice=55.0, targetHighPrice=None)
        tnx_info = {"regularMarketPrice": 4.5, "fiftyTwoWeekHigh": 5.0, "fiftyTwoWeekLow": 4.0}
        snap = workflow.build_snapshot_from_raw(
            "PART", info, cf, bs, inc, tnx_info=tnx_info, normalize_window=3, sec_fetcher=lambda *a, **k: None
        )
        self.assertEqual(snap["analyst_targets_status"], "partial")
        self.assertIsNone(snap["bank_target_low"])
        self.assertEqual(snap["bank_target_mean"], 55.0)
        self.assertIsNone(snap["bank_target_high"])

        calc = workflow.compute_wacc_and_ufcf_dcf(snap)
        snap["calculated_outputs"] = calc
        sens = workflow.build_sensitivity_table(snap, calc)
        snap["calculated_outputs"]["sensitivity_table"] = sens
        self.assertIsNone(calc["scenarios"]["Bear"]["gap_vs_bank_pct"])
        self.assertIsNotNone(calc["scenarios"]["Base"]["gap_vs_bank_pct"])
        self.assertIsNone(calc["scenarios"]["Bull"]["gap_vs_bank_pct"])

        with tempfile.TemporaryDirectory() as tmp:
            sp = os.path.join(tmp, "part.json")
            with open(sp, "w", encoding="utf-8") as f:
                json.dump(snap, f, allow_nan=False)
            self.assertEqual(verifier.verify_snapshot(sp), 0)

        with open(os.path.join(SKILL_DATA, "duk_snapshot.json"), encoding="utf-8") as f:
            snap_nm = json.load(f)
        snap_nm["bank_target_low"] = None
        snap_nm["bank_target_mean"] = None
        snap_nm["bank_target_high"] = None
        snap_nm["analyst_targets_status"] = "unavailable"
        calc_nm = workflow.compute_wacc_and_ufcf_dcf(snap_nm)
        snap_nm["calculated_outputs"] = calc_nm
        sens_nm = workflow.build_sensitivity_table(snap_nm, calc_nm)
        snap_nm["calculated_outputs"]["sensitivity_table"] = sens_nm
        self.assertTrue(calc_nm["scenarios"]["Base"]["is_nm"])
        with tempfile.TemporaryDirectory() as tmp:
            sp = os.path.join(tmp, "nm_unav.json")
            md = os.path.join(tmp, "nm_unav.md")
            hp = os.path.join(tmp, "nm_unav.html")
            with open(sp, "w", encoding="utf-8") as f:
                json.dump(snap_nm, f, allow_nan=False)
            self.assertEqual(verifier.verify_snapshot(sp), 0)
            workflow.write_markdown_report(snap_nm, calc_nm, sp, md, sensitivity=sens_nm)
            workflow.write_html_report(snap_nm, calc_nm, sp, hp, sensitivity=sens_nm)
            with open(md, encoding="utf-8") as f1, open(hp, encoding="utf-8") as f2:
                md_c, hp_c = f1.read(), f2.read()
                self.assertIn("N/M (EV < Debt)", md_c)
                self.assertIn("N/M (EV &lt; Debt)", hp_c)
                self.assertIn("Unavailable", md_c)
                self.assertIn("Unavailable", hp_c)

    def test_zero_beta_is_preserved_not_overwritten_with_default(self):
        cf, bs, inc = _make_sample_frames()
        info = _make_sample_info(beta=0.0)
        tnx_info = {"regularMarketPrice": 4.5, "fiftyTwoWeekHigh": 5.0, "fiftyTwoWeekLow": 4.0}
        snap = workflow.build_snapshot_from_raw(
            "ZERO", info, cf, bs, inc, tnx_info=tnx_info, normalize_window=3, sec_fetcher=lambda *a, **k: None
        )
        self.assertEqual(snap["beta"], 0.0)
        self.assertFalse(snap["input_provenance"]["beta"]["assumed"])

    def test_currency_validation_rejects_non_usd_and_mismatch(self):
        cf, bs, inc = _make_sample_frames()
        tnx_info = {"regularMarketPrice": 4.5, "fiftyTwoWeekHigh": 5.0, "fiftyTwoWeekLow": 4.0}
        for bad_info in (
            _make_sample_info(financialCurrency="GBP", currency="USD"),
            _make_sample_info(financialCurrency="EUR", currency="EUR"),
            _make_sample_info(financialCurrency=None, currency="USD"),
            _make_sample_info(financialCurrency="USD", currency="CAD"),
        ):
            with self.assertRaises(ValueError):
                workflow.build_snapshot_from_raw("FORN", bad_info, cf, bs, inc, tnx_info=tnx_info)
            with self.assertRaises(ValueError):
                yf_fetch.extract_live_payload_from_data("FORN", bad_info, cf, bs, inc, tnx_info=tnx_info)

        snap = _load_valid_ugi_snapshot()
        snap["financial_currency"] = "EUR"
        with tempfile.TemporaryDirectory() as tmp:
            sp = os.path.join(tmp, "eur.json")
            with open(sp, "w", encoding="utf-8") as f:
                json.dump(snap, f)
            self.assertEqual(verifier.verify_snapshot(sp), 1)

        snap_legacy = _load_valid_ugi_snapshot()
        snap_legacy.pop("financial_currency", None)
        snap_legacy.pop("market_currency", None)
        snap_legacy["currency"] = "EUR (in millions)"
        with self.assertRaises(ValueError):
            workflow.compute_wacc_and_ufcf_dcf(snap_legacy)
        with tempfile.TemporaryDirectory() as tmp:
            sp = os.path.join(tmp, "eur_legacy.json")
            with open(sp, "w", encoding="utf-8") as f:
                json.dump(snap_legacy, f)
            self.assertEqual(verifier.verify_snapshot(sp), 1)
            with self.assertRaises(ValueError):
                yf_fetch.fetch_live("UGI", force_offline=True, offline_snapshot_path=sp)

    def test_yf_fetch_offline_defaults_to_bundled_skill_snapshot(self):
        payload, code = yf_fetch.fetch_live("UGI", force_offline=True)
        self.assertEqual(code, 2)
        self.assertEqual(payload["ticker"], "UGI")
        self.assertEqual(payload["financial_currency"], "USD")


class TestFinancialReconciliation(unittest.TestCase):
    """Tests for SO single-source revenue consistency and NEE reinvestment scope."""

    def test_revenue_prefers_single_source_sec_edgar_over_mixed_splice(self):
        _, _, inc = _make_sample_frames()
        def mock_sec_full(sym, series_name, max_years=6, yf_by_year=None):
            return {
                "cik": "0000092122",
                "tag": "us-gaap:Revenues",
                "annual": [
                    ("2025-12-31", 4500e6),
                    ("2024-12-31", 4200e6),
                    ("2023-12-31", 4000e6),
                    ("2022-12-31", 3900e6),
                    ("2021-12-31", 3600e6),
                    ("2020-12-31", 3300e6),
                ],
                "latest_fy": 2025,
                "has_latest": True,
            }

        res = workflow._trailing_growth_trimmed_avg(inc, ticker_symbol="SO", sec_fetcher=mock_sec_full)
        self.assertIsNotNone(res)
        self.assertEqual(res["series_consistency"]["mode"], "single_source_sec_edgar")
        self.assertTrue(res["series_consistency"]["consistent"])
        self.assertEqual(res["data_sources"], ["sec_edgar_10k_xbrl"])
        self.assertTrue(all(x["source"] == "sec_edgar_10k" for x in res["annual_values_m"]))
        self.assertEqual(res["n"], 5)

    def test_never_splices_older_sec_onto_yahoo_even_if_overlap_matches(self):
        _, _, inc = _make_sample_frames()
        # Even when overlapping FY2022-FY2024 match Yahoo Finance 100% identically,
        # SEC does not cover FY2025 so cross-source splicing must NOT occur.
        def mock_sec_stale_identical(sym, series_name, max_years=6, yf_by_year=None):
            return {
                "cik": "0000099999",
                "tag": "us-gaap:Revenues",
                "annual": [
                    ("2024-12-31", 3800e6),
                    ("2023-12-31", 3600e6),
                    ("2022-12-31", 3400e6),
                    ("2021-12-31", 3200e6),
                    ("2020-12-31", 3000e6),
                ],
                "latest_fy": 2024,
                "has_latest": False,
            }

        res = workflow._trailing_growth_trimmed_avg(inc, ticker_symbol="TEST", sec_fetcher=mock_sec_stale_identical)
        self.assertIsNotNone(res)
        self.assertEqual(res["series_consistency"]["mode"], "single_source_yfinance")
        self.assertEqual(res["data_sources"], ["yfinance_financials"])
        self.assertNotIn("sec_edgar_years_added", res)
        self.assertTrue(all(x["source"] == "yfinance" for x in res["annual_values_m"]))
        self.assertEqual(res["n"], 3)

    def test_verifier_rejects_cross_source_spliced_historical_series(self):
        with open(os.path.join(SKILL_DATA, "so_snapshot.json"), encoding="utf-8") as f:
            snap = json.load(f)
        snap["historical_growth_series"]["series_consistency"]["mode"] = "reconciled_splice"
        snap["historical_growth_series"]["annual_values_m"][-1]["source"] = "yfinance"
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "spliced.json")
            vj = os.path.join(tmp, "v.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(snap, f, indent=2)
            rc = verifier.verify_snapshot(p, json_out=vj)
            self.assertEqual(rc, 1)
            with open(vj, encoding="utf-8") as f:
                vdata = json.load(f)
            self.assertEqual(vdata["growth_provenance"]["status"], "FAIL")

    def test_reinvestment_scope_warning_flags_large_unmapped_investing_outflows(self):
        cf, bs, inc = _make_sample_frames(net_inv_ps=-1400e6, inv_cf=-2200e6)
        info = _make_sample_info()
        tnx_info = {"regularMarketPrice": 4.5, "fiftyTwoWeekHigh": 5.0, "fiftyTwoWeekLow": 4.0}
        snap = workflow.build_snapshot_from_raw(
            "HOLD", info, cf, bs, inc, tnx_info=tnx_info, normalize_window=3, sec_fetcher=lambda *a, **k: None
        )
        self.assertIsNotNone(snap["reinvestment_scope_warning"])
        self.assertIn("materially exceeds", snap["reinvestment_scope_warning"])

    def test_committed_snapshots_have_consistent_single_source_revenue(self):
        for fn in ("duk_snapshot.json", "so_snapshot.json", "ugi_snapshot.json", "nee_fy2025_run.json"):
            with self.subTest(snapshot=fn):
                with open(os.path.join(SKILL_DATA, fn), encoding="utf-8") as f:
                    snap = json.load(f)
                hist = snap["historical_growth_series"]
                self.assertEqual(hist["series_consistency"]["mode"], "single_source_sec_edgar")
                self.assertTrue(hist["series_consistency"]["consistent"])
                sources = {row["source"] for row in hist["annual_values_m"]}
                self.assertEqual(sources, {"sec_edgar_10k"})
                self.assertEqual(snap["financial_currency"], "USD")
                self.assertEqual(snap["market_currency"], "USD")

    def test_reconciled_nee_halts_cleanly_on_negative_consolidated_ufcf(self):
        nee_path = os.path.join(SKILL_DATA, "nee_fy2025_run.json")
        with open(nee_path, encoding="utf-8") as f:
            nee = json.load(f)
        self.assertAlmostEqual(nee["capex"], 24816.0, places=2)
        self.assertLess(nee["ufcf_0"], 0.0)
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [
                    sys.executable,
                    os.path.join(SKILL_SCRIPTS, "dcf_workflow_script.py"),
                    "--ticker", "NEE",
                    "--offline",
                    "--offline-snapshot", nee_path,
                    "--snapshot-out", os.path.join(tmp, "out.json"),
                    "--report-out", os.path.join(tmp, "out.md"),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("ufcf_0", proc.stderr)
            self.assertIn("must be > 0", proc.stderr)


class TestPortabilityAndOfflineExamples(unittest.TestCase):
    """Tests offline reproduction and standalone clean-workspace skill installation."""

    def test_all_passing_offline_examples_verify_strictly(self):
        for ticker, fn in (("DUK", "duk_snapshot.json"), ("SO", "so_snapshot.json"), ("UGI", "ugi_snapshot.json")):
            with self.subTest(ticker=ticker):
                rc = verifier.verify_snapshot(os.path.join(SKILL_DATA, fn))
                self.assertEqual(rc, 0)

    def test_clean_workspace_portable_skill_installation(self):
        """Copy ONLY skills/utility-dcf-screener/ into an isolated temp workspace and run end-to-end."""
        with tempfile.TemporaryDirectory() as clean_ws:
            installed_skill = os.path.join(clean_ws, "utility-dcf-screener")
            shutil.copytree(SKILL_DIR, installed_skill, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

            wf_script = os.path.join(installed_skill, "scripts", "dcf_workflow_script.py")
            html_script = os.path.join(installed_skill, "scripts", "dcf_html_report.py")
            ver_script = os.path.join(installed_skill, "scripts", "dcf_verification_script.py")

            out_snap = os.path.join(clean_ws, "out", "ugi.json")
            out_md = os.path.join(clean_ws, "out", "ugi.md")
            out_html = os.path.join(clean_ws, "out", "ugi.html")
            proc = subprocess.run(
                [
                    sys.executable, wf_script,
                    "--ticker", "UGI", "--offline",
                    "--snapshot-out", out_snap,
                    "--report-out", out_md,
                    "--html-out", out_html,
                ],
                cwd=clean_ws,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"Workflow failed in clean workspace:\n{proc.stdout}\n{proc.stderr}")
            self.assertTrue(os.path.exists(out_snap))
            self.assertTrue(os.path.exists(out_md))
            self.assertTrue(os.path.exists(out_html))
            self.assertIn("[PASS]", proc.stdout)

            out_html2 = os.path.join(clean_ws, "out", "ugi_standalone.html")
            proc_h = subprocess.run(
                [sys.executable, html_script, "--snapshot", out_snap, "--html-out", out_html2],
                cwd=clean_ws,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_h.returncode, 0, f"HTML renderer failed in clean workspace:\n{proc_h.stdout}\n{proc_h.stderr}")
            self.assertTrue(os.path.exists(out_html2))

            proc_v = subprocess.run(
                [sys.executable, ver_script, "--snapshot", out_snap],
                cwd=clean_ws,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_v.returncode, 0, f"Verifier failed in clean workspace:\n{proc_v.stdout}\n{proc_v.stderr}")

            # Verify bundled skill requirements.txt and tests/ exist inside the copied skill folder
            self.assertTrue(os.path.exists(os.path.join(installed_skill, "requirements.txt")))
            self.assertTrue(os.path.exists(os.path.join(installed_skill, "tests", "test_dcf_screener.py")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
