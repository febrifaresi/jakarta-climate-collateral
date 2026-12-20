"""Generate the Slides-artifact files (project/deck.json, deck.css, slides/*.html) from the results."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REP = ROOT / "reports"
OUT = Path(__file__).resolve().parent / "artifact" / "project"
SL = OUT / "slides"
SL.mkdir(parents=True, exist_ok=True)

ST = json.loads((REP / "stress_results.json").read_text())
OM = json.loads((REP / "observed_model.json").read_text())
PR = json.loads((REP / "pricing_results.json").read_text())
LB = json.loads((REP / "loan_book.json").read_text())
EX = json.loads((REP / "exposure.json").read_text())

ASSET = {"map_model": "/_blob/ff7d433216e4826f6388eea85d19f489", "map_obs": "/_blob/28aeaf5438d6a88f8f232b0c3804eb45",
         "map_sink": "/_blob/651452411fb92a653e4d39179a6534eb"}

PAPER, CARD, INK, SOFT, MUTED, RULE = "#F5F3EE", "#FFFEFB", "#14232E", "#3F4E58", "#5F6B73", "#DDD8CC"
MODEL, OBS, POLDER, OCHRE, NEUTRAL = "#2E5FA3", "#C4502F", "#0F8A6E", "#B07A12", "#B5B0A6"
DARK, ONDARK, ONDARK2 = "#14232E", "#EEF1F2", "#B9C6CE"

SC = {x["scenario"]: x for x in ST["scenarios"]}
OV = ST["overlap_q25_vs_observed"]
MR = pd.DataFrame(OM["results"])
AUC = MR[MR.model == "boosting"].set_index("features")
PRR = pd.DataFrame(PR["results"])
EXP = {e["measure"]: e for e in EX["exposure"]}
main_fl = PRR[(PRR.spec == "main") & (PRR.term == "flooded")].iloc[0]
main_map = PRR[(PRR.spec == "main") & (PRR.term == "share_fluvial_q25")].iloc[0]
main_river = PRR[(PRR.spec == "main") & (PRR.term == "log_dist_river")].iloc[0]


def m(x, d=1):
    return f"{x:.{d}f}".replace("-", "−")


def sg(x, d=1):
    return ("+" if x > 0 else "") + m(x, d)


def pct(x, d=0):
    return f"{100 * x:.{d}f}%"


slides = {}

# ----------------------------------------------------------------------------- cover
slides["cover"] = """<section id="cover" class="cover">
<p class="eyebrow light">Data science portfolio · December 2026</p>
<h1>Two maps of Jakarta’s flood risk</h1>
<p class="cover-sub">Which one housing collateral is priced on, and which one a mortgage book should be stressed with</p>
<p class="cover-meta">1.45 million houses · SINARJI hazard grids · 9,388 BPBD flood reports · 65 pumped polders · a 200,000-loan synthetic KPR book</p>
<aside>Jakarta has an official flood hazard model and a record of floods people actually reported. A bank needs to know which one to trust when it values houses and stresses its mortgage book.</aside>
</section>"""

# ----------------------------------------------------------------------------- answer
slides["answer"] = f"""<section id="answer" class="light">
<p class="eyebrow">The answer up front</p>
<h2>The official map and the reported floods barely agree, and only the reports show up in land values</h2>
<div class="quad">
<div class="stat"><p class="num">{pct(OV['jaccard'])}</p><h3>common ground</h3><p class="small">of the loans either view flags as flood-exposed are flagged by both</p></div>
<div class="stat"><p class="num num-model">{AUC.loc['map','auc']:.2f}</p><h3>map predicts reports</h3><p class="small">AUC, against {AUC.loc['water','auc']:.2f} from rivers, polders and pumps alone</p></div>
<div class="stat"><p class="num num-obs">{m(main_fl['pct'])}%</p><h3>land value after a flood</h3><p class="small">RTs with a reported flood, within the same kelurahan; the map: {m(main_map['pct'])}%, not significant</p></div>
<div class="stat"><p class="num">+{pct(SC['modelled_q25']['el_uplift_pct'])}</p><h3>vs +{pct(SC['observed_worst']['el_uplift_pct'])} credit loss</h3><p class="small">25-year flood on the map vs a repeat of the worst reported floods</p></div>
</div>
<aside>Four numbers. The two views flag different loans. The map misses because it ignores pumps. Land values follow the floods people saw. And the stress test answer depends on which view you pick.</aside>
</section>"""

# ----------------------------------------------------------------------------- context
e25, e07 = EXP["exp_fluvial_q25"], EXP["exp_fluvial_q25_2007"]
slides["context"] = f"""<section id="context" class="dark">
<p class="eyebrow light">Why it matters</p>
<h2 class="ondark">The ground is sinking, and the map has noticed</h2>
<img src="{ASSET['map_sink']}" alt="Map of Jakarta's kelurahan shaded by subsidence rate: fastest, up to about 7 cm a year, in the north-west and along the coast; slowest in the south" class="map-img" style="position:absolute;left:128px;top:300px;width:600px;height:623px">
<p class="lbl axis-d" style="left:128px;top:935px">Subsidence under houses, cm per year: pale under 1, dark brown 6 and more</p>
<div style="position:absolute;left:860px;top:330px;width:932px">
<div class="kv"><p class="num ondark">{pct(e25['share_buildings'], 1)}</p><p class="small ondark2">of houses ({e25['buildings']:,}) sit in a 25-year flood on the 2025 map, up from {pct(e07['share_buildings'], 1)} on the 2007 map</p></div>
<div class="kv"><p class="num ondark">3.3 cm</p><p class="small ondark2">median sinking a year under houses; up to 9 cm in the north-west</p></div>
<div class="kv"><p class="num ondark">Rp {EX['universe']['value_proxy_rp_tn']:,.0f} T</p><p class="small ondark2">official land value under 1.45 million house footprints</p></div>
</div>
<aside>Subsidence is what drives the change in the official map: as the north sinks, the same rain and river levels reach more houses. The question is whether the map's picture matches where floods actually happen.</aside>
</section>"""

# ----------------------------------------------------------------------------- data
slides["data"] = """<section id="data" class="light">
<p class="eyebrow">Data and pipeline</p>
<h2>Seven public sources on one grid of 1.77 million buildings</h2>
<div class="two-w">
<table class="tbl">
<tr><th>Data</th><th>Source</th><th>Period</th></tr>
<tr><td>Flood depth, coastal flood, subsidence, terrain</td><td>SINARJI (Dinas SDA)</td><td>2007–2025 grids</td></tr>
<tr><td>Flood reports by RT, with depth and cause</td><td>BPBD via Jakarta Satu</td><td>2021–2024</td></tr>
<tr><td>Buildings, use, land-value zone</td><td>Jakarta Satu</td><td>current</td></tr>
<tr><td>Rivers, canals, 65 polders, 202 pumps</td><td>Jakarta Satu (DSDA)</td><td>current</td></tr>
<tr><td>RT to kota boundaries</td><td>Jakarta Satu</td><td>current</td></tr>
<tr><td>House price index</td><td>Bank Indonesia SHPR</td><td>2018–2025</td></tr>
<tr><td>Credit and NPL by province</td><td>OJK SPI</td><td>to Jun 2025</td></tr>
</table>
<div class="side">
<h3>Raw → bronze → silver → gold</h3>
<p class="body">Every grid sampled at every house; each house placed in its RT. 17 tests; a rebuild from raw reproduces every result byte for byte.</p>
<h3>Fixed on the way</h3>
<p class="body">147 RTs split into pieces, 264 duplicate reports, an OJK sheet with shifted year labels, two identical grids.</p>
</div>
</div>
<aside>All open data. The building layer came down in 885 pages; seven failed on a missing centroid and were fetched again, so every one of the 1,768,657 ids is present once.</aside>
</section>"""

# ----------------------------------------------------------------------------- two maps
rt_fl = OM["flooded"]
slides["two_maps"] = f"""<section id="two_maps" class="light">
<p class="eyebrow">Finding 1 · two maps</p>
<h2>The map points north and west; the reports point south and east</h2>
<img src="{ASSET['map_model']}" alt="Kelurahan shaded by the share of houses in a 25-year flood on the 2025 map: dark blue across the whole northern half, pale in the south" style="position:absolute;left:128px;top:330px;width:520px;height:540px">
<img src="{ASSET['map_obs']}" alt="Kelurahan shaded by the share of RTs that reported a flood in 2021-2024: darkest along the rivers in the south and centre and in the far north-west, pale across most of the north" style="position:absolute;left:688px;top:330px;width:520px;height:540px">
<p class="lbl maplab" style="left:128px;top:880px;color:{MODEL}">Hazard map: houses in a 25-year flood</p>
<p class="lbl maplab" style="left:688px;top:880px;color:{OBS}">BPBD: RTs that reported a flood</p>
<div style="position:absolute;left:1270px;top:340px;width:522px">
<p class="body">On the 2025 map, <b>{pct(e25['share_buildings'], 1)}</b> of houses sit in a 25-year flood, most of them in the low, sinking north and west.</p>
<p class="body">The {rt_fl:,} RTs that reported a flood in 2021–2024 cluster along the Ciliwung, Krukut, Mampang and Pesanggrahan rivers.</p>
<p class="small">Darker = more. Lines are rivers.</p>
</div>
<aside>Left: modelled. Right: reported. If the map were a good guide to where floods happen, these would look alike. They look like two different cities.</aside>
</section>"""

# ----------------------------------------------------------------------------- overlap
tot = OV["both"] + OV["modelled_only"] + OV["observed_only"]
w = lambda v: 1664 * v / tot  # noqa: E731
slides["overlap"] = f"""<section id="overlap" class="light">
<p class="eyebrow">Finding 1 · on a loan book</p>
<h2>Of {tot:,} loans flagged by either view, only {OV['both']:,} are flagged by both</h2>
<div style="position:absolute;left:128px;top:420px;width:1664px;height:120px;display:flex">
<div style="width:{w(OV['modelled_only']):.0f}px;height:120px;background:{MODEL}"></div>
<div style="width:{w(OV['both']):.0f}px;height:120px;background:{INK};border-left:4px solid {PAPER};border-right:4px solid {PAPER};box-sizing:border-box"></div>
<div style="width:{w(OV['observed_only']):.0f}px;height:120px;background:{OBS}"></div>
</div>
<div class="row3" style="position:absolute;left:128px;top:600px;width:1664px">
<div><p class="num-m" style="color:{MODEL}">{OV['modelled_only']:,}</p><h3>map only</h3><p class="small">in a 25-year flood on the map, no flood reported in their RT</p></div>
<div><p class="num-m">{OV['both']:,}</p><h3>both</h3><p class="small">mapped and reported: {pct(OV['jaccard'])} of all flagged loans</p></div>
<div><p class="num-m" style="color:{OBS}">{OV['observed_only']:,}</p><h3>reports only</h3><p class="small">their RT reported a flood, but the map shows them dry</p></div>
</div>
<aside>200,000 synthetic mortgages placed on real houses. A bank using the map would watch over 43,000 loans, most of which sit in RTs that reported nothing, and miss nearly 6,000 that did flood.</aside>
</section>"""

# ----------------------------------------------------------------------------- why: polders and rivers
pc = pd.DataFrame(OM["polder_x_map"]).set_index(["polder_band", "map_band"])
rows = [(("outside", "map: exposed"), "Map: exposed · outside polders", OBS),
        (("outside", "map: not exposed"), "Map: not exposed · outside", NEUTRAL),
        (("inside a pumped polder", "map: exposed"), "Map: exposed · inside polders", POLDER),
        (("inside a pumped polder", "map: not exposed"), "Map: not exposed · inside", NEUTRAL)]
mx = max(pc.flooded_rate)
bars = "".join(f"""<div class="brow"><p class="bname">{lab}</p><div class="bline"><div class="bar" style="width:{260 * pc.loc[k, 'flooded_rate'] / mx:.0f}px;background:{c}"></div><p class="bval"><b>{pct(pc.loc[k, 'flooded_rate'], 1)}</b> <span class="muted">· {int(pc.loc[k, 'rts']):,} RTs</span></p></div></div>""" for k, lab, c in rows)
rb = pd.DataFrame(OM["by_river_distance"])
rb = rb[rb.river_band != ">2 km"]
rmx = rb.flooded_rate.max()
vb = "".join(f"""<div class="vcol"><p class="vval">{pct(r.flooded_rate, 1)}</p><div class="vbar" style="height:{300 * r.flooded_rate / rmx:.0f}px;background:{OBS}"></div><p class="vlab">{r.river_band.replace('-', '–')}</p></div>""" for r in rb.itertuples())
slides["why"] = f"""<section id="why" class="light">
<p class="eyebrow">Finding 2 · why they differ</p>
<h2>The map is right about water, and blind to the pumps</h2>
<div class="two-e">
<div>
<h3>Share of RTs that reported a flood, 2021–2024</h3>
<div class="bars-w why">{bars}</div>
</div>
<div>
<h3>By distance to the nearest river</h3>
<div class="vbars">{vb}</div>
</div>
</div>
<aside>Where the map says exposed and there is no polder, more than a third of RTs reported a flood. Inside the pumped polders of the north, under 4 percent. The map models water as if the pumps were off. Real floods come from rivers overtopping their banks.</aside>
</section>"""

# ----------------------------------------------------------------------------- model
names = [("map", "Official hazard map (SINARJI)", MODEL), ("terrain", "Terrain and subsidence", NEUTRAL),
         ("water", "Rivers, polders and pumps", POLDER), ("all", "All together", INK)]
arow = "".join(f"""<div class="brow"><p class="bname">{lab}</p><div class="bline"><div class="bar" style="width:{1000 * (AUC.loc[k, 'auc'] - 0.5) / 0.45:.0f}px;background:{c}"></div><p class="bval"><b>{AUC.loc[k, 'auc']:.2f}</b></p></div></div>""" for k, lab, c in names)
top = AUC.loc["all", "captured_by_top_decile"]
slides["model"] = f"""<section id="model" class="light">
<p class="eyebrow">Finding 2 · tested out of sample</p>
<h2>Simple geography predicts reported floods; the map barely does</h2>
<div class="bars-w wide">{arow}</div>
<p class="small" style="margin-top:12px">Bars start at 0.5, a coin flip. AUC of gradient boosting, 5-fold cross-validation with whole kecamatan held out, {OM['n_rt']:,} RTs.</p>
<div class="row3" style="margin-top:64px">
<div><p class="num-m">{pct(top)}</p><p class="small">of RTs that reported a flood fall in the model’s riskiest tenth of RTs</p></div>
<div><p class="num-m">9.3%</p><p class="small">of RTs within 100 m of a river reported a flood; beyond 500 m, under 2%</p></div>
<div><p class="num-m">65</p><p class="small">pumped polders cover most of the north: the reason its lowlands stay dry</p></div>
</div>
<aside>Holding out whole districts matters: neighbouring RTs flood together, so random folds would flatter every model. Even so, distance to rivers and polder membership separate flooded from dry RTs far better than the official grid.</aside>
</section>"""

# ----------------------------------------------------------------------------- priced
specs = [("main", "Main: same kelurahan, all controls"), ("observed_only", "This measure alone"),
         ("weighted_by_houses", "Weighted by houses"), ("rt_with_20plus_houses", "RTs with 20+ houses"),
         ("excluding_jakarta_utara", "Without Jakarta Utara"), ("south_and_east_only", "South and East only")]


def cell(spec, term):
    r = PRR[(PRR.spec == spec) & (PRR.term == term)]
    if r.empty:
        return "<td class='r'>–</td>"
    r = r.iloc[0]
    star = "" if r.p < 0.05 else " <span class='muted'>n.s.</span>"
    return f"<td class='r'>{sg(r.pct)}%{star}</td>"


trs = "".join(f"<tr><td>{lab}</td>{cell(s, 'flooded')}{cell('modelled_only' if s == 'observed_only' else s, 'share_fluvial_q25')}</tr>" for s, lab in specs)
pl = PR["placebo"]
slides["priced"] = f"""<section id="priced" class="light">
<p class="eyebrow">Finding 3 · is it in the price?</p>
<h2>Land values carry the floods people saw, not the ones the map predicts</h2>
<div class="two-w">
<div>
<p class="num num-obs">{m(main_fl['pct'])}%</p>
<p class="body">land value of an RT that reported a flood, against RTs in the same kelurahan (95% CI {m(main_fl['ci_low_pct'])} to {m(main_fl['ci_high_pct'])}).</p>
<p class="body">Shuffling the flood label within each kelurahan {pl['n']} times never came close.</p>
<p class="small">Land value is an official zone value, not a sale price.</p>
</div>
<table class="tbl">
<tr><th>Specification</th><th class="r">Reported flood</th><th class="r">Mapped 25-year flood</th></tr>
{trs}
</table>
</div>
<aside>Controls: housing density, distance to the river, polder share, subsidence and the map. Being near a river is itself cheaper: doubling the distance adds about 2.4 percent. The mapped hazard never reaches significance within a kelurahan.</aside>
</section>"""

# ----------------------------------------------------------------------------- loan book
slides["book"] = f"""<section id="book" class="light">
<p class="eyebrow">The stress test</p>
<h2>200,000 simulated mortgages on real houses</h2>
<div class="two-w">
<table class="tbl">
<tr><th>Piece</th><th>Assumption</th></tr>
<tr><td>Collateral</td><td>land value × footprint + Rp 4.5 M/m² × floor area</td></tr>
<tr><td>Loans</td><td>2018–2025 vintages, LTV ≈ 75% (max 90%), 15–20 years at 9%</td></tr>
<tr><td>House prices</td><td>BI SHPR index, Jabodebek-Banten</td></tr>
<tr><td>Default</td><td>logit in current LTV, averaging {pct(LB['pd_target_dki_consumption_npl'], 2)}: DKI consumption NPL (OJK)</td></tr>
<tr><td>Flood damage</td><td>JRC depth-damage curve on the structure; −{pct(ST['land_stigma'], 1)} on land</td></tr>
<tr><td>Loss</td><td>PD × LGD × EAD, 25% fire-sale haircut</td></tr>
</table>
<div class="side">
<p class="num-m">Rp {LB['ead_rp_tn']:,.0f} T</p><p class="small">exposure; median loan Rp {LB['median_loan_rp_mn']:,.0f} M, current LTV {pct(LB['ltv_now_mean_ead_weighted'])}</p>
<p class="num-m" style="margin-top:40px">Rp {LB['el_base_rp_bn']:,.0f} bn</p><p class="small">expected loss with no flood: the baseline every scenario is compared with</p>
</div>
</div>
<aside>No public data gives mortgages by house, so the loans are simulated; the houses are real. Read the results in percent: the scale follows land-zone values in central Jakarta.</aside>
</section>"""

# ----------------------------------------------------------------------------- stress
srows = [("observed_worst", "Observed: repeat of the worst reported flood", OBS),
         ("modelled_q25_outside_polders", "Map, 25-year, outside polders only", POLDER),
         ("modelled_q5", "Map: 5-year flood", MODEL), ("modelled_q25", "Map: 25-year flood", MODEL),
         ("modelled_q50", "Map: 50-year flood", MODEL), ("dike_failure", "Map: 25-year + coastal dike fails", MODEL),
         ("subsidence_2035_dike_holds", "Subsidence to 2035", OCHRE),
         ("subsidence_2050_dike_holds", "Subsidence to 2050", OCHRE),
         ("subsidence_2050_dike_fails", "Subsidence to 2050, dike fails", OCHRE)]
smx = max(SC[k]["el_uplift_pct"] for k, _, _ in srows)
sb = "".join(f"""<div class="brow s"><p class="bname">{lab}</p><div class="bline"><div class="bar" style="width:{700 * SC[k]['el_uplift_pct'] / smx:.0f}px;background:{c}"></div><p class="bval"><b>+{pct(SC[k]['el_uplift_pct'])}</b> <span class="muted">· {pct(SC[k]['share_loans_flooded'], 1)} of loans flooded</span></p></div></div>""" for k, lab, c in srows)
slides["stress"] = f"""<section id="stress" class="light">
<p class="eyebrow">Finding 4 · the stress test</p>
<h2>Which map you stress with decides the answer</h2>
<p class="small" style="margin:-16px 0 28px 0">Increase in expected credit loss vs no flood</p>
<div class="bars-w">{sb}</div>
<aside>The map's 25-year flood adds a third to expected loss; the worst floods actually reported add under a tenth. Take the map only outside the pumped polders and it drops to 2 percent. Subsidence is the slow scenario that changes the answer: by 2050 sinking ground deepens every flood the map already shows.</aside>
</section>"""

# ----------------------------------------------------------------------------- where
bk = pd.DataFrame(ST["by_kota"]).set_index("kota").loc[["Jakarta Utara", "Jakarta Barat", "Jakarta Pusat",
                                                         "Jakarta Timur", "Jakarta Selatan"]]
amx = bk[["aal_modelled_rp_bn", "aal_calibrated_rp_bn", "aal_observed_rp_bn"]].max().max()
groups = ""
for kota, r in bk.iterrows():
    groups += f"""<div class="grp"><p class="bname">{kota}</p><div>"""
    for col, c in [("aal_modelled_rp_bn", MODEL), ("aal_calibrated_rp_bn", POLDER), ("aal_observed_rp_bn", OBS)]:
        groups += f"""<div class="bline thin"><div class="bar t" style="width:{820 * r[col] / amx:.0f}px;background:{c}"></div><p class="bval sm">{r[col]:,.0f}</p></div>"""
    groups += "</div></div>"
slides["where"] = f"""<section id="where" class="light">
<p class="eyebrow">Finding 4 · where the money is</p>
<h2>Each view puts the book’s flood damage in a different part of the city</h2>
<p class="legend"><span class="sw" style="background:{MODEL}"></span>Hazard map &nbsp;&nbsp; <span class="sw" style="background:{POLDER}"></span>Calibrated to reports &nbsp;&nbsp; <span class="sw" style="background:{OBS}"></span>Reports 2021–24 &nbsp;&nbsp; <span class="muted">average annual damage to houses in the book, Rp bn</span></p>
<div class="groups">{groups}</div>
<aside>The calibrated view takes the observed-flood model's probability for every RT, so RTs that look like flooded ones but stayed dry in 2021-2024 still carry risk. Across kelurahan, it ranks almost nothing like the map (rank correlation 0.09) and much like the reports (0.70).</aside>
</section>"""

# ----------------------------------------------------------------------------- implications
slides["implications"] = """<section id="implications" class="dark">
<p class="eyebrow light">What a bank can do with this</p>
<h2 class="ondark">Use the map, but correct it with drainage and history</h2>
<div class="row3 dark-cards">
<div class="card-d"><h3 class="ondark">Blend the views</h3><p class="small ondark2">Score collateral with the official map, the reported-flood record and the drainage network together. The calibrated view here does that with public data.</p></div>
<div class="card-d"><h3 class="ondark">Watch the riverbanks</h3><p class="small ondark2">Loans within a few hundred metres of a river outside a polder carry most of the floods that actually happen, and most of the valuation discount.</p></div>
<div class="card-d"><h3 class="ondark">Price subsidence for 2035–2050</h3><p class="small ondark2">Sinking ground is the scenario that changes the answer: expected loss nearly doubles by 2050 on today’s map. It belongs in long-tenor KPR and collateral haircuts.</p></div>
</div>
<p class="closer">Neither view alone is right. Together they give a collateral flood score a bank can defend.</p>
<aside>A map that ignores pumps over-flags the polder north and under-flags the riverbanks. Neither view alone is right; together they give a defensible collateral risk score.</aside>
</section>"""

# ----------------------------------------------------------------------------- caveats
slides["caveats"] = """<section id="caveats" class="light">
<p class="eyebrow">What this does not show</p>
<h2>Limits</h2>
<ul class="list">
<li>BPBD reports cover under four years and depend on who reports: “no report” is not “no flood”.</li>
<li>Land value is an official zone value, not a sale price; zones are coarser than RTs.</li>
<li>The loan book is simulated; its scale is illustrative, so compare scenarios in percent.</li>
<li>Subsidence scenarios are a bathtub approximation: they ignore future pumps, dikes and river works.</li>
<li>The JRC depth-damage values were entered from memory and should be checked against the source table.</li>
<li>About 1.6% of houses on the far south and coastal edges fall outside the hazard grids.</li>
</ul>
<aside>The direction of every finding holds across the checks tried; the size of the stress test depends on the assumptions, which are all in one config file.</aside>
</section>"""

# ----------------------------------------------------------------------------- links
slides["links"] = """<section id="links" class="dark">
<p class="eyebrow light">Explore it</p>
<h2 class="ondark">Dashboard, code and notebooks</h2>
<div class="row3 dark-cards">
<div class="card-d"><h3 class="ondark">Live dashboard</h3><p class="small ondark2"><a class="lk" href="https://jakarta-climate-collateral.streamlit.app/">jakarta-climate-collateral<br>.streamlit.app</a></p><p class="small ondark2">Two maps, why they differ, pricing, stress test, and every RT on a map.</p></div>
<div class="card-d"><h3 class="ondark">Code</h3><p class="small ondark2"><a class="lk" href="https://github.com/febrifaresi/jakarta-climate-collateral">github.com/febrifaresi/<br>jakarta-climate-collateral</a></p><p class="small ondark2">One command rebuilds everything from the raw files; 17 tests.</p></div>
<div class="card-d"><h3 class="ondark">Notebooks</h3><p class="small ondark2">01 data and exposure · 02 two maps and why · 03 pricing and stress test</p></div>
</div>
<aside>Everything is public data except the simulated loans.</aside>
</section>"""

# ----------------------------------------------------------------------------- appendix
slides["appendix"] = f"""<section id="appendix" class="light">
<p class="eyebrow">Appendix</p>
<h2>Method in one table</h2>
<table class="tbl">
<tr><th>Step</th><th>Method</th><th>Result</th></tr>
<tr><td>Exposure</td><td>SINARJI grids sampled at 1.45 M house centroids; exposed = depth ≥ 10 cm</td><td>{pct(e25['share_buildings'], 1)} in a 25-year flood (2025)</td></tr>
<tr><td>Map vs reports</td><td>Gradient boosting and logit; 5-fold CV grouped by kecamatan; {OM['n_rt']:,} RTs</td><td>AUC map {AUC.loc['map','auc']:.2f}, water {AUC.loc['water','auc']:.2f}, all {AUC.loc['all','auc']:.2f}</td></tr>
<tr><td>Pricing</td><td>OLS on log land value, kelurahan fixed effects, clustered SE; 9 specs; permutation placebo</td><td>Reported flood {m(main_fl['pct'])}%; map {m(main_map['pct'])}% n.s.</td></tr>
<tr><td>Loan book</td><td>200,000 loans; PD logit in LTV calibrated to OJK; LGD after 25% haircut</td><td>Base EL Rp {LB['el_base_rp_bn']:,.0f} bn</td></tr>
<tr><td>Stress</td><td>JRC depth-damage on structure; land discount where flooded; PD ×1.5 at ≥ 0.5 m</td><td>+{pct(SC['modelled_q25']['el_uplift_pct'])} map vs +{pct(SC['observed_worst']['el_uplift_pct'])} observed</td></tr>
</table>
<aside>Each number here is read from the result files the pipeline writes; the deck is generated from them.</aside>
</section>"""

ORDER = ["cover", "answer", "context", "data", "two_maps", "overlap", "why", "model", "priced", "book", "stress",
         "where", "implications", "caveats", "links", "appendix"]

CSS = f"""section {{ padding:128px; background:{PAPER}; color:{INK}; font-family:'IBM Plex Sans', Arial, sans-serif; font-size:28px; box-sizing:border-box; }}
section.dark, section.cover {{ background:{DARK}; color:{ONDARK}; }}
h1 {{ font-family:'Source Serif 4', Georgia, serif; font-size:120px; line-height:1.02; font-weight:600; margin:0; color:{ONDARK}; letter-spacing:-0.01em; }}
h2 {{ font-family:'Source Serif 4', Georgia, serif; font-size:60px; line-height:1.1; font-weight:600; margin:0 0 40px 0; color:{INK}; max-width:1560px; }}
h2.ondark, h3.ondark {{ color:{ONDARK}; }}
h3 {{ font-family:'IBM Plex Sans', Arial, sans-serif; font-size:28px; font-weight:600; margin:0 0 10px 0; color:{INK}; }}
.eyebrow {{ font-size:24px; letter-spacing:0.12em; text-transform:uppercase; font-weight:600; color:{MODEL}; margin:0 0 20px 0; }}
.eyebrow.light {{ color:#8FB3E3; }}
.cover h1 {{ margin-top:140px; max-width:1500px; }}
.cover-sub {{ font-family:'Source Serif 4', Georgia, serif; font-size:44px; line-height:1.25; color:#D5DDE2; margin:32px 0 0 0; max-width:1400px; }}
.cover-meta {{ font-size:24px; color:{ONDARK2}; margin:96px 0 0 0; max-width:1560px; }}
.body {{ font-size:30px; line-height:1.45; color:{SOFT}; margin:0 0 22px 0; }}
.small {{ font-size:26px; line-height:1.45; color:{SOFT}; margin:0; }}
.ondark2 {{ color:{ONDARK2}; }}
.muted {{ color:{MUTED}; font-weight:400; }}
.num {{ font-family:'Source Serif 4', Georgia, serif; font-size:120px; line-height:1; font-weight:600; margin:0 0 16px 0; color:{INK}; }}
.num.ondark {{ color:{ONDARK}; font-size:80px; }}
.num-model {{ color:{MODEL}; }} .num-obs {{ color:{OBS}; }}
.num-m {{ font-family:'Source Serif 4', Georgia, serif; font-size:72px; line-height:1; font-weight:600; margin:0 0 14px 0; color:{INK}; }}
.quad {{ display:grid; grid-template-columns:1fr 1fr 1fr 1fr; gap:48px; margin-top:96px; }}
.stat h3 {{ font-size:30px; }}
.stat {{ border-top:3px solid {INK}; padding-top:28px; }}
.row3 {{ display:grid; grid-template-columns:1fr 1fr 1fr; gap:56px; }}
.two-w {{ display:grid; grid-template-columns:1.25fr 1fr; gap:80px; align-items:start; }}
.two-e {{ display:grid; grid-template-columns:1fr 1fr; gap:80px; align-items:start; }}
.kv {{ margin-bottom:44px; }}
.card-d {{ background:#1E3341; border-radius:12px; padding:44px 40px; box-sizing:border-box; }}
.card-d h3 {{ font-size:32px; margin-bottom:18px; }}
.card-d .small {{ font-size:28px; }}
.closer {{ font-family:'Source Serif 4', Georgia, serif; font-size:44px; line-height:1.25; color:{ONDARK}; margin:88px 0 0 0; max-width:1400px; }}
.dark-cards {{ margin-top:64px; }}
.tbl {{ border-collapse:collapse; width:100%; font-size:26px; }}
.tbl th {{ text-align:left; font-weight:600; color:{MUTED}; border-bottom:2px solid {INK}; padding:10px 12px; }}
.tbl td {{ border-bottom:1px solid {RULE}; padding:18px 12px; color:{INK}; vertical-align:top; }}
.tbl .r {{ text-align:right; white-space:nowrap; }}
.side h3 {{ margin-top:0; }}
.list {{ margin:0; padding-left:32px; max-width:1500px; }}
.list li {{ font-size:32px; line-height:1.4; color:{SOFT}; margin-bottom:30px; }}
.lbl {{ position:absolute; margin:0; white-space:nowrap; }}
.maplab {{ font-size:24px; font-weight:600; }}
.axis-d {{ font-size:24px; color:{ONDARK2}; }}
.bars-w {{ display:flex; flex-direction:column; gap:18px; margin-top:16px; }}
.brow {{ display:grid; grid-template-columns:420px 1fr; align-items:center; }}
.bars-w.why .brow {{ grid-template-columns:330px 1fr; }}
.bars-w.why {{ gap:30px; margin-top:28px; }}
.brow.s {{ grid-template-columns:560px 1fr; }}
.bars-w.wide .brow {{ grid-template-columns:480px 1fr; }}
.bname {{ font-size:26px; color:{SOFT}; margin:0; padding-right:20px; }}
.bline {{ display:flex; align-items:center; gap:14px; }}
.bar {{ height:44px; border-radius:0 6px 6px 0; flex:none; }}
.bval {{ font-size:26px; color:{INK}; margin:0; white-space:nowrap; }}
.vbars {{ display:flex; align-items:flex-end; gap:22px; height:440px; margin-top:24px; }}
.vcol {{ display:flex; flex-direction:column; align-items:center; justify-content:flex-end; width:136px; }}
.vbar {{ width:92px; border-radius:6px 6px 0 0; }}
.vval {{ font-size:24px; color:{INK}; margin:0 0 8px 0; font-weight:600; }}
.vlab {{ font-size:24px; color:{MUTED}; margin:10px 0 0 0; white-space:nowrap; }}
.legend {{ font-size:24px; color:{SOFT}; margin:0 0 28px 0; }}
.sw {{ display:inline-block; width:22px; height:22px; border-radius:4px; vertical-align:-3px; margin-right:8px; }}
.groups {{ display:flex; flex-direction:column; gap:22px; }}
.grp {{ display:grid; grid-template-columns:300px 1fr; align-items:center; }}
.bline.thin {{ margin:3px 0; }}
.bar.t {{ height:24px; }}
.bval.sm {{ font-size:24px; color:{SOFT}; }}
a {{ color:{MODEL}; }}
.lk {{ color:#8FB3E3; font-weight:600; }}
"""

FONTS = {"source-serif-4": {"family": "Source Serif 4",
                            "href": "https://fonts.googleapis.com/css2?family=Source+Serif+4:wght@400..700&display=swap"},
         "ibm-plex-sans": {"family": "IBM Plex Sans",
                           "href": "https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;600&display=swap"}}

deck = {"v": 5, "createdOnFiles": {"v": 1, "at": "2026-12-18T14:19:42Z"}, "lists": "css",
        "format": {"v": 1, "shared": ["project/deck.css"]}, "title": "Two maps of Jakarta's flood risk",
        "cover": "cover", "order": ORDER,
        "sections": {"s1": {"description": "The question, the answer and why it matters", "start": "cover"},
                     "s2": {"description": "Data and pipeline", "start": "data"},
                     "s3": {"description": "Two maps that disagree, and why", "start": "two_maps"},
                     "s4": {"description": "Is flood risk in land values", "start": "priced"},
                     "s5": {"description": "Stress test on a synthetic mortgage book", "start": "book"},
                     "s6": {"description": "What it means, limits and links", "start": "implications"}},
        "faces": FONTS, "designSystems": []}

(OUT / "deck.json").write_text(json.dumps(deck, indent=1, ensure_ascii=False))
(OUT / "deck.css").write_text(CSS)
for k in ORDER:
    (SL / f"{k}.html").write_text(slides[k])
print("wrote", len(ORDER), "slides")
