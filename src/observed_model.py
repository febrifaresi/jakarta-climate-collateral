"""Where do reported floods happen? Compare the official hazard map with simple geography.

Target: an RT had at least one BPBD flood report in Feb 2021 - Nov 2024.
Feature sets
  map          SINARJI shares exposed (5/25/50-year, 2007 and 2025), mean depth, coastal
  terrain      height above sea level and high tide, subsidence rate
  water        distance to the nearest river and main canal, share of houses inside a
               pumped polder, distance to the nearest pump station
  all          everything above plus housing density
Models: logistic regression (standardised features) and gradient boosting.
Validation: grouped 5-fold cross-validation by kecamatan, so no district is in both the
training and the test fold (neighbouring RTs share floods; random folds would flatter).

Outputs: reports/observed_model.json, data/gold/rt_flood_probability.parquet
(out-of-fold probability for every RT: the 'observed-risk' map).
"""
import json

import geopandas as gpd
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from config import GOLD, REPORTS, SEED

SETS = {
    "map": ["share_fluvial_q5", "share_fluvial_q25", "share_fluvial_q50", "share_fluvial_q25_2007",
            "fluvial_q25_depth_mean", "share_coastal_nodike"],
    "terrain": ["height_msl_mean", "height_hightide_mean", "sink_cm_yr_mean"],
    "water": ["log_dist_river", "log_dist_canal", "share_in_polder", "share_in_polder_adequate",
              "polder_pump_m3s_km2", "log_dist_pump"],
}
SETS["all"] = SETS["map"] + SETS["terrain"] + SETS["water"] + ["log_density"]


def data() -> pd.DataFrame:
    p = gpd.read_parquet(GOLD / "rt_panel.parquet")
    q = pd.DataFrame(p[(p["n_res_buildings"] >= 5) & p["is_mainland"] & ~p["is_rt_placeholder"]].drop(columns="geometry"))
    q["log_dist_river"] = np.log(q["dist_river_m_mean"].clip(lower=10))
    q["log_dist_canal"] = np.log(q["dist_canal_m_mean"].clip(lower=10))
    q["log_dist_pump"] = np.log(q["dist_pump_m_mean"].clip(lower=10))
    q["log_density"] = np.log(q["n_res_buildings"] / q["area_ha"].clip(lower=0.05))
    feats = sorted(set(sum(SETS.values(), [])))
    for c in feats:
        q[c] = q[c].astype(float).fillna(q[c].astype(float).median())
    q["y"] = q["bpbd_flooded"].astype(int)
    return q.reset_index(drop=True)


def cv_predict(q, feats, model):
    oof = np.zeros(len(q))
    for tr, te in GroupKFold(n_splits=5).split(q, q["y"], q["kec_code"]):
        m = model()
        m.fit(q.loc[tr, feats], q.loc[tr, "y"])
        oof[te] = m.predict_proba(q.loc[te, feats])[:, 1]
    return oof


MODELS = {
    "logit": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=1.0)),
    "boosting": lambda: HistGradientBoostingClassifier(max_depth=4, learning_rate=0.05, max_iter=300,
                                                       l2_regularization=1.0, random_state=SEED),
}


def run() -> dict:
    q = data()
    rows, best = [], None
    for set_name, feats in SETS.items():
        for mname, mk in MODELS.items():
            oof = cv_predict(q, feats, mk)
            auc, ap = roc_auc_score(q["y"], oof), average_precision_score(q["y"], oof)
            top = oof >= np.quantile(oof, 0.9)
            rows.append({"features": set_name, "model": mname, "auc": float(auc), "avg_precision": float(ap),
                         "captured_by_top_decile": float(q.loc[top, "y"].sum() / q["y"].sum()),
                         "base_rate": float(q["y"].mean())})
            if set_name == "all" and mname == "boosting":
                best = oof
    res = pd.DataFrame(rows)

    # Readable patterns: flooded rate by distance to river and by polder membership
    q["river_band"] = pd.cut(q["dist_river_m_mean"], [0, 100, 250, 500, 1000, 2000, 1e6],
                             labels=["<100 m", "100-250 m", "250-500 m", "0.5-1 km", "1-2 km", ">2 km"])
    by_river = q.groupby("river_band", observed=True).agg(rts=("y", "size"), flooded_rate=("y", "mean")).reset_index()
    q["polder_band"] = np.where(q["share_in_polder"] >= 0.5, "inside a pumped polder", "outside")
    q["map_band"] = np.where(q["share_fluvial_q25"] >= 0.5, "map: exposed", "map: not exposed")
    cross = q.groupby(["polder_band", "map_band"]).agg(rts=("y", "size"), flooded_rate=("y", "mean")).reset_index()

    logit = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(q[SETS["all"]], q["y"])
    coefs = pd.Series(logit[-1].coef_[0], index=SETS["all"]).sort_values()

    q["p_observed_oof"] = best
    q[["rt_code", "kel_code", "kec_code", "kota", "y", "p_observed_oof"]].to_parquet(GOLD / "rt_flood_probability.parquet",
                                                                                     index=False)
    out = {"n_rt": int(len(q)), "flooded": int(q["y"].sum()), "cv": "GroupKFold(5) by kecamatan",
           "results": res.to_dict("records"), "by_river_distance": by_river.to_dict("records"),
           "polder_x_map": cross.to_dict("records"),
           "logit_standardised_coefs": {k: float(v) for k, v in coefs.items()}}
    (REPORTS / "observed_model.json").write_text(json.dumps(out, indent=1, default=str))
    print(res.round(3).to_string(index=False))
    print(by_river.round(3).to_string(index=False))
    print(cross.round(3).to_string(index=False))
    print(coefs.round(3).to_string())
    return out


if __name__ == "__main__":
    run()
