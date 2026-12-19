"""Pandemic intensity and payments: district COVID-19 cases against Pulse, 2020 Q2 to 2021 Q3.

The quarter-on-quarter change in log payments is related to the change in log(1 + new
confirmed cases) and log(1 + new deaths), with district and quarter fixed effects.
"""

import numpy as np
import pandas as pd

from predictors import DATA, growth_tests, log_idea, pulse_panel, save_tests

OUTCOMES = ["log_count", "log_value", "log_count_per_user"]


def panel():
    c = pd.read_csv(DATA / "covid19_cases" / "district_month.csv").dropna(subset=["district"])
    key = ["state", "district", "year", "quarter"]
    groups = c.assign(quarter=(c.month - 1) // 3 + 1).groupby(key)
    q = groups[["new_confirmed", "new_deceased"]].sum(min_count=1)[groups.month.nunique().eq(3)].reset_index()
    d = pulse_panel("district").merge(q, how="left", on=key, validate="one_to_one")
    d["log_cases"] = np.log1p(d.new_confirmed.clip(lower=0))
    d["log_deaths"] = np.log1p(d.new_deceased.clip(lower=0))
    return d


def main():
    d = panel()
    tests = pd.concat([growth_tests(d, x, OUTCOMES, k=1, shifts=(0, 1, -1), geography="district") for x in ("log_cases", "log_deaths")])
    save_tests("covid19_cases", tests=tests)
    row = tests.query("term == 'log_cases' and outcome == 'log_count' and shift == 0").iloc[0]
    lag = tests.query("term == 'log_cases' and outcome == 'log_count' and shift == 1").iloc[0]
    log_idea("covid19_cases", "Pandemic intensity predicts payments", "district x quarter", "2020 Q2-2021 Q3",
             "quarter-on-quarter change in log count on change in log(1 + new confirmed cases)", row, verdict="weak",
             note=f"small and of mixed sign: {row.estimate:+.4f} in the same quarter and {lag.estimate:+.4f} (bootstrap p {lag.p_wild:.2f}) for the previous quarter's change, "
                  "so ten times more cases go with about 2% fewer transactions a quarter later; deaths show nothing for counts; mobility carries the pandemic signal")
    print(tests[["term", "outcome", "shift", "estimate", "se", "p_wild", "n", "units"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
