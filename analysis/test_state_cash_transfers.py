"""Cash transfers to women and payments: staggered state schemes against Pulse, 2018 Q1 to 2026 Q3.

Thirteen states with a dated scheme are compared with thirteen that budget none. The tests
are the four-quarter change in log payments on the four-quarter change in the scheme flag
(growth in the first year of a scheme), the same for rupees transferred per resident, and
the path of payments by quarter around the first payment.
"""

import pandas as pd

from predictors import DATA, OUTCOMES, event_study, growth_tests, log_idea, pulse_panel, save_tests

CATEGORIES = ["log_retail_count", "log_p2p_count"]


def panel():
    key = ["state", "year", "quarter"]
    s = pd.read_csv(DATA / "state_cash_transfers" / "state_quarter.csv").dropna(subset=["scheme_active"])
    d = pulse_panel("state").merge(s, how="inner", on=key, validate="one_to_one")
    population = pd.read_csv(DATA / "population" / "population_2024.csv").set_index("state").projected_population_2024
    d["transfer_inr_hundred_per_resident"] = d.transfer_inr_crore_q.fillna(0).where(d.scheme_active.eq(0) | d.transfer_inr_crore_q.notna()) * 1e7 / d.state.map(population) / 100
    d["first_payment"] = d.state.map(d[d.scheme_active.eq(1)].groupby("state").t.min())
    return d


def main():
    d = panel()
    tests = pd.concat([growth_tests(d, x, OUTCOMES + CATEGORIES, shifts=(0, -4), geography="state")
                       for x in ("scheme_active", "transfer_inr_hundred_per_resident")])
    paths = pd.concat([event_study(d, "first_payment", y, wild=True).assign(outcome=y) for y in ("log_count", "log_value", "log_count_per_user")])
    save_tests("state_cash_transfers", tests=tests, event_path=paths)
    row = tests.query("term == 'scheme_active' and outcome == 'log_count' and shift == 0").iloc[0]
    log_idea("state_cash_transfers", "State cash transfers to women raise payments", "state x quarter", "2019 Q1-2026 Q3",
             "four-quarter change in log count on four-quarter change in the scheme flag (13 states with a scheme, 13 without)", row, verdict="no signal",
             note="counts grow about 7% more slowly in the year a scheme starts, but by the same amount in the year before it starts, so this is a difference in trend between the two groups of states; transaction value shows nothing")
    print(tests.query("outcome in ['log_count', 'log_value', 'log_retail_count']")[["term", "outcome", "shift", "estimate", "se", "p", "p_wild", "n", "units"]].round(4).to_string(index=False))
    print(paths.pivot(index="relative_quarter", columns="outcome", values="estimate").round(3).to_string())


if __name__ == "__main__":
    main()
