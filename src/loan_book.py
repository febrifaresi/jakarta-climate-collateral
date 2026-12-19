"""A synthetic KPR (mortgage) book placed on real Jakarta houses.

No public data gives mortgages by house, so the loans are simulated. Everything about the
houses is real (location, footprint, land-value zone, hazard); everything about the loans
(who has one, when it started, how big it was) is drawn from stated assumptions in
config.py and calibrated to two public anchors:
  - house prices move with the BI residential property price index (SHPR), and
  - the book's average probability of default equals the DKI consumption-credit NPL ratio
    (OJK SPI, June 2025), used as a rough proxy for an annual default rate.

Output: data/gold/loan_book.parquet (one row per loan) and reports/loan_book.json.
"""
import json

import numpy as np
import pandas as pd

from config import (AS_OF, BUILD_COST_RP_M2, GOLD, KPR_ACTIVITIES, KPR_VALUE_BAND_RP, LGD_FLOOR,
                    LTV_ORIG_MAX, LTV_ORIG_MEAN, FIRE_SALE_HAIRCUT, N_LOANS, PD_LTV_SLOPE, RATE_ANNUAL, REPORTS,
                    SEED, SILVER, TENORS_YEARS, VINTAGES)


def price_index() -> pd.Series:
    """Quarterly house-price index for Jakarta: national series (2018Q1+) chain-linked to the
    Jabodebek-Banten series from 2022Q2, when the city series starts. 2018 = 100."""
    s = pd.read_parquet(SILVER / "shpr_index.parquet")
    nat = s[(s.city == "NASIONAL") & (s.house_type == "total")].set_index("quarter")["index_2018"]
    jab = s[(s.city == "JABODEBEK-BANTEN") & (s.house_type == "total")].set_index("quarter")["index_2018"]
    link = jab.index.min()
    out = nat.copy()
    for q in jab.index:
        out[q] = nat[link] * jab[q] / jab[link]
    return out.sort_index()


def collateral_value(df: pd.DataFrame) -> pd.DataFrame:
    fp = df["footprint_m2"].astype(float)
    floor = np.minimum(df["floor_area_m2"].astype(float).fillna(fp), 4 * fp)
    df = df.assign(land_part_rp=df["land_value_rp_m2"].astype(float) * fp,
                   building_part_rp=BUILD_COST_RP_M2 * floor)
    df["value_rp"] = df["land_part_rp"] + df["building_part_rp"]
    return df


def annuity_balance(principal, rate, n_months, k_paid):
    r = rate / 12
    pay = principal * r / (1 - (1 + r) ** -n_months)
    bal = principal * (1 + r) ** k_paid - pay * ((1 + r) ** k_paid - 1) / r
    return np.maximum(bal, 0), pay


def calibrate_alpha(ltv, ead, target):
    """Find the logit intercept so the EAD-weighted mean PD equals the target."""
    lo, hi = -10.0, 2.0
    for _ in range(80):
        mid = (lo + hi) / 2
        pd_ = 1 / (1 + np.exp(-(mid + PD_LTV_SLOPE * (ltv - 0.7))))
        if np.average(pd_, weights=ead) > target:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def pd_from(alpha, ltv):
    return 1 / (1 + np.exp(-(alpha + PD_LTV_SLOPE * (ltv - 0.7))))


def lgd_from(value, ead):
    return np.clip(1 - (1 - FIRE_SALE_HAIRCUT) * value / np.maximum(ead, 1), LGD_FLOOR, 1.0)


def build() -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    h = pd.read_parquet(GOLD / "building_hazard.parquet")
    u = h[h["is_residential"] & h["usable"] & h["in_hazard_grid"] & h["activity"].isin(KPR_ACTIVITIES)].copy()
    u = collateral_value(u)
    lo, hi = KPR_VALUE_BAND_RP
    w = np.where(u["value_rp"].between(lo, hi), 1.0, 0.1)
    idx = rng.choice(len(u), size=N_LOANS, replace=False, p=w / w.sum())
    b = u.iloc[np.sort(idx)].reset_index(drop=True)

    # Origination
    vw = np.arange(1, len(VINTAGES) + 1, dtype=float)
    b["vintage"] = rng.choice(VINTAGES, size=N_LOANS, p=vw / vw.sum())
    qi = price_index()
    now_q = qi.index.max()
    b["value_orig_rp"] = b["value_rp"] * b["vintage"].map(lambda y: qi[f"{y}Q2"] if f"{y}Q2" in qi else qi.iloc[0]) / qi[now_q]
    ltv0 = 0.5 + (LTV_ORIG_MAX - 0.5) * rng.beta(5, 3, size=N_LOANS)
    b["ltv_orig"] = ltv0 * (LTV_ORIG_MEAN / ltv0.mean())
    b["ltv_orig"] = b["ltv_orig"].clip(0.4, LTV_ORIG_MAX)
    b["loan_orig_rp"] = b["ltv_orig"] * b["value_orig_rp"]
    b["tenor_years"] = rng.choice(TENORS_YEARS, size=N_LOANS, p=[0.4, 0.6])
    start = pd.to_datetime(b["vintage"].astype(str) + "-07-01")
    asof = pd.Timestamp(AS_OF)
    k = ((asof.year - start.dt.year) * 12 + (asof.month - start.dt.month)).clip(lower=0)
    b["months_paid"] = k
    b["ead_rp"], b["instalment_rp"] = annuity_balance(b["loan_orig_rp"].to_numpy(), RATE_ANNUAL,
                                                      b["tenor_years"].to_numpy() * 12, k.to_numpy())
    b["ltv_now"] = b["ead_rp"] / b["value_rp"]

    # Calibration of PD to the OJK anchor
    prov = pd.read_parquet(SILVER / "ojk_province_use.parquet")
    target = float(prov[(prov.province == "DKI Jakarta") & (prov.use == "consumption")]["npl_ratio"].iloc[0])
    alpha = calibrate_alpha(b["ltv_now"].to_numpy(), b["ead_rp"].to_numpy(), target)
    b["pd_base"] = pd_from(alpha, b["ltv_now"])
    b["lgd_base"] = lgd_from(b["value_rp"], b["ead_rp"])
    b["el_base_rp"] = b["pd_base"] * b["lgd_base"] * b["ead_rp"]
    b["loan_id"] = np.arange(1, N_LOANS + 1)

    keep = ["loan_id", "building_id", "rt_code", "kel_code", "kelurahan", "kecamatan", "kota", "lon", "lat", "x", "y",
            "footprint_m2", "land_value_rp_m2", "land_part_rp", "building_part_rp", "value_rp", "vintage",
            "value_orig_rp", "ltv_orig", "loan_orig_rp", "tenor_years", "months_paid", "instalment_rp", "ead_rp",
            "ltv_now", "pd_base", "lgd_base", "el_base_rp"]
    b = b[keep]
    b.to_parquet(GOLD / "loan_book.parquet", index=False)
    summary = {
        "n_loans": N_LOANS, "seed": SEED, "universe_houses": int(len(u)),
        "ead_rp_tn": float(b["ead_rp"].sum() / 1e12), "value_rp_tn": float(b["value_rp"].sum() / 1e12),
        "median_loan_rp_mn": float(b["loan_orig_rp"].median() / 1e6), "median_value_rp_mn": float(b["value_rp"].median() / 1e6),
        "ltv_now_mean_ead_weighted": float(np.average(b["ltv_now"], weights=b["ead_rp"])),
        "pd_target_dki_consumption_npl": target, "pd_alpha": alpha,
        "pd_mean_ead_weighted": float(np.average(b["pd_base"], weights=b["ead_rp"])),
        "el_base_rp_bn": float(b["el_base_rp"].sum() / 1e9),
        "price_index_now": str(now_q),
    }
    (REPORTS / "loan_book.json").write_text(json.dumps(summary, indent=1))
    print(f"loans   {N_LOANS:,} on {len(u):,} eligible houses; EAD Rp {summary['ead_rp_tn']:.1f} T; "
          f"median loan Rp {summary['median_loan_rp_mn']:.0f} M; LTV now {summary['ltv_now_mean_ead_weighted']:.2f}; "
          f"PD {summary['pd_mean_ead_weighted']:.4f}; EL Rp {summary['el_base_rp_bn']:.0f} bn")
    return b


if __name__ == "__main__":
    build()
