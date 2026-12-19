"""Is the foot-traffic result only lockdowns? Further checks on Google mobility against Pulse.

Lockdowns emptied shops and cut payments at the same time, so the main estimate could reflect
nothing more than the pandemic waves. Each check here compares districts within the same state
and the same quarter, where the lockdown rules were largely shared:
quarter by quarter (calm quarters as well as waves), falls and recoveries separately, the five
kinds of place together, more and less urban districts, and the whole two years in one step.
"""

import numpy as np
import pandas as pd

from predictors import Within, binned, census_clusters, change, holdout_tests, save_tests
from test_census2011_districts import clusters
from test_google_mobility import SERIES, panel

STATE_QUARTER = ("unit", "state_t")
PERIODS = {8082: "first lockdown eases", 8083: "calm", 8084: "calm", 8085: "Delta wave", 8086: "Delta wave eases",
           8087: "calm", 8088: "Omicron wave", 8089: "calm", 8090: "calm"}  # t = year * 4 + quarter - 1


def reordered(d, y, xs, **kwargs):
    """One joint model, read once for each regressor."""
    return pd.DataFrame([Within(d, y, [x, *[o for o in xs if o != x]], **kwargs).row(wild=True) for x in xs])


def main():
    d = panel("district")
    d["state_t"] = d.state + "|" + d.t.astype(str)
    for s in SERIES:
        d["d_" + s] = change(d, s, 1)
    for y in ("log_count", "log_value"):
        d["d_" + y] = change(d, y, 1)
    d["dx"] = d.d_retail_and_recreation

    # 1. One cross-section per quarter: districts of the same state, that quarter's changes only
    rows = []
    for t, label in PERIODS.items():
        for y in ("log_count", "log_value"):
            q = d[d.t.eq(t)]
            rows.append(Within(q, "d_" + y, "dx", absorb=("state",)).row(wild=True, year=t // 4, quarter=t % 4 + 1, period=label) | {"outcome": y})
    by_quarter = pd.DataFrame(rows)
    calm = d[d.t.map(PERIODS).eq("calm")]
    pooled = pd.DataFrame([Within(frame, "d_" + y, "dx", absorb=STATE_QUARTER).row(wild=True, sample=name) | {"outcome": y}
                           for y in ("log_count", "log_value") for name, frame in [("all quarters", d), ("calm quarters only", calm), ("wave quarters only", d[~d.index.isin(calm.index)])]])

    # 2. Falls and recoveries
    d["rise"], d["fall"] = d.dx.clip(lower=0), d.dx.clip(upper=0)
    direction = reordered(d, "d_log_count", ["rise", "fall"], absorb=STATE_QUARTER)

    # 3. The five kinds of place: one at a time and together
    places = ["d_" + s for s in SERIES]
    alone = pd.DataFrame([Within(d, "d_log_count", x, absorb=STATE_QUARTER).row(wild=True) for x in places]).assign(model="one at a time")
    together = reordered(d, "d_log_count", places, absorb=STATE_QUARTER).assign(model="all five together")
    by_place = pd.concat([alone, together])

    # 4. More and less urban districts (2011 census share of the district's area living in towns)
    urban = clusters().set_index("unit").urban
    d["urban"] = d.unit.map(census_clusters()[1]).map(urban)
    thirds = pd.qcut(d.groupby("unit").urban.first(), 3, labels=["least urban third", "middle third", "most urban third"])
    d["urban_group"] = d.unit.map(thirds)
    by_urban = pd.DataFrame([Within(g, "d_log_count", "dx", absorb=STATE_QUARTER).row(wild=True, sample=name, median_urban_pct=10 * g.urban.median())
                             for name, g in d.groupby("urban_group", observed=True)])

    # 5. The whole period in one step: 2020 Q3 to 2022 Q3, districts within a state
    first, last = d[d.t.eq(8082)].set_index("unit"), d[d.t.eq(8090)].set_index("unit")
    long = pd.DataFrame({"state": last.state, "dy": last.log_count - first.log_count, "dv": last.log_value - first.log_value,
                         "dx": last.retail_and_recreation - first.retail_and_recreation}).dropna().reset_index()
    long_run = pd.DataFrame([Within(long, y, "dx", absorb=("state",)).row(wild=True, outcome_name=name) for y, name in [("dy", "log_count"), ("dv", "log_value")]])

    # 6. Year-on-year changes, which remove the season, and the chart of the main relation
    d["dy4"], d["dx4"] = change(d, "log_count", 4), change(d, "retail_and_recreation", 4)
    yearly = pd.DataFrame([Within(d, "dy4", "dx4", absorb=STATE_QUARTER).row(wild=True, sample="year-on-year changes")])
    bins = binned(d, "d_log_count", "dx", absorb=STATE_QUARTER, outcome="log_count")
    spread = pd.DataFrame([{"sd_change_in_visits_within_state_quarter": Within(d, "dx", "d_log_count", absorb=STATE_QUARTER).yt.std(), "sd_change_in_visits": d.dx.std()}])

    # 7. Forecast check: fit on 2020-21, predict 2022, with and without the quarter's change in visits
    d["change_in_visits"] = d.dx
    holdout = pd.concat([holdout_tests(d, "change_in_visits", outcome=y, years=(2022,), geography="district") for y in ("log_count", "log_value")])

    save_tests("google_mobility_checks", holdout=holdout, by_quarter=by_quarter, pooled=pooled, direction=direction, by_place=by_place, by_urban=by_urban,
               long_run=long_run, yearly=yearly, bins=bins, spread=spread)
    show = ["estimate", "se", "p", "p_wild", "n", "units", "clusters"]
    for name, table, lead in [("by quarter", by_quarter, ["year", "quarter", "period", "outcome"]), ("pooled", pooled, ["sample", "outcome"]), ("direction", direction, ["term"]),
                              ("by place", by_place, ["model", "term"]), ("by urban share", by_urban, ["sample", "median_urban_pct"]), ("long run", long_run, ["outcome_name"]),
                              ("yearly", yearly, ["sample"])]:
        print(f"-- {name}\n" + table[lead + show].round(4).to_string(index=False))
    print(holdout[["outcome", "year", "n_test", "rmse_baseline", "rmse_with_x", "gain_pct", "states_improved", "states"]].round(4).to_string(index=False))
    print(spread.round(3).to_string(index=False), len(long))


if __name__ == "__main__":
    main()
