"""Paths, raw inputs and fixed parameters for the Jakarta climate-collateral project."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
BRONZE = DATA / "bronze"
SILVER = DATA / "silver"
GOLD = DATA / "gold"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"

RAW_FILES = {
    "sinarji": RAW / "sinarji_rasters.zip",
    "jakartasatu": RAW / "jakartasatu_bundle.zip",
    "buildings_retry": RAW / "jakartasatu_buildings_retry.csv",
    "shpr": RAW / "shpr.zip",
    "ojk_spi": RAW / "STATISTIK PERBANKAN INDONESIA -Juni 2025.xlsx",
    "water": RAW / "jakartasatu_water.zip",
}

# Working projection for all distance and raster work (UTM 48S, metres).
CRS_METRIC = "EPSG:32748"
CRS_GEO = "EPSG:4326"
TZ = "Asia/Jakarta"

# SINARJI coverages, renamed to plain names. Units: flood depth in metres,
# subsidence rate in metres per year (negative = sinking), subsidence magnitude in
# metres (cumulative, negative), terrain height in metres relative to high tide
# with sea-level rise, ignoring dikes (negative = below high tide).
RASTERS = {
    "fluvial_q5_2007": "Banjir_Q5_2007",
    "fluvial_q25_2007": "Banjir_Q25_2007",
    "fluvial_q50_2007": "Banjir_Q50_2007",
    "fluvial_q5_2025": "Banjir_Q5_2025",
    "fluvial_q25_2025": "Banjir_Q25_2025",
    "fluvial_q50_2025": "Banjir_Q50_2025",
    "coastal_nodike_2007": "Rob_NoDike_2007",
    "coastal_nodike_2015": "Rob_NoDike_2015",
    "coastal_nodike_2025": "Rob_NoDike_2025",
    "coastal_dike_2025": "Rob_Dike_2025",
    "subs_rate_2024": "Laju_Subs_2024_m",
    "subs_cum_2024": "Magnitude_Subs_2024",
    "height_hightide_2025": "DTM_tanpa_tanggul_HighTide_SLR_2025",
    "height_msl_2024": "DTM_tanpa_tanggul_MSL_SLR_2024",
}
# Downloaded but not used: identical to another grid, or a coarser duplicate.
RASTERS_DROPPED = {
    "Laju_Subs_2015_2022_m": "pixel-identical to Laju_Subs_2024_m",
    "Rob_Dike_2007": "pixel-identical to Rob_NoDike_2007 (no dike scenario difference in 2007)",
    "2_1_laju_2025": "100 m version of the subsidence rate; the 25 m grid is used",
    "2_1_magnitude_2025": "100 m version of the subsidence magnitude; the 25 m grid is used",
}

# A building counts as flood-exposed when modelled depth reaches this level.
DEPTH_EXPOSED_M = 0.10
# Depth classes used in tables and maps (metres).
DEPTH_BINS = [0.10, 0.50, 1.00, 2.00]

# Plausibility limits for building records (outside = flagged, not dropped).
FOOTPRINT_M2_RANGE = (10, 20_000)
LAND_VALUE_RP_M2_RANGE = (500_000, 150_000_000)

# Kepulauan Seribu is outside the SINARJI hazard grids.
MAINLAND_KOTA = ["Jakarta Barat", "Jakarta Pusat", "Jakarta Selatan", "Jakarta Timur", "Jakarta Utara"]

# ---------------------------------------------------------------------------
# Synthetic mortgage (KPR) book and stress test. Every number below is an assumption,
# stated here so it can be changed in one place and is reported with the results.
# ---------------------------------------------------------------------------
SEED = 20261218
N_LOANS = 200_000
KPR_ACTIVITIES = ["RUMAH SANGAT KECIL", "RUMAH KECIL", "RUMAH SEDANG", "RUMAH BESAR"]
KPR_VALUE_BAND_RP = (300e6, 5e9)      # houses in this band are 10x more likely to carry a KPR
BUILD_COST_RP_M2 = 4.5e6              # replacement cost of the structure per m2 of floor area
VINTAGES = list(range(2018, 2026))    # origination years, weighted towards recent years
LTV_ORIG_MEAN, LTV_ORIG_MAX = 0.75, 0.90
TENORS_YEARS = [15, 20]
RATE_ANNUAL = 0.09                    # fixed-rate annuity
AS_OF = "2025-12-31"
# Probability of default: logit-linear in current LTV, calibrated so the book average
# equals the DKI consumption-credit NPL ratio (OJK SPI, June 2025) as a rough proxy.
PD_LTV_SLOPE = 2.5                    # +10 pp LTV raises the odds of default by about 28%
PD_FLOOD_MULT = 1.5                   # households flooded >= 0.5 m: PD x1.5 (income and repair shock)
FIRE_SALE_HAIRCUT = 0.25              # recovery = (1 - haircut) x stressed collateral value
LGD_FLOOR = 0.10
# Depth-damage curve for residential buildings, Asia (JRC global flood depth-damage
# functions, Huizinga et al. 2017). Fraction of the structure's value lost at a given depth.
DEPTH_DAMAGE_M = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0]
DEPTH_DAMAGE_FRAC = [0.0, 0.33, 0.49, 0.62, 0.72, 0.87, 0.93, 0.98, 1.0]
# Flood stigma on land value, from first_look pricing (observed flooding, within kelurahan).
LAND_STIGMA = 0.086
SUBSIDENCE_YEARS = {"2035": 10, "2050": 25}
