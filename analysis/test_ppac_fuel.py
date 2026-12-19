"""Fuel sales and payments: PPAC state sales against Pulse, financial years 2018-19 to 2025-26.

PPAC publishes state sales by year, not by month. The annual change in log payments (April to
March) is related to the annual change in log petrol, diesel, LPG and all-product sales with
state and year fixed effects. Jammu and Kashmir, Ladakh and Lakshadweep are left out of the
main sample because their fuel series jump when Ladakh is split off and Lakshadweep starts.
"""

import numpy as np
import pandas as pd

from predictors import DATA, growth_tests, leave_one_state_out, log_idea, save_tests

OUTCOMES = ["log_count", "log_value", "log_count_per_user"]
SERIES = {"log_petrol": "petrol_thousand_tonnes", "log_diesel": "diesel_thousand_tonnes", "log_lpg": "lpg_thousand_tonnes", "log_all_products": "total_products_thousand_tonnes"}
JUMPS = ["jammu and kashmir", "ladakh", "lakshadweep"]


def panel():
    key = ["state", "fy_start"]
    p = pd.read_csv(DATA / "phonepe_pulse" / "state_quarter.csv.gz")
    p["fy_start"] = p.year - p.quarter.eq(1)
    groups = p.groupby(key)
    year = groups[["transaction_count", "transaction_value_inr"]].sum()[groups.quarter.nunique().eq(4)]
    year["registered_users"] = p[p.quarter.eq(1)].assign(fy_start=lambda x: x.year - 1).set_index(key).registered_users
    d = year.join(pd.read_csv(DATA / "ppac_fuel" / "state_fy.csv").set_index(key)[list(SERIES.values())], how="left").reset_index()
    d["unit"], d["t"] = d.state, d.fy_start
    d["log_count"], d["log_value"] = np.log(d.transaction_count), np.log(d.transaction_value_inr)
    d["log_count_per_user"] = d.log_count - np.log(d.registered_users)
    for name, column in SERIES.items():
        d[name] = np.log(d[column].where(d[column] > 0))
    return d.sort_values(["unit", "t"], ignore_index=True)


def main():
    d = panel()
    main_sample = d[~d.state.isin(JUMPS)]
    tests = pd.concat([growth_tests(frame, x, OUTCOMES, k=1, shifts=(0, 1, -1), geography="state, financial year", sample=name)
                       for name, frame in [("33 states", main_sample), ("all 36", d)] for x in SERIES])
    e = main_sample.assign(dy=main_sample.groupby("unit").log_value.diff(), dx=main_sample.groupby("unit").log_all_products.diff())
    loo = leave_one_state_out(e, "dy", "dx")
    save_tests("ppac_fuel", tests=tests)
    row = tests.query("sample == '33 states' and term == 'log_all_products' and outcome == 'log_count' and shift == 0").iloc[0]
    value = tests.query("sample == '33 states' and term == 'log_all_products' and outcome == 'log_value'").set_index("shift")
    log_idea("ppac_fuel", "Fuel sales predict payments", "state x financial year", "2019-20 to 2025-26",
             "annual change in log count on annual change in log sales of all petroleum products", row, verdict="weak",
             note=f"transaction value {value.estimate[0]:.2f} (bootstrap p {value.p_wild[0]:.2f}, {loo['loo_min']:.2f} to {loo['loo_max']:.2f} dropping one state; next year's change {value.estimate[-1]:.2f}); "
                  "only seven annual changes, since PPAC does not publish state sales by month")
    print(tests.query("shift in [0, -1] and outcome in ['log_count', 'log_value']")[["sample", "term", "shift", "outcome", "estimate", "se", "p", "p_wild", "n", "clusters"]].round(3).to_string(index=False))
    print(loo)


if __name__ == "__main__":
    main()
