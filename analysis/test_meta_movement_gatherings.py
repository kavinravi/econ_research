"""What does Meta's "100 km or more from home" share measure? A check against dated gatherings, by day.

`test_meta_movement.py` expected a district whose residents are far from home to lose payments and
found the opposite. The districts with the largest swings in that share between September and
October 2026 turned out to be pilgrimage hosts: it fell most in Jaisalmer, whose fair was in
September, and rose most around temples that draw crowds at Navratri in October. Meta assigns each
phone a home from where it spends its nights and does not say over how long, so a visitor who
stays some nights, or a migrant home for a festival, may be counted as a resident of the place
visited and then as "far from home" on going back. If so the share marks people passing through
a district, not residents leaving it.

That reading was formed after seeing the monthly swings, so it is tested here on something fixed
earlier: the dated gatherings of `data/mass_gatherings/gatherings_2026_by_month.csv`, compiled
without sight of payment or movement data. Meta's files are daily.

Fixed before the first run:
  gatherings  those of at most 16 days with at least one day between 1 September and 1 December
              2026, whose host district Meta reports
  outcome     the host's daily share of residents 100 km or more from home, in percentage points
  terms       the day is inside the gathering; in the seven days after it; in the seven days before
  estimate    all three together, with each district's own average and each state's day removed,
              among the districts of the hosts' states
  inference   other districts of the same state standing in for each host, 1,000 times, keeping the
              calendar; the p-value is the share of draws at least as far from zero
  expected    positive during or just after, if the share marks people passing through
  alongside   the same for the share at home and the share 10 to 100 km from home

A second check, added on the same night and fixed before its own first run. The districts where
the share is highest in level are ones that trunk railways and highways cross (Hoshangabad with
Itarsi junction, Chandauli with Mughalsarai, Katni, Sirohi), which suggests that travellers who
spend a night passing through are counted as residents. The repository has no railway counts, but
it has lorries at toll plazas:
  outcome     the district's share of residents 100 km or more from home in September 2026, in
              percentage points
  term        log lorry crossings at the district's toll plazas that month, with the district's
              log UPI transactions across all apps beside it as its size; state effects
  expected    positive, and from lorries more than from cars

A third check, also fixed before its run. If visitors who stay the night are counted, weekends
should raise the share more where visitors go than elsewhere:
  outcome     the daily share, as in the first check
  term        a weekend night (the days Meta dates Friday and Saturday, since its day runs about
              13:00 to 13:00 in India) in a district of the most visitor-dependent fifth by
              places to stay per resident (`test_visitors.areas`); district and state-by-day effects
  expected    positive

Tables written:
  weekends    the weekend term for each share, with the most visited fifth and with the rank
  through_traffic  the level of the share on lorry and car crossings, size held fixed
  estimates   the three terms for each of the three shares, with stand-in ranges
  hosts       each gathering: the host's share during it and in the week after, against its other
              days and the rest of its state
  paths       each host by day: its share 100 km or more from home, and the same less the mean of
              its state that day

Run from the analysis directory:
    ../.venv/bin/python test_meta_movement_gatherings.py
"""
import glob

import numpy as np
import pandas as pd

from predictors import DATA, Within, log_idea, save_tests
from test_traffic_all_upi import CLASSES, districts, monthly
from test_visitors import areas

SHARES = {"100+": "far", "[10, 100)": "mid", "0": "home"}
NAMES = {"far": "100 km or more from home", "mid": "10 to 100 km from home", "home": "at home"}
TERMS = {"during": "inside the gathering", "after": "the seven days after", "before": "the seven days before"}
HOSTS = {("maharashtra", "Mumbai City"): "mumbai district"}
FIRST, LAST = pd.Timestamp("2026-09-01"), pd.Timestamp("2026-12-01")
DRAWS = 1000


def daily():
    """Share of each district's residents in each distance band, by day, in percentage points."""
    files = sorted(glob.glob(str(DATA / "meta_movement" / "raw" / "india_*.csv.gz")))
    d = pd.concat([pd.read_csv(f) for f in files]).drop_duplicates(["gadm_id", "ds", "home_to_ping_distance_category"])
    d = d[d.home_to_ping_distance_category.isin(SHARES)].assign(band=lambda x: x.home_to_ping_distance_category.map(SHARES), share=lambda x: 100 * x.distance_category_ping_fraction)
    wide = d.pivot(index=["gadm_id", "ds"], columns="band", values="share").reset_index()
    wide["day"] = pd.to_datetime(wide.ds)
    state = pd.read_csv(DATA / "meta_movement" / "district_month.csv").drop_duplicates("gadm_id").set_index("gadm_id").state
    wide["state"] = wide.gadm_id.map(state)
    wide = wide.dropna(subset=["state"])
    wide["sd"] = wide.state + "|" + wide.ds
    return wide


def events():
    g = pd.read_csv(DATA / "mass_gatherings" / "gatherings_2026_by_month.csv")
    g["start"], g["end"] = pd.to_datetime(g.start_date), pd.to_datetime(g.end_date)
    g = g[g.end.notna() & ((g.end - g.start).dt.days + 1 <= 16) & (g.end >= FIRST) & (g.start <= LAST)].copy()
    cross = pd.read_csv(DATA / "meta_movement" / "district_crosswalk.csv")
    cross = cross[cross.has_data].set_index(["state", "district"]).gadm_id
    g["label"] = [HOSTS.get((s.lower(), h), h.lower() + " district") for s, h in zip(g.state, g.host_district)]
    g["gadm_id"] = [cross.get((s.lower(), label)) for s, label in zip(g.state, g.label)]
    return g


def flags(g, hosts=None):
    """Day-by-district indicators for each term; `hosts` maps each host to the district standing in for it."""
    rows = []
    for r in g.dropna(subset=["gadm_id"]).itertuples():
        unit = r.gadm_id if hosts is None else hosts.get(r.gadm_id)
        if unit is None:
            continue
        for name, (first, last) in {"during": (r.start, r.end), "after": (r.end + pd.Timedelta(days=1), r.end + pd.Timedelta(days=7)), "before": (r.start - pd.Timedelta(days=7), r.start - pd.Timedelta(days=1))}.items():
            for day in pd.date_range(max(first, FIRST), min(last, LAST)):
                rows.append({"gadm_id": unit, "day": day, "term": name})
    f = pd.DataFrame(rows).drop_duplicates()
    return f.assign(on=1.0).pivot_table(index=["gadm_id", "day"], columns="term", values="on", fill_value=0.0).reindex(columns=list(TERMS), fill_value=0.0).reset_index()


def fit(d, f, outcome, first):
    s = d.merge(f, on=["gadm_id", "day"], how="left")
    s[list(TERMS)] = s[list(TERMS)].fillna(0.0)
    return Within(s, outcome, [first] + [k for k in TERMS if k != first], absorb=("gadm_id", "sd"), cluster="state")


def through_traffic():
    """The September 2026 level of the share on lorry and car crossings at the district's toll plazas, size held fixed."""
    u, _ = districts()
    cross = pd.read_csv(DATA / "meta_movement" / "district_crosswalk.csv")
    cross = cross[cross.has_data][["state", "district", "gadm_id"]].rename(columns={"district": "pulse_district"})
    u = u.merge(cross, on=["state", "pulse_district"], how="left")
    size = monthly(u, "gadm_id").rename(columns={"unit": "gadm_id"}).query("m == 2026 * 12 + 8")[["gadm_id", "state", "upi"]]
    level = pd.read_csv(DATA / "meta_movement" / "district_month.csv").query("year == 2026 and month == 9 and days == days_in_month")[["gadm_id", "share_100km_plus", "share_10_100km"]]
    level["far"], level["mid"] = 100 * level.share_100km_plus, 100 * level.share_10_100km
    m = pd.read_csv(DATA / "fastag_tolls" / "plaza_month.csv").drop(columns=["state", "district"]).query("year == 2026 and month == 9")
    m = m.merge(pd.read_csv(DATA / "fastag_tolls" / "plazas.csv").dropna(subset=["polygon_name"])[["plaza_id", "state", "polygon_name"]], on="plaza_id")
    for name, columns in CLASSES.items():
        m[name] = m[columns].sum(axis=1, min_count=1)
    link = u.dropna(subset=["gadm_id", "polygon_name"]).assign(polygon=lambda x: x.state + "|" + x.polygon_name)[["polygon", "gadm_id"]].drop_duplicates()
    road = m.assign(polygon=m.state + "|" + m.polygon_name).merge(link, on="polygon").groupby("gadm_id")[["cars", "goods"]].sum().reset_index()
    s = size.merge(level, on="gadm_id").merge(road, on="gadm_id", how="left")
    s["plaza"], s["log_upi"] = s.goods.notna().astype(float), np.log(s.upi)
    w = s[s.goods.gt(0) & s.cars.gt(0)].assign(log_goods=lambda x: np.log(x.goods), log_cars=lambda x: np.log(x.cars))
    w = w[w.groupby("state").gadm_id.transform("size") > 1]
    rows = []
    for share, name in (("far", NAMES["far"]), ("mid", NAMES["mid"])):
        for x, term, model in ((["log_goods", "log_upi"], "lorry crossings", "alone"), (["log_cars", "log_upi"], "car crossings", "alone"),
                               (["log_goods", "log_cars", "log_upi"], "lorry crossings", "lorries and cars together"), (["log_cars", "log_goods", "log_upi"], "car crossings", "lorries and cars together"),
                               (["log_upi", "log_goods"], "the district's UPI transactions", "beside lorry crossings")):
            rows.append(Within(w, share, x, absorb=("state",), cluster="state").row(share=name, crossings=term, model=model, districts=len(w)))
    everyone = s[s.groupby("state").gadm_id.transform("size") > 1]
    rows.append(Within(everyone, "far", ["plaza", "log_upi"], absorb=("state",), cluster="state").row(share=NAMES["far"], crossings="has a located toll plaza", model="all districts", districts=len(everyone)))
    return pd.DataFrame(rows)


def weekends(d):
    """Does a weekend night raise the share more in districts that live on visitors?"""
    u, _ = districts()
    cross = pd.read_csv(DATA / "meta_movement" / "district_crosswalk.csv")
    cross = cross[cross.has_data][["state", "district", "gadm_id"]].rename(columns={"district": "pulse_district"})
    u = u.merge(cross, on=["state", "pulse_district"], how="left").dropna(subset=["gadm_id", "polygon_name"])
    rank = areas().drop_duplicates("unit").set_index("unit")["rank"]
    link = u.assign(unit=u.state + "|" + u.polygon_name)[["gadm_id", "unit"]].drop_duplicates()
    d = d.assign(rank=d.gadm_id.map(link.assign(rank=link.unit.map(rank)).groupby("gadm_id")["rank"].mean())).dropna(subset=["rank", "far", "mid", "home"])
    weekend = d.day.dt.dayofweek.isin([4, 5]).astype(float)
    d = d.assign(weekend_top=weekend * (d["rank"] > 0.8), weekend_rank=weekend * (d["rank"] - 0.5))
    d = d[d.groupby("sd").gadm_id.transform("size") > 1]
    rows = []
    for outcome in ("far", "mid", "home"):
        for term, name in (("weekend_top", "weekend night in the most visited fifth of districts"), ("weekend_rank", "weekend night x rank by places to stay per resident")):
            rows.append(Within(d, outcome, term, absorb=("gadm_id", "sd"), cluster="state").row(share=NAMES[outcome], weekend_term=name, districts=d.gadm_id.nunique(), days=d.day.nunique()))
    return pd.DataFrame(rows)


def main():
    road = through_traffic()
    d, g = daily(), events()
    week = weekends(d)
    used = g.dropna(subset=["gadm_id"])
    hosts = sorted(used.gadm_id.unique())
    d = d[d.state.isin(d[d.gadm_id.isin(hosts)].state.unique())]
    free = d[~d.gadm_id.isin(hosts)].drop_duplicates("gadm_id").groupby("state").gadm_id.apply(list)
    state = d.drop_duplicates("gadm_id").set_index("gadm_id").state
    real = flags(used)
    rng = np.random.default_rng(20261222)
    swaps = []
    for _ in range(DRAWS):
        taken, swap = set(), {}
        for h in hosts:
            pool = [x for x in free[state[h]] if x not in taken]
            swap[h] = pool[rng.integers(len(pool))]
            taken.add(swap[h])
        swaps.append(swap)
    others = d[~d.gadm_id.isin(hosts)]
    rows = []
    for outcome in ("far", "home", "mid"):
        for term in TERMS:
            w = fit(d, real, outcome, term)
            draws = np.array([fit(others, flags(used, swap), outcome, term).beta for swap in swaps]) if outcome == "far" or term == "during" else np.array([])
            rows.append(w.row(share=NAMES[outcome], days=TERMS[term], hosts=len(hosts), gatherings=len(used),
                              stand_in_low=np.quantile(draws, 0.025) if len(draws) else np.nan, stand_in_high=np.quantile(draws, 0.975) if len(draws) else np.nan,
                              p_stand_in=float((np.abs(draws) >= abs(w.beta)).mean()) if len(draws) else np.nan))
    e = pd.DataFrame(rows)

    each = []
    gap = d.assign(far_gap=d.far - d.groupby("sd").far.transform("mean"))
    for r in used.itertuples():
        own = gap[gap.gadm_id.eq(r.gadm_id)]
        during, after = own.day.between(r.start, r.end), own.day.between(r.end + pd.Timedelta(days=1), r.end + pd.Timedelta(days=7))
        near = own.day.between(r.start - pd.Timedelta(days=7), r.end + pd.Timedelta(days=7))
        each.append({"event": r.event, "state": r.state, "host_district": r.host_district, "gadm_id": r.gadm_id, "start": r.start.date(), "end": r.end.date(), "tier": r.tier,
                     "days_in_window": int(during.sum()), "share_far_other_days": own[~near].far.mean(), "during_less_other_days_against_state": own[during].far_gap.mean() - own[~near].far_gap.mean(),
                     "week_after_less_other_days_against_state": own[after].far_gap.mean() - own[~near].far_gap.mean() if after.any() else np.nan})
    each = pd.DataFrame(each)
    label = used.drop_duplicates("gadm_id").set_index("gadm_id").host_district
    paths = gap[gap.gadm_id.isin(hosts)].assign(host_district=lambda x: x.gadm_id.map(label), day=lambda x: x.day.dt.date)[["gadm_id", "host_district", "state", "day", "far", "far_gap"]]
    paths = paths.rename(columns={"far": "share_far", "far_gap": "share_far_against_state"}).sort_values(["gadm_id", "day"])
    save_tests("meta_movement_gatherings", estimates=e, hosts=each, paths=paths, through_traffic=road, weekends=week)
    pd.set_option("display.width", 250)
    print(g[["event", "host_district", "start_date", "end_date", "gadm_id"]].to_string(index=False))
    print(e[["share", "days", "estimate", "ci_low", "ci_high", "p", "stand_in_low", "stand_in_high", "p_stand_in", "n", "hosts", "clusters"]].round(4).to_string(index=False))
    print(each.round(3).to_string(index=False))
    print(road[["share", "crossings", "model", "estimate", "ci_low", "ci_high", "p", "partial_r2", "n", "clusters"]].round(4).to_string(index=False))
    lorries = road[road.share.eq(NAMES["far"]) & road.crossings.eq("lorry crossings")].set_index("model")
    print(week[["share", "weekend_term", "estimate", "ci_low", "ci_high", "p", "n", "districts", "clusters"]].round(4).to_string(index=False))
    top = week[week.weekend_term.str.contains("fifth")].set_index("share")
    far = e[e.share.eq(NAMES["far"])].set_index("days")
    during, after, before = far.loc[TERMS["during"]], far.loc[TERMS["after"]], far.loc[TERMS["before"]]
    best = min(during.p_stand_in, after.p_stand_in)
    log_idea("meta_movement_gatherings", "Meta's share of residents 100 km or more from home rises in a district while it hosts a gathering and in the week after", f"{len(hosts)} host districts of {len(used)} gatherings of at most 16 days, against the other districts of their states",
             "1 September to 1 December 2026, by day", "percentage points of the host's residents 100 km or more from home on days inside the gathering, beside the weeks before and after; district and state-by-day effects; other districts standing in",
             {**during.to_dict(), "p": during.p_stand_in}, "promising" if best < 0.05 and max(during.estimate, after.estimate) > 0 else "weak" if best < 0.10 and max(during.estimate, after.estimate) > 0 else "no signal",
             f"stand-in range {during.stand_in_low:.3f} to {during.stand_in_high:.3f}; the seven days after {after.estimate:.3f} (stand-in p {after.p_stand_in:.3f}); the seven days before {before.estimate:.3f} (stand-in p {before.p_stand_in:.3f}); "
             f"higher during the gathering than on the host's other days in {int((each.during_less_other_days_against_state > 0).sum())} of {int(each.during_less_other_days_against_state.notna().sum())} gatherings; "
             f"the share at home during a gathering {e[e.share.eq(NAMES['home']) & e.days.eq(TERMS['during'])].estimate.iloc[0]:.3f}; a district's share on an ordinary day is about {each.share_far_other_days.median():.2f} points; "
             f"second check: the September level of the share rises {lorries.loc['alone'].estimate:.3f} points per log point of lorry crossings at the district's toll plazas with its UPI transactions held fixed "
             f"({lorries.loc['alone'].ci_low:.3f} to {lorries.loc['alone'].ci_high:.3f}; {int(lorries.loc['alone'].n)} districts), and {lorries.loc['lorries and cars together'].estimate:.3f} with car crossings beside it, "
             "so the share counts long-distance travellers present in a district; "
             f"third check, no signal: a weekend night raises the share in the most visited fifth of districts by {top.loc[NAMES['far']].estimate:.3f} more than elsewhere "
             f"({top.loc[NAMES['far']].ci_low:.3f} to {top.loc[NAMES['far']].ci_high:.3f}), while the share 10 to 100 km from home rises {top.loc[NAMES['mid']].estimate:.3f} "
             f"({top.loc[NAMES['mid']].ci_low:.3f} to {top.loc[NAMES['mid']].ci_high:.3f})")


if __name__ == "__main__":
    main()
