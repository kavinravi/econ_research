"""Heat and payments: do districts transact less in unusually hot quarters?

India Meteorological Department gridded daily maximum temperature (1 degree cells), assigned to
each district by the cell holding its centroid. A hot day for a district is one at or above the
95th percentile of its own daily maximum for that calendar month, so the measure is "unusually
hot for this place and time of year". The mechanism would be people staying indoors. Each
measure goes through `screen` on year-on-year changes, with erratic district movements capped.

Only the yearly archive files are used, 2017 to 2025. IMD's real-time files for the current year
are a separate analysis (in 2025 their count of unusually hot days correlates 0.14 with the
archive's), so a comparable series for a year exists only after that year's archive is posted.
The temperature tables are not in the repository: IMD's site says its data should not be
reproduced without permission. Rebuild them with `fetch_temperature.py` and
`prepare_temperature.py`.
"""
import pandas as pd

from predictors import DATA, log_idea, pulse_panel, save_tests, screen

MEASURES = {"days_tmax_ge_p95": "days unusually hot for the place and month", "days_tmax_ge_40": "days at 40 C or more", "tmax_mean_c": "mean daily maximum (C)", "tmin_mean_c": "mean daily minimum (C)"}
PERIODS = (("2019 to 2021", None, 2021), ("2022 to 2023", 2022, 2023), ("2024 onward", 2024, None))


def panel():
    heat = pd.read_csv(DATA / "temperature" / "district_quarter.csv").query("days >= 80")
    heat = heat[heat.grid_source.str.contains("yearly archive")].drop(columns=["grid_source"])   # 2026 comes from a different IMD analysis and does not continue the series
    return pulse_panel("district").merge(heat, on=["state", "district", "year", "quarter"], how="inner", validate="one_to_one")


def main():
    d = panel()
    last = int(d.year.max())
    tables, summaries = [], []
    for measure, label in MEASURES.items():
        for group, compared in (("t", "all districts"), ("state_t", "districts of the same state")):
            table, summary = screen(d, measure, group=group, cap=3.0, wild=(measure == "days_tmax_ge_p95"), periods=PERIODS, years=tuple(range(2023, last + 1)), measure=label, compared=compared)
            tables.append(table), summaries.append(summary)
    tables, summaries = pd.concat(tables), pd.DataFrame(summaries)
    save_tests("heat", tests=tables, screen=summaries)
    row = summaries.iloc[0]
    recent = tables[tables.measure.eq(MEASURES["days_tmax_ge_p95"]) & tables.compared.eq("all districts")].set_index("test")
    log_idea("heat", "Districts transact less in unusually hot quarters", f"{d.unit.nunique()} districts x quarter", f"2019 Q1 to {last} Q4",
             "four-quarter change in log count on four-quarter change in days unusually hot for the place and month", row, verdict="no signal",
             note=f"only 2019-21 ({recent.estimate['2019 to 2021']:.4f} a day); {recent.estimate['2022 to 2023']:.4f} in 2022-23 and {recent.estimate['2024 onward']:.4f} from 2024 (p {recent.p['2024 onward']:.2f}); nothing within a state; "
                  f"days at 40 C and mean temperature show nothing", holdout_r2=row.later_r2_oos)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    print(summaries[["measure", "compared", "estimate", "ci_low", "ci_high", "p", "p_wild", "a_year_later", "latest_estimate", "latest_p", "later_r2_oos", "later_corr_oos", "later_corr_low", "later_corr_high", "passed"]].round(4).to_string(index=False))
    print(recent[["estimate", "ci_low", "ci_high", "p", "n"]].round(4).to_string())


if __name__ == "__main__":
    main()
