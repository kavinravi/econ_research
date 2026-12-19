"""Public-works employment and payments: MGNREGA against Pulse, financial years 2018-19 to 2025-26.

The annual change in log payments (April to March) is related to the annual change in log
persondays of public-works employment and in households given work, with district and year
fixed effects.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, growth_tests, leave_one_state_out, log_idea, save_tests

OUTCOMES = ["log_count", "log_value", "log_count_per_user", "log_users"]
SERIES = {"log_persondays": "persondays", "log_households_worked": "households_worked", "log_households_demanding": "households_demanding_work"}


def panel():
    key = ["state", "district", "fy_start"]
    p = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz")
    p["fy_start"] = p.year - p.quarter.eq(1)
    groups = p.groupby(key)
    year = groups[["transaction_count", "transaction_value_inr"]].sum()[groups.quarter.nunique().eq(4)]
    year["registered_users"] = p[p.quarter.eq(1)].set_index(key).registered_users      # stock at the end of the year
    m = pd.read_csv(DATA / "mgnrega_employment" / "india_district_fy.csv").groupby(key)[list(SERIES.values())].sum()
    d = year.join(m, how="left").reset_index()
    d["unit"], d["t"] = d.state + "|" + d.district, d.fy_start
    d["log_count"], d["log_value"], d["log_users"] = np.log(d.transaction_count), np.log(d.transaction_value_inr), np.log(d.registered_users)
    d["log_count_per_user"] = d.log_count - d.log_users
    for name, column in SERIES.items():
        d[name] = np.log(d[column].where(d[column] > 0))
    return d.sort_values(["unit", "t"], ignore_index=True)


def main():
    d = panel()
    tests = pd.concat([growth_tests(d, x, OUTCOMES, k=1, shifts=(0, 1, -1), geography="district, financial year") for x in SERIES])
    e = d.assign(dx=d.groupby("unit").log_persondays.diff(), state_year=d.state + d.t.astype(str))
    rows = []
    for outcome in ("log_count", "log_value"):
        e["dy"] = e.groupby("unit")[outcome].diff()
        rows.append(Within(e, "dy", "dx", absorb=("unit", "state_year")).row(wild=True, sample="within state and year") | {"outcome": outcome})
        rows.append(Within(e[~e.t.isin([2020, 2021])], "dy", "dx").row(wild=True, sample="without 2020-21 and 2021-22") | {"outcome": outcome})
        rows.append(leave_one_state_out(e, "dy", "dx") | {"sample": "leave one state out", "outcome": outcome})
    robust = pd.DataFrame(rows).drop(columns="term")
    save_tests("public_works", tests=tests, robustness=robust)
    row = tests.query("term == 'log_persondays' and outcome == 'log_count' and shift == 0").iloc[0]
    households = tests.query("term == 'log_households_worked' and outcome == 'log_count'").set_index("shift")
    inside = robust.query("outcome == 'log_count' and sample == 'within state and year'").iloc[0]
    log_idea("public_works", "Public-works employment predicts payments", "district x financial year", "2018-19 to 2025-26",
             "annual change in log count on annual change in log persondays of public-works employment", row, verdict="no signal",
             note=f"households given work: {households.estimate[0]:.3f} (bootstrap p {households.p_wild[0]:.2f}) but next year's change gives {households.estimate[-1]:.3f}, a shared trend; "
                  f"among districts of the same state and year the persondays estimate is {inside.estimate:+.3f}")
    print(tests.query("outcome in ['log_count', 'log_value', 'log_users']")[["term", "shift", "outcome", "estimate", "se", "p", "p_wild", "partial_r2", "n", "units", "clusters"]].round(4).to_string(index=False))
    print(robust[["outcome", "sample", "estimate", "se", "p", "p_wild", "n", "loo_min", "loo_max"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
