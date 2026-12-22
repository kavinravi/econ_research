"""Do a district's payments move when something changes how many visitors it receives?

data/destination_openings/events.csv lists 163 dated events from 2019 to 2026, compiled without
looking at payments: temples, monuments and statues that opened; airports, tunnels, bridges,
ropeways and railway lines that made a place easier to reach; and closures after disasters,
unrest or an order. Each row was graded before any payment figure was seen. Tier 1 means a sharp
date, one clear host district and a change in visitors that sources call large for the district.

A district's gap is its log transactions less the average of its state's districts that
quarter. The measure for an opening is the average change in that gap, each quarter against the
same quarter a year before, over the four quarters from the opening (an opening in the second
half of a quarter is counted from the next quarter). Comparing like calendar quarters removes
the district's season. The same figure for the four quarters before the opening shows whether
the district was already gaining; the opening's figure less that one is the trend-adjusted
effect.

For a temporary closure the measure is the same year-on-year change in the gap over the quarters
the closure covers, weighted by the share of each quarter's days it lasted.

The yardstick is what other districts of the same state did at the same dates. Districts that
never host an event stand in for the host, 2,000 times; the p-value is the share of those
stand-in averages at least as far from zero as the real one. Intervals resample states.

Tables written: events, pooled, paths, closures.

Run from the analysis directory:
    ../.venv/bin/python test_destination_openings.py
"""
import numpy as np
import pandas as pd

import test_visitors as visitors
from predictors import DATA, log_idea, save_tests
from test_fastag_tolls import plaza_quarters, with_traffic

LAST = 2026 * 4 + 2  # 2026 Q3
KINDS = {"pilgrim site or monument": "pilgrim site or monument", "access: airport": "airport", "access: tunnel/bridge/road": "tunnel, bridge or road", "access: ropeway": "ropeway",
         "access: rail": "rail or ferry", "access: ferry": "rail or ferry"}
OUTCOMES = {"log_count": "transactions", "log_phones": "phones present", "log_toll_cars": "car traffic at toll plazas"}
MIN_PEERS = 3


def quarter_index(day):
    return day.year * 4 + (day.month - 1) // 3


def events():
    e = pd.read_csv(DATA / "destination_openings" / "events.csv", parse_dates=["date", "end_date"])
    e["unit"] = e.state + "|" + e.polygon_name
    e["t0"] = (e.date + pd.Timedelta(days=45)).map(quarter_index)  # an event in the second half of a quarter counts from the next quarter
    return e


def gaps(g, outcome):
    """Year-on-year change in each district's gap to its state, as a districts x quarters table."""
    d = g.dropna(subset=[outcome]).copy()
    d["gap"] = d[outcome] - d.groupby("st")[outcome].transform("mean")
    wide = d.pivot(index="unit", columns="t", values="gap")
    return wide - wide.shift(4, axis=1)


def year_change(g4, unit, t0, offset=0):
    """Average year-on-year change in the gap over the four quarters from t0 + offset; missing unless all four are present."""
    if unit not in g4.index:
        return np.nan
    cols = [t0 + offset + r for r in range(4)]
    if any(c not in g4.columns for c in cols):
        return np.nan
    return float(g4.loc[unit, cols].mean(skipna=False))


def openings(e, tables, never):
    """One row per opening and host district, with the measure for each outcome and what the state's other districts did."""
    up = e[e.expected.eq("up")].sort_values(["unit", "t0", "tier"]).drop_duplicates(["unit", "t0"])  # two openings in one district and quarter are one event
    rows = []
    for r in up.itertuples():
        row = {"event": r.event, "kind": KINDS[r.kind], "tier": r.tier, "date": r.date.date(), "state": r.state, "unit": r.unit, "t0": r.t0, "date_kind": r.date_kind}
        peers = [u for u in never.get(r.state, []) if u != r.unit]
        for outcome, table in tables.items():
            after, before = year_change(table, r.unit, r.t0), year_change(table, r.unit, r.t0, -4)
            stand_ins = np.array([year_change(table, u, r.t0) for u in peers])
            stand_ins_before = np.array([year_change(table, u, r.t0, -4) for u in peers])
            stand_ins, stand_ins_before = stand_ins[~np.isnan(stand_ins)], stand_ins_before[~np.isnan(stand_ins_before)]
            row |= {f"{outcome}_year_after": after, f"{outcome}_year_before": before, f"{outcome}_adjusted": after - before, f"{outcome}_peers": len(stand_ins),
                    f"{outcome}_peer_mean": stand_ins.mean() if len(stand_ins) else np.nan,
                    f"{outcome}_share_of_peers_below": (stand_ins < after).mean() if len(stand_ins) and not np.isnan(after) else np.nan}
        rows.append(row)
    return pd.DataFrame(rows)


def stand_in_draws(sample, table, never, column_offset, draws, rng, adjusted=False):
    """Averages across events when each host is replaced by a random never-event district of its state (or itself)."""
    pools = []
    for r in sample.itertuples():
        values = []
        for u in [r.unit] + [u for u in never.get(r.state, []) if u != r.unit]:
            v = year_change(table, u, r.t0, column_offset)
            if adjusted:
                v -= year_change(table, u, r.t0, column_offset - 4)
            if not np.isnan(v):
                values.append(v)
        pools.append(np.array(values))
    picks = np.column_stack([pool[rng.integers(len(pool), size=draws)] for pool in pools])
    return picks.mean(axis=1), np.array([pool.mean() for pool in pools])


def pooled(o, tables, never, draws=2000, seed=5):
    rows = []
    groups = [("tier 1 openings (graded large before payments were seen)", o.tier.eq(1)), ("all openings", o.tier.ge(1)), ("tier 2 openings", o.tier.eq(2))]
    groups += [(f"all openings: {k}", o.kind.eq(k)) for k in dict.fromkeys(KINDS.values())]
    groups += [(f"tier 1: {k}", o.kind.eq(k) & o.tier.eq(1)) for k in ("pilgrim site or monument", "airport")]
    groups += [("tier 1 openings from mid-2022 (both years after the pandemic waves)", o.tier.eq(1) & o.t0.ge(2022 * 4 + 2)), ("all openings from mid-2022", o.t0.ge(2022 * 4 + 2)),
               ("tier 1, the public's first day confirmed", o.tier.eq(1) & o.date_kind.eq("public opening"))]
    for outcome, table in tables.items():
        for name, mask in groups:
            for measure, column, offset, adjusted in (("year after the opening", f"{outcome}_year_after", 0, False), ("year before the opening", f"{outcome}_year_before", -4, False),
                                                      ("year after less year before", f"{outcome}_adjusted", 0, True)):
                s = o[mask & o[column].notna() & o[f"{outcome}_peers"].ge(MIN_PEERS)]
                if len(s) < 4:
                    continue
                rng = np.random.default_rng(seed)
                fake, peer_means = stand_in_draws(s, table, never, offset, draws, rng, adjusted)
                value = s[column].mean() - peer_means.mean()
                fake = fake - peer_means.mean()
                by_state = [part[column].to_numpy() - peer_means[np.flatnonzero(s.state.to_numpy() == state)] for state, part in s.groupby("state")]
                picks = rng.integers(len(by_state), size=(draws, len(by_state)))
                boot = np.array([np.concatenate([by_state[i] for i in pick]).mean() for pick in picks])
                rows.append({"outcome": OUTCOMES[outcome], "events": name, "measure": measure, "estimate": value, "ci_low": np.quantile(boot, 0.025), "ci_high": np.quantile(boot, 0.975),
                             "stand_in_low": np.quantile(fake, 0.025), "stand_in_high": np.quantile(fake, 0.975), "p_stand_in": float((np.abs(fake) >= abs(value)).mean()),
                             "n_events": len(s), "states": s.state.nunique(), "share_positive": float((s[column] > 0).mean()), "median": s[column].median()})
    return pd.DataFrame(rows)


def paths(o, tables, never, span=range(-6, 8), draws=2000, seed=6):
    """Year-on-year change in the gap by quarter from the opening, averaged over events, with the range stand-in districts give."""
    rows = []
    for outcome, table in tables.items():
        for name, mask in (("tier 1 openings", o.tier.eq(1)), ("all openings", o.tier.ge(1))):
            s = o[mask & o[f"{outcome}_year_after"].notna() & o[f"{outcome}_peers"].ge(MIN_PEERS)]
            if len(s) < 4:
                continue
            rng = np.random.default_rng(seed)
            for r in span:
                real, pools = [], []
                for ev in s.itertuples():
                    t = ev.t0 + r
                    if t not in table.columns:
                        continue
                    v = table.at[ev.unit, t]
                    peers = table.loc[[u for u in never.get(ev.state, []) if u != ev.unit and u in table.index], t].dropna().to_numpy()
                    if np.isnan(v) or len(peers) < MIN_PEERS:
                        continue
                    real.append(v - peers.mean())
                    pools.append(np.append(peers, v) - peers.mean())
                if len(real) < 4:
                    continue
                fake = np.column_stack([pool[rng.integers(len(pool), size=draws)] for pool in pools]).mean(axis=1)
                rows.append({"outcome": OUTCOMES[outcome], "events": name, "quarters_from_opening": r, "mean": float(np.mean(real)), "median": float(np.median(real)),
                             "stand_in_low": np.quantile(fake, 0.025), "stand_in_high": np.quantile(fake, 0.975), "n_events": len(real)})
    return pd.DataFrame(rows)


def closures(e, table, never, draws=2000, seed=7):
    """Temporary closures: the year-on-year change in the host's gap over the quarters the closure covers."""
    down = e[e.expected.eq("down") & e.lasting.eq("temporary")].copy()
    rows = []
    for r in down.itertuples():
        end = r.end_date if pd.notna(r.end_date) else r.date + pd.Timedelta(days=90)  # no end date given: the first three months
        weights = {}
        for t in range(quarter_index(r.date), min(quarter_index(end), LAST) + 1):
            first = pd.Timestamp(year=t // 4, month=3 * (t % 4) + 1, day=1)
            last = first + pd.offsets.QuarterEnd(0)
            days = (min(end, last) - max(r.date, first)).days + 1
            if days > 0:
                weights[t] = days / ((last - first).days + 1)
        weights = {t: w for t, w in weights.items() if t in table.columns}
        total = sum(weights.values())

        def value(unit):
            if unit not in table.index or not weights:
                return np.nan
            v = table.loc[unit, list(weights)]
            return np.nan if v.isna().any() else float((v * pd.Series(weights)).sum() / total)

        peers = np.array([value(u) for u in never.get(r.state, []) if u != r.unit])
        peers = peers[~np.isnan(peers)]
        rows.append({"event": r.event, "kind": r.kind, "tier": r.tier, "date": r.date.date(), "end_date": r.end_date.date() if pd.notna(r.end_date) else None, "state": r.state, "unit": r.unit,
                     "quarters_closed": total, "change": value(r.unit), "peers": len(peers), "peer_mean": peers.mean() if len(peers) else np.nan,
                     "share_of_peers_below": (peers < value(r.unit)).mean() if len(peers) else np.nan, "_pool": np.append(peers, value(r.unit))})
    c = pd.DataFrame(rows)
    c = c.sort_values(["unit", "date", "tier"]).drop_duplicates(["unit", "date"])
    summary, rng = [], np.random.default_rng(seed)
    for name, mask in (("tier 1 closures", c.tier.eq(1)), ("all temporary closures of at least a month", c.quarters_closed.ge(1 / 3)), ("all temporary closures", c.tier.ge(1)),
                       ("disasters", c.kind.eq("closure: disaster")), ("site shut or pilgrimage cancelled", c.kind.eq("closure: site shut or pilgrimage cancelled")),
                       ("unrest or security", c.kind.eq("closure: unrest/security"))):
        s = c[mask & c.change.notna() & c.peers.ge(MIN_PEERS)]
        if len(s) < 4:
            continue
        value = (s.change - s.peer_mean).mean()
        fake = np.column_stack([pool[rng.integers(len(pool), size=draws)] - m for pool, m in zip(s._pool, s.peer_mean)]).mean(axis=1)
        by_state = [(part.change - part.peer_mean).to_numpy() for _, part in s.groupby("state")]
        picks = rng.integers(len(by_state), size=(draws, len(by_state)))
        boot = np.array([np.concatenate([by_state[i] for i in pick]).mean() for pick in picks])
        summary.append({"outcome": "transactions", "events": name, "measure": "while closed, against a year before", "estimate": value, "ci_low": np.quantile(boot, 0.025), "ci_high": np.quantile(boot, 0.975),
                        "stand_in_low": np.quantile(fake, 0.025), "stand_in_high": np.quantile(fake, 0.975), "p_stand_in": float((np.abs(fake) >= abs(value)).mean()), "n_events": len(s),
                        "states": s.state.nunique(), "share_positive": float((s.change > 0).mean()), "median": s.change.median()})
    return c.drop(columns="_pool"), pd.DataFrame(summary)


def main():
    e = events()
    g = with_traffic(visitors.areas(), plaza_quarters())
    missing = sorted(set(e.unit) - set(g.unit))
    assert not missing, missing
    hosts = set(e.unit)
    never = g[~g.unit.isin(hosts)].drop_duplicates("unit").groupby("state").unit.apply(list).to_dict()
    tables = {outcome: gaps(g, outcome) for outcome in OUTCOMES}
    o = openings(e, tables, never)
    p = pooled(o, tables, never)
    shut, shut_summary = closures(e, tables["log_count"], never)
    p = pd.concat([p, shut_summary], ignore_index=True)
    save_tests("destination_openings", events=o, pooled=p, paths=paths(o, tables, never), closures=shut)
    pd.set_option("display.width", 260)
    print(p[p.outcome.eq("transactions")].round(4).to_string(index=False))
    print(p[p.outcome.ne("transactions") & p.events.isin(["tier 1 openings (graded large before payments were seen)", "all openings"])].round(4).to_string(index=False))
    t1 = o[o.tier.eq(1)][["event", "date", "log_count_year_before", "log_count_year_after", "log_count_adjusted", "log_count_share_of_peers_below", "log_phones_year_after"]]
    print(t1.assign(event=t1.event.str[:60]).round(3).to_string(index=False))
    print(shut[shut.tier.eq(1)][["event", "date", "quarters_closed", "change", "peer_mean", "share_of_peers_below"]].assign(event=lambda d: d.event.str[:70]).round(3).to_string(index=False))

    def pick(outcome, name, measure):
        return p[(p.outcome == outcome) & (p.events == name) & (p.measure == measure)].iloc[0]

    first = "tier 1 openings (graded large before payments were seen)"
    top, cars, shut_all, airports = pick("transactions", first, "year after the opening"), pick("car traffic at toll plazas", "all openings", "year after the opening"), \
        pick("transactions", "all temporary closures", "while closed, against a year before"), pick("transactions", "all openings: airport", "year after less year before")
    pure = pick("transactions", "site shut or pilgrimage cancelled", "while closed, against a year before")
    worst = shut[shut.tier.eq(1) & shut.change.notna()]
    log_idea("destination_openings", "A district's payments rise when an attraction or a link to it opens, and fall while it is closed to visitors",
             f"{o.unit.nunique()} host district polygons of {len(o)} openings and {shut.unit.nunique()} of {len(shut)} closures", "2019 to 2026",
             "tier 1 openings: change in the host's gap to its state over the year from the opening, against a year before, in logs (p: districts of the same state that host nothing, standing in)",
             {"estimate": top.estimate, "ci_low": top.ci_low, "ci_high": top.ci_high, "p": top.p_stand_in, "n": int(top.n_events), "clusters": int(top.states)}, "weak",
             f"openings do not move transactions: less the year before {pick('transactions', first, 'year after less year before').estimate:.3f}, and all {int(pick('transactions', 'all openings', 'year after the opening').n_events)} openings "
             f"{pick('transactions', 'all openings', 'year after the opening').estimate:.3f}; yet car traffic at the host's plazas rises {cars.estimate:.3f} ({cars.ci_low:.3f} to {cars.ci_high:.3f}; p {cars.p_stand_in:.3f}; {int(cars.n_events)} openings); "
             f"new airports are the nearest to a rise ({airports.estimate:.3f} against the year before, {airports.ci_low:.3f} to {airports.ci_high:.3f}; p {airports.p_stand_in:.3f}); "
             f"while a place is closed transactions are {shut_all.estimate:.3f} lower ({shut_all.ci_low:.3f} to {shut_all.ci_high:.3f}; p {shut_all.p_stand_in:.3f}; {int(shut_all.n_events)} closures), "
             f"all {len(worst)} tier 1 closures fall ({worst.change.max():.3f} to {worst.change.min():.3f}), but disasters, which also hit residents, carry it: sites shut or pilgrimages cancelled alone give {pure.estimate:.3f} (p {pure.p_stand_in:.3f})")
    return o, p, shut


if __name__ == "__main__":
    main()
