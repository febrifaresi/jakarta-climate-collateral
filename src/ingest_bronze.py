"""Bronze layer: land every raw file in an open format without changing its content.

- Tables (CSV, GeoJSON properties, spreadsheet cells) become Parquet with all values
  kept as text, plus lineage columns _source and _row.
- GeoJSON geometry is kept as-is in GeoParquet.
- GeoTIFFs are extracted byte-for-byte.
A manifest records the SHA-256 of every raw file and of every extracted member.
"""
import hashlib
import io
import json
import zipfile
from datetime import datetime, timezone

import geopandas as gpd
import pandas as pd

from config import BRONZE, RAW_FILES


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _as_text(df: pd.DataFrame, source: str) -> pd.DataFrame:
    df = df.astype("string")
    df["_source"] = source
    df["_row"] = range(1, len(df) + 1)
    return df


def ingest() -> dict:
    for p in RAW_FILES.values():
        if not p.exists():
            raise FileNotFoundError(f"Missing raw file: {p}")
    (BRONZE / "rasters").mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    man = {"ingested_at": now, "raw": {k: {"file": p.name, "sha256": sha256_file(p)} for k, p in RAW_FILES.items()},
           "members": {}, "tables": {}}

    def table(name, df, source):
        out = BRONZE / f"{name}.parquet"
        if isinstance(df, gpd.GeoDataFrame):
            df.to_parquet(out, index=False)
        else:
            _as_text(df, source).to_parquet(out, index=False)
        man["tables"][name] = {"source": source, "rows": len(df)}
        print(f"bronze  {name:28s} {len(df):9,d} rows")

    # SINARJI rasters and their metadata
    with zipfile.ZipFile(RAW_FILES["sinarji"]) as z:
        for m in z.namelist():
            b = z.read(m)
            man["members"][f"sinarji_rasters.zip:{m}"] = sha256_bytes(b)
            if m.endswith(".tif") or m.endswith(".json") or m.endswith(".xml"):
                dest = BRONZE / "rasters" / m.split("sinarji/", 1)[1]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b)
    print(f"bronze  rasters                      {len(list((BRONZE / 'rasters').glob('*.tif'))):9d} GeoTIFFs")

    # Jakarta Satu bundle
    with zipfile.ZipFile(RAW_FILES["jakartasatu"]) as z:
        for m in z.namelist():
            man["members"][f"jakartasatu_bundle.zip:{m}"] = sha256_bytes(z.read(m))
        b = pd.read_csv(io.BytesIO(z.read("jakartasatu/buildings_zona_nilai.csv")), dtype=str, keep_default_na=False)
        r = pd.read_csv(RAW_FILES["buildings_retry"], dtype=str, keep_default_na=False)
        b["_file"] = "buildings_zona_nilai.csv"
        r["_file"] = RAW_FILES["buildings_retry"].name
        table("buildings", pd.concat([b, r], ignore_index=True), "Hosted/Zona_Nilai_Bangunan/FeatureServer/0")
        for m, name in [("bpbd_flood_events_rt.geojson", "flood_events"), ("admin_rt.geojson", "admin_rt"),
                        ("admin_kelurahan.geojson", "admin_kelurahan"), ("admin_kecamatan.geojson", "admin_kecamatan"),
                        ("admin_kota.geojson", "admin_kota")]:
            g = gpd.read_file(io.BytesIO(z.read(f"jakartasatu/{m}")))
            cols = [c for c in g.columns if c != "geometry"]
            g[cols] = g[cols].astype("string")
            g["_source"] = m
            g["_row"] = range(1, len(g) + 1)
            table(name, g, m)

    # Jakarta Satu water network: rivers, channels, embankments, watersheds, polders, pumps
    with zipfile.ZipFile(RAW_FILES["water"]) as z:
        for m in z.namelist():
            man["members"][f"jakartasatu_water.zip:{m}"] = sha256_bytes(z.read(m))
            if not m.endswith(".geojson"):
                continue
            g = gpd.read_file(io.BytesIO(z.read(m)))
            cols = [c for c in g.columns if c != "geometry"]
            g[cols] = g[cols].astype("string")
            g["_source"] = m.split("/")[-1]
            g["_row"] = range(1, len(g) + 1)
            table("water_" + m.split("/")[-1].replace(".geojson", ""), g, m)

    # BI SHPR workbook: every sheet, every cell as text
    with zipfile.ZipFile(RAW_FILES["shpr"]) as z:
        (member,) = [m for m in z.namelist() if m.endswith(".xlsx")]
        b = z.read(member)
        man["members"][f"shpr.zip:{member}"] = sha256_bytes(b)
        for sheet, df in pd.read_excel(io.BytesIO(b), sheet_name=None, header=None, dtype=str).items():
            df.columns = [f"c{i}" for i in range(df.shape[1])]
            table(f"shpr_{sheet.strip().lower().replace(' ', '')}", df, f"{member}#{sheet}")

    # OJK SPI: the two province tables
    x = pd.ExcelFile(RAW_FILES["ojk_spi"])
    for prefix, name in [("Kredit per Lok. Dati I_3.13", "ojk_t3_13a"), ("Kredit JP-OP per Lok._3.12", "ojk_t3_12a")]:
        (sheet,) = [s for s in x.sheet_names if s.startswith(prefix)]
        df = x.parse(sheet, header=None, dtype=str)
        df.columns = [f"c{i}" for i in range(df.shape[1])]
        table(name, df, f"{RAW_FILES['ojk_spi'].name}#{sheet}")

    (BRONZE / "_manifest.json").write_text(json.dumps(man, indent=2))
    return man


if __name__ == "__main__":
    ingest()
