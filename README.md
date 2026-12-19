# Two maps of Jakarta's flood risk

**Is flood risk priced into Jakarta's housing collateral, and which map should a bank stress its mortgage book with?**

Jakarta has two maps of flood risk: the official hazard model (SINARJI, Dinas Sumber Daya Air) and the floods
people actually reported to BPBD. This project puts both on 1.45 million houses, explains why they disagree,
tests which one land values follow, and runs a 200,000-loan synthetic mortgage (KPR) book through both.

**[Live dashboard](https://jakarta-climate-collateral.streamlit.app/)** · **[Slide deck (PDF)](deck/Two%20maps%20of%20Jakarta%27s%20flood%20risk.pdf)** · **[Notebooks](notebooks)**

![Two maps](reports/figures/fig01_two_maps.png)

## Findings

1. **The two maps barely overlap.** On the 2025 map, 21.8% of houses (314,734) sit in a 25-year river/rain
   flood, up from 8.8% on the 2007 map, mostly in the north and west. The 2021–2024 reports cluster along the
   Ciliwung, Krukut, Mampang and Pesanggrahan rivers in the south and east. Of the loans flagged by either view,
   only **6%** are flagged by both.
2. **The map is right about water and blind to pumps.** The map predicts which RTs reported a flood with an AUC
   of **0.59**; rivers, polders and pumps alone reach **0.84** (0.87 with everything), validated on whole
   kecamatan held out. Where the map says "exposed", 36% of RTs outside polders reported a flood, against 3.8%
   inside pumped polders. Within 100 m of a river, 9.3% of RTs reported a flood; beyond 500 m, under 2%.
3. **Land values carry the floods people saw, not the ones the map predicts.** Within the same kelurahan, an RT
   with a reported flood has a **5.0% lower** land value (95% CI −8.9 to −0.9), after controlling for river
   distance, polders, density, subsidence and the map. The map itself has no significant effect (−2.9%). No
   shuffled placebo comes close. Caveat: the land value is an official zone value, not a sale price.
4. **Which map you stress with decides the answer.** Expected credit loss rises **34%** under the 25-year map
   flood and **7%** under a repeat of the worst reported floods. Applying the map only outside pumped polders
   gives **2%**. Subsidence to 2050 is the largest scenario (**+87%**, +92% if the coastal dike also fails),
   because sinking ground deepens every flood the map already shows.

| Scenario | Loans flooded | Expected loss vs no flood | Loans above 100% LTV |
|---|---:|---:|---:|
| Observed: repeat of the worst reported flood | 4.5% | +7% | 437 |
| Map, 25-year, outside polders only | 1.3% | +2% | 219 |
| Map: 25-year flood | 21.8% | +34% | 2,942 |
| Map: 25-year flood + coastal dike fails | 22.1% | +34% | 2,968 |
| Subsidence to 2035, dike holds | 21.8% | +56% | 5,776 |
| Subsidence to 2050, dike fails | 26.9% | +92% | 11,692 |

**For a bank:** a hazard map that ignores drainage over-flags the polder north and under-flags the riverbanks.
A practical approach is to blend the official map with the reported-flood record and the drainage network
(the "calibrated" view here), and to treat subsidence as the slow-moving risk that changes the answer by 2050.

## Explore

| | |
|---|---|
| Dashboard | [jakarta-climate-collateral.streamlit.app](https://jakarta-climate-collateral.streamlit.app/) — two maps, why they differ, pricing, stress test, every RT on a map |
| Deck | [Two maps of Jakarta's flood risk (PDF, 16 slides)](deck/Two%20maps%20of%20Jakarta%27s%20flood%20risk.pdf) |
| Notebooks | [`notebooks/`](notebooks) — 01 data and exposure · 02 two maps and why · 03 pricing and stress test |
| Method | [`docs/model_card.md`](docs/model_card.md) · [`docs/data_sources.md`](docs/data_sources.md) |

## Data

| Data | Source | Coverage |
|---|---|---|
| Flood depth (5/25/50-year), coastal flood with/without dike, subsidence, terrain | SINARJI, Dinas SDA DKI, via Jakarta Satu | grids 2007, 2015, 2024–2025 |
| Flood reports by RT | BPBD via Jakarta Satu | Feb 2021 – Nov 2024 |
| 1.77 M buildings with land-value zone | Jakarta Satu | current |
| Rivers, canals, 65 polders, 202 pumps | Jakarta Satu (DSDA) | current |
| Residential price index | Bank Indonesia SHPR | 2018 – Q3 2025 |
| Credit and NPL by province | OJK Statistik Perbankan Indonesia | to June 2025 |

All loans are **simulated**; everything about the houses is real. Results are shown by RT or kelurahan, never by
house.

## Run it

Python 3.12 or later.

```bash
pip install -r requirements.txt
# put the raw files listed in data/raw/SOURCES.md into data/raw/
python run_all.py          # about 2 minutes: bronze → silver → gold → tests → analysis → figures → dashboard data → notebooks
streamlit run dashboard/app.py
```

The large raw files (about 100 MB in all) are not in git. Rebuilding from them reproduces every result file in `reports/*.json` byte for byte.

## Structure

```
src/        config, ingest_bronze, silver, gold, exposure, observed_model, pricing, loan_book,
            stress_test, figures, export_dashboard_data, build_notebooks
tests/      test_pipeline.py (13 data tests), test_analysis.py (4 result tests)
reports/    *.json results, figures/
dashboard/  Streamlit app and its small data files
notebooks/  three executed notebooks
docs/       data sources, model card
deck/       slide deck
```

## Limits

- BPBD reports cover under four years and depend on who reports.
- The land value is an official zone value, not a transaction price.
- The loan book is synthetic and its scale is illustrative; compare scenarios in percent.
- Subsidence scenarios are a bathtub approximation that ignores future pumps and dikes.
- The JRC depth-damage values in `src/config.py` were entered from memory and should be checked against the source.
- About 1.6% of mainland houses (far south, parts of Kamal Muara) fall outside the hazard grids.
