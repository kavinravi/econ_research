"""Air and payments: can nitrogen dioxide seen from space stand in for road traffic where there is no toll plaza?

Car traffic at a district's toll plazas predicts its payments (test_fastag_tolls.py), but only about half of
the district polygons have a located plaza. Nitrogen dioxide in the lower air comes largely from exhaust and
is measured over every district every month (data/tropomi_no2/README.md). Weather, crop burning, power
plants and monsoon cloud move it too, so two questions are asked in turn, each once, on a list fixed before
any result was seen:

1. Does it track traffic? On the polygons with toll plazas, the change in log nitrogen dioxide against the
   change in log car traffic and in log goods traffic at matched plazas.
2. Does it predict transactions? The change in log transaction count against the change in log nitrogen
   dioxide, on all polygons.

Districts are compared within a state and quarter throughout. A quarter's nitrogen dioxide is used only when
all three of its months have a value. Transaction counts only, never rupee value.

Tables written:
  tracks_traffic         question 1: quarter on quarter, with each district's own seasonal pattern removed, year on year
  predicts_transactions  question 2: the same three, on all polygons, on those with and without a toll plaza,
                         and without any change that has July-September (monsoon cloud) at either end
  timing                 nitrogen dioxide a quarter earlier and a year later against this period's transactions
  later_years            a rule fitted on the two years before, scored on 2024 to 2026
  periods                the same link before and after the pandemic years, year by year, with next year's and
                         last year's nitrogen dioxide as placebos once the seasonal pattern is removed, and
                         beside car traffic
  sample                 how many polygons and quarters enter
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, change, earlier, holdout_tests, log_idea, save_tests
from test_fastag_tolls import panel

# outcome, nitrogen dioxide change, quarters apart, effects removed, name
SPECS = (("dy", "dn", 1, ("st",), "quarter on quarter"), ("dy", "dn", 1, ("st", "us"), "quarter on quarter, own seasonal pattern removed"), ("dy4", "dn4", 4, ("st",), "year on year"))


def with_no2(g):
    """Add log nitrogen dioxide and its changes over one and four quarters to the toll-traffic panel of district polygons."""
    q = pd.read_csv(DATA / "tropomi_no2" / "district_quarter.csv")
    q["unit"], q["t"] = q.state + "|" + q.polygon_name, q.year * 4 + q.quarter - 1
    q["log_no2"] = np.log(q.no2_1e15_molec_cm2.where(q.valid_months.eq(3) & q.no2_1e15_molec_cm2.gt(0)))
    g = g.merge(q[["unit", "t", "log_no2", "cells", "nearest_cell_used"]], on=["unit", "t"], how="left", validate="one_to_one")
    # Three polygon-quarters of 2018 have no transactions (Anjaw, Shi Yomi), so no log: changes from or to them are left out.
    g["log_count"] = g.log_count.where(np.isfinite(g.log_count))
    g["dy"], g["dy4"] = change(g, "log_count", 1), change(g, "log_count", 4)
    g["dn"], g["dn4"] = change(g, "log_no2", 1), change(g, "log_no2", 4)
    g["has_plaza"] = g.groupby("unit").cars_1.transform("count").gt(0)  # the polygon has a traffic growth rate in at least one quarter
    return g


def fit(part, y, x, absorb, **labels):
    s = part.dropna(subset=[y, x])
    s = s[s.groupby("st").unit.transform("size") > 1]
    return Within(s, y, x, absorb=absorb, cluster="state").row(wild=True, **labels, areas=s.unit.nunique())


def tracks_traffic(g):
    """Change in log nitrogen dioxide on the change in log car traffic, and in log goods traffic, at the polygon's matched plazas."""
    rows = []
    for y, k, absorb, how in (("dn", 1, ("st",), "quarter on quarter"), ("dn", 1, ("st", "us"), "quarter on quarter, own seasonal pattern removed"), ("dn4", 4, ("st",), "year on year")):
        s = g.dropna(subset=[y, f"cars_{k}", f"goods_{k}"])
        for vehicles in ("cars", "goods"):
            rows.append(fit(s, y, f"{vehicles}_{k}", absorb, change=how, vehicles=vehicles))
    return pd.DataFrame(rows)


def predicts_transactions(g):
    """Change in log transaction count on the change in log nitrogen dioxide."""
    rows = []
    for name, part in (("all district polygons", g), ("polygons with a toll plaza", g[g.has_plaza]), ("polygons without a toll plaza", g[~g.has_plaza])):
        for y, x, k, absorb, how in SPECS:
            rows.append(fit(part, y, x, absorb, polygons=name, change=how, quarters="all"))
    for y, x, k, absorb, how in SPECS:
        # a change from April-June to July-September, or from July-September to October-December, has the monsoon quarter at one end
        monsoon = g.quarter.isin([3, 4]) if k == 1 else g.quarter.eq(3)
        rows.append(fit(g[~monsoon], y, x, absorb, polygons="all district polygons", change=how, quarters="no change with July-September at either end"))
    return pd.DataFrame(rows)


def timing(g):
    """Nitrogen dioxide a quarter earlier and a year later against this period's transactions.

    Next year's change should be unrelated to this period's payments; if it were as strongly related as
    this period's, the two would only share a trend or a seasonal pattern.
    """
    rows = []
    for y, x, k, absorb, how in SPECS:
        if absorb != ("st",):
            continue
        s = g.copy()
        s["earlier"], s["later"] = earlier(s, x, 1)[x], earlier(s, x, -4)[x]
        for name, column in (("same period", x), ("a quarter earlier", "earlier"), ("a year later", "later")):
            rows.append(fit(s, y, column, absorb, change=how, nitrogen_dioxide=name))
    return pd.DataFrame(rows)


def later_years(g):
    """A rule fitted on the two years before and scored on 2024, 2025 and 2026, as `test_fastag_tolls.later_years` does.

    On all polygons for nitrogen dioxide alone, and on the polygon-quarters that have both series, for
    nitrogen dioxide, car traffic, and the two together.
    """
    out = []
    for k, how in ((1, "quarter on quarter"), (4, "year on year")):
        out.append(holdout_tests(g, ["log_no2"], k=k, group="state_t", years=(2024, 2025, 2026), window=2, polygons="all district polygons", rule="nitrogen dioxide", change=how))
        both = pd.concat([change(g, c, k) for c in ("log_count", "log_no2", "log_toll_cars")], axis=1).notna().all(axis=1).to_numpy()
        for xs, name in ((["log_no2"], "nitrogen dioxide"), (["log_toll_cars"], "cars"), (["log_toll_cars", "log_no2"], "cars and nitrogen dioxide")):
            out.append(holdout_tests(g, xs, k=k, group="state_t", years=(2024, 2025, 2026), window=2, rows=both, polygons="polygon-quarters with toll traffic and nitrogen dioxide", rule=name, change=how))
    return pd.concat(out, ignore_index=True)


def periods(g):
    """Is the link more than the lockdowns and a shared season? Added after the first run, so read it as a check, not a second test."""
    s = g.copy()
    s["a_year_later"], s["a_year_before"] = earlier(s, "dn", -4)["dn"], earlier(s, "dn", 4)["dn"]
    season = "quarter on quarter, own seasonal pattern removed"
    rows = []
    for name, part in (("2018 to 2021", s[s.year <= 2021]), ("2022 to 2026", s[s.year >= 2022]), ("2024 to 2026", s[s.year >= 2024])):
        rows.append(fit(part, "dy", "dn", ("st",), years=name, change="quarter on quarter", nitrogen_dioxide="same period"))
        rows.append(fit(part, "dy", "dn", ("st", "us"), years=name, change=season, nitrogen_dioxide="same period"))
    for year in sorted(s.year.unique()):
        rows.append(fit(s[s.year == year], "dy", "dn", ("st",), years=str(year), change="quarter on quarter", nitrogen_dioxide="same period"))
    for name in ("a_year_later", "a_year_before"):
        rows.append(fit(s, "dy", name, ("st", "us"), years="2018 to 2026", change=season, nitrogen_dioxide=name.replace("_", " ")))
    both = s.dropna(subset=["dy", "dn", "cars_1"])
    both = both[both.groupby("st").unit.transform("size") > 1]
    rows.append(Within(both, "dy", ["dn", "cars_1"], absorb=("st", "us"), cluster="state").row(wild=True, years="2022 to 2026, polygons with a toll plaza", change=season, nitrogen_dioxide="same period, beside car traffic",
                                                                                               areas=both.unit.nunique()))
    return pd.DataFrame(rows)


def sample(g):
    seen = g[g.log_no2.notna()]
    first, last = seen.t.min(), seen.t.max()
    span = g[g.t.between(first, last)]
    return pd.DataFrame([("district polygons in the panel", g.unit.nunique()), ("polygons with nitrogen dioxide in at least one quarter", seen.unit.nunique()),
                         ("polygons given the nearest grid cell", g[g.nearest_cell_used.eq(1)].unit.nunique()), ("polygons with a toll-traffic growth rate", g[g.has_plaza].unit.nunique()),
                         ("first quarter with nitrogen dioxide (year x 4 + quarter - 1)", first), ("last quarter with nitrogen dioxide (year x 4 + quarter - 1)", last),
                         ("polygon-quarters in that span", len(span)), ("share of them with nitrogen dioxide", span.log_no2.notna().mean()),
                         ("share with nitrogen dioxide, July-September", span[span.quarter.eq(3)].log_no2.notna().mean()),
                         ("polygon-quarters with a quarter-on-quarter change in both nitrogen dioxide and transactions", int(g[["dy", "dn"]].notna().all(axis=1).sum())),
                         ("polygon-quarters with a quarter-on-quarter change in both nitrogen dioxide and car traffic", int(g[["dn", "cars_1"]].notna().all(axis=1).sum()))], columns=["measure", "value"])


def main():
    g = with_no2(panel())
    tables = {"tracks_traffic": tracks_traffic(g), "predicts_transactions": predicts_transactions(g), "timing": timing(g), "later_years": later_years(g), "periods": periods(g), "sample": sample(g)}
    save_tests("tropomi_no2", **tables)
    pd.set_option("display.width", 250)
    shown = ["outcome", "term", "estimate", "ci_low", "ci_high", "p", "p_wild", "partial_r2", "n", "areas", "clusters"]
    print(tables["sample"].to_string(index=False))
    print("\n1. Does nitrogen dioxide track traffic? (change in log nitrogen dioxide on change in log traffic)")
    print(tables["tracks_traffic"][["change", "vehicles", *shown]].round(4).to_string(index=False))
    print("\n2. Does nitrogen dioxide predict transactions? (change in log transaction count on change in log nitrogen dioxide)")
    print(tables["predicts_transactions"][["polygons", "quarters", "change", *shown]].round(4).to_string(index=False))
    print("\nTiming")
    print(tables["timing"][["change", "nitrogen_dioxide", *shown]].round(4).to_string(index=False))
    print("\nLater years, 2024 to 2026")
    later = tables["later_years"]
    print(later[["polygons", "rule", "change", "year", "n_train", "n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high", "states_improved", "states"]].round(4).to_string(index=False))
    print("\nBefore and after the pandemic years")
    per = tables["periods"]
    print(per[["years", "change", "nitrogen_dioxide", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "areas", "clusters"]].round(4).to_string(index=False))
    main_row = tables["predicts_transactions"].query("polygons == 'all district polygons' and quarters == 'all' and change == 'quarter on quarter, own seasonal pattern removed'").iloc[0]
    season = "quarter on quarter, own seasonal pattern removed"
    since = per[(per.years == "2022 to 2026") & (per.change == season)].iloc[0]
    plain = per[(per.years == "2022 to 2026") & (per.change == "quarter on quarter")].iloc[0]
    early = per[(per.years == "2018 to 2021") & (per.change == season)].iloc[0]
    rule = later[(later.polygons == "all district polygons") & (later.change == "quarter on quarter") & (later.year.astype(str) == "pooled")].iloc[0]
    tracks = tables["tracks_traffic"].query("vehicles == 'cars' and change == 'quarter on quarter'").iloc[0]
    log_idea("tropomi_no2", "nitrogen dioxide seen from space, a trace of exhaust, moves with a district's transactions", "734 district polygons x quarter", "2018 Q3 to 2026 Q3",
             "quarter-on-quarter change in log count on the change in log tropospheric nitrogen dioxide, state-by-quarter and area-by-calendar-quarter effects", main_row.to_dict(), "weak",
             f"the year-specific part is the pandemic: with the seasonal pattern removed {early.estimate:.3f} in 2018-2021 and {since.estimate:.3f} ({since.ci_low:.3f} to {since.ci_high:.3f}) from 2022; "
             f"what is left from 2022 is a shared season ({plain.estimate:.3f} quarter on quarter); a rule from the two years before explains {rule.r2_oos:.1%} of 2024-2026 differences "
             f"({rule.r2_low:.1%} to {rule.r2_high:.1%}); it does not track toll car traffic ({tracks.estimate:.3f}, p {tracks.p:.2f})", holdout_r2=rule.r2_oos)
    return g, tables


if __name__ == "__main__":
    main()
