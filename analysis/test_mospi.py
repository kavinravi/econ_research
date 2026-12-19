"""Prices, household spending and payments: MoSPI state CPI and HCES against Pulse.

The four-quarter change in log payments is related to the four-quarter change in the log
consumer price index (state inflation), always within one index base. Household spending per
person from the 2023-24 survey is compared with payments per resident across states.
"""

import numpy as np
import pandas as pd

from predictors import DATA, growth_tests, holdout_tests, log_idea, pulse_panel, save_tests

OUTCOMES = ["log_count", "log_value", "log_ticket", "log_count_per_user"]


def prices():
    c = pd.read_csv(DATA / "mospi_cpi" / "state_quarter.csv").query("sector == 'combined'")
    d = pulse_panel("state").merge(c, how="left", on=["state", "year", "quarter"], validate="one_to_one")
    for kind in ("general", "food"):
        old, new = np.log(d[f"cpi_{kind}_index_base2012"]), np.log(d[f"cpi_{kind}_index_base2024"])
        past = d[["unit", "t"]].merge(d.assign(t=d.t + 4, old=old, new=new)[["unit", "t", "old", "new"]], how="left", on=["unit", "t"])
        inflation = (old - past.old.to_numpy()).fillna(new - past.new.to_numpy())   # year-on-year, within one base
        d[f"inflation_{kind}"] = inflation
        d[f"log_cpi_{kind}"] = inflation.groupby(d.unit).cumsum().where(inflation.notna())  # only its changes are used
    return d


def spending():
    h = pd.read_csv(DATA / "mospi_hces" / "state.csv").query("survey_year == '2023-24'").pivot(index="state", columns="sector", values="mpce_inr")
    p = pulse_panel("state").query("year == 2024")
    population = pd.read_csv(DATA / "population" / "population_2024.csv").set_index("state").projected_population_2024
    year = p.groupby("state")[["transaction_count", "transaction_value_inr"]].sum().join(p[p.quarter.eq(4)].set_index("state").registered_users)
    d = np.log(year.div(population, axis=0).dropna()).join(np.log(h))
    rows = []
    for outcome in year.columns:
        for sector in ("rural", "urban"):
            rows.append({"outcome": f"log {outcome} per resident, 2024", "regressor": f"log {sector} spending per person, 2023-24", "n": len(d),
                         "slope": np.polyfit(d[sector], d[outcome], 1)[0], "r2": d[sector].corr(d[outcome]) ** 2})
    return pd.DataFrame(rows)


def main():
    d = prices()
    rows = []
    for kind in ("general", "food"):
        e = d.assign(dx=d[f"inflation_{kind}"])
        from predictors import Within, change
        for outcome in OUTCOMES:
            e["dy"] = change(e, outcome)
            rows.append(Within(e, "dy", "dx").row(wild=True, geography="state") | {"outcome": outcome, "term": f"inflation, {kind}"})
    tests = pd.DataFrame(rows)
    cross = spending()
    save_tests("mospi", tests=tests, spending=cross)
    row = tests.query("term == 'inflation, general' and outcome == 'log_value'").iloc[0]
    log_idea("mospi_cpi", "State inflation predicts payment value", "state x quarter", "2018 Q1-2026 Q3",
             "four-quarter change in log transaction value on the four-quarter change in log CPI", row, verdict="no signal",
             note=f"counts and value per transaction also show nothing; household spending per person explains at most {100 * cross.r2.max():.0f}% of state differences in payments per resident")
    print(tests[["term", "outcome", "estimate", "se", "p", "p_wild", "n", "units"]].round(4).to_string(index=False))
    print(cross.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
