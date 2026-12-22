"""What does a crowd leave behind in a district's payments?

`test_visitors.py` found that the largest gatherings lift the host district's transactions in the
quarter they are held. Two readings are possible. If the lift is visitors paying while they are
there, it should vanish when they leave, and the district's registered users and registered
merchants should not move. If a gathering brings lasting adoption (stallholders taking up QR
codes and keeping them), the district should stay above its old path and merchants should jump.

For each gathering whose reported attendance exceeds the host district's population, the host's
level against the average district of its state is followed from the quarter before the event
to three quarters after it, and set against the same district's path over the same calendar
quarters in years without a gathering.

Tables written:
  paths        every gathering, series and quarter: the host's level against its quiet years
  summary      the average path over gatherings, with the range that quiet years alone produce
  per_visitor  extra PhonePe transactions in the event quarter per 100 reported attendees
"""
import numpy as np
import pandas as pd

import test_visitors as visitors
from predictors import log_idea, save_tests

SERIES = {"transaction_count": "transactions", "registered_users": "registered users", "registered_merchants": "registered merchants"}
HORIZON = 3


def levels():
    """Each Pulse district's log level against the mean district of its state that quarter."""
    d = visitors.districts()
    for column in SERIES:
        log = np.log(d[column].where(d[column] > 0))
        d[f"gap_{column}"] = log - log.groupby([d.state, d.t]).transform("mean")
    return d


def large_gatherings(d):
    table, _ = visitors.gatherings(visitors.hosts())
    return table[table.attendance_per_resident > 1].reset_index(drop=True)


def path(s, column, start):
    """Level from the quarter before `start` to HORIZON quarters after, relative to the quarter before."""
    base = s[f"gap_{column}"].get(start - 1)
    return np.array([s[f"gap_{column}"].get(start + k, np.nan) - base if base is not None else np.nan for k in range(HORIZON + 1)])


def paths(d, events):
    held = {(e.state, e.district): set() for e in events.itertuples()}
    for e in visitors.calendar().itertuples():
        if (e.host_state, e.pulse_district) in held:
            held[(e.host_state, e.pulse_district)].add(e.year * 4 + e.quarter - 1)
    rows, pools = [], {}
    for e in events.itertuples():
        s = d[(d.state == e.state) & (d.district == e.district)].set_index("t")
        start, busy = e.year * 4 + e.quarter - 1, held[(e.state, e.district)]
        quiet_starts = [t for t in s.index if t % 4 == start % 4 and t - 1 in s.index and not any(t - 1 <= b <= t + HORIZON for b in busy)]
        for column, name in SERIES.items():
            quiet = np.array([path(s, column, t) for t in quiet_starts])
            real = path(s, column, start) - np.nanmean(quiet, axis=0)
            pools[(e.Index, column)] = np.array([row - np.nanmean(np.delete(quiet, i, axis=0), axis=0) for i, row in enumerate(quiet)])
            for k in range(HORIZON + 1):
                rows.append({"event": e.event, "district": e.district, "year": e.year, "quarter": e.quarter, "series": name, "quarters_after": k, "level_against_quiet_years": real[k], "quiet_years": len(quiet_starts)})
    return pd.DataFrame(rows), pools


def summary(p, pools, events, draws=20000, seed=17):
    rng = np.random.default_rng(seed)
    rows = []
    groups = [("all seven gatherings", np.ones(len(events), bool)), ("2018 to 2023", (events.year <= 2023).to_numpy()), ("2024 to 2026", (events.year >= 2024).to_numpy())]
    for group, mask in groups:
        picked = events[mask]
        for column, name in SERIES.items():
            for k in range(HORIZON + 1):
                part = p[p.event.isin(picked.event) & p.series.eq(name) & p.quarters_after.eq(k)].level_against_quiet_years.dropna()
                fake = np.nanmean([rng.choice(pools[(i, column)][:, k], size=draws) for i in picked.index], axis=0)
                rows.append({"gatherings": group, "series": name, "quarters_after": k, "events": len(part), "mean_level": part.mean(), "median_level": part.median(), "share_above_zero": (part > 0).mean(),
                             "quiet_years_low": np.nanquantile(fake, 0.025), "quiet_years_high": np.nanquantile(fake, 0.975), "p_quiet_years": float((np.abs(fake) >= abs(part.mean())).mean())})
    return pd.DataFrame(rows)


def per_visitor(d, p, events):
    lift = p[p.series.eq("transactions") & p.quarters_after.eq(0)].set_index(["event", "district"]).level_against_quiet_years
    rows = []
    for e in events.itertuples():
        count = d[(d.state == e.state) & (d.district == e.district) & (d.year == e.year) & (d.quarter == e.quarter)].transaction_count.iloc[0]
        extra = count * (1 - np.exp(-lift[(e.event, e.district)]))
        rows.append({"event": e.event, "district": e.district, "year": e.year, "quarter": e.quarter, "reported_attendance": e.attendance, "attendance_basis": e.attendance_basis, "transactions_in_the_quarter": count,
                     "lift_in_logs": lift[(e.event, e.district)], "extra_transactions": extra, "extra_transactions_per_100_attendees": 100 * extra / e.attendance})
    return pd.DataFrame(rows)


def main():
    d = levels()
    events = large_gatherings(d)
    p, pools = paths(d, events)
    tables = {"paths": p, "summary": summary(p, pools, events), "per_visitor": per_visitor(d, p, events)}
    save_tests("crowd_footprint", **tables)
    wide = p.pivot_table(index=["event", "series"], columns="quarters_after", values="level_against_quiet_years", sort=False)
    print(wide.round(3).to_string())
    s = tables["summary"]
    print(s.round(3).to_string(index=False))
    print(tables["per_visitor"].round(3).to_string(index=False))
    pick = lambda series, k, group="all seven gatherings": s[(s.gatherings == group) & (s.series == series) & (s.quarters_after == k)].iloc[0]
    during, recent, early = pick("transactions", 0), pick("transactions", 1, "2024 to 2026"), pick("transactions", 1, "2018 to 2023")
    users, merchants = pick("registered users", 0, "2024 to 2026"), pick("registered merchants", 0, "2024 to 2026")
    row = {"estimate": recent.mean_level, "ci_low": recent.quiet_years_low, "ci_high": recent.quiet_years_high, "p": recent.p_quiet_years, "n": int(recent.events), "clusters": events[events.year >= 2024].district.nunique()}
    log_idea("crowd_footprint", "A crowd lifts a district's payments while it is there and, in recent gatherings, leaves nothing behind", "3 host districts of the 7 gatherings larger than the district's population",
             "2019 Q1 to 2026 Q3", "2024-2026 gatherings: the host's transactions one quarter after, against its own quiet years, in logs (the interval is the range quiet years alone produce)", row, "promising",
             f"in the quarter of the gathering transactions are {during.mean_level:.3f} above the quiet-year path (all seven; quiet years alone give {during.quiet_years_low:.3f} to {during.quiet_years_high:.3f}); in the 2024-2026 "
             f"gatherings registered users ({users.mean_level:.3f}) and merchants ({merchants.mean_level:.3f}) do not move; the 2019-2021 hosts stayed higher a quarter later ({early.mean_level:.3f}, p {early.p_quiet_years:.2f}), "
             "but their quiet years include the pandemic and the start of the merchant series; three host districts only")

if __name__ == "__main__":
    main()
