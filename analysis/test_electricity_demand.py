"""Electricity use and payments: state power supply against Pulse, 2018 Q1 to 2026 Q3.

The four-quarter change in log payments is related to the four-quarter change in log
electricity supplied (Central Electricity Authority, the main measure), in the sum of
Grid-India's daily energy met, and in the quarter's highest monthly peak demand met. Jammu and
Kashmir and Ladakh are one unit because both sources report them together.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, change, growth_tests, grouped_state_panel, holdout_tests, leave_one_state_out, log_idea, save_tests

OUTCOMES = ["log_count", "log_value", "log_count_per_user", "log_users"]
SERIES = ["log_energy_met", "log_daily_energy_met", "log_peak_met"]
JOINT = "jammu and kashmir and ladakh"


def panel():
    key = ["state", "year", "quarter"]
    e = pd.read_csv(DATA / "electricity_demand" / "state_month.csv").query("entity_type in ['state', 'state_group']")
    e["quarter"] = (e.month - 1) // 3 + 1
    full_days = e.daily_days.eq(pd.to_datetime(dict(year=e.year, month=e.month, day=1)).dt.days_in_month)
    e["daily"] = e.daily_energy_met_mu.where(full_days)
    g = e.groupby(key)
    q = pd.DataFrame({"energy": g.energy_met_mu.sum(min_count=3), "daily": g.daily.sum(min_count=3), "peak": g.peak_demand_met_mw.max().where(g.peak_demand_met_mw.count().eq(3))}).reset_index()
    d = grouped_state_panel({"jammu and kashmir": JOINT, "ladakh": JOINT}).merge(q, how="left", on=key, validate="one_to_one")
    d["log_energy_met"], d["log_daily_energy_met"], d["log_peak_met"] = (np.log(d[c].where(d[c] > 0)) for c in ("energy", "daily", "peak"))
    return d


def main():
    d = panel()
    tests = pd.concat([growth_tests(d, x, OUTCOMES, shifts=(0, 1, -4), geography="state") for x in SERIES])
    rows = []
    for x in SERIES:
        for outcome in ("log_count", "log_value"):
            e = d.assign(dy=change(d, outcome), dx=change(d, x))
            big = e[e.groupby("state").registered_users.transform("max") > 1.5e6]
            rows.append(Within(big, "dy", "dx").row(wild=True, sample="states above 1.5 million users") | {"outcome": outcome, "series": x})
            rows.append(Within(e[(e.year < 2020) | (e.year > 2021)], "dy", "dx").row(wild=True, sample="without 2020 and 2021") | {"outcome": outcome, "series": x})
            rows.append(leave_one_state_out(e, "dy", "dx") | {"sample": "leave one state out", "outcome": outcome, "series": x})
    robust = pd.DataFrame(rows).drop(columns="term")
    holdout = pd.concat([holdout_tests(d, x, shift=s, geography="state") for x in SERIES for s in (0, 1)])
    save_tests("electricity_demand", tests=tests, robustness=robust, holdout=holdout)
    row = tests.query("term == 'log_energy_met' and outcome == 'log_count' and shift == 0").iloc[0]
    peak = tests.query("term == 'log_peak_met' and outcome == 'log_value'").set_index("shift")
    log_idea("electricity_demand", "Electricity use predicts payments", "state x quarter", "2019 Q1-2026 Q3",
             "four-quarter change in log count on four-quarter change in log electricity supplied", row, verdict="weak",
             holdout_gain_pct=holdout.query("regressors == 'log_energy_met' and shift == 0 and year == 'pooled'").gain_pct.iloc[0],
             note=f"electricity supplied shows nothing; peak demand, one of three series tried, gives {peak.estimate[0]:.2f} for transaction value (bootstrap p {peak.p_wild[0]:.3f}) "
                  f"but next year's change gives {peak.estimate[-4]:.2f}, and no series improves forecasts")
    print(tests.query("outcome in ['log_count', 'log_value']")[["term", "shift", "outcome", "estimate", "se", "p", "p_wild", "partial_r2", "n", "units"]].round(4).to_string(index=False))
    print(robust[["series", "outcome", "sample", "estimate", "se", "p", "p_wild", "n", "loo_min", "loo_max"]].round(4).to_string(index=False))
    print(holdout.query("year == 'pooled'")[["regressors", "shift", "n_test", "gain_pct", "states_improved", "states"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
