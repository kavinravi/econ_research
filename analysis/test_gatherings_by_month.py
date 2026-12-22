"""Do yearly gatherings show in the host district's payments in the month they are held?

`test_crowd_footprint.py` could only use gatherings that skip years (Kumbh, Medaram), because a
fair held in the same quarter every year cannot be told from the district's season in quarterly
data. NPCI's counts of UPI transactions across all apps are monthly (March to October 2026,
`data/npci_upi`), and a gathering of a few days or weeks is sharp at that grain: the host should
stand above the rest of its state in the months of the gathering and fall back after.

The gatherings are the 34 rows of `data/mass_gatherings/gatherings_2026_by_month.csv`, compiled
from news and government pages without sight of any payment data and graded there: tier 1 is a
stated attendance of a million or more, or more than the host district's population.

Fixed before the first run:
  exposure    the share of a month's days that fall inside the gathering (a season with no
              closing date in the window runs to 31 October); a district with two gatherings
              takes their sum, capped at one
  estimate    log transactions on exposure, with each district's own average and each state's
              month removed; so the coefficient is the lift during a full month of gathering
  primary     the tier 1 gatherings; all 34 alongside
  inference   other districts of the same state stand in for each host, 2,000 times, keeping the
              calendar; the p-value is the share of draws at least as far from zero
One year of months cannot separate a gathering from anything else the host does in the same
month every year. Transaction counts only.

Added after the first run, as checks on it and not as new tests:
  timing      for gatherings of at most 16 days, the month before and the month after beside the
              months of the gathering
  leave_out   the estimate with each host left out in turn
  traffic     car and goods crossings at the host's toll plazas in the gathering's main month,
              against the months either side and the rest of the state

Tables written:
  estimates   the lift for tier 1, all, tier 2 and short gatherings, with stand-in ranges
  bumps       each gathering: the host in its main month against the months either side
  timing, leave_out, traffic   the three checks
  tally       in how many host-months the host stands above the months either side, with a sign test
              (two gatherings in the same district and main month count once)
  hosts       the list as used, with the district label each host was matched to
  paths       each host month by month, against the rest of its state and its own eight-month average

Run from the analysis directory:
    ../.venv/bin/python test_gatherings_by_month.py
"""

import calendar

import numpy as np
import pandas as pd
from scipy.stats import binomtest

from predictors import DATA, Within, log_idea, save_tests
from test_traffic_all_upi import districts, monthly, monthly_traffic

MONTHS = range(3, 11)  # March to October 2026
# host districts as the list names them -> Pulse label, where lower case plus " district" does not give it
NAMES = {("maharashtra", "Mumbai City"): "mumbai district", ("ladakh", "Leh"): "leh ladakh district"}
DRAWS = 2000


def gatherings(panel_units):
    g = pd.read_csv(DATA / "mass_gatherings" / "gatherings_2026_by_month.csv")
    g["state_key"] = g.state.str.lower()
    g["unit"] = [s + "|" + NAMES.get((s, d), d.lower() + " district") for s, d in zip(g.state_key, g.host_district)]
    g["in_panel"] = g.unit.isin(panel_units)
    g["start"], g["end"] = pd.to_datetime(g.start_date), pd.to_datetime(g.end_date).fillna(pd.Timestamp("2026-10-31"))
    g["days"] = (g.end - g.start).dt.days + 1
    return g


def exposure(g):
    """Share of each month's days inside a gathering, by host district and month."""
    rows = []
    for r in g.itertuples():
        for month in MONTHS:
            first, last = pd.Timestamp(2026, month, 1), pd.Timestamp(2026, month, calendar.monthrange(2026, month)[1])
            days = (min(r.end, last) - max(r.start, first)).days + 1
            if days > 0:
                rows.append({"unit": r.unit, "m": 2026 * 12 + month - 1, "exposure": days / last.day})
    e = pd.DataFrame(rows).groupby(["unit", "m"], as_index=False).exposure.sum()
    return e.assign(exposure=e.exposure.clip(upper=1.0))


def panel():
    """All-app UPI by district label and month, and the district polygon each label lies in."""
    u, _ = districts()
    u["label"] = u.state + "|" + u.pulse_district
    polygons = u.dropna(subset=["polygon_name"]).drop_duplicates("label").set_index("label")
    return monthly(u, "label"), (polygons.state + "|" + polygons.polygon_name).to_dict()


def lift(a, e, hosts, others=()):
    """Coefficient on exposure, hosts against the districts of their states that host nothing on the list."""
    s = a[~a.unit.isin(set(others) - set(hosts))].merge(e[e.unit.isin(hosts)], on=["unit", "m"], how="left")
    s["exposure"] = s.exposure.fillna(0.0)
    s = s[s.state.isin(s[s.unit.isin(hosts)].state.unique())]
    return Within(s, "log_upi", "exposure", absorb=("unit", "st"), cluster="state"), s


def stand_ins(a, e, hosts, others, rng):
    """The same estimate with a district of the same state that hosts nothing standing in for each host."""
    free = a[~a.unit.isin(others)].drop_duplicates("unit").groupby("state").unit.apply(list)
    state = a.drop_duplicates("unit").set_index("unit").state
    out = []
    for _ in range(DRAWS):
        swap, taken = {}, set()
        for host in hosts:
            pool = [x for x in free.get(state[host], []) if x not in taken]
            if not pool:
                continue
            swap[host] = pool[rng.integers(len(pool))]
            taken.add(swap[host])
        fake = e[e.unit.isin(swap)].assign(unit=lambda d: d.unit.map(swap))
        s = a[~a.unit.isin(others)].merge(fake, on=["unit", "m"], how="left")
        s["exposure"] = s.exposure.fillna(0.0)
        s = s[s.state.isin(state[list(swap)].unique())]
        out.append(Within(s, "log_upi", "exposure", absorb=("unit", "st"), cluster="state").beta)
    return np.array(out)


def host_months(g):
    """One row for each host district and main month: two gatherings in the same district and month are one observation."""
    return g[g.in_panel].groupby(["unit", "main_month"], as_index=False, sort=False).agg(
        event=("event", " and ".join), state=("state", "first"), state_key=("state_key", "first"), host_district=("host_district", "first"), tier=("tier", "min"), days=("days", "max"),
        attendance=("attendance", lambda x: x.sum(min_count=1)))


def bumps(a, g):
    """Each gathering's main month against the two months either side, host less the average of its state's other districts."""
    wide = a.pivot(index="unit", columns="m", values="log_upi")
    state = a.drop_duplicates("unit").set_index("unit").state
    hosts = set(g.unit)
    rows = []
    for r in host_months(g).itertuples():
        m = 2026 * 12 + r.main_month - 1
        if m - 1 not in wide or m + 1 not in wide:
            continue
        bump = wide[m] - (wide[m - 1] + wide[m + 1]) / 2
        same = bump[(state == state[r.unit]) & ~bump.index.isin(hosts)].dropna()
        if same.empty:
            continue
        value = bump[r.unit] - same.mean()
        rows.append({"event": r.event, "state": r.state, "host_district": r.host_district, "tier": r.tier, "main_month": r.main_month, "days": r.days, "attendance": r.attendance,
                     "into": (wide[m] - wide[m - 1])[r.unit] - (wide[m] - wide[m - 1])[same.index].mean(), "out_of": (wide[m + 1] - wide[m])[r.unit] - (wide[m + 1] - wide[m])[same.index].mean(),
                     "bump": value, "other_districts": len(same), "share_of_others_below": float((same - same.mean() < value).mean()) if len(same) else np.nan})
    return pd.DataFrame(rows)


def timing(a, g, every):
    """Gatherings of at most 16 days: the months of the gathering beside the month before and the month after."""
    short = g[g.in_panel & g.days.le(16)]
    e, hosts = exposure(short), list(short.unit.unique())
    s = a[~a.unit.isin(set(every) - set(hosts))]
    s = s[s.state.isin(s[s.unit.isin(hosts)].state.unique())]
    for name, shift in (("exposure", 0), ("month_before", -1), ("month_after", 1)):
        s = s.merge(e.assign(m=e.m + shift).rename(columns={"exposure": name}), on=["unit", "m"], how="left")
        s[name] = s[name].fillna(0.0)
    terms = ["exposure", "month_before", "month_after"]
    labels = {"exposure": "months of the gathering", "month_before": "the month before", "month_after": "the month after"}
    return pd.DataFrame([Within(s, "log_upi", [t] + [x for x in terms if x != t], absorb=("unit", "st"), cluster="state").row(month=labels[t], hosts=len(hosts)) for t in terms])


def leave_out(a, g, every):
    """The lift with each host district left out in turn."""
    rows = []
    for name, chosen in (("tier 1 gatherings", g[g.in_panel & g.tier.eq(1)]), ("all gatherings on the list", g[g.in_panel])):
        hosts = list(chosen.unit.unique())
        for host in hosts:
            rest = [x for x in hosts if x != host]
            fit, _ = lift(a[a.unit != host], exposure(chosen[chosen.unit != host]), rest, others=every)
            rows.append({"gatherings": name, "left_out": host, "estimate": fit.beta})
    return pd.DataFrame(rows)


def traffic(g, polygon_of):
    """Car and goods crossings at the host's plazas: growth into the main month less growth out of it, halved, against the state's other districts."""
    t = monthly_traffic()
    t["state"] = t.unit.str.split("|").str[0]
    host_polygons = {polygon_of[x] for x in g[g.in_panel].unit if x in polygon_of}
    rows = []
    for r in host_months(g).itertuples():
        unit, m = polygon_of.get(r.unit), 2026 * 12 + r.main_month - 1
        row = {"event": r.event, "state": r.state, "host_district": r.host_district, "tier": r.tier, "main_month": r.main_month, "days": r.days}
        into, out = (t[t.m == month] for month in (m, m + 1))
        if unit is None or not (into.unit.eq(unit).any() and out.unit.eq(unit).any()):
            continue
        for column in ("d_cars", "d_goods"):
            mine = [x[x.unit == unit][column].iloc[0] for x in (into, out)]
            rest = [x[(x.state == r.state_key) & ~x.unit.isin(host_polygons)][column].mean() for x in (into, out)]
            row[column.replace("d_", "") + "_bump"] = ((mine[0] - rest[0]) - (mine[1] - rest[1])) / 2
        rows.append(row)
    return pd.DataFrame(rows)


def paths(a, g, e):
    """Each host month by month: log transactions less the average of its state's other districts, about the host's own average over the eight months."""
    hosts = set(g[g.in_panel].unit)
    rest = a[~a.unit.isin(hosts)].groupby(["state", "m"]).log_upi.mean().rename("rest")
    h = a[a.unit.isin(hosts)].join(rest, on=["state", "m"])
    h["against_state"] = h.log_upi - h.rest
    h["against_own_average"] = h.against_state - h.groupby("unit").against_state.transform("mean")
    h = h.merge(e, on=["unit", "m"], how="left").fillna({"exposure": 0.0})
    return h[["unit", "state", "m", "month", "against_own_average", "exposure"]].sort_values(["unit", "m"])


def tally(each, roads):
    """Hosts above the months either side: counts, a sign test, and where each host ranks among its state's other districts."""
    groups = {"all gatherings on the list": each, "tier 1 gatherings": each[each.tier.eq(1)], "gatherings of at most 16 days": each[each.days.le(16)],
              "gatherings of more than 16 days": each[each.days.gt(16)]}
    rows = [{"gatherings": name, "measure": "all-app UPI transactions", "host_months": len(x), "above": int((x.bump > 0).sum()), "p_sign": binomtest(int((x.bump > 0).sum()), len(x)).pvalue, "median_bump": x.bump.median(),
             "mean_bump": x.bump.mean(), "mean_share_of_others_below": x.share_of_others_below.mean()} for name, x in groups.items()]
    for column, measure in (("cars_bump", "car crossings at the host's toll plazas"), ("goods_bump", "goods crossings at the host's toll plazas")):
        rows.append({"gatherings": "hosts with a toll plaza", "measure": measure, "host_months": len(roads), "above": int((roads[column] > 0).sum()), "p_sign": binomtest(int((roads[column] > 0).sum()), len(roads)).pvalue,
                     "median_bump": roads[column].median(), "mean_bump": roads[column].mean(), "correlation_with_payments_bump": roads[column].corr(roads.bump, method="spearman")})
    return pd.DataFrame(rows)


def main():
    a, polygon_of = panel()
    g = gatherings(set(a.unit))
    alone = a.groupby("state").unit.nunique()
    g["in_panel"] &= g.state_key.map(alone).fillna(0).gt(1)  # a state with one district in the panel has nothing to compare its host with
    e, rng = exposure(g[g.in_panel]), np.random.default_rng(0)
    every = list(g[g.in_panel].unit.unique())
    sets = {"tier 1 gatherings": list(g[g.in_panel & g.tier.eq(1)].unit.unique()), "all gatherings on the list": every,
            "tier 2 gatherings": [x for x in every if x not in set(g[g.tier.eq(1)].unit)],
            "gatherings of at most 16 days": list(g[g.in_panel & g.days.le(16)].unit.unique())}
    rows = []
    for name, hosts in sets.items():
        rows_e = e if name != "gatherings of at most 16 days" else exposure(g[g.in_panel & g.days.le(16)])
        if name == "tier 1 gatherings":
            rows_e = exposure(g[g.in_panel & g.tier.eq(1)])
        if name == "tier 2 gatherings":
            rows_e = exposure(g[g.in_panel & g.unit.isin(hosts)])
        fit, s = lift(a, rows_e, hosts, others=every)
        fake = stand_ins(a, rows_e, hosts, every, rng)
        rows.append({**fit.row(gatherings=name), "hosts": len(hosts), "host_months_with_a_gathering": int((s.exposure > 0).sum()), "stand_in_low": np.quantile(fake, 0.025), "stand_in_high": np.quantile(fake, 0.975),
                     "p_stand_in": float((np.abs(fake) >= abs(fit.beta) - 1e-12).mean())})
    estimates, each = pd.DataFrame(rows), bumps(a, g)
    when, without, roads = timing(a, g, every), leave_out(a, g, every), traffic(g, polygon_of)
    roads = roads.merge(each[["event", "host_district", "bump"]], on=["event", "host_district"], how="left")
    listed = g[["event", "state", "host_district", "unit", "tier", "start_date", "end_date", "days", "main_month", "attendance", "in_panel"]]
    counts = tally(each, roads)
    save_tests("gatherings_by_month", estimates=estimates, bumps=each, timing=when, leave_out=without, traffic=roads, tally=counts, hosts=listed, paths=paths(a, g, e))
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 48)
    print(listed[~listed.in_panel][["event", "unit"]].to_string(index=False))
    print(estimates[["gatherings", "estimate", "ci_low", "ci_high", "p", "stand_in_low", "stand_in_high", "p_stand_in", "hosts", "host_months_with_a_gathering", "n", "clusters"]].round(4).to_string(index=False))
    print(each.sort_values("bump", ascending=False)[["event", "tier", "main_month", "days", "into", "out_of", "bump", "share_of_others_below"]].round(3).to_string(index=False))
    print(when[["month", "estimate", "ci_low", "ci_high", "p", "n", "clusters"]].round(4).to_string(index=False))
    print(without.groupby("gatherings").estimate.agg(["min", "max", "count"]).round(4))
    print(counts.round(4).to_string(index=False))
    main_row = estimates.set_index("gatherings").loc["tier 1 gatherings"]
    every_row = estimates.set_index("gatherings").loc["all gatherings on the list"]
    short = each[each.days.le(16)]
    log_idea("gatherings_by_month", "a yearly gathering lifts the host district's all-app UPI transactions in the months it is held",
             f"{int(main_row.hosts)} host districts of tier 1 gatherings ({int(every_row.hosts)} of all listed), against the other districts of their states", "April-October 2026, by month",
             "log all-app UPI transactions on the share of the month inside a tier 1 gathering, district and state-by-month effects; other districts of the state standing in for the hosts",
             {**main_row.to_dict(), "p": main_row.p_stand_in}, "promising" if main_row.p_stand_in < 0.05 and main_row.estimate > 0 else "weak" if main_row.p_stand_in < 0.10 and main_row.estimate > 0 else "no signal",
             f"all {int(every_row.hosts)} hosts {every_row.estimate:.3f} (stand-in p {every_row.p_stand_in:.3f}); in {int((each.bump > 0).sum())} of {len(each)} host-months the host stands above the two months either side "
             f"(median {each.bump.median():.3f}), {int((short.bump > 0).sum())} of {len(short)} for gatherings of at most 16 days; with each host left out in turn the tier 1 estimate stays between "
             f"{without[without.gatherings.eq('tier 1 gatherings')].estimate.min():.3f} and {without[without.gatherings.eq('tier 1 gatherings')].estimate.max():.3f}; car crossings at the host's plazas rose in "
             f"{int((roads.cars_bump > 0).sum())} of {len(roads)} main months (median {roads.cars_bump.median():.3f}) and goods crossings in {int((roads.goods_bump > 0).sum())} (median {roads.goods_bump.median():.3f}); "
             f"for short gatherings the month before ({when.set_index('month').estimate['the month before']:.3f}) and the month after ({when.set_index('month').estimate['the month after']:.3f}) are raised too, "
             f"beside {when.set_index('month').estimate['months of the gathering']:.3f} in the gathering's months, so part of the lift is the host's season; "
             "one year of months, so a gathering cannot be told from whatever else the host does that month every year")


if __name__ == "__main__":
    main()
