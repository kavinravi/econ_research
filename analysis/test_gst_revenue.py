"""Taxable sales and payments: state GST collections and e-way bills against Pulse.

Quarterly sums by state. The main test relates the four-quarter change in log transactions
to the four-quarter change in log GST collected in the state (CGST + SGST + IGST, which is
one definition throughout; the source stops printing cess by state in April 2025).
"""

import numpy as np
import pandas as pd

from predictors import DATA, OUTCOMES, Within, change, growth_tests, holdout_tests, leave_one_state_out, log_idea, pulse_panel, save_tests

CATEGORIES = ["log_retail_count", "log_p2p_count"]
SERIES = {
    "log_gst": "CGST + SGST + IGST collected in the state",
    "log_sgst_settled": "SGST after IGST settlement (closer to where goods are consumed)",
    "log_eway_origin": "e-way bills raised for goods leaving or moving within the state",
    "log_eway_incoming": "e-way bills for goods arriving from other states",
}


def quarterly(frame, columns):
    """Sum complete quarters; a quarter with a missing or absent month stays missing."""
    frame = frame.assign(quarter=(frame.month - 1) // 3 + 1)
    groups = frame.groupby(["state", "year", "quarter"])[columns]
    return groups.sum(min_count=3).where(groups.count() == 3).reset_index()


def panel():
    g = pd.read_csv(DATA / "gst_revenue" / "state_month.csv").query("row_type == 'state'")
    e = pd.read_csv(DATA / "gst_revenue" / "eway_state_month.csv")
    e = e[e.row_type.eq("state")]
    e["eway_origin"] = e[["eway_bills_within_state", "eway_bills_outgoing"]].sum(axis=1, min_count=2)
    e["eway_incoming"] = e.eway_bills_incoming
    q = quarterly(g, ["gst_gross_ex_cess_inr_crore", "sgst_post_settlement_inr_crore"]).merge(
        quarterly(e, ["eway_origin", "eway_incoming"]), how="outer", on=["state", "year", "quarter"])
    d = pulse_panel("state").merge(q, how="left", on=["state", "year", "quarter"], validate="one_to_one")
    for name, column in zip(SERIES, ["gst_gross_ex_cess_inr_crore", "sgst_post_settlement_inr_crore", "eway_origin", "eway_incoming"]):
        d[name] = np.log(d[column].where(d[column] > 0))
    return d


def robustness(d):
    """Incoming e-way bills: larger states, sub-periods and net of the other series."""
    population = pd.read_csv(DATA / "population" / "population_2024.csv").set_index("state").projected_population_2024
    rows = []
    for outcome in ("log_count", "log_value"):
        d = d.assign(dy=change(d, outcome), dx=change(d, "log_eway_incoming"), dorigin=change(d, "log_eway_origin"), dgst=change(d, "log_gst"))
        samples = {"states above 3 million residents": d[d.state.map(population) > 3e6],
                   "through 2022": d[d.year <= 2022], "2023 on": d[d.year >= 2023]}
        rows += [Within(sub, "dy", "dx").row(wild=True, sample=name) | {"outcome": outcome} for name, sub in samples.items()]
        rows.append(Within(d, "dy", ["dx", "dorigin", "dgst"]).row(wild=True, sample="controlling outgoing bills and GST") | {"outcome": outcome})
        rows.append(leave_one_state_out(d, "dy", "dx") | {"sample": "leave one state out", "outcome": outcome})
    return pd.DataFrame(rows).assign(term="log_eway_incoming")


def main():
    d = panel()
    tests = pd.concat([growth_tests(d, x, OUTCOMES + CATEGORIES, shifts=(0, 1, -4), geography="state") for x in SERIES])
    holdout = pd.concat([holdout_tests(d, x, shift=s, geography="state") for x in SERIES for s in (0, 1)])
    robust = robustness(d)
    save_tests("gst_revenue", tests=tests, holdout=holdout, robustness=robust)

    def main_row(term):
        return tests.query("term == @term and outcome == 'log_count' and shift == 0").iloc[0]

    def gain(term):
        return holdout.query("regressors == @term and shift == 0 and year == 'pooled'").gain_pct.iloc[0]

    loo = robust.query("sample == 'leave one state out' and outcome == 'log_count'").iloc[0]
    log_idea("gst_collections", "GST collections predict payments", "state x quarter", "2019 Q1-2026 Q3",
             "four-quarter change in log count on four-quarter change in log GST collected in the state",
             main_row("log_gst"), verdict="no signal", holdout_gain_pct=gain("log_gst"),
             note="wrong sign for counts, zero for value; SGST after settlement and outgoing e-way bills also not distinguishable from zero")
    log_idea("eway_bills_incoming", "Goods arriving in a state predict payments", "state x quarter", "2019 Q3-2026 Q3",
             "four-quarter change in log count on four-quarter change in log e-way bills for goods arriving from other states",
             main_row("log_eway_incoming"), verdict="promising", holdout_gain_pct=gain("log_eway_incoming"),
             note=f"value elasticity 0.29 (bootstrap p 0.001); next-year placebo near zero; leave-one-state-out {loo.loo_min:.2f} to {loo.loo_max:.2f}; "
                  "one of four series tried from this source, and no pooled holdout gain")
    print(tests.query("shift == 0 and outcome in ['log_count', 'log_value']")[["term", "outcome", "estimate", "se", "p", "p_wild", "n"]].round(4).to_string(index=False))
    print(robust[["outcome", "sample", "estimate", "se", "p_wild", "n", "loo_min", "loo_max"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
