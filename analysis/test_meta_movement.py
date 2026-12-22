"""When a district's residents are away, do its payments go with them?

Every earlier test of "payments follow people" counted people arriving: cars at a district's toll
plazas, phones present, pilgrims, crowds. Meta's Movement Distribution (`data/meta_movement`) sees
the other side. For each district it gives the share of residents (people whose phone usually spends
the night there) found, on a random reading each day, at home, within 10 km of home, 10 to 100 km
away, or 100 km or more away. A resident who is 100 km away pays somewhere else.

The source keeps only its last 90 days, so the months on file are September to November 2026, and
NPCI's all-app UPI counts end in October: one month of change, September to October 2026, a month
in which many people travel for Dussehra. This is a first look from one cross-section.

Fixed before the first run:
  outcome     growth in all-app UPI transactions, October over September 2026, by Meta's district
              (GADM 3.6); the Pulse districts inside it are summed and must all report at least a
              million transactions a month
  terms       change from September to October, in percentage points, in the share of residents
              100 km or more from home, 10 to 100 km from home, and within 10 km but not at home;
              the share at home is the omitted category
  expected    100 km or more: negative. Within 10 km: positive. 10 to 100 km: not stated.
  estimate    the three together, within state, standard errors clustered by state, wild bootstrap
  primary     the share 100 km or more from home
  secondary   growth in car traffic at the district's toll plazas, September to October and
              October to November, on the same three changes, within state and month: if toll
              traffic is a gauge of residents moving, it should rise with the shares away
Transaction counts only.

The first run gave the opposite of the stated sign for the primary term: more residents far from
home went with more transactions, not fewer. Added after that run, to see what the positive link is:
  controls      beside the district's rural share (Census 2011) and the September level of each share
  capped        payment growth and the three changes capped at their 1st and 99th percentiles
  10 km or more the two farther distances added into one term
  plaza or not  districts with and without a located toll plaza taken separately
  beside traffic  beside growth in car and goods traffic at the district's plazas that month
  next month    the change from October to November beside the change from September to October;
                movement that had not yet happened should say nothing about October's payments
  leave out     the primary term with each state left out in turn
  fifths        districts sorted within their state into fifths by the change in the share 100 km
                or more from home, with each fifth's mean growth against the state

Tables written:
  estimates   the three terms for payments, together and one at a time
  traffic     the three terms for car traffic at the district's plazas
  sample      districts used, and the spread of each change
  checks      the checks added after the first run
  leave_out   the primary term without each state
  fifths      growth against the state by fifth of the change in the share far from home

Run from the analysis directory:
    ../.venv/bin/python test_meta_movement.py
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, census_clusters, log_idea, pulse_panel, save_tests
from test_seasonal_leads import district_panel
from test_traffic_all_upi import districts, monthly, monthly_traffic

TERMS = {"d_far": "100 km or more from home", "d_mid": "10 to 100 km from home", "d_near": "within 10 km, not at home"}
SEPTEMBER, OCTOBER, NOVEMBER = 2026 * 12 + 8, 2026 * 12 + 9, 2026 * 12 + 10


def movement():
    """Change on the month before, in percentage points, in each share of residents away from home, by Meta district."""
    d = pd.read_csv(DATA / "meta_movement" / "district_month.csv")
    d = d[d.days.eq(d.days_in_month)].assign(m=lambda x: x.year * 12 + x.month - 1)
    d = d.rename(columns={"share_100km_plus": "far", "share_10_100km": "mid", "share_0_10km": "near"})[["gadm_id", "m", "far", "mid", "near"]]
    before = d.assign(m=d.m + 1).rename(columns={k: k + "_before" for k in ("far", "mid", "near")})
    d = d.merge(before, on=["gadm_id", "m"])
    for k in ("far", "mid", "near"):
        d["d_" + k] = 100 * (d[k] - d[k + "_before"])
    return d[["gadm_id", "m", "d_far", "d_mid", "d_near"]]


def checks(s, u, move, road):
    rows = []
    terms = list(TERMS)

    def add(frame, x, check, shown, absorb=("state",)):
        frame = frame[frame.groupby("state").gadm_id.transform("size") > 1]
        rows.append(Within(frame, "dy", x, absorb=absorb, cluster="state").row(check=check, term_shown=shown, districts=len(frame)))

    rural = district_panel().drop_duplicates("unit").set_index("unit").rural
    labels = u.dropna(subset=["gadm_id"]).assign(area=lambda x: (x.state + "|" + x.pulse_district).map(census_clusters()[1]))[["gadm_id", "area"]].drop_duplicates()
    s = s.merge(labels.assign(rural=labels.area.map(rural)).groupby("gadm_id", as_index=False).rural.mean(), on="gadm_id", how="left")
    level = pd.read_csv(DATA / "meta_movement" / "district_month.csv").query("year == 2026 and month == 9")[["gadm_id", "share_100km_plus", "share_10_100km", "share_0_10km"]]
    c = s.merge(level, on="gadm_id").dropna(subset=["rural"])
    add(c, terms + ["rural", "share_100km_plus", "share_10_100km", "share_0_10km"], "beside rural share and the September level of each share", TERMS["d_far"])
    capped = s.copy()
    for k in ["dy"] + terms:
        capped[k] = capped[k].clip(capped[k].quantile(0.01), capped[k].quantile(0.99))
    add(capped, terms, "growth and changes capped at the 1st and 99th percentiles", TERMS["d_far"])
    add(s.assign(d_away=s.d_far + s.d_mid), ["d_away", "d_near"], "the two farther distances as one term", "10 km or more from home")
    with_plaza = set(road[road.m.eq(OCTOBER)].gadm_id)
    add(s[s.gadm_id.isin(with_plaza)], terms, "districts with a located toll plaza", TERMS["d_far"])
    add(s[~s.gadm_id.isin(with_plaza)], terms, "districts with no located toll plaza", TERMS["d_far"])
    add(s[~s.gadm_id.isin(with_plaza)].assign(d_away=lambda x: x.d_far + x.d_mid), ["d_away", "d_near"], "districts with no located toll plaza", "10 km or more from home")
    t = s.merge(road[road.m.eq(OCTOBER)][["gadm_id", "d_cars", "d_goods"]], on="gadm_id").dropna(subset=["d_cars", "d_goods"])
    add(t, terms + ["d_cars", "d_goods"], "beside car and goods traffic at the district's plazas", TERMS["d_far"])
    add(t, ["d_cars", "d_goods"] + terms, "beside car and goods traffic at the district's plazas", "car traffic")
    later = move[move.m.eq(NOVEMBER)].rename(columns={k: k + "_next" for k in terms}).drop(columns="m")
    n = s.merge(later, on="gadm_id").dropna(subset=[k + "_next" for k in terms])
    add(n, terms + [k + "_next" for k in terms], "beside next month's changes", TERMS["d_far"])
    add(n, ["d_far_next"] + terms + ["d_mid_next", "d_near_next"], "beside next month's changes", "next month's change in the share 100 km or more from home")

    # the district's usual lift of October-December over July-September in PhonePe's own counts, 2023 to 2025
    cross = pd.read_csv(DATA / "meta_movement" / "district_crosswalk.csv")
    cross = cross[cross.has_data][["state", "district", "gadm_id"]]
    pulse = pulse_panel("district").merge(cross, on=["state", "district"])
    q = pulse[pulse.year.between(2023, 2025) & pulse.quarter.isin([3, 4])].groupby(["gadm_id", "year", "quarter"]).transaction_count.sum().unstack("quarter")
    usual = np.log(q[4] / q[3]).groupby("gadm_id").agg(["mean", "size"])
    y = s.merge(usual[usual["size"].eq(3)]["mean"].rename("usual_lift").reset_index(), on="gadm_id")
    add(y, terms + ["usual_lift"], "beside the district's usual October-December lift in PhonePe counts, 2023 to 2025", TERMS["d_far"])
    add(y, ["usual_lift"] + terms, "beside the district's usual October-December lift in PhonePe counts, 2023 to 2025", "the usual lift")
    r = s.dropna(subset=["rural"])
    more = r.rural >= r.groupby("state").rural.transform("median")
    add(r[more], terms, "the more rural half of each state's districts", TERMS["d_far"])
    add(r[~more], terms, "the less rural half of each state's districts", TERMS["d_far"])
    return pd.DataFrame(rows)


def main():
    u, _ = districts()
    cross = pd.read_csv(DATA / "meta_movement" / "district_crosswalk.csv")
    cross = cross[cross.has_data][["state", "district", "gadm_id"]].rename(columns={"district": "pulse_district"})
    u = u.merge(cross, on=["state", "pulse_district"], how="left")
    move = movement()
    a = monthly(u, "gadm_id").rename(columns={"unit": "gadm_id"})
    s = a[a.m.eq(OCTOBER)].merge(move, on=["gadm_id", "m"]).dropna(subset=["dy", *TERMS])
    s = s[s.groupby("state").gadm_id.transform("size") > 1]
    rows = []
    for first, name in TERMS.items():
        rows.append(Within(s, "dy", [first] + [k for k in TERMS if k != first], absorb=("state",), cluster="state").row(wild=True, share_of_residents=name, model="the three together", districts=len(s)))
        rows.append(Within(s, "dy", first, absorb=("state",), cluster="state").row(share_of_residents=name, model="alone", districts=len(s)))
    e = pd.DataFrame(rows)

    # car traffic at the plazas of each Meta district: the polygons its Pulse districts lie in
    where = u.dropna(subset=["gadm_id", "polygon_name"]).assign(polygon=lambda x: x.state + "|" + x.polygon_name)[["state", "polygon", "gadm_id"]].drop_duplicates()
    road = monthly_traffic().rename(columns={"unit": "polygon"}).merge(where, on="polygon")
    road = road[road.m.isin([OCTOBER, NOVEMBER])].groupby(["state", "gadm_id", "m"], as_index=False)[["d_cars", "d_goods"]].mean()
    r = road.merge(move, on=["gadm_id", "m"]).dropna(subset=["d_cars", *TERMS])
    r["st"] = r.state + "|" + r.m.astype(str)
    r = r[r.groupby("st").gadm_id.transform("size") > 1]
    traffic = []
    for outcome, label in (("d_cars", "car traffic"), ("d_goods", "goods traffic")):
        for first, name in TERMS.items():
            traffic.append(Within(r, outcome, [first] + [k for k in TERMS if k != first], absorb=("st",), cluster="state").row(wild=outcome == "d_cars", traffic=label, share_of_residents=name, districts=r.gadm_id.nunique(), months=r.m.nunique()))
    t = pd.DataFrame(traffic)
    sample = pd.DataFrame([{"change": name, "districts": len(s), "mean": s[k].mean(), "sd": s[k].std(), "sd_within_state": (s[k] - s.groupby("state")[k].transform("mean")).std(),
                            "p10": s[k].quantile(0.1), "p90": s[k].quantile(0.9)} for k, name in TERMS.items()])
    c = checks(s, u, move, road)
    out = pd.DataFrame([Within(s[s.state.ne(k)], "dy", list(TERMS), absorb=("state",), cluster="state").row(state_left_out=k) for k in sorted(s.state.unique())])
    g = s.assign(gap=s.dy - s.groupby("state").dy.transform("mean"), far_gap=s.d_far - s.groupby("state").d_far.transform("mean"))
    g["fifth"] = pd.qcut(g.far_gap.rank(method="first"), 5, labels=False) + 1
    fifths = g.groupby("fifth").agg(districts=("gap", "size"), change_in_share_far=("far_gap", "mean"), growth_against_state=("gap", "mean"), se=("gap", "sem"),
                                    share_above_state_average=("gap", lambda v: (v > 0).mean())).reset_index()
    save_tests("meta_movement", estimates=e, traffic=t, sample=sample, checks=c, leave_out=out, fifths=fifths)
    pd.set_option("display.width", 250)
    print(e[["share_of_residents", "model", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "clusters"]].round(4).to_string(index=False))
    print(t[["traffic", "share_of_residents", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "districts", "months", "clusters"]].round(4).to_string(index=False))
    print(sample.round(3).to_string(index=False))
    print(c[["check", "term_shown", "estimate", "ci_low", "ci_high", "p", "n", "clusters"]].round(4).to_string(index=False))
    print("leave one state out:", round(out.estimate.min(), 4), "to", round(out.estimate.max(), 4), "| largest p", round(out.p.max(), 4), "| partial R2", round(far.partial_r2, 4) if "far" in dir() else "")
    print(fifths.round(4).to_string(index=False))
    together = e[e.model.eq("the three together")].set_index("share_of_residents")
    far, near, mid = (together.loc[TERMS[k]] for k in ("d_far", "d_near", "d_mid"))
    cars = t[t.traffic.eq("car traffic")].set_index("share_of_residents")
    log_idea("meta_movement", "A district whose residents are away from home has fewer UPI transactions that month", f"{len(s)} Meta districts (GADM 3.6) with a million UPI transactions a month",
             "October over September 2026, one month", "percent change in all-app UPI transactions for one more percentage point of residents 100 km or more from home, beside the two nearer distances, within state",
             far, "promising" if far.p_wild < 0.05 and far.estimate < 0 else "weak" if far.p_wild < 0.10 and far.estimate < 0 else "opposite of the stated sign" if far.p_wild < 0.05 else "no signal",
             f"log points for a percentage point; within 10 km {near.estimate:.3f} ({near.ci_low:.3f} to {near.ci_high:.3f}); 10 to 100 km {mid.estimate:.3f} ({mid.ci_low:.3f} to {mid.ci_high:.3f}); car traffic at the district's "
             f"plazas on the share 100 km or more away {cars.loc[TERMS['d_far']].estimate:.3f} ({cars.loc[TERMS['d_far']].ci_low:.3f} to {cars.loc[TERMS['d_far']].ci_high:.3f}) and 10 to 100 km "
             f"{cars.loc[TERMS['d_mid']].estimate:.3f} ({cars.loc[TERMS['d_mid']].ci_low:.3f} to {cars.loc[TERMS['d_mid']].ci_high:.3f}); one cross-section, because the source keeps only its last 90 days; with each state left out in turn {out.estimate.min():.3f} to {out.estimate.max():.3f}; checks added after the first run: "
             + "; ".join(f"{r.check}, {r.term_shown}: {r.estimate:.3f} ({r.ci_low:.3f} to {r.ci_high:.3f})" for r in c.itertuples()))


if __name__ == "__main__":
    main()
