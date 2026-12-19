"""District make-up in 2011 and payments in 2025: Census 2011 against Pulse, 609 district clusters.

Outcomes are transactions and registered users per 2011 resident in 2025, and the growth of
transactions from 2019 to 2025. Regressors are 2011 household and population shares, in units
of ten percentage points. State fixed effects compare districts within a state. The last check
predicts each state's districts from coefficients fitted on the other states.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, census_clusters, cluster_panel, held_out_state_r2, holdout_tests, log_idea, save_tests, within_fit

SHARES = {  # name: (numerator columns, denominator columns)
    "urban": (["population_urban"], ["population_total"]),
    "literate": (["literates"], ["population_total", "-population_age_0_6"]),
    "mobile_phone": (["hh_mobile_only", "hh_landline_and_mobile"], ["hh_enumerated"]),
    "computer_with_internet": (["hh_computer_internet"], ["hh_enumerated"]),
    "banking": (["hh_banking"], ["hh_enumerated"]),
    "television": (["hh_television"], ["hh_enumerated"]),
    "two_wheeler": (["hh_two_wheeler"], ["hh_enumerated"]),
    "electric_lighting": (["hh_lighting_electricity"], ["hh_enumerated"]),
    "farm_workers": (["cultivators", "agricultural_labourers"], ["workers_total"]),
    "scheduled_tribe": (["st_population"], ["population_total"]),
    "scheduled_caste": (["sc_population"], ["population_total"]),
}
JOINT = ["urban", "literate", "mobile_phone", "computer_with_internet", "banking", "farm_workers"]
OUTCOMES = {
    "log_count_per_resident_2025": "transactions in 2025 per 2011 resident",
    "log_users_per_resident_2025": "registered users at 2025 Q4 per 2011 resident",
    "log_value_per_resident_2025": "transaction value in 2025 per 2011 resident",
    "count_growth_2019_2025": "growth in transactions, 2019 to 2025",
}


def total(frame, columns):
    return sum(-frame[c[1:]] if c.startswith("-") else frame[c] for c in columns)


def clusters():
    codes, _ = census_clusters()
    c = pd.read_csv(DATA / "census2011_districts" / "district.csv")
    c = c.assign(unit=c.census2011_code.map(codes)).groupby("unit").sum(numeric_only=True)
    x = pd.DataFrame({name: 10 * total(c, top) / total(c, bottom) for name, (top, bottom) in SHARES.items()})  # 1 = ten points
    x["log_density"] = np.log(c.population_total / c.area_km2)
    p = cluster_panel()
    year = p.groupby(["unit", "state", "year"])[["transaction_count", "transaction_value_inr"]].sum(min_count=4).reset_index()
    wide = year.pivot(index=["unit", "state"], columns="year", values="transaction_count")
    d = wide[[2019, 2025]].set_axis(["count_2019", "count_2025"], axis=1).reset_index("state")
    d["value_2025"] = year[year.year.eq(2025)].set_index("unit").transaction_value_inr
    d["users_2025"] = p[p.year.eq(2025) & p.quarter.eq(4)].set_index("unit").registered_users
    d = d.join(x).join(c.population_total)
    d["log_count_per_resident_2025"] = np.log(d.count_2025 / d.population_total)
    d["log_users_per_resident_2025"] = np.log(d.users_2025 / d.population_total)
    d["log_value_per_resident_2025"] = np.log(d.value_2025 / d.population_total)
    d["count_growth_2019_2025"] = np.log(d.count_2025 / d.count_2019)
    d["log_count_per_resident_2019"] = np.log(d.count_2019 / d.population_total)
    return d.reset_index()


def main():
    d = clusters()
    xs = [*SHARES, "log_density"]
    single, joint, summary = [], [], []
    for y, label in OUTCOMES.items():
        for x in xs:
            single.append(Within(d, y, x, absorb=("state",)).row(wild=True, model="one at a time"))
        for x in JOINT:
            joint.append(Within(d, y, [x, *[o for o in JOINT if o != x]], absorb=("state",)).row(wild=True, model="joint"))
        _, r2, n = within_fit(d, y, JOINT)
        _, r2_all, _ = within_fit(d, y, xs)
        summary.append({"outcome": y, "description": label, "n": n, "within_state_r2_joint": r2, "within_state_r2_all": r2_all,
                        "held_out_state_r2_joint": held_out_state_r2(d, y, JOINT), "held_out_state_r2_all": held_out_state_r2(d, y, xs),
                        "held_out_state_r2_urban_only": held_out_state_r2(d, y, ["urban"]),
                        "held_out_state_r2_mobile_only": held_out_state_r2(d, y, ["mobile_phone"])})
    # Catch-up: is growth explained by where a district started, once its 2011 make-up is known?
    catch_up = pd.DataFrame([Within(d, "count_growth_2019_2025", ["log_count_per_resident_2019", *extra], absorb=("state",)).row(wild=True, controls=", ".join(extra) or "none")
                             for extra in ([], JOINT)])
    single, joint, summary = pd.DataFrame(single), pd.DataFrame(joint), pd.DataFrame(summary)
    # Do the 2011 shares help forecast the next quarter, once last quarter's level is known?
    p = cluster_panel().merge(d[["unit", *JOINT]], on="unit", validate="many_to_one")
    holdout = pd.concat([holdout_tests(p, JOINT, outcome=y, geography="district area") for y in ("log_count", "log_value", "log_users")])
    save_tests("census2011_districts", single=single, joint=joint, fit=summary, catch_up=catch_up, holdout=holdout)
    row = single.query("outcome == 'log_count_per_resident_2025' and term == 'mobile_phone'").iloc[0]
    fit = summary.set_index("outcome").loc["log_count_per_resident_2025"]
    log_idea("census2011_districts", "A district's 2011 make-up predicts where payments are used", "609 district clusters, one cross-section", "2011 and 2025",
             "log transactions per resident in 2025 on the 2011 share of households with a mobile phone (per ten points), within state", row, verdict="promising",
             note=f"six 2011 shares explain {100 * fit.within_state_r2_joint:.0f}% of within-state differences in 2025 transactions per resident, {100 * fit.held_out_state_r2_joint:.0f}% "
                  "when each state is predicted from the others; a level relation: added to last quarter's level, the shares do not improve next-quarter forecasts")
    show = ["outcome", "term", "estimate", "se", "p", "p_wild", "partial_r2", "n"]
    print(single[show].round(4).to_string(index=False))
    print(joint[show].round(4).to_string(index=False))
    print(summary.drop(columns="description").round(3).to_string(index=False))
    print(holdout.query("year == 'pooled'")[["outcome", "n_test", "gain_pct", "states_improved", "states"]].round(3).to_string(index=False))
    print(catch_up[["controls", "estimate", "se", "p", "p_wild", "partial_r2", "n"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
