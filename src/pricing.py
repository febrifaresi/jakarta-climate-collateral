"""Is flood risk in Jakarta's land values?

Unit: RT (neighbourhood of ~50-150 households) with at least MIN_HOUSES residential
buildings on the mainland. Outcome: log of the footprint-weighted mean land-value zone
(Rp/m2). Every model compares RTs within the same kelurahan (kelurahan fixed effects) and
clusters standard errors by kelurahan.

Caveat stated with every result: the land value is a zone value from an official
valuation layer, not a transaction price. A discount here means the valuation reflects
flooding; it does not prove buyers pay less.

Writes reports/pricing_results.json.
"""
import json

import geopandas as gpd
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

from config import GOLD, REPORTS, SEED

MIN_HOUSES = 5
N_PERMUTATIONS = 500


def panel() -> pd.DataFrame:
    p = gpd.read_parquet(GOLD / "rt_panel.parquet")
    q = p[(p["n_res_buildings"] >= MIN_HOUSES) & p["is_mainland"] & ~p["is_rt_placeholder"]].copy()
    q = pd.DataFrame(q.drop(columns="geometry"))
    q["log_lv"] = np.log(q["land_value_rp_m2_wmean"])
    q["flooded"] = q["bpbd_flooded"].astype(int)
    q["log1p_flood_days"] = np.log1p(q["bpbd_flood_days"])
    q["flood_days_band"] = pd.cut(q["bpbd_flood_days"], [-1, 0, 1, 4, 1000], labels=["0", "1", "2-4", "5+"])
    q["deep_flooded"] = (q["bpbd_max_depth_cm"].astype(float).fillna(0) >= 70).astype(int)
    q["shallow_flooded"] = (q["flooded"].astype(bool) & ~q["deep_flooded"].astype(bool)).astype(int)
    q["log_density"] = np.log(q["n_res_buildings"] / q["area_ha"].clip(lower=0.05))
    if "dist_river_m_mean" in q:
        q["log_dist_river"] = np.log(q["dist_river_m_mean"].clip(lower=10))
    return q.dropna(subset=["log_lv", "share_fluvial_q25", "sink_cm_yr_mean", "share_coastal_nodike", "log_density"])


def fit(q: pd.DataFrame, formula: str, weights=None):
    # Drop regressors with no variation in this sample (e.g. coastal exposure in the south).
    for term in ["share_coastal_nodike", "share_in_polder"]:
        if f" {term}" in formula and q[term].std() == 0:
            formula = formula.replace(f" + {term}", "")
    if weights is None:
        m = smf.ols(formula, q)
    else:
        m = smf.wls(formula, q, weights=weights)
    return m.fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(q["kel_code"])[0]})


def tidy(m, spec: str, q: pd.DataFrame) -> list:
    out = []
    ci = m.conf_int()
    for t in m.params.index:
        if t.startswith(("C(kel_code", "Intercept")):
            continue
        out.append({"spec": spec, "term": t, "coef": float(m.params[t]), "pct": float(100 * np.expm1(m.params[t])),
                    "ci_low_pct": float(100 * np.expm1(ci.loc[t, 0])), "ci_high_pct": float(100 * np.expm1(ci.loc[t, 1])),
                    "p": float(m.pvalues[t]), "n_rt": int(m.nobs), "n_kelurahan": int(q["kel_code"].nunique())})
    return out


def run() -> dict:
    q = panel()
    water = " + log_dist_river + share_in_polder" if "log_dist_river" in q and "share_in_polder" in q else ""
    ctrl = " + log_density" + water
    specs = {
        "main": f"log_lv ~ flooded + share_fluvial_q25 + share_coastal_nodike + sink_cm_yr_mean{ctrl} + C(kel_code)",
        "observed_only": f"log_lv ~ flooded{ctrl} + C(kel_code)",
        "modelled_only": f"log_lv ~ share_fluvial_q25{ctrl} + C(kel_code)",
        "dose_flood_days": f"log_lv ~ C(flood_days_band) + share_fluvial_q25 + sink_cm_yr_mean{ctrl} + C(kel_code)",
        "depth": f"log_lv ~ shallow_flooded + deep_flooded + share_fluvial_q25 + sink_cm_yr_mean{ctrl} + C(kel_code)",
        "no_fixed_effects": "log_lv ~ flooded + share_fluvial_q25 + share_coastal_nodike + sink_cm_yr_mean" + ctrl,
    }
    rows = []
    for name, f in specs.items():
        rows += tidy(fit(q, f), name, q)
    main_f = specs["main"]
    rows += tidy(fit(q, main_f, weights=q["n_res_buildings"]), "weighted_by_houses", q)
    s = q[q["n_res_buildings"] >= 20]
    rows += tidy(fit(s, main_f), "rt_with_20plus_houses", s)
    s = q[q["kota"] != "Jakarta Utara"]
    rows += tidy(fit(s, main_f), "excluding_jakarta_utara", s)
    s = q[q["kota"].isin(["Jakarta Selatan", "Jakarta Timur"])]
    rows += tidy(fit(s, main_f), "south_and_east_only", s)
    res = pd.DataFrame(rows)

    # Placebo: shuffle the flooded label among RTs of the same kelurahan.
    rng = np.random.default_rng(SEED)
    base = res[(res.spec == "main") & (res.term == "flooded")]["coef"].iloc[0]
    y = q["log_lv"] - q.groupby("kel_code")["log_lv"].transform("mean")
    x0 = q["flooded"].to_numpy()
    groups = q["kel_code"].to_numpy()
    order = np.argsort(groups, kind="stable")
    bounds = np.flatnonzero(np.r_[True, groups[order][1:] != groups[order][:-1], True])
    perm = []
    for _ in range(N_PERMUTATIONS):
        xs = x0[order].copy()
        for a, b in zip(bounds[:-1], bounds[1:]):
            xs[a:b] = rng.permutation(xs[a:b])
        x = np.empty_like(xs)
        x[order] = xs
        xd = x - pd.Series(x).groupby(groups).transform("mean").to_numpy()
        perm.append(float((xd * y.to_numpy()).sum() / (xd ** 2).sum()))
    perm = np.array(perm)
    # Compare with the same simple within-kelurahan slope (no other controls) on the real labels.
    xd = x0 - pd.Series(x0).groupby(groups).transform("mean").to_numpy()
    real = float((xd * y.to_numpy()).sum() / (xd ** 2).sum())
    placebo = {"real_within_slope": real, "perm_mean": float(perm.mean()), "perm_sd": float(perm.std()),
               "perm_p_one_sided": float((perm <= real).mean()), "n": N_PERMUTATIONS}

    out = {"n_rt": int(len(q)), "n_kelurahan": int(q["kel_code"].nunique()), "controls": ctrl.strip(" +"),
           "main_flooded_coef": float(base), "results": res.to_dict("records"), "placebo": placebo,
           "caveat": "Land value is an official zone valuation, not a transaction price."}
    (REPORTS / "pricing_results.json").write_text(json.dumps(out, indent=1))
    print(res[["spec", "term", "pct", "ci_low_pct", "ci_high_pct", "p", "n_rt"]].round(4).to_string(index=False))
    print("placebo", {k: round(v, 4) if isinstance(v, float) else v for k, v in placebo.items()})
    return out


if __name__ == "__main__":
    run()
