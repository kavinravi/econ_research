"""Vehicle purchases and payments: new registrations against Pulse, 33 states, 2021 Q1 to 2026 Q2.

The four-quarter change in log payments is related to the four-quarter change in log newly
registered vehicles (all, two-wheelers, cars, tractors), with state and quarter fixed effects.
State-quarters where the source's two tabulations of the total differ by more than 5% are
left out of the main sample.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, change, growth_tests, holdout_tests, leave_one_state_out, log_idea, pulse_panel, save_tests

OUTCOMES = ["log_count", "log_value", "log_count_per_user", "log_users", "log_retail_count", "log_p2p_count"]
SERIES = {"log_vehicles": "registrations_total", "log_two_wheelers": "registrations_two_wheeler", "log_cars": "registrations_car", "log_tractors": "registrations_tractor"}


def panel(consistent=True):
    key = ["state", "year", "quarter"]
    v = pd.read_csv(DATA / "vahan_registrations" / "state_month.csv")
    v["quarter"] = (v.month - 1) // 3 + 1
    v["gap"] = (v.registrations_total_by_class / v.registrations_total - 1).abs() > 0.05
    groups = v.groupby(key)
    q = groups[list(SERIES.values())].sum()[groups.month.nunique().eq(3)].join(groups.gap.max()).reset_index()
    d = pulse_panel("state").merge(q, how="left", on=key, validate="one_to_one")
    for name, column in SERIES.items():
        d[name] = np.log(d[column].where((d[column] > 0) & ~(consistent & d.gap.fillna(False).astype(bool))))
    return d


def main():
    d = panel()
    tests = pd.concat([growth_tests(d, x, OUTCOMES, shifts=(0, 1, -4), geography="state") for x in SERIES])
    rows = []
    for outcome in ("log_count", "log_value"):
        for name, frame in [("main sample", d), ("all state-quarters", panel(consistent=False)), ("without Manipur", d[d.state.ne("manipur")]),
                            ("states above 3 million residents", d[d.groupby("state").registered_users.transform("max") > 1.5e6])]:
            e = frame.assign(dy=change(frame, outcome), dx=change(frame, "log_vehicles"))
            rows.append(Within(e, "dy", "dx").row(wild=True, sample=name) | {"outcome": outcome})
        e = d.assign(dy=change(d, outcome), dx=change(d, "log_vehicles"))
        for year in (2023, 2024):  # year-on-year changes dated in that year or later
            rows.append(Within(e[e.year >= year], "dy", "dx").row(wild=True, sample=f"{year} onward") | {"outcome": outcome})
        rows.append(leave_one_state_out(e, "dy", "dx") | {"sample": "leave one state out", "outcome": outcome})
        # one-quarter changes, with the previous and the next quarter's change alongside
        e = d.assign(dy=change(d, outcome, 1), dx=change(d, "log_vehicles", 1))
        rows.append(Within(e, "dy", "dx").row(wild=True, sample="quarter-on-quarter changes") | {"outcome": outcome})
    robust = pd.DataFrame(rows).drop(columns="term")
    holdout = pd.concat([holdout_tests(d, x, shift=s, years=(2024, 2025, 2026), geography="state") for x in ("log_vehicles", "log_two_wheelers") for s in (0, 1)])
    save_tests("vahan_registrations", tests=tests, robustness=robust, holdout=holdout)
    row = tests.query("term == 'log_vehicles' and outcome == 'log_count' and shift == 0").iloc[0]
    value = tests.query("term == 'log_vehicles' and outcome == 'log_value' and shift == 0").iloc[0]
    recent = robust.query("outcome == 'log_value' and sample == '2024 onward'").iloc[0]
    log_idea("vahan_registrations", "Vehicle purchases predict payments", "state x quarter", "2022 Q1-2026 Q2",
             "four-quarter change in log count on four-quarter change in log newly registered vehicles", row, verdict="promising for value",
             holdout_r2=holdout.query("regressors == 'log_vehicles' and shift == 0 and year == 'pooled'").r2_oos.iloc[0],
             note=f"transaction value: elasticity {value.estimate:.2f} (bootstrap p {value.p_wild:.3f}), next year's registrations unrelated; counts are less certain (bootstrap p {row.p_wild:.2f}); "
                  f"weaker from 2024 ({recent.estimate:.2f})")
    print(tests.query("outcome in ['log_count', 'log_value', 'log_users']")[["term", "outcome", "shift", "estimate", "se", "p", "p_wild", "partial_r2", "n", "units"]].round(4).to_string(index=False))
    print(robust[["outcome", "sample", "estimate", "se", "p", "p_wild", "n", "clusters", "loo_min", "loo_max"]].round(4).to_string(index=False))
    print(holdout[["regressors", "shift", "year", "n_test", "rmse_baseline", "rmse_with_x", "gain_pct", "states_improved", "states"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
