"""Can series that exist for every district sharpen the early read where there is no toll plaza?

The rule on record (`forecast_next_quarter.py`) ranks the districts of a state by the rural
season and by two months of car traffic, but fewer than half of the district areas have a
located toll plaza; the rest rest on the season alone. Two other series cover nearly every
district and are public before PhonePe posts a quarter:

    two-wheelers registered   VAHAN, by transport office and month; the quarter's first two
                              months are known by the quarter's end
    phones present            devices running an Ookla Speedtest, by quarter; Ookla posted the
                              last seven quarters 3 to 50 days after each ended, PhonePe about 60

This script adds them to the rule exactly as car traffic enters it (growth less the average of
the state's areas, zero where missing), refits on the eight quarters before each quarter from
2024 Q1, predicts, and compares. Nothing from the quarter being forecast is used. The question
was fixed before the first run: does the wider rule explain more, above all in areas without a
plaza? Transaction counts only.

`beside_own_season` then asks how much of this is only each district repeating its own year:
the same rules with one more term, the district's gap to its state in the same quarter a year
before. That term is a control and a yardstick, not a finding: it says nothing about why a
district's season exists.

One rule was added after the first run, and is marked as such in the tables. Phones present
helped in the hill and pilgrimage states and hurt elsewhere, which is what `test_visitors.py`
had already found: phones go with payments in the most visitor-dependent fifth of districts
and hardly at all in the rest. The added rule lets phones speak only in that fifth (places to
stay per resident, OpenStreetMap, the same measure and the same cut as in that test).

Run from the analysis directory:
    ../.venv/bin/python test_early_read_wider.py
"""

import numpy as np
import pandas as pd

from forecast_next_quarter import SEASON, panel as rule_panel, predict, score
from predictors import DATA, census_clusters, log_idea, save_tests
from test_seasonal_leads import phones

RULES = {"rural season only": SEASON, "rural season and two months of car traffic": SEASON + ["cars_gap"], "rural season and two months of two-wheeler registrations": SEASON + ["bikes_gap"],
         "rural season and phones present": SEASON + ["phones_gap"], "rural season, car traffic and two-wheelers": SEASON + ["cars_gap", "bikes_gap"],
         "rural season, car traffic, two-wheelers and phones": SEASON + ["cars_gap", "bikes_gap", "phones_gap"],
         "rural season, car traffic, two-wheelers, and phones in the most visited fifth (added after the first run)": SEASON + ["cars_gap", "bikes_gap", "phones_visited_gap"],
         "rural season, and phones in the most visited fifth (added after the first run)": SEASON + ["phones_visited_gap"]}
VISITED = "rural season, car traffic, two-wheelers, and phones in the most visited fifth (added after the first run)"
ON_RECORD, WIDEST, BY_QUARTER_END = "rural season and two months of car traffic", "rural season, car traffic, two-wheelers and phones", "rural season, car traffic and two-wheelers"


def two_wheelers():
    """Log growth of two-wheelers registered per month in a quarter's first two months over the three months of the quarter before, by census area."""
    v = pd.read_csv(DATA / "vahan_registrations" / "district_month.csv")
    v["unit"] = (v.state + "|" + v.district).map(census_clusters()[1])
    m = v.dropna(subset=["unit"]).groupby(["unit", "year", "month"], as_index=False).registrations_two_wheeler.sum()
    m["t"], m["month_of_quarter"] = m.year * 4 + (m.month - 1) // 3, (m.month - 1) % 3 + 1
    now = m[m.month_of_quarter <= 2].groupby(["unit", "t"]).agg(n=("month", "nunique"), now=("registrations_two_wheeler", "sum")).reset_index()
    then = m.groupby(["unit", "t"]).agg(n_before=("month", "nunique"), before=("registrations_two_wheeler", "sum")).reset_index()
    s = now[now.n.eq(2) & now.now.gt(0)].merge(then[then.n_before.eq(3) & then.before.gt(0)].assign(t=lambda d: d.t + 1), on=["unit", "t"])
    return s.assign(bikes=np.log((s.now / 2) / (s.before / 3)).clip(-1, 1))[["unit", "t", "bikes"]]


def most_visited():
    """Census areas in the top fifth by places to stay per resident."""
    areas = census_clusters()[1]
    lodging = pd.read_csv(DATA / "osm_lodging" / "district.csv")[["state", "district", "polygon_name", "lodging"]]
    people = pd.read_csv(DATA / "population" / "india_district_census_2011.csv")[["state", "district", "population_2011"]]
    for table in (lodging, people):
        table["unit"] = (table.state + "|" + table.district).map(areas)
    beds = lodging.dropna(subset=["unit"]).drop_duplicates(["unit", "state", "polygon_name"]).groupby("unit").lodging.sum()
    per_resident = (beds / people.dropna(subset=["unit"]).groupby("unit").population_2011.sum()).dropna()
    return set(per_resident[per_resident.rank(pct=True) > 0.8].index)


def panel():
    d, last = rule_panel()
    d = d.merge(two_wheelers(), on=["unit", "t"], how="left").merge(phones(), on=["unit", "year", "quarter"], how="left").sort_values(["unit", "t"], ignore_index=True)
    d["phones"] = (d.log_phones - d.groupby("unit").log_phones.shift(1)).where(d.t - d.groupby("unit").t.shift(1) == 1).clip(-1, 1)
    group = d.state + "|" + d.t.astype(str)
    for name in ("bikes", "phones"):
        d[f"{name}_gap"] = (d[name] - d[name].groupby(group).transform("mean")).fillna(0.0)
    d["visited"] = d.unit.isin(most_visited())
    d["phones_visited_gap"] = d.phones_gap * d.visited
    return d, last


def backtest(d, last, first=2024 * 4):
    kept = {name: pd.concat([predict(d, t, terms)[0].dropna(subset=["gap"]) for t in range(first, last + 1)]) for name, terms in RULES.items()}
    groups = {"all": lambda e: e, "with a located toll plaza that quarter": lambda e: e[e.cars.notna()], "without a toll plaza that quarter": lambda e: e[e.cars.isna()],
              "most visited fifth": lambda e: e[e.visited], "the other four fifths": lambda e: e[~e.visited]}
    rows = [{"rule": name, "areas": label, "with_two_wheelers": int(pick(e).bikes.notna().sum()), "with_phones": int(pick(e).phones.notna().sum()), **score(pick(e))} for name, e in kept.items() for label, pick in groups.items()]
    return pd.DataFrame(rows), kept, groups


OWN_ALONE = "the district's own gap a year before, alone"
PAIRS = ((WIDEST, ON_RECORD), (VISITED, ON_RECORD), (VISITED, BY_QUARTER_END), (BY_QUARTER_END, ON_RECORD), ("rural season and two months of two-wheeler registrations", "rural season only"),
         ("rural season and phones present", "rural season only"), (WIDEST, "rural season only"))


def gains(kept, groups, pairs=PAIRS, draws=1999):
    """Share explained by one rule less another's, with an interval and a one-sided p from resampling states."""
    rows = []
    for wide, narrow in pairs:
        for label, pick in groups.items():
            a, b = pick(kept[wide]), pick(kept[narrow])
            by = pd.DataFrame({"state": a.state.to_numpy(), "e0": a.gap.to_numpy() ** 2, "wide": (a.gap - a.predicted).to_numpy() ** 2, "narrow": (b.gap - b.predicted).to_numpy() ** 2}).groupby("state").sum()
            picks = np.random.default_rng(0).integers(len(by), size=(draws, len(by)))
            e0, w, n = (by[c].to_numpy()[picks].sum(axis=1) for c in ("e0", "wide", "narrow"))
            diff = (n - w) / e0
            rows.append({"rule": wide, "against": narrow, "areas": label, "gain_in_share_explained": (by.narrow.sum() - by.wide.sum()) / by.e0.sum(), "gain_low": np.quantile(diff, 0.025), "gain_high": np.quantile(diff, 0.975),
                         "p_no_gain": (diff <= 0).mean(), "states_gaining": int((by.wide < by.narrow).sum()), "states": len(by), "areas_x_quarters": len(a)})
    return pd.DataFrame(rows)


def beside_own_season(d, last, groups, first=2024 * 4):
    """The same rules with the district's own gap to its state in the same quarter a year before alongside."""
    d = d.merge(d[["unit", "t", "gap"]].assign(t=d.t + 4).rename(columns={"gap": "own_season"}), on=["unit", "t"], how="left")
    d["own_season"] = d.own_season.fillna(0.0)
    own = ["own_season"]
    rules = {OWN_ALONE: own, "rural season and own gap a year before": SEASON + own, "with two months of car traffic": SEASON + own + ["cars_gap"],
             "with two months of two-wheeler registrations": SEASON + own + ["bikes_gap"], "with phones in the most visited fifth": SEASON + own + ["phones_visited_gap"],
             "with car traffic and two-wheelers": SEASON + own + ["cars_gap", "bikes_gap"], "with car traffic, two-wheelers, and phones in the most visited fifth": SEASON + own + ["cars_gap", "bikes_gap", "phones_visited_gap"]}
    kept = {name: pd.concat([predict(d, t, terms)[0].dropna(subset=["gap"]) for t in range(first, last + 1)]) for name, terms in rules.items()}
    scores = pd.DataFrame([{"rule": name, "areas": label, **score(pick(e))} for name, e in kept.items() for label, pick in groups.items()])
    base = "rural season and own gap a year before"
    return scores, gains(kept, groups, pairs=[(name, base) for name in list(rules)[2:]])


def by_quarter(kept):
    rows = []
    for name in (ON_RECORD, BY_QUARTER_END, WIDEST, VISITED):
        for t, part in kept[name].groupby("t"):
            s = score(part, draws=1)
            rows.append({"rule": name, "quarter": f"{t // 4} Q{t % 4 + 1}", "share_explained": s["share_explained"], "correlation": s["correlation"]})
    return pd.DataFrame(rows)


def main():
    d, last = panel()
    scores, kept, groups = backtest(d, last)
    g, quarters = gains(kept, groups), by_quarter(kept)
    slopes = pd.DataFrame([{"forecast_of": f"{t // 4} Q{t % 4 + 1}", **predict(d, t, RULES[WIDEST])[1]} for t in range(2024 * 4, last + 1)])
    own_scores, own_gains = beside_own_season(d, last, groups)
    save_tests("early_read_wider", backtest=scores, gains=g, by_quarter=quarters, slopes=slopes, own_season=own_scores, own_season_gains=own_gains)
    print(own_scores.pivot(index="rule", columns="areas", values="share_explained").round(3).to_string())
    print(own_gains[["rule", "areas", "gain_in_share_explained", "gain_low", "gain_high", "p_no_gain", "states_gaining", "states"]].round(4).to_string(index=False))
    pd.set_option("display.width", 250)
    print(scores.round(4).to_string(index=False))
    print(g.round(4).to_string(index=False))
    print(quarters.assign(rule=quarters.rule.str[-40:]).pivot(index="quarter", columns="rule", values="share_explained").round(3).to_string())
    states = pd.DataFrame({"state": kept[VISITED].state.to_numpy(), "all": kept[VISITED].gap.to_numpy() ** 2, **{name[-40:]: (kept[name].gap - kept[name].predicted).to_numpy() ** 2 for name in (ON_RECORD, WIDEST, VISITED)}}).groupby("state").sum()
    print((1 - states.drop(columns="all").div(states["all"], axis=0)).assign(weight=states["all"] / states["all"].sum()).sort_values("weight", ascending=False).head(16).round(3).to_string())
    print(slopes.round(3).to_string(index=False))
    main_gain = g[g.rule.eq(WIDEST) & g.against.eq(ON_RECORD) & g.areas.eq("all")].iloc[0]
    none = g[g.rule.eq(WIDEST) & g.against.eq("rural season only") & g.areas.eq("without a toll plaza that quarter")].iloc[0]
    visited = g[g.rule.eq(VISITED) & g.against.eq(ON_RECORD) & g.areas.eq("all")].iloc[0]
    bikes = g[g.rule.eq(BY_QUARTER_END) & g.against.eq(ON_RECORD) & g.areas.eq("all")].iloc[0]
    own = own_scores.set_index(["rule", "areas"]).share_explained
    beyond = own_gains[own_gains.rule.eq("with car traffic, two-wheelers, and phones in the most visited fifth") & own_gains.areas.eq("all")].iloc[0]
    s = scores.set_index(["rule", "areas"]).share_explained
    row = {"estimate": main_gain.gain_in_share_explained, "ci_low": main_gain.gain_low, "ci_high": main_gain.gain_high, "p": main_gain.p_no_gain, "n": int(main_gain.areas_x_quarters), "clusters": int(main_gain.states)}
    log_idea("early_read_wider", "two-wheeler registrations and phones present, which exist for every district, sharpen the early read of which districts grow faster than their state",
             f"{d.unit.nunique()} district areas x quarter", f"2024 Q1-{last // 4} Q{last % 4 + 1}, each rule fitted on the eight quarters before",
             "gain in the share of differences in growth between districts of a state explained, wider rule (rural season, two months of car traffic, two months of two-wheelers, phones present) less the rule on record; states resampled",
             row, "promising" if main_gain.p_no_gain < 0.05 else "weak" if main_gain.p_no_gain < 0.10 else "no signal",
             f"all areas {s[(ON_RECORD, 'all')]:.1%} to {s[(WIDEST, 'all')]:.1%}; areas with no plaza {s[('rural season only', 'without a toll plaza that quarter')]:.1%} to {s[(WIDEST, 'without a toll plaza that quarter')]:.1%} "
             f"(gain {none.gain_in_share_explained:.1%}, {none.gain_low:.1%} to {none.gain_high:.1%}); two-wheelers alone add {bikes.gain_in_share_explained:.1%} ({bikes.gain_low:.1%} to {bikes.gain_high:.1%}); "
             f"phones only in the most visited fifth (added after the first run): {s[(VISITED, 'all')]:.1%}, gain {visited.gain_in_share_explained:.1%} ({visited.gain_low:.1%} to {visited.gain_high:.1%}); "
             f"a district's own gap a year before explains {own[(OWN_ALONE, "all")]:.1%} alone, and the three series add {beyond.gain_in_share_explained:.1%} "
             f"({beyond.gain_low:.1%} to {beyond.gain_high:.1%}) beside it; the mirror of the VAHAN dashboard used here stopped in September 2026",
             holdout_r2=s[(WIDEST, "all")])


if __name__ == "__main__":
    main()
