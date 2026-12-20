"""Vehicle purchases and payments by district: new registrations against Pulse, 2021 Q1 to 2026 Q2.

Each transport office is assigned to one district (prepare_vahan_districts.py), and both series
are summed to the 609 areas built from 2011 census districts, which stay fixed while districts
are split. The four-quarter change in log payments is related to the four-quarter change in log
newly registered vehicles. The main model compares each area with its own average growth and
with the other areas of the same state in the same quarter, so a state-wide boom or lockdown
cannot produce the result.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, binned, census_clusters, change, cluster_panel, earlier, holdout_tests, leave_one_state_out, log_idea, pulse_panel, save_tests

OUTCOMES = ["log_count", "log_value", "log_users", "log_count_per_user"]
SERIES = {"log_vehicles": "registrations_total", "log_two_wheelers": "registrations_two_wheeler", "log_cars": "registrations_car"}
STATE_QUARTER = ("unit", "state_t")


def panel(areas=True):
    v = pd.read_csv(DATA / "vahan_registrations" / "district_month.csv")
    v["quarter"] = (v.month - 1) // 3 + 1
    v["unit"] = v.state + "|" + v.district
    base = pulse_panel("district")
    if areas:
        v["unit"] = v.unit.map(census_clusters()[1])
        v, base = v.dropna(subset=["unit"]), cluster_panel()
    # a quarter counts only when all three months are present; offices is the monthly average reporting
    months = v.groupby(["unit", "year", "quarter", "month"], as_index=False)[[*SERIES.values(), "offices"]].sum()
    groups = months.groupby(["unit", "year", "quarter"])
    q = groups[list(SERIES.values())].sum().join(groups.offices.mean())[groups.month.nunique().eq(3)].reset_index()
    d = base.merge(q, how="left", on=["unit", "year", "quarter"], validate="one_to_one")
    for name, column in SERIES.items():
        d[name] = np.log(d[column].where(d[column] > 0))
    d["state_t"] = d.state + "|" + d.t.astype(str)
    return d.sort_values(["unit", "t"], ignore_index=True)


def changes(d, outcome, x="log_vehicles", k=4, shift=0):
    e = d.assign(dy=change(d, outcome, k), dx=change(d, x, k))
    if shift:
        e["dx"] = earlier(e, "dx", shift)["dx"]
    return e


def main():
    d = panel()
    rows = []
    for x in SERIES:
        for outcome in OUTCOMES:
            for shift in (0, 1, -4):
                for name, absorb in [("area and quarter", ("unit", "t")), ("area, and state by quarter", STATE_QUARTER)]:
                    wild = x == "log_vehicles" and outcome in ("log_count", "log_value")
                    rows.append(Within(changes(d, outcome, x, shift=shift), "dy", "dx", absorb=absorb).row(wild=wild, compared_within=name)
                                | {"outcome": outcome, "term": x, "shift": shift})
    tests = pd.DataFrame(rows)

    same_offices = d.offices.eq(earlier(d, "offices", 4)["offices"])
    v = pd.read_csv(DATA / "vahan_registrations" / "state_month.csv")
    v["quarter"] = (v.month - 1) // 3 + 1
    gap = v.assign(gap=(v.registrations_total_by_class / v.registrations_total - 1).abs() > 0.05).groupby(["state", "year", "quarter"]).gap.max()
    flagged = d.join(gap, on=["state", "year", "quarter"]).gap.fillna(False).astype(bool)
    samples = [("all areas", d), ("same offices reporting as a year before", d[same_offices]),
               ("areas with at least 500 registrations a quarter", d[d.groupby("unit").registrations_total.transform("min") >= 500]),
               ("without state-quarters where the source's totals disagree", d[~flagged]),
               ("present-day district labels", panel(areas=False))]
    rows = []
    for outcome in ("log_count", "log_value"):
        for name, frame in samples:
            rows.append(Within(changes(frame, outcome), "dy", "dx", absorb=STATE_QUARTER).row(wild=name == "all areas", sample=name) | {"outcome": outcome})
        for year in (2023, 2024):  # year-on-year changes dated in that year or later
            e = changes(d, outcome)
            rows.append(Within(e[e.year >= year], "dy", "dx", absorb=STATE_QUARTER).row(wild=True, sample=f"{year} onward") | {"outcome": outcome})
        rows.append(Within(changes(d, outcome, k=1), "dy", "dx", absorb=STATE_QUARTER).row(wild=True, sample="quarter-on-quarter changes") | {"outcome": outcome})
        rows.append(leave_one_state_out(changes(d, outcome), "dy", "dx", absorb=STATE_QUARTER) | {"sample": "leave one state out", "outcome": outcome})
    robust = pd.DataFrame(rows).drop(columns="term")

    # Timing: the same model with vehicle growth moved earlier (positive shift) or later (negative shift)
    rows = []
    for x in ("log_vehicles", "log_two_wheelers"):
        for k, shifts in [(4, (-4, 0, 1, 4)), (1, (-1, 0, 1))]:
            for outcome in ("log_count", "log_value"):
                for shift in shifts:
                    fit = Within(changes(d, outcome, x, k=k, shift=shift), "dy", "dx", absorb=STATE_QUARTER)
                    rows.append(fit.row(wild=x == "log_two_wheelers" and k == 4 and shift in (0, -4)) | {"outcome": outcome, "term": x, "shift": shift, "k": k})
    timing = pd.DataFrame(rows)
    spread = pd.DataFrame([{"term": x, "sd_growth_within_state_quarter": Within(changes(d, "log_count", x), "dx", "dy", absorb=STATE_QUARTER).yt.std()} for x in SERIES])

    holdout = pd.concat([holdout_tests(d, x, outcome=y, shift=s, years=(2024, 2025, 2026), group=g, geography="district area")
                         for x in ("log_vehicles", "log_two_wheelers") for y in ("log_count", "log_value") for s in (0, 1) for g in ("state_t", "t")])
    bins = pd.concat([binned(changes(d, y), "dy", "dx", absorb=STATE_QUARTER, outcome=y) for y in ("log_count", "log_value")])
    save_tests("vahan_districts", tests=tests, robustness=robust, timing=timing, spread=spread, holdout=holdout, bins=bins)

    pick = lambda outcome, shift=0: tests.query("term == 'log_vehicles' and compared_within == 'area, and state by quarter' and outcome == @outcome and shift == @shift").iloc[0]
    row, value, lead = pick("log_count"), pick("log_value"), pick("log_count", -4)
    two = timing.query("term == 'log_two_wheelers' and k == 4 and outcome == 'log_count'").set_index("shift")
    national = tests.query("term == 'log_vehicles' and compared_within == 'area and quarter' and outcome == 'log_count' and shift == 0").iloc[0]
    gain = holdout.query("regressors == 'log_vehicles' and outcome == 'log_count' and shift == 0 and year == 'pooled' and compared_within == 'state and quarter'").r2_oos.iloc[0]
    log_idea("vahan_districts", "Vehicle purchases predict payments, district by district", "609 district areas x quarter", "2022 Q1-2026 Q2",
             "four-quarter change in log count on four-quarter change in log newly registered vehicles, within state and quarter", row,
             verdict="real but small within a state", holdout_r2=gain,
             note=f"{national.estimate:.2f} when areas are compared across the country, {row.estimate:.3f} within a state and quarter (value {value.estimate:.3f}, bootstrap p {value.p_wild:.3f}); "
                  f"for all vehicles next year's registrations do as well ({lead.estimate:.3f}), a shared trend; two-wheelers are correctly timed "
                  f"({two.estimate[0]:.3f}, bootstrap p {two.p_wild[0]:.3f}; next year {two.estimate[-4]:.3f}); cars show nothing")
    show = ["estimate", "se", "p", "p_wild", "n", "units", "clusters"]
    print(tests.query("outcome in ['log_count', 'log_value']")[["term", "compared_within", "outcome", "shift", *show]].round(4).to_string(index=False))
    print(robust[["outcome", "sample", *show, "loo_min", "loo_max", "loo_most_influential"]].round(4).to_string(index=False))
    print(timing[["term", "k", "outcome", "shift", *show]].round(4).to_string(index=False))
    print(spread.round(4).to_string(index=False))
    print(holdout.query("year == 'pooled'")[["regressors", "outcome", "shift", "n_test", "rmse_baseline", "rmse_with_x", "gain_pct", "states_improved", "states"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
