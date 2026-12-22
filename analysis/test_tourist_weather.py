"""Does the weather at a tourist district, or heat in the plains, move its payments?

Three checks of whether weather carries news about visitors, each with phones present (Ookla)
as the step between weather and payments.

  own_weather  A quarter wetter (or hotter) than the district's normal: do the most visited fifth
               of districts lose or gain on the rest of their state, beyond their own seasonal
               pattern? Rain is CHIRPS against its 1991-2020 normal, in standard deviations.
               Heat is the mean daily maximum against the district's 2017-2026 mean for that
               calendar quarter, and is read only if the temperature table is present (it is
               not in the repository; see data/temperature/README.md).
  plains_heat  April-June heat in the northern plains (Delhi, Haryana, Punjab, Uttar Pradesh,
               Rajasthan, Chandigarh) against April-June growth in the hill states, year by year.
"""
import numpy as np
import pandas as pd

import test_visitors as visitors
from predictors import DATA, Within, log_idea, save_tests

PLAINS = ["delhi", "haryana", "punjab", "uttar pradesh", "rajasthan", "chandigarh"]
HILLS = ["himachal pradesh", "uttarakhand", "jammu and kashmir", "ladakh", "sikkim"]


def polygons():
    return pd.read_csv(DATA / "osm_lodging" / "district.csv")[["state", "district", "polygon_name"]]


def rain():
    r = pd.read_csv(DATA / "chirps_rainfall" / "india_district_month_v3p0.csv.gz")
    r["quarter"] = (r.month - 1) // 3 + 1
    q = r.groupby(["state", "district", "year", "quarter"], as_index=False).agg(rain=("rain_mm", "sum"), months=("month", "nunique"))
    q = q[q.months.eq(3)]
    normal = q[q.year.between(1991, 2020)].groupby(["state", "district", "quarter"]).rain.agg(["mean", "std"]).reset_index()
    q = q.merge(normal, on=["state", "district", "quarter"]).merge(polygons(), on=["state", "district"])
    q["rain_sd"], q["unit"] = (q.rain - q["mean"]) / q["std"].where(q["std"] > 0), q.state + "|" + q.polygon_name
    return q.groupby(["unit", "year", "quarter"], as_index=False).rain_sd.mean()


def heat():
    path = DATA / "temperature" / "district_quarter.csv"
    if not path.exists():
        return None
    t = pd.read_csv(path).merge(polygons(), on=["state", "district"])
    t["unit"] = t.state + "|" + t.polygon_name
    t["heat_c"] = t.tmax_mean_c - t.groupby(["unit", "quarter"]).tmax_mean_c.transform("mean")
    return t


def own_weather(g):
    rows = []
    for period, first in (("2019 to 2026", 2019), ("2022 to 2026", 2022)):
        for column, name in (("rain_sd", "a quarter one standard deviation wetter than normal"), ("heat_c", "a quarter one degree hotter than usual")):
            if column not in g:
                continue
            for y, outcome in (("dy", "transactions"), ("dx", "phones present")):
                s = g[g.year >= first].dropna(subset=[y, column])
                s = s[s.groupby("st").unit.transform("size") > 1].assign(x=lambda d: d[column] * d.tourist)
                rows.append(Within(s, y, ["x", column], absorb=("st", "us")).row(wild=True, period=period, weather=name, moves=outcome, compared="most visited fifth against the rest of the state", areas=s.unit.nunique()))
    return pd.DataFrame(rows)


def plains_heat(g, t):
    hot = t[t.state.isin(PLAINS) & t.quarter.eq(2)].groupby("year").heat_c.mean().rename("plains_heat_c")
    h = g[g.state.isin(HILLS) & g.quarter.eq(2)].merge(hot, on="year")
    h["growth_against_own_average"] = h.dy - h.groupby("unit").dy.transform("mean")
    by_year = h.groupby("year").agg(plains_heat_c=("plains_heat_c", "first"), growth_against_own_average=("growth_against_own_average", "mean"), growth_in_phones_present=("dx", "mean"), hill_districts=("unit", "nunique")).reset_index()
    by_year["correlation_with_transactions"] = by_year.plains_heat_c.corr(by_year.growth_against_own_average)
    by_year["correlation_with_phones"] = by_year.plains_heat_c.corr(by_year.growth_in_phones_present)
    return by_year


def main():
    g = visitors.areas().merge(rain(), on=["unit", "year", "quarter"], how="left")
    t = heat()
    if t is not None:
        g = g.merge(t.groupby(["unit", "year", "quarter"], as_index=False).heat_c.mean(), on=["unit", "year", "quarter"], how="left")
    g = g[g.year >= 2019].copy()
    g["tourist"] = (g["rank"] > 0.8).astype(float)
    tables = {"own_weather": own_weather(g)}
    if t is not None:
        tables["plains_heat"] = plains_heat(g, t)
    save_tests("tourist_weather", **tables)
    print(tables["own_weather"][["period", "weather", "moves", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "clusters"]].round(4).to_string(index=False))
    if t is not None:
        print(tables["plains_heat"].round(3).to_string(index=False))
    o = tables["own_weather"]
    row = o[(o.period == "2022 to 2026") & o.weather.str.contains("wetter") & (o.moves == "transactions")].iloc[0].to_dict()
    hot = o[(o.period == "2022 to 2026") & o.weather.str.contains("hotter") & (o.moves == "transactions")].iloc[0] if t is not None else None
    log_idea("tourist_weather", "Weather at a tourist district, or heat in the plains, moves its payments", "734 district polygons x quarter", "2019 Q1 to 2026 Q3",
             "extra quarterly growth of the most visited fifth of districts in a quarter one standard deviation wetter than normal, own seasonal pattern removed, 2022-2026", row, "no signal",
             "rain at the destination does nothing" + (f"; a quarter one degree hotter than usual goes with {hot.estimate:.4f} more growth in tourist districts from 2022 ({hot.ci_low:.4f} to {hot.ci_high:.4f}), "
             "a third of the 2019-2026 figure and too small to use; hot summers in the northern plains do not show up in the hill states' payments (eight summers)" if t is not None else ""))


if __name__ == "__main__":
    main()
