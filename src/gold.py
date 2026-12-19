"""Gold layer: hazard at every building, and RT / kelurahan panels.

building_hazard   one row per building (1.77 M): admin codes from a spatial join to the
                  RT polygons, hazard values sampled from the SINARJI grids at the
                  building centroid, land-value proxy, and the BPBD record of its RT.
rt_panel          one row per RT (GeoParquet): exposure shares, land value, subsidence,
                  observed BPBD flooding 2021-2024.
kelurahan_panel   the same at kelurahan level.

Collateral value proxy (land only): land value zone mean (Rp/m2) x building footprint
(m2). It is the value of the land under the footprint, not a market price of the house.
"""
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from scipy.spatial import cKDTree
from pyproj import Transformer

from config import CRS_GEO, CRS_METRIC, DEPTH_EXPOSED_M, GOLD, RASTERS, SILVER


def sample_rasters(x: np.ndarray, y: np.ndarray) -> pd.DataFrame:
    out = {}
    for name in RASTERS:
        with rasterio.open(SILVER / "rasters" / f"{name}.tif") as r:
            a = r.read(1)
            inv = ~r.transform
            fin = np.isfinite(x) & np.isfinite(y)
            cf, rf = inv * (np.where(fin, x, 0), np.where(fin, y, 0))
            rows, cols = np.floor(rf).astype("int64"), np.floor(cf).astype("int64")
            ok = fin & (rows >= 0) & (rows < r.height) & (cols >= 0) & (cols < r.width)
            v = np.full(len(x), np.nan, dtype="float32")
            v[ok] = a[rows[ok], cols[ok]]
            out[name] = v
    return pd.DataFrame(out)


def assign_rt(b: pd.DataFrame, rt: gpd.GeoDataFrame) -> pd.DataFrame:
    pts = gpd.GeoDataFrame(b[["building_id"]], geometry=gpd.points_from_xy(b["x"], b["y"]), crs=CRS_METRIC)
    poly = rt[["rt_code", "geometry"]].to_crs(CRS_METRIC)
    finite = np.isfinite(b["x"].to_numpy()) & np.isfinite(b["y"].to_numpy())
    pts = pts[finite]
    j = gpd.sjoin(pts, poly, how="left", predicate="within")
    j = j[~j.index.duplicated(keep="first")]
    j["rt_match"] = np.where(j["rt_code"].notna(), "within", "none")
    miss = j["rt_code"].isna()
    if miss.any():
        near = gpd.sjoin_nearest(pts[miss], poly, how="left", max_distance=30, distance_col="d")
        near = near[~near.index.duplicated(keep="first")]["rt_code"]
        j.loc[miss, "rt_code"] = near.reindex(j.index[miss]).values
        j.loc[miss & j["rt_code"].notna(), "rt_match"] = "nearest<=30m"
    return j[["building_id", "rt_code", "rt_match"]]


def water_features(x: np.ndarray, y: np.ndarray) -> pd.DataFrame:
    """Distance to the nearest river and main canal, polder membership and distance to a pump."""
    import shapely
    ok = np.isfinite(x) & np.isfinite(y)
    pts = shapely.points(np.where(ok, x, 0), np.where(ok, y, 0))
    lines = gpd.read_parquet(SILVER / "water_lines.parquet")
    out = {}
    xy = np.column_stack([np.where(ok, x, 0), np.where(ok, y, 0)])
    for label, kinds in [("dist_river_m", ["river"]), ("dist_canal_m", ["canal_macro", "canal_phb"])]:
        # Densify the lines to a vertex every 10 m and use a k-d tree: the distance is exact
        # to within 5 m and runs in seconds for 1.8 M houses.
        geoms = lines[lines["kind"].isin(kinds)].geometry.explode(index_parts=False).values
        geoms = np.asarray(geoms)
        geoms = geoms[(shapely.get_num_coordinates(geoms) >= 2) & (shapely.length(geoms) > 0.5)]
        # Points every 10 m along each line (interpolation is robust to repeated vertices).
        verts = []
        for gm in geoms:
            n = max(2, int(np.ceil(gm.length / 10.0)) + 1)
            verts.append(shapely.get_coordinates(shapely.line_interpolate_point(gm, np.linspace(0, gm.length, n))))
        verts = np.vstack(verts)
        d, _ = cKDTree(verts).query(xy, k=1, workers=-1)
        out[label] = np.where(ok, d, np.nan).astype("float32")
    pol = gpd.read_parquet(SILVER / "water_polders.parquet")
    ptree = shapely.STRtree(pol.geometry.values)
    hit = ptree.query(pts, predicate="within")
    first = pd.Series(hit[1], index=hit[0])
    first = first[~first.index.duplicated()]
    idx = np.full(len(x), -1)
    idx[first.index.to_numpy()] = first.to_numpy()
    idx[~ok] = -1
    out["in_polder"] = idx >= 0
    out["polder_name"] = np.where(idx >= 0, pol["polder_name"].to_numpy()[np.maximum(idx, 0)], None)
    adequate = pol["status"].eq("Terbangun Memadai").to_numpy()
    out["in_polder_adequate"] = (idx >= 0) & adequate[np.maximum(idx, 0)]
    pump_per_km2 = (pol["pump_m3s"] / (pol["area_ha"] / 100)).to_numpy()
    out["polder_pump_m3s_km2"] = np.where(idx >= 0, pump_per_km2[np.maximum(idx, 0)], 0.0).astype("float32")
    pumps = gpd.read_parquet(SILVER / "water_pumps.parquet")
    d, _ = cKDTree(shapely.get_coordinates(pumps.geometry.values)).query(xy, k=1, workers=-1)
    out["dist_pump_m"] = np.where(ok, d, np.nan).astype("float32")
    return pd.DataFrame(out)


def rt_flood_record(fe: pd.DataFrame) -> pd.DataFrame:
    fe = fe[fe["reported_flood"].fillna(True)].sort_values(["rt_code", "date"])
    # A flood event: reports from the same RT on dates no more than 2 days apart.
    gap = fe.groupby("rt_code")["date"].diff().dt.days
    fe = fe.assign(new_event=gap.isna() | (gap > 2))
    g = fe.groupby("rt_code")
    return pd.DataFrame({
        "bpbd_flood_events": g["new_event"].sum().astype("int32"),
        "bpbd_flood_days": g["date"].nunique(),
        "bpbd_reports": g.size(),
        "bpbd_max_depth_cm": g["depth_cm"].max(),
        "bpbd_median_depth_cm": g["depth_cm"].median(),
        "bpbd_first": g["date"].min(),
        "bpbd_last": g["date"].max(),
    }).reset_index()


def add_flags(h: pd.DataFrame) -> pd.DataFrame:
    d = DEPTH_EXPOSED_M
    h["exp_fluvial_q5"] = h["fluvial_q5_2025"] >= d
    h["exp_fluvial_q25"] = h["fluvial_q25_2025"] >= d
    h["exp_fluvial_q50"] = h["fluvial_q50_2025"] >= d
    h["exp_fluvial_q25_2007"] = h["fluvial_q25_2007"] >= d
    h["exp_coastal_dike"] = h["coastal_dike_2025"] >= d
    h["exp_coastal_nodike"] = h["coastal_nodike_2025"] >= d
    h["exp_any_2025"] = h["exp_fluvial_q25"] | h["exp_coastal_dike"]
    h["below_high_tide"] = h["height_hightide_2025"] < 0
    h["sink_cm_yr"] = -100 * h["subs_rate_2024"]
    h["sunk_m_cum"] = -h["subs_cum_2024"]
    h["in_hazard_grid"] = h["fluvial_q25_2025"].notna() & h["height_hightide_2025"].notna()
    return h


def build() -> None:
    GOLD.mkdir(parents=True, exist_ok=True)
    b = pd.read_parquet(SILVER / "buildings.parquet")
    t = Transformer.from_crs(CRS_GEO, CRS_METRIC, always_xy=True)
    b["x"], b["y"] = t.transform(b["lon"].to_numpy(), b["lat"].to_numpy())
    b.loc[~np.isfinite(b["x"]) | ~np.isfinite(b["y"]), ["x", "y"]] = np.nan

    rt = gpd.read_parquet(SILVER / "admin_rt.parquet")
    rt_m = rt.to_crs(CRS_METRIC)
    rt["area_ha"] = rt_m.geometry.area / 1e4
    codes = assign_rt(b, rt)
    b = b.merge(codes, on="building_id", how="left")
    b = b.merge(rt[["rt_code", "rw_code", "kel_code", "kec_code", "kota_code", "kelurahan", "kecamatan", "kota",
                    "is_mainland", "is_rt_placeholder"]], on="rt_code", how="left", validate="many_to_one")

    hz = sample_rasters(b["x"].to_numpy(), b["y"].to_numpy())
    h = pd.concat([b.reset_index(drop=True), hz], axis=1)
    h = add_flags(h)
    h = pd.concat([h, water_features(h["x"].to_numpy(), h["y"].to_numpy())], axis=1)
    h["land_value_under_footprint_rp"] = h["land_value_rp_m2"] * h["footprint_m2"]

    fe = pd.read_parquet(SILVER / "flood_events.parquet")
    rec = rt_flood_record(fe)
    h = h.merge(rec[["rt_code", "bpbd_flood_days", "bpbd_max_depth_cm"]], on="rt_code", how="left")
    h["bpbd_flood_days"] = h["bpbd_flood_days"].fillna(0).astype("int32")
    h.to_parquet(GOLD / "building_hazard.parquet", index=False)
    print(f"gold    building_hazard  {len(h):9,d} rows  in RT {h.rt_code.notna().mean():.4f}  "
          f"in hazard grid {h.in_hazard_grid.mean():.4f}")

    # RT panel: residential, usable buildings carry the exposure and value measures
    r = h[h["is_residential"] & h["usable"] & h["in_hazard_grid"]]
    g = r.groupby("rt_code")
    w = r["footprint_m2"]
    panel = pd.DataFrame({
        "n_res_buildings": g.size(),
        "res_footprint_m2": g["footprint_m2"].sum(),
        "land_value_rp_m2_median": g["land_value_rp_m2"].median(),
        "land_value_rp_m2_wmean": (r["land_value_rp_m2"] * w).groupby(r["rt_code"]).sum() / g["footprint_m2"].sum(),
        "value_proxy_rp": g["land_value_under_footprint_rp"].sum(),
        "share_fluvial_q5": g["exp_fluvial_q5"].mean(),
        "share_fluvial_q25": g["exp_fluvial_q25"].mean(),
        "share_fluvial_q50": g["exp_fluvial_q50"].mean(),
        "share_fluvial_q25_2007": g["exp_fluvial_q25_2007"].mean(),
        "share_coastal_dike": g["exp_coastal_dike"].mean(),
        "share_coastal_nodike": g["exp_coastal_nodike"].mean(),
        "share_any_2025": g["exp_any_2025"].mean(),
        "share_below_high_tide": g["below_high_tide"].mean(),
        "fluvial_q25_depth_mean": g["fluvial_q25_2025"].mean(),
        "fluvial_q25_depth_max": g["fluvial_q25_2025"].max(),
        "coastal_nodike_depth_max": g["coastal_nodike_2025"].max(),
        "sink_cm_yr_mean": g["sink_cm_yr"].mean(),
        "sunk_m_cum_mean": g["sunk_m_cum"].mean(),
        "height_hightide_mean": g["height_hightide_2025"].mean(),
        "height_msl_mean": g["height_msl_2024"].mean(),
        "dist_river_m_mean": g["dist_river_m"].mean(),
        "dist_river_m_min": g["dist_river_m"].min(),
        "dist_canal_m_mean": g["dist_canal_m"].mean(),
        "share_in_polder": g["in_polder"].mean(),
        "share_in_polder_adequate": g["in_polder_adequate"].mean(),
        "polder_pump_m3s_km2": g["polder_pump_m3s_km2"].mean(),
        "dist_pump_m_mean": g["dist_pump_m"].mean(),
    }).reset_index()
    out = rt.merge(panel, on="rt_code", how="left").merge(rec, on="rt_code", how="left")
    out["bpbd_flood_days"] = out["bpbd_flood_days"].fillna(0).astype("int32")
    out["bpbd_flood_events"] = out["bpbd_flood_events"].fillna(0).astype("int32")
    out["bpbd_flooded"] = out["bpbd_flood_days"] > 0
    out["n_res_buildings"] = out["n_res_buildings"].fillna(0).astype("int32")
    out.to_parquet(GOLD / "rt_panel.parquet", index=False)
    print(f"gold    rt_panel         {len(out):9,d} rows  with residential {int((out.n_res_buildings > 0).sum()):,}  "
          f"BPBD-flooded {int(out.bpbd_flooded.sum()):,}")

    # Kelurahan panel
    kel = gpd.read_parquet(SILVER / "admin_kelurahan.parquet")
    gk = r.groupby("kel_code")
    kp = pd.DataFrame({
        "n_res_buildings": gk.size(),
        "value_proxy_rp": gk["land_value_under_footprint_rp"].sum(),
        "land_value_rp_m2_median": gk["land_value_rp_m2"].median(),
        "share_fluvial_q25": gk["exp_fluvial_q25"].mean(),
        "share_coastal_dike": gk["exp_coastal_dike"].mean(),
        "share_coastal_nodike": gk["exp_coastal_nodike"].mean(),
        "share_any_2025": gk["exp_any_2025"].mean(),
        "value_exposed_any_rp": (r["land_value_under_footprint_rp"] * r["exp_any_2025"]).groupby(r["kel_code"]).sum(),
        "sink_cm_yr_mean": gk["sink_cm_yr"].mean(),
    }).reset_index()
    rk = out.groupby("kel_code").agg(n_rt=("rt_code", "size"), rt_flooded=("bpbd_flooded", "sum"),
                                     bpbd_flood_days_max=("bpbd_flood_days", "max")).reset_index()
    kout = kel.merge(kp, on="kel_code", how="left").merge(rk, on="kel_code", how="left")
    kout["share_rt_flooded"] = kout["rt_flooded"] / kout["n_rt"]
    kout.to_parquet(GOLD / "kelurahan_panel.parquet", index=False)
    print(f"gold    kelurahan_panel  {len(kout):9,d} rows")


if __name__ == "__main__":
    build()
