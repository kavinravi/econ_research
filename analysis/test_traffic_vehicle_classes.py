"""Which vehicles at a toll plaza go with a district's payments: the ones that carry people?

`test_fastag_tolls.py` split toll traffic in two: cars, jeeps and vans against everything
else. The monthly reports print five classes, and they differ in what they carry:

    cars, jeeps and vans              people
    light commercial vehicles         local deliveries and minibuses
    buses and two-axle lorries        people and goods, one class in the report
    three-axle lorries                goods
    lorries with four axles or more   long-distance goods (with the few oversized vehicles)

If payments follow people and not trade, the link with a district's transactions should be
strongest for cars, weaker for the mixed classes and absent for heavy lorries. That ordering
was written down before this script was first run.

Each class's growth is measured on the plazas that reported it in both quarters, for the 396
district polygons with a located plaza (`test_fastag_more_plazas.py`). A district is compared
with the rest of its state in the same quarter. Transaction counts only.

Run from the analysis directory:
    ../.venv/bin/python test_traffic_vehicle_classes.py
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, log_idea, save_tests
from test_fastag_more_plazas import LENSES, placements
from test_visitors import areas

CLASSES = {"cars": ("cars, jeeps and vans", ["car_jeep_transactions"]), "light": ("light commercial vehicles", ["lcv_transactions"]), "two_axle": ("buses and two-axle lorries", ["bus_truck_transactions"]),
           "three_axle": ("three-axle lorries", ["axle_3_transactions"]), "heavy": ("lorries with four axles or more", ["axle_4_6_transactions", "osv_transactions"])}
ORDER = list(CLASSES)


def plaza_quarters(where):
    m = pd.read_csv(DATA / "fastag_tolls" / "plaza_month.csv").drop(columns=["state", "district"]).merge(where, on="plaza_id")
    m["unit"] = m.state + "|" + m.polygon_name
    m["t"] = m.year * 4 + (m.month - 1) // 3
    for name, (_, columns) in CLASSES.items():
        m[name] = m[columns].sum(axis=1, min_count=1)
    q = m.groupby(["plaza_id", "unit", "t"], as_index=False).agg(months=("month", "nunique"), **{name: (name, "sum") for name in ORDER})
    return q[q.months.eq(3) & (q[ORDER] > 0).all(axis=1)]


def matched_growth(q, k):
    """Growth over k quarters in each class, on the plazas that reported every class in both quarters."""
    before = q.assign(t=q.t + k).rename(columns={name: f"{name}_before" for name in ORDER})[["plaza_id", "t"] + [f"{name}_before" for name in ORDER]]
    s = q.merge(before, on=["plaza_id", "t"]).groupby(["unit", "t"]).sum(numeric_only=True)
    out = pd.DataFrame({f"{name}_{k}": np.log(s[name] / s[f"{name}_before"]) for name in ORDER})
    for name in ORDER:
        out[f"{name}_share_{k}"] = s[f"{name}_before"] / s[[f"{n}_before" for n in ORDER]].sum(axis=1)
    return out.reset_index()


def panel():
    q = plaza_quarters(placements()[0]["with the new plazas"])
    return areas().merge(matched_growth(q, 1), on=["unit", "t"], how="left").merge(matched_growth(q, 4), on=["unit", "t"], how="left")


def estimates(g):
    rows = []
    for y, k, absorb, how in LENSES:
        xs = [f"{name}_{k}" for name in ORDER]
        s = g.dropna(subset=[y, *xs])
        s = s[s.groupby("st").unit.transform("size") > 1]
        for name in ORDER:
            label, x = CLASSES[name][0], f"{name}_{k}"
            share = s[f"{name}_share_{k}"].mean()
            rows.append(Within(s, y, x, absorb=absorb, cluster="state").row(wild=how == "quarter on quarter", vehicles=label, change=how, model="alone", areas=s.unit.nunique(), share_of_crossings=share))
            rows.append(Within(s, y, [x] + [v for v in xs if v != x], absorb=absorb, cluster="state").row(wild=how == "quarter on quarter", vehicles=label, change=how, model="beside the other four", areas=s.unit.nunique(),
                                                                                                           share_of_crossings=share))
    return pd.DataFrame(rows)


def by_year(g):
    """The five classes side by side, one year at a time."""
    rows = []
    xs = [f"{name}_1" for name in ORDER]
    s = g.dropna(subset=["dy", *xs])
    s = s[s.groupby("st").unit.transform("size") > 1]
    for year, part in s.groupby(s.t // 4):
        for name in ORDER:
            x = f"{name}_1"
            rows.append(Within(part, "dy", [x] + [v for v in xs if v != x], absorb=("st",), cluster="state").row(vehicles=CLASSES[name][0], year=int(year)))
    return pd.DataFrame(rows)


def main():
    g = panel()
    e, years = estimates(g), by_year(g)
    save_tests("traffic_vehicle_classes", estimates=e, by_year=years)
    pd.set_option("display.width", 250)
    print(e[["change", "model", "vehicles", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "areas", "share_of_crossings"]].round(4).to_string(index=False))
    print(years.pivot(index="year", columns="vehicles", values="estimate")[[CLASSES[n][0] for n in ORDER]].round(3))
    main_rows = e[e.change.eq("quarter on quarter") & e.model.eq("beside the other four")].set_index("vehicles")
    cars, heavy = main_rows.loc[CLASSES["cars"][0]], main_rows.loc[CLASSES["heavy"][0]]
    ordered = main_rows.estimate.reindex([CLASSES[n][0] for n in ORDER])
    log_idea("traffic_vehicle_classes", "of the five vehicle classes at toll plazas, the ones that carry people go with a district's payments",
             f"{int(cars.areas)} district polygons with a located toll plaza x quarter", "2022 Q2-2026 Q3",
             "quarter-on-quarter change in log count on the change in log car, jeep and van crossings with the other four vehicle classes held fixed, state-by-quarter effects",
             cars, "promising" if cars.p_wild < 0.05 and cars.estimate > ordered.iloc[1:].max() else "weak",
             "beside the others: " + "; ".join(f"{v} {b:.3f}" for v, b in ordered.items()) + f"; heavy lorries bootstrap p {heavy.p_wild:.2f}")


if __name__ == "__main__":
    main()
