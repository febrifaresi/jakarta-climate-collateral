"""Data tests for silver and gold. Run after `python run_all.py bronze silver gold`."""
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from config import GOLD, RASTERS, SILVER  # noqa: E402


@pytest.fixture(scope="module")
def buildings():
    return pd.read_parquet(SILVER / "buildings.parquet")


@pytest.fixture(scope="module")
def hazard():
    cols = ["building_id", "rt_code", "rt_match", "is_residential", "usable", "in_hazard_grid", "kota",
            "fluvial_q5_2025", "fluvial_q25_2025", "fluvial_q50_2025", "sink_cm_yr", "land_value_under_footprint_rp"]
    return pd.read_parquet(GOLD / "building_hazard.parquet", columns=cols)


def test_buildings_complete_and_unique(buildings):
    assert len(buildings) == 1_768_657
    assert buildings["building_id"].is_unique
    assert buildings["building_id"].min() == 1 and buildings["building_id"].max() == 1_768_657


def test_buildings_inside_jakarta(buildings):
    b = buildings.dropna(subset=["lon", "lat"])
    assert b["lon"].between(106.3, 107.1).all() and b["lat"].between(-6.4, -5.1).all()


def test_residential_share(buildings):
    assert 0.8 < buildings["is_residential"].mean() < 0.86


def test_flood_events_dates_and_codes():
    f = pd.read_parquet(SILVER / "flood_events.parquet")
    assert f["date"].min() >= pd.Timestamp("2021-02-01") and f["date"].max() <= pd.Timestamp("2024-12-31")
    assert f["rt_code"].str.fullmatch(r"\d{2}\.\d{2}\.\d{2}\.\d{4}\.\d{3}\.\d{3}").all()
    assert f["rt_in_boundaries"].mean() > 0.99
    assert f["depth_cm"].dropna().between(0, 400).all()


def test_admin_rt_codes_unique():
    rt = gpd.read_parquet(SILVER / "admin_rt.parquet")
    assert rt["rt_code"].is_unique and rt.geometry.notna().all()


def test_rasters_present_and_metric():
    cat = pd.read_csv(SILVER / "rasters" / "_catalog.csv")
    assert set(cat["name"]) == set(RASTERS)
    assert (cat["crs"] == "EPSG:32748").all()
    flood = cat[cat["name"].str.startswith(("fluvial", "coastal"))]
    assert (flood["min"] >= 0).all() and (flood["max"] < 10).all()
    subs = cat[cat["name"].str.startswith("subs")]
    assert (subs["max"] <= 0).all()


def test_shpr_and_ojk():
    s = pd.read_parquet(SILVER / "shpr_index.parquet")
    j = s[(s.city == "JABODEBEK-BANTEN") & (s.house_type == "total")]
    assert j["quarter"].max() == "2025Q3" and j["index_2018"].between(90, 130).all()
    o = pd.read_parquet(SILVER / "ojk_dki_credit.parquet")
    assert o["period_end"].is_monotonic_increasing and o["period_end"].is_unique
    assert o["npl_ratio"].between(0.005, 0.05).all()


def test_gold_one_row_per_building(hazard):
    assert len(hazard) == 1_768_657 and hazard["building_id"].is_unique


def test_gold_rt_assignment(hazard):
    assert hazard["rt_code"].notna().mean() > 0.999


def test_return_periods_nest(hazard):
    """A rarer flood should be at least as deep: Q5 <= Q25 <= Q50, cell by cell (small tolerance)."""
    h = hazard.dropna(subset=["fluvial_q5_2025", "fluvial_q25_2025", "fluvial_q50_2025"])
    assert (h["fluvial_q5_2025"] <= h["fluvial_q25_2025"] + 0.05).mean() > 0.995
    assert (h["fluvial_q25_2025"] <= h["fluvial_q50_2025"] + 0.05).mean() > 0.995


def test_grid_covers_mainland(hazard):
    """The SINARJI grids stop short of the far south (Cilangkap, Pondok Ranggon, Pondok Labu) and a few
    coastal edges (Kamal Muara): about 1.6% of mainland buildings fall outside them."""
    m = hazard[hazard["kota"].isin(["Jakarta Barat", "Jakarta Pusat", "Jakarta Selatan", "Jakarta Timur",
                                    "Jakarta Utara"])]
    assert m["in_hazard_grid"].mean() > 0.98


def test_value_proxy_positive(hazard):
    v = hazard.loc[hazard["usable"], "land_value_under_footprint_rp"]
    assert (v > 0).all() and np.isfinite(v).all()


def test_rt_panel():
    p = gpd.read_parquet(GOLD / "rt_panel.parquet")
    assert p["rt_code"].is_unique
    assert 900 < p["bpbd_flooded"].sum() < 1100
    s = p["share_fluvial_q25"].dropna()
    assert s.between(0, 1).all()

