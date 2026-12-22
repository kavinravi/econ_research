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

Tables written:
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


def main():
    d, g = daily(), events()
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
    save_tests("meta_movement_gatherings", estimates=e, hosts=each, paths=paths)
    pd.set_option("display.width", 250)
    print(g[["event", "host_district", "start_date", "end_date", "gadm_id"]].to_string(index=False))
    print(e[["share", "days", "estimate", "ci_low", "ci_high", "p", "stand_in_low", "stand_in_high", "p_stand_in", "n", "hosts", "clusters"]].round(4).to_string(index=False))
    print(each.round(3).to_string(index=False))
    far = e[e.share.eq(NAMES["far"])].set_index("days")
    during, after, before = far.loc[TERMS["during"]], far.loc[TERMS["after"]], far.loc[TERMS["before"]]
    best = min(during.p_stand_in, after.p_stand_in)
    log_idea("meta_movement_gatherings", "Meta's share of residents 100 km or more from home rises in a district while it hosts a gathering and in the week after", f"{len(hosts)} host districts of {len(used)} gatherings of at most 16 days, against the other districts of their states",
             "1 September to 1 December 2026, by day", "percentage points of the host's residents 100 km or more from home on days inside the gathering, beside the weeks before and after; district and state-by-day effects; other districts standing in",
             {**during.to_dict(), "p": during.p_stand_in}, "promising" if best < 0.05 and max(during.estimate, after.estimate) > 0 else "weak" if best < 0.10 and max(during.estimate, after.estimate) > 0 else "no signal",
             f"stand-in range {during.stand_in_low:.3f} to {during.stand_in_high:.3f}; the seven days after {after.estimate:.3f} (stand-in p {after.p_stand_in:.3f}); the seven days before {before.estimate:.3f} (stand-in p {before.p_stand_in:.3f}); "
             f"higher during the gathering than on the host's other days in {int((each.during_less_other_days_against_state > 0).sum())} of {int(each.during_less_other_days_against_state.notna().sum())} gatherings; "
             f"the share at home during a gathering {e[e.share.eq(NAMES['home']) & e.days.eq(TERMS['during'])].estimate.iloc[0]:.3f}; a district's share on an ordinary day is about {each.share_far_other_days.median():.2f} points")


if __name__ == "__main__":
    main()
