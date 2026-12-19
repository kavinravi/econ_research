"""Do the three well-timed leads together beat payment history?

Goods arriving in a state, two-wheeler registrations and phones running a Speedtest each move
with payments in the right order (test_eway_bills_checks.py, test_vahan_districts.py,
test_ookla_speedtest.py), and none sharpens a forecast alone. Here their year-on-year growth
rates are added together to the history-and-calendar forecast, in two ways:

- same quarter: to estimate a quarter's payments before PhonePe publishes them, from series
  that come out earlier;
- previous quarter: to forecast the next quarter.

Two levels: 33 states, and the district areas built from 2011 census districts (goods arriving
is a state figure, so each area carries its state's). Every row of one level uses the same
area-quarters, those where all three leads are known in the quarter and the one before, so the
gains can be compared. Years predicted: 2024, 2025 and 2026, each from the quarters before it.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, census_clusters, change, earlier, holdout_tests, save_tests
from test_eway_bills_checks import panel as goods_panel
from test_vahan_districts import panel as vehicle_areas
from test_vahan_registrations import panel as vehicle_states

LEADS = {"growth_goods": "goods arriving", "growth_two_wheelers": "two-wheelers registered", "growth_devices": "phones running a test"}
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
    goods = goods_panel()
    goods["growth_goods"] = change(goods, "log_arriving")
    goods = goods[["state", "year", "quarter", "growth_goods"]]
    if level == "state":
        d = vehicle_states().merge(devices(level).rename(columns={"unit": "state"}), how="left", on=["state", "year", "quarter"], validate="one_to_one")
    else:
        d = vehicle_areas().merge(devices(level), how="left", on=["unit", "year", "quarter"], validate="one_to_one")
    d = d.merge(goods, how="left", on=["state", "year", "quarter"], validate="many_to_one").sort_values(["unit", "t"], ignore_index=True)
    d["growth_two_wheelers"], d["growth_devices"] = change(d, "log_two_wheelers"), change(d, "log_devices")
    known = d[list(LEADS)].notna().all(axis=1) & earlier(d, list(LEADS), 1).notna().all(axis=1)
    return d, known


def main():
    rows, joint = [], []
    for level, name in [("state", "33 states"), ("area", "district areas")]:
        d, known = panel(level)
        for outcome in ("log_count", "log_value"):
            # outcomes are blanked where a lead is unknown, so every model below is scored on the same rows
            e = d.assign(**{outcome: d[outcome].where(known)})
            for shift, timing in [(0, "same quarter"), (1, "previous quarter")]:
                for xs, label in [*[([x], LEADS[x]) for x in LEADS], (list(LEADS), "all three together")]:
                    h = holdout_tests(e, xs, outcome=outcome, shift=shift, years=YEARS, geography=name)
                    rows.append(h.assign(leads=label, timing=timing))
            f = d.assign(dy=change(d, outcome)).loc[known]
            for x in LEADS:
                joint.append(Within(f, "dy", [x, *[o for o in LEADS if o != x]]).row(wild=level == "state", geography=name, lead=LEADS[x]) | {"outcome": outcome})
    holdout, joint = pd.concat(rows, ignore_index=True), pd.DataFrame(joint)
    save_tests("combined_leads", holdout=holdout, joint=joint)
    pooled = holdout[holdout.year == "pooled"]
    print(pooled[["geography", "outcome", "timing", "leads", "n_test", "rmse_baseline", "rmse_with_x", "gain_pct", "states_improved", "states", "p_state_sign"]].round(4).to_string(index=False))
    together = holdout[(holdout.leads == "all three together") & (holdout.year != "pooled")]
    print(together[["geography", "outcome", "timing", "year", "n_train", "n_test", "gain_pct"]].round(2).to_string(index=False))
    print(joint.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
