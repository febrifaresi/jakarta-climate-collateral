"""Build and execute the three project notebooks (narrative in English). Run after run_all.py."""
from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

ROOT = Path(__file__).resolve().parents[1]
NB = ROOT / "notebooks"

SETUP = """import sys, json, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
ROOT = Path.cwd().parent
sys.path.insert(0, str(ROOT / "src"))
import pandas as pd, numpy as np, geopandas as gpd
from IPython.display import Image, display
pd.set_option("display.width", 140); pd.set_option("display.max_columns", 20)
GOLD, SILVER, REP = ROOT / "data" / "gold", ROOT / "data" / "silver", ROOT / "reports"
FIG = REP / "figures"
def fig(name): display(Image(filename=str(FIG / name), width=860))
def rj(name): return json.loads((REP / name).read_text())"""


def md(s):
    return nbf.v4.new_markdown_cell(s.strip())


def code(s):
    return nbf.v4.new_code_cell(s.strip())


def nb01():
    return [
        md("""
# 01 · Data and exposure

**Project question:** Jakarta has two maps of flood risk — the official hazard model (SINARJI) and the floods
people actually reported to BPBD. Do they agree, why not, which one do land values follow, and what does the
choice do to a mortgage book?

This notebook covers the data pipeline and the exposure of Jakarta's houses. All logic lives in `src/`;
the notebook reads its outputs.
"""),
        code(SETUP),
        md("""
## Sources

| Data | Source | Coverage |
|---|---|---|
| Flood depth (5/25/50-year river and rain floods), coastal flood with and without dike, subsidence, terrain | SINARJI, Dinas Sumber Daya Air DKI, via the Jakarta Satu geoportal (WCS) | grids for 2007, 2015, 2024–2025 |
| Flood reports with depth and cause, by RT | BPBD via Jakarta Satu | Feb 2021 – Nov 2024 |
| 1.77 M building footprints with use and land-value zone (Rp/m²) | Jakarta Satu | current |
| RT, kelurahan, kecamatan and kota boundaries | Jakarta Satu | current |
| Rivers, canals, 65 polders with pump capacity, 202 pump stations | Jakarta Satu (DSDA) | current |
| Residential property price index | Bank Indonesia SHPR | 2018 – Q3 2025 |
| Credit and NPL by province and use | OJK Statistik Perbankan Indonesia | to June 2025 |
"""),
        md("## Bronze → silver → gold"),
        code("""man = json.loads((ROOT / "data" / "bronze" / "_manifest.json").read_text())
pd.DataFrame(man["tables"]).T"""),
        md("""
Cleaning steps worth knowing (all in `src/silver.py`):
- 147 RT codes were stored as several polygons; they are dissolved to one shape per RT (30,516 RTs).
- 264 duplicated BPBD reports and one stray header row are removed.
- In the OJK workbook the year label sits in the middle of its block of months, so the year is inferred from
  the month order; one annual column is mislabelled and is read by position.
- Two of the 18 downloaded grids are pixel-identical to others and are dropped.
"""),
        code("""pd.read_csv(SILVER / "rasters" / "_catalog.csv")[["name", "res_m", "valid_cells", "min", "p50", "max", "positive_cells"]]"""),
        md("""
## Gold: hazard at every house

Each building centroid is placed in its RT polygon (99.99% matched) and every SINARJI grid is sampled at that
point. Distances to rivers and canals, polder membership and distance to the nearest pump come from the
water network.
"""),
        code("""h = pd.read_parquet(GOLD / "building_hazard.parquet")
r = h[h.is_residential & h.usable & h.in_hazard_grid]
print(f"{len(h):,} buildings, {h.is_residential.sum():,} residential, {len(r):,} analysed")
r[["fluvial_q25_2025", "coastal_nodike_2025", "sink_cm_yr", "height_hightide_2025", "dist_river_m",
   "land_value_rp_m2"]].describe().T.round(2)"""),
        md("## Exposure"),
        code("""pd.DataFrame(rj("exposure.json")["exposure"])[["label", "buildings", "share_buildings", "value_rp_tn", "share_value"]]"""),
        code('fig("fig05_exposure.png")'),
        code('fig("fig10_subsidence.png")'),
        md("""
On the 2025 map one house in five sits in a 25-year flood, against fewer than one in ten on the 2007 map. Most
of the increase is in the north and west, where the ground sinks 4–9 cm a year.
"""),
    ]


def nb02():
    return [
        md("""
# 02 · Two maps, and why they differ

The official hazard map and the BPBD reports flag different neighbourhoods. This notebook measures how
different, and tests a simple explanation: the map models water but not the pumps that drain Jakarta's polders.
"""),
        code(SETUP),
        code('fig("fig01_two_maps.png")'),
        md("""
## Validation set-up
Unit: RT with at least 5 houses on the mainland. Target: at least one BPBD flood report, Feb 2021 – Nov 2024.
Models: logistic regression and gradient boosting, **5-fold cross-validation grouped by kecamatan**, so no
district appears in both training and test (neighbouring RTs flood together; random folds would flatter the
score).
"""),
        code("""o = rj("observed_model.json")
print(o["n_rt"], "RTs,", o["flooded"], "with a report")
pd.DataFrame(o["results"]).round(3)"""),
        code('fig("fig04_model_auc.png")'),
        md("## What the map misses"),
        code("""pd.DataFrame(o["polder_x_map"]).round(3)"""),
        code('fig("fig02_polder_vs_map.png")'),
        code("""pd.DataFrame(o["by_river_distance"]).round(3)"""),
        code('fig("fig03_river_distance.png")'),
        md("""
**Reading.** Where the map says “exposed” and the RT is outside a polder, 36% of RTs reported a flood; inside a
pumped polder only 3.8%. The SINARJI river/rain grid behaves like a model without pumping: Jakarta's northern
lowlands sit below the rivers but are kept dry by pumps, while the floods people report come from rivers
overtopping in the south and east. Distance to the river alone separates RTs strongly (9.3% within 100 m,
under 2% beyond 500 m).

**Limits.** Four years of reports is a short record and depends on who reports; the model's probabilities
describe where floods were *reported*, not every flood that happened.
"""),
    ]


def nb03():
    return [
        md("""
# 03 · Is flood risk in the price, and what does it do to a mortgage book?
"""),
        code(SETUP),
        md("""
## Pricing
Outcome: log of the footprint-weighted land-value zone of an RT (Rp/m²). Every model compares RTs **inside the
same kelurahan** (fixed effects) with standard errors clustered by kelurahan, controlling for housing density,
river distance, polder membership, subsidence and the hazard map.

The land value is an official zone value, not a transaction price.
"""),
        code("""p = rj("pricing_results.json")
res = pd.DataFrame(p["results"])
res[res.term.isin(["flooded", "share_fluvial_q25", "sink_cm_yr_mean", "log_dist_river", "share_in_polder"])][
    ["spec", "term", "pct", "ci_low_pct", "ci_high_pct", "p", "n_rt"]].round(3)"""),
        code("""p["placebo"]"""),
        code('fig("fig06_pricing.png")'),
        md("""
An RT with a reported flood has a land value about 5% lower than comparable RTs in the same kelurahan; the
effect holds in most specifications (−3.6% to −6.4%) and no shuffled placebo comes close. The modelled hazard
has no significant effect within kelurahan. Across the whole city (no fixed effects) mapped areas look cheaper,
but that is the north being cheaper overall, not flood risk being priced.
"""),
        md("""
## Synthetic KPR book
No public data gives mortgages by house, so 200,000 loans are simulated on real houses. Assumptions are in
`src/config.py`:

- collateral = land value × footprint + Rp 4.5 M/m² × floor area;
- vintages 2018–2025, re-priced with the BI SHPR index;
- LTV at origination around 75% (max 90%), 15–20-year annuities at 9%;
- PD logit in current LTV, calibrated to the DKI consumption-credit NPL ratio (OJK, June 2025);
- LGD after a 25% fire-sale haircut.
"""),
        code("""rj("loan_book.json")"""),
        md("""
## Stress test
Each scenario gives every loan a flood depth. The house loses structure value by depth (JRC depth-damage curve,
Asia residential) and, where flooded, the land discount estimated above. PD and LGD are re-evaluated.
"""),
        code("""s = rj("stress_results.json")
pd.DataFrame(s["scenarios"])[["scenario", "share_loans_flooded", "collateral_loss_rp_tn", "loans_ltv_over_100",
                              "el_rp_bn", "el_uplift_pct", "el_rate_bp"]].round(4)"""),
        code('fig("fig07_stress_scenarios.png")'),
        code("""s["overlap_q25_vs_observed"], s["aal"]"""),
        code('fig("fig08_overlap.png")'),
        code('fig("fig09_aal_by_kota.png")'),
        md("""
**Reading.** Stressing the book with the 25-year map raises expected loss by about a third and puts the risk in
Jakarta Utara and Barat; repeating the worst reported floods raises it by under a tenth and puts the risk in
Jakarta Selatan and Timur. Only 6% of flagged loans are flagged by both. Applying the map only outside pumped
polders brings it close to the observed view. Subsidence to 2050 is the largest scenario, because sinking
ground deepens every flood the map already shows.

**Limits.** The loans are simulated and the scale is illustrative; read results as percentages. The JRC curve
values were set from memory and should be checked against the source table. Subsidence scenarios are a bathtub
approximation that ignores future pumping and dikes.
"""),
    ]


def build():
    NB.mkdir(exist_ok=True)
    ep = ExecutePreprocessor(timeout=600, kernel_name="python3")
    for name, cells in [("01_data_and_exposure", nb01()), ("02_two_maps_why", nb02()),
                        ("03_pricing_and_stress_test", nb03())]:
        nb = nbf.v4.new_notebook()
        nb["cells"] = cells
        nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
        ep.preprocess(nb, {"metadata": {"path": str(NB)}})
        nbf.write(nb, NB / f"{name}.ipynb")
        errs = sum(1 for c in nb.cells if c.cell_type == "code" for o in c.get("outputs", []) if o.get("output_type") == "error")
        print(f"notebook {name}: {errs} errors")


if __name__ == "__main__":
    build()
