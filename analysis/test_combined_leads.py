"""Do the three well-timed leads explain more together than apart, in years the rule has not seen?

Goods arriving in a state, two-wheeler registrations and phones running a Speedtest each move
with payments in the right order (test_eway_bills_checks.py, test_vahan_districts.py,
test_ookla_speedtest.py). Here their year-on-year growth rates enter one model, fitted on
earlier years and judged on 2024, 2025 and 2026 (`holdout_tests`): of the differences in payment
growth between places in a quarter, what share does the rule explain? No past payments are used.

Two levels: 33 states, and the district areas built from 2011 census districts. Goods arriving
is a state figure, so district areas are compared across India when it is included, and with
the rest of their state when only the two district series are used. Every row of one comparison
uses the same area-quarters, those where each lead is known in the quarter and the one before.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, census_clusters, change, earlier, holdout_tests, save_tests
from test_eway_bills_checks import panel as goods_panel
from test_vahan_districts import panel as vehicle_areas
from test_vahan_registrations import panel as vehicle_states

LEADS = {"log_arriving": "goods arriving", "log_two_wheelers": "two-wheelers registered", "log_devices": "phones running a test"}
LOCAL = ["log_two_wheelers", "log_devices"]
YEARS = (2024, 2025, 2026)


def devices(level):
    """Log of mobile devices that ran a Speedtest, by state or census area and quarter (at least 50 runs)."""
    if level == "state":
        o = pd.read_csv(DATA / "ookla_speedtest" / "state_quarter.csv").query("network == 'mobile'").rename(columns={"state": "unit"})
    else:
        o = pd.read_csv(DATA / "ookla_speedtest" / "district_quarter.csv").query("network == 'mobile'")
        o["unit"] = (o.state + "|" + o.district).map(census_clusters()[1])
        o = o.drop_duplicates(["state", "polygon_name", "year", "quarter"]).groupby(["unit", "year", "quarter"], as_index=False)[["tests", "devices"]].sum()
    return o.assign(log_devices=np.log(o.devices.where(o.tests >= 50)))[["unit", "year", "quarter", "log_devices"]]


def panel(level):
    goods = goods_panel()[["state", "year", "quarter", "log_arriving"]]
    if level == "state":
        d = vehicle_states().merge(devices(level).rename(columns={"unit": "state"}), how="left", on=["state", "year", "quarter"], validate="one_to_one")
    else:
        d = vehicle_areas().merge(devices(level), how="left", on=["unit", "year", "quarter"], validate="one_to_one")
    d = d.drop(columns="log_arriving", errors="ignore").merge(goods, how="left", on=["state", "year", "quarter"], validate="many_to_one")
    return d.sort_values(["unit", "t"], ignore_index=True)


def known(d, xs):
    """Unit-quarters where the growth of every series in `xs` is known in the quarter and the one before."""
    g = d[["unit", "t"]].assign(**{x: change(d, x) for x in xs})
    return (g[xs].notna().all(axis=1) & earlier(g, xs, 1).notna().all(axis=1)).to_numpy()


def main():
    rows, joint = [], []
    for level, name, group, xs in [("state", "33 states", "t", list(LEADS)), ("area", "district areas", "t", list(LEADS)), ("area", "district areas", "state_t", LOCAL)]:
        d = panel(level)
        mask = known(d, xs)
        for outcome in ("log_count", "log_value"):
            for shift, timing in [(0, "same quarter"), (1, "previous quarter")]:
                for use, label in [*[([x], LEADS[x]) for x in xs], (xs, "all together")]:
                    h = holdout_tests(d, use, outcome=outcome, shift=shift, years=YEARS, group=group, rows=mask, geography=name)
                    rows.append(h.assign(leads=label, timing=timing))
            f = d.assign(dy=change(d, outcome), state_t=d.state + "|" + d.t.astype(str), **{"d_" + x: change(d, x) for x in xs})[mask]
            for x in xs:
                fit = Within(f, "dy", ["d_" + x, *["d_" + o for o in xs if o != x]], absorb=("unit", group))
                joint.append(fit.row(wild=level == "state", geography=name, lead=LEADS[x], compared_within="quarter" if group == "t" else "state and quarter") | {"outcome": outcome})
    holdout, joint = pd.concat(rows, ignore_index=True), pd.DataFrame(joint)
    save_tests("combined_leads", holdout=holdout, joint=joint)
    pooled = holdout[holdout.year == "pooled"]
    print(pooled[["geography", "compared_within", "outcome", "timing", "leads", "n_test", "rmse_baseline", "r2_oos", "r2_low", "r2_high", "gain_pct", "states_improved", "states"]].round(4).to_string(index=False))
    together = holdout[(holdout.leads == "all together") & (holdout.year != "pooled")]
    print(together[["geography", "compared_within", "outcome", "timing", "year", "n_train", "n_test", "r2_train", "r2_oos"]].round(3).to_string(index=False))
    print(joint.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
