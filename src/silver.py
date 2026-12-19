"""Silver layer: typed, cleaned, renamed tables and standardised rasters.

Tables
  buildings        one row per building footprint (1.77 M), with land-value zone stats
  flood_events     one row per BPBD flood report per RT and timestamp, 2021-2024
  admin_rt, admin_kelurahan, admin_kecamatan, admin_kota   boundaries (GeoParquet)
  shpr_index       BI residential property price index, city x house type x quarter
  ojk_dki_credit   OJK commercial-bank credit and NPL, DKI Jakarta, by period
  ojk_province_use OJK credit and NPL by province and use, latest month
Rasters
  silver/rasters/<name>.tif   float32, NaN nodata, EPSG:32748, names from config.RASTERS
"""
import json
import re

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio

from config import (BRONZE, CRS_GEO, CRS_METRIC, FOOTPRINT_M2_RANGE, LAND_VALUE_RP_M2_RANGE, MAINLAND_KOTA, RASTERS,
                    SILVER, TZ)

NUM = lambda s: pd.to_numeric(s, errors="coerce")  # noqa: E731


def clean_kota(s: pd.Series) -> pd.Series:
    return (s.astype("string").str.replace(r"^(Kota Adm\.|Kab\. Adm\.|Kabupaten Adm\.)\s*", "", regex=True)
            .str.strip().str.title()
            .replace({"Kep. Seribu": "Kepulauan Seribu", "Kab.Adm.Kep.Seribu": "Kepulauan Seribu"}))


def buildings() -> pd.DataFrame:
    b = pd.read_parquet(BRONZE / "buildings.parquet")
    out = pd.DataFrame({
        "building_id": NUM(b["objectid"]).astype("int64"),
        "use": b["d_pengguna"].str.strip().str.upper().replace("", pd.NA),
        "sub_use": b["d_sub_peng"].str.strip().str.upper().replace("", pd.NA),
        "activity": b["d_kegiatan"].str.strip().str.upper().replace("", pd.NA),
        "building_type": b["jenbang_2"].str.strip().replace("", pd.NA),
        "footprint_m2": NUM(b["luasbang"]),
        "floor_area_m2": NUM(b["lt_bangunan"]),
        "floors": NUM(b["jmllnt"]),
        "land_value_rp_m2": NUM(b["mean"]),
        "land_value_min_rp_m2": NUM(b["min_"]),
        "land_value_max_rp_m2": NUM(b["max_"]),
        "land_value_sd_rp_m2": NUM(b["stddev"]),
        "value_zone_no": NUM(b["nozone"]),
        "planning_zone": b["namobj"].str.strip().replace("", pd.NA),
        "src_flood_score": NUM(b["skor_banjir"]),
        "kota_src": clean_kota(b["wadmkk"]).replace("", pd.NA),
        "kecamatan_src": b["wadmkc"].str.strip().replace("", pd.NA),
        "kelurahan_src": b["wadmkd"].str.strip().replace("", pd.NA),
        "rw_src": b["wadmrw"].str.strip().replace("", pd.NA),
        "rt_src": b["wadmrt"].str.strip().replace("", pd.NA),
        "lon": NUM(b["lon"]),
        "lat": NUM(b["lat"]),
    })
    out = out.drop_duplicates("building_id").sort_values("building_id").reset_index(drop=True)
    out["is_residential"] = out["use"].eq("HUNIAN")
    lo, hi = FOOTPRINT_M2_RANGE
    vlo, vhi = LAND_VALUE_RP_M2_RANGE
    out["flag_no_location"] = out["lon"].isna() | out["lat"].isna()
    out["flag_footprint"] = ~out["footprint_m2"].between(lo, hi)
    out["flag_land_value"] = ~out["land_value_rp_m2"].between(vlo, vhi)
    out["usable"] = ~(out["flag_no_location"] | out["flag_footprint"] | out["flag_land_value"])
    return out


def _depth_cm(text: pd.Series) -> pd.Series:
    v = text.astype("string").str.extract(r"(\d+(?:[.,]\d+)?)")[0].str.replace(",", ".")
    v = pd.to_numeric(v, errors="coerce")
    # A handful of reports give metres ("1,5 M"); anything under 5 with an M unit is metres.
    metres = text.astype("string").str.contains(r"\d\s*m\b", case=False, regex=True, na=False) & (v < 5)
    return v.where(~metres, v * 100)


def flood_events(rt_codes: set) -> pd.DataFrame:
    f = pd.read_parquet(BRONZE / "flood_events.parquet")
    rid = f["ID_RT_AR"].astype("string")
    code = rid.str[:2] + "." + rid.str[2:4] + "." + rid.str[4:6] + "." + rid.str[6:10] + "." + rid.str[10:13] + "." + rid.str[13:16]
    ts = pd.to_datetime(NUM(f["WAKTU"]), unit="ms", utc=True).dt.tz_convert(TZ)
    out = pd.DataFrame({
        "rt_code": code,
        "kota": clean_kota("Jakarta " + f["WILAYAH"].str.strip().str.title().str.replace("Jakarta ", "")),
        "kecamatan": f["KECAMATAN"].str.strip().str.title(),
        "kelurahan": f["KELURAHAN"].str.strip().str.title(),
        "ts_wib": ts,
        "date": ts.dt.tz_localize(None).dt.normalize(),
        "depth_cm": _depth_cm(f["GENANGAN"]),
        "depth_class": NUM(f["TINGGI"]).astype("Int64"),
        "reported_flood": f["FLOOD"].str.strip().str.upper().map({"YES": True, "NO": False}),
        "cause": f["KETERANGAN"].str.strip().str.lower().replace({"nan": pd.NA, "-": pd.NA, "": pd.NA}),
        "rt_area_km2": NUM(f["LUAS_AREA"]),
    })
    out = out[f["WILAYAH"].str.strip().str.upper().ne("TANGGAL_TEXT")]  # one stray header row in the feed
    out["rt_in_boundaries"] = out["rt_code"].isin(rt_codes)
    n0 = len(out)
    out = out.drop_duplicates(["rt_code", "ts_wib", "depth_cm", "depth_class"]).reset_index(drop=True)
    out.attrs["dropped_duplicates"] = n0 - len(out)
    return out


def admin() -> dict:
    res = {}
    spec = {
        "admin_rt": {"KDGPUM": "rt_code", "KDFPUM": "rw_code", "KDEPUM": "kel_code", "KDCPUM": "kec_code",
                     "KDPKAB": "kota_code", "WADMRT": "rt", "WADMRW": "rw", "WADMKD": "kelurahan",
                     "WADMKC": "kecamatan", "WADMKK": "kota", "LUASWH": "area_src"},
        "admin_kelurahan": {"KDEPUM": "kel_code", "KDCPUM": "kec_code", "KDPKAB": "kota_code", "WADMKD": "kelurahan",
                            "WADMKC": "kecamatan", "WADMKK": "kota", "LUASWH": "area_src"},
        "admin_kecamatan": {},
        "admin_kota": {},
    }
    for name, cols in spec.items():
        g = gpd.read_parquet(BRONZE / f"{name}.parquet").to_crs(CRS_GEO)
        if cols:
            g = g.rename(columns=cols)[list(cols.values()) + ["geometry"]]
            g["area_src"] = NUM(g["area_src"])
            g["kota"] = clean_kota(g["kota"])
            g["is_mainland"] = g["kota"].isin(MAINLAND_KOTA)
            key = cols.get("KDGPUM") or cols.get("KDEPUM")
            if g[key].duplicated().any():
                # Some units are stored as several polygons with the same code: merge them.
                attrs = g.drop(columns="geometry").groupby(key, as_index=False).first()
                geom = g[[key, "geometry"]].dissolve(by=key).reset_index()
                g = geom.merge(attrs, on=key)[list(cols.values()) + ["is_mainland", "geometry"]]
            if name == "admin_rt":
                g["is_rt_placeholder"] = g["rt"].eq("000")  # land outside any RT (roads, rivers, parks)
        else:
            keep = [c for c in g.columns if c.upper().startswith(("WADM", "KD")) and not c.startswith("_")]
            g = g[keep + ["geometry"]]
            g.columns = [c.lower() for c in g.columns]
            if "wadmkk" in g:
                g["wadmkk"] = clean_kota(g["wadmkk"])
        res[name] = g
    return res


def shpr() -> pd.DataFrame:
    rows = []
    # Table 1: national, 2018Q1 onwards. Table 2: 18 cities, 2022Q2 onwards.
    for sheet, label_col, first_col in [("shpr_tabel1", "c2", 3), ("shpr_tabel2", "c2", 3)]:
        t = pd.read_parquet(BRONZE / f"{sheet}.parquet")
        years = t.iloc[5, first_col:].ffill()
        qtrs = t.iloc[6, first_col:]
        periods = {}
        for c in years.index:
            y, q = years[c], qtrs[c]
            if pd.notna(y) and pd.notna(q) and re.fullmatch(r"\d{4}", str(y).strip()):
                periods[c] = f"{str(y).strip()}Q{ {'I': 1, 'II': 2, 'III': 3, 'IV': 4}[str(q).replace('Q', '').strip()] }"
        city = "NASIONAL" if sheet == "shpr_tabel1" else None
        for i in range(7, len(t)):
            lab = t.at[i, label_col]
            if pd.isna(lab):
                continue
            lab = str(lab).strip()
            if lab in ("KECIL", "MENENGAH", "BESAR", "TOTAL"):
                if city is None:
                    continue
                for c, p in periods.items():
                    v = NUM(pd.Series([t.at[i, c]]))[0]
                    if pd.notna(v):
                        rows.append({"city": city, "house_type": lab.lower(), "quarter": p, "index_2018": v,
                                     "table": sheet})
            elif sheet == "shpr_tabel2" and lab.isupper() and "TABEL" not in lab and "KOTA DAN" not in lab:
                city = lab
    out = pd.DataFrame(rows)
    out["house_type"] = out["house_type"].map({"kecil": "small", "menengah": "medium", "besar": "large", "total": "total"})
    out["quarter_end"] = pd.PeriodIndex(out["quarter"], freq="Q").to_timestamp(how="end").normalize()
    return out.drop_duplicates(["city", "house_type", "quarter"]).reset_index(drop=True)


def ojk() -> tuple:
    t = pd.read_parquet(BRONZE / "ojk_t3_13a.parquet")
    hdr_y, hdr_m = t.iloc[2], t.iloc[3]
    months = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "April": 4, "Mei": 5, "Jun": 6, "Jul": 7, "Agt": 8,
              "Sep": 9, "Okt": 10, "Nov": 11, "Des": 12}
    periods, year, annual_i, prev_m = {}, None, 0, 0
    for c in t.columns[2:]:
        if c.startswith("_"):
            continue
        y, m = hdr_y[c], hdr_m[c]
        if pd.isna(m):
            # Annual (December) columns. The sheet labels its second annual column "2020"
            # twice; the sequence is 2018..2023, so take position, not label.
            if pd.notna(y):
                periods[c] = pd.Timestamp(2018 + annual_i, 12, 31)
                annual_i += 1
            continue
        mm = months[str(m).replace("r)", "").replace("*", "").strip()]
        # The year label sits somewhere inside its block of months, so the first label
        # fixes the starting year and a month that goes backwards starts a new year.
        if year is None:
            year = int(str(y).strip()[:4]) if pd.notna(y) else None
        elif mm < prev_m:
            year += 1
        prev_m = mm
        periods[c] = pd.Timestamp(year, mm, 1) + pd.offsets.MonthEnd(0)
    i = t.index[t["c1"].astype("string").str.strip().eq("DKI Jakarta")][0]
    dki = pd.DataFrame({"period_end": list(periods.values()),
                        "credit_bn": [NUM(pd.Series([t.at[i, c]]))[0] for c in periods],
                        "npl_bn": [NUM(pd.Series([t.at[i + 1, c]]))[0] for c in periods]}).dropna()
    dki["npl_ratio"] = dki["npl_bn"] / dki["credit_bn"]
    dki = dki.drop_duplicates("period_end").sort_values("period_end").reset_index(drop=True)

    u = pd.read_parquet(BRONZE / "ojk_t3_12a.parquet")
    rows = []
    for i in range(4, len(u) - 1):
        name = u.at[i, "c2"]
        if pd.isna(name) or "NPL" in str(name) or pd.isna(u.at[i, "c1"]):
            continue
        if not str(u.at[i + 1, "c2"]).strip().startswith("NPL"):
            continue
        for col, use in [("c3", "working_capital"), ("c4", "investment"), ("c5", "consumption")]:
            rows.append({"province": str(name).strip(), "use": use, "credit_bn": NUM(pd.Series([u.at[i, col]]))[0],
                         "npl_bn": NUM(pd.Series([u.at[i + 1, col]]))[0]})
    prov = pd.DataFrame(rows)
    prov["npl_ratio"] = prov["npl_bn"] / prov["credit_bn"]
    prov["period_end"] = dki["period_end"].max()
    return dki, prov


def water() -> dict:
    """Water network in EPSG:32748. Rivers = DSDA river lines plus the 'Sungai / Kali' layer;
    canals = macro channels and PHB (main drainage) channels; polders with pump capacity."""
    def g(name):
        x = gpd.read_parquet(BRONZE / f"water_{name}.parquet")
        x.columns = [c.lower() for c in x.columns]
        return x.set_geometry("geometry").to_crs(CRS_METRIC)

    out = {}
    rv = []
    for name in ["rivers_dsda", "rivers_kali", "channels_macro", "channels_phb"]:
        x = g(name)
        jenis = x["jenis"].astype("string").str.strip()
        # Classify by the feature's own type, not by layer: the DSDA layer mixes rivers ("Kali")
        # with PHB and other channels.
        kind = np.where(jenis.str.contains("Kali", case=False, na=False), "river",
                        np.where(jenis.str.contains("Phb", case=False, na=False), "canal_phb", "canal_macro"))
        width = NUM(x["lebar"]) if "lebar" in x else NUM(x["lebar_sal"].astype("string").str.extract(r"(\d+(?:\.\d+)?)")[0])
        rv.append(gpd.GeoDataFrame({"name": x["toponimi"].astype("string").str.strip(), "kind": kind, "jenis": jenis,
                                    "width_m": width, "source_layer": name, "geometry": x.geometry}, crs=CRS_METRIC))
    lines = pd.concat(rv, ignore_index=True)
    lines = lines[lines.geometry.notna() & ~lines.geometry.is_empty]
    out["water_lines"] = gpd.GeoDataFrame(lines, crs=CRS_METRIC)
    pol = g("polders")
    out["water_polders"] = gpd.GeoDataFrame({
        "polder_id": pol["id_polder"], "polder_name": pol["nama_polde"].str.strip(),
        "drainage_system": pol["sistem_ali"].str.strip(), "area_ha": NUM(pol["area_ha"]),
        "pump_m3s": NUM(pol["pompa"]), "storage": NUM(pol["storage"]),
        "status": pol["keterangan"].astype("string").str.strip(), "geometry": pol.geometry.buffer(0)},
        crs=CRS_METRIC)
    pump = g("pump_stations")
    out["water_pumps"] = gpd.GeoDataFrame({"name": pump["nama_pompa"].str.strip(), "capacity": NUM(pump["kapasitas"]),
                                           "geometry": pump.geometry}, crs=CRS_METRIC)
    emb = g("river_embankments")
    out["water_embankments"] = gpd.GeoDataFrame({"river": emb["nama_kali"].str.strip(), "type": emb["jenis_tang"].str.strip(),
                                                 "geometry": emb.geometry}, crs=CRS_METRIC)
    return out


def rasters() -> pd.DataFrame:
    d = SILVER / "rasters"
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, src in RASTERS.items():
        with rasterio.open(BRONZE / "rasters" / f"{src}.tif") as r:
            a = r.read(1).astype("float64")
            nod = r.nodata
            mask = ~np.isfinite(a) | (a <= -9e3) | (np.isclose(a, nod) if nod is not None else False)
            a[mask] = np.nan
            prof = r.profile | {"dtype": "float32", "nodata": np.nan, "compress": "deflate", "predictor": 3,
                                "tiled": True, "blockxsize": 256, "blockysize": 256}
            with rasterio.open(d / f"{name}.tif", "w", **prof) as w:
                w.write(a.astype("float32"), 1)
            v = a[np.isfinite(a)]
            legend = json.loads((BRONZE / "rasters" / "meta" / f"{src}_legend.json").read_text())
            rows.append({"name": name, "source_coverage": f"fews__{src}", "crs": str(r.crs), "res_m": round(r.res[0], 2),
                         "width": r.width, "height": r.height, "valid_cells": int(v.size),
                         "min": float(v.min()), "p50": float(np.median(v)), "max": float(v.max()),
                         "positive_cells": int((v > 0).sum()),
                         "legend": "; ".join(f"{e.get('label')}={e['quantity']}" for e in
                                             legend["Legend"][0]["rules"][0]["symbolizers"][0]["Raster"]["colormap"]["entries"])})
    cat = pd.DataFrame(rows)
    cat.to_csv(d / "_catalog.csv", index=False)
    return cat


def build() -> None:
    SILVER.mkdir(parents=True, exist_ok=True)
    b = buildings()
    b.to_parquet(SILVER / "buildings.parquet", index=False)
    print(f"silver  buildings        {len(b):9,d} rows  residential {b.is_residential.sum():,}  usable {b.usable.sum():,}")
    adm = admin()
    for k, g in adm.items():
        g.to_parquet(SILVER / f"{k}.parquet", index=False)
        print(f"silver  {k:16s} {len(g):9,d} rows")
    fe = flood_events(set(adm["admin_rt"]["rt_code"]))
    fe.to_parquet(SILVER / "flood_events.parquet", index=False)
    print(f"silver  flood_events     {len(fe):9,d} rows  (dropped {fe.attrs['dropped_duplicates']} duplicates)")
    s = shpr()
    s.to_parquet(SILVER / "shpr_index.parquet", index=False)
    print(f"silver  shpr_index       {len(s):9,d} rows  cities {s.city.nunique()}")
    dki, prov = ojk()
    dki.to_parquet(SILVER / "ojk_dki_credit.parquet", index=False)
    prov.to_parquet(SILVER / "ojk_province_use.parquet", index=False)
    print(f"silver  ojk_dki_credit   {len(dki):9,d} rows  ojk_province_use {len(prov)} rows")
    for k, g in water().items():
        g.to_parquet(SILVER / f"{k}.parquet", index=False)
        print(f"silver  {k:16s} {len(g):9,d} rows")
    cat = rasters()
    print(f"silver  rasters          {len(cat):9d} grids")


if __name__ == "__main__":
    build()
