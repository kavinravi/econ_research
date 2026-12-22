"""Does toll traffic also tell whole states apart?

`test_fastag_tolls.py` compares districts of the same state. This asks the coarser question: in
a quarter (PhonePe) or a month (all UPI apps, NPCI) when a state's toll traffic grows more than
other states', do its transactions grow more too? Traffic growth is taken over the plazas that
reported in both periods, summed over the state, so every plaza counts, including those that
could not be placed in a district.

Run from the analysis directory:
    ../.venv/bin/python test_traffic_states.py
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, change, log_idea, pulse_panel, save_tests

GOODS = ["lcv_transactions", "bus_truck_transactions", "axle_3_transactions", "axle_4_6_transactions", "osv_transactions"]
MIN_PLAZAS = 5


def plazas(period):
    m = pd.read_csv(DATA / "fastag_tolls" / "plaza_month.csv")
    m["cars"], m["goods"] = m.car_jeep_transactions, m[GOODS].sum(axis=1)
    m["t"] = m.year * 4 + (m.month - 1) // 3 if period == "quarter" else m.year * 12 + m.month - 1
    q = m.groupby(["plaza_id", "state", "t"]).agg(cars=("cars", "sum"), goods=("goods", "sum"), months=("month", "nunique")).reset_index()
    return q[q.months.eq(3 if period == "quarter" else 1) & (q.cars > 0) & (q.goods > 0)]


def matched(q, k):
    """A state's growth in traffic over k periods at the plazas that reported in both."""
    before = q.assign(t=q.t + k).rename(columns={"cars": "cars0", "goods": "goods0"})[["plaza_id", "t", "cars0", "goods0"]]
    g = q.merge(before, on=["plaza_id", "t"]).groupby(["state", "t"]).agg(cars=("cars", "sum"), cars0=("cars0", "sum"), goods=("goods", "sum"), goods0=("goods0", "sum"), plazas=("plaza_id", "nunique")).reset_index()
    g["cars_growth"], g["goods_growth"] = np.log(g.cars / g.cars0), np.log(g.goods / g.goods0)
    return g[g.plazas >= MIN_PLAZAS][["state", "t", "cars_growth", "goods_growth"]]


def phonepe():
    d = pulse_panel("state")
    d["t"], d["season"] = d.year * 4 + d.quarter - 1, d.state + "|" + d.quarter.astype(str)
    return d.sort_values(["state", "t"], ignore_index=True), "quarter", 4


def all_apps():
    d = pd.read_csv(DATA / "npci_upi" / "all_upi_state_month.csv")
    d["t"], d["log_count"], d["season"] = d.year * 12 + d.month - 1, np.log(d.transaction_count), d.state + "|" + d.month.astype(str)
    d["unit"] = d.state
    return d.sort_values(["state", "t"], ignore_index=True), "month", 12


def estimates():
    rows = []
    for source, (d, period, year) in (("PhonePe, by quarter, 2022-2026", phonepe()), ("all UPI apps (NPCI), by month, April 2023-October 2026", all_apps())):
        q = plazas(period)
        for k, name, absorbs in ((1, f"{period} on {period}", (("across states", ("when",)), ("own seasonal pattern removed", ("when", "season")))),
                                 (year, "year on year", (("across states", ("when",)), ("own average growth removed", ("when", "state"))))):
            g = d.assign(dy=change(d, "log_count", k), when=d.t.astype(str)).merge(matched(q, k), on=["state", "t"]).dropna(subset=["dy"])
            for lens, absorb in absorbs:
                for first, other, model in (("cars_growth", None, "alone"), ("cars_growth", "goods_growth", "beside goods"), ("goods_growth", "cars_growth", "beside cars")):
                    w = Within(g, "dy", [first] + ([other] if other else []), absorb=absorb, cluster="state")
                    rows.append(w.row(wild=True, source=source, change=name, lens=lens, vehicles=first.split("_")[0], model=model))
    return pd.DataFrame(rows)


def main():
    e = estimates()
    save_tests("traffic_states", estimates=e)
    print(e[["source", "change", "lens", "vehicles", "model", "estimate", "ci_low", "ci_high", "p_wild", "n", "clusters"]].round(4).to_string(index=False))
    pick = lambda source, change, lens, vehicles, model: e[e.source.str.startswith(source) & e.change.eq(change) & e.lens.eq(lens) & e.vehicles.eq(vehicles) & e.model.eq(model)].iloc[0]
    main_row, yoy, apps = pick("PhonePe", "quarter on quarter", "across states", "cars", "alone"), pick("PhonePe", "year on year", "across states", "cars", "alone"), pick("all UPI", "month on month", "across states", "cars", "alone")
    goods, goods_season = pick("PhonePe", "quarter on quarter", "across states", "goods", "beside cars"), pick("PhonePe", "quarter on quarter", "own seasonal pattern removed", "goods", "beside cars")
    log_idea("traffic_states", "a state whose toll car traffic grows more than other states' sees more transactions", f"states with at least {MIN_PLAZAS} matched plazas", "2022-2026",
             "quarter-on-quarter change in log count on the state's change in log car and jeep FASTag transactions at matched plazas, quarter effects", main_row, "no signal",
             f"year on year {yoy.estimate:.2f} ({yoy.ci_low:.2f} to {yoy.ci_high:.2f}); all UPI apps by month {apps.estimate:.3f} ({apps.ci_low:.3f} to {apps.ci_high:.3f}); "
             f"the car link separates districts of a state, not states; goods traffic beside cars {goods.estimate:.2f} quarter on quarter (bootstrap p {goods.p_wild:.3f}), {goods_season.estimate:.2f} with the state's seasonal pattern removed (p {goods_season.p_wild:.3f}) and nothing year on year")


if __name__ == "__main__":
    main()
