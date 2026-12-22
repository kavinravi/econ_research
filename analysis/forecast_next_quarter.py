"""A forecast on record: which districts will grow faster than their state next quarter?

PhonePe posts a quarter about two months after it ends. By then the toll reports for the
quarter's first two months have long been out, and the rural season is known years ahead.
This script fits the rule of `test_traffic_timing.real_time_rule` on the eight quarters before
the one being forecast and writes its prediction for every district area, so that the
prediction is in the repository, dated by its commit, before the outcome exists.

The rule, for an area's growth in transactions over the previous quarter less the average of
its state's areas:
    slope for the calendar quarter x (rural share less the state's average)
  + slope for traffic x (growth in car traffic less the average of the state's areas with a plaza)
Car traffic growth is cars per month in the quarter's first two months over cars per month in
the whole previous quarter, at the plazas that reported all five months. An area with no located
plaza gets the rural-season part only.

`backtest` repeats exactly this for every quarter from 2024 Q1 to the latest published one: fit
on the eight quarters before, predict, compare. `forecast` does it for the first quarter PhonePe
has not yet published. Transaction counts only.

Run from the analysis directory:
    ../.venv/bin/python forecast_next_quarter.py
"""

import numpy as np
import pandas as pd

from predictors import census_clusters, change, save_tests
from test_seasonal_leads import district_panel
from test_traffic_timing import monthly_cars, part_growth

FIT_QUARTERS = 8


def panel():
    """Census areas by quarter, with one more quarter than PhonePe has published, to hold the forecast."""
    d = district_panel()[["unit", "state", "year", "quarter", "t", "log_count", "rural"]]
    last = d.t.max()
    ahead = d[d.t.eq(last)].assign(t=last + 1, log_count=np.nan)
    ahead["year"], ahead["quarter"] = (last + 1) // 4, (last + 1) % 4 + 1
    d = pd.concat([d, ahead], ignore_index=True).sort_values(["unit", "t"], ignore_index=True)
    d["dy"] = change(d, "log_count", 1)
    d = d.merge(part_growth(monthly_cars(by="census area"), (1, 2)).rename(columns={"part": "cars"}), on=["unit", "t"], how="left")
    group = d.state + "|" + d.t.astype(str)
    d["rural_gap"] = d.rural - d.rural.groupby(group).transform("mean")
    d["cars_gap"] = (d.cars - d.cars.groupby(group).transform("mean")).fillna(0.0)  # no plaza: no news about traffic
    d["gap"] = d.dy - d.dy.groupby(group).transform("mean")
    for q in (1, 2, 3, 4):
        d[f"rural_q{q}"] = d.rural_gap * d.quarter.eq(q)
    return d, last


TERMS = ["rural_q1", "rural_q2", "rural_q3", "rural_q4", "cars_gap"]
SEASON = TERMS[:4]


def predict(d, t, terms=TERMS):
    """Fit on the eight quarters before t, predict t."""
    train = d[d.t.between(t - FIT_QUARTERS, t - 1)].dropna(subset=["gap"])
    slopes = np.linalg.lstsq(train[terms].to_numpy(float), train.gap.to_numpy(float), rcond=None)[0]
    test = d[d.t.eq(t)]
    return test.assign(predicted=test[terms].to_numpy(float) @ slopes), dict(zip(terms, slopes))


def score(e, draws=1999):
    """Share of the squared differences from the state average that the prediction removes, and the correlation, with intervals from resampling states."""
    by = e.assign(n=1.0, e0=e.gap**2, e1=(e.gap - e.predicted) ** 2, ap=e.gap * e.predicted, pp=e.predicted**2).groupby("state")[["n", "e0", "e1", "gap", "predicted", "ap", "pp"]].sum()
    picks = np.random.default_rng(0).integers(len(by), size=(draws, len(by)))
    n, e0, e1, a, p, ap, pp = (by[c].to_numpy()[picks].sum(axis=1) for c in by.columns)
    with np.errstate(invalid="ignore", divide="ignore"):
        corr = (ap - a * p / n) / np.sqrt((e0 - a**2 / n) * (pp - p**2 / n))
    share = 1 - e1 / e0
    return {"areas_x_quarters": len(e), "share_explained": 1 - by.e1.sum() / by.e0.sum(), "share_low": np.quantile(share, 0.025), "share_high": np.quantile(share, 0.975),
            "correlation": np.corrcoef(e.gap, e.predicted)[0, 1], "correlation_low": np.nanquantile(corr, 0.025), "correlation_high": np.nanquantile(corr, 0.975),
            "states_better_than_no_rule": int((by.e1 < by.e0).sum()), "states": len(by)}


def backtest(d, last, first=2024 * 4):
    rows, kept = [], {}
    for name, terms in (("rural season and two months of car traffic", TERMS), ("rural season only", SEASON)):
        parts = [predict(d, t, terms)[0].dropna(subset=["gap"]) for t in range(first, last + 1)]
        e = pd.concat(parts)
        kept[name] = e
        rows.append({"rule": name, "quarters": f"2024 Q1 to {last // 4} Q{last % 4 + 1}", "areas": "all", **score(e)})
        rows.append({"rule": name, "quarters": f"2024 Q1 to {last // 4} Q{last % 4 + 1}", "areas": "with a located toll plaza that quarter", **score(e[e.cars.notna()])})
        for t, part in e.groupby("t"):
            rows.append({"rule": name, "quarters": f"{t // 4} Q{t % 4 + 1}", "areas": "all", **{k: v for k, v in score(part, draws=1).items() if not k.endswith(("_low", "_high"))}})
    # Do the areas the rule puts on top really grow faster? Fifths of each quarter's predictions, pooled.
    e = kept["rural season and two months of car traffic"].copy()
    e["fifth"] = e.groupby("t").predicted.transform(lambda s: pd.qcut(s.rank(method="first"), 5, labels=False)) + 1
    fifths = e.groupby("fifth").agg(areas_x_quarters=("gap", "size"), predicted=("predicted", "mean"), actual=("gap", "mean"), actual_median=("gap", "median"),
                                    share_above_state_average=("gap", lambda s: (s > 0).mean())).reset_index()
    return pd.DataFrame(rows), fifths


def forecast(d, last):
    f, slopes = predict(d, last + 1)
    f = f.assign(basis=np.where(f.cars.notna(), "rural season and two months of car traffic", "rural season only"),
                 from_rural_season=f[SEASON].to_numpy(float) @ np.array([slopes[s] for s in SEASON]), from_car_traffic=f.cars_gap * slopes["cars_gap"])
    f["predicted_growth_against_state_pct"] = 100 * np.expm1(f.predicted)
    f["rank_in_state"] = f.groupby("state").predicted.rank(ascending=False, method="first").astype(int)
    f["areas_in_state"] = f.groupby("state").unit.transform("size")
    members = census_clusters()[1].rename("unit").reset_index().rename(columns={"index": "key"})
    members["district"] = members.key.str.split("|").str[1].str.replace(" district", "", regex=False).str.title()
    f["districts"] = f.unit.map(members.groupby("unit").district.agg("; ".join))
    cols = ["state", "districts", "unit", "year", "quarter", "rural", "cars", "from_rural_season", "from_car_traffic", "predicted", "predicted_growth_against_state_pct", "rank_in_state", "areas_in_state", "basis"]
    out = f[cols].rename(columns={"rural": "rural_share_2011", "cars": "car_traffic_growth_first_two_months", "predicted": "predicted_gap_log_points"})
    rule = pd.DataFrame([{"term": k, "slope": v, "fitted_on": f"{(last - FIT_QUARTERS + 1) // 4} Q{(last - FIT_QUARTERS + 1) % 4 + 1} to {last // 4} Q{last % 4 + 1}",
                          "forecast_quarter": f"{(last + 1) // 4} Q{(last + 1) % 4 + 1}"} for k, v in slopes.items()])
    return out.sort_values(["state", "rank_in_state"], ignore_index=True), rule


def main():
    d, last = panel()
    scores, fifths = backtest(d, last)
    table, rule = forecast(d, last)
    save_tests("forecast_next_quarter", backtest=scores, backtest_fifths=fifths, districts=table, rule=rule)
    pd.set_option("display.width", 250)
    print(scores.round(4).to_string(index=False))
    print(fifths.round(4).to_string(index=False))
    print(rule.round(4).to_string(index=False))
    print(table.basis.value_counts().to_string())
    print(table.predicted_growth_against_state_pct.describe().round(2).to_string())
    shown = ["state", "districts", "rural_share_2011", "car_traffic_growth_first_two_months", "predicted_growth_against_state_pct", "rank_in_state", "areas_in_state"]
    print(table.sort_values("predicted_gap_log_points")[shown].head(8).round(3).to_string(index=False))
    print(table.sort_values("predicted_gap_log_points")[shown].tail(8).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
