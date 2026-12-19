# Dashboard

Streamlit app for *Two maps of Jakarta's flood risk*. It reads only the small files in `dashboard/data/`
(3.5 MB), built by `python run_all.py dashboard_data`.

```bash
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

On Streamlit Community Cloud: main file `dashboard/app.py`, Python 3.12. The theme is in `.streamlit/config.toml`
at the repository root.

Tabs: Two maps · Why they differ · Is it in the price? · Stress test · Explore & method.
Kelurahan maps are drawn as plain shapes and need no map tiles; the Explore tab uses a street basemap.
