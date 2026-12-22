"""Does car traffic at toll plazas in nearby districts say anything about a district with no plaza of its own?

Fewer than half of the district areas have a located toll plaza, so the early read rests on the
rural season alone everywhere else (`forecast_next_quarter.py`). `test_traffic_exposure.py`
found that plaza traffic behaves as a gauge of how much people in and around a district are
moving, not as a count of the people who pay. If that is right, the plazas of neighbouring
districts should carry some of the same news, and the early read could reach every district.

Fixed before the first run:
  nearby      plazas in other district polygons whose inside point lies within 100 km of the
              district's own; growth on the plazas that reported in both quarters
  primary     districts with no plaza of their own: growth in transactions on growth in car
              traffic nearby, quarter on quarter, within state and quarter
  beside      districts with a plaza: their own car traffic and car traffic nearby together
  rings       the same for plazas within 50 km, 50 to 100 km and 100 to 200 km
  lenses      quarter on quarter; own seasonal pattern removed; year on year
  back-test   the rule on record, with the first two months of nearby car traffic added for
              census areas that have no traffic reading of their own, 2024 Q1 to 2026 Q3
Lorry traffic nearby is run beside car traffic as the check it was for a district's own plazas.
Transaction counts only.

Added after the first run, which found nothing for districts without a plaza but a link beside
a district's own traffic where it has one: the back-test with nearby car traffic as a term for
every census area.

Tables written:
  estimates   elasticities for districts without and with a plaza, by lens and ring
  coverage    how many districts each ring reaches
  backtest    share of differences in growth explained with and without the nearby term
  gains       the difference, with an interval from resampling states

Run from the analysis directory:
    ../.venv/bin/python test_neighbour_traffic.py
"""
import numpy as np
import pandas as pd

from forecast_next_quarter import SEASON, TERMS, panel as forecast_panel, predict, score
from predictors import DATA, Within, census_clusters, log_idea, save_tests
from prepare_district_crosswalk import load as load_polygons
from test_early_read_wider import gains
from test_fastag_more_plazas import LENSES, placements, plaza_quarters
from test_fastag_tolls import areas, matched_growth
from test_traffic_timing import monthly_cars

RINGS = {"within 100 km": (0, 100), "within 50 km": (0, 50), "50 to 100 km": (50, 100), "100 to 200 km": (100, 200)}
MAIN = "within 100 km"


def kilometres(points):
    """Great-circle distances between every pair of points (a Series of shapely points)."""
    lat, lon = np.radians(points.map(lambda p: p.y).to_numpy()), np.radians(points.map(lambda p: p.x).to_numpy())
    a = np.sin((lat[:, None] - lat[None, :]) / 2) ** 2 + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.sin((lon[:, None] - lon[None, :]) / 2) ** 2
    return pd.DataFrame(6371 * 2 * np.arcsin(np.sqrt(a)), index=points.index, columns=points.index)


def pairs(km, low, high):
    """Every district with each other district whose point lies more than `low` and at most `high` km away."""
    far = km.rename_axis(index="a", columns="b").stack().reset_index()
    far.columns = ["unit", "other", "km"]
    return far[(far.unit != far.other) & (far.km > low) & (far.km <= high)]


def growth_nearby(q, near, k, tag):
    """Growth over k quarters of the traffic at plazas near each district, on the plazas that reported in both quarters."""
    before = q.assign(t=q.t + k).rename(columns={"cars": "cars_before", "goods": "goods_before"})[["plaza_id", "t", "cars_before", "goods_before"]]
    both = q.merge(before, on=["plaza_id", "t"]).rename(columns={"unit": "other"}).merge(near[["unit", "other"]], on="other")
    s = both.groupby(["unit", "t"]).agg(plazas=("plaza_id", "nunique"), cars=("cars", "sum"), goods=("goods", "sum"), cars_before=("cars_before", "sum"), goods_before=("goods_before", "sum"))
    return pd.DataFrame({f"cars_{tag}_{k}": np.log(s.cars / s.cars_before), f"goods_{tag}_{k}": np.log(s.goods / s.goods_before), f"plazas_{tag}_{k}": s.plazas}).reset_index()


def polygon_panel():
    polygons = load_polygons()[0]
    points = pd.Series([shape.representative_point() for shape in polygons.geometry], index=polygons.state + "|" + polygons.district)
    km = kilometres(points[~points.index.duplicated()])
    where = placements()[0]["with the new plazas"]
    q = plaza_quarters(where)
    g = areas()
    for k in (1, 4):
        g = g.merge(matched_growth(q, k), on=["unit", "t"], how="left")
    cover = []
    for name, (low, high) in RINGS.items():
        near = pairs(km, low, high)
        tag = name.replace(" ", "_")
        for k in (1, 4):
            g = g.merge(growth_nearby(q, near, k, tag), on=["unit", "t"], how="left")
        seen = g[g[f"cars_{tag}_1"].notna()]
        cover.append({"plazas": name, "districts_reached": seen.unit.nunique(), "of_them_without_a_plaza": seen[seen.cars_1.isna()].unit.nunique(), "median_plazas_nearby": seen[f"plazas_{tag}_1"].median()})
    return g, pd.DataFrame(cover)


def estimates(g):
    rows = []
    own = g.groupby("unit").cars_1.transform(lambda s: s.notna().any())
    for name in RINGS:
        tag = name.replace(" ", "_")
        for y, k, absorb, how in LENSES:
            near_cars, near_goods = f"cars_{tag}_{k}", f"goods_{tag}_{k}"
            without = g[~own].dropna(subset=[y, near_cars, near_goods])
            without = without[without.groupby("st").unit.transform("size") > 1]
            common = dict(plazas=name, change=how)
            rows.append(Within(without, y, near_cars, absorb=absorb, cluster="state").row(wild=name == MAIN, districts="no plaza of their own", what="car traffic nearby", model="alone", areas=without.unit.nunique(), **common))
            rows.append(Within(without, y, [near_cars, near_goods], absorb=absorb, cluster="state").row(districts="no plaza of their own", what="car traffic nearby", model="beside lorry traffic nearby", areas=without.unit.nunique(), **common))
            rows.append(Within(without, y, [near_goods, near_cars], absorb=absorb, cluster="state").row(districts="no plaza of their own", what="lorry traffic nearby", model="beside car traffic nearby", areas=without.unit.nunique(), **common))
            have = g.dropna(subset=[y, f"cars_{k}", near_cars])
            have = have[have.groupby("st").unit.transform("size") > 1]
            rows.append(Within(have, y, [near_cars, f"cars_{k}"], absorb=absorb, cluster="state").row(wild=name == MAIN, districts="with a plaza", what="car traffic nearby", model="beside their own car traffic", areas=have.unit.nunique(), **common))
            rows.append(Within(have, y, [f"cars_{k}", near_cars], absorb=absorb, cluster="state").row(districts="with a plaza", what="their own car traffic", model="beside car traffic nearby", areas=have.unit.nunique(), **common))
    return pd.DataFrame(rows)


def area_points():
    """An inside point for each census area: the mean of the points of the district polygons its Pulse districts lie in."""
    polygons = load_polygons()[0]
    points = pd.Series([shape.representative_point() for shape in polygons.geometry], index=polygons.state + "|" + polygons.district)
    points = points[~points.index.duplicated()]
    d = pd.read_csv(DATA / "osm_lodging" / "district.csv").dropna(subset=["polygon_name"])
    d["unit"], d["polygon"] = (d.state + "|" + d.district).map(census_clusters()[1]), d.state + "|" + d.polygon_name
    d = d.dropna(subset=["unit"])
    d = d[d.polygon.isin(points.index)]
    d["x"], d["y"] = d.polygon.map(points.map(lambda p: p.x)), d.polygon.map(points.map(lambda p: p.y))
    from shapely.geometry import Point
    mean = d.groupby("unit")[["x", "y"]].mean()
    return pd.Series([Point(x, y) for x, y in zip(mean.x, mean.y)], index=mean.index)


def two_months_nearby(m, near):
    """Cars per month in the first two months of a quarter over the quarter before, at the plazas near each census area (the measure `part_growth` takes of an area's own plazas)."""
    now = m[m.month_of_quarter.isin((1, 2))].groupby(["plaza_id", "unit", "t"]).agg(n=("month_of_quarter", "nunique"), cars=("cars", "sum")).reset_index()
    then = m.groupby(["plaza_id", "t"]).agg(n_before=("month_of_quarter", "nunique"), before=("cars", "sum")).reset_index()
    now, then = now[now.n.eq(2)], then[then.n_before.eq(3)].assign(t=lambda x: x.t + 1)
    both = now.merge(then, on=["plaza_id", "t"]).rename(columns={"unit": "other"}).merge(near[["unit", "other"]], on="other")
    s = both.groupby(["unit", "t"]).agg(cars=("cars", "sum"), before=("before", "sum"))
    return np.log((s.cars / 2) / (s.before / 3)).rename("near").reset_index()


RULE_ON_RECORD, WITH_NEARBY = "rural season and two months of car traffic", "rural season, two months of car traffic, and car traffic nearby where a district has none"
NEARBY_FOR_ALL = "rural season, two months of car traffic, and car traffic nearby for every district (added after the first run)"


def backtest(first=2024 * 4):
    d, last = forecast_panel()
    km = kilometres(area_points())
    near = pairs(km, *RINGS[MAIN])
    d = d.merge(two_months_nearby(monthly_cars(by="census area"), near), on=["unit", "t"], how="left")
    group = d.state + "|" + d.t.astype(str)
    d["near_gap"] = ((d.near - d.near.groupby(group).transform("mean")) * d.cars.isna()).fillna(0.0)  # only where the area has no reading of its own
    d["near_all_gap"] = (d.near - d.near.groupby(group).transform("mean")).fillna(0.0)
    rules = {"rural season only": SEASON, RULE_ON_RECORD: TERMS, WITH_NEARBY: TERMS + ["near_gap"], NEARBY_FOR_ALL: TERMS + ["near_all_gap"]}
    kept = {name: pd.concat([predict(d, t, terms)[0].dropna(subset=["gap"]) for t in range(first, last + 1)]) for name, terms in rules.items()}
    groups = {"all": lambda e: e, "with a located toll plaza that quarter": lambda e: e[e.cars.notna()], "without a toll plaza that quarter": lambda e: e[e.cars.isna()],
              "without a toll plaza, with plazas nearby": lambda e: e[e.cars.isna() & e.near.notna()]}
    scores = pd.DataFrame([{"rule": name, "areas": label, **score(pick(e))} for name, e in kept.items() for label, pick in groups.items()])
    slopes = pd.DataFrame([{"quarter": f"{t // 4} Q{t % 4 + 1}", **predict(d, t, TERMS + ["near_gap"])[1]} for t in range(first, last + 1)])
    return scores, gains(kept, groups, pairs=[(WITH_NEARBY, RULE_ON_RECORD), (NEARBY_FOR_ALL, RULE_ON_RECORD)]), slopes


def main():
    g, cover = polygon_panel()
    e = estimates(g)
    scores, gain, slopes = backtest()
    save_tests("neighbour_traffic", estimates=e, coverage=cover, backtest=scores, gains=gain, slopes=slopes)
    pd.set_option("display.width", 260)
    pd.set_option("display.max_colwidth", 60)
    print(cover.to_string(index=False))
    print(e[["plazas", "change", "districts", "what", "model", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "areas", "clusters"]].round(4).to_string(index=False))
    print(scores[["rule", "areas", "areas_x_quarters", "share_explained", "share_low", "share_high", "correlation"]].round(4).to_string(index=False))
    print(gain.round(4).to_string(index=False))
    print(slopes.round(3).to_string(index=False))

    def pick(districts, what, model, change="quarter on quarter", plazas=MAIN):
        return e[(e.plazas == plazas) & (e.change == change) & (e.districts == districts) & (e.what == what) & (e.model == model)].iloc[0]

    main_row, season, year = (pick("no plaza of their own", "car traffic nearby", "alone", change=c) for c in ("quarter on quarter", "quarter on quarter, own seasonal pattern removed", "year on year"))
    beside, lorries = pick("with a plaza", "car traffic nearby", "beside their own car traffic"), pick("no plaza of their own", "lorry traffic nearby", "beside car traffic nearby")
    won = gain[gain.rule.eq(WITH_NEARBY) & gain.areas.eq("without a toll plaza that quarter")].iloc[0]
    every = gain[gain.rule.eq(NEARBY_FOR_ALL) & gain.areas.eq("with a located toll plaza that quarter")].iloc[0]
    close = pick("no plaza of their own", "car traffic nearby", "alone", plazas="within 50 km")
    positive = main_row.estimate > 0 and (main_row.p_wild if pd.notna(main_row.p_wild) else main_row.p) < 0.05
    log_idea("neighbour_traffic", "Car traffic at toll plazas in nearby districts goes with payments in districts that have no plaza of their own",
             f"{int(main_row.areas)} district polygons with no located plaza and a plaza within 100 km x quarter", "2022 Q2 to 2026 Q3",
             "elasticity of transactions to car traffic at plazas within 100 km, quarter on quarter within state and quarter, in districts with no plaza", main_row,
             "promising" if positive and won.p_no_gain < 0.05 else "weak" if positive else "no signal",
             f"own seasonal pattern removed {season.estimate:.3f} ({season.ci_low:.3f} to {season.ci_high:.3f}); year on year {year.estimate:.3f} ({year.ci_low:.3f} to {year.ci_high:.3f}); "
             f"lorry traffic nearby beside it {lorries.estimate:.3f} ({lorries.ci_low:.3f} to {lorries.ci_high:.3f}); in districts with a plaza, nearby car traffic beside their own {beside.estimate:.3f} "
             f"({beside.ci_low:.3f} to {beside.ci_high:.3f}); back-test in areas without a plaza: the nearby term changes the share explained by {100 * won.gain_in_share_explained:.1f} points "
             f"({100 * won.gain_low:.1f} to {100 * won.gain_high:.1f}; one-sided p {won.p_no_gain:.3f}); plazas within 50 km only, {int(close.areas)} districts: {close.estimate:.3f} "
             f"({close.ci_low:.3f} to {close.ci_high:.3f}); added after the first run: nearby car traffic as a term for every area changes the share explained where there is a plaza by "
             f"{100 * every.gain_in_share_explained:.1f} points ({100 * every.gain_low:.1f} to {100 * every.gain_high:.1f}; one-sided p {every.p_no_gain:.3f})")


if __name__ == "__main__":
    main()
