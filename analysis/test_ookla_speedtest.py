"""Mobile internet speed and payments: Ookla Speedtest tiles against Pulse, 2019 Q1 to 2026 Q3.

Speedtest results are averaged over each district's map polygon (734 polygons; Pulse districts
that share one are summed). The four-quarter change in log payments is related to the
four-quarter change in log download speed on mobile networks and in log Speedtest runs.
Quarters with fewer than 50 runs in a polygon are left out. 5G arrived city by city from
October 2022 and raised measured speeds about eightfold, so the periods are also split there.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, change, earlier, holdout_tests, leave_one_state_out, log_idea, save_tests

STATE_QUARTER = ("unit", "state_t")
SERIES = {"log_download": "download speed", "log_tests": "Speedtest runs", "log_devices": "devices running a test"}


def panel(network="mobile"):
    key = ["state", "polygon_name", "year", "quarter"]
    o = pd.read_csv(DATA / "ookla_speedtest" / "district_quarter.csv").query("network == @network")
    p = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz").merge(o[["state", "district", "polygon_name"]].drop_duplicates(), on=["state", "district"])
    d = p.groupby(key, as_index=False)[["transaction_count", "transaction_value_inr", "registered_users"]].sum(min_count=1)
    d = d.merge(o.drop_duplicates(key)[key + ["tests", "devices", "download_mbps"]], how="left", on=key, validate="one_to_one")
    d["unit"], d["t"] = d.state + "|" + d.polygon_name, d.year * 4 + d.quarter - 1
    d["state_t"] = d.state + "|" + d.t.astype(str)
    d["log_count"], d["log_value"], d["log_users"] = (np.log(d[c].where(d[c] > 0)) for c in ("transaction_count", "transaction_value_inr", "registered_users"))
    enough = d.tests >= 50
    d["log_download"], d["log_tests"], d["log_devices"] = np.log(d.download_mbps.where(enough)), np.log(d.tests.where(enough)), np.log(d.devices.where(enough))
    return d.sort_values(["unit", "t"], ignore_index=True)


def fit(d, outcome, x, shift=0, absorb=STATE_QUARTER, wild=True, **labels):
    e = d.assign(dy=change(d, outcome), dx=change(d, x))
    if shift:
        e["dx"] = earlier(e, "dx", shift)["dx"]
    return Within(e, "dy", "dx", absorb=absorb).row(wild=wild, **labels) | {"outcome": outcome, "term": x, "shift": shift}


def main():
    d = panel()
    rows = []
    for x in SERIES:
        for outcome in ("log_count", "log_value", "log_users"):
            for name, absorb in [("district and quarter", ("unit", "t")), ("district, and state by quarter", STATE_QUARTER)]:
                for shift in (0, 1, -4):
                    rows.append(fit(d, outcome, x, shift, absorb, wild=outcome == "log_count", compared_within=name, measure=SERIES[x]))
    tests = pd.DataFrame(rows)
    rows = []
    for x in SERIES:
        for name, frame in [("before 5G (changes through 2022 Q3)", d[d.t <= 2022 * 4 + 2]), ("5G arrives (2022 Q4 to 2023 Q4)", d[d.t.between(2021 * 4 + 3, 2023 * 4 + 3)]),
                            ("after (2024 onward)", d[d.t >= 2023 * 4])]:
            rows.append(fit(frame, "log_count", x, sample=name, measure=SERIES[x]))
        e = d.assign(dy=change(d, "log_count"), dx=change(d, x))
        rows.append(leave_one_state_out(e, "dy", "dx", absorb=STATE_QUARTER) | {"sample": "leave one state out", "measure": SERIES[x]})
    robust = pd.DataFrame(rows)
    d["growth_download"], d["growth_tests"], d["growth_devices"] = change(d, "log_download"), change(d, "log_tests"), change(d, "log_devices")
    holdout = pd.concat([holdout_tests(d, x, outcome="log_count", shift=s, geography="district") for x in ("growth_download", "growth_tests", "growth_devices") for s in (0, 1)])
    save_tests("ookla_speedtest", tests=tests, robustness=robust, holdout=holdout)
    pick = lambda x, shift=0: tests.query("term == @x and compared_within == 'district, and state by quarter' and outcome == 'log_count' and shift == @shift").iloc[0]
    speed, devices = pick("log_download"), pick("log_devices")
    recent = robust.query("measure == 'devices running a test' and sample == 'after (2024 onward)'").iloc[0]
    gain = holdout.query("regressors == 'growth_devices' and shift == 0 and year == 'pooled'").iloc[0]
    log_idea("ookla_speedtest", "Faster mobile internet predicts payments", "734 district polygons x quarter", "2020 Q1-2026 Q3",
             "four-quarter change in log count on four-quarter change in log mobile download speed, within state and quarter", speed, verdict="no signal",
             holdout_gain_pct=holdout.query("regressors == 'growth_download' and shift == 0 and year == 'pooled'").gain_pct.iloc[0],
             note="measured speed is unrelated to payments before, during and after the arrival of 5G")
    log_idea("ookla_devices", "Smartphone activity predicts payments", "734 district polygons x quarter", "2020 Q1-2026 Q3",
             "four-quarter change in log count on four-quarter change in log devices running a Speedtest, within state and quarter", devices, verdict="promising, small",
             holdout_gain_pct=gain.gain_pct,
             note=f"the previous quarter's change also predicts ({pick('log_devices', 1).estimate:.3f}) and next year's does not ({pick('log_devices', -4).estimate:.3f}); "
                  f"smaller from 2024 ({recent.estimate:.3f}, bootstrap p {recent.p_wild:.3f}); forecast error {gain.gain_pct:+.1f}%, better in {int(gain.states_improved)} of {int(gain.states)} states")
    show = ["estimate", "se", "p", "p_wild", "n", "units", "clusters"]
    print(tests[["measure", "compared_within", "outcome", "shift", *show]].round(4).to_string(index=False))
    print(robust[["measure", "sample", *show, "loo_min", "loo_max"]].round(4).to_string(index=False))
    print(holdout.query("year == 'pooled'")[["regressors", "shift", "n_test", "rmse_baseline", "rmse_with_x", "gain_pct", "states_improved", "states"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
