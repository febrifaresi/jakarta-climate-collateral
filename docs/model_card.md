# Model card

## 1. Observed-flood model (`src/observed_model.py`)
- **Task**: predict whether an RT reported at least one flood to BPBD between Feb 2021 and Nov 2024.
- **Data**: 28,086 mainland RTs with at least 5 houses; 963 positives (3.4%).
- **Features**: SINARJI exposure shares and depth; terrain height and subsidence; distance to rivers, canals and
  pumps; share of houses in a polder (and in an "adequate" polder); pump capacity per km²; housing density.
- **Models**: logistic regression (standardised) and gradient boosting (depth 4, 300 iterations).
- **Validation**: 5-fold GroupKFold by kecamatan. AUC: map only 0.59, water network 0.84, all features 0.87.
  The top decile of predicted risk holds 56% of the RTs that reported a flood.
- **Use**: an out-of-fold probability per RT, the "calibrated" view in the stress test.
- **Limits**: reports depend on who reports and cover under four years; the label is "reported", not "flooded".

## 2. Pricing model (`src/pricing.py`)
- **Outcome**: log footprint-weighted land-value zone of an RT (Rp/m²); 28,083 RTs in 261 kelurahan.
- **Design**: OLS with kelurahan fixed effects, SE clustered by kelurahan; controls for density, river distance,
  polder share, subsidence, map exposure. Nine specifications and a 500-draw within-kelurahan permutation placebo.
- **Result**: reported flood −5.0% (95% CI −8.9 to −0.9); map exposure −2.9% (n.s.).
- **Limits**: the outcome is an official zone value, not a price; zones are coarser than RTs, so RTs in the same
  zone share a value.

## 3. Synthetic KPR book and stress test (`src/loan_book.py`, `src/stress_test.py`)
- 200,000 loans on real eligible houses (seed 20261218). Every parameter is in `src/config.py`.
- PD = logistic(α + 2.5 × (LTV − 0.7)), α set so the EAD-weighted mean equals the DKI consumption NPL ratio
  (2.62%). PD × 1.5 for houses flooded ≥ 0.5 m. LGD = max(10%, 1 − 0.75 × value / EAD).
- Collateral damage: JRC global depth-damage function, Asia residential (Huizinga et al., 2017), applied to the
  structure; the curve values in `config.py` were entered from memory and must be checked against the source
  table before publication. Land loses the estimated flood discount (5.0%) where a scenario floods it.
- **Not a forecast of any bank's losses.** The book's scale (Rp 242 T) follows land-zone values in central
  Jakarta and is illustrative; compare scenarios in percent.
