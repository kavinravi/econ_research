"""When does car traffic tell you about a district's payments, and how early?

The toll reports come out monthly, two to six weeks after a month ends; PhonePe's quarterly
figures came out two months after the quarter (2026 Q3 was posted on 30 November 2026).

  lags             Traffic growth two quarters and one quarter earlier, in the same quarter, and
                   one and two quarters later, in one regression. A link that sat in earlier
                   quarters would be a forecast; one in later quarters would mean payments lead
                   traffic or both follow a slower trend.
  partial_quarter  How much of the link is already visible from the first month, or the first two
                   months, of the quarter (each compared with the monthly average of the quarter
                   before, on plazas that reported in both).
  momentum         Does traffic in the last month of a quarter, against that quarter's first two
                   months, say anything about the next quarter's payments?
  real_time_rule   The later-years test for a rule that could be run before the quarter ends:
                   the rural season and the first two months of car traffic.
  year_ahead       Does traffic in the same calendar quarter a year earlier, which is known a
                   year ahead, tell this year's payments?

Districts are compared within a state and quarter, as in `test_fastag_tolls.py`.
"""
import numpy as np
import pandas as pd

import test_fastag_tolls as tolls
from predictors import DATA, Within, census_clusters, change, holdout_tests, log_idea, save_tests
from test_seasonal_leads import SEASON, district_panel as seasonal_panel

WAYS = ((("st",), "quarter on quarter"), (("st", "us"), "quarter on quarter, own seasonal pattern removed"))
PARTS = {"first month of the quarter": (1,), "first two months of the quarter": (1, 2), "all three months": (1, 2, 3), "last month alone": (3,)}


def usable(s, cols):
    s = s.dropna(subset=cols)
    return s[s.groupby("st").unit.transform("size") > 1]


def lags(g):
    g = g.copy()
    names = {2: "two quarters earlier", 1: "one quarter earlier", 0: "same quarter", -1: "one quarter later", -2: "two quarters later"}
    for k in names:
        moved = g[["unit", "t", "cars_1"]].assign(t=g.t + k).rename(columns={"cars_1": f"cars_shift_{k}"})
        g = g.merge(moved, on=["unit", "t"], how="left")
    cols = [f"cars_shift_{k}" for k in names]
    s = usable(g, ["dy"] + cols)
    rows = []
    for absorb, how in WAYS:
        for k, name in names.items():
            first = f"cars_shift_{k}"
            rows.append(Within(s, "dy", [first] + [c for c in cols if c != first], absorb=absorb).row(wild=True, traffic=name, change=how, model="all five together", areas=s.unit.nunique()))
    return pd.DataFrame(rows)


def monthly_cars(by="polygon"):
    m = pd.read_csv(DATA / "fastag_tolls" / "plaza_month.csv").drop(columns=["state", "district"])
    where = pd.read_csv(DATA / "fastag_tolls" / "plazas.csv").dropna(subset=["polygon_name"])[["plaza_id", "state", "district", "polygon_name"]]
    m = m.merge(where, on="plaza_id")
    m["unit"] = m.state + "|" + m.polygon_name if by == "polygon" else (m.state + "|" + m.district).map(census_clusters()[1])
    m["t"], m["month_of_quarter"], m["cars"] = m.year * 4 + (m.month - 1) // 3, (m.month - 1) % 3 + 1, m.car_jeep_transactions
    return m[m.cars.gt(0) & m.unit.notna()][["plaza_id", "unit", "t", "month_of_quarter", "cars"]]


def part_growth(m, months, base=(1, 2, 3), shift=1):
    """Log growth of cars per month in `months` of quarter t over `base` months of quarter t - shift, on plazas reporting all of both."""
    now = m[m.month_of_quarter.isin(months)].groupby(["plaza_id", "unit", "t"]).agg(n=("month_of_quarter", "nunique"), cars=("cars", "sum")).reset_index()
    then = m[m.month_of_quarter.isin(base)].groupby(["plaza_id", "t"]).agg(n_before=("month_of_quarter", "nunique"), before=("cars", "sum")).reset_index()
    now, then = now[now.n.eq(len(months))], then[then.n_before.eq(len(base))].assign(t=lambda d: d.t + shift)
    s = now.merge(then, on=["plaza_id", "t"]).groupby(["unit", "t"]).agg(cars=("cars", "sum"), before=("before", "sum"))
    return np.log((s.cars / len(months)) / (s.before / len(base))).rename("part").reset_index()


def partial_quarter(g, m):
    rows = []
    for name, months in PARTS.items():
        s = usable(g.merge(part_growth(m, months), on=["unit", "t"], how="left"), ["dy", "part"])
        for absorb, how in WAYS:
            rows.append(Within(s, "dy", "part", absorb=absorb).row(wild=True, traffic=name, change=how, areas=s.unit.nunique()))
    t = pd.DataFrame(rows)
    whole = t[t.traffic.eq("all three months")].set_index("change").partial_r2
    t["share_of_full_quarter_fit"] = t.partial_r2 / t.change.map(whole)
    return t


def momentum(g, m):
    exit_pace = part_growth(m, (3,), base=(1, 2), shift=0).rename(columns={"part": "exit_pace"})
    exit_pace["t"] += 1  # known when the next quarter begins
    s = usable(g.merge(exit_pace, on=["unit", "t"], how="left"), ["dy", "exit_pace"])
    return pd.DataFrame([Within(s, "dy", "exit_pace", absorb=absorb).row(wild=True, traffic="last month of the previous quarter against its first two months", change=how, areas=s.unit.nunique()) for absorb, how in WAYS])


def chained(d, growth, name):
    """A level whose one-quarter change is `growth`, so that `holdout_tests` can take its own changes; it stops at the first gap."""
    started = d[growth].notna().groupby(d.unit).cummax()
    broken = (started & d[growth].isna()).groupby(d.unit).cummax()
    d[name] = d[growth].where(~broken).groupby(d.unit).cumsum().where(started & ~broken)
    d.loc[d.t.eq(d.unit.map(d[started].groupby("unit").t.min() - 1)), name] = 0.0
    return d


def real_time_rule():
    """A rule that could have been run before each quarter ended: the rural season (known in advance) and two months of car traffic.

    Fitted on the two years before and scored on 2024-2026, on the census areas of
    `test_seasonal_leads.py`, like `test_fastag_tolls.beside_the_seasonal_rule`.
    """
    d = tolls.with_traffic(seasonal_panel(), tolls.plaza_quarters(by="census area"))
    m = monthly_cars(by="census area")
    d = d.merge(part_growth(m, (1, 2)).rename(columns={"part": "two_months"}), on=["unit", "t"], how="left").sort_values(["unit", "t"], ignore_index=True)
    d = chained(d, "two_months", "log_cars_two_months")
    complete = pd.concat([change(d, c, 1) for c in ("log_count", "log_toll_cars", "log_cars_two_months")], axis=1).notna().all(axis=1)
    rules = (("rural share x calendar quarter (known in advance)", SEASON), ("first two months of car traffic", ["log_cars_two_months"]),
             ("rural share x calendar quarter, and the first two months of car traffic", SEASON + ["log_cars_two_months"]), ("rural share x calendar quarter, and the whole quarter's car traffic", SEASON + ["log_toll_cars"]))
    return pd.concat([holdout_tests(d, xs, k=1, group="state_t", years=(2024, 2025, 2026), window=2, rows=complete, rule=name) for name, xs in rules], ignore_index=True)


def year_ahead(g):
    """Does a district's traffic in the same calendar quarter a year earlier tell this year's payments, a rule known a year ahead?

    In the fitted years it does, because a district's traffic season and its payment season repeat
    together. Scored on later years beside the rural season, it adds nothing.
    """
    g = g.assign(cars_year_ago=g.groupby("unit").cars_1.shift(4))
    rows = []
    for name, xs, absorb in (("car traffic a year earlier, alone", ["cars_year_ago"], ("st",)), ("car traffic a year earlier, beside this quarter's", ["cars_year_ago", "cars_1"], ("st",)),
                             ("car traffic a year earlier, own seasonal pattern removed", ["cars_year_ago"], ("st", "us"))):
        rows.append(Within(usable(g, ["dy", *xs]), "dy", xs, absorb=absorb, cluster="state").row(wild=False, test=name))
    d = tolls.with_traffic(seasonal_panel(), tolls.plaza_quarters(by="census area")).sort_values(["unit", "t"], ignore_index=True)
    d["log_toll_cars_year_ago"] = d.groupby("unit").log_toll_cars.shift(4)
    complete = pd.concat([change(d, c, 1) for c in ("log_count", "log_toll_cars", "log_toll_cars_year_ago")], axis=1).notna().all(axis=1)
    rules = (("rural share x calendar quarter", SEASON), ("car traffic a year earlier", ["log_toll_cars_year_ago"]), ("rural share x calendar quarter, and car traffic a year earlier", SEASON + ["log_toll_cars_year_ago"]))
    scored = pd.concat([holdout_tests(d, xs, k=1, group="state_t", years=(2025, 2026), window=2, rows=complete, rule=name) for name, xs in rules], ignore_index=True)
    scored = scored[scored.year.astype(str).eq("pooled")]
    for r in scored.itertuples():
        rows.append({"test": f"later years (2025-2026), rule: {r.rule}", "estimate": r.r2_oos, "ci_low": r.r2_low, "ci_high": r.r2_high, "n": r.n_test, "measure": "share of within-state growth differences explained"})
    return pd.DataFrame(rows)


def main():
    g, m = tolls.panel(), monthly_cars()
    tables = {"lags": lags(g), "partial_quarter": partial_quarter(g, m), "momentum": momentum(g, m), "real_time_rule": real_time_rule()}
    ahead = year_ahead(g)
    save_tests("traffic_timing", year_ahead=ahead, **tables)
    print(ahead[["test", "estimate", "ci_low", "ci_high", "n"]].round(4).to_string(index=False))
    show = ["traffic", "change", "estimate", "ci_low", "ci_high", "p", "p_wild", "partial_r2", "n"]
    rule = tables.pop("real_time_rule")
    print(rule[["rule", "year", "n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high"]].round(4).to_string(index=False))
    for name, table in tables.items():
        print(name)
        print(table[show + (["share_of_full_quarter_fit"] if name == "partial_quarter" else [])].round(4).to_string(index=False))
    pq = tables["partial_quarter"]
    two = pq[(pq.traffic == "first two months of the quarter") & (pq.change == "quarter on quarter")].iloc[0]
    lag = tables["lags"]
    earlier = lag[(lag.traffic == "one quarter earlier") & (lag.change == "quarter on quarter")].iloc[0]
    pooled = rule[(rule.rule == "rural share x calendar quarter, and the first two months of car traffic") & (rule.year.astype(str) == "pooled")].iloc[0]
    log_idea("traffic_timing", "The first two months of toll traffic already tell a district's quarter", "358 district polygons with a located toll plaza x quarter", "2022 Q2 to 2026 Q3",
             "elasticity of the quarter's transactions to car traffic in its first two months, within state and quarter", two.to_dict(), "promising",
             f"the first two months give {two.share_of_full_quarter_fit:.0%} of the full quarter's fit; their toll reports are out about when the quarter ends, some two months before PhonePe publishes it; "
             f"traffic a quarter earlier adds nothing beside the same quarter ({earlier.estimate:.3f}, {earlier.ci_low:.3f} to {earlier.ci_high:.3f}), so this is a nowcast, not a forecast; "
             f"with the rural season, a rule fitted on the two years before explains {pooled.r2_oos:.1%} of 2024-2026 growth differences within a state ({pooled.r2_low:.1%} to {pooled.r2_high:.1%}); "
             f"traffic in the same quarter a year earlier, known a year ahead, adds nothing to the rural season in later years ({ahead.estimate.iloc[-1]:.1%} against {ahead.estimate.iloc[-3]:.1%})", holdout_r2=pooled.r2_oos)


if __name__ == "__main__":
    main()
