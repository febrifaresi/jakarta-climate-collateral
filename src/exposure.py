"""Exposure: how many houses, and how much land value, sit in each mapped hazard.

Writes reports/exposure.json and reports/exposure.md.
"""
import json

import geopandas as gpd
import numpy as np
import pandas as pd

from config import DEPTH_EXPOSED_M, GOLD, REPORTS

EXPOSURES = {
    "exp_fluvial_q5": "River/rain flood, 5-year (2025 map)",
    "exp_fluvial_q25": "River/rain flood, 25-year (2025 map)",
    "exp_fluvial_q50": "River/rain flood, 50-year (2025 map)",
    "exp_fluvial_q25_2007": "River/rain flood, 25-year (2007 map)",
    "exp_coastal_dike": "Coastal (rob) flood, with dike (2025)",
    "exp_coastal_nodike": "Coastal (rob) flood, if the dike fails (2025)",
    "below_high_tide": "Ground below high tide (2025)",
}


def exposure_table(r: pd.DataFrame) -> pd.DataFrame:
    v = r["land_value_under_footprint_rp"]
    rows = []
    for c, label in EXPOSURES.items():
        rows.append({"measure": c, "label": label, "buildings": int(r[c].sum()), "share_buildings": r[c].mean(),
                     "value_rp_tn": float((v * r[c]).sum() / 1e12), "share_value": float((v * r[c]).sum() / v.sum())})
    return pd.DataFrame(rows)


def run() -> dict:
    h = pd.read_parquet(GOLD / "building_hazard.parquet")
    r = h[h["is_residential"] & h["usable"] & h["in_hazard_grid"]]
    exp = exposure_table(r)
    by_kota = r.groupby("kota")[list(EXPOSURES)].mean()

    k = gpd.read_parquet(GOLD / "kelurahan_panel.parquet")
    top_obs = k.sort_values("rt_flooded", ascending=False).head(10)[
        ["kelurahan", "kota", "rt_flooded", "n_rt", "bpbd_flood_days_max", "share_fluvial_q25"]]
    top_map = k[k["n_res_buildings"] > 500].sort_values("share_fluvial_q25", ascending=False).head(10)[
        ["kelurahan", "kota", "rt_flooded", "n_rt", "bpbd_flood_days_max", "share_fluvial_q25"]]

    res = {
        "universe": {"residential_buildings": int(h["is_residential"].sum()), "analysed": int(len(r)),
                     "value_proxy_rp_tn": float(r["land_value_under_footprint_rp"].sum() / 1e12),
                     "depth_threshold_m": DEPTH_EXPOSED_M},
        "exposure": exp.to_dict("records"),
        "exposure_by_kota": by_kota.round(4).reset_index().to_dict("records"),
        "top_observed": top_obs.to_dict("records"),
        "top_mapped": top_map.to_dict("records"),
    }
    (REPORTS / "exposure.json").write_text(json.dumps(res, indent=1, default=str))

    pct = lambda x: f"{100 * x:.1f}%"  # noqa: E731
    lines = ["# Exposure", "",
             f"Universe: {res['universe']['analysed']:,} residential buildings inside the SINARJI grids "
             f"(of {res['universe']['residential_buildings']:,}); land value under footprints "
             f"Rp {res['universe']['value_proxy_rp_tn']:,.0f} T. Exposed = modelled depth >= {DEPTH_EXPOSED_M:.2f} m.", "",
             "## Exposure", "", "| Hazard | Buildings | Share | Land value (Rp T) | Share of value |", "|---|---:|---:|---:|---:|"]
    for e in res["exposure"]:
        lines.append(f"| {e['label']} | {e['buildings']:,} | {pct(e['share_buildings'])} | {e['value_rp_tn']:,.0f} | {pct(e['share_value'])} |")
    (REPORTS / "exposure.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return res


if __name__ == "__main__":
    run()
