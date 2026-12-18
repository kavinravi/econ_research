"""Foot traffic and payments: Google mobility against Pulse, 2020 Q2 to 2022 Q3.

Mobility is the percent change in visits from January 2020, averaged over the quarter. The
main test relates the quarter-on-quarter change in log payments to the change in mobility
(per 10 percentage points), with district and quarter fixed effects, so each district is
compared with its own average growth and with the all-India change that quarter.
"""

import pandas as pd

from predictors import DATA, OUTCOMES, Within, change, growth_tests, holdout_tests, leave_one_state_out, log_idea, pulse_panel, save_tests

SERIES = ["retail_and_recreation", "grocery_and_pharmacy", "transit_stations", "workplaces", "residential"]
MIN_DAYS = 30  # Google blanks low-traffic days; require a month of published days in the quarter
CATEGORIES = ["log_retail_count", "log_p2p_count", "log_utility_count"]


def panel(level):
    key = ["state", "year", "quarter"] + (["district"] if level == "district" else [])
    m = pd.read_csv(DATA / "google_mobility" / f"{level}_quarter.csv").dropna(subset=key)
    m = m[~m.partial_period]
    for s in SERIES:
        m[s] = (m[s + "_pct"] / 10).where(m[s + "_days"] >= MIN_DAYS)
    return pulse_panel(level).merge(m[key + SERIES], how="left", on=key, validate="one_to_one")


def robustness(d):
    """The main district estimate by year, within state and quarter, and net of time at home."""
    d = d.assign(dy=change(d, "log_count", 1), dx=change(d, "retail_and_recreation", 1), dhome=change(d, "residential", 1))
    d["state_quarter"] = d.state + d.t.astype(str)
    rows = [Within(d[d.year.eq(y)], "dy", "dx").row(wild=True, sample=str(y)) for y in (2020, 2021, 2022)]
    rows.append(Within(d, "dy", "dx", absorb=("unit", "state_quarter")).row(wild=True, sample="state-by-quarter effects"))
    rows.append(Within(d, "dy", ["dx", "dhome"]).row(wild=True, sample="controlling time at home"))
    loo = leave_one_state_out(d, "dy", "dx")
    return pd.DataFrame(rows).assign(outcome="log_count", term="retail_and_recreation"), loo


def main():
    tests, holdouts = [], []
    for level in ("district", "state"):
        d = panel(level)
        outcomes = OUTCOMES + (CATEGORIES if level == "state" else [])
        for s in SERIES:
            for k in (1, 4):
                tests.append(growth_tests(d, s, outcomes, k=k, shifts=(0, 1, -1), geography=level))
            holdouts.append(holdout_tests(d, s, years=(2021, 2022), geography=level))
    tests, holdouts = pd.concat(tests), pd.concat(holdouts)
    robust, loo = robustness(panel("district"))
    save_tests("google_mobility", tests=tests, holdout=holdouts, robustness=robust)

    main_row = tests.query("geography == 'district' and term == 'retail_and_recreation' and outcome == 'log_count' and k == 1 and shift == 0").iloc[0]
    # The 2021 fold trains on three quarters of 2020 only, so 2022 is the informative holdout year.
    gain = holdouts.query("geography == 'district' and regressors == 'retail_and_recreation' and year == 2022").gain_pct.iloc[0]
    log_idea("google_mobility", "Foot traffic predicts payments", "district x quarter", "2020 Q2-2022 Q3",
             "quarter-on-quarter change in log count on change in retail and recreation visits (per 10 points)",
             main_row, verdict="promising", holdout_gain_pct=gain,
             note=f"positive in 2020, 2021 and 2022 and within state-quarters; leave-one-state-out {loo['loo_min']:.3f} to {loo['loo_max']:.3f}; "
                  "series ended October 2022, so it validates Pulse as an activity measure more than it forecasts")
    print(tests.query("shift == 0 and k == 1 and outcome == 'log_count'")[["geography", "term", "estimate", "se", "p", "p_wild", "n", "units"]].round(4).to_string(index=False))
    print(robust[["sample", "estimate", "se", "p_wild", "partial_r2", "n"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
