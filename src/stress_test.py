"""Stress the synthetic KPR book under two views of flood risk.

Modelled view   SINARJI grids: river/rain floods with 5/25/50-year return periods (2025),
                coastal (rob) floods with the dike and if it fails, and subsidence pushed
                forward to 2035 and 2050.
Observed view   BPBD reports 2021-2024: a repeat of the deepest flood each RT reported.

For each scenario, every loan gets a flood depth at its house. The house loses
  - structure: depth-damage fraction (JRC, Asia residential) x replacement cost, and
  - land: a stigma discount (from the land-value regression) where the scenario floods it.
PD is re-evaluated at the stressed LTV, times a multiplier for households flooded >= 0.5 m.
LGD is re-evaluated at the stressed value. Expected loss = PD x LGD x EAD.

Also: average annual physical damage to the houses under each view.
  Modelled: integrate damage over the 5/25/50-year exceedance probabilities.
  Observed: each RT's reported flood events per year (reports <= 2 days apart are one event)
            x damage at its median reported depth.
  Calibrated: the observed-flood model's probability for each RT, as an annual rate, x damage
            at the citywide median reported depth.

Outputs: reports/stress_results.json, data/gold/stress_loans.parquet,
         data/gold/stress_kelurahan.parquet.
"""
import json

import numpy as np
import pandas as pd

from config import (DEPTH_DAMAGE_FRAC, DEPTH_DAMAGE_M, DEPTH_EXPOSED_M, GOLD, LAND_STIGMA, PD_FLOOD_MULT, REPORTS,
                    SUBSIDENCE_YEARS)
from loan_book import lgd_from, pd_from

BPBD_YEARS = (pd.Timestamp("2024-11-20") - pd.Timestamp("2021-02-20")).days / 365.25


def damage_frac(depth):
    d = np.nan_to_num(np.asarray(depth, dtype=float), nan=0.0)
    return np.interp(np.clip(d, 0, None), DEPTH_DAMAGE_M, DEPTH_DAMAGE_FRAC)


def load() -> pd.DataFrame:
    b = pd.read_parquet(GOLD / "loan_book.parquet")
    cols = ["building_id", "fluvial_q5_2025", "fluvial_q25_2025", "fluvial_q50_2025", "coastal_dike_2025",
            "coastal_nodike_2025", "height_hightide_2025", "subs_rate_2024", "in_polder", "dist_river_m"]
    h = pd.read_parquet(GOLD / "building_hazard.parquet", columns=cols)
    rt = pd.read_parquet(GOLD / "rt_panel.parquet", columns=["rt_code", "bpbd_flood_days", "bpbd_flood_events", "bpbd_max_depth_cm",
                                                             "bpbd_median_depth_cm"])
    pr = pd.read_parquet(GOLD / "rt_flood_probability.parquet", columns=["rt_code", "p_observed_oof"])
    b = b.merge(h, on="building_id", how="left").merge(rt, on="rt_code", how="left").merge(pr, on="rt_code", how="left")
    for c in cols[1:]:
        b[c] = b[c].astype(float)
    b["in_polder"] = b["in_polder"].fillna(0).astype(bool)
    b["bpbd_flood_days"] = b["bpbd_flood_days"].fillna(0)
    b["bpbd_flood_events"] = b["bpbd_flood_events"].fillna(0)
    return b


def scenario_depths(b: pd.DataFrame) -> dict:
    fz = lambda c: b[c].fillna(0).to_numpy()  # noqa: E731
    sink = -b["subs_rate_2024"].fillna(0).to_numpy()  # metres per year, positive = sinking
    height = b["height_hightide_2025"].to_numpy()
    obs_reported = b["bpbd_flood_days"].to_numpy() > 0
    # RTs that reported a flood without a usable depth get the citywide median reported depth.
    obs_max = (b["bpbd_max_depth_cm"].fillna(b["bpbd_max_depth_cm"].median()) / 100).to_numpy()
    d = {
        "modelled_q5": np.maximum(fz("fluvial_q5_2025"), fz("coastal_dike_2025")),
        "modelled_q25": np.maximum(fz("fluvial_q25_2025"), fz("coastal_dike_2025")),
        "modelled_q50": np.maximum(fz("fluvial_q50_2025"), fz("coastal_dike_2025")),
        "modelled_q25_outside_polders": np.where(b["in_polder"].to_numpy(), fz("coastal_dike_2025"),
                                                 np.maximum(fz("fluvial_q25_2025"), fz("coastal_dike_2025"))),
        "dike_failure": np.maximum(fz("fluvial_q25_2025"), fz("coastal_nodike_2025")),
        "observed_worst": np.where(obs_reported, obs_max, 0.0),
    }
    # Subsidence: the ground drops by rate x years. Where the 25-year flood already reaches
    # the house, the water stands deeper by the same amount; where the ground falls below
    # high tide and the dike fails, the house sits under the difference. A bathtub
    # approximation: it ignores changes in drainage, pumping and river flow.
    for label, yrs in SUBSIDENCE_YEARS.items():
        drop = sink * yrs
        fluv = np.where(fz("fluvial_q25_2025") >= DEPTH_EXPOSED_M, fz("fluvial_q25_2025") + drop, 0.0)
        tide = np.clip(-(np.nan_to_num(height, nan=99) - drop), 0, None)
        d[f"subsidence_{label}_dike_holds"] = np.maximum(fluv, fz("coastal_dike_2025"))
        d[f"subsidence_{label}_dike_fails"] = np.maximum(fluv, np.maximum(tide, fz("coastal_nodike_2025")))
    return d


def land_stigma() -> float:
    """Flood discount on land value: the main within-kelurahan estimate from pricing.py if it
    has been run, otherwise the value in config."""
    f = REPORTS / "pricing_results.json"
    if f.exists():
        r = json.loads(f.read_text())
        x = [v for v in r["results"] if v["spec"] == "main" and v["term"] == "flooded"]
        if x:
            return -x[0]["pct"] / 100
    return LAND_STIGMA


STIGMA = land_stigma()


def stress(b: pd.DataFrame, depth: np.ndarray, alpha: float) -> pd.DataFrame:
    flooded = depth >= DEPTH_EXPOSED_M
    dmg = damage_frac(depth) * b["building_part_rp"].to_numpy()
    stig = np.where(flooded, STIGMA * b["land_part_rp"].to_numpy(), 0.0)
    v = b["value_rp"].to_numpy() - dmg - stig
    ead = b["ead_rp"].to_numpy()
    ltv = ead / np.maximum(v, 1)
    pdv = np.minimum(pd_from(alpha, ltv) * np.where(depth >= 0.5, PD_FLOOD_MULT, 1.0), 1.0)
    lgd = lgd_from(v, ead)
    return pd.DataFrame({"depth_m": depth, "flooded": flooded, "collateral_loss_rp": dmg + stig, "value_s_rp": v,
                         "ltv_s": ltv, "pd_s": pdv, "lgd_s": lgd, "el_s_rp": pdv * lgd * ead})


def run() -> dict:
    b = load()
    lb = json.loads((REPORTS / "loan_book.json").read_text())
    alpha = lb["pd_alpha"]
    depths = scenario_depths(b)
    ead_tot = b["ead_rp"].sum()
    el0 = b["el_base_rp"].sum()
    rows, per_loan = [], {"loan_id": b["loan_id"]}
    for name, d in depths.items():
        s = stress(b, d, alpha)
        rows.append({
            "scenario": name, "loans_flooded": int(s["flooded"].sum()), "share_loans_flooded": float(s["flooded"].mean()),
            "ead_flooded_rp_tn": float(b.loc[s["flooded"], "ead_rp"].sum() / 1e12),
            "collateral_loss_rp_tn": float(s["collateral_loss_rp"].sum() / 1e12),
            "loans_ltv_over_100": int((s["ltv_s"] > 1).sum()),
            "el_rp_bn": float(s["el_s_rp"].sum() / 1e9), "el_uplift_rp_bn": float((s["el_s_rp"].sum() - el0) / 1e9),
            "el_uplift_pct": float(s["el_s_rp"].sum() / el0 - 1), "el_rate_bp": float(1e4 * s["el_s_rp"].sum() / ead_tot),
        })
        per_loan[f"depth_{name}"] = s["depth_m"].astype("float32")
        per_loan[f"el_{name}"] = s["el_s_rp"].astype("float32")
    res = pd.DataFrame(rows)
    base = {"scenario": "baseline", "loans_flooded": 0, "share_loans_flooded": 0.0, "ead_flooded_rp_tn": 0.0,
            "collateral_loss_rp_tn": 0.0, "loans_ltv_over_100": int((b["ltv_now"] > 1).sum()),
            "el_rp_bn": float(el0 / 1e9), "el_uplift_rp_bn": 0.0, "el_uplift_pct": 0.0, "el_rate_bp": float(1e4 * el0 / ead_tot)}
    res = pd.concat([pd.DataFrame([base]), res], ignore_index=True)

    # Which loans each view flags (25-year modelled vs observed worst)
    m = depths["modelled_q25"] >= DEPTH_EXPOSED_M
    o = depths["observed_worst"] >= DEPTH_EXPOSED_M
    overlap = {"both": int((m & o).sum()), "modelled_only": int((m & ~o).sum()), "observed_only": int((~m & o).sum()),
               "neither": int((~m & ~o).sum())}
    overlap["jaccard"] = overlap["both"] / max(1, overlap["both"] + overlap["modelled_only"] + overlap["observed_only"])

    # Average annual physical damage to the houses (structure only), Rp. The land stigma is a
    # one-off change in value, not a cost that recurs with each flood, so it is left out here.
    def loss(d):
        return damage_frac(d) * b["building_part_rp"].to_numpy()
    l5, l25, l50 = loss(depths["modelled_q5"]), loss(depths["modelled_q25"]), loss(depths["modelled_q50"])
    p5, p25, p50 = 1 / 5, 1 / 25, 1 / 50
    aal_mod = (p5 - p25) * (l5 + l25) / 2 + (p25 - p50) * (l25 + l50) / 2 + p50 * l50
    freq = np.minimum(b["bpbd_flood_events"].to_numpy() / BPBD_YEARS, 1.0)
    med = (b["bpbd_median_depth_cm"].fillna(b["bpbd_median_depth_cm"].median()) / 100).to_numpy()
    aal_obs = freq * loss(np.where(freq > 0, med, 0.0))
    # Calibrated view: expected events per year = P(an RT reports a flood in the 3.75-year window,
    # out-of-fold model probability) x mean number of events in RTs that did report one, / 3.75.
    # Damage at the citywide median reported depth. It smooths the observed record over RTs that
    # look alike (same river distance, polder, terrain) but happened to stay dry in 2021-2024.
    rtp = pd.read_parquet(GOLD / "rt_panel.parquet", columns=["bpbd_flooded", "bpbd_flood_events", "bpbd_median_depth_cm"])
    ev_given = float(rtp.loc[rtp["bpbd_flooded"], "bpbd_flood_events"].mean())
    med_city = float(rtp["bpbd_median_depth_cm"].median()) / 100
    p = b["p_observed_oof"].fillna(b["p_observed_oof"].median()).clip(0, 1).to_numpy()
    lam = np.minimum(p * ev_given / BPBD_YEARS, 1.0)
    aal_cal = lam * loss(np.full(len(b), med_city))
    b["aal_modelled_rp"], b["aal_observed_rp"], b["aal_calibrated_rp"] = aal_mod, aal_obs, aal_cal

    by_kota = b.assign(m25=m, obs=o, el_m25=per_loan["el_modelled_q25"], el_obs=per_loan["el_observed_worst"]).groupby("kota").agg(
        loans=("loan_id", "size"), ead_rp_tn=("ead_rp", lambda s: s.sum() / 1e12), share_modelled_q25=("m25", "mean"),
        share_observed=("obs", "mean"), aal_modelled_rp_bn=("aal_modelled_rp", lambda s: s.sum() / 1e9),
        aal_observed_rp_bn=("aal_observed_rp", lambda s: s.sum() / 1e9),
        aal_calibrated_rp_bn=("aal_calibrated_rp", lambda s: s.sum() / 1e9),
        el_base_rp_bn=("el_base_rp", lambda s: s.sum() / 1e9), el_m25_rp_bn=("el_m25", lambda s: s.sum() / 1e9),
        el_obs_rp_bn=("el_obs", lambda s: s.sum() / 1e9)).reset_index()

    kel = b.assign(m25=m, obs=o, el_m25=per_loan["el_modelled_q25"], el_obs=per_loan["el_observed_worst"],
                   el_s50=per_loan["el_subsidence_2050_dike_fails"]).groupby(["kel_code", "kelurahan", "kota"]).agg(
        loans=("loan_id", "size"), ead_rp=("ead_rp", "sum"), share_modelled_q25=("m25", "mean"), share_observed=("obs", "mean"),
        aal_modelled_rp=("aal_modelled_rp", "sum"), aal_observed_rp=("aal_observed_rp", "sum"),
        aal_calibrated_rp=("aal_calibrated_rp", "sum"), el_base_rp=("el_base_rp", "sum"), el_m25_rp=("el_m25", "sum"), el_obs_rp=("el_obs", "sum"),
        el_s2050_rp=("el_s50", "sum")).reset_index()
    for c in ["el_m25", "el_obs", "el_s2050"]:
        kel[f"{c}_uplift_rp"] = kel[f"{c}_rp"] - kel["el_base_rp"]
    kel.to_parquet(GOLD / "stress_kelurahan.parquet", index=False)
    pd.DataFrame(per_loan).to_parquet(GOLD / "stress_loans.parquet", index=False)

    out = {
        "scenarios": res.to_dict("records"), "overlap_q25_vs_observed": overlap,
        "land_stigma": STIGMA,
        "aal": {"modelled_rp_bn": float(aal_mod.sum() / 1e9), "observed_rp_bn": float(aal_obs.sum() / 1e9),
                "calibrated_rp_bn": float(aal_cal.sum() / 1e9), "events_given_flooded": ev_given,
                "median_reported_depth_m": med_city,
                "calibrated_bp_of_value": float(1e4 * aal_cal.sum() / b["value_rp"].sum()),
                "corr_kelurahan_modelled_calibrated": float(kel[["aal_modelled_rp", "aal_calibrated_rp"]].corr(method="spearman").iloc[0, 1]),
                "corr_kelurahan_observed_calibrated": float(kel[["aal_observed_rp", "aal_calibrated_rp"]].corr(method="spearman").iloc[0, 1]),
                "modelled_bp_of_value": float(1e4 * aal_mod.sum() / b["value_rp"].sum()),
                "observed_bp_of_value": float(1e4 * aal_obs.sum() / b["value_rp"].sum()),
                "corr_kelurahan": float(kel[["aal_modelled_rp", "aal_observed_rp"]].corr(method="spearman").iloc[0, 1]),
                "bpbd_years": BPBD_YEARS},
        "by_kota": by_kota.to_dict("records"),
    }
    (REPORTS / "stress_results.json").write_text(json.dumps(out, indent=1))
    show = res.copy()
    print(show[["scenario", "share_loans_flooded", "collateral_loss_rp_tn", "loans_ltv_over_100", "el_rp_bn",
                "el_uplift_pct", "el_rate_bp"]].round(4).to_string(index=False))
    print("overlap", overlap)
    print("AAL", {k: round(v, 3) if isinstance(v, float) else v for k, v in out["aal"].items()})
    print(by_kota.round(3).to_string(index=False))
    return out


if __name__ == "__main__":
    run()
