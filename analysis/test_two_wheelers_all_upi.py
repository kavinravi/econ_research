"""A second source for the two-wheeler term: do registrations move with UPI payments across all apps, month by month?

`test_early_read_wider.py` found that two months of two-wheeler registrations add a little to the
early read of PhonePe's quarter, mostly in districts that depend least on visitors. PhonePe's
counts are quarterly. NPCI's counts across every app are monthly from March 2026
(`data/npci_upi`), and the registration counts are monthly to August 2026
(`data/vahan_registrations`), so the two can be set side by side for five month-to-month changes.

Fixed before the first run:
  outcome     growth over one month in a district's all-app UPI transactions, districts with a
              million transactions a month
  measure     growth over one month in two-wheelers registered, districts with at least 100
              registered in both months, capped at one log point either way
  estimate    within state and month, standard errors clustered by state; cars registered run
              beside two-wheelers as a comparison
  by month    the same for each of the five months alone
Transaction counts only.

Added after the first run, as checks on a positive result:
  rural season   the district's rural share (Census 2011) allowed its own effect in every month,
                 since rural districts stall in June to August in payments and in purchases alike
  timing         registrations in the month before and the month after beside this month's
  toll traffic   car traffic at the district's toll plazas beside registrations, where it has one
  halves         the more and the less rural half of each state
  own average    each district's own average growth over the five months removed

Tables written:
  estimates   elasticities, two-wheelers alone and beside cars registered
  by_month    the two-wheeler elasticity for each month
  checks      the four checks

Run from the analysis directory:
    ../.venv/bin/python test_two_wheelers_all_upi.py
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, census_clusters, log_idea, save_tests
from test_seasonal_leads import district_panel
from test_traffic_all_upi import districts, monthly, monthly_traffic

MIN_REGISTERED = 100


def registrations():
    """Growth over one month in two-wheelers and cars registered, by Pulse district."""
    v = pd.read_csv(DATA / "vahan_registrations" / "district_month.csv")
    v["unit"], v["m"] = v.state + "|" + v.district, v.year * 12 + v.month - 1
    v = v[["unit", "m", "registrations_two_wheeler", "registrations_car"]].rename(columns={"registrations_two_wheeler": "bikes", "registrations_car": "cars"})
    before = v.assign(m=v.m + 1).rename(columns={"bikes": "bikes_before", "cars": "cars_before"})
    v = v.merge(before, on=["unit", "m"])
    for name in ("bikes", "cars"):
        enough = v[name].ge(MIN_REGISTERED) & v[f"{name}_before"].ge(MIN_REGISTERED)
        v[f"d_{name}"] = np.log(v[name] / v[f"{name}_before"]).clip(-1, 1).where(enough)
    return v[["unit", "m", "d_bikes", "d_cars"]]


def checks(s, polygon_of):
    """The two-wheeler elasticity beside the rural season, beside the months either side, and beside toll traffic."""
    rows = []
    rural = district_panel().drop_duplicates("unit").set_index("unit").rural
    s = s.assign(rural=s.unit.map(census_clusters()[1]).map(rural))
    r = s.dropna(subset=["rural"]).copy()
    months = sorted(r.m.unique())
    for m in months:
        r[f"rural_{m}"] = r.rural * r.m.eq(m)
    seasons = [f"rural_{m}" for m in months]
    rows.append(Within(r, "dy", ["d_bikes"] + seasons, absorb=("st",), cluster="state").row(check="beside the rural share in every month", term_shown="two-wheelers registered", districts=r.unit.nunique()))
    rows.append(Within(s, "dy", "d_bikes", absorb=("st", "unit"), cluster="state").row(check="each district's own average growth removed", term_shown="two-wheelers registered", districts=s.unit.nunique()))
    half = r.rural >= r.groupby("state").rural.transform("median")
    for label, part in (("more rural half of each state", r[half]), ("less rural half of each state", r[~half])):
        part = part[part.groupby("st").unit.transform("size") > 1]
        rows.append(Within(part, "dy", "d_bikes", absorb=("st",), cluster="state").row(check=label, term_shown="two-wheelers registered", districts=part.unit.nunique()))
    t = s.sort_values(["unit", "m"]).copy()
    for name, shift in (("before", 1), ("after", -1)):
        other = t[["unit", "m", "d_bikes"]].assign(m=t.m + shift).rename(columns={"d_bikes": f"d_bikes_{name}"})
        t = t.merge(other, on=["unit", "m"], how="left")
    t = t.dropna(subset=["d_bikes_before", "d_bikes_after"])
    for first, shown in (("d_bikes", "this month's registrations"), ("d_bikes_before", "the month before's"), ("d_bikes_after", "the month after's")):
        terms = [first] + [x for x in ("d_bikes", "d_bikes_before", "d_bikes_after") if x != first]
        rows.append(Within(t, "dy", terms, absorb=("st",), cluster="state").row(check="months either side, all three together", term_shown=shown, districts=t.unit.nunique()))
    road = monthly_traffic().rename(columns={"unit": "polygon"})
    w = s.assign(polygon=s.unit.map(polygon_of)).merge(road, on=["polygon", "m"]).dropna(subset=["d_cars_y" if "d_cars_y" in s.columns else "d_cars"])
    car_traffic = "d_cars_y" if "d_cars_y" in w.columns else "d_cars"
    w = w[w.groupby("st").unit.transform("size") > 1]
    rows.append(Within(w, "dy", ["d_bikes", car_traffic], absorb=("st",), cluster="state").row(check="beside car traffic at the district's toll plazas", term_shown="two-wheelers registered", districts=w.unit.nunique()))
    rows.append(Within(w, "dy", [car_traffic, "d_bikes"], absorb=("st",), cluster="state").row(check="beside car traffic at the district's toll plazas", term_shown="car traffic", districts=w.unit.nunique()))
    return pd.DataFrame(rows)


def main():
    u, _ = districts()
    u["label"] = u.state + "|" + u.pulse_district
    polygons = u.dropna(subset=["polygon_name"]).drop_duplicates("label").set_index("label")
    polygon_of = (polygons.state + "|" + polygons.polygon_name).to_dict()
    a = monthly(u, "label").merge(registrations().rename(columns={"d_cars": "d_cars_registered"}), on=["unit", "m"], how="left")
    s = a.dropna(subset=["dy", "d_bikes"])
    s = s[s.groupby("st").unit.transform("size") > 1]
    both = s.dropna(subset=["d_cars_registered"])
    rows = [Within(s, "dy", "d_bikes", absorb=("st",), cluster="state").row(wild=True, registered="two-wheelers", model="alone", districts=s.unit.nunique()),
            Within(both, "dy", ["d_bikes", "d_cars_registered"], absorb=("st",), cluster="state").row(registered="two-wheelers", model="beside cars registered", districts=both.unit.nunique()),
            Within(both, "dy", ["d_cars_registered", "d_bikes"], absorb=("st",), cluster="state").row(registered="cars", model="beside two-wheelers registered", districts=both.unit.nunique())]
    months = [Within(part, "dy", "d_bikes", absorb=("st",), cluster="state").row(month=f"{m // 12}-{m % 12 + 1:02d}", districts=part.unit.nunique()) for m, part in s.groupby("m")]
    e, by_month, c = pd.DataFrame(rows), pd.DataFrame(months), checks(s, polygon_of)
    save_tests("two_wheelers_all_upi", estimates=e, by_month=by_month, checks=c)
    pd.set_option("display.width", 250)
    print(e[["registered", "model", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "districts", "clusters"]].round(4).to_string(index=False))
    print(by_month[["month", "estimate", "ci_low", "ci_high", "p", "n", "districts"]].round(4).to_string(index=False))
    print(c[["check", "term_shown", "estimate", "ci_low", "ci_high", "p", "n", "districts", "clusters"]].round(4).to_string(index=False))
    main_row, cars = e.iloc[0], e.iloc[2]
    season, road = c[c.check.eq("beside the rural share in every month")].iloc[0], c[c.check.eq("beside car traffic at the district's toll plazas") & c.term_shown.eq("two-wheelers registered")].iloc[0]
    before, after = c[c.term_shown.eq("the month before's")].iloc[0], c[c.term_shown.eq("the month after's")].iloc[0]
    own = c[c.check.eq("each district's own average growth removed")].iloc[0]
    p = main_row.p_wild if pd.notna(main_row.p_wild) else main_row.p
    log_idea("two_wheelers_all_upi", "Month to month, a district's two-wheeler registrations move with its UPI transactions across all apps",
             f"{int(main_row.districts)} districts with a million UPI transactions and 100 two-wheelers registered a month", "April to August 2026, by month",
             "elasticity of all-app UPI transactions to two-wheelers registered, over one month, within state and month", main_row,
             "promising" if p < 0.05 and main_row.estimate > 0 else "weak" if p < 0.10 and main_row.estimate > 0 else "no signal",
             f"positive in {int((by_month.estimate > 0).sum())} of {len(by_month)} months; cars registered beside two-wheelers {cars.estimate:.4f} ({cars.ci_low:.4f} to {cars.ci_high:.4f}); checks added "
             f"after the first run: with the rural share allowed its own effect in every month {season.estimate:.4f} ({season.ci_low:.4f} to {season.ci_high:.4f}); beside car traffic at the district's toll "
             f"plazas {road.estimate:.4f} ({road.ci_low:.4f} to {road.ci_high:.4f}); registrations a month before {before.estimate:.4f} and a month after {after.estimate:.4f} beside this month's; with each district's own average growth removed "
             f"{own.estimate:.4f} ({own.ci_low:.4f} to {own.ci_high:.4f})")


if __name__ == "__main__":
    main()
