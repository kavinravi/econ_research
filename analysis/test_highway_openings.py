"""When a new road opens, do the districts it serves gain payments and the towns it bypasses lose them?

data/highway_openings lists 158 stretches of expressway, bypass, ring road, bridge and tunnel
opened from 2019 to November 2026, with the districts each touches and a role for each:
served by the new road, at its end (terminal), or on the old road it replaces (bypassed).
The list and the expected direction of each line were fixed before any payment figure was seen.

The measure is the one used for destination openings (test_destination_openings.py): the
change in the district's gap to its state, each quarter against the same quarter a year before,
averaged over the four quarters from the opening; the same for the year before; and the
difference. Districts of the same state that no listed road touches stand in for the host to
give the range chance produces. A district enters each group once, at its first opening there.

Most bypassed towns sit in a district that the new road also runs through, so a district's
total can hide a move from the old road to the new one inside it. The sharpest groups are the
bypassed lines where a source reports lost trade, and those whose district the new road leaves.

Tables written: events, pooled.

Run from the analysis directory:
    ../.venv/bin/python test_highway_openings.py
"""
import numpy as np
import pandas as pd

import test_visitors as visitors
from predictors import DATA, log_idea, save_tests
from test_destination_openings import MIN_PEERS, OUTCOMES, gaps, quarter_index, stand_in_draws, year_change
from test_fastag_tolls import plaza_quarters, with_traffic


def lines():
    d = pd.read_csv(DATA / "highway_openings" / "districts.csv", parse_dates=["opened"])
    d["unit"] = d.state + "|" + d.polygon_name
    d["t0"] = (d.opened + pd.Timedelta(days=45)).map(quarter_index)
    return d


GROUPS = (("served or at the end of a new road, expected to gain", lambda d: d.role.isin(["served", "terminal"]) & d.expected.eq("up")),
          ("served by a greenfield expressway, expected to gain", lambda d: d.role.isin(["served", "terminal"]) & d.expected.eq("up") & d.kind.eq("greenfield expressway")),
          ("at the end of a new road, expected to gain", lambda d: d.role.eq("terminal") & d.expected.eq("up")),
          ("bypassed, expected to lose", lambda d: d.role.eq("bypassed") & d.expected.eq("down")),
          ("bypassed, a source reports lost trade or traffic", lambda d: d.role.eq("bypassed") & d.source_says.isin(["trade", "traffic"])),
          ("bypassed, the new road leaves the district", lambda d: d.role.eq("bypassed") & d.new_road_in_same_district.eq("no")),
          ("bypassed by a bypass or ring road", lambda d: d.role.eq("bypassed") & d.kind.eq("bypass or ring road")))


def measure(d, tables, never):
    rows = []
    for name, rule in GROUPS:
        part = d[rule(d)].sort_values("opened").drop_duplicates("unit")
        for r in part.itertuples():
            row = {"group": name, "stretch_id": r.stretch_id, "road": r.road, "opened": r.opened.date(), "state": r.state, "unit": r.unit, "t0": r.t0, "role": r.role, "kind": r.kind}
            peers = [u for u in never.get(r.state, []) if u != r.unit]
            for outcome, table in tables.items():
                after, before = year_change(table, r.unit, r.t0), year_change(table, r.unit, r.t0, -4)
                stand_ins = np.array([year_change(table, u, r.t0) for u in peers])
                row |= {f"{outcome}_year_after": after, f"{outcome}_year_before": before, f"{outcome}_adjusted": after - before, f"{outcome}_peers": int((~np.isnan(stand_ins)).sum())}
            rows.append(row)
    return pd.DataFrame(rows)


def pooled(e, tables, never, draws=2000, seed=8):
    rows = []
    for outcome, table in tables.items():
        for name, _ in GROUPS:
            for label, column, offset, adjusted in (("year after the opening", f"{outcome}_year_after", 0, False), ("year before the opening", f"{outcome}_year_before", -4, False),
                                                    ("year after less year before", f"{outcome}_adjusted", 0, True)):
                s = e[e.group.eq(name) & e[column].notna() & e[f"{outcome}_peers"].ge(MIN_PEERS)]
                if len(s) < 4:
                    continue
                rng = np.random.default_rng(seed)
                fake, peer_means = stand_in_draws(s, table, never, offset, draws, rng, adjusted)
                value = s[column].mean() - peer_means.mean()
                fake = fake - peer_means.mean()
                by_state = [part[column].to_numpy() - peer_means[np.flatnonzero(s.state.to_numpy() == state)] for state, part in s.groupby("state")]
                picks = rng.integers(len(by_state), size=(draws, len(by_state)))
                boot = np.array([np.concatenate([by_state[i] for i in pick]).mean() for pick in picks])
                rows.append({"outcome": OUTCOMES[outcome], "districts": name, "measure": label, "estimate": value, "ci_low": np.quantile(boot, 0.025), "ci_high": np.quantile(boot, 0.975),
                             "stand_in_low": np.quantile(fake, 0.025), "stand_in_high": np.quantile(fake, 0.975), "p_stand_in": float((np.abs(fake) >= abs(value)).mean()),
                             "n_districts": len(s), "states": s.state.nunique(), "share_positive": float((s[column] > 0).mean()), "median": s[column].median()})
    return pd.DataFrame(rows)


def main():
    d = lines()
    g = with_traffic(visitors.areas(), plaza_quarters())
    missing = sorted(set(d.unit) - set(g.unit))
    assert not missing, missing
    never = g[~g.unit.isin(set(d.unit))].drop_duplicates("unit").groupby("state").unit.apply(list).to_dict()
    tables = {outcome: gaps(g, outcome) for outcome in OUTCOMES}
    e = measure(d, tables, never)
    p = pooled(e, tables, never)
    save_tests("highway_openings", events=e, pooled=p)
    pd.set_option("display.width", 260)
    print(p.round(4).to_string(index=False))

    def pick(outcome, name, label):
        return p[(p.outcome == outcome) & (p.districts == name) & (p.measure == label)].iloc[0]

    gain, lose = GROUPS[0][0], GROUPS[3][0]
    up, down = pick("transactions", gain, "year after less year before"), pick("transactions", lose, "year after less year before")
    told = p[(p.outcome == "transactions") & (p.districts == GROUPS[4][0]) & (p.measure == "year after less year before")]
    log_idea("highway_openings", "A new expressway or bypass moves payments towards the districts it serves and away from the towns it bypasses",
             f"{e[e.group.eq(gain)].unit.nunique()} district polygons a new road serves and {e[e.group.eq(lose)].unit.nunique()} it bypasses", "2019 to 2026",
             "districts a new road serves: change in the gap to the state over the year from the opening, less the same for the year before, in logs (p: districts of the state no listed road touches, standing in)",
             {"estimate": up.estimate, "ci_low": up.ci_low, "ci_high": up.ci_high, "p": up.p_stand_in, "n": int(up.n_districts), "clusters": int(up.states)}, "no signal",
             f"bypassed districts {down.estimate:.3f} ({down.ci_low:.3f} to {down.ci_high:.3f}; p {down.p_stand_in:.2f}; {int(down.n_districts)} districts)"
             + (f"; where a source reports lost trade or traffic {told.estimate.iloc[0]:.3f} (p {told.p_stand_in.iloc[0]:.2f}; {int(told.n_districts.iloc[0])})" if len(told) else "")
             + "; most bypassed towns lie in a district the new road also crosses, so a move within the district cannot be seen")
    return e, p


if __name__ == "__main__":
    main()
