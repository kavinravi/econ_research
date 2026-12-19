"""Elections and payments: assembly polling quarters against Pulse, 2018 Q2 to 2026 Q3.

The quarter-on-quarter change in log payments is related to an indicator for a quarter with
assembly polling and one for the quarter before, with state and quarter fixed effects.
National elections fall in the same quarters everywhere and are absorbed.
"""

import pandas as pd

from predictors import DATA, Within, change, log_idea, pulse_panel, save_tests

OUTCOMES = ["log_count", "log_value", "log_count_per_user", "log_retail_count", "log_p2p_count"]
TERMS = ["assembly_poll_quarter", "assembly_pre_quarter"]


def main():
    e = pd.read_csv(DATA / "elections" / "state_quarter.csv")
    d = pulse_panel("state").merge(e, how="left", on=["state", "year", "quarter"], validate="one_to_one")
    d["mcc_share"] = d.mcc_assembly_days_in_quarter / 91
    rows = []
    for outcome in OUTCOMES:
        d["dy"] = change(d, outcome, 1)
        rows += [Within(d, "dy", [t, *[o for o in TERMS if o != t]]).row(wild=True) | {"outcome": outcome, "term": t} for t in TERMS]
        rows.append(Within(d, "dy", "mcc_share").row(wild=True) | {"outcome": outcome, "term": "share of quarter under the assembly code of conduct"})
    tests = pd.DataFrame(rows)
    save_tests("elections", tests=tests)
    row = tests.query("term == 'assembly_poll_quarter' and outcome == 'log_count'").iloc[0]
    log_idea("elections", "Election periods shift payments", "state x quarter", "2018 Q2-2026 Q3",
             "quarter-on-quarter change in log count on an assembly polling-quarter indicator (57 polling state-quarters)", row, verdict="no signal",
             note="the quarter before polling and days under the code of conduct also show nothing, for counts, value and categories")
    print(tests[["term", "outcome", "estimate", "se", "p", "p_wild", "n"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
