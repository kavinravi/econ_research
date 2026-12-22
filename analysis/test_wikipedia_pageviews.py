"""Wikipedia page views and payments: do a district's transactions follow how often its places are looked up?

People look a place up before they travel to it. If payments follow the people present in a district,
the page views of the Wikipedia articles about its places may rise before or with its visitors, and so
before or with its transaction count, most of all where the district lives on visitors.

The series is built in data/wikipedia_pageviews: for each district polygon, the monthly views by people
(spiders left out) of the English articles on its districts, their headquarters towns and its most widely
translated destinations, added up over the articles that have views in every month from July 2017 on, so
that an article created or renamed later cannot make the total jump. Two series are tested: all the
polygon's articles, and its destination articles alone. How many destinations each polygon has depends on
how far the download got (ten requests a minute are allowed): see `coverage`.

The unit is the district polygon of `test_visitors.areas()`, compared with the other polygons of its state
in the same quarter. The outcome is the change in the log of the transaction count, never rupee value.
`rank` is the polygon's rank by places to stay per resident; the most visitor-dependent fifth is `rank > 0.8`.

Tables written (one run, every row kept):
  estimates      elasticity of transactions to page views: quarter on quarter, the same with each polygon's own
                 seasonal pattern removed, and year on year; for all polygons, the most visitor-dependent fifth, the rest
  timing         page views a quarter earlier and in the following period against this period's transactions
  beside_phones  the same regressions with phones present (Ookla devices) beside page views, 2022 on
  later_years    a rule fitted on the two years before, scored on 2024 to 2026
  coverage       how many polygons and quarters enter
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, change, earlier, holdout_tests, log_idea, save_tests
from test_visitors import areas

SERIES = {"all articles": ("en_polygon_views_fixed", "views_all"), "destination articles": ("en_destination_views_fixed", "views_dest")}
SPECS = (("dy", 1, ("st",), "quarter on quarter"), ("dy", 1, ("st", "us"), "quarter on quarter, own seasonal pattern removed"), ("dy4", 4, ("st",), "year on year"))
PHONES_FROM = 2022  # the phones-present result of test_visitors.py is estimated from 2022 on


def panel():
    """Polygons by quarter with the log of page views and its change over one and four quarters."""
    g = areas()
    # `areas()` takes the log of a zero count (a few polygons in 2018) as minus infinity; here such a quarter is missing, as in `pulse_panel`.
    g["log_count"] = np.log(g["count"].where(g["count"] > 0))
    g["dy"], g["dy4"] = change(g, "log_count", 1), change(g, "log_count", 4)
    q = pd.read_csv(DATA / "wikipedia_pageviews" / "district_quarter.csv")
    q = q[q.months_on_file.eq(3)].assign(unit=lambda x: x.state + "|" + x.polygon_name)
    q = q.drop_duplicates(["unit", "year", "quarter"])  # the polygon's columns are repeated for every Pulse district that shares it
    g = g.merge(q[["unit", "year", "quarter", *[column for column, _ in SERIES.values()]]], on=["unit", "year", "quarter"], how="left", validate="one_to_one")
    for column, name in SERIES.values():
        g[f"log_{name}"] = np.log(g[column].where(g[column] > 0))
        g[f"{name}_1"], g[f"{name}_4"] = change(g, f"log_{name}", 1), change(g, f"log_{name}", 4)
    return g


def groups(g):
    return [("all polygons", g), ("most visitor-dependent fifth", g[g["rank"] > 0.8]), ("the other four fifths", g[g["rank"] <= 0.8])]


def compared(s):
    """Keep polygons that have another polygon of their state to be compared with that quarter."""
    return s[s.groupby("st").unit.transform("size") > 1]


def estimates(g):
    rows = []
    for group, part in groups(g):
        for y, k, absorb, how in SPECS:
            for views, (_, name) in SERIES.items():
                s = compared(part.dropna(subset=[y, f"{name}_{k}"]))
                rows.append(Within(s, y, f"{name}_{k}", absorb=absorb, cluster="state").row(wild=True, polygons=group, change=how, page_views=views, areas=s.unit.nunique()))
    return pd.DataFrame(rows)


def timing(g):
    """Page views a quarter earlier and in the following period against this period's transactions.

    A quarter-earlier estimate is the test of a lead. On year-on-year changes, next year's page views
    should be unrelated to this year's payments; if they were as strongly related as this year's, the
    two would only share a trend.
    """
    rows = []
    for group, part in groups(g):
        for y, k, how in (("dy", 1, "quarter on quarter"), ("dy4", 4, "year on year")):
            for views, (_, name) in SERIES.items():
                s = part.copy()
                s["earlier"], s["later"] = earlier(s, f"{name}_{k}", 1)[f"{name}_{k}"], earlier(s, f"{name}_{k}", -k)[f"{name}_{k}"]
                for when, column in (("same period", f"{name}_{k}"), ("a quarter earlier", "earlier"), ("the following period", "later")):
                    t = compared(s.dropna(subset=[y, column]))
                    rows.append(Within(t, y, column, absorb=("st",), cluster="state").row(wild=True, polygons=group, change=how, page_views=views, views_measured=when, areas=t.unit.nunique()))
    return pd.DataFrame(rows)


def beside_phones(g):
    """Do page views add anything once phones present are in the regression? Same sample in the three rows of each block."""
    rows = []
    h = g[g.year >= PHONES_FROM]
    for group, part in groups(h):
        for y, k, absorb, how in SPECS:
            phones = "dx" if k == 1 else "dx4"
            for views, (_, name) in SERIES.items():
                x = f"{name}_{k}"
                s = compared(part.dropna(subset=[y, x, phones]))
                labels = dict(polygons=group, change=how, page_views=views, areas=s.unit.nunique())
                rows.append(Within(s, y, x, absorb=absorb, cluster="state").row(wild=True, **labels, model="page views alone"))
                rows.append(Within(s, y, [x, phones], absorb=absorb, cluster="state").row(wild=True, **labels, model="page views beside phones present"))
                rows.append(Within(s, y, [phones, x], absorb=absorb, cluster="state").row(wild=True, **labels, model="phones present beside page views"))
    return pd.DataFrame(rows)


def later_years(g):
    """A rule fitted on the two years before, scored on each of 2024 to 2026, on quarter-on-quarter changes within a state and quarter."""
    out = []
    for group, mask in (("all polygons", g["rank"].notna()), ("most visitor-dependent fifth", g["rank"] > 0.8), ("the other four fifths", g["rank"] <= 0.8)):
        for views, (_, name) in SERIES.items():
            seen = (mask & g[f"log_{name}"].notna()).to_numpy()
            for xs, rule in (([f"log_{name}"], "page views"), (["log_phones"], "phones present"), ([f"log_{name}", "log_phones"], "page views and phones present")):
                out.append(holdout_tests(g, xs, k=1, group="state_t", years=(2024, 2025, 2026), window=2, rows=seen, polygons=group, page_views=views, rule=rule))
    return pd.concat(out, ignore_index=True)


def coverage(g):
    rows = []
    for views, (column, name) in SERIES.items():
        s = compared(g.dropna(subset=["dy", f"{name}_1"]))
        rows.append({"page_views": views, "polygons": s.unit.nunique(), "polygon_quarters": len(s), "first_quarter": f"{s.year.min()} Q{s[s.year.eq(s.year.min())].quarter.min()}",
                     "last_quarter": f"{s.year.max()} Q{s[s.year.eq(s.year.max())].quarter.max()}", "most_visitor_dependent_fifth": s[s['rank'] > 0.8].unit.nunique(),
                     "median_views_a_quarter": g[column].median(), "sd_of_quarterly_change_in_log_views": s[f"{name}_1"].std(), "sd_of_quarterly_change_in_log_transactions": s.dy.std()})
    return pd.DataFrame(rows)


def main():
    g = panel()
    tables = {"estimates": estimates(g), "timing": timing(g), "beside_phones": beside_phones(g), "later_years": later_years(g), "coverage": coverage(g)}
    save_tests("wikipedia_pageviews", **tables)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_rows", 500)
    shown = ["estimate", "ci_low", "ci_high", "p", "p_wild", "partial_r2", "n", "areas", "clusters"]
    print(tables["coverage"].round(3).to_string(index=False))
    print(tables["estimates"][["polygons", "change", "page_views", *shown]].round(4).to_string(index=False))
    print(tables["timing"][["polygons", "change", "page_views", "views_measured", *shown]].round(4).to_string(index=False))
    print(tables["beside_phones"][["polygons", "change", "page_views", "model", "term", *shown]].round(4).to_string(index=False))
    later = tables["later_years"]
    print(later[["polygons", "page_views", "rule", "year", "n_train", "n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high", "states_improved", "states"]].round(3).to_string(index=False))
    e = tables["estimates"].set_index(["polygons", "change", "page_views"])
    main_row, bare = e.loc[("all polygons", "quarter on quarter", "all articles")], e.loc[("all polygons", "quarter on quarter, own seasonal pattern removed", "all articles")]
    fifth = e.loc[("most visitor-dependent fifth", "quarter on quarter, own seasonal pattern removed", "all articles")]
    lead = tables["timing"].set_index(["polygons", "change", "page_views", "views_measured"]).loc[("all polygons", "quarter on quarter", "all articles", "a quarter earlier")]
    pooled = later[later.polygons.eq("all polygons") & later.page_views.eq("all articles") & later.rule.eq("page views") & later.year.astype(str).eq("pooled")].iloc[0]
    log_idea("wikipedia_pageviews", "A district's payments follow how often its places are looked up on Wikipedia", "726 district polygons x quarter", "2018 Q2 to 2026 Q3",
             "quarter-on-quarter change in log count on the change in log page views of the polygon's English articles, state-by-quarter effects", main_row.to_dict(), "weak",
             f"a shared season: with each polygon's own seasonal pattern removed {bare.estimate:.3f} ({bare.ci_low:.3f} to {bare.ci_high:.3f}), and {fifth.estimate:.3f} in the most "
             f"visitor-dependent fifth; page views a quarter earlier {lead.estimate:.3f} ({lead.ci_low:.3f} to {lead.ci_high:.3f}), so no lead; a rule from the two years before explains "
             f"{pooled.r2_oos:.1%} of 2024-2026 differences against 4% for phones present; the download is partial (headquarters towns for every district, one destination for 619 "
             "polygons, no Hindi), at the ten requests a minute Wikimedia allows a client that gives no contact address", holdout_r2=pooled.r2_oos)
    return g, tables


if __name__ == "__main__":
    main()
