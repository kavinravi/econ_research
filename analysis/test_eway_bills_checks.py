"""Goods arriving in a state and payments: timing, kinds of movement, and overlap with vehicles.

An e-way bill is the permit a consignment of goods needs before it moves. Bills for goods
arriving from other states grow with a state's payments (test_gst_revenue.py). Further checks:
which movement carries it (arriving, leaving, within the state; number or rupee value of bills),
whether goods lead payments or follow them, whether the relation holds in later years, and whether it says
anything that vehicle registrations do not.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, binned, change, earlier, holdout_tests, pulse_panel, save_tests
from test_gst_revenue import quarterly
from test_vahan_registrations import panel as vehicle_panel

FLOWS = {"log_arriving": "eway_bills_incoming", "log_leaving": "eway_bills_outgoing", "log_within": "eway_bills_within_state",
         "log_arriving_value": "eway_value_incoming_inr_crore", "log_leaving_value": "eway_value_outgoing_inr_crore", "log_within_value": "eway_value_within_state_inr_crore"}
LABELS = {"log_arriving": "bills for goods arriving from other states", "log_leaving": "bills for goods leaving for other states", "log_within": "bills for goods moving within the state",
          "log_arriving_value": "rupee value of goods arriving", "log_leaving_value": "rupee value of goods leaving", "log_within_value": "rupee value of goods moving within the state"}
OUTCOMES = ["log_count", "log_value"]


def panel():
    e = pd.read_csv(DATA / "gst_revenue" / "eway_state_month.csv").query("row_type == 'state'")
    d = pulse_panel("state").merge(quarterly(e, list(FLOWS.values())), how="left", on=["state", "year", "quarter"], validate="one_to_one")
    for name, column in FLOWS.items():
        d[name] = np.log(d[column].where(d[column] > 0))
    return d


def fit(d, outcome, x, k=4, shift=0, controls=(), wild=True, **labels):
    e = d.assign(dy=change(d, outcome, k), dx=change(d, x, k), **{"c_" + c: change(d, c, k) for c in controls})
    if shift:
        e["dx"] = earlier(e, "dx", shift)["dx"]
    return Within(e, "dy", ["dx", *["c_" + c for c in controls]]).row(wild=wild, **labels) | {"outcome": outcome, "term": x, "shift": shift, "k": k}


def main():
    d = panel()
    flows = pd.DataFrame([fit(d, y, x, flow=LABELS[x]) for x in FLOWS for y in OUTCOMES])
    together = pd.DataFrame([fit(d, y, x, controls=[o for o in ("log_arriving", "log_leaving", "log_within") if o != x], flow=LABELS[x])
                             for x in ("log_arriving", "log_leaving", "log_within") for y in OUTCOMES])
    # Timing: goods moved earlier (positive shift) or later (negative) than the payments they are compared with
    timing = pd.DataFrame([fit(d, y, "log_arriving", shift=s, wild=s in (-4, 0, 1, 2)) for y in OUTCOMES for s in (-4, -2, -1, 0, 1, 2, 4)]
                          + [fit(d, y, "log_arriving", k=1, shift=s) for y in OUTCOMES for s in (-1, 0, 1)])
    # Later years, from a rule fitted on earlier ones: growth in goods arriving in the same quarter or a quarter ahead (shift 1)
    holdout = pd.concat([holdout_tests(d, "log_arriving", outcome=y, shift=s, geography="state") for y in OUTCOMES for s in (0, 1)])
    # Overlap with vehicle registrations, on the state-quarters where both exist
    v = vehicle_panel()[["state", "year", "quarter", "log_vehicles"]]
    b = d.merge(v, on=["state", "year", "quarter"], validate="one_to_one")
    b = b[b.log_vehicles.notna() & b.log_arriving.notna()]
    rows = []
    for y in OUTCOMES:
        rows.append(fit(b, y, "log_arriving", model="goods arriving alone"))
        rows.append(fit(b, y, "log_vehicles", model="vehicle registrations alone"))
        rows.append(fit(b, y, "log_arriving", controls=["log_vehicles"], model="both together"))
        rows.append(fit(b, y, "log_vehicles", controls=["log_arriving"], model="both together"))
    overlap = pd.DataFrame(rows)
    # The same later-year check on the vehicle sample (2024-2026): goods, vehicles, and both
    both = pd.concat([holdout_tests(b, xs, outcome=y, years=(2024, 2025, 2026), geography="state").query("year == 'pooled'")
                      for y in OUTCOMES for xs in ("log_arriving", "log_vehicles", ["log_arriving", "log_vehicles"])])
    e = d.assign(dy=change(d, "log_count"), dv=change(d, "log_value"), dx=change(d, "log_arriving"))
    # Has the link kept its size? The same estimate on the year-on-year changes of earlier and of recent quarters only
    periods = pd.DataFrame([Within(sub, y, "dx").row(wild=True, period=name) | {"outcome": outcome} for y, outcome in [("dy", "log_count"), ("dv", "log_value")]
                            for name, sub in [("to 2022", e[e.year <= 2022]), ("2023 onward", e[e.year >= 2023]), ("2024 onward", e[e.year >= 2024]), ("2025 onward", e[e.year >= 2025])]])
    bins = pd.concat([binned(e, y, "dx", bins=15, outcome=name) for y, name in [("dy", "log_count"), ("dv", "log_value")]])
    spread = pd.DataFrame([{"sd_growth_arriving_within_state_and_quarter": Within(e, "dx", "dy").yt.std()}])
    save_tests("eway_bills_checks", flows=flows, together=together, timing=timing, periods=periods, holdout=holdout, overlap=overlap, holdout_with_vehicles=both, bins=bins, spread=spread)
    show = ["estimate", "se", "p", "p_wild", "n", "clusters"]
    print(flows[["flow", "outcome", *show]].round(3).to_string(index=False))
    print(together[["flow", "outcome", *show]].round(3).to_string(index=False))
    print(timing[["k", "outcome", "shift", *show]].round(3).to_string(index=False))
    print(holdout[["outcome", "shift", "year", "n_test", "rmse_baseline", "rmse_with_x", "gain_pct", "states_improved", "states"]].query("year == 'pooled'").round(4).to_string(index=False))
    print(overlap[["model", "outcome", "term", *show]].round(3).to_string(index=False))
    print(both[["outcome", "regressors", "n_test", "rmse_baseline", "rmse_with_x", "gain_pct", "states_improved", "states"]].round(4).to_string(index=False))
    print(spread.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
