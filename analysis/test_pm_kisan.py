"""PM-KISAN instalments and payments: do farming districts transact more in a quarter when the cash lands?

PM-KISAN pays landholding farm families 2,000 rupees three times a year, about 19,000 crore
rupees to 9 crore families each time. The release dates wander, so some calendar quarters hold
an instalment and the same quarter a year later holds none. Exposure is the share of a district's
2011 workers who were cultivators. The test asks whether districts with more cultivators grow
faster, against the rest of their state, when a quarter gains an instalment over the year before.

Dates are the days the Prime Minister released each instalment, from the 8th (May 2021) on, when
releases became single events. Sources: the PM-KISAN portal and Press Information Bureau for the
19th to 23rd; news tables for the 8th to 18th (they agree with each other to within a day).
"""
import numpy as np
import pandas as pd

from predictors import log_idea, save_tests, screen
from test_rural_season import area_traits, panel as rural_panel

RELEASES = {8: "2021-05-14", 9: "2021-08-09", 10: "2022-01-01", 11: "2022-05-31", 12: "2022-10-17", 13: "2023-02-27", 14: "2023-07-27", 15: "2023-11-15", 16: "2024-02-28",
            17: "2024-06-18", 18: "2024-10-05", 19: "2025-02-24", 20: "2025-08-02", 21: "2025-11-19", 22: "2026-03-13", 23: "2026-06-20"}
PERIODS = (("2022 to 2023", None, 2023), ("2024", 2024, 2024), ("2025 onward", 2025, None))


def instalments(shift_days=0):
    """Quarter index -> instalments released in it. `shift_days` moves each release later, for cash spent with a delay."""
    dates = pd.to_datetime(list(RELEASES.values())) + pd.Timedelta(days=shift_days)
    return pd.Series(1, index=dates.year * 4 + dates.quarter - 1).groupby(level=0).sum()


def panel(shift_days=0):
    d = rural_panel()
    d["cultivators"] = d.unit.map(area_traits().cultivators)
    count = d.t.map(instalments(shift_days)).fillna(0).where(d.t >= 2021 * 4 + 1)   # known from 2021 Q2 on
    d["kisan"] = d.cultivators * count
    return d.dropna(subset=["cultivators"])


def main():
    tables, summaries = [], []
    for shift, timing in ((0, "quarter of release"), (21, "three weeks after release")):
        d = panel(shift)
        for group, compared in (("state_t", "districts of the same state"), ("t", "all districts")):
            for cap in (None, 3.0):
                table, summary = screen(d, "kisan", group=group, cap=cap, wild=(cap is None), periods=PERIODS, years=(2024, 2025, 2026), timing=timing, compared=compared)
                tables.append(table), summaries.append(summary)
    tables, summaries = pd.concat(tables), pd.DataFrame(summaries)
    save_tests("pm_kisan", tests=tables, screen=summaries)
    row = summaries.iloc[0]
    log_idea("pm_kisan", "Farming districts transact more in a quarter when a PM-KISAN instalment lands", f"{panel().unit.nunique()} district areas x quarter", "2022 Q2 to 2026 Q3",
             "four-quarter change in log count on cultivator share x four-quarter change in instalments released in the quarter, area and state-quarter effects", row,
             verdict="promising" if row.verdict == "passes" else "weak" if row.passed >= 3 else "no signal",
             note=f"{row.verdict}; later years: correlation {row.later_corr_oos:.2f} ({row.later_corr_low:.2f} to {row.later_corr_high:.2f})", holdout_r2=row.later_r2_oos)
    pd.set_option("display.width", 280); pd.set_option("display.max_columns", 40)
    print(summaries[["timing", "compared", "outcome_capped_at", "estimate", "ci_low", "ci_high", "p", "p_wild", "a_year_later", "a_year_later_p", "latest_estimate", "latest_p", "later_r2_oos", "later_corr_oos", "later_corr_low", "later_corr_high", "passed"]].round(4).to_string(index=False))
    print(tables[tables.timing.eq("quarter of release") & tables.compared.str.startswith("districts") & tables.outcome_capped_at.isna()][["test", "estimate", "ci_low", "ci_high", "p", "p_wild", "n"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
