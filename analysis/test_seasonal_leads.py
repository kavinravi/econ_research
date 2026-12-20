"""Do other series share the seasonal rhythm of payments, and do they add to the rural rule?

`test_rural_season.py` shows that rural districts' transactions stall every July to September.
Here the same quarter-on-quarter lens is put on three series that are still published:
newly registered two-wheelers and cars (Vahan), phones running a speed test (Ookla) and goods
arriving in a state (e-way bills).

Tables written:
  links        quarter-on-quarter change in log transactions on the same change in each series,
               first with each place's own seasonal pattern left in, then with it removed (a
               place-by-calendar-quarter effect). A link that vanishes when the pattern is removed
               is a shared seasonal rhythm; one that survives carries news about that year.
  rural_swing  growth of each series on rural share by calendar quarter, within a state: do
               vehicle purchases and phone activity stall in rural districts when payments do?
  later_years  rules fitted on earlier years and scored on 2024 to 2026, district against the
               rest of its state: rural share x calendar quarter, two-wheelers, phones, and all.
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, capped_change, census_clusters, change, holdout_tests, log_idea, save_tests
from test_eway_bills_checks import panel as goods_panel
from test_rural_season import panel as rural_panel
from test_vahan_districts import panel as vehicle_panel
from test_vahan_registrations import panel as state_vehicle_panel

PERIODS = (("2019 on", 2019), ("2022 on", 2022), ("2024 on", 2024))
SEASON = [f"rural_q{q}_so_far" for q in (1, 2, 3, 4)]


def phones():
    """Census area by quarter: phones running a mobile speed test, summed over the area's district polygons."""
    _, pulse = census_clusters()
    o = pd.read_csv(DATA / "ookla_speedtest" / "district_quarter.csv").query("network == 'mobile'")
    o = o.assign(unit=(o.state + "|" + o.district).map(pulse)).dropna(subset=["unit"]).drop_duplicates(["unit", "state", "polygon_name", "year", "quarter"])
    o = o.groupby(["unit", "year", "quarter"], as_index=False)[["devices", "tests"]].sum()
    return o.assign(log_phones=np.log(o.devices.where(o.tests >= 50)))[["unit", "year", "quarter", "log_phones"]]


def district_panel(cap=3.0):
    d = rural_panel(cap=cap)
    d = d.merge(vehicle_panel()[["unit", "t", "log_two_wheelers", "log_cars"]], on=["unit", "t"], how="left").merge(phones(), on=["unit", "year", "quarter"], how="left")
    return d.sort_values(["unit", "t"], ignore_index=True)


def links(d, xs, group, label):
    rows = []
    d = d.assign(place_season=d.unit.astype(str) + "|" + d.quarter.astype(str), st=d.state + "|" + d.t.astype(str))
    for x in xs:
        d["dx"] = change(d, x, 1)
        for period, first in PERIODS:
            f = d[d.year >= first].dropna(subset=["dy", "dx"])
            if f.year.nunique() < 2:
                continue
            for seasonal, absorb in (("left in", "unit"), ("removed", "place_season")):
                rows.append(Within(f, "dy", "dx", absorb=(absorb, group)).row(wild=True, series=x, compared=label, period=period, own_seasonal_pattern=seasonal))
    return pd.DataFrame(rows)


def rural_swing(d):
    rows = []
    for outcome in ("log_count", "log_two_wheelers", "log_cars", "log_phones"):
        growth = change(d, outcome, 1)
        for q in (1, 2, 3, 4):
            f = d.assign(growth=growth)[d.quarter.eq(q) & d.year.ge(2022)].dropna(subset=["growth", "rural"])
            rows.append(Within(f, "growth", "rural", absorb=("st",)).row(series=outcome, calendar_quarter=q, period="2022 on"))
    return pd.DataFrame(rows)


def later_years(d):
    complete = pd.concat([change(d, c, 1) for c in ("log_count", "log_two_wheelers", "log_phones")], axis=1).notna().all(axis=1)
    rules = (("rural share x calendar quarter", SEASON), ("two-wheelers", ["log_two_wheelers"]), ("phones running a speed test", ["log_phones"]),
             ("two-wheelers and phones", ["log_two_wheelers", "log_phones"]), ("all three", SEASON + ["log_two_wheelers", "log_phones"]))
    out = [holdout_tests(d, xs, k=1, group="state_t", cap=cap, years=(2024, 2025, 2026), window=window, rows=complete, rule=name).assign(outcome_capped_at=cap)
           for name, xs in rules for window in (None, 2) for cap in (None, 3.0)]
    return pd.concat(out)


def main():
    d = district_panel()
    s, g = state_vehicle_panel(), goods_panel()
    s["dy"], g["dy"] = change(s, "log_count", 1), change(g, "log_count", 1)
    link = pd.concat([links(d, ["log_two_wheelers", "log_cars", "log_phones"], "st", "districts of the same state"),
                      links(s, ["log_two_wheelers", "log_cars"], "t", "states"), links(g, ["log_arriving"], "t", "states")])
    swing, later = rural_swing(d), later_years(d)
    save_tests("seasonal_leads", links=link, rural_swing=swing, later_years=later)
    pick = lambda rule, window, cap: later[later.year.eq("pooled") & later.rule.eq(rule) & later.fitted_on.str.contains(window) & (later.outcome_capped_at.isna() if cap is None else later.outcome_capped_at.eq(cap))].iloc[0]
    best, rural = pick("all three", "2 years", None), pick("rural share x calendar quarter", "2 years", None)
    row = link[link.series.eq("log_two_wheelers") & link.compared.str.startswith("districts") & link.period.eq("2022 on") & link.own_seasonal_pattern.eq("left in")].iloc[0]
    log_idea("seasonal_leads", "Two-wheeler sales and phone activity share the seasonal rhythm of payments", f"{d.unit.nunique()} district areas x quarter", "2022 Q1 to 2026 Q2",
             "quarter-on-quarter change in log count on the same change in log two-wheeler registrations, area and state-quarter effects", row, verdict="promising as a seasonal rule",
             note=f"vanishes once each district's own seasonal pattern is removed; 2024-26 from the two years before, with rural share x quarter and phones: share explained {best.r2_oos:.3f} ({best.r2_low:.3f} to {best.r2_high:.3f}), "
                  f"correlation {best.corr_oos:.2f} ({best.corr_low:.2f} to {best.corr_high:.2f}); rural share x quarter alone {rural.r2_oos:.3f}", holdout_r2=best.r2_oos)
    pd.set_option("display.width", 280); pd.set_option("display.max_columns", 40)
    print(link[["compared", "series", "period", "own_seasonal_pattern", "estimate", "ci_low", "ci_high", "p", "p_wild", "partial_r2", "n", "clusters"]].round(4).to_string(index=False))
    print(swing[["series", "calendar_quarter", "estimate", "ci_low", "ci_high", "p", "n"]].round(3).to_string(index=False))
    print(later[later.year.eq("pooled")][["rule", "fitted_on", "outcome_capped_at", "n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high", "states_improved", "states"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
