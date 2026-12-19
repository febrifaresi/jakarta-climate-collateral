"""Export the small tables and simplified maps the Streamlit dashboard reads (dashboard/data)."""
import json

import geopandas as gpd
import numpy as np
import pandas as pd

from config import CRS_GEO, CRS_METRIC, GOLD, REPORTS, ROOT, SILVER

OUT = ROOT / "dashboard" / "data"


def _j(n):
    return json.loads((REPORTS / n).read_text())


def _geojson(g: gpd.GeoDataFrame, path, tol_m: float):
    g = g.to_crs(CRS_METRIC)
    g["geometry"] = g.geometry.simplify(tol_m, preserve_topology=True)
    g = g.to_crs(CRS_GEO)
    path.write_text(g.to_json(drop_id=True, to_wgs84=False).replace(", ", ","))
    # round coordinates to 5 decimals (about 1 m) to keep files small
    d = json.loads(path.read_text())

    def rnd(c):
        return [rnd(x) for x in c] if isinstance(c[0], list) else [round(c[0], 5), round(c[1], 5)]
    for f in d["features"]:
        f["geometry"]["coordinates"] = rnd(f["geometry"]["coordinates"])
    path.write_text(json.dumps(d, separators=(",", ":")))


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    kel = gpd.read_parquet(GOLD / "kelurahan_panel.parquet")
    kel = kel[kel["kota"] != "Kepulauan Seribu"].copy()
    h = pd.read_parquet(GOLD / "building_hazard.parquet",
                        columns=["kel_code", "is_residential", "usable", "in_hazard_grid", "in_polder", "dist_river_m",
                                 "sink_cm_yr", "height_hightide_2025"])
    r = h[h.is_residential & h.usable & h.in_hazard_grid]
    extra = r.groupby("kel_code").agg(share_in_polder=("in_polder", "mean"), dist_river_m=("dist_river_m", "median"),
                                      share_below_tide=("height_hightide_2025", lambda s: (s < 0).mean())).reset_index()
    sk = pd.read_parquet(GOLD / "stress_kelurahan.parquet").drop(columns=["kelurahan", "kota"])
    kel = kel.merge(extra, on="kel_code", how="left").merge(sk, on="kel_code", how="left")
    keep = ["kel_code", "kelurahan", "kecamatan", "kota", "n_res_buildings", "land_value_rp_m2_median",
            "share_fluvial_q25", "share_coastal_nodike", "share_rt_flooded", "rt_flooded", "n_rt",
            "bpbd_flood_days_max", "sink_cm_yr_mean", "share_in_polder", "dist_river_m", "share_below_tide",
            "loans", "ead_rp", "aal_modelled_rp", "aal_observed_rp", "aal_calibrated_rp", "el_base_rp",
            "el_m25_uplift_rp", "el_obs_uplift_rp", "el_s2050_uplift_rp", "geometry"]
    kel = kel[keep]
    for c in keep:
        if c not in ("geometry", "kel_code", "kelurahan", "kecamatan", "kota") and pd.api.types.is_float_dtype(kel[c]):
            kel[c] = kel[c].astype(float).round(4)
    _geojson(kel, OUT / "kelurahan.geojson", 15)

    rivers = gpd.read_parquet(SILVER / "water_lines.parquet")
    rivers = rivers[rivers["kind"] == "river"][["name", "geometry"]].explode(index_parts=False)
    rivers = rivers[rivers.geometry.length > 50]
    _geojson(gpd.GeoDataFrame(rivers, crs=CRS_METRIC), OUT / "rivers.geojson", 20)
    pol = gpd.read_parquet(SILVER / "water_polders.parquet")[["polder_name", "pump_m3s", "status", "geometry"]]
    pol = pol.explode(index_parts=False)
    _geojson(gpd.GeoDataFrame(pol, crs=CRS_METRIC), OUT / "polders.geojson", 20)

    # RT points: one row per mainland RT with houses
    rt = gpd.read_parquet(GOLD / "rt_panel.parquet")
    rt = rt[(rt.n_res_buildings >= 5) & rt.is_mainland & ~rt.is_rt_placeholder].copy()
    c = rt.to_crs(CRS_METRIC).geometry.centroid.to_crs(CRS_GEO)
    pr = pd.read_parquet(GOLD / "rt_flood_probability.parquet")[["rt_code", "p_observed_oof"]]
    pts = pd.DataFrame({"rt_code": rt.rt_code, "kelurahan": rt.kelurahan, "kota": rt.kota,
                        "lon": c.x.round(5), "lat": c.y.round(5), "houses": rt.n_res_buildings,
                        "map_q25": rt.share_fluvial_q25.round(3), "flooded": rt.bpbd_flooded.astype(int),
                        "events": rt.bpbd_flood_events, "max_depth_cm": rt.bpbd_max_depth_cm,
                        "in_polder": rt.share_in_polder.round(3), "dist_river_m": rt.dist_river_m_mean.round(0),
                        "land_value_jt_m2": (rt.land_value_rp_m2_wmean / 1e6).round(2)}).merge(pr, on="rt_code", how="left")
    pts["p_observed"] = pts.pop("p_observed_oof").round(4)
    pts.to_csv(OUT / "rt_points.csv", index=False)

    st = _j("stress_results.json")
    pd.DataFrame(st["scenarios"]).to_csv(OUT / "scenarios.csv", index=False)
    pd.DataFrame(st["by_kota"]).to_csv(OUT / "by_kota.csv", index=False)
    om = _j("observed_model.json")
    pd.DataFrame(om["results"]).to_csv(OUT / "model_results.csv", index=False)
    pd.DataFrame(om["by_river_distance"]).to_csv(OUT / "river_bands.csv", index=False)
    pd.DataFrame(om["polder_x_map"]).to_csv(OUT / "polder_cross.csv", index=False)
    pr_ = _j("pricing_results.json")
    pd.DataFrame(pr_["results"]).to_csv(OUT / "pricing.csv", index=False)
    ex = _j("exposure.json")
    pd.DataFrame(ex["exposure"]).to_csv(OUT / "exposure.csv", index=False)
    summary = {"universe": ex["universe"], "loan_book": _j("loan_book.json"), "overlap": st["overlap_q25_vs_observed"],
               "aal": st["aal"], "land_stigma": st["land_stigma"], "pricing_placebo": pr_["placebo"],
               "pricing_n_rt": pr_["n_rt"], "model_n_rt": om["n_rt"], "model_flooded": om["flooded"]}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    size = sum(f.stat().st_size for f in OUT.iterdir()) / 1e6
    print(f"dashboard data  {len(list(OUT.iterdir()))} files, {size:.1f} MB")


if __name__ == "__main__":
    build()
