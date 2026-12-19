"""Night lights and payments across all districts: VIIRS radiance against Pulse, 2018 to 2024.

Both are summed to 608 areas built from Census 2011 districts. The main test relates the
annual change in log transactions to the annual change in log mean radiance, with area and
year fixed effects. A second test compares levels across areas of the same state in 2024.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, census_clusters, cluster_panel, growth_tests, held_out_state_r2, leave_one_state_out, log_idea, save_tests, within_fit
from test_census2011_districts import JOINT, clusters

OUTCOMES = ["log_count", "log_value", "log_users", "log_count_per_user"]
JOINED = {277: 272}  # the lights map draws Imphal East and West as one polygon, so their areas are joined


def panel():
    codes, _ = census_clusters()
    lights = pd.read_csv(DATA / "viirs_nightlights" / "raw" / "nightlights_district_panel.csv")
    lights["unit"] = lights.district_id.map(codes).replace(JOINED)
    lights = lights.dropna(subset=["unit"]).groupby(["unit", "year"])[["sum", "valid_pixel_count"]].sum()
    lights["log_radiance"] = np.log(lights["sum"] / lights.valid_pixel_count)
    p = cluster_panel().assign(unit=lambda x: x.unit.replace(JOINED))
    p = p.groupby(["unit", "state", "year", "quarter"], as_index=False)[["transaction_count", "transaction_value_inr", "registered_users"]].sum()
    year = p.groupby(["unit", "state", "year"])[["transaction_count", "transaction_value_inr"]].sum(min_count=1)[p.groupby(["unit", "state", "year"]).quarter.nunique().eq(4)]
    year["registered_users"] = p[p.quarter.eq(4)].set_index(["unit", "state", "year"]).registered_users
    d = year.reset_index().merge(lights.reset_index(), how="left", on=["unit", "year"], validate="one_to_one")
    d["t"] = d.year
    d["log_count"], d["log_value"], d["log_users"] = np.log(d.transaction_count), np.log(d.transaction_value_inr), np.log(d.registered_users)
    d["log_count_per_user"] = d.log_count - d.log_users
    return d.sort_values(["unit", "t"], ignore_index=True)


def main():
    d = panel()
    tests = growth_tests(d, "log_radiance", OUTCOMES, k=1, shifts=(0, 1, -1), geography="district area, annual")
    e = d.copy()
    e["dx"] = e.groupby("unit").log_radiance.diff()
    e["state_year"] = e.state + e.year.astype(str)
    rows = []
    for outcome in ("log_count", "log_value"):
        e["dy"] = e.groupby("unit")[outcome].diff()
        rows.append(Within(e, "dy", "dx", absorb=("unit", "state_year")).row(wild=True, sample="within state and year") | {"outcome": outcome})
        rows.append(Within(e[e.year.ne(2020) & e.year.ne(2021)], "dy", "dx").row(wild=True, sample="without 2020 and 2021") | {"outcome": outcome})
        rows.append(leave_one_state_out(e, "dy", "dx") | {"sample": "leave one state out", "outcome": outcome})
        # Long difference: growth over the whole span, compared within state.
        span = d.pivot(index=["unit", "state"], columns="year", values=[outcome, "log_radiance"])
        long = pd.DataFrame({"dy": span[outcome][2024] - span[outcome][2018], "dx": span["log_radiance"][2024] - span["log_radiance"][2018]}).reset_index()
        rows.append(Within(long, "dy", "dx", absorb=("state",)).row(wild=True, sample="growth 2018 to 2024, within state") | {"outcome": outcome})
        level = d[d.year.eq(2024)]
        rows.append(Within(level, outcome, "log_radiance", absorb=("state",)).row(wild=True, sample="levels in 2024, within state") | {"outcome": outcome})
    robust = pd.DataFrame(rows).drop(columns="term")

    # Do 2024 lights add to the 2011 census shares in explaining transactions per resident in 2025?
    c = clusters().assign(unit=lambda x: x.unit.replace(JOINED)).drop_duplicates("unit", keep=False)
    c = c.merge(d.loc[d.year.eq(2024), ["unit", "log_radiance"]], on="unit", validate="one_to_one")
    y = "log_count_per_resident_2025"
    added = pd.DataFrame([{"regressors": name, "n": within_fit(c, y, xs)[2], "within_state_r2": within_fit(c, y, xs)[1], "held_out_state_r2": held_out_state_r2(c, y, xs)}
                          for name, xs in [("2024 radiance", ["log_radiance"]), ("2011 census shares", JOINT), ("both", [*JOINT, "log_radiance"])]])
    save_tests("nightlights_districts", tests=tests, robustness=robust, added_to_census=added)
    row = tests.query("outcome == 'log_count' and shift == 0").iloc[0]
    calm = robust.query("outcome == 'log_count' and sample == 'without 2020 and 2021'").iloc[0]
    log_idea("nightlights_districts", "Night lights predict district payments", "608 district areas x year", "2018-2024",
             "annual change in log transactions on annual change in log mean radiance", row, verdict="weak",
             note=f"the relation comes from 2020 and 2021 (without them {calm.estimate:.2f}, bootstrap p {calm.p_wild:.2f}) and growth over 2018-2024 is unrelated; "
                  f"2024 radiance alone explains {100 * added.within_state_r2[0]:.0f}% of within-state differences in transactions per resident and lifts the census fit from "
                  f"{100 * added.held_out_state_r2[1]:.0f}% to {100 * added.held_out_state_r2[2]:.0f}% held out")
    print(added.round(3).to_string(index=False))
    print(tests[["outcome", "shift", "estimate", "se", "p", "p_wild", "partial_r2", "n", "units"]].round(4).to_string(index=False))
    print(robust[["outcome", "sample", "estimate", "se", "p", "p_wild", "partial_r2", "n", "loo_min", "loo_max"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
