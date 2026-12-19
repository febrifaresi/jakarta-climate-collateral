"""Two maps of Jakarta's flood risk — Streamlit dashboard.

Reads only the small exported files in dashboard/data (built by src/export_dashboard_data.py).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.colors import sample_colorscale
import streamlit as st

DATA = Path(__file__).parent / "data"

# ----------------------------------------------------------------------------- palette
PAPER, CARD, INK, MUTED, RULE = "#F5F3EE", "#FFFEFB", "#14232E", "#5F6B73", "#E1DDD3"
MODEL, OBS, POLDER, OCHRE, NEUTRAL = "#2E5FA3", "#C4502F", "#0F8A6E", "#B07A12", "#B5B0A6"
SEQ_MODEL = [[0, "#EEF1F5"], [0.35, "#9DB3D6"], [0.7, MODEL], [1, "#173A6B"]]
SEQ_OBS = [[0, "#F6EEEA"], [0.35, "#E3A58F"], [0.7, OBS], [1, "#7A2A14"]]
SEQ_TEAL = [[0, "#EAF4F1"], [0.5, "#7CC0AE"], [1, "#0B5E4B"]]
SEQ_OCHRE = [[0, "#FBF5E6"], [0.4, "#E0BE73"], [0.75, OCHRE], [1, "#5E3F06"]]

st.set_page_config(page_title="Two maps of Jakarta's flood risk", page_icon="🌊", layout="wide")

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,500;8..60,600&family=IBM+Plex+Sans:wght@400;500;600&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, p, li, label, .stRadio, .stSelectbox {{
  font-family: 'IBM Plex Sans', system-ui, sans-serif; color: {INK}; }}
.stApp {{ background: {PAPER}; }}
.block-container {{ padding-top: 3rem; max-width: 1240px; }}
h1, h2, h3, .serif {{ font-family: 'Source Serif 4', Georgia, serif !important; color: {INK}; letter-spacing: -0.01em; }}
.kicker {{ text-transform: uppercase; letter-spacing: .14em; font-size: .74rem; color: {MUTED}; font-weight: 600; }}
.hero-title {{ font-family: 'Source Serif 4', Georgia, serif; font-size: 2.55rem; line-height: 1.08; font-weight: 600; margin: .2rem 0 .5rem; }}
.hero-title .m {{ color: {MODEL}; }} .hero-title .o {{ color: {OBS}; }}
.hero-lede {{ font-size: 1.04rem; color: #33424C; max-width: 800px; }}
.tide {{ display: flex; height: 10px; border-radius: 5px; overflow: hidden; margin: 1.1rem 0 .3rem; }}
.tiles {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin: 1rem 0 .6rem; }}
.tile {{ background: {CARD}; border: 1px solid {RULE}; border-radius: 10px; padding: 14px 16px 12px; }}
.tile .lab {{ font-size: .74rem; color: {MUTED}; text-transform: uppercase; letter-spacing: .08em; font-weight: 600; }}
.tile .val {{ font-family: 'Source Serif 4', Georgia, serif; font-size: 2rem; font-weight: 600; line-height: 1.1; margin-top: 4px; }}
.tile .note {{ font-size: .82rem; color: #46535B; margin-top: 2px; }}
.tile.m {{ border-top: 4px solid {MODEL}; }} .tile.o {{ border-top: 4px solid {OBS}; }}
.tile.p {{ border-top: 4px solid {POLDER}; }} .tile.k {{ border-top: 4px solid {INK}; }}
.note-card {{ background: {CARD}; border-left: 3px solid {POLDER}; padding: 10px 14px; border-radius: 4px;
  font-size: .92rem; color: #2F3D46; margin: .4rem 0 1rem; }}
.legend-dot {{ display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:6px; vertical-align:middle; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 4px; border-bottom: 1px solid {RULE}; }}
.stTabs [data-baseweb="tab"] {{ font-family: 'Source Serif 4', Georgia, serif; font-size: 1.08rem; padding: 8px 14px; }}
.stTabs [aria-selected="true"] {{ color: {MODEL} !important; }}
footer, #MainMenu {{ visibility: hidden; }}
@media (max-width: 900px) {{ .tiles {{ grid-template-columns: repeat(2, 1fr); }} .hero-title {{ font-size: 1.9rem; }} }}
</style>
""", unsafe_allow_html=True)


# ----------------------------------------------------------------------------- data
@st.cache_data
def load():
    rd = lambda n: pd.read_csv(DATA / f"{n}.csv")  # noqa: E731
    d = {k: rd(k) for k in ["scenarios", "by_kota", "model_results", "river_bands", "polder_cross", "pricing",
                            "exposure", "rt_points"]}
    for k in ["kelurahan", "rivers", "polders"]:
        d[k] = json.loads((DATA / f"{k}.geojson").read_text())
    d["kel"] = pd.DataFrame([f["properties"] for f in d["kelurahan"]["features"]])
    d["summary"] = json.loads((DATA / "summary.json").read_text())
    return d


D = load()
S = D["summary"]
SC = D["scenarios"].set_index("scenario")
MR = D["model_results"]
PR = D["pricing"]
CENTER = {"lat": -6.2, "lon": 106.835}


def layout(fig, h=380, **kw):
    fig.update_layout(
        height=h, margin=dict(l=10, r=20, t=30, b=10), paper_bgcolor=PAPER, plot_bgcolor=PAPER,
        font=dict(family="IBM Plex Sans, system-ui, sans-serif", color=INK, size=13),
        hoverlabel=dict(bgcolor=CARD, bordercolor=RULE, font=dict(color=INK, size=12)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, bgcolor="rgba(0,0,0,0)"), **kw)
    fig.update_xaxes(gridcolor=RULE, zeroline=False, linecolor=RULE)
    fig.update_yaxes(gridcolor=RULE, zeroline=False, linecolor=RULE)
    return fig


def line_trace(gj, color, width=1.2, name="rivers", opacity=0.7):
    lon, lat = [], []
    for f in gj["features"]:
        g = f["geometry"]
        parts = g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
        for p in parts:
            lon += [c[0] for c in p] + [None]
            lat += [c[1] for c in p] + [None]
    return go.Scattermap(lon=lon, lat=lat, mode="lines", line=dict(color=color, width=width), name=name,
                         hoverinfo="skip", opacity=opacity)


def _parts(g):
    if g["type"] in ("LineString", "MultiLineString"):
        return g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    return [poly[0] for poly in polys]


def flat_lines(gj, color, width=1.0, opacity=0.6):
    lon, lat = [], []
    for f in gj["features"]:
        for p in _parts(f["geometry"]):
            lon += [c[0] for c in p] + [None]
            lat += [c[1] for c in p] + [None]
    return go.Scatter(x=lon, y=lat, mode="lines", line=dict(color=color, width=width), hoverinfo="skip",
                      opacity=opacity, showlegend=False)


def kel_map(col, scale, zmax, title_fmt, h=520, show_polders=False, cb_title=""):
    """Kelurahan choropleth drawn as plain filled shapes: no basemap tiles or map libraries to load."""
    k = D["kel"].set_index("kel_code")
    fig = go.Figure()
    for f in D["kelurahan"]["features"]:
        pr = f["properties"]
        v = k.at[pr["kel_code"], col]
        v = 0.0 if pd.isna(v) else float(v)
        color = sample_colorscale(scale, [min(max(v / zmax, 0), 1)])[0]
        lon, lat = [], []
        for ring in _parts(f["geometry"]):
            lon += [c[0] for c in ring] + [None]
            lat += [c[1] for c in ring] + [None]
        txt = f"<b>{pr['kelurahan']}</b><br>{pr['kota']}<br>" + title_fmt.format(v=v)
        fig.add_trace(go.Scatter(x=lon, y=lat, fill="toself", fillcolor=color, mode="lines",
                                 line=dict(color="white", width=0.5), hoveron="fills", text=txt, hoverinfo="text",
                                 showlegend=False))
    fig.add_trace(flat_lines(D["rivers"], INK, 0.9, 0.55))
    if show_polders:
        fig.add_trace(flat_lines(D["polders"], POLDER, 1.6, 0.95))
    # colour bar
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", showlegend=False, hoverinfo="skip",
                             marker=dict(colorscale=scale, cmin=0, cmax=zmax, color=[0], showscale=True,
                                         colorbar=dict(thickness=10, len=0.5, x=1.0, outlinewidth=0,
                                                       tickformat=".0%" if zmax <= 1 else ",.0f",
                                                       tickfont=dict(color=MUTED, size=11),
                                                       title=dict(text=cb_title, font=dict(color=MUTED, size=11))))))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, scaleanchor="x", scaleratio=1.0)
    fig.update_layout(height=h, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor=PAPER, plot_bgcolor=PAPER,
                      hoverlabel=dict(bgcolor=CARD, bordercolor=RULE, font=dict(color=INK, size=12)), dragmode="pan")
    return fig


# ----------------------------------------------------------------------------- hero
ov = S["overlap"]
m_auc = MR[(MR.features == "map") & (MR.model == "boosting")].auc.iloc[0]
w_auc = MR[(MR.features == "water") & (MR.model == "boosting")].auc.iloc[0]
main_fl = PR[(PR.spec == "main") & (PR.term == "flooded")].iloc[0]
main_map = PR[(PR.spec == "main") & (PR.term == "share_fluvial_q25")].iloc[0]
flagged = ov["both"] + ov["modelled_only"] + ov["observed_only"]
tide = "".join(f'<div style="flex:{v};background:{c}" title="{lab}: {v:,} loans"></div>' for lab, v, c in
               [("map only", ov["modelled_only"], MODEL), ("both", ov["both"], INK), ("reports only", ov["observed_only"], OBS)])

st.markdown(f"""
<div class="kicker">Jakarta · climate risk on housing collateral · 2021–2025 data</div>
<div class="hero-title">Two maps of Jakarta's flood risk: <span class="m">the official model</span> and
<span class="o">the floods people reported</span>. They barely agree.</div>
<div class="hero-lede">Official hazard grids, BPBD flood reports, rivers, polders and land-value zones on 1.45 million
houses, plus a 200,000-loan synthetic mortgage book, show where the two views differ, why, and which one Jakarta's
land values follow.</div>
<div class="tide">{tide}</div>
<div style="font-size:.74rem;color:{MUTED}"><span class="legend-dot" style="background:{MODEL}"></span>flagged by the map only
&nbsp; <span class="legend-dot" style="background:{INK}"></span>both &nbsp; <span class="legend-dot" style="background:{OBS}"></span>reports only
&nbsp;·&nbsp; {flagged:,} of 200,000 loans flagged by either view</div>
<div class="tiles">
  <div class="tile k"><div class="lab">Common ground</div><div class="val">{ov['jaccard']:.0%}</div>
    <div class="note">of flagged loans are flagged by both views</div></div>
  <div class="tile m"><div class="lab">Map predicts reports</div><div class="val">AUC {m_auc:.2f}</div>
    <div class="note">vs {w_auc:.2f} from rivers, polders and pumps alone</div></div>
  <div class="tile o"><div class="lab">Land-value discount</div><div class="val">{main_fl['pct']:+.1f}%</div>
    <div class="note">for RTs with a reported flood (95% CI {main_fl['ci_low_pct']:+.1f} to {main_fl['ci_high_pct']:+.1f}); map: {main_map['pct']:+.1f}%, n.s.</div></div>
  <div class="tile p"><div class="lab">Stress test, credit loss</div><div class="val">+{SC.loc['modelled_q25','el_uplift_pct']:.0%} vs +{SC.loc['observed_worst','el_uplift_pct']:.0%}</div>
    <div class="note">25-year map flood vs repeat of the worst reported flood</div></div>
</div>
""", unsafe_allow_html=True)

tab1, tab2, tab3, tab4, tab5 = st.tabs(["Two maps", "Why they differ", "Is it in the price?", "Stress test",
                                        "Explore & method"])

# ============================================================================= Two maps
with tab1:
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"#### <span style='color:{MODEL}'>What the hazard map says</span>", unsafe_allow_html=True)
        st.caption("Share of houses under ≥10 cm in a 25-year river/rain flood, SINARJI 2025")
        st.plotly_chart(kel_map("share_fluvial_q25", SEQ_MODEL, 1, "Houses in 25-year flood: {v:.0%}"),
                        width="stretch", config={"displayModeBar": False})
    with c2:
        st.markdown(f"#### <span style='color:{OBS}'>Where floods were reported</span>", unsafe_allow_html=True)
        st.caption("Share of RTs with a BPBD flood report, Feb 2021 – Nov 2024")
        st.plotly_chart(kel_map("share_rt_flooded", SEQ_OBS, 0.5, "RTs with a report: {v:.0%}"),
                        width="stretch", config={"displayModeBar": False})
    e = D["exposure"].set_index("measure")
    st.markdown(f"""<div class="note-card">On the 2025 map, <b>{e.loc['exp_fluvial_q25','share_buildings']:.1%}</b> of
    Jakarta's houses ({e.loc['exp_fluvial_q25','buildings']:,}) sit in a 25-year flood, up from
    {e.loc['exp_fluvial_q25_2007','share_buildings']:.1%} on the 2007 map, mostly in the low, sinking north and west.
    The floods BPBD recorded in 2021–2024 cluster instead along the Ciliwung, Krukut, Mampang and Pesanggrahan rivers
    in the south and east.</div>""", unsafe_allow_html=True)
    ex = D["exposure"].copy()
    lab = {"exp_fluvial_q25_2007": "25-year flood, 2007 map", "exp_fluvial_q5": "5-year flood, 2025 map",
           "exp_fluvial_q25": "25-year flood, 2025 map", "exp_fluvial_q50": "50-year flood, 2025 map",
           "below_high_tide": "Ground below high tide", "exp_coastal_nodike": "Coastal flood if the dike fails",
           "exp_coastal_dike": "Coastal flood, dike holds"}
    ex = ex[ex.measure.isin(lab)].assign(name=lambda x: x.measure.map(lab)).set_index("measure").loc[list(lab)]
    col = [NEUTRAL, MODEL, MODEL, MODEL, OCHRE, OCHRE, OCHRE]
    fig = go.Figure(go.Bar(y=ex["name"], x=ex["share_buildings"], orientation="h", marker_color=col,
                           text=[f"{a:.1%} · {b:,} houses" for a, b in zip(ex.share_buildings, ex.buildings)],
                           textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x:.1%}<extra></extra>"))
    fig.update_xaxes(tickformat=".0%", range=[0, 0.36], title="Share of houses (modelled depth ≥ 10 cm)")
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(layout(fig, 330), width="stretch", config={"displayModeBar": False})

# ============================================================================= Why
with tab2:
    st.markdown("### The map is right about water, and blind to pumps")
    pc = D["polder_cross"]
    order = [("outside", "map: exposed"), ("outside", "map: not exposed"),
             ("inside a pumped polder", "map: exposed"), ("inside a pumped polder", "map: not exposed")]
    pc = pc.set_index(["polder_band", "map_band"]).loc[order].reset_index()
    names = ["Map: exposed · outside polders", "Map: not exposed · outside polders",
             "Map: exposed · inside pumped polders", "Map: not exposed · inside pumped polders"]
    c1, c2 = st.columns([1.15, 1])
    with c1:
        fig = go.Figure(go.Bar(y=names, x=pc.flooded_rate, orientation="h", marker_color=[OBS, NEUTRAL, POLDER, NEUTRAL],
                               text=[f"{r:.1%}  ({n:,} RTs)" for r, n in zip(pc.flooded_rate, pc.rts)],
                               textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x:.1%}<extra></extra>"))
        fig.update_xaxes(tickformat=".0%", range=[0, pc.flooded_rate.max() * 1.6], title="RTs with a flood report, 2021–24")
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(layout(fig, 330), width="stretch", config={"displayModeBar": False})
        rb = D["river_bands"]
        rb = rb[rb.river_band != ">2 km"]
        fig = go.Figure(go.Bar(x=rb.river_band, y=rb.flooded_rate, marker_color=OBS,
                               text=[f"{v:.1%}" for v in rb.flooded_rate], textposition="outside",
                               customdata=rb.rts, hovertemplate="%{x}: %{y:.1%} of %{customdata:,} RTs<extra></extra>"))
        fig.update_yaxes(tickformat=".0%", range=[0, rb.flooded_rate.max() * 1.25], title="RTs with a report")
        fig.update_xaxes(title="Distance from the RT's houses to the nearest river")
        st.plotly_chart(layout(fig, 300), width="stretch", config={"displayModeBar": False})
    with c2:
        st.caption("Kelurahan shaded by the share of houses inside one of Jakarta's 65 pumped polders (outlined in green)")
        st.plotly_chart(kel_map("share_in_polder", SEQ_TEAL, 1, "Houses inside a polder: {v:.0%}", h=430,
                                show_polders=True), width="stretch", config={"displayModeBar": False})
        mb = MR[MR.model == "boosting"].set_index("features").loc[["map", "terrain", "water", "all"]]
        nm = ["Hazard map (SINARJI)", "Terrain and subsidence", "Rivers, polders, pumps", "All together"]
        fig = go.Figure()
        for n, v, c in zip(nm, mb.auc, [MODEL, NEUTRAL, POLDER, INK]):
            fig.add_trace(go.Scatter(x=[0.5, v], y=[n, n], mode="lines+markers", line=dict(color=c, width=4),
                                     marker=dict(size=[0, 13], color=c), hovertemplate=f"{n}: AUC {v:.3f}<extra></extra>"))
            fig.add_annotation(x=v, y=n, text=f"{v:.2f}", showarrow=False, xshift=22)
        fig.add_vline(x=0.5, line_dash="dash", line_color=MUTED)
        fig.update_xaxes(range=[0.48, 0.95], title="AUC (5-fold, grouped by kecamatan); 0.5 = coin flip")
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(layout(fig, 280, showlegend=False), width="stretch", config={"displayModeBar": False})
    st.markdown(f"""<div class="note-card">Where the map says “exposed” and the area is <b>outside</b> a polder, a flood
    was reported in {pc.flooded_rate[0]:.0%} of RTs. <b>Inside</b> a pumped polder, only {pc.flooded_rate[2]:.1%}. The
    SINARJI river/rain grid behaves like a no-pumping model: the north's lowlands are below the rivers but drained by
    pumps, while the floods people actually report come from rivers overtopping in the south and east.</div>""",
                unsafe_allow_html=True)

# ============================================================================= Price
with tab3:
    st.markdown("### Land values carry the floods people saw, not the ones the map predicts")
    specs = [("main", "Main: kelurahan FE + controls"), ("observed_only", "This measure alone"),
             ("weighted_by_houses", "Weighted by houses"), ("rt_with_20plus_houses", "RTs with 20+ houses"),
             ("excluding_jakarta_utara", "Excluding Jakarta Utara"), ("south_and_east_only", "South and East only"),
             ("no_fixed_effects", "No kelurahan fixed effects")]
    c1, c2 = st.columns(2)
    for col, term, color, title in [(c1, "flooded", OBS, "RT had a reported flood"),
                                    (c2, "share_fluvial_q25", MODEL, "All houses mapped in a 25-year flood")]:
        rows = []
        for s, lab_ in specs:
            sp = "modelled_only" if (s == "observed_only" and term != "flooded") else s
            r = PR[(PR.spec == sp) & (PR.term == term)]
            if len(r):
                rows.append((lab_, r.iloc[0]))
        fig = go.Figure()
        for lab_, r in rows:
            c = color if r.p < 0.05 else NEUTRAL
            fig.add_trace(go.Scatter(x=[r.ci_low_pct, r.ci_high_pct], y=[lab_, lab_], mode="lines", line=dict(color=c, width=3),
                                     hoverinfo="skip"))
            fig.add_trace(go.Scatter(x=[r.pct], y=[lab_], mode="markers", marker=dict(color=c, size=11, line=dict(color=PAPER, width=1.5)),
                                     hovertemplate=f"{lab_}: {r.pct:+.1f}% (95% CI {r.ci_low_pct:+.1f} to {r.ci_high_pct:+.1f}), p = {r.p:.3f}<extra></extra>"))
        fig.add_vline(x=0, line_color=MUTED)
        fig.update_xaxes(range=[-30, 12], title="Difference in land value (%)")
        fig.update_yaxes(autorange="reversed")
        with col:
            st.markdown(f"**{title}**")
            st.plotly_chart(layout(fig, 360, showlegend=False), width="stretch", config={"displayModeBar": False})
    pl = S["pricing_placebo"]
    dr = PR[(PR.spec == "main") & (PR.term == "log_dist_river")].iloc[0]
    st.markdown(f"""<div class="note-card">Comparing RTs inside the same kelurahan ({S['pricing_n_rt']:,} RTs), an RT that
    reported a flood carries a land value about <b>{abs(main_fl['pct']):.0f}% lower</b>, after controlling for housing
    density, river distance, polders, subsidence and the hazard map. Shuffling the flood label within each kelurahan
    {pl['n']} times never produced an effect as large (placebo mean {pl['perm_mean']:+.4f} vs actual {pl['real_within_slope']:+.4f}
    in log points). Doubling the distance from the river adds about {100 * (2 ** (np.log1p(dr.pct / 100)) - 1):.1f}% to land value.
    The modelled hazard has no significant effect within kelurahan; across the city (no fixed effects) mapped areas are
    cheaper, but that is the north being cheaper, not the flood risk being priced.
    <br><br><b>Caveat:</b> the land value is an official zone value, not a sale price. A discount means the valuation
    reflects flooding; it does not prove that buyers pay less.</div>""", unsafe_allow_html=True)

# ============================================================================= Stress
with tab4:
    lb = S["loan_book"]
    st.markdown("### Which map you stress with decides the answer")
    st.caption(f"Synthetic book: {lb['n_loans']:,} KPR loans placed on real houses (EAD Rp {lb['ead_rp_tn']:.0f} T, "
               f"median loan Rp {lb['median_loan_rp_mn']:,.0f} M, LTV {lb['ltv_now_mean_ead_weighted']:.0%}), PD calibrated to "
               f"the DKI consumption-credit NPL ratio of {lb['pd_target_dki_consumption_npl']:.2%} (OJK, June 2025).")
    rows = [("observed_worst", "Observed: repeat of the worst reported flood", OBS),
            ("modelled_q25_outside_polders", "Map, 25-year, outside polders only", POLDER),
            ("modelled_q5", "Map: 5-year flood", MODEL), ("modelled_q25", "Map: 25-year flood", MODEL),
            ("modelled_q50", "Map: 50-year flood", MODEL), ("dike_failure", "Map: 25-year + coastal dike fails", MODEL),
            ("subsidence_2035_dike_holds", "Subsidence to 2035, dike holds", OCHRE),
            ("subsidence_2050_dike_holds", "Subsidence to 2050, dike holds", OCHRE),
            ("subsidence_2050_dike_fails", "Subsidence to 2050, dike fails", OCHRE)]
    sc = SC.loc[[r[0] for r in rows]]
    metric = st.radio("Show", ["Increase in expected loss", "Loans flooded", "Loans pushed above 100% LTV"],
                      horizontal=True)
    if metric == "Increase in expected loss":
        x, fmt, ttl = sc.el_uplift_pct, ".0%", "vs. no flood"
    elif metric == "Loans flooded":
        x, fmt, ttl = sc.share_loans_flooded, ".1%", "share of the book"
    else:
        x, fmt, ttl = sc.loans_ltv_over_100, ",.0f", "loans"
    fig = go.Figure(go.Bar(y=[r[1] for r in rows], x=x, orientation="h", marker_color=[r[2] for r in rows],
                           text=[format(v, fmt) for v in x], textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: %{x:" + fmt + "}<extra></extra>"))
    fig.update_xaxes(tickformat=fmt, range=[0, x.max() * 1.18], title=f"{metric} ({ttl})")
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(layout(fig, 400), width="stretch", config={"displayModeBar": False})

    c1, c2 = st.columns(2)
    with c1:
        bk = D["by_kota"].set_index("kota").loc[["Jakarta Utara", "Jakarta Barat", "Jakarta Pusat", "Jakarta Timur",
                                                 "Jakarta Selatan"]]
        fig = go.Figure()
        for c, color, n in [("aal_modelled_rp_bn", MODEL, "Hazard map"), ("aal_calibrated_rp_bn", POLDER, "Calibrated to reports"),
                            ("aal_observed_rp_bn", OBS, "Reports 2021–24")]:
            fig.add_trace(go.Bar(y=bk.index, x=bk[c], name=n, orientation="h", marker_color=color,
                                 hovertemplate=n + ": Rp %{x:,.0f} bn<extra></extra>"))
        fig.update_layout(barmode="group")
        fig.update_xaxes(title="Average annual damage to houses in the book (Rp bn)")
        fig.update_yaxes(autorange="reversed")
        st.markdown("**Where the money is at risk, by view**")
        st.plotly_chart(layout(fig, 380), width="stretch", config={"displayModeBar": False})
    with c2:
        view = st.selectbox("Map the increase in expected loss under", ["Map: 25-year flood", "Observed: worst reported flood",
                                                                        "Subsidence to 2050, dike fails"])
        col = {"Map: 25-year flood": "el_m25_uplift_rp", "Observed: worst reported flood": "el_obs_uplift_rp",
               "Subsidence to 2050, dike fails": "el_s2050_uplift_rp"}[view]
        scale = {"el_m25_uplift_rp": SEQ_MODEL, "el_obs_uplift_rp": SEQ_OBS, "el_s2050_uplift_rp": SEQ_OCHRE}[col]
        k = D["kel"]
        zmax = float(np.nanquantile(k[["el_m25_uplift_rp", "el_obs_uplift_rp"]].to_numpy(), 0.97)) / 1e9
        D["kel"]["_z"] = k[col] / 1e9
        st.plotly_chart(kel_map("_z", scale, zmax, "Extra expected loss: Rp {v:,.1f} bn", h=380,
                                cb_title="Rp bn"),
                        width="stretch", config={"displayModeBar": False})
    st.markdown(f"""<div class="note-card">How it works: each loan's house loses structure value by depth (JRC depth-damage
    curve, Asia residential) and, where the scenario floods it, {S['land_stigma']:.1%} of its land value (the discount
    estimated in the previous tab). PD is re-evaluated at the new LTV, ×1.5 for households flooded ≥ 0.5 m; LGD at the new
    collateral value with a 25% fire-sale haircut. Subsidence scenarios lower the ground at its measured rate and are a
    bathtub approximation. Everything about the loans is simulated; everything about the houses is real.</div>""",
                unsafe_allow_html=True)

# ============================================================================= Explore
with tab5:
    pts = D["rt_points"]
    c1, c2, c3 = st.columns([1, 1, 1.2])
    kota = c1.selectbox("Kota", ["All"] + sorted(pts.kota.dropna().unique()))
    sub = pts if kota == "All" else pts[pts.kota == kota]
    kel_opt = ["All"] + sorted(sub.kelurahan.dropna().unique())
    kel_sel = c2.selectbox("Kelurahan", kel_opt)
    if kel_sel != "All":
        sub = sub[sub.kelurahan == kel_sel]
    colour = c3.radio("Colour RTs by", ["Model: chance of a reported flood", "Hazard map: share in 25-year flood",
                                        "Reported a flood 2021–24"], horizontal=False)
    if colour.startswith("Model"):
        z, cs, zmax = sub.p_observed, SEQ_TEAL, max(0.3, float(sub.p_observed.quantile(0.98)))
    elif colour.startswith("Hazard"):
        z, cs, zmax = sub.map_q25, SEQ_MODEL, 1
    else:
        z, cs, zmax = sub.flooded, [[0, "#D9D4C9"], [1, OBS]], 1
    zoom = 9.6 if kel_sel == "All" and kota == "All" else (11 if kel_sel == "All" else 13.3)
    center = CENTER if kota == "All" and kel_sel == "All" else {"lat": float(sub.lat.mean()), "lon": float(sub.lon.mean())}
    fig = go.Figure(go.Scattermap(
        lon=sub.lon, lat=sub.lat, mode="markers",
        marker=dict(size=np.clip(np.sqrt(sub.houses) * 1.1, 4, 14), color=z, colorscale=cs, cmin=0, cmax=zmax,
                    opacity=0.85, colorbar=dict(thickness=10, len=0.5, outlinewidth=0)),
        customdata=np.stack([sub.rt_code, sub.kelurahan, sub.houses, sub.map_q25, sub.flooded, sub.events,
                             sub.p_observed, sub.dist_river_m, sub.in_polder, sub.land_value_jt_m2], axis=1),
        hovertemplate=("<b>RT %{customdata[0]}</b> · %{customdata[1]}<br>%{customdata[2]} houses<br>"
                       "Map, 25-year: %{customdata[3]:.0%} of houses<br>Reported flood: %{customdata[4]} "
                       "(%{customdata[5]} events)<br>Model chance: %{customdata[6]:.1%}<br>River: %{customdata[7]:,.0f} m · "
                       "in polder %{customdata[8]:.0%}<br>Land value: Rp %{customdata[9]:.1f} jt/m²<extra></extra>")))
    fig.add_trace(line_trace(D["rivers"], INK, 1.0, opacity=0.5))
    fig.update_layout(map=dict(style="carto-positron", center=center, zoom=zoom), showlegend=False, height=560,
                      margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor=PAPER)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption(f"{len(sub):,} RTs shown. ‘Model chance’ is the out-of-fold probability (gradient boosting on rivers, polders, "
               "pumps, terrain and the map) that an RT reports a flood within ~4 years. Results are shown by RT, never by house.")

    st.markdown("### Data and method")
    st.markdown("""
| Source | What it gives | Period |
|---|---|---|
| SINARJI (Dinas SDA DKI) via Jakarta Satu | River/rain flood depth for 5/25/50-year events, coastal flood with/without dike, subsidence, terrain | 2007, 2015, 2024–2025 grids |
| BPBD flood reports (Jakarta Satu) | 9,388 reports for 1,016 RTs, with depth and cause | Feb 2021 – Nov 2024 |
| Jakarta Satu building layer | 1.77 M footprints, use, land-value zone (Rp/m²) | current |
| Jakarta Satu water network | rivers, canals, 65 polders with pump capacity, 202 pump stations | current |
| Bank Indonesia SHPR | residential price index, Jabodebek-Banten | 2018 – Q3 2025 |
| OJK Statistik Perbankan Indonesia | credit and NPL by province and use | to June 2025 |

**Pipeline**: raw → bronze (as-is, SHA-256 manifest) → silver (typed, cleaned) → gold (hazard sampled at every house,
RT and kelurahan panels) with data tests. **Validation**: gradient boosting and logistic regression, 5-fold
cross-validation grouped by kecamatan. **Pricing**: OLS of log land value with kelurahan fixed effects, SE clustered by
kelurahan, 9 robustness specs and a within-kelurahan permutation placebo. **Stress test**: synthetic 200,000-loan KPR
book, JRC depth-damage curve, land stigma from the pricing model, PD logit in LTV calibrated to OJK.

**Limits**: BPBD reports cover under four years and depend on who reports; land value is an official zone value, not
a price; the loan book is simulated; subsidence scenarios are bathtub approximations; 1.6% of houses on the far south
and some coastal edges fall outside the hazard grids.
""")
