"""Do counted pilgrims move the host district's payments?

Two shrine boards count every pilgrim and publish the count for every month of 2018-2026:
Tirumala (Tirupati district, Andhra Pradesh; about 2 million a month) and Mata Vaishno Devi (Reasi
district, Jammu and Kashmir; about 0.8 million a month). `data/shrine_visitors` holds both, compiled
without opening any payment figure. If payments follow people, a quarter in which a shrine counts
more pilgrims than usual should be a quarter in which its district gains on the rest of its state.

1. Quarters (PhonePe). The host district's log transactions less the mean of its state's districts,
   against the log of pilgrims counted in the quarter, three ways: change on the same quarter a
   year before, change on the quarter before, and that change with each site's own calendar-quarter
   pattern removed. Both sites together, each keeping its own average. Two periods: every year, and
   2023 onward, when neither end of a change falls in the pandemic closures (the same cut the
   earlier counted-pilgrims test used).
2. Months (all UPI apps, NPCI, March-October 2026). The same on the month before. Fourteen
   district-months, so it can only agree or disagree with part 1.
3. Seasons. Seven more sites with a good or fair count but only a figure per year or season
   (Kedarnath, Badrinath, Amarnath, Sabarimala, the Taj Mahal, Mysuru Zoo, Kashi Vishwanath): the
   change in the count on the season before against the change in the host's transactions over the
   season's quarters, less the same for the whole state. This repeats the earlier test in
   test_visitors.py with more sites and one more year.

With two or seven hosts, ordinary standard errors mean little. The yardstick is what happens when
other districts of the same state stand in for the host (parts 1 and 2: every pairing of one
stand-in per site) or when the counts are shuffled across years within a site (part 3). A
Newey-West interval is reported beside part 1 for reference.

The sites, host districts, periods and the 2023 cut were fixed before any payment figure was read.
Gangotri, Yamunotri and Hemkund Sahib are left out because their two official series disagree by
a quarter or more (see data/shrine_visitors/README.md); Statue of Unity because its yearly figures
name no source.

    .venv/bin/python analysis/test_shrine_visitors.py
"""
import itertools

import numpy as np
import pandas as pd

import test_traffic_all_upi as all_upi
import test_visitors as visitors
from predictors import DATA, log_idea, save_tests

MONTHLY = {"Tirumala (TTD)": "Tirumala", "Mata Vaishno Devi": "Vaishno Devi"}
SEASONAL = ["Kedarnath", "Badrinath", "Amarnath Yatra", "Sabarimala", "Taj Mahal", "Mysuru Zoo", "Kashi Vishwanath Dham"]
CLEAN = 2023  # first year in which neither end of a year-on-year change falls in the pandemic closures
LENSES = ["year on year", "quarter on quarter", "quarter on quarter, own seasonal pattern removed"]


def hosts():
    s = pd.read_csv(DATA / "shrine_visitors" / "sites.csv")
    s["host"] = s.state + "|" + s.district.str.split("; ").str[0]
    return s.set_index("site")


def quarterly_counts():
    """Pilgrims counted in each full quarter at the two sites with a figure for every month."""
    m = pd.read_csv(DATA / "shrine_visitors" / "site_month.csv")
    m = m[m.site.isin(MONTHLY)].assign(quarter=lambda d: (d.month - 1) // 3 + 1)
    q = m.groupby(["site", "year", "quarter"], as_index=False).agg(visitors=("visitors_filled", "sum"), months=("month", "nunique"))
    q = q[q.months.eq(3) & q.visitors.gt(0)]
    q["t"], q["log_visitors"] = q.year * 4 + q.quarter - 1, np.log(q.visitors)
    return q.drop(columns="months")


def district_gaps():
    """Each Pulse district's log transactions less the mean of its state's districts, as a districts x quarters table."""
    d = visitors.districts()
    d["unit"] = d.state + "|" + d.district
    d["gap"] = d.log_count - d.groupby(["state", "t"]).log_count.transform("mean")
    return d.pivot(index="unit", columns="t", values="gap"), d.drop_duplicates("unit").set_index("unit").state


def changes(series, lens):
    """A series indexed by quarter, differenced the way `lens` says."""
    lag = 4 if lens == "year on year" else 1
    out = (series - series.reindex(series.index - lag).to_numpy()).dropna()
    return out


def deseason(frame, columns):
    """Take each site's own calendar-quarter average out of the columns."""
    frame = frame.copy()
    for c in columns:
        frame[c] = frame[c] - frame.groupby(["site", frame.t % 4])[c].transform("mean")
    return frame


def slope(frame, y="dy"):
    """Slope of y on the change in visitors, each site keeping its own average, with a Newey-West standard error (four lags, within site)."""
    xc = frame.dx - frame.groupby("site").dx.transform("mean")
    yc = frame[y] - frame.groupby("site")[y].transform("mean")
    b = float((xc * yc).sum() / (xc**2).sum())
    score = (xc * (yc - b * xc)).to_numpy()
    meat = 0.0
    for _, index in frame.groupby("site").indices.items():
        s = score[index]
        meat += (s**2).sum() + sum(2 * (1 - lag / 5) * (s[lag:] * s[:-lag]).sum() for lag in range(1, min(5, len(s))))
    se = float(np.sqrt(max(meat, 0)) / (xc**2).sum())
    return b, se, float(np.corrcoef(xc, yc)[0, 1])


def quarter_panel(counts, gap, state, lens):
    """One row per site and quarter: the change in pilgrims, the change in the host's gap, and the same change for every other district of the state."""
    site_hosts = hosts().host
    rows, others = [], {}
    for site in MONTHLY:
        host = site_hosts[site]
        x = changes(counts[counts.site.eq(site)].set_index("t").log_visitors, lens)
        y = changes(gap.loc[host].dropna(), lens)
        t = x.index.intersection(y.index)
        rows.append(pd.DataFrame({"site": site, "host": host, "t": t, "dx": x[t].to_numpy(), "dy": y[t].to_numpy()}))
        peers = [u for u in gap.index[state.reindex(gap.index).eq(state[host])] if u != host]
        others[site] = {u: changes(gap.loc[u].dropna(), lens).reindex(t) for u in peers}
        others[site] = {u: s for u, s in others[site].items() if s.notna().all()}
    p = pd.concat(rows, ignore_index=True)
    p["year"], p["quarter"] = p.t // 4, p.t % 4 + 1
    return p, others


def stand_ins(p, others, seasonal):
    """The pooled slope when one other district of each site's state stands in for the host, over every pairing."""
    sites = list(MONTHLY)
    out = []
    for combo in itertools.product(*[list(others[s]) for s in sites]):
        f = p.copy()
        for site, unit in zip(sites, combo):
            mask = f.site.eq(site)
            f.loc[mask, "dy"] = others[site][unit].reindex(f.loc[mask, "t"]).to_numpy()
        f = deseason(f, ["dy"]) if seasonal else f
        out.append(slope(f)[0])
    return np.array(out)


def quarters(counts, gap, state):
    panels, rows, site_rows = [], [], []
    for lens in LENSES:
        p, others = quarter_panel(counts, gap, state, lens)
        seasonal = lens.endswith("removed")
        for period, first in (("all years", 0), (f"{CLEAN} onward", CLEAN)):
            f = p[p.year >= first].reset_index(drop=True)
            keep = {s: {u: v.reindex(f[f.site.eq(s)].t) for u, v in others[s].items()} for s in MONTHLY}
            g = deseason(f, ["dx", "dy"]) if seasonal else f
            b, se, r = slope(g)
            fake = stand_ins(deseason(f, ["dx"]) if seasonal else f, keep, seasonal)
            rows.append({"source": "PhonePe, by quarter", "change": lens, "period": period, "sites": "both", "elasticity": b, "se_newey_west": se, "ci_low": b - 1.96 * se, "ci_high": b + 1.96 * se,
                         "correlation": r, "stand_in_low": np.quantile(fake, 0.025), "stand_in_high": np.quantile(fake, 0.975), "p_stand_in": float((np.abs(fake) >= abs(b)).mean()),
                         "share_of_stand_ins_below": float((fake < b).mean()), "pairings": len(fake), "n": len(g), "hosts": g.site.nunique()})
            for site in MONTHLY:
                one = g[g.site.eq(site)]
                bs, ses, rs = slope(one)
                peers = np.array([slope(one.assign(dy=(deseason(one.assign(dy=v.to_numpy()), ["dy"]) if seasonal else one.assign(dy=v.to_numpy())).dy.to_numpy()))[0] for v in keep[site].values()])
                site_rows.append({"source": "PhonePe, by quarter", "change": lens, "period": period, "sites": MONTHLY[site], "elasticity": bs, "se_newey_west": ses, "ci_low": bs - 1.96 * ses,
                                  "ci_high": bs + 1.96 * ses, "correlation": rs, "stand_in_low": np.quantile(peers, 0.025), "stand_in_high": np.quantile(peers, 0.975),
                                  "p_stand_in": float((np.abs(peers) >= abs(bs)).mean()), "share_of_stand_ins_below": float((peers < bs).mean()), "pairings": len(peers), "n": len(one), "hosts": 1})
        panels.append(p.assign(change=lens))
    return pd.concat(panels, ignore_index=True), pd.DataFrame(rows + site_rows)


def by_year(counts, gap, state):
    """The year-on-year slope with each year left out in turn, 2023 onward: no single year should carry it."""
    p, _ = quarter_panel(counts, gap, state, "year on year")
    p = p[p.year >= CLEAN]
    rows = []
    for year in sorted(p.year.unique()):
        b, se, r = slope(p[p.year != year].reset_index(drop=True))
        rows.append({"left_out": int(year), "elasticity": b, "se_newey_west": se, "correlation": r, "n": int((p.year != year).sum())})
    return pd.DataFrame(rows)


def months(state):
    """The two sites against all-app UPI counts by month, March to October 2026."""
    u, _ = all_upi.districts()
    u["label"] = u.state + "|" + u.pulse_district  # a district name can occur in two states
    a = all_upi.monthly(u, "label")
    a["gap"] = a.log_upi - a.groupby("st").log_upi.transform("mean")
    wide = a.pivot(index="unit", columns="m", values="gap")
    d = wide - wide.shift(1, axis=1)
    m = pd.read_csv(DATA / "shrine_visitors" / "site_month.csv")
    m = m[m.site.isin(MONTHLY) & m.visitors_filled.gt(0)].assign(m=lambda f: f.year * 12 + f.month - 1)
    site_hosts = hosts().host
    rows, others = [], {}
    for site in MONTHLY:
        host = site_hosts[site]
        x = np.log(m[m.site.eq(site)].set_index("m").visitors_filled)
        dx = (x - x.reindex(x.index - 1).to_numpy()).dropna()
        if host not in d.index:
            continue
        y = d.loc[host].dropna()
        t = dx.index.intersection(y.index)
        rows.append(pd.DataFrame({"site": site, "host": host, "t": t, "dx": dx[t].to_numpy(), "dy": y[t].to_numpy()}))
        peers = [k for k in d.index if k != host and k.split("|")[0] == host.split("|")[0]]
        others[site] = {k: d.loc[k].reindex(t) for k in peers if d.loc[k].reindex(t).notna().all()}
    p = pd.concat(rows, ignore_index=True)
    b, se, r = slope(p)
    sites = list(p.site.unique())
    fake = []
    for combo in itertools.product(*[list(others[s]) for s in sites]):
        f = p.copy()
        for site, unit in zip(sites, combo):
            f.loc[f.site.eq(site), "dy"] = others[site][unit].to_numpy()
        fake.append(slope(f)[0])
    fake = np.array(fake)
    row = {"source": "all UPI apps (NPCI), by month, 2026", "change": "month on month", "period": "April to October 2026", "sites": "both", "elasticity": b, "se_newey_west": se, "ci_low": b - 1.96 * se,
           "ci_high": b + 1.96 * se, "correlation": r, "stand_in_low": np.quantile(fake, 0.025), "stand_in_high": np.quantile(fake, 0.975), "p_stand_in": float((np.abs(fake) >= abs(b)).mean()),
           "share_of_stand_ins_below": float((fake < b).mean()), "pairings": len(fake), "n": len(p), "hosts": p.site.nunique()}
    p["year"], p["month"] = p.t // 12, p.t % 12 + 1
    return p, pd.DataFrame([row])


def season_quarters(kind, season_months):
    """The calendar quarters a count covers, as (years after the start year, quarter): a quarter counts when at least two of its months are in the season."""
    if kind == "financial_year":
        return [(0, 2), (0, 3), (0, 4), (1, 1)]
    first, last = (int(v) for v in season_months.split("-"))
    span = list(range(first, last + 1)) if first <= last else list(range(first, 13)) + list(range(1, last + 1))
    out = []
    for offset, month in enumerate(span):
        later = int(first > last and month < first)
        out.append((later, (month - 1) // 3 + 1))
    counts = pd.Series(out).value_counts()
    return sorted(k for k, n in counts.items() if n >= 2)


def seasons(draws=5000, seed=17):
    """Year-on-year change in a site's counted visitors against the change in its host district's transactions over the season, less the state's."""
    info = hosts()
    p = pd.read_csv(DATA / "shrine_visitors" / "site_period.csv")
    p = p[p.site.isin(SEASONAL) & p.visitors.gt(0)].assign(start=lambda f: pd.to_datetime(f.period_start).dt.year)
    d = visitors.districts()
    d["unit"] = d.state + "|" + d.district
    rows = []
    for site in SEASONAL:
        part = p[p.site.eq(site)]
        kind = "financial_year" if part.period_kind.eq("financial_year").all() else "season or year"
        total = part[part.visitor_type.eq("total")].groupby("start").visitors.first()
        split = part[part.visitor_type.isin(["domestic", "foreign"])].groupby("start").agg(visitors=("visitors", "sum"), parts=("visitor_type", "nunique"))
        v = total.combine_first(split[split.parts.eq(2)].visitors).sort_index()
        host = info.host[site]
        quarters_ = season_quarters("financial_year" if kind == "financial_year" else "season", info.season_months[site])
        own, whole = d[d.unit.eq(host)].set_index(["year", "quarter"]).transaction_count, d[d.state.eq(host.split("|")[0])].groupby(["year", "quarter"]).transaction_count.sum()

        def total_over(series, year):
            keys = [(year + later, quarter) for later, quarter in quarters_]
            return np.log(sum(series[k] for k in keys)) if all(k in series.index for k in keys) else np.nan

        for year in v.index:
            if year - 1 not in v.index:
                continue
            dy = (total_over(own, year) - total_over(own, year - 1)) - (total_over(whole, year) - total_over(whole, year - 1))
            if np.isfinite(dy):
                rows.append({"site": site, "host": host, "year": int(year), "quarters": " ".join(f"Q{q}" + ("+1" if later else "") for later, q in quarters_), "visitors": v[year], "visitors_before": v[year - 1],
                             "dx": np.log(v[year] / v[year - 1]), "dy": dy})
    t = pd.DataFrame(rows)
    rng = np.random.default_rng(seed)
    out = []
    for period, first in (("all years", 0), (f"{CLEAN} onward", CLEAN)):
        f = t[t.year >= first]
        f = f[f.groupby("site").year.transform("size") > 1].reset_index(drop=True)
        b, _, r = slope(f)
        fake = np.array([slope(f.assign(dx=f.groupby("site").dx.transform(lambda s: rng.permutation(s.to_numpy()))))[0] for _ in range(draws)])
        out.append({"period": period, "elasticity": b, "correlation": r, "shuffled_low": np.quantile(fake, 0.025), "shuffled_high": np.quantile(fake, 0.975), "p_shuffled": float((np.abs(fake) >= abs(b)).mean()),
                    "site_years": len(f), "hosts": f.site.nunique(), "share_same_sign": float((np.sign(f.dx) == np.sign(f.dy)).mean())})
    return t, pd.DataFrame(out)


def main():
    counts = quarterly_counts()
    gap, state = district_gaps()
    panel, e = quarters(counts, gap, state)
    left_out = by_year(counts, gap, state)
    month_panel, month_estimate = months(state)
    season_rows, season_estimates = seasons()
    e = pd.concat([e, month_estimate], ignore_index=True)
    save_tests("shrine_visitors", estimates=e, quarters=panel, months=month_panel, left_out=left_out, seasons=season_rows, season_estimates=season_estimates)

    pick = lambda change, period, sites: e[e.change.eq(change) & e.period.eq(period) & e.sites.eq(sites)].iloc[0]
    main_, vaishno, tirumala = (pick("year on year", f"{CLEAN} onward", k) for k in ("both", "Vaishno Devi", "Tirumala"))
    month, later = month_estimate.iloc[0], season_estimates[season_estimates.period.eq(f"{CLEAN} onward")].iloc[0]
    log_idea("shrine_visitors", "A quarter with more counted pilgrims is a quarter in which the shrine's district gains on its state",
             "2 host districts with a pilgrim count for every month (Tirumala, Vaishno Devi); 7 more with a count per year or season", f"{CLEAN} Q1 to 2026 Q3 (counts from 2018)",
             "year-on-year change in the host district's log count less its state's mean, on the year-on-year change in log pilgrims counted in the quarter, both sites, site averages removed",
             {"estimate": main_.elasticity, "ci_low": main_.ci_low, "ci_high": main_.ci_high, "p": main_.p_stand_in, "n": int(main_.n), "clusters": int(main_.hosts)}, "promising, one site",
             f"Newey-West interval; p is the share of {int(main_.pairings)} pairings of other districts standing in for the hosts that give a slope as large (range {main_.stand_in_low:.2f} to "
             f"{main_.stand_in_high:.2f}). Carried by Vaishno Devi in Reasi: {vaishno.elasticity:.2f} ({vaishno.ci_low:.2f} to {vaishno.ci_high:.2f}), larger than for any of {int(vaishno.pairings)} other "
             f"districts of the state, and {left_out.elasticity.min():.2f} to {left_out.elasticity.max():.2f} with any one year left out; Tirumala {tirumala.elasticity:.2f} "
             f"({tirumala.ci_low:.2f} to {tirumala.ci_high:.2f}; stand-in p {tirumala.p_stand_in:.2f}). All-app UPI by month, April-October 2026: {month.elasticity:.2f} (stand-in p {month.p_stand_in:.3f}; "
             f"{int(month.n)} district-months). Seven sites with a yearly or seasonal count, {CLEAN} on: {later.elasticity:.2f} (shuffling years within a site p {later.p_shuffled:.2f}; "
             f"{int(later.site_years)} site-years). The Vaishno Devi board's own table was read only as search-result text; 62 of its months match press reports that were opened")

    pd.set_option("display.width", 250)
    print(e.round(3).to_string(index=False))
    print(left_out.round(3).to_string(index=False))
    print(season_estimates.round(3).to_string(index=False))
    print(season_rows.round(3).to_string(index=False))
    return e, left_out, season_estimates


if __name__ == "__main__":
    main()
