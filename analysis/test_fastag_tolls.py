"""Road traffic and payments: do a district's transactions follow the vehicles passing its toll plazas?

The National Highways Authority publishes FASTag toll transactions by plaza, month and vehicle
class. Cars and jeeps stand for people travelling; light and heavy goods vehicles and buses for
freight and scheduled traffic. If payments follow the people present in a district, its
transactions should move with car traffic at its plazas.

Plazas open and close, so growth is measured on matched plazas: for each district and quarter,
the plazas that reported all three months of both that quarter and the one it is compared with.
A district's traffic index chains these growth rates and stops at the first quarter that has no
matched plaza. Districts are compared within a state and quarter. Only plazas that could be
placed in a district enter (see data/fastag_tolls/README.md).

Tables written:
  estimates                 elasticity of transactions to car and to goods traffic, alone and beside each other
  checks                    by period, without extreme quarters, beside phone activity, one state left out
  timing                    traffic a quarter earlier and in the following period
  later_years               a rule fitted on the two years before, scored on 2024 to 2026
  beside_the_seasonal_rule  the same, added to the rules of test_rural_season.py and test_seasonal_leads.py
  top_ups                   whether FASTag top-ups paid on PhonePe could produce the link by themselves
  states                    the same link with whole states as the units
  bins, examples, areas, vehicle_classes, coverage
                            what the report's charts are drawn from; no new estimates (see `pictures`)
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, census_clusters, change, holdout_tests, log_idea, pulse_panel, save_tests
from test_seasonal_leads import SEASON, district_panel as seasonal_panel
from test_visitors import areas

CLASSES = {"cars": ["car_jeep_transactions"], "goods": ["lcv_transactions", "bus_truck_transactions", "axle_3_transactions", "axle_4_6_transactions", "osv_transactions"]}
# District polygons that host the two largest gatherings in the period: the Maha Kumbh at Prayagraj (January-February 2025)
# and the Medaram Jatara in Mulugu (February 2024 and 2026). The polygon keeps the district's older name, Allahabad.
GATHERINGS = {"uttar pradesh|Allahabad": "Prayagraj", "telangana|Mulugu": "Mulugu"}


def plaza_quarters(by="polygon", exact=False):
    """Located plazas by quarter, keyed to the district polygon or to the census area (`by="census area"`) they lie in.

    `exact` keeps only plazas placed by the same name in the highway authority's own list, the surest matches.
    """
    m = pd.read_csv(DATA / "fastag_tolls" / "plaza_month.csv").drop(columns=["state", "district"])
    where = pd.read_csv(DATA / "fastag_tolls" / "plazas.csv").dropna(subset=["polygon_name"])
    if exact:
        where = where[where.location_source.eq("nhai_tis_2022") & where.match_kind.eq("same_name")]
    where = where[["plaza_id", "state", "district", "polygon_name"]]
    m = m.merge(where, on="plaza_id")
    m["unit"] = m.state + "|" + m.polygon_name if by == "polygon" else (m.state + "|" + m.district).map(census_clusters()[1])
    m["t"] = m.year * 4 + (m.month - 1) // 3
    for name, columns in CLASSES.items():
        m[name] = m[columns].sum(axis=1, min_count=1)
    q = m.dropna(subset=["unit"]).groupby(["plaza_id", "unit", "t"], as_index=False).agg(months=("month", "nunique"), cars=("cars", "sum"), goods=("goods", "sum"))
    return q[q.months.eq(3) & q.cars.gt(0) & q.goods.gt(0)]


def matched_growth(q, k):
    """Growth over k quarters in each district, on the plazas that reported in both quarters."""
    before = q.assign(t=q.t + k).rename(columns={"cars": "cars_before", "goods": "goods_before"})[["plaza_id", "t", "cars_before", "goods_before"]]
    both = q.merge(before, on=["plaza_id", "t"])
    s = both.groupby(["unit", "t"]).agg(plazas=("plaza_id", "nunique"), cars=("cars", "sum"), goods=("goods", "sum"), cars_before=("cars_before", "sum"), goods_before=("goods_before", "sum"))
    return pd.DataFrame({f"cars_{k}": np.log(s.cars / s.cars_before), f"goods_{k}": np.log(s.goods / s.goods_before), f"plazas_{k}": s.plazas}).reset_index()


def with_traffic(g, q):
    """Add matched growth over one and four quarters to a panel of places, and a chained index of each vehicle class.

    The index lets the later-years test take its own changes. It starts at zero in the quarter
    before a place's first growth rate and ends at the first quarter with no matched plaza.
    """
    g = g.merge(matched_growth(q, 1), on=["unit", "t"], how="left").merge(matched_growth(q, 4), on=["unit", "t"], how="left").sort_values(["unit", "t"], ignore_index=True)
    for name in CLASSES:
        growth = g[f"{name}_1"]
        started = growth.notna().groupby(g.unit).cummax()
        broken = (started & growth.isna()).groupby(g.unit).cummax()
        g[f"log_toll_{name}"] = growth.where(~broken).groupby(g.unit).cumsum().where(started & ~broken)
        base = g.unit.map(g[started].groupby("unit").t.min() - 1)
        g.loc[g.t.eq(base), f"log_toll_{name}"] = 0.0
    return g


def panel():
    return with_traffic(areas(), plaza_quarters())


def beside_the_seasonal_rule():
    """Does car traffic add to the rules already found (rural share by calendar quarter, two-wheelers, phones)?

    Scored on the census areas of `test_seasonal_leads.py`, each rule fitted on the two years
    before and applied to 2024-2026, on the area-quarters where every series is present.
    """
    d = with_traffic(seasonal_panel(), plaza_quarters(by="census area"))
    complete = pd.concat([change(d, c, 1) for c in ("log_count", "log_two_wheelers", "log_phones", "log_toll_cars")], axis=1).notna().all(axis=1)
    rules = (("rural share x calendar quarter", SEASON), ("car traffic at toll plazas", ["log_toll_cars"]), ("rural share x calendar quarter, and car traffic", SEASON + ["log_toll_cars"]),
             ("rural share x calendar quarter, two-wheelers and phones", SEASON + ["log_two_wheelers", "log_phones"]), ("all four", SEASON + ["log_two_wheelers", "log_phones", "log_toll_cars"]))
    return pd.concat([holdout_tests(d, xs, k=1, group="state_t", years=(2024, 2025, 2026), window=2, rows=complete, rule=name) for name, xs in rules], ignore_index=True)


def estimates(g):
    rows = []
    groups = [("all districts with a plaza", g), ("most visitor-dependent fifth", g[g["rank"] > 0.8]), ("the other four fifths", g[g["rank"] <= 0.8])]
    for group, part in groups:
        for y, k, absorb, how in (("dy", 1, ("st",), "quarter on quarter"), ("dy", 1, ("st", "us"), "quarter on quarter, own seasonal pattern removed"), ("dy4", 4, ("st",), "year on year"), ("dy4", 4, ("st", "unit"), "year on year, own average growth removed")):
            s = part.dropna(subset=[y, f"cars_{k}", f"goods_{k}"])
            s = s[s.groupby("st").unit.transform("size") > 1]
            for first, second in (("cars", "goods"), ("goods", "cars")):
                alone = Within(s, y, f"{first}_{k}", absorb=absorb, cluster="state").row(wild=group == "all districts with a plaza", districts=group, change=how, vehicles=first, model="alone", areas=s.unit.nunique())
                beside = Within(s, y, [f"{first}_{k}", f"{second}_{k}"], absorb=absorb, cluster="state").row(wild=False, districts=group, change=how, vehicles=first, model=f"beside {second}", areas=s.unit.nunique())
                rows += [alone, beside]
    return pd.DataFrame(rows)


def checks(g):
    """Does the link between car traffic and payments hold in each period, without extreme quarters, and beside phone activity?

    Every row is the quarter-on-quarter elasticity to car traffic within a state and quarter. Rows
    on all years also remove each district's own calendar-quarter pattern; a few years of data are
    too short for that, so the rows on part of the period do not. FASTag's annual pass for cars
    began on 15 August 2025 and may change which crossings are counted, so the estimate is repeated
    on the quarters before it.
    """
    rows = []

    def add(name, part, absorb=("st", "us"), extra=(), **more):
        s = part.dropna(subset=["dy", "cars_1", *extra])
        s = s[s.groupby("st").unit.transform("size") > 1]
        rows.append({"check": name, **Within(s, "dy", ["cars_1", *extra], absorb=absorb, cluster="state").row(wild=False), "areas": s.unit.nunique(), "own_seasonal_pattern_removed": "us" in absorb, **more})

    seen = g.dropna(subset=["dy", "cars_1"])
    add("all quarters", g)
    add("beside phones present", g, extra=("dx",))
    add("through 2025 Q2, before the annual pass", g[g.t <= 2025 * 4 + 1])
    add("without the 1% highest and lowest growth in transactions", seen[seen.dy.between(*seen.dy.quantile([0.01, 0.99]))])
    add("without the 1% highest and lowest growth in car traffic", seen[seen.cars_1.between(*seen.cars_1.quantile([0.01, 0.99]))])
    add("only plazas placed by the same name in the highway authority's list", with_traffic(areas(), plaza_quarters(exact=True)))
    add("districts with one matched plaza", g[g.plazas_1.eq(1)])
    add("districts with two or more matched plazas", g[g.plazas_1.ge(2)])
    add("without Prayagraj and Mulugu, hosts of the largest gatherings", g[~g.unit.isin(GATHERINGS)])
    add("without Prayagraj and Mulugu, own seasonal pattern kept", g[~g.unit.isin(GATHERINGS)], absorb=("st",))
    add("2022 to 2023", g[g.year <= 2023], absorb=("st",))
    add("2024 to 2026", g[g.year >= 2024], absorb=("st",))
    add("2025 Q3 on, after the annual pass", g[g.t >= 2025 * 4 + 2], absorb=("st",))
    left_out = {}
    for state in sorted(seen.state.unique()):
        s = seen[seen.state.ne(state)]
        left_out[state] = Within(s[s.groupby("st").unit.transform("size") > 1], "dy", "cars_1", absorb=("st", "us"), cluster="state").beta
    left_out = pd.Series(left_out)
    rows.append({"check": f"lowest with one state left out ({left_out.idxmin()})", "estimate": left_out.min(), "own_seasonal_pattern_removed": True})
    rows.append({"check": f"highest with one state left out ({left_out.idxmax()})", "estimate": left_out.max(), "own_seasonal_pattern_removed": True})
    for y, k, how in (("dy", 1, "quarter on quarter"), ("dy4", 4, "year on year")):
        s = g.dropna(subset=[y, f"cars_{k}", "dependence"]).copy()
        s["gradient"] = s[f"cars_{k}"] * (s.dependence - s.dependence.mean())
        rows.append({"check": f"rise in the elasticity per log point of visitor dependence, {how}", **Within(s, y, ["gradient", f"cars_{k}"], absorb=("st",), cluster="state").row(wild=True), "areas": s.unit.nunique(),
                     "own_seasonal_pattern_removed": False})
    return pd.DataFrame(rows)


def timing(g):
    """Car traffic a quarter earlier and in the following period against this period's payments.

    On year-on-year changes, next year's traffic should be unrelated to this year's payments; if it
    were as strongly related as this year's, the two would only share a trend. On quarter-on-quarter
    changes a negative sign either side is what a passing rise in both gives.
    """
    rows = []
    for y, k, how in (("dy", 1, "quarter on quarter"), ("dy4", 4, "year on year")):
        s = g.copy()
        by = s.groupby("unit")[f"cars_{k}"]
        s["earlier"], s["later"] = by.shift(1), by.shift(-k)
        for name, column in (("same period", f"cars_{k}"), ("a quarter earlier", "earlier"), ("the following period", "later")):
            part = s.dropna(subset=[y, column])
            part = part[part.groupby("st").unit.transform("size") > 1]
            rows.append(Within(part, y, column, absorb=("st",), cluster="state").row(wild=False, change=how, traffic=name))
    return pd.DataFrame(rows)


def top_ups(g):
    """Could FASTag top-ups paid on PhonePe produce the link by themselves?

    A top-up made near a plaza is itself a PhonePe transaction. If that were the link, the
    elasticity could be no larger than top-ups as a share of the district's transactions, and so no
    larger than car crossings per PhonePe transaction even with one top-up for every crossing.
    Districts are split into thirds by that ratio.
    """
    crossings = plaza_quarters().groupby(["unit", "t"]).cars.sum().rename("car_crossings").reset_index()
    g = g.merge(crossings, on=["unit", "t"], how="left")
    seen = g[g.car_crossings.notna()]
    ratio = seen.groupby("unit").car_crossings.sum() / seen.groupby("unit")["count"].sum()
    g["ratio"] = g.unit.map(ratio)
    low, high = ratio.quantile([1 / 3, 2 / 3])
    rows = []
    for name, part in (("lowest third", g[g.ratio <= low]), ("middle third", g[(g.ratio > low) & (g.ratio <= high)]), ("highest third", g[g.ratio > high])):
        for absorb, how in ((("st",), "quarter on quarter"), (("st", "us"), "quarter on quarter, own seasonal pattern removed")):
            s = part.dropna(subset=["dy", "cars_1"])
            s = s[s.groupby("st").unit.transform("size") > 1]
            rows.append(Within(s, "dy", "cars_1", absorb=absorb, cluster="state").row(wild=False, districts_by_car_crossings_per_phonepe_transaction=name, change=how, areas=s.unit.nunique(),
                                                                                       median_crossings_per_100_transactions=100 * part.drop_duplicates("unit").ratio.median()))
    return pd.DataFrame(rows)


def against_state(g):
    """Growth in transactions and in each class of traffic, each less the average of the state's districts that quarter."""
    s = g.dropna(subset=["dy", "cars_1", "goods_1"])
    s = s[s.groupby("st").unit.transform("size") > 1].copy()
    for column in ("dy", "cars_1", "goods_1"):
        s[column] = s[column] - s.groupby("st")[column].transform("mean")
    return s


def pictures(g):
    """The tables the report's charts are drawn from. Nothing here is a new estimate.

    bins             twenty groups of district-quarters from the largest fall in traffic to the largest rise, with average
                     growth in transactions, both against the state that quarter; for goods vehicles, car traffic is
                     taken out of both first, so the slope is the one `estimates` reports beside cars
    examples         the two districts in GATHERINGS, quarter by quarter
    areas            the district polygons that have a growth rate
    vehicle_classes  FASTag transactions by vehicle class in the latest year
    coverage         how much of the reports could be placed in a district
    """
    s = against_state(g)
    held = lambda y, x: y - x * (x * y).sum() / (x**2).sum()  # what is left of y once x is taken out
    bins = []
    for name, x, y in (("cars", s.cars_1, s.dy), ("goods, car traffic held fixed", held(s.goods_1, s.cars_1), held(s.dy, s.cars_1))):
        cut = pd.qcut(x, 20, labels=False)
        bins.append(pd.DataFrame({"vehicles": name, "traffic_growth_against_state": x.groupby(cut).mean(), "transaction_growth_against_state": y.groupby(cut).mean(),
                                  "district_quarters": x.groupby(cut).size(), "slope": (x * y).sum() / (x**2).sum()}).rename_axis("bin").reset_index())
    examples = s[s.unit.isin(GATHERINGS)].assign(name=lambda x: x.unit.map(GATHERINGS))[["name", "unit", "year", "quarter", "cars_1", "goods_1", "dy", "plazas_1"]]
    examples = examples.rename(columns={"cars_1": "car_traffic_growth_against_state", "goods_1": "goods_traffic_growth_against_state", "dy": "transaction_growth_against_state", "plazas_1": "matched_plazas"})
    areas = s.groupby(["state", "unit"], as_index=False).agg(quarters=("t", "size"), matched_plazas=("plazas_1", "median"))

    months = pd.read_csv(DATA / "fastag_tolls" / "plaza_month.csv")
    where = pd.read_csv(DATA / "fastag_tolls" / "plazas.csv")
    placed = where[where.polygon_name.notna()]
    latest = months[months.year.eq(months.year.max())]
    totals = latest[[c for columns in CLASSES.values() for c in columns]].sum()
    classes = pd.DataFrame({"vehicle_class": totals.index.str.replace("_transactions", ""), "counted_as": ["cars"] + ["goods"] * (len(totals) - 1), "year": int(months.year.max()),
                            "months": latest.month.nunique(), "transactions": totals.to_numpy(), "share": totals.to_numpy() / totals.sum()})
    in_district = months.plaza_id.isin(placed.plaza_id)
    coverage = pd.DataFrame([("toll plazas in the reports", len(where)), ("plazas placed in a district", len(placed)), ("months of reports", months[["year", "month"]].drop_duplicates().shape[0]),
                             ("share of FASTag transactions at placed plazas", months[in_district].transactions.sum() / months.transactions.sum()),
                             ("share of FASTag transactions at placed plazas, latest year", latest[latest.plaza_id.isin(placed.plaza_id)].transactions.sum() / latest.transactions.sum()),
                             ("district polygons with a placed plaza", placed.drop_duplicates(["state", "polygon_name"]).shape[0]), ("district polygons with a growth rate", s.unit.nunique()),
                             ("district-quarters", len(s)), ("car and jeep transactions a month at placed plazas, latest year", latest[latest.plaza_id.isin(placed.plaza_id)].car_jeep_transactions.sum() / latest.month.nunique())],
                            columns=["measure", "value"])
    return {"bins": pd.concat(bins, ignore_index=True), "examples": examples, "areas": areas, "vehicle_classes": classes, "coverage": coverage}


def states():
    """The same link with whole states as the units: located plazas added up by state, states compared within a quarter."""
    q = plaza_quarters()
    d = with_traffic(pulse_panel("state"), q.assign(unit=q.unit.str.split("|").str[0]))
    d["dy"], d["dy4"], d["us"] = change(d, "log_count", 1), change(d, "log_count", 4), d.unit + "|" + d.quarter.astype(str)
    rows = []
    for y, k, absorb, how in (("dy", 1, ("t",), "quarter on quarter"), ("dy", 1, ("t", "us"), "quarter on quarter, own seasonal pattern removed"), ("dy4", 4, ("t", "unit"), "year on year, own average growth removed")):
        for vehicles in CLASSES:
            rows.append(Within(d, y, f"{vehicles}_{k}", absorb=absorb, cluster="state").row(wild=True, change=how, vehicles=vehicles))
    return pd.DataFrame(rows)


def later_years(g):
    out = []
    for k, how in ((1, "quarter on quarter"), (4, "year on year")):
        for xs, name in ((["log_toll_cars"], "cars"), (["log_toll_goods"], "goods"), (["log_toll_cars", "log_toll_goods"], "cars and goods"), (["log_phones"], "phones present"), (["log_toll_cars", "log_phones"], "cars and phones present")):
            out.append(holdout_tests(g, xs, k=k, group="state_t", years=(2024, 2025, 2026), window=2, rows=g.log_toll_cars.notna().to_numpy(), vehicles=name, change=how))
    return pd.concat(out, ignore_index=True)


def main():
    g = panel()
    tables = {"estimates": estimates(g), "checks": checks(g), "timing": timing(g), "later_years": later_years(g), "beside_the_seasonal_rule": beside_the_seasonal_rule(), "top_ups": top_ups(g), "states": states(), **pictures(g)}
    save_tests("fastag_tolls", **tables)
    e, later = tables["estimates"], tables["later_years"]
    pick = lambda change, vehicles="cars", model="alone": e[e.districts.eq("all districts with a plaza") & e.change.eq(change) & e.vehicles.eq(vehicles) & e.model.eq(model)].iloc[0]
    main_row, goods, yearly = pick("quarter on quarter, own seasonal pattern removed"), pick("quarter on quarter, own seasonal pattern removed", "goods", "beside cars"), pick("year on year")
    held = later[later.year.astype(str).eq("pooled") & later.vehicles.eq("cars") & later.change.eq("quarter on quarter")].iloc[0]
    log_idea("fastag_tolls", "Car traffic at a district's toll plazas predicts its payments", f"{int(main_row.areas)} district polygons with a located toll plaza x quarter", "2022 Q2 to 2026 Q3",
             "quarter-on-quarter change in log count on the change in log car and jeep FASTag transactions at matched plazas, state-by-quarter and area-by-calendar-quarter effects", main_row, "promising",
             note=(f"goods vehicles beside cars {goods.estimate:+.3f} (p {goods.p:.2f}); year on year {yearly.estimate:.3f} (bootstrap p {yearly.p_wild:.3f}); a rule from the two years before explains "
                   f"{100 * held.r2_oos:.1f}% of later quarter-to-quarter differences ({100 * held.r2_low:.1f}% to {100 * held.r2_high:.1f}%), positive in each of 2024-2026"), holdout_r2=held.r2_oos)
    pd.set_option("display.width", 250)
    c = tables["checks"]
    print(c[["check", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "areas", "own_seasonal_pattern_removed"]].round(3).to_string(index=False))
    print(tables["top_ups"][["districts_by_car_crossings_per_phonepe_transaction", "change", "estimate", "ci_low", "ci_high", "p", "areas", "median_crossings_per_100_transactions"]].round(3).to_string(index=False))
    b = tables["beside_the_seasonal_rule"]
    print(b[b.year.astype(str).eq("pooled")][["rule", "n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high"]].round(3).to_string(index=False))
    print(e[["districts", "change", "vehicles", "model", "estimate", "ci_low", "ci_high", "p", "p_wild", "partial_r2", "n", "areas", "clusters"]].round(3).to_string(index=False))
    print(tables["timing"][["change", "traffic", "estimate", "ci_low", "ci_high", "p", "n"]].round(3).to_string(index=False))
    print(later[later.year.astype(str).eq("pooled")][["vehicles", "change", "n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high"]].round(3).to_string(index=False))
    return g, tables


if __name__ == "__main__":
    main()
