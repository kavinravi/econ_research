"""Do quarters with more long weekends move payments into tourist districts?

A public holiday on a Friday or a Monday makes a three-day weekend, and the number of those in a
calendar quarter changes from year to year. If payments follow visitors, the most visited fifth
of districts should gain on the rest of their state in quarters with more long weekends, once
each district's own seasonal pattern is set aside. Phones present (Ookla) is the step between.

The holiday dates are the central government's lists in `data/festival_calendar` plus Republic
Day, Independence Day and Gandhi Jayanti. Because the count of long weekends is the same for
every district in a quarter, the yardstick is a shuffle of the calendar across years within each
calendar quarter, not a clustered interval.

Table written: estimates
"""
import numpy as np
import pandas as pd

import test_visitors as visitors
from predictors import DATA, Within, log_idea, save_tests

FIXED = (("Republic Day", "01-26"), ("Independence Day", "08-15"), ("Gandhi Jayanti", "10-02"))


def calendar():
    f = pd.read_csv(DATA / "festival_calendar" / "festivals.csv")
    f = f[f.festival.ne("easter")][["year", "holiday", "date"]]  # Easter is a Sunday; Good Friday is kept
    fixed = pd.DataFrame([(year, name, f"{year}-{day}") for year in sorted(f.year.unique()) for name, day in FIXED], columns=["year", "holiday", "date"])
    h = pd.concat([f, fixed], ignore_index=True)
    when = pd.to_datetime(h.date)
    h["quarter"], h["long"] = when.dt.quarter, when.dt.dayofweek.isin([0, 4]).astype(int)
    return h.groupby(["year", "quarter"]).long.sum()


def slope(frame, y, x):
    s = frame.dropna(subset=[y])
    return Within(s.assign(x=x[s.index]), y, "x", absorb=("st", "us")).beta


def test(g, cal, y, flag, draws=999, seed=1):
    g = g[g.groupby("st").unit.transform("size") > 1]
    key = pd.MultiIndex.from_arrays([g.year, g.quarter])
    real = slope(g, y, pd.Series(g[flag].to_numpy() * key.map(cal).fillna(0).to_numpy(), index=g.index))
    rng, years, fake = np.random.default_rng(seed), np.array(sorted(g.year.unique())), []
    for _ in range(draws):
        moved = {}
        for q in (1, 2, 3, 4):
            present = years[np.isin(years, g[g.quarter.eq(q)].year.unique())]
            moved.update({(a, q): cal.get((b, q), 0) for a, b in zip(present, rng.permutation(present))})
        fake.append(slope(g, y, pd.Series(g[flag].to_numpy() * key.map(moved).to_numpy(float), index=g.index)))
    fake = np.array(fake)
    return {"estimate": real, "placebo_low": np.quantile(fake, 0.025), "placebo_high": np.quantile(fake, 0.975), "p": float((np.abs(fake) >= abs(real)).mean()), "n": int(g[y].notna().sum()), "clusters": g.state.nunique()}


def main():
    cal, g = calendar(), visitors.areas()
    g = g[g.year >= 2019].reset_index(drop=True)
    g["most visited fifth"], g["most visited twentieth"] = (g["rank"] > 0.8).astype(float), (g["rank"] > 0.95).astype(float)
    rows = []
    for period, first in (("2019 to 2026", 2019), ("2022 to 2026", 2022)):
        for y, name in (("dy", "transactions"), ("dx", "phones present")):
            for flag in ("most visited fifth", "most visited twentieth"):
                rows.append({"period": period, "outcome": name, "districts": flag, **test(g[g.year >= first].reset_index(drop=True), cal, y, flag)})
    t = pd.DataFrame(rows)
    save_tests("long_weekends", estimates=t)
    print(t.round(4).to_string(index=False))
    main_row = t[(t.period == "2022 to 2026") & (t.outcome == "transactions") & (t.districts == "most visited fifth")].iloc[0].to_dict()
    log_idea("long_weekends", "Quarters with more long weekends move payments into tourist districts", "734 district polygons x quarter", "2019 Q1 to 2026 Q3",
             "extra quarterly growth of the most visited fifth of districts per additional long weekend, own seasonal pattern removed (interval: calendar shuffled across years)",
             {**main_row, "ci_low": main_row["placebo_low"], "ci_high": main_row["placebo_high"]}, "no signal", "neither transactions nor phones present respond")


if __name__ == "__main__":
    main()
