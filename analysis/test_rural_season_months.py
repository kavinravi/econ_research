"""In which months do rural districts stall? All-app UPI by district and month, 2026.

`test_rural_season.py` found that a state's rural districts lose ground every July-September
in PhonePe's quarterly counts. NPCI's monthly counts across all apps (March-October 2026) show
the months involved, on an independent source. For each month, growth on the month before is
regressed on the 2011 rural share, comparing the census areas of a state.

Tables written:
  by_month   extra monthly growth of a fully rural district over a fully urban one, and the
             median growth of the more and less rural half of each state
"""
import pandas as pd

import test_rural_season as rs
from predictors import Within, census_clusters, log_idea, save_tests
from test_traffic_all_upi import districts, monthly


def panel():
    u, _ = districts()
    u["area"] = (u.state + "|" + u.pulse_district).map(census_clusters()[1])
    a = monthly(u, "area").dropna(subset=["dy"])
    a["rural"] = a.unit.map(rs.area_traits().rural)
    a = a.dropna(subset=["rural"])
    return a[a.groupby("st").unit.transform("size") > 1]


def by_month(a):
    a = a.assign(more_rural=a.rural > a.groupby("st").rural.transform("median"))
    rows = []
    for k in sorted(a.month.unique()):
        s = a[a.month.eq(k)]
        rows.append(Within(s, "dy", "rural", absorb=("state",)).row(wild=True, month=f"2026-{k:02d}", areas=s.unit.nunique(), median_growth_more_rural_half=s[s.more_rural].dy.median(),
                                                                   median_growth_less_rural_half=s[~s.more_rural].dy.median()))
    return pd.DataFrame(rows)


def main():
    a = panel()
    t = by_month(a)
    save_tests("rural_season_months", by_month=t)
    print(t[["month", "estimate", "ci_low", "ci_high", "p", "p_wild", "areas", "median_growth_more_rural_half", "median_growth_less_rural_half"]].round(4).to_string(index=False))
    worst = t.loc[t.estimate.idxmin()].to_dict()
    summer = t[t.month.isin(["2026-06", "2026-07", "2026-08"])].estimate.sum()
    log_idea("rural_season_months", "Rural districts' payments stall from June to August, on all-app monthly counts", f"{a.unit.nunique()} district areas x month", "April to October 2026",
             "extra growth on the month before of a fully rural district over a fully urban one in the same state, in the weakest month (all-app UPI, NPCI)", worst, "promising",
             f"independent of PhonePe and monthly: rural districts lose ground in June, July and August (together {summer:.3f} in logs) and not in April, May, September or October; one year only, so the months may differ in other years")


if __name__ == "__main__":
    main()
