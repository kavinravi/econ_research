"""Bank money and payments: RBI district deposits and credit against Pulse, 2018 Q1 to 2026 Q3.

Quarter-end stocks of scheduled commercial banks, excluding regional rural banks. The test
relates the four-quarter change in log payments to the four-quarter change in log deposits
or credit, by district and by state.
"""

import numpy as np
import pandas as pd

from predictors import DATA, OUTCOMES, growth_tests, holdout_tests, log_idea, pulse_panel, save_tests

SERIES = {"log_deposits": "deposits_inr_crore", "log_credit": "credit_inr_crore"}


def panel(level):
    key = ["state", "year", "quarter"] + (["district"] if level == "district" else [])
    b = pd.read_csv(DATA / "rbi_banking" / f"{level}_quarter.csv").dropna(subset=key)
    d = pulse_panel(level).merge(b[key + list(SERIES.values())], how="left", on=key, validate="one_to_one")
    for name, column in SERIES.items():
        d[name] = np.log(d[column].where(d[column] > 0))
    return d


def main():
    tests, holdout = [], []
    for level in ("district", "state"):
        d = panel(level)
        tests += [growth_tests(d, x, OUTCOMES, shifts=(0, 1, -4), geography=level) for x in SERIES]
        holdout += [holdout_tests(d, x, shift=s, geography=level) for x in SERIES for s in (0, 1)]
    tests, holdout = pd.concat(tests), pd.concat(holdout)
    save_tests("rbi_banking", tests=tests, holdout=holdout)
    latest = panel("district").query("year == 2026 and quarter == 2")
    row = tests.query("geography == 'district' and term == 'log_deposits' and outcome == 'log_count' and shift == 0").iloc[0]
    gain = holdout.query("geography == 'district' and regressors == 'log_deposits' and shift == 0 and year == 'pooled'").gain_pct.iloc[0]
    log_idea("rbi_banking", "Bank deposits and credit predict payments", "district x quarter", "2018 Q1-2026 Q3",
             "four-quarter change in log count on four-quarter change in log bank deposits", row, verdict="no signal", holdout_gain_pct=gain,
             note=f"credit and the state panel also show nothing; levels are strongly related across districts (correlation of logs {latest.log_deposits.corr(latest.log_value):.2f} "
                  "with transaction value in 2026 Q2) but that is district size; RBI's district list changes at splits, which adds noise")
    print(tests.query("shift == 0 and outcome in ['log_count', 'log_value']")[["geography", "term", "outcome", "estimate", "se", "p", "p_wild", "n", "units"]].round(4).to_string(index=False))
    print(holdout.query("year == 'pooled'")[["geography", "regressors", "shift", "n_test", "gain_pct", "states_improved", "states"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
