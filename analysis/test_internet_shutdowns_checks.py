"""Shutdowns without unrest, and what a shutdown does to connectivity: further checks.

The main shutdown estimate rests on Jammu and Kashmir and Manipur, where long shutdowns came
with unrest that would cut payments by itself. Three checks:
1. Outside those two states, days are split by the stated reason. Shutdowns ordered for an
   exam, a festival, an election or an official visit involve no unrest.
2. Speedtest runs on mobile networks should fall when mobile internet is cut. If they do, the
   trackers' dates measure real loss of connectivity.
3. The two long episodes, as a series against the rest of India, for the charts.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, change, pulse_panel, save_tests
from test_internet_shutdowns import LONG, panel

FOLDER = DATA / "internet_shutdowns"
UNREST = ["communal violence", "protests", "political instability", "conflict"]
PLANNED = ["exam cheating", "religious holiday/anniversary", "elections", "visits by government officials"]
GROUPS = {"planned": "exam, festival, election or official visit", "unrest": "violence, protest or conflict",
          "reactive": "after trouble began (other tracker)", "preventive": "precaution, reason not given (other tracker)", "other": "other or unknown"}


def days_by_reason():
    """District-quarter days of full shutdown by reason group; a day with several incidents takes the first group that applies."""
    i = pd.read_csv(FOLDER / "incidents.csv", parse_dates=["start_date"])
    places = pd.read_csv(FOLDER / "incident_districts.csv")
    use = i[i.kind.eq("full")].merge(places, on=["source", "source_id"], suffixes=("_incident", ""))
    use = use.loc[use.index.repeat(use.days_counted)]
    use["date"] = use.start_date + pd.to_timedelta(use.groupby(level=0).cumcount(), unit="D")
    access = use.source.eq("accessnow")
    flags = pd.DataFrame({"state": use.state, "district": use.district, "date": use.date,
                          "unrest": access & use.reason.isin(UNREST), "planned": access & use.reason.isin(PLANNED),
                          "reactive": ~access & use.reason.eq("reactive"), "preventive": ~access & use.reason.eq("preventive"), "any": True})
    day = flags.groupby(["state", "district", "date"], as_index=False).max()
    taken = pd.Series(False, index=day.index)
    for g in ["unrest", "planned", "reactive", "preventive"]:
        day[g] = day[g] & ~taken
        taken |= day[g]
    day["other"] = ~taken
    day["year"], day["quarter"] = day.date.dt.year, day.date.dt.quarter
    return day.groupby(["state", "district", "year", "quarter"], as_index=False)[list(GROUPS)].sum()


def reordered(d, y, xs, **kwargs):
    return pd.DataFrame([Within(d, y, [x, *[o for o in xs if o != x]], **kwargs).row(wild=True) for x in xs])


def main():
    key = ["state", "district", "year", "quarter"]
    d = panel().merge(days_by_reason(), how="left", on=key, validate="one_to_one")
    d[list(GROUPS)] = d[list(GROUPS)].fillna(0)
    assert (d[list(GROUPS)].sum(axis=1) == d.shutdown_days).all()
    d["state_t"] = d.state + "|" + d.t.astype(str)
    d["dy"], d["dv"] = change(d, "log_count", 1), change(d, "log_value", 1)
    for g in GROUPS:
        d["d_" + g] = change(d.assign(s=d[g] / d.days_in_quarter), "s", 1)
    rest = d[~d.state.isin(LONG)]

    # 1. By reason, outside Jammu and Kashmir and Manipur
    terms = ["d_" + g for g in GROUPS]
    rows = []
    for name, absorb in [("district and quarter", ("unit", "t")), ("district, and state by quarter", ("unit", "state_t"))]:
        for y in ("dy", "dv"):
            r = reordered(rest, y, terms, absorb=absorb).assign(compared_within=name, outcome={"dy": "log_count", "dv": "log_value"}[y])
            r["reason"] = r.term.str[2:].map(GROUPS)
            r["district_quarters"] = [int((rest[g] > 0).sum()) for g in GROUPS]
            r["district_days"] = [int(rest[g].sum()) for g in GROUPS]
            r["states"] = [rest[rest[g] > 0].state.nunique() for g in GROUPS]
            rows.append(r)
    by_reason = pd.concat(rows)

    # 2. Speedtest runs on mobile networks against the share of the quarter shut down
    o = pd.read_csv(DATA / "ookla_speedtest" / "district_quarter.csv").query("network == 'mobile'")
    o["log_tests"], o["log_devices"], o["log_download"] = np.log(o.tests.where(o.tests >= 50)), np.log(o.devices.where(o.tests >= 50)), np.log(o.download_mbps.where(o.tests >= 50))
    e = d.merge(o[key + ["log_tests", "log_devices", "log_download"]], how="left", on=key, validate="one_to_one")
    e["dx"] = change(e, "share", 1)
    e["dthrottle"] = change(e.assign(s=e.throttle_days / e.days_in_quarter), "s", 1)
    rows = []
    for y in ("log_tests", "log_devices", "log_download", "log_count"):
        e["dz"] = change(e, y, 1)
        for name, frame in [("all districts, 2019 onward", e[e.year >= 2019]), ("without Jammu and Kashmir and Manipur", e[(e.year >= 2019) & ~e.state.isin(LONG)])]:
            rows.append(Within(frame.dropna(subset=["log_tests"]), "dz", ["dx", "dthrottle"]).row(wild=True, sample=name, measure=y, regressor="full shutdown"))
            rows.append(Within(frame.dropna(subset=["log_tests"]), "dz", ["dthrottle", "dx"]).row(wild=True, sample=name, measure=y, regressor="speed restricted to 2G"))
    connectivity = pd.DataFrame(rows).drop(columns=["term", "outcome"])

    # 3. The two long episodes against the rest of India: transactions per registered user, state totals
    s = pulse_panel("state")
    sh = pd.read_csv(FOLDER / "state_quarter.csv")
    s = s.merge(sh[["state", "year", "quarter", "shutdown_share", "throttle_district_days", "pulse_districts", "days_in_quarter"]], on=["state", "year", "quarter"])
    s["throttle_share"] = s.throttle_district_days / (s.pulse_districts * s.days_in_quarter)
    others = s[~s.state.isin(LONG)].groupby("t")[["transaction_count", "registered_users"]].sum()
    rest_rate = others.transaction_count / others.registered_users
    episodes = s[s.state.isin(LONG)][["state", "year", "quarter", "t", "transaction_count", "registered_users", "shutdown_share", "throttle_share"]].copy()
    episodes["per_user"] = episodes.transaction_count / episodes.registered_users
    episodes["rest_of_india_per_user"] = episodes.t.map(rest_rate)
    episodes["relative"] = episodes.per_user / episodes.rest_of_india_per_user

    save_tests("internet_shutdowns_checks", by_reason=by_reason, connectivity=connectivity, episodes=episodes)
    show = ["estimate", "se", "p", "p_wild", "n", "clusters"]
    print(by_reason[["compared_within", "outcome", "reason", "district_quarters", "district_days", "states", *show]].round(3).to_string(index=False))
    print(connectivity[["measure", "sample", "regressor", *show]].round(3).to_string(index=False))
    print(episodes.query("(state == 'jammu and kashmir' and 2019 <= year <= 2021) or (state == 'manipur' and 2022 <= year <= 2025)")[["state", "year", "quarter", "shutdown_share", "throttle_share", "relative"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
