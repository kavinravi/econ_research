"""Internet shutdowns and payments: district days under shutdown against Pulse, 2018 Q1 to 2026 Q3.

`share` is the fraction of the quarter's days with a full shutdown in force. The main test
relates the quarter-on-quarter change in log payments to the change in that share, with
district and quarter fixed effects. Long shutdowns are concentrated in Jammu and Kashmir
(2019-20) and Manipur (2023), so the script also reports each without the other, shutdowns
outside both, comparisons within a state and quarter, and the response by length of shutdown.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, change, event_study, growth_tests, holdout_tests, leave_one_state_out, log_idea, pulse_panel, save_tests

OUTCOMES = ["log_count", "log_value", "log_count_per_user", "log_users"]
LONG = ["jammu and kashmir", "manipur"]
BINS = {"days_1_3": (1, 3), "days_4_10": (4, 10), "days_11_30": (11, 30), "days_31_plus": (31, 92)}


def panel():
    key = ["state", "district", "year", "quarter"]
    s = pd.read_csv(DATA / "internet_shutdowns" / "district_quarter.csv")
    d = pulse_panel("district").merge(s, how="left", on=key, validate="one_to_one")
    assert d.shutdown_days.notna().all()
    d["share"] = d.shutdown_days / d.days_in_quarter
    d["share_known_end"] = (d.shutdown_days - d.shutdown_days_unknown_end) / d.days_in_quarter
    d["share_local"] = (d.shutdown_days - d.shutdown_days_statewide_only) / d.days_in_quarter
    for name, (low, high) in BINS.items():
        d[name] = d.shutdown_days.between(low, high).astype(float)
    return d


def samples(d):
    yield "all districts", d
    yield "without Jammu and Kashmir", d[d.state.ne("jammu and kashmir")]
    yield "without Manipur", d[d.state.ne("manipur")]
    yield "without either", d[~d.state.isin(LONG)]


def main():
    d = panel()
    tests = growth_tests(d, "share", OUTCOMES, k=1, shifts=(0, 1, -1), geography="district")
    rows = []
    for outcome in ("log_count", "log_value"):
        e = d.assign(dy=change(d, outcome, 1), dx=change(d, "share", 1), dknown=change(d, "share_known_end", 1), dlocal=change(d, "share_local", 1))
        e["state_quarter"] = e.state + e.t.astype(str)
        for name, sub in samples(e):
            rows.append(Within(sub, "dy", "dx").row(wild=True, sample=name, regressor="change in share of quarter shut down") | {"outcome": outcome})
        rows.append(Within(e, "dy", "dknown").row(wild=True, sample="all districts", regressor="known end dates only") | {"outcome": outcome})
        rows.append(Within(e, "dy", "dx", absorb=("unit", "state_quarter")).row(wild=True, sample="within state and quarter", regressor="change in share of quarter shut down") | {"outcome": outcome})
        rows.append(Within(e[~e.state.isin(LONG)], "dy", "dlocal").row(wild=True, sample="without either", regressor="district-specific orders only") | {"outcome": outcome})
        rows.append(leave_one_state_out(e[~e.state.isin(LONG)], "dy", "dx") | {"sample": "without either, leave one state out", "outcome": outcome})
    robust = pd.DataFrame(rows).drop(columns="term")

    # Response by length: change in log count on the change in each length indicator.
    names = list(BINS)
    e = d.assign(dy=change(d, "log_count", 1), **{"d_" + n: change(d, n, 1) for n in names})
    by_length = pd.DataFrame([Within(e, "dy", ["d_" + n, *["d_" + m for m in names if m != n]]).row(wild=True) | {"days": n}
                              for n in names]).drop(columns=["term", "outcome"])
    by_length["district_quarters"] = [int(d[n].sum()) for n in names]

    # Path around the first quarter with more than 30 days shut down, against never-affected districts.
    first = d[d.shutdown_days > 30].groupby("unit").t.min().rename("first_long")
    e = d.join(first, on="unit")
    e = e[e.first_long.notna() | e.groupby("unit").shutdown_days.transform("max").eq(0)]
    path = event_study(e, "first_long", "log_count_per_user", leads=4, lags=6, wild=True)

    holdout = pd.concat([holdout_tests(d, "share", shift=s, k=1, group=g, geography="district") for s in (0, 1) for g in ("t", "state_t")])
    # Where the later-years result comes from: Manipur's share of it, and the rule's prediction for Manipur quarter by quarter.
    # Both sides are relative to all districts that quarter, as in `holdout_tests`.
    coef = holdout.query("shift == 0 and compared_within == 'quarter' and year != 'pooled'").set_index("year").coef_share
    e = d.assign(dy=change(d, "log_count", 1), dx=change(d, "share", 1)).dropna(subset=["dy", "dx"])
    e = e[e.year.isin(list(coef.index))]
    e = e.assign(actual=e.dy - e.groupby("t").dy.transform("mean"), change_in_share=e.dx - e.groupby("t").dx.transform("mean"))
    e["predicted"] = e.change_in_share * e.year.map(coef).astype(float)
    e["e0"], e["e1"], e["manipur"] = e.actual**2, (e.actual - e.predicted) ** 2, e.state.eq("manipur")
    years = pd.DataFrame([{"year": y, "r2_oos": 1 - g.e1.sum() / g.e0.sum(), "r2_oos_without_manipur": 1 - g.e1[~g.manipur].sum() / g.e0[~g.manipur].sum(),
                           "manipur_share_of_differences": g.e0[g.manipur].sum() / g.e0.sum(), "manipur_share_of_rule_error": g.e1[g.manipur].sum() / g.e1.sum()}
                          for y, g in e.groupby("year")])
    quarters = e[e.manipur].groupby(["year", "quarter"], as_index=False)[["change_in_share", "actual", "predicted"]].mean()
    save_tests("internet_shutdowns", tests=tests, robustness=robust, by_length=by_length, event_path=path, holdout=holdout, holdout_manipur_years=years, holdout_manipur_quarters=quarters)
    main_row = tests.query("outcome == 'log_count' and shift == 0").iloc[0]
    rest = robust.query("sample == 'without either' and outcome == 'log_count' and regressor == 'change in share of quarter shut down'").iloc[0]
    log_idea("internet_shutdowns", "Internet shutdowns suppress payments", "district x quarter", "2018 Q1-2026 Q3",
             "quarter-on-quarter change in log count on change in the share of the quarter under shutdown",
             main_row, verdict="promising", holdout_r2=holdout.query("shift == 0 and year == 'pooled' and compared_within == 'quarter'").r2_oos.iloc[0],
             note=f"a fully shut quarter cuts transactions by about {100 * (1 - np.exp(main_row.estimate)):.0f}%; long shutdowns are all in Jammu and Kashmir or Manipur and came with unrest; "
                  f"outside both the estimate is {rest.estimate:.2f} (bootstrap p {rest.p_wild:.2f})")
    cols = ["outcome", "sample", "regressor", "estimate", "se", "p", "p_wild", "n", "loo_min", "loo_max"]
    print(tests[["outcome", "shift", "estimate", "se", "p", "p_wild", "partial_r2", "n", "units"]].round(4).to_string(index=False))
    print(robust[cols].round(4).to_string(index=False))
    print(by_length.round(4).to_string(index=False))
    print(path[["relative_quarter", "estimate", "se", "p", "p_wild", "n", "units"]].round(4).to_string(index=False))
    print(holdout[["shift", "year", "n_test", "rmse_baseline", "rmse_with_x", "gain_pct", "states_improved", "states"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
