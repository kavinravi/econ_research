"""Did free bus travel for women move payments towards the places people travel to?

Seven states made travel on state-run buses free for women anywhere in the state from a known
day (data/free_bus_travel/schemes.csv, compiled without looking at payments). Newspapers
reported crowds at temples and tourist places within days. If payments follow people, the
districts that draw visitors should gain transactions, against the other districts of their
state, once travel to them costs nothing.

The comparison is a difference in differences in differences. For each district polygon and
quarter, log transactions are set against (a) the same district in the same calendar quarter of
other years, (b) the state's average that quarter, and (c) what visitor districts in all states
did against other districts that quarter. What is left is the change in the gap between a
state's visitor districts and its other districts after its scheme began. A state-wide effect
of a scheme on payments cannot be told from anything else that happened in the state and is
not estimated.

Visitor districts are defined in three ways, all fixed before any estimate:
  most visited fifth      the fifth of all district polygons with the most places to stay per resident
                          (as in test_visitors.py)
  top fifth in own state  the same within each state
  named in the press      districts with a place that reports named as crowded because of the scheme
                          (data/free_bus_travel/destinations.csv; four states)

`exposure` is the share of the quarter's days on which the scheme ran. Half-fare schemes
(Himachal Pradesh, Maharashtra, Rajasthan) are estimated separately. With seven states the
yardstick is a placebo: the seven start dates given to seven other states, 500 times.

Tables written: estimates, paths, states, placebo.

Run from the analysis directory (about ten minutes, most of it the bootstrap and the placebo):
    ../.venv/bin/python test_free_bus_travel.py
"""
import numpy as np
import pandas as pd

import test_visitors as visitors
from predictors import DATA, Within, log_idea, save_tests

KINDS = {"free for women, state-wide": "free", "half fare for women": "half fare"}
FIRST = 2019


def schemes():
    s = pd.read_csv(DATA / "free_bus_travel" / "schemes.csv").dropna(subset=["start_date"])
    s = s[s.kind.isin(KINDS)].assign(kind=lambda d: d.kind.map(KINDS), start=lambda d: pd.to_datetime(d.start_date))
    return s.sort_values("start").drop_duplicates(["state", "kind"])[["state", "kind", "start", "scheme"]]  # a state's first scheme of each kind


def exposure(t, start):
    """Share of quarter t's days on or after `start`."""
    year, quarter = t // 4, t % 4 + 1
    first = pd.Timestamp(year=year, month=3 * quarter - 2, day=1)
    last = first + pd.offsets.QuarterEnd(0)
    days = (last - first).days + 1
    return float(np.clip((last - start).days + 1, 0, days)) / days


def named():
    d = pd.read_csv(DATA / "free_bus_travel" / "destinations.csv")
    d = d[d.state.eq(d.scheme_state) & d.evidence.ne("no surge") & d.attribution.ne("weak")]
    units = (d.state + "|" + d.polygon_name)
    strong = d[d.evidence.ne("listed")]
    return set(units), set(strong.state + "|" + strong.polygon_name)


def panel():
    g = visitors.areas()
    g = g[g.year >= FIRST].copy()
    one = g.drop_duplicates("unit").set_index("unit")
    in_state = one.groupby("state").per_100k.rank(pct=True)
    listed, reported = named()
    g["most visited fifth"] = (g["rank"] > 0.8).astype(float)
    g["top fifth in own state"] = g.unit.map(in_state > 0.8).astype(float)
    g["named in the press"] = g.unit.isin(listed).astype(float)
    g["named with a crowd report"] = g.unit.isin(reported).astype(float)
    for kind in ("free", "half fare"):
        start = schemes().query("kind == @kind").set_index("state").start
        g[f"start_{kind}"] = g.state.map(start)
        g[f"exposure_{kind}"] = [exposure(t, s) if pd.notna(s) else 0.0 for t, s in zip(g.t, g[f"start_{kind}"])]
    g["visitor_quarter"] = g["most visited fifth"].astype(int).astype(str) + "|" + g.t.astype(str)  # what visitor districts everywhere did that quarter
    return g


ABSORB = ("us", "st", "visitor_quarter")


def fit(g, outcome, measure, kind="free", wild=True, **labels):
    d = g.assign(x=g[f"exposure_{kind}"] * g[measure])
    w = Within(d, outcome, "x", absorb=ABSORB, cluster="state")
    scheme_states = d[(d[f"exposure_{kind}"] > 0)].state.nunique()
    return w.row(wild=wild, outcome_series=outcome, visitor_districts=measure, scheme=kind, scheme_states=scheme_states,
                 visitor_districts_in_scheme_states=int(d[(d[measure] > 0) & d[f"start_{kind}"].notna()].unit.nunique()), **labels)


def estimates(g):
    rows = []
    free_states = set(g[g.start_free.notna()].state)
    for measure in ("most visited fifth", "top fifth in own state", "named in the press", "named with a crowd report"):
        sample = g if not measure.startswith("named") else g[g.state.isin({"karnataka", "telangana", "andhra pradesh", "kerala"}) | ~g.state.isin(free_states)]
        for outcome in ("log_count", "log_phones"):
            rows.append(fit(sample, outcome, measure, sample="all states"))
    rows.append(fit(g[g.state.ne("punjab")], "log_count", "most visited fifth", sample="without Punjab (began in the pandemic's second wave)"))
    rows.append(fit(g[g.year >= 2022], "log_count", "most visited fifth", sample="2022 onward (Punjab's scheme already running)"))
    rows.append(fit(g[~g.state.isin(set(g[g["start_half fare"].notna()].state))], "log_count", "most visited fifth", sample="without the half-fare states among the comparisons"))
    rows.append(fit(g[g.state.isin(["karnataka"]) | ~g.state.isin(free_states)], "log_count", "most visited fifth", sample="Karnataka against states with no scheme"))
    rows.append(fit(g[g.state.isin(["karnataka"]) | ~g.state.isin(free_states)], "log_count", "named in the press", sample="Karnataka against states with no scheme"))
    for outcome in ("log_count", "log_phones"):
        rows.append(fit(g, outcome, "most visited fifth", kind="half fare", sample="all states"))
    return pd.DataFrame(rows)


def paths(g, measure="most visited fifth", leads=6, lags=8):
    """The gap between visitor districts and the rest of their state, by quarter from the scheme's first full or part quarter. The quarter before is the reference."""
    d = g.copy()
    first = d[d.exposure_free > 0].groupby("state").t.min()
    rel = (d.t - d.state.map(first)).clip(-leads, lags)
    names = {}
    for r in range(-leads, lags + 1):
        if r != -1:
            names[r] = f"rel_{r + leads}"
            d[names[r]] = (rel.eq(r) & d[measure].gt(0)).astype(float)
    rows = []
    for outcome in ("log_count", "log_phones"):
        for r, name in names.items():
            w = Within(d, outcome, [name] + [n for n in names.values() if n != name], absorb=ABSORB, cluster="state")
            rows.append(w.row(outcome_series=outcome, visitor_districts=measure, quarters_from_start=r, binned=r in (-leads, lags)))
    return pd.DataFrame(rows)


def states(g, measure="most visited fifth"):
    """Each scheme state alone against the states with no scheme."""
    free = g[g.start_free.notna()].groupby("state").start_free.first().sort_values()
    rows = []
    for state, start in free.items():
        part = g[g.state.eq(state) | g.start_free.isna()]
        inside = part[part.state == state]
        if inside[inside.exposure_free > 0].t.nunique() == 0 or inside[measure].nunique() < 2:  # not yet begun in the data, or no visitor district to compare
            continue
        rows.append(fit(part, "log_count", measure, wild=False, state=state, began=str(start.date()), quarters_since=int(part[(part.state == state) & (part.exposure_free > 0)].t.nunique()),
                        districts=int(part[part.state == state].unit.nunique())))
    return pd.DataFrame(rows)


def placebo(g, measure="most visited fifth", draws=500, seed=11):
    """The seven start dates handed to seven states that had no scheme, with the real scheme states left out."""
    real = g[g.start_free.notna()].groupby("state").start_free.first()
    pool = g[g.start_free.isna() & g["start_half fare"].isna()]
    names = sorted(pool.state.unique())
    names = [s for s in names if pool[pool.state == s].unit.nunique() >= 5 and pool[(pool.state == s) & (pool[measure] > 0)].unit.nunique() >= 1]
    rng, out = np.random.default_rng(seed), []
    ts = pool.t.to_numpy()
    for _ in range(draws):
        picked = dict(zip(rng.choice(names, size=len(real), replace=False), real.to_numpy()))
        start = pool.state.map(picked)
        x = np.array([exposure(t, pd.Timestamp(s)) if pd.notna(s) else 0.0 for t, s in zip(ts, start)]) * pool[measure].to_numpy()
        out.append(Within(pool.assign(x=x), "log_count", "x", absorb=ABSORB, cluster="state").beta)
    return pd.DataFrame({"draw": range(draws), "estimate": out}), len(names)


def record(e, s):
    """Write the ledger row from the estimates and by-state tables."""
    def pick(measure, outcome="log_count", sample="all states", kind="free"):
        return e[(e.visitor_districts == measure) & (e.outcome_series == outcome) & (e.scheme == kind) & (e["sample"] == sample)].iloc[0]

    top, named, phones, half = pick("most visited fifth"), pick("named in the press"), pick("most visited fifth", "log_phones"), pick("most visited fifth", kind="half fare")
    signs = ", ".join(f"{r.state} {r.estimate:+.2f}" for r in s.itertuples())
    log_idea("free_bus_travel", "Free bus travel for women moves payments towards the districts people visit",
             f"{int(top.scheme_states)} states with a state-wide scheme, {int(top.visitor_districts_in_scheme_states)} visitor districts in them, against 734 district polygons", "2019 Q1 to 2026 Q3",
             "change in the gap in log transactions between a state's most visited fifth of districts and its other districts once travel is free (interval and p: clustered by state; placebo: the start dates given to states with no scheme)",
             top, "no signal",
             f"placebo dates in states with no scheme give {top.placebo_low:.2f} to {top.placebo_high:.2f} (p {top.p_placebo:.2f}); districts the press named as crowded {named.estimate:.3f} ({named.ci_low:.3f} to {named.ci_high:.3f}); "
             f"phones present {phones.estimate:.3f} ({phones.ci_low:.3f} to {phones.ci_high:.3f}); half-fare schemes {half.estimate:.3f}; by state the sign is mixed ({signs}); "
             "reports of crowded temples are not visible in the quarter's payments")


def main():
    g = panel()
    e, s = estimates(g), states(g)
    fake, pool = placebo(g)
    main_row = e[(e.visitor_districts == "most visited fifth") & (e.outcome_series == "log_count") & (e.scheme == "free") & (e["sample"] == "all states")].iloc[0]
    low, high = fake.estimate.quantile([0.025, 0.975])
    p_placebo = float((fake.estimate.abs() >= abs(main_row.estimate)).mean())
    e["placebo_low"], e["placebo_high"], e["p_placebo"] = np.nan, np.nan, np.nan
    e.loc[main_row.name, ["placebo_low", "placebo_high", "p_placebo"]] = low, high, p_placebo
    tables = {"estimates": e, "paths": paths(g), "states": s, "placebo": fake}
    save_tests("free_bus_travel", **tables)
    pd.set_option("display.width", 250)
    shown = ["estimate", "ci_low", "ci_high", "p", "p_wild", "n", "clusters", "scheme_states", "visitor_districts_in_scheme_states"]
    print(e[["scheme", "visitor_districts", "outcome_series", "sample"] + shown].round(4).to_string(index=False))
    print(s[["state", "began", "quarters_since", "districts", "estimate", "ci_low", "ci_high", "p"]].round(4).to_string(index=False))
    print(tables["paths"][["outcome_series", "quarters_from_start", "estimate", "ci_low", "ci_high", "p"]].round(4).to_string(index=False))
    print(f"placebo ({pool} states with no scheme): {low:.4f} to {high:.4f}; p {p_placebo:.3f}")
    record(e, s)
    return e, s, fake, main_row, low, high, p_placebo


if __name__ == "__main__":
    main()
