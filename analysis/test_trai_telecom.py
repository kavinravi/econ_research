"""Phone and internet subscribers and payments: TRAI service areas against Pulse, 2018 Q4 to 2026 Q3.

Pulse states are summed to the 19 groups of telecom service areas. The four-quarter change in
log payments and registered users is related to the four-quarter change in log wireless,
internet and broadband subscribers, with group and quarter fixed effects. The main sample
stops at 2025 Q3, before one operator began counting machine-to-machine SIMs.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, change, growth_tests, grouped_state_panel, leave_one_state_out, log_idea, save_tests

OUTCOMES = ["log_users", "log_count", "log_value", "log_count_per_user"]
SERIES = {"log_internet": "internet_subscribers_million", "log_wireless": "wireless_subscribers_million", "log_broadband": "broadband_subscribers_million",
          "log_rural_internet": "internet_rural_subscribers_million"}


def panel(last=(2025, 3)):
    key = ["state", "year", "quarter"]
    groups = pd.read_csv(DATA / "trai_telecom" / "service_area_states.csv").set_index("state").area_group.to_dict()
    t = pd.read_csv(DATA / "trai_telecom" / "service_area_quarter.csv").rename(columns={"area_group": "state"})
    t = t.groupby(key, as_index=False)[list(SERIES.values())].sum(min_count=1)
    d = grouped_state_panel(groups).merge(t, how="left", on=key, validate="one_to_one")
    for name, column in SERIES.items():
        d[name] = np.log(d[column].where((d[column] > 0) & (d.t <= last[0] * 4 + last[1] - 1)))
    return d


def main():
    d = panel()
    tests = pd.concat([growth_tests(d, x, OUTCOMES, shifts=(0, 1, -4), geography="service-area group") for x in SERIES])
    rows = []
    full = panel(last=(2026, 3))
    for outcome in ("log_users", "log_count", "log_value"):
        for name, frame in [("through 2026 Q3", full), ("without Jammu and Kashmir", d[d.state.ne("Jammu & Kashmir")]), ("without 2020 and 2021", d[(d.year < 2020) | (d.year > 2021)])]:
            e = frame.assign(dy=change(frame, outcome), dx=change(frame, "log_internet"))
            rows.append(Within(e, "dy", "dx").row(wild=True, sample=name) | {"outcome": outcome})
        e = d.assign(dy=change(d, outcome), dx=change(d, "log_internet"))
        rows.append(leave_one_state_out(e, "dy", "dx") | {"sample": "leave one group out", "outcome": outcome})
    robust = pd.DataFrame(rows).drop(columns="term")
    save_tests("trai_telecom", tests=tests, robustness=robust)
    row = tests.query("term == 'log_internet' and outcome == 'log_count' and shift == 0").iloc[0]
    rest = robust.query("outcome == 'log_count' and sample == 'without Jammu and Kashmir'").iloc[0]
    users = tests.query("term == 'log_internet' and outcome == 'log_users' and shift == 0").iloc[0]
    log_idea("trai_telecom", "Internet subscribers predict payments", "19 service-area groups x quarter", "2018 Q4-2025 Q3",
             "four-quarter change in log count on four-quarter change in log internet subscribers", row, verdict="no signal",
             note=f"the positive estimate is Jammu and Kashmir's 2019 shutdown alone: without that area it is {rest.estimate:.2f}; registered users do not follow subscribers ({users.estimate:.2f}); "
                  "19 units, and several states share an area")
    print(tests.query("outcome in ['log_users', 'log_count', 'log_value']")[["term", "shift", "outcome", "estimate", "se", "p", "p_wild", "partial_r2", "n", "units"]].round(4).to_string(index=False))
    print(robust[["outcome", "sample", "estimate", "se", "p", "p_wild", "n", "loo_min", "loo_max"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
