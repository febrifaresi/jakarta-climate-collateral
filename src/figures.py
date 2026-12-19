"""Static figures (PNG) for the README, notebooks and deck. Run after stress_test."""
import json

import geopandas as gpd
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from config import CRS_METRIC, FIGURES, GOLD, REPORTS, SILVER

matplotlib.use("Agg")

# Palette, validated with the dataviz validator on the #F5F3EE surface (all checks pass).
SURFACE, INK, MUTED, GRID = "#F5F3EE", "#14232E", "#5F6B73", "#E1DDD3"
MODEL, OBS, POLDER, OCHRE = "#2E5FA3", "#C4502F", "#0F8A6E", "#B07A12"
NEUTRAL, LIGHT = "#B5B0A6", "#E9E5DC"
SEQ_MODEL = LinearSegmentedColormap.from_list("m", ["#EEF1F5", "#9DB3D6", MODEL, "#173A6B"])
SEQ_OBS = LinearSegmentedColormap.from_list("o", ["#F6EEEA", "#E3A58F", OBS, "#7A2A14"])

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK, "text.color": INK, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "font.size": 10.5, "axes.titlesize": 12.5, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.titlepad": 24, "legend.frameon": False, "figure.dpi": 150, "axes.axisbelow": True,
})


def _save(fig, name):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / name, bbox_inches="tight")
    plt.close(fig)
    print("figure ", name)


def _sub(ax, text):
    ax.text(0, 1.015, text, transform=ax.transAxes, color=MUTED, fontsize=9.5, va="bottom")


def _j(name):
    return json.loads((REPORTS / name).read_text())


def _base():
    kel = gpd.read_parquet(GOLD / "kelurahan_panel.parquet").to_crs(CRS_METRIC)
    kel = kel[kel["kota"] != "Kepulauan Seribu"]
    rivers = gpd.read_parquet(SILVER / "water_lines.parquet")
    rivers = rivers[rivers["kind"] == "river"]
    return kel, rivers


def fig_two_maps():
    kel, rivers = _base()
    fig, axes = plt.subplots(1, 2, figsize=(12, 6.6))
    for ax, col, cmap, title, sub in [
        (axes[0], "share_fluvial_q25", SEQ_MODEL, "What the hazard map says",
         "Share of houses under ≥10 cm in a 25-year flood, SINARJI 2025"),
        (axes[1], "share_rt_flooded", SEQ_OBS, "Where floods were reported",
         "Share of RTs with a BPBD flood report, Feb 2021 – Nov 2024"),
    ]:
        vmax = 1.0 if col == "share_fluvial_q25" else 0.5
        kel.plot(column=col, cmap=cmap, vmin=0, vmax=vmax, ax=ax, edgecolor=SURFACE, linewidth=0.3,
                 missing_kwds={"color": LIGHT})
        rivers.plot(ax=ax, color=INK, linewidth=0.45, alpha=0.55)
        ax.set_axis_off()
        ax.set_title(title, pad=26)
        ax.text(0, 1.012, sub, transform=ax.transAxes, color=MUTED, fontsize=9, va="bottom")
        sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, vmax))
        cb = fig.colorbar(sm, ax=ax, orientation="horizontal", fraction=0.035, pad=0.02, shrink=0.6)
        cb.outline.set_visible(False)
        cb.ax.tick_params(labelsize=8.5, colors=MUTED)
        cb.set_ticks(np.linspace(0, vmax, 3))
        cb.set_ticklabels([f"{t:.0%}" if col == "share_fluvial_q25" or t < vmax else f"≥{t:.0%}" for t in np.linspace(0, vmax, 3)])
    axes[1].text(0.99, 0.02, "dark lines: rivers", transform=axes[1].transAxes, ha="right", color=MUTED, fontsize=8.5)
    _save(fig, "fig01_two_maps.png")


def fig_polder_cross():
    o = _j("observed_model.json")
    c = pd.DataFrame(o["polder_x_map"])
    order = [("outside", "map: exposed"), ("outside", "map: not exposed"),
             ("inside a pumped polder", "map: exposed"), ("inside a pumped polder", "map: not exposed")]
    c = c.set_index(["polder_band", "map_band"]).loc[order].reset_index()
    labels = ["Map: exposed\noutside polders", "Map: not exposed\noutside polders",
              "Map: exposed\ninside pumped polders", "Map: not exposed\ninside pumped polders"]
    colors = [OBS, NEUTRAL, POLDER, NEUTRAL]
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    y = np.arange(len(c))[::-1]
    ax.barh(y, c["flooded_rate"] * 100, color=colors, height=0.6)
    for yi, (r, n) in zip(y, zip(c["flooded_rate"], c["rts"])):
        ax.text(r * 100 + 0.6, yi, f"{r:.1%}  ({n:,} RTs)", va="center", fontsize=9.5)
    ax.set_yticks(y, labels)
    ax.set_xlim(0, max(c["flooded_rate"]) * 100 * 1.35)
    ax.set_xlabel("RTs with at least one BPBD flood report, 2021–2024 (%)")
    ax.grid(axis="y", visible=False)
    ax.set_title("The map is right about water, and blind to pumps")
    _sub(ax, "Where the map says ‘exposed’, a flood was reported in 36% of RTs outside polders and in 4% inside them")
    _save(fig, "fig02_polder_vs_map.png")


def fig_river_distance():
    o = _j("observed_model.json")
    r = pd.DataFrame(o["by_river_distance"])
    r = r[r["river_band"] != ">2 km"]
    fig, ax = plt.subplots(figsize=(9, 4))
    x = np.arange(len(r))
    ax.bar(x, r["flooded_rate"] * 100, color=OBS, width=0.6)
    for xi, (v, n) in zip(x, zip(r["flooded_rate"], r["rts"])):
        ax.text(xi, v * 100 + 0.25, f"{v:.1%}", ha="center", fontsize=9.5)
        ax.text(xi, -0.9, f"{n:,} RTs", ha="center", fontsize=8.5, color=MUTED)
    ax.set_xticks(x, r["river_band"])
    ax.set_ylim(-1.4, r["flooded_rate"].max() * 100 * 1.2)
    ax.set_ylabel("RTs with a flood report (%)")
    ax.grid(axis="x", visible=False)
    ax.set_title("Reported floods hug the rivers")
    _sub(ax, "Average distance from an RT's houses to the nearest river (kali), mainland RTs with ≥5 houses")
    _save(fig, "fig03_river_distance.png")


def fig_model_auc():
    o = pd.DataFrame(_j("observed_model.json")["results"])
    o = o[o["model"] == "boosting"].set_index("features").loc[["map", "terrain", "water", "all"]]
    names = ["Official hazard map (SINARJI)", "Terrain and subsidence", "Rivers, polders and pumps", "All together"]
    fig, ax = plt.subplots(figsize=(9, 3.8))
    y = np.arange(len(o))[::-1]
    cols = [MODEL, NEUTRAL, POLDER, INK]
    # Dots on a line from 0.5 (a coin flip), since AUC has no meaningful zero.
    for yi, v, c in zip(y, o["auc"], cols):
        ax.plot([0.5, v], [yi, yi], color=c, lw=3, solid_capstyle="round")
        ax.plot(v, yi, "o", color=c, ms=10, mec=SURFACE, mew=1.5)
        ax.text(v + 0.012, yi, f"{v:.2f}", va="center", fontsize=10)
    ax.axvline(0.5, color=MUTED, lw=0.8, ls="--")
    ax.text(0.503, -0.75, "0.5 = coin flip", color=MUTED, fontsize=8.5)
    ax.set_yticks(y, names)
    ax.set_ylim(-0.9, len(o) - 0.5)
    ax.set_xlim(0.48, 0.95)
    ax.set_xlabel("AUC, predicting which RTs reported a flood (5-fold, grouped by kecamatan)")
    ax.grid(axis="y", visible=False)
    ax.set_title("Simple geography predicts reported floods; the hazard map barely does")
    _sub(ax, "Gradient boosting on 28,086 RTs; each test fold holds whole kecamatan never seen in training")
    _save(fig, "fig04_model_auc.png")


def fig_exposure():
    e = pd.DataFrame(_j("exposure.json")["exposure"]).set_index("measure")
    rows = [("exp_fluvial_q25_2007", "25-year flood, 2007 map", NEUTRAL),
            ("exp_fluvial_q5", "5-year flood, 2025 map", MODEL), ("exp_fluvial_q25", "25-year flood, 2025 map", MODEL),
            ("exp_fluvial_q50", "50-year flood, 2025 map", MODEL), ("below_high_tide", "Ground below high tide", OCHRE),
            ("exp_coastal_nodike", "Coastal flood if the dike fails", OCHRE),
            ("exp_coastal_dike", "Coastal flood, dike holds", OCHRE)]
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    y = np.arange(len(rows))[::-1]
    vals = [e.loc[k, "share_buildings"] * 100 for k, _, _ in rows]
    ax.barh(y, vals, color=[c for _, _, c in rows], height=0.6)
    for yi, (k, _, _) in zip(y, rows):
        ax.text(e.loc[k, "share_buildings"] * 100 + 0.3, yi,
                f"{e.loc[k, 'share_buildings']:.1%}  ·  {e.loc[k, 'buildings']:,} houses", va="center", fontsize=9)
    ax.set_yticks(y, [lab for _, lab, _ in rows])
    ax.set_xlim(0, 32)
    ax.set_xlabel("Share of Jakarta's 1.45 M houses (%)")
    ax.grid(axis="y", visible=False)
    ax.set_title("On the 2025 map, one house in five sits in a 25-year flood")
    _sub(ax, "Modelled depth ≥ 10 cm at the house. The 2007 map flagged fewer than half as many")
    _save(fig, "fig05_exposure.png")


def fig_pricing():
    p = pd.DataFrame(_j("pricing_results.json")["results"])
    specs = [("main", "Main (kelurahan FE, controls)"), ("observed_only", "This measure alone"),
             ("weighted_by_houses", "Weighted by houses"), ("rt_with_20plus_houses", "RTs with 20+ houses"),
             ("excluding_jakarta_utara", "Excluding Jakarta Utara"), ("south_and_east_only", "South and East only"),
             ("no_fixed_effects", "No kelurahan FE")]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for ax, term, color, title in [(axes[0], "flooded", OBS, "RT had a reported flood"),
                                   (axes[1], "share_fluvial_q25", MODEL, "All houses mapped in a 25-year flood")]:
        y = np.arange(len(specs))[::-1]
        for yi, (s, _) in zip(y, specs):
            r = p[(p.spec == s) & (p.term == (term if not (s == "observed_only" and term != "flooded") else "x"))]
            if s == "observed_only" and term != "flooded":
                r = p[(p.spec == "modelled_only") & (p.term == term)]
            if r.empty:
                continue
            r = r.iloc[0]
            c = color if r["p"] < 0.05 else NEUTRAL
            ax.plot([r["ci_low_pct"], r["ci_high_pct"]], [yi, yi], color=c, lw=2.2)
            ax.plot(r["pct"], yi, "o", color=c, ms=7, mec=SURFACE, mew=1.5)
            ax.text(14, yi, f"{r['pct']:+.1f}%", va="center", ha="right", fontsize=9.5, color=INK)
        ax.axvline(0, color=MUTED, lw=0.8)
        ax.set_title(title, fontsize=11.5, pad=10)
        ax.grid(axis="y", visible=False)
        ax.set_xlim(-30, 15)
        ax.set_xlabel("Difference in land value (%)")
    axes[0].set_yticks(np.arange(len(specs))[::-1], [lab for _, lab in specs])
    fig.suptitle("Land values carry the floods people saw, not the ones the map predicts", x=0.06, ha="left",
                 fontweight="bold", fontsize=12.5, y=1.08)
    fig.text(0.06, 1.015, "Within-kelurahan comparison of RTs, 95% CI; grey = not significant at 5%. Land value is an "
             "official zone value, not a sale price", color=MUTED, fontsize=9.5)
    _save(fig, "fig06_pricing.png")


def fig_stress():
    s = pd.DataFrame(_j("stress_results.json")["scenarios"]).set_index("scenario")
    rows = [("observed_worst", "Observed: repeat of worst reported flood", OBS),
            ("modelled_q25_outside_polders", "Map, 25-year, outside polders only", POLDER),
            ("modelled_q5", "Map: 5-year flood", MODEL), ("modelled_q25", "Map: 25-year flood", MODEL),
            ("modelled_q50", "Map: 50-year flood", MODEL), ("dike_failure", "Map: 25-year + coastal dike fails", MODEL),
            ("subsidence_2035_dike_holds", "Subsidence to 2035, dike holds", OCHRE),
            ("subsidence_2050_dike_holds", "Subsidence to 2050, dike holds", OCHRE),
            ("subsidence_2050_dike_fails", "Subsidence to 2050, dike fails", OCHRE)]
    fig, ax = plt.subplots(figsize=(10, 5))
    y = np.arange(len(rows))[::-1]
    vals = [s.loc[k, "el_uplift_pct"] * 100 for k, _, _ in rows]
    ax.barh(y, vals, color=[c for _, _, c in rows], height=0.62)
    for yi, (k, _, _) in zip(y, rows):
        ax.text(s.loc[k, "el_uplift_pct"] * 100 + 1.2, yi,
                f"+{s.loc[k, 'el_uplift_pct']:.0%}  ·  {s.loc[k, 'share_loans_flooded']:.1%} of loans flooded",
                va="center", fontsize=9)
    ax.set_yticks(y, [lab for _, lab, _ in rows])
    ax.set_xlim(0, max(vals) * 1.45)
    ax.set_xlabel("Increase in expected credit loss vs. no flood (%)")
    ax.grid(axis="y", visible=False)
    ax.set_title("Which map you stress with decides the answer")
    _sub(ax, "Synthetic book: 200,000 KPR loans on real houses; EL = PD × LGD × EAD after collateral damage and land stigma")
    _save(fig, "fig07_stress_scenarios.png")


def fig_overlap():
    o = _j("stress_results.json")["overlap_q25_vs_observed"]
    parts = [("Map only (25-year)", o["modelled_only"], MODEL), ("Both", o["both"], INK),
             ("Reports only", o["observed_only"], OBS)]
    fig, ax = plt.subplots(figsize=(10, 3.2))
    left = 0
    tot = sum(v for _, v, _ in parts)
    for i, (lab, v, c) in enumerate(parts):
        ax.barh(0, v, left=left, color=c, height=0.5, edgecolor=SURFACE, linewidth=2)
        below = lab == "Both"
        ax.text(left + v / 2 if not lab.startswith("Reports") else left + v, -0.42 if below else 0.42,
                f"{lab}\n{v:,} loans ({v / tot:.0%})", ha="center" if not lab.startswith("Reports") else "right",
                va="top" if below else "bottom", fontsize=9.5, color=INK)
        left += v
    ax.set_xlim(0, tot)
    ax.set_ylim(-1.1, 1.2)
    ax.set_axis_off()
    ax.set_title("Two views, almost no common ground")
    ax.text(0, 1.0, f"Loans flagged as flood-exposed by either view. Overlap (Jaccard) = {o['jaccard']:.0%}",
            transform=ax.transAxes, color=MUTED, fontsize=9.5)
    _save(fig, "fig08_overlap.png")


def fig_aal_kota():
    k = pd.DataFrame(_j("stress_results.json")["by_kota"]).set_index("kota")
    k = k.loc[["Jakarta Utara", "Jakarta Barat", "Jakarta Pusat", "Jakarta Timur", "Jakarta Selatan"]]
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    y = np.arange(len(k))[::-1]
    for col, color, lab, dy in [("aal_modelled_rp_bn", MODEL, "Hazard map", 0.22),
                                ("aal_calibrated_rp_bn", POLDER, "Calibrated to reports", 0.0),
                                ("aal_observed_rp_bn", OBS, "Reports 2021–24", -0.22)]:
        ax.barh(y + dy, k[col], height=0.2, color=color, label=lab)
    ax.set_yticks(y, k.index)
    ax.set_xlabel("Average annual damage to houses in the book (Rp billion)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", fontsize=9)
    ax.set_title("The map puts the risk north and west; reports put it south and east")
    _sub(ax, "Structure damage only (JRC depth-damage curve); 200,000 synthetic loans")
    _save(fig, "fig09_aal_by_kota.png")


def fig_subsidence():
    kel, rivers = _base()
    h = pd.read_parquet(GOLD / "building_hazard.parquet", columns=["kel_code", "is_residential", "sink_cm_yr"])
    s = h[h.is_residential].groupby("kel_code")["sink_cm_yr"].mean().rename("sink")
    kel = kel.merge(s, left_on="kel_code", right_index=True, how="left")
    cmap = LinearSegmentedColormap.from_list("s", ["#FBF5E6", "#E0BE73", OCHRE, "#5E3F06"])
    fig, ax = plt.subplots(figsize=(7.5, 6.6))
    kel.plot(column="sink", cmap=cmap, vmin=0, vmax=8, ax=ax, edgecolor=SURFACE, linewidth=0.3,
             missing_kwds={"color": LIGHT})
    ax.set_axis_off()
    ax.set_title("The ground is sinking fastest where the sea is closest", pad=26)
    ax.text(0, 1.012, "Mean subsidence rate under houses, cm per year (SINARJI)", transform=ax.transAxes,
            color=MUTED, fontsize=9, va="bottom")
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, 8))
    cb = fig.colorbar(sm, ax=ax, orientation="horizontal", fraction=0.035, pad=0.02, shrink=0.6)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=8.5, colors=MUTED)
    cb.set_label("cm per year", color=MUTED, fontsize=8.5)
    _save(fig, "fig10_subsidence.png")


def build():
    for f in [fig_two_maps, fig_polder_cross, fig_river_distance, fig_model_auc, fig_exposure, fig_pricing, fig_stress,
              fig_overlap, fig_aal_kota, fig_subsidence]:
        f()


if __name__ == "__main__":
    build()
