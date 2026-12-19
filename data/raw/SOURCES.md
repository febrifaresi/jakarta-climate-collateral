# Raw data sources

All files were retrieved on 18 Dec 2026 through public endpoints. Put them in this folder unchanged.

| File | Source | Content |
|---|---|---|
| sinarji_rasters.zip | SINARJI, Dinas Sumber Daya Air DKI Jakarta. WCS 2.0.1 through the Jakarta Satu geoportal proxy (dev.dcktrp.id/geoportal/api/proxy/wms/sinarji) | 18 GeoTIFFs (EPSG:32748) with legends: river/rain flood depth for 5, 25 and 50-year events (2007, 2025), coastal (rob) flood with and without dike, subsidence rate and cumulative subsidence, terrain height vs high tide and mean sea level |
| jakartasatu_bundle.zip | Jakarta Satu ArcGIS Enterprise (jakartasatu.jakarta.go.id) | BPBD flood reports by RT 2021–2024, RT/kelurahan/kecamatan/kota boundaries, 1.77 M building footprints with land-value zone statistics |
| jakartasatu_buildings_retry.csv | Same building layer | 7 pages (14,000 buildings) re-downloaded after a null centroid stopped them the first time |
| shpr.zip | Bank Indonesia, Survei Harga Properti Residensial | Primary-market residential price index, 2018 = 100, to Q3 2025 |
| jakartasatu_water.zip | Jakarta Satu (DSDA layers) | Rivers and channels, river embankments, 12 watersheds, 65 polders with pump capacity, 202 pump stations |
| STATISTIK PERBANKAN INDONESIA -Juni 2025.xlsx | OJK, Statistik Perbankan Indonesia | Credit and NPL by province and by use |
