"""Tests on the analysis outputs. Run after `python run_all.py` (stress_test stage)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from config import GOLD, N_LOANS, REPORTS  # noqa: E402





def _r(name):
    return json.loads((REPORTS / name).read_text())


def test_loan_book_calibration():
    b = pd.read_parquet(GOLD / "loan_book.parquet")
    s = _r("loan_book.json")
    assert len(b) == N_LOANS and b["building_id"].is_unique and b["loan_id"].is_unique
    assert b["ltv_orig"].max() <= 0.90 + 1e-9 and (b["ead_rp"] > 0).all()
    assert abs(np.average(b["pd_base"], weights=b["ead_rp"]) - s["pd_target_dki_consumption_npl"]) < 1e-6


def test_stress_scenarios_ordered():
    sc = {x["scenario"]: x for x in _r("stress_results.json")["scenarios"]}
    el = lambda k: sc[k]["el_rp_bn"]  # noqa: E731
    assert el("baseline") < el("modelled_q5") <= el("modelled_q25") <= el("modelled_q50")
    assert el("subsidence_2035_dike_holds") <= el("subsidence_2050_dike_holds") <= el("subsidence_2050_dike_fails")
    assert el("modelled_q25_outside_polders") <= el("modelled_q25")
    o = _r("stress_results.json")["overlap_q25_vs_observed"]
    assert o["both"] + o["modelled_only"] + o["observed_only"] + o["neither"] == N_LOANS


def test_observed_model_water_beats_map():
    r = pd.DataFrame(_r("observed_model.json")["results"])
    auc = r[r.model == "boosting"].set_index("features")["auc"]
    assert auc["water"] > auc["map"] + 0.1 and auc["all"] >= auc["water"] - 0.01


def test_pricing_placebo_centred():
    p = _r("pricing_results.json")["placebo"]
    assert abs(p["perm_mean"]) < 3 * p["perm_sd"] / np.sqrt(p["n"]) + 0.002
