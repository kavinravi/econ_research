"""Wedding dates and payments: did districts with more Hindus transact less in the quarter with no auspicious wedding dates?

Hindu almanacs listed no auspicious wedding dates in May and June 2024, because Venus and Jupiter
were both "set"; newspapers called it the first such gap since 2000
(https://www.lokmattimes.com/maharashtra/wedding-ceremonies-to-take-place-in-the-month-of-paush-as-well-no-dates-in-may-june-a514).
Weddings are among the largest household outlays, so April-June 2024 should have been weak where
more residents are Hindu, with the spending moved to the following quarters.

Growth on the previous quarter is related to the 2011 Hindu share of a district area in that one
quarter. Each area keeps its own average for each calendar quarter, and areas are compared within
a state and quarter. The same quarter of 2023, 2025 and 2026 serve as placebos.
"""
import pandas as pd

from predictors import Within, change, cluster_panel, log_idea, save_tests
from test_festival_timing import shares

QUARTERS = [(2024, 2, "no wedding dates in May and June"), (2024, 3, "the quarter after"), (2023, 2, "placebo"), (2025, 2, "placebo"), (2026, 2, "placebo")]


def main():
    d = cluster_panel().join(shares(), on="unit")
    d["dy"], d["dv"] = change(d, "log_count", 1), change(d, "log_value", 1)
    d["st"], d["us"] = d.state + "|" + d.t.astype(str), d.unit.astype(str) + "|" + d.quarter.astype(str)
    d = d[d.year >= 2022]
    rows = []
    for year, quarter, role in QUARTERS:
        d["x"] = d.hindu * ((d.year == year) & (d.quarter == quarter))
        for column, outcome in (("dy", "transactions"), ("dv", "rupee value")):
            rows.append(Within(d.dropna(subset=[column]), column, "x", absorb=("us", "st"), cluster="state").row(wild=role != "placebo", quarter=f"{year} Q{quarter}", role=role, outcome_name=outcome))
    t = pd.DataFrame(rows)
    save_tests("wedding_dates", tests=t)
    log_idea("wedding_dates", "A quarter with no auspicious Hindu wedding dates lowers payments where more residents are Hindu", "609 district areas x quarter", "2022 Q1 to 2026 Q3",
             "quarter-on-quarter change in log count on 2011 Hindu share in 2024 Q2, area-by-calendar-quarter and state-by-quarter effects", rows[0], "no signal",
             note=f"rupee value {rows[1]['estimate']:+.3f} (bootstrap p {rows[1]['p_wild']:.2f}) with {rows[3]['estimate']:+.3f} the quarter after; nothing for transactions")
    pd.set_option("display.width", 220)
    print(t[["quarter", "role", "outcome_name", "estimate", "ci_low", "ci_high", "p", "p_wild", "n"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
