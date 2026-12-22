"""Does the traffic link scale the way visitors' payments would?

If a district's transactions are its residents' payments plus the payments of people passing
through, and the second part moves with car crossings, then

    transactions = residents' part + b x crossings

and two things follow that a mere correlation would not give:

1. the elasticity (percent more transactions per percent more crossings) is b x crossings /
   transactions, so it should be larger where a district has more crossings for each of its
   transactions, and
2. the extra transactions for one extra crossing, b, should be about the same everywhere.

Both were written down before this script was first run. Districts are sorted into thirds by
car crossings per PhonePe transaction (the median of that ratio over the district's quarters).
A district is compared with the rest of its state in the same quarter; transaction counts only.

Run from the analysis directory:
    ../.venv/bin/python test_traffic_exposure.py
"""

import numpy as np
import pandas as pd

from predictors import Within, log_idea, save_tests
from test_fastag_more_plazas import placements, plaza_quarters
from test_visitors import areas

THIRDS = ["fewest crossings per transaction", "middle third", "most crossings per transaction"]


def panel():
    q = plaza_quarters(placements()[0]["with the new plazas"])
    before = q.assign(t=q.t + 1).rename(columns={"cars": "cars_before", "goods": "goods_before"})[["plaza_id", "t", "cars_before", "goods_before"]]
    s = q.merge(before, on=["plaza_id", "t"]).groupby(["unit", "t"], as_index=False)[["cars", "goods", "cars_before", "goods_before"]].sum()
    g = areas().sort_values(["unit", "t"])
    g["count_before"] = np.exp(g.groupby("unit").log_count.shift(1))
    g = g.merge(s, on=["unit", "t"]).dropna(subset=["dy", "count_before"])
    g = g[g.groupby("st").unit.transform("size") > 1].copy()
    g["dx"], g["dgoods"] = np.log(g.cars / g.cars_before), np.log(g.goods / g.goods_before)
    g["ratio"] = g.cars_before / g.count_before
    exposure = g.groupby("unit").ratio.median()
    g["exposure"] = g.unit.map(exposure)
    g["third"] = g.unit.map(pd.qcut(exposure, 3, labels=THIRDS).astype(str))
    # additive form: growth in transactions on extra crossings per transaction of the quarter before
    g["growth"], g["extra_crossings"] = np.expm1(g.dy), (g.cars - g.cars_before) / g.count_before
    g["log_exposure"] = np.log(g.exposure) - np.log(exposure).mean()
    g["dx_by_exposure"] = g.dx * g.log_exposure
    return g


def by_third(g):
    rows = []
    for absorb, how in ((("st",), "quarter on quarter"), (("st", "us"), "quarter on quarter, own seasonal pattern removed")):
        for third in THIRDS:
            s = g[g.third.eq(third)]
            s = s[s.groupby("st").unit.transform("size") > 1]
            common = dict(third=third, change=how, areas=s.unit.nunique(), crossings_per_transaction=s.exposure.median())
            rows.append(Within(s, "dy", "dx", absorb=absorb, cluster="state").row(form="elasticity (percent per percent)", **common))
            w = s[s.extra_crossings.abs() <= s.extra_crossings.abs().quantile(0.99)]
            rows.append(Within(w, "growth", "extra_crossings", absorb=absorb, cluster="state").row(form="extra transactions per extra crossing", **common))
    return pd.DataFrame(rows)


def together(g):
    rows = []
    for absorb, how in ((("st",), "quarter on quarter"), (("st", "us"), "quarter on quarter, own seasonal pattern removed")):
        common = dict(change=how, areas=g.unit.nunique())
        rows.append(Within(g, "dy", ["dx_by_exposure", "dx"], absorb=absorb, cluster="state").row(wild=True, term_meaning="how much the elasticity rises when crossings per transaction double (x 0.693)", **common))
        rows.append(Within(g, "dy", ["dx", "dx_by_exposure"], absorb=absorb, cluster="state").row(term_meaning="elasticity at the average district", **common))
        w = g[g.extra_crossings.abs() <= g.extra_crossings.abs().quantile(0.99)]
        rows.append(Within(w, "growth", "extra_crossings", absorb=absorb, cluster="state").row(wild=True, term_meaning="extra transactions per extra crossing, all districts", **common))
        rows.append(Within(w, "growth", ["extra_crossings", "dx"], absorb=absorb, cluster="state").row(term_meaning="extra transactions per extra crossing, with the percent change in crossings held fixed", **common))
        rows.append(Within(w, "growth", ["dx", "extra_crossings"], absorb=absorb, cluster="state").row(term_meaning="percent change in crossings, with extra crossings per transaction held fixed", **common))
    return pd.DataFrame(rows)


def main():
    g = panel()
    thirds, both = by_third(g), together(g)
    save_tests("traffic_exposure", by_third=thirds, together=both)
    pd.set_option("display.width", 250)
    print(thirds[["change", "form", "third", "estimate", "ci_low", "ci_high", "p", "n", "areas", "crossings_per_transaction"]].round(4).to_string(index=False))
    print(both[["change", "term_meaning", "estimate", "ci_low", "ci_high", "p", "p_wild", "n"]].round(4).to_string(index=False))
    e = thirds[thirds.change.eq("quarter on quarter") & thirds.form.str.startswith("elasticity")].set_index("third").estimate
    b = thirds[thirds.change.eq("quarter on quarter") & thirds.form.str.startswith("extra")].set_index("third").estimate
    slope = both[both.change.eq("quarter on quarter")].iloc[0]
    log_idea("traffic_exposure", "the traffic link is stronger where a district has more car crossings for each of its transactions, as visitors' payments would be",
             f"{g.unit.nunique()} district polygons with a located toll plaza x quarter", "2022 Q2-2026 Q3",
             "quarter-on-quarter change in log count on the change in log car traffic times the district's log crossings per transaction (less its mean), car traffic alongside, state-by-quarter effects",
             slope, "promising" if slope.p_wild < 0.05 and slope.estimate > 0 else "no signal",
             "elasticity by third of crossings per transaction: " + ", ".join(f"{e[t]:.3f}" for t in THIRDS) + "; extra transactions per extra crossing: " + ", ".join(f"{b[t]:.1f}" for t in THIRDS))


if __name__ == "__main__":
    main()
