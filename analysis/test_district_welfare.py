"""Poverty, women's phones and payments: NFHS-based district estimates against Pulse.

Units are the 720 districts of the India Policy Insights estimates (2022 boundaries); Pulse
districts created later are added to their parent. Outcomes are transactions and registered
users per resident in 2025 and transaction growth from 2019 to 2025. Regressors are 2019-21
survey shares in units of ten percentage points, and their change since 2015-16.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, held_out_state_r2, log_idea, save_tests, within_fit

LEVELS = ["women_internet", "women_own_mobile", "mpi_headcount", "women_10yr_school", "women_literate", "clean_cooking_fuel", "electricity", "improved_sanitation", "women_working"]
JOINT = ["women_internet", "women_own_mobile", "mpi_headcount", "women_10yr_school"]
CHANGES = ["women_own_mobile", "mpi_headcount", "women_10yr_school", "clean_cooking_fuel"]
OUTCOMES = ["log_count_per_resident_2025", "log_users_per_resident_2025", "log_value_per_resident_2025", "count_growth_2019_2025"]


def districts():
    key = ["state", "district"]
    s = pd.read_csv(DATA / "nfhs5_districts" / "district.csv")
    m = pd.read_csv(DATA / "niti_mpi" / "district.csv")
    own = s[s.inherited_from_parent.eq(0)].set_index("ipi_district_id")
    x = pd.DataFrame({name: own[f"{name}_pct_2021"] / 10 for name in LEVELS if name != "mpi_headcount"})
    for name in CHANGES:
        if name != "mpi_headcount":
            x[f"change_{name}"] = (own[f"{name}_pct_2021"] - own[f"{name}_pct_2016"]) / 10
    m = m[m.inherited_from_parent.eq(0)].merge(s[[*key, "ipi_district_id"]], on=key)
    m = m.groupby("ipi_district_id")[["mpi_headcount_pct_2021", "mpi_headcount_pct_2016"]].mean()
    x["mpi_headcount"] = m.mpi_headcount_pct_2021 / 10
    x["change_mpi_headcount"] = (m.mpi_headcount_pct_2021 - m.mpi_headcount_pct_2016) / 10
    x["population"], x["state"] = own.ipi_population_2021, own.state
    p = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz").merge(s[[*key, "ipi_district_id"]], on=key)
    year = p.groupby(["ipi_district_id", "year"]).transaction_count.sum().unstack()
    d = x.join(pd.DataFrame({"count_2019": year[2019], "count_2025": year[2025],
                             "value_2025": p[p.year.eq(2025)].groupby("ipi_district_id").transaction_value_inr.sum(),
                             "users_2025": p[p.year.eq(2025) & p.quarter.eq(4)].groupby("ipi_district_id").registered_users.sum()}))
    d["log_count_per_resident_2025"] = np.log(d.count_2025 / d.population)
    d["log_users_per_resident_2025"] = np.log(d.users_2025 / d.population)
    d["log_value_per_resident_2025"] = np.log(d.value_2025 / d.population)
    d["count_growth_2019_2025"] = np.log(d.count_2025 / d.count_2019)
    return d.reset_index()


def main():
    d = districts()
    single = pd.DataFrame([Within(d, y, x, absorb=("state",)).row(wild=True) for y in OUTCOMES for x in LEVELS])
    joint = pd.DataFrame([Within(d, y, [x, *[o for o in JOINT if o != x]], absorb=("state",)).row(wild=True) for y in OUTCOMES for x in JOINT])
    # Change between survey rounds, holding fixed the 2015-16 level and where payments started.
    d["start"] = np.log(d.count_2019 / d.population)
    changes = pd.DataFrame([Within(d.assign(first=d[x] - d[f"change_{x}"]), "count_growth_2019_2025", [f"change_{x}", "first", "start"], absorb=("state",)).row(wild=True)
                            for x in CHANGES])
    fit = pd.DataFrame([{"outcome": y, "n": within_fit(d, y, JOINT)[2], "within_state_r2_joint": within_fit(d, y, JOINT)[1], "held_out_state_r2_joint": held_out_state_r2(d, y, JOINT),
                         "held_out_state_r2_internet_only": held_out_state_r2(d, y, ["women_internet"]), "held_out_state_r2_poverty_only": held_out_state_r2(d, y, ["mpi_headcount"])}
                        for y in OUTCOMES])
    save_tests("district_welfare", single=single, joint=joint, changes=changes, fit=fit)
    row = single.query("outcome == 'log_count_per_resident_2025' and term == 'women_internet'").iloc[0]
    f = fit.set_index("outcome").loc["log_count_per_resident_2025"]
    log_idea("district_welfare", "Poverty and women's internet use predict where payments are used", "720 survey districts, one cross-section", "2019-21 and 2025",
             "log transactions per resident in 2025 on the share of women who have used the internet (per ten points), within state", row, verdict="weak",
             note=f"four survey shares explain {100 * f.within_state_r2_joint:.0f}% of within-state differences, {100 * f.held_out_state_r2_joint:.0f}% held out, less than half of what the 2011 census shares explain; changes between survey rounds do not predict payment growth once starting levels are held fixed")
    show = ["outcome", "term", "estimate", "se", "p", "p_wild", "partial_r2", "n"]
    for table in (single, joint, changes):
        print(table[show].round(4).to_string(index=False))
    print(fit.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
