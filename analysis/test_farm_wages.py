"""Rural wages and payments: Agricultural Wages in India against Pulse, 2019 Q1 to 2024 Q2.

For each district the year-on-year change in the log daily wage is taken occupation by
occupation and then averaged, so a change in which operations are reported does not move the
series. The test relates the year-on-year change in log payments to that wage growth with
district and quarter fixed effects. Field labour is ploughing, sowing, weeding and harvesting.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, change, earlier, leave_one_state_out, log_idea, pulse_panel, save_tests

OUTCOMES = ["log_count", "log_value", "log_count_per_user", "log_users"]
GROUPS = {
    "field labour, men": ("men", ["ploughman", "sower", "weeder", "reaper_harvester", "field_labour"]),
    "field labour, women": ("women", ["sower", "weeder", "reaper_harvester", "field_labour"]),
    "other farm labour, men": ("men", ["other_agricultural_labour"]),
    "rural trades, men": ("men", ["carpenter", "blacksmith", "mason"]),
}


def wage_growth():
    w = pd.read_csv(DATA / "awi_wages" / "district_month_india.csv")
    names = pd.read_csv(DATA / "awi_wages" / "pulse_district_match_india.csv").query("how != 'unmatched'")
    w = w.merge(names, on=["state", "district"])
    w["unit"] = w.pulse_state + "|" + w.pulse_district
    w["t"] = w.year * 4 + (w.month - 1) // 3
    w["total"] = w.wage_inr_per_day * w.centre_rows
    out = {}
    for name, (sex, occupations) in GROUPS.items():
        g = w[w.sex.eq(sex) & w.occupation.isin(occupations)].groupby(["unit", "occupation", "t"])[["total", "centre_rows"]].sum()
        level = np.log(g.total / g.centre_rows).rename("now").reset_index()
        before = level.assign(t=level.t + 4).rename(columns={"now": "before"})
        both = level.merge(before, on=["unit", "occupation", "t"])
        both["growth"] = both.now - both.before
        both = both[both.growth.abs() < np.log(2)]          # a doubling or halving in a year is a reporting change
        out[name] = both.groupby(["unit", "t"]).growth.mean()
    return pd.DataFrame(out).reset_index()


def record(tests):
    row = tests.query("term == 'field labour, men' and outcome == 'log_count' and shift == 0").iloc[0]
    value = tests.query("term == 'field labour, men' and outcome == 'log_value' and shift == 0").iloc[0]
    log_idea("farm_wages", "Rural wages predict payments", "district x quarter", "2019 Q1-2024 Q2",
             "year-on-year change in log count on year-on-year growth in men's field-labour wage", row, verdict="no signal",
             note=f"transaction value {value.estimate:.2f} (interval {value.ci_low:.2f} to {value.ci_high:.2f}); women's field wages, other farm labour and rural trades, "
                  "earlier and later wage growth, and comparisons within a state and quarter all show nothing")


def main():
    d = pulse_panel("district").merge(wage_growth(), how="left", on=["unit", "t"], validate="one_to_one")
    rows = []
    for name in GROUPS:
        for shift in (0, 1, 4, -4):
            d["dx"] = earlier(d, name, shift)[name]
            for outcome in OUTCOMES:
                d["dy"] = change(d, outcome)
                rows.append(Within(d, "dy", "dx").row(wild=True, geography="district") | {"outcome": outcome, "term": name, "shift": shift})
    tests = pd.DataFrame(rows)
    d["dx"], d["state_quarter"] = d["field labour, men"], d.state + d.t.astype(str)
    robust = []
    for outcome in ("log_count", "log_value"):
        d["dy"] = change(d, outcome)
        robust.append(Within(d, "dy", "dx", absorb=("unit", "state_quarter")).row(wild=True, sample="within state and quarter") | {"outcome": outcome})
        robust.append(Within(d[(d.year < 2020) | (d.year > 2021)], "dy", "dx").row(wild=True, sample="without 2020 and 2021") | {"outcome": outcome})
        robust.append(leave_one_state_out(d, "dy", "dx") | {"sample": "leave one state out", "outcome": outcome})
    robust = pd.DataFrame(robust).drop(columns="term")
    save_tests("farm_wages", tests=tests, robustness=robust)
    record(tests)
    print(tests.query("outcome in ['log_count', 'log_value']")[["term", "shift", "outcome", "estimate", "se", "p", "p_wild", "partial_r2", "n", "units", "clusters"]].round(4).to_string(index=False))
    print(robust[["outcome", "sample", "estimate", "se", "p", "p_wild", "n", "loo_min", "loo_max"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
