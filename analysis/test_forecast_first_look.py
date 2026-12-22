"""A first look at the forecast on record: do the districts it ranks high for October-December 2026 lead in October?

`forecast_next_quarter.py` ranks every census area within its state for 2026 Q4, from the rural
season and car traffic in October and November. PhonePe's figures for the quarter are not due
until about March 2027. NPCI's counts of UPI transactions across all apps, by district and month,
run to October 2026 (`data/npci_upi`), so one of the quarter's three months can already be read,
in a different source. The rule used no payment figure from the quarter. The October counts were
already in the repository when the forecast was committed, so this is a first look and not a
blind test.

Fixed before the first run:
  outcome     all-app UPI transactions in October over the monthly average of July-September, by
              census area, less the state's average; areas with a million transactions a month
  estimate    correlation with the forecast across areas, with states resampled for the
              interval, and how often the areas in each fifth of the forecast beat their state
  yardstick   the same reading one quarter earlier, where the answer is known: the rule's forecast
              for 2026 Q3 (fitted on the eight quarters before it) against July alone and against
              the whole quarter in NPCI's counts, and against PhonePe's own figures for the quarter
Transaction counts only.

Added after the first run, to see which part of the forecast October does not bear out: the
forecast's two parts (rural season, car traffic) each against the same outcome, for both quarters.

Tables written:
  readings    one row for each forecast and outcome: correlation, share explained, intervals
  fifths      for each, the share of areas beating their state by fifth of the forecast
  areas       every census area: both forecasts and the outcomes

Run from the analysis directory:
    ../.venv/bin/python test_forecast_first_look.py
"""
import numpy as np
import pandas as pd

from forecast_next_quarter import panel, predict, score
from predictors import census_clusters, log_idea, save_tests
from test_traffic_all_upi import MIN_COUNT, districts

Q3, Q4 = 2026 * 4 + 2, 2026 * 4 + 3


def npci_by_area():
    """All-app UPI transactions by census area and month, for areas whose districts report every month."""
    u, _ = districts()
    u["unit"] = (u.state + "|" + u.pulse_district).map(census_clusters()[1])
    u = u.dropna(subset=["unit", "transaction_count"])
    a = u.groupby(["state", "unit", "month"], as_index=False).transaction_count.sum()
    w = a.pivot(index=["state", "unit"], columns="month", values="transaction_count").dropna()
    w = w[w.min(axis=1) >= MIN_COUNT]
    out = pd.DataFrame({"july_over_q2": np.log(w[7] / w[[4, 5, 6]].mean(axis=1)), "q3_over_q2": np.log(w[[7, 8, 9]].mean(axis=1) / w[[4, 5, 6]].mean(axis=1)),
                        "october_over_q3": np.log(w[10] / w[[7, 8, 9]].mean(axis=1))}).reset_index()
    for column in ("july_over_q2", "q3_over_q2", "october_over_q3"):
        out[column] -= out.groupby("state")[column].transform("mean")
    return out


def reading(e, x, y, **labels):
    s = e[["state", "unit", x, y]].dropna().rename(columns={x: "predicted", y: "gap"})
    s = s[s.groupby("state").unit.transform("size") > 1]
    row = {**labels, "areas": len(s), **{k: v for k, v in score(s).items() if k != "areas_x_quarters"}}
    s = s.assign(fifth=pd.qcut(s.predicted.rank(method="first"), 5, labels=False) + 1)
    fifths = s.groupby("fifth").agg(areas=("gap", "size"), mean_forecast=("predicted", "mean"), mean_outcome=("gap", "mean"), share_above_state_average=("gap", lambda v: (v > 0).mean())).reset_index().assign(**labels)
    return row, fifths


def main():
    d, last = panel()
    assert last == Q3, "the forecast on record is for the quarter after PhonePe's last"
    f3 = predict(d, Q3)[0][["state", "unit", "predicted", "gap", "cars"]].rename(columns={"predicted": "forecast_q3", "gap": "phonepe_q3", "cars": "cars_q3"})
    f4 = predict(d, Q4)[0][["unit", "predicted", "cars"]].rename(columns={"predicted": "forecast_q4", "cars": "cars_q4"})
    on_record = pd.read_csv("results/predictors/forecast_next_quarter_districts.csv").set_index("unit").predicted_gap_log_points
    assert np.allclose(f4.set_index("unit").forecast_q4.reindex(on_record.index), on_record, atol=1e-9), "the forecast rebuilt here differs from the one on record"
    e = f3.merge(f4, on="unit").merge(npci_by_area().drop(columns="state"), on="unit", how="left")
    parts = pd.read_csv("results/predictors/forecast_next_quarter_districts.csv")[["unit", "from_rural_season", "from_car_traffic"]].rename(columns={"from_rural_season": "season_q4", "from_car_traffic": "traffic_q4"})
    e = e.merge(parts, on="unit", how="left")
    slopes3 = predict(d, Q3)[1]
    now = d[d.t.eq(Q3)].set_index("unit")
    e["season_q3"] = e.unit.map(sum(now[k] * v for k, v in slopes3.items() if k.startswith("rural")))
    e["traffic_q3"] = e.unit.map(now.cars_gap * slopes3["cars_gap"])
    plan = [("forecast_q4", "october_over_q3", "2026 Q4 forecast", "all-app UPI, October over July-September", "all"),
            ("forecast_q3", "july_over_q2", "2026 Q3 forecast", "all-app UPI, July over April-June", "all"),
            ("forecast_q3", "q3_over_q2", "2026 Q3 forecast", "all-app UPI, July-September over April-June", "all"),
            ("forecast_q3", "phonepe_q3", "2026 Q3 forecast", "PhonePe, July-September over April-June", "all"),
            ("forecast_q3", "phonepe_q3", "2026 Q3 forecast", "PhonePe, July-September over April-June", "with all-app counts"),
            ("july_over_q2", "phonepe_q3", "all-app UPI, July over April-June", "PhonePe, July-September over April-June", "with all-app counts")]
    rows, fifths = [], []
    for forecast, outcome, what, against, areas in plan:
        part = e if areas == "all" else e.dropna(subset=["october_over_q3"])
        row, fifth = reading(part, forecast, outcome, forecast=what, outcome=against, areas_used=areas)
        rows.append(row)
        fifths.append(fifth)
    for label, part in (("with a traffic reading", e[e.cars_q4.notna()]), ("rural season only", e[e.cars_q4.isna()])):
        rows.append(reading(part, "forecast_q4", "october_over_q3", forecast="2026 Q4 forecast", outcome="all-app UPI, October over July-September", areas_used=label)[0])
    for part, name in (("season", "rural-season part"), ("traffic", "car-traffic part")):
        for quarter, outcome, against in (("q4", "october_over_q3", "all-app UPI, October over July-September"), ("q3", "july_over_q2", "all-app UPI, July over April-June"),
                                          ("q3", "phonepe_q3", "PhonePe, July-September over April-June")):
            chosen = e if part == "season" else e[e[f"cars_{quarter}"].notna()]
            rows.append(reading(chosen, f"{part}_{quarter}", outcome, forecast=f"2026 {quarter.upper()} forecast, {name}", outcome=against, areas_used="all" if part == "season" else "with a traffic reading")[0])
    readings, fifths = pd.DataFrame(rows), pd.concat(fifths, ignore_index=True)
    save_tests("forecast_first_look", readings=readings, fifths=fifths, areas=e)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 50)
    print(readings[["forecast", "outcome", "areas_used", "areas", "correlation", "correlation_low", "correlation_high", "share_explained", "share_low", "share_high", "states_better_than_no_rule", "states"]].round(3).to_string(index=False))
    print(fifths[["forecast", "outcome", "areas_used", "fifth", "areas", "mean_forecast", "mean_outcome", "share_above_state_average"]].round(3).to_string(index=False))
    first, known = readings.iloc[0], readings.iloc[1]

    def pick(forecast, outcome="all-app UPI, October over July-September"):
        return readings[readings.forecast.eq(forecast) & readings.outcome.eq(outcome)].iloc[0]

    top, bottom = fifths.iloc[4], fifths.iloc[0]
    verdict = "promising" if first.correlation_low > 0 else "no signal"  # stricter than first written: an interval that includes zero is not called weak
    log_idea("forecast_first_look", "The districts the forecast on record ranks high for October-December 2026 lead their states in October",
             f"{int(first.areas)} census areas with all-app UPI counts", "October 2026 against July-September 2026",
             "correlation across areas, within state, between the forecast for 2026 Q4 and growth in all-app UPI transactions in October (interval from resampling states)",
             {"estimate": first.correlation, "ci_low": first.correlation_low, "ci_high": first.correlation_high, "n": int(first.areas), "clusters": int(first.states)}, verdict,
             f"{top.share_above_state_average:.0%} of the top fifth of the forecast beat their state in October, {bottom.share_above_state_average:.0%} of the bottom fifth; share of the differences explained "
             f"{first.share_explained:.3f} ({first.share_low:.3f} to {first.share_high:.3f}); the same reading a quarter earlier, July against the 2026 Q3 forecast: correlation {known.correlation:.2f} "
             f"({known.correlation_low:.2f} to {known.correlation_high:.2f}), and that forecast against PhonePe's own quarter {readings.iloc[3].correlation:.2f}; by part, October against the rural-season "
             f"part {pick('2026 Q4 forecast, rural-season part').correlation:.2f} and against the car-traffic part {pick('2026 Q4 forecast, car-traffic part').correlation:.2f} "
             f"(July a quarter earlier: {pick('2026 Q3 forecast, rural-season part', 'all-app UPI, July over April-June').correlation:.2f} and "
             f"{pick('2026 Q3 forecast, car-traffic part', 'all-app UPI, July over April-June').correlation:.2f}); one month of three, a different source, "
             "and the October counts were in the repository when the forecast was committed")


if __name__ == "__main__":
    main()
