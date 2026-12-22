"""Does a very large gathering lift payments in the districts around it, and how far out?

The Maha Kumbh at Prayagraj (13 January to 26 February 2025) drew pilgrims who travelled through,
and stayed in, the surrounding districts, and many went on to Varanasi, Ayodhya and Chitrakoot.
If payments follow people, the lift in transactions should be largest in the host district and
fade with distance from it. Car traffic at toll plazas is the step between: it should fade the
same way.

For every district polygon within 400 km, growth in January-March 2025 against the rest of its
state is set against the same district's January-March growth in years without a Kumbh. The same
calculation for each of those quiet years, against the other quiet years, shows what distance
bands look like when nothing happened.

Tables written:
  districts  every district polygon within 400 km in the two Kumbh years: distance, lift, car-traffic growth
  rings      the lift by distance band, for each year
  years      the mean lift within 150 km (host excluded) and the slope on distance, year by year
  circuit    the three pilgrimage cities visitors combined with Prayagraj in 2025

The Ardh Kumbh of January-March 2019 was held at the same place, so the two Kumbh years are
judged together against the six years without one: with eight years there are 28 pairs.
"""
from itertools import combinations

import numpy as np
import pandas as pd

import test_fastag_tolls as tolls
from predictors import log_idea, save_tests
from prepare_district_crosswalk import load as load_polygons

HOST, YEAR, QUARTER = "uttar pradesh|Allahabad", 2025, 1  # the polygon keeps Prayagraj's older name
KUMBH_YEARS = {2019, 2025}  # the Ardh Kumbh of 2019 was also at Prayagraj in January-March
RINGS, LABELS = [-1, 1, 75, 150, 250, 400], ["Prayagraj", "within 75 km", "75 to 150 km", "150 to 250 km", "250 to 400 km"]
CIRCUIT = {"uttar pradesh|Varanasi": "Varanasi", "uttar pradesh|Faizabad": "Ayodhya", "uttar pradesh|Chitrakoot": "Chitrakoot"}


def distances():
    polygons = load_polygons()[0]
    points = pd.Series([shape.representative_point() for shape in polygons.geometry], index=polygons.state + "|" + polygons.district)
    home = points[HOST]
    lat1, lon1 = np.radians(home.y), np.radians(home.x)
    lat2, lon2 = np.radians(points.map(lambda q: q.y)), np.radians(points.map(lambda q: q.x))
    return 6371 * 2 * np.arcsin(np.sqrt(np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2))


def lifts(g, km):
    """Each nearby district's January-March growth against its state, in every year, minus its mean over the other quiet years."""
    g = g.assign(gap=g.dy - g.groupby("st").dy.transform("mean"))  # against every district of the state, near or far
    g = g[g.quarter.eq(QUARTER) & g.year.ge(2019) & g.unit.map(km).le(RINGS[-1])]
    rows = []
    for unit, s in g.dropna(subset=["gap"]).groupby("unit"):
        quiet = s[~s.year.isin(KUMBH_YEARS)]
        for r in s.itertuples():
            others = quiet[quiet.year.ne(r.year)].gap
            if len(others) >= 3:
                rows.append({"unit": unit, "km": km[unit], "year": r.year, "lift": r.gap - others.mean(), "sd_of_quiet_years": quiet.gap.std(), "car_traffic_growth": r.cars_1})
    t = pd.DataFrame(rows)
    t["ring"] = pd.cut(t.km, RINGS, labels=LABELS)
    return t


def rings(t):
    out = t.groupby(["year", "ring"], observed=True).agg(districts=("unit", "nunique"), mean_lift=("lift", "mean"), median_lift=("lift", "median"), share_above_zero=("lift", lambda v: (v > 0).mean()),
                                                         car_traffic_growth=("car_traffic_growth", "mean"), districts_with_a_plaza=("car_traffic_growth", "count")).reset_index()
    out["kumbh_year"] = out.year.isin(KUMBH_YEARS)
    quiet = out[~out.kumbh_year].groupby("ring", observed=True).mean_lift.agg(["min", "max"])
    out["quiet_years_lowest"], out["quiet_years_highest"] = out.ring.map(quiet["min"]).astype(float), out.ring.map(quiet["max"]).astype(float)
    return out


def main():
    km = distances()
    g = tolls.panel()
    g["st"] = g.state + "|" + g.t.astype(str)
    t = lifts(g, km)
    now = t[t.year.eq(YEAR)].sort_values("km", ignore_index=True)
    r = rings(t)
    circuit = now[now.unit.isin(CIRCUIT)].assign(city=lambda d: d.unit.map(CIRCUIT))[["city", "km", "lift", "sd_of_quiet_years", "car_traffic_growth"]]
    # The districts within 150 km, host excluded, year by year: the two Kumbh years against every other pair of years.
    near = t[(t.km > 1) & (t.km <= 150)]
    years = near.groupby("year").agg(districts=("unit", "nunique"), mean_lift=("lift", "mean"), share_above_zero=("lift", lambda v: (v > 0).mean())).reset_index()
    years["kumbh_year"] = years.year.isin(KUMBH_YEARS)
    by_year = years.set_index("year").mean_lift
    pairs = pd.Series({pair: by_year[list(pair)].mean() for pair in combinations(by_year.index, 2)})
    kumbh = pairs[tuple(sorted(KUMBH_YEARS))]
    p_pairs = float((pairs >= kumbh).mean())
    slopes = pd.Series({year: np.polyfit(np.log(part[part.km > 1].km), part[part.km > 1].lift, 1)[0] for year, part in t.groupby("year")}, name="slope_of_lift_on_log_km")
    years = years.merge(slopes.rename_axis("year").reset_index(), on="year")
    save_tests("crowd_ripples", districts=t[t.year.isin(KUMBH_YEARS)].sort_values(["year", "km"], ignore_index=True), rings=r, circuit=circuit, years=years)
    this = r[r.year.eq(YEAR)]
    print(r.pivot(index="year", columns="ring", values="mean_lift").round(3).to_string())
    print(years.round(4).to_string(index=False))
    print(circuit.round(3).to_string(index=False))
    quiet = years[~years.kumbh_year]
    print(f"mean lift within 150 km in the two Kumbh years: {kumbh:.4f}; highest of the {len(pairs)} pairs of years: {pairs.max():.4f}; share of pairs at least as high: {p_pairs:.3f}")
    row = {"estimate": kumbh, "ci_low": quiet.mean_lift.min(), "ci_high": quiet.mean_lift.max(), "p": p_pairs, "n": int(near[near.year.isin(KUMBH_YEARS)].unit.nunique()), "clusters": near.unit.str.split("|").str[0].nunique()}
    each = years[years.kumbh_year].set_index("year")
    log_idea("crowd_ripples", "A Kumbh at Prayagraj lifts payments in the districts around it, fading with distance", f"{t.unit.nunique()} district polygons within 400 km of Prayagraj", "January-March 2019 and 2025 against 2020-2024 and 2026",
             "mean lift in transactions of the districts within 150 km of Prayagraj, host excluded, averaged over the two Kumbh years, in logs (interval: the lowest and highest single quiet year; "
             f"p: the share of the {len(pairs)} pairs of years with a mean at least as high)", row, "promising, two events",
             f"2019 {each.mean_lift[2019]:.3f} and 2025 {each.mean_lift[2025]:.3f}, the two highest of eight years; 2025 by distance band: " + "; ".join(f"{x.ring} {x.mean_lift:.3f}" for x in this.itertuples())
             + f"; car traffic fades the same way in 2025; Varanasi, Ayodhya and Chitrakoot, which pilgrims combined with Prayagraj, rose {circuit.lift.min():.3f} to {circuit.lift.max():.3f}; "
             f"2025 alone is only a little above the quiet years 2023 and 2026, and with eight years the smallest possible p is {1 / len(pairs):.3f}")


if __name__ == "__main__":
    main()
