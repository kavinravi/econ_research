"""Do districts near a yearly gathering's host also lift in the month it is held?

`test_gatherings_by_month.py` found the host district of a large yearly gathering above the rest
of its state in the gathering's months (NPCI's all-app UPI counts, March to October 2026).
`test_crowd_footprint.py` found, in PhonePe's quarterly counts, that the giant one-off gatherings
also lifted districts within about 150 km. If pilgrims pay on the way, the monthly counts should
show the same around the yearly gatherings: districts near the host up in the same months, less
so further out.

Fixed before the first run:
  sample      districts that host nothing on the list; hosts are left out
  exposure    for a district, the largest share of a month's days inside a tier 1 gathering whose
              host lies within the ring (inside points of the district polygons, great-circle km)
  rings       up to 75 km, 75 to 150 km, 150 to 300 km; primary: up to 150 km
  estimate    log transactions on exposure, with each district's own average and each state's
              month removed, standard errors clustered by state
  inference   each host replaced by a district of its state that hosts nothing, 1,000 times,
              keeping the calendar; the p-value is the share of draws at least as far from zero
  secondary   all 34 gatherings in place of tier 1
One year of months cannot separate a gathering from the season of the places around it.
Transaction counts only.

Tables written:
  estimates   the lift by ring, for tier 1 and for all gatherings, with stand-in ranges
  coverage    how many districts and district-months fall in each ring

Run from the analysis directory:
    ../.venv/bin/python test_gatherings_neighbours.py
"""
import numpy as np
import pandas as pd

from prepare_district_crosswalk import load as load_polygons
from predictors import Within, log_idea, save_tests
from test_gatherings_by_month import exposure, gatherings, panel
from test_neighbour_traffic import kilometres

RINGS = {"up to 150 km": (0, 150), "up to 75 km": (0, 75), "75 to 150 km": (75, 150), "150 to 300 km": (150, 300)}
DRAWS = 1000


def distances(polygon_of):
    """Kilometres between every pair of district labels, from an inside point of the polygon each lies in."""
    polygons = load_polygons()[0]
    points = pd.Series([shape.representative_point() for shape in polygons.geometry], index=polygons.state + "|" + polygons.district)
    points = points[~points.index.duplicated()]
    labels = pd.Series(polygon_of)
    labels = labels[labels.isin(points.index)]
    return kilometres(pd.Series(points.reindex(labels.to_numpy()).to_numpy(), index=labels.index))


def nearby(e, km, low, high, sample):
    """For each district in the sample and month, the largest exposure among hosts whose point lies in the ring."""
    hosts = [h for h in e.unit.unique() if h in km.index]
    rows = []
    for host in hosts:
        d = km.loc[host]
        ring = d[(d > low) & (d <= high)].index.intersection(sample)
        if len(ring):
            part = e[e.unit.eq(host)]
            rows.append(pd.DataFrame({"unit": np.repeat(ring.to_numpy(), len(part)), "m": np.tile(part.m.to_numpy(), len(ring)), "near": np.tile(part.exposure.to_numpy(), len(ring))}))
    if not rows:
        return pd.DataFrame(columns=["unit", "m", "near"])
    return pd.concat(rows).groupby(["unit", "m"], as_index=False).near.max()


def lift(a, near):
    s = a.merge(near, on=["unit", "m"], how="left")
    s["near"] = s.near.fillna(0.0)
    return Within(s, "log_upi", "near", absorb=("unit", "st"), cluster="state"), s


def main():
    a, polygon_of = panel()
    g = gatherings(set(a.unit))
    g = g[g.in_panel]
    km = distances(polygon_of)
    every_host = set(g.unit)
    sample = a[~a.unit.isin(every_host) & a.unit.isin(km.index)]
    sample = sample[sample.groupby("st").unit.transform("size") > 1]
    units = pd.Index(sample.unit.unique())
    state = a.drop_duplicates("unit").set_index("unit").state
    free = sample.drop_duplicates("unit").groupby("state").unit.apply(list)
    rng = np.random.default_rng(20261222)
    rows, cover = [], []
    for which, chosen in (("tier 1", g[g.tier.eq(1)]), ("all gatherings", g)):
        e = exposure(chosen)
        hosts = [h for h in e.unit.unique() if h in km.index]
        for name, (low, high) in RINGS.items():
            near = nearby(e, km, low, high, units)
            fit, s = lift(sample, near)
            draws = []
            if which == "tier 1" or name == "up to 150 km":
                for _ in range(DRAWS):
                    swap = {h: free[state[h]][rng.integers(len(free[state[h]]))] for h in hosts if state[h] in free.index}
                    fake = e[e.unit.isin(swap)].assign(unit=lambda d: d.unit.map(swap))
                    draws.append(lift(sample, nearby(fake, km, low, high, units))[0].beta)
            draws = np.array(draws)
            rows.append(fit.row(gatherings=which, ring=name, districts_near=int(near.unit.nunique()), hosts=len(hosts),
                                stand_in_low=np.quantile(draws, 0.025) if len(draws) else np.nan, stand_in_high=np.quantile(draws, 0.975) if len(draws) else np.nan,
                                p_stand_in=float((np.abs(draws) >= abs(fit.beta)).mean()) if len(draws) else np.nan))
            cover.append({"gatherings": which, "ring": name, "districts_near": int(near.unit.nunique()), "district_months_near": int((s.near > 0).sum()), "districts_in_sample": int(s.unit.nunique()), "hosts": len(hosts)})
    e, c = pd.DataFrame(rows), pd.DataFrame(cover)
    save_tests("gatherings_neighbours", estimates=e, coverage=c)
    pd.set_option("display.width", 250)
    print(e[["gatherings", "ring", "estimate", "ci_low", "ci_high", "p", "stand_in_low", "stand_in_high", "p_stand_in", "districts_near", "hosts", "n", "clusters"]].round(4).to_string(index=False))
    print(c.to_string(index=False))
    first = e.iloc[0]
    by_ring = e[e.gatherings.eq("tier 1")].set_index("ring")
    log_idea("gatherings_neighbours", "Districts near a yearly gathering's host also lift in the months it is held",
             f"{int(first.districts_near)} districts within 150 km of a tier 1 host, against the other districts of their states", "March to October 2026, by month",
             "lift in log all-app UPI transactions during a full month of a tier 1 gathering within 150 km, district and state-by-month effects; hosts replaced by other districts of their state for the p-value",
             {**first.to_dict(), "p": first.p_stand_in}, "promising" if first.p_stand_in < 0.05 and first.estimate > 0 else "weak" if first.p_stand_in < 0.10 and first.estimate > 0 else "no signal",
             f"stand-in range {first.stand_in_low:.3f} to {first.stand_in_high:.3f}; by ring: up to 75 km {by_ring.loc['up to 75 km'].estimate:.3f}, 75 to 150 km {by_ring.loc['75 to 150 km'].estimate:.3f}, "
             f"150 to 300 km {by_ring.loc['150 to 300 km'].estimate:.3f}; all 34 gatherings within 150 km {e[e.gatherings.eq('all gatherings')].iloc[0].estimate:.3f}")


if __name__ == "__main__":
    main()
