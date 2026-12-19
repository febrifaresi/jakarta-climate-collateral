# Data sources

All data were retrieved on 18 December 2026 from public endpoints. The raw files are listed in
`data/raw/SOURCES.md` and fingerprinted (SHA-256) in `data/bronze/_manifest.json` on every build.

## SINARJI hazard grids (Dinas Sumber Daya Air DKI Jakarta)

Served by the Jakarta Satu geoportal as WMS/WCS (`dev.dcktrp.id/geoportal/api/proxy/wms/sinarji`). The raw
GeoTIFFs were downloaded with WCS 2.0.1 `GetCoverage`, together with each layer's `DescribeCoverage` and legend.
All grids are EPSG:32748 (UTM 48S).

| Name in this project | Coverage | Grid | Unit |
|---|---|---|---|
| fluvial_q5/q25/q50_2007, _2025 | Banjir_Q5/Q25/Q50_YYYY | 50 m | flood depth, m |
| coastal_nodike_2007/2015/2025 | Rob_NoDike_YYYY | 25 m | coastal flood depth without dike, m |
| coastal_dike_2025 | Rob_Dike_2025 | 25 m | coastal flood depth with dike, m |
| subs_rate_2024 | Laju_Subs_2024_m | 25 m | subsidence rate, m/yr (negative = sinking) |
| subs_cum_2024 | Magnitude_Subs_2024 | 25 m | cumulative subsidence, m |
| height_hightide_2025 | DTM_tanpa_tanggul_HighTide_SLR_2025 | 25 m | ground height vs high tide with sea-level rise, ignoring dikes, m |
| height_msl_2024 | DTM_tanpa_tanggul_MSL_SLR_2024 | 25 m | ground height vs mean sea level, m |

Downloaded but dropped: `Laju_Subs_2015_2022_m` (pixel-identical to `Laju_Subs_2024_m`), `Rob_Dike_2007`
(pixel-identical to `Rob_NoDike_2007`), and the 100 m `2_1_laju_2025` / `2_1_magnitude_2025`.

The layer documentation does not state how the river/rain grids treat pumping. The results here show they behave
like a model without pumps (see notebook 02). The service runs on a development host behind a proxy and states no
licence; treat it as public government data, cite it, and expect the endpoint to change.

## Jakarta Satu (ArcGIS Enterprise, `jakartasatu.jakarta.go.id`)

| Layer | Content | Records |
|---|---|---|
| `BPBD/Histori_Banjir_BPBD_Time_Aware/FeatureServer/0` | flood reports by RT polygon: time, depth text, depth class, cause | 9,653 (Feb 2021 – Nov 2024) |
| `Hosted/Zona_Nilai_Bangunan/FeatureServer/0` | building footprints with use, floor area, admin names, land-value zone statistics (`mean`, `min_`, `max_`, Rp/m²) | 1,768,657 |
| `Batas_Administrasi_DKI_Jakarta_Update_View/FeatureServer/1–5` | RT, RW, kelurahan, kecamatan, kota boundaries | 30,680 RT polygons |
| `DSDA/Sungai_Jakarta`, `Hosted/Kali_Saluran_Jakarta` | rivers (kali), macro and PHB channels | 2,379 lines |
| `Hosted/Polder_Pengendalian_Banjir_DKI_Jakarta` | 65 polders with area, pump capacity (m³/s), storage, status | 65 |
| `Hosted/Rumah_Pompa`, `Hosted/Tanggul_Sungai_DKI_Jakarta`, `Hosted/DAS_DKI_Jakarta` | pump stations, river embankments, watersheds | 202 / 208 / 12 |

The building layer was downloaded with `returnCentroid` (no footprint geometry) in 885 pages of 2,000. Seven pages
failed on a building without a centroid and were re-downloaded (`jakartasatu_buildings_retry.csv`); the combined
table has every object id from 1 to 1,768,657 exactly once.

The land-value fields look like zonal statistics of the official land-value zone map (ZNT). The ZNT service itself
(`petapajak.jakarta.go.id`) requires a token. Treat the values as an official valuation, not as sale prices.

Checked and not used: BNPB InaRISK (server refused), the Satu Data Jakarta "Indeks Bahaya Banjir" (restricted).

## Bank Indonesia, Survei Harga Properti Residensial

`bi.go.id/id/publikasi/laporan/Documents/shpr.zip`: one workbook, primary-market index 2018 = 100, national
from 2018Q1 and 18 cities (including Jabodebek-Banten) from 2022Q2, to 2025Q3. The project chain-links the
Jabodebek-Banten series onto the national one.

## OJK, Statistik Perbankan Indonesia

June 2025 workbook (latest on the list page when checked). Tables 3.12.a (credit and NPL by use and province) and
3.13.a (credit and NPL by province, Dec 2018 – Jun 2025). OJK publishes no mortgage (KPR) data by kelurahan or by
bank, which is why the loan book is synthetic.
