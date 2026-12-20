"""Urban labour market and payments: quarterly labour-force survey rates by state.

The Periodic Labour Force Survey's quarterly bulletin gives, for the urban areas of 22 large
states, the share of people aged 15 and over who are working (worker-population ratio), who are
in the labour force, and the unemployment rate. The mechanism would be income: more people in
work means more spending. Only the participation rate is available by state for the whole
period, so that is the rate put through `screen`, for transactions only.
"""
import pandas as pd

from predictors import DATA, log_idea, pulse_panel, save_tests, screen

RATES = {"lfpr_pct": "labour-force participation rate"}  # the worker ratio and unemployment rate are served by state only from 2025


def panel(sex="person"):
    plfs = pd.read_csv(DATA / "mospi_plfs" / "state_quarter.csv").query("sector == 'urban' and sex == @sex and not suspect")
    return pulse_panel("state").merge(plfs[["state", "year", "quarter", *RATES]], on=["state", "year", "quarter"], how="inner", validate="one_to_one")


def main():
    tables, summaries = [], []
    for sex in ("person", "female"):
        d = panel(sex)
        for rate, label in RATES.items():
            table, summary = screen(d, rate, series=f"{label}, urban, {sex}")
            tables.append(table), summaries.append(summary)
    tables, summaries = pd.concat(tables), pd.DataFrame(summaries)
    save_tests("plfs_labour", tests=tables, screen=summaries)
    row = summaries.iloc[0]
    log_idea("plfs_labour", "States where more urban adults join the labour force see faster payment growth", f"{panel().state.nunique()} states, urban areas", "2019 Q2 to 2026 Q3",
             "four-quarter change in log count on four-quarter change in the urban labour-force participation rate (percentage points)", row, verdict="no signal" if row.passed < 3 else "weak",
             note=f"{row.verdict}; later years: correlation {row.later_corr_oos:.2f} ({row.later_corr_low:.2f} to {row.later_corr_high:.2f})", holdout_r2=row.later_r2_oos)
    show = ["series", "estimate", "ci_low", "ci_high", "p_wild", "a_year_later", "latest_estimate", "latest_p", "later_r2_oos", "later_corr_oos", "later_corr_low", "later_corr_high", "passed"]
    print(summaries[show].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
