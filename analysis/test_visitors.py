"""Visitors and payments: do a district's transactions follow the people who come to it?

PhonePe counts a payment where it is made, so a district's count should rise when visitors
arrive and fall when they stay away. Five checks, each against the other districts of the same
state in the same quarter, on quarter-on-quarter growth in transactions:

1. Phones present. Ookla's open Speedtest data count the devices that ran a test in a district
   each quarter, visitors' phones included. If visitors drive payments, the link from devices to
   payments should be strong where a district lives off visitors and absent elsewhere.
2. Shocks. Five events that kept tourists away, listed before estimating: the hit should grow
   with how visitor-dependent a district is.
3. Gatherings. Fairs and pilgrimages that are not held in the same quarter every year (Kumbh,
   Medaram Jatara and others in data/mass_gatherings/events.csv): the host district in the
   event quarter against the same district in the same calendar quarter of other years.
4. Counted visitors. Where a shrine board publishes pilgrim counts, the year-on-year change in
   visitors against the year-on-year change in the host district's transactions over the season.
5. Tourist arrivals. The same for the yearly district counts of two state tourism departments
   (Kerala and Uttarakhand), which cover ordinary tourist districts and not only shrines.

Visitor dependence is places to stay per 100,000 residents (OpenStreetMap, prepare_osm_lodging.py).
It is a rough measure: volunteers map tourist areas and Kerala more fully than the rest.
"""

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from predictors import DATA, Within, change, holdout_tests, log_idea, pulse_panel, save_tests

BANDS = [(0.0, 0.8, "bottom 80%"), (0.8, 0.9, "80th to 90th"), (0.9, 0.95, "90th to 95th"), (0.95, 1.01, "top 5%")]
SHOCKS = [("jammu and kashmir", 2025, 2, "attack on tourists at Pahalgam, 22 April 2025"), ("himachal pradesh", 2023, 3, "floods and road closures, July-August 2023"),
          ("sikkim", 2023, 4, "Teesta flood, 4 October 2023"), ("kerala", 2024, 3, "Wayanad landslide, 30 July 2024"), ("uttarakhand", 2023, 1, "Joshimath subsidence, January 2023")]
MIN_DEVICES = 20  # a quarter with fewer devices is too thin to give a growth rate
EXAMPLES = {"himachal pradesh|Kullu": "Kullu", "uttarakhand|Rudraprayag": "Rudraprayag", "tamil nadu|The Nilgiris": "The Nilgiris"}  # three tourist districts drawn in the report


def districts():
    """Pulse districts by quarter with visitor dependence and phones present."""
    d = pulse_panel("district")
    lodging = pd.read_csv(DATA / "osm_lodging" / "district.csv")[["state", "district", "polygon_name", "lodging"]]
    people = pd.read_csv(DATA / "population" / "india_district_census_2011.csv")[["state", "district", "population_2011"]]
    phones = pd.read_csv(DATA / "ookla_speedtest" / "district_quarter.csv").query("network == 'mobile'")[["state", "district", "year", "quarter", "devices"]]
    d = d.merge(lodging, on=["state", "district"]).merge(people, on=["state", "district"], how="left").merge(phones, on=["state", "district", "year", "quarter"], how="left")
    return d


def areas():
    """One row per district polygon and quarter: a district created after 2021 is added to its parent, because the two share a polygon."""
    d = districts()
    d["area"] = d.state + "|" + d.polygon_name
    g = d.groupby(["state", "area", "year", "quarter", "t"], as_index=False).agg(count=("transaction_count", "sum"), devices=("devices", "first"), lodging=("lodging", "first"),
                                                                                  people=("population_2011", lambda s: s.sum(min_count=1)))
    g = g.rename(columns={"area": "unit"}).sort_values(["unit", "t"], ignore_index=True)
    g["log_count"], g["log_phones"] = np.log(g["count"]), np.log(g.devices.where(g.devices >= MIN_DEVICES))
    g["per_100k"] = g.lodging / g.people * 1e5
    g["dependence"] = np.log1p(g.per_100k)
    rank = g.drop_duplicates("unit").set_index("unit").per_100k.rank(pct=True)
    g["rank"] = g.unit.map(rank)
    g["band"] = ""
    for low, high, name in BANDS:
        g.loc[(g["rank"] > low) & (g["rank"] <= high), "band"] = name
    g["dy"], g["dy4"] = change(g, "log_count", 1), change(g, "log_count", 4)
    g["dx"], g["dx4"] = change(g, "log_phones", 1), change(g, "log_phones", 4)
    g["st"], g["us"] = g.state + "|" + g.t.astype(str), g.unit + "|" + g.quarter.astype(str)
    return g


def phones_by_dependence(g, first=2022):
    """Elasticity of transactions to phones present, by how visitor-dependent the area is."""
    rows = []
    h = g[g.year >= first]
    groups = [("all areas", h)] + [(name, h[h.band.eq(name)]) for _, _, name in BANDS] + [("top 20%", h[h["rank"] > 0.8])]
    for name, part in groups:
        for y, x, absorb, how in (("dy", "dx", ("st",), "quarter on quarter"), ("dy", "dx", ("st", "us"), "quarter on quarter, own seasonal pattern removed"), ("dy4", "dx4", ("st",), "year on year")):
            s = part.dropna(subset=[y, x])
            s = s[s.groupby("st").unit.transform("size") > 1]
            row = Within(s, y, x, absorb=absorb, cluster="state").row(wild=name in ("top 5%", "top 20%", "bottom 80%"))
            rows.append({"areas_group": name, "change": how, **row, "areas": s.unit.nunique(), "median_places_to_stay_per_100k": part.drop_duplicates("unit").per_100k.median()})
    return pd.DataFrame(rows)


def phones_examples(g, first=2022):
    """Three tourist districts quarter by quarter, for the report's chart: growth in phones present and in transactions, each less the state's average that quarter."""
    h = g[g.year >= first].dropna(subset=["dy", "dx"])
    h = h[h.groupby("st").unit.transform("size") > 1].copy()
    for column in ("dy", "dx"):
        h[column] = h[column] - h.groupby("st")[column].transform("mean")
    h = h[h.unit.isin(EXAMPLES)].assign(name=lambda x: x.unit.map(EXAMPLES))
    return h.rename(columns={"dx": "phones_growth_against_state", "dy": "transaction_growth_against_state", "per_100k": "places_to_stay_per_100k"})[
        ["name", "unit", "year", "quarter", "phones_growth_against_state", "transaction_growth_against_state", "devices", "places_to_stay_per_100k"]]


def phones_checks(g, first=2022):
    """Is the result an artefact of where OpenStreetMap is mapped most fully, and does it hold as a gradient?

    Kerala, Goa and Himachal Pradesh are mapped far more fully than other states, so the top fifth is
    refitted without them and again as the top fifth of each state's own areas. The interaction rows
    use every area: how much the elasticity rises per log point of places to stay per resident.
    """
    h = g[g.year >= first].copy()
    one = g.drop_duplicates("unit").set_index("unit")
    h["rank_in_state"] = h.unit.map(one.groupby("state").per_100k.rank(pct=True))
    top = h["rank"] > 0.8
    groups = [("top 20%, without Kerala", h[top & h.state.ne("kerala")]), ("top 20%, without Kerala, Goa and Himachal Pradesh", h[top & ~h.state.isin(["kerala", "goa", "himachal pradesh"])]),
              ("top fifth of each state's areas", h[h.rank_in_state > 0.8]), ("the rest of each state's areas", h[h.rank_in_state <= 0.8])]
    rows = []
    for name, part in groups:
        s = part.dropna(subset=["dy", "dx"])
        s = s[s.groupby("st").unit.transform("size") > 1]
        rows.append({"check": name, "change": "quarter on quarter", **Within(s, "dy", "dx", absorb=("st",), cluster="state").row(wild=False), "areas": s.unit.nunique()})
    for y, x, how in (("dy", "dx", "quarter on quarter"), ("dy4", "dx4", "year on year")):
        s = h.dropna(subset=[y, x, "dependence"]).copy()
        s["gradient"] = s[x] * (s.dependence - s.dependence.mean())
        rows.append({"check": "rise in the elasticity per log point of visitor dependence, all areas", "change": how, **Within(s, y, ["gradient", x], absorb=("st",), cluster="state").row(wild=True), "areas": s.unit.nunique()})
    return pd.DataFrame(rows)


def phones_later_years(g):
    """A rule fitted on the two years before, scored on each later year, by band."""
    out = []
    for k, how in ((1, "quarter on quarter"), (4, "year on year")):
        for name, mask in (("all areas", g["rank"].notna()), ("bottom 80%", g["rank"] <= 0.8), ("top 20%", g["rank"] > 0.8), ("top 10%", g["rank"] > 0.9), ("top 5%", g["rank"] > 0.95)):
            out.append(holdout_tests(g, ["log_phones"], k=k, group="state_t", years=(2023, 2024, 2025, 2026), rows=(mask & (g.year >= 2021)).to_numpy(), window=2, areas_group=name, change=how))
    return pd.concat(out, ignore_index=True)


def shocks(g, first=2022, draws=2000, seed=3):
    """Hit to each district in a shock quarter against its usual gap to the state that calendar quarter, related to visitor dependence.

    The pooled slope is compared with what the same states give when each shock is moved to another
    year (same calendar quarter): with five states, that placebo spread is the honest yardstick.
    """
    h = g[(g.year >= first) & g.state.isin([s for s, *_ in SHOCKS])].dropna(subset=["dy", "dependence"]).copy()
    h["gap"] = h.dy - h.groupby("st").dy.transform("mean")

    def surprise(state, year, quarter):
        s = h[(h.state == state) & (h.quarter == quarter)]
        usual = s[s.year != year].groupby("unit").gap.mean()
        t = s[s.year == year].set_index("unit")
        return pd.DataFrame({"state": state, "surprise": t.gap - usual, "dependence": t.dependence}).dropna()

    def slope(frames):
        t = pd.concat(frames)
        x, y = t.dependence - t.groupby("state").dependence.transform("mean"), t.surprise - t.groupby("state").surprise.transform("mean")
        return float((x * y).sum() / (x**2).sum())

    rows, real = [], []
    for state, year, quarter, what in SHOCKS:
        t = surprise(state, year, quarter)
        real.append(t)
        top = t.sort_values("dependence").tail(max(1, len(t) // 5))
        rows.append({"shock": what, "state": state, "year": year, "quarter": quarter, "districts": len(t), "slope_on_log_dependence": slope([t]),
                     "correlation": np.corrcoef(t.dependence, t.surprise)[0, 1], "surprise_most_dependent_fifth": top.surprise.mean(), "surprise_rest": t.drop(top.index).surprise.mean()})
    pooled = slope(real)
    years = sorted(h.year.unique())
    rng, fake = np.random.default_rng(seed), []
    for _ in range(draws):
        frames = [surprise(state, rng.choice([y for y in years if y != year and len(h[(h.state == state) & (h.year == y) & (h.quarter == quarter)])]), quarter) for state, year, quarter, _ in SHOCKS]
        fake.append(slope(frames))
    fake = np.array(fake)
    rows.append({"shock": "all five, pooled within state", "districts": sum(len(t) for t in real), "slope_on_log_dependence": pooled, "placebo_low": np.quantile(fake, 0.025), "placebo_high": np.quantile(fake, 0.975),
                 "p_placebo": float((np.abs(fake) >= abs(pooled)).mean()), "note": f"placebo: each shock moved to another year, {draws} draws"})
    return pd.DataFrame(rows)


PERIODIC = ("Kumbh", "Medaram", "Pushkara", "Urs")  # kinds of gathering that do not fall in the same quarter every year
COUNTED = {  # site: (host districts, calendar quarters of its season, first year whose count is a full season, last such year)
    "Mata Vaishno Devi": (["reasi district"], (1, 2, 3, 4), 2018, 2025),
    "Amarnath Yatra": (["anantnag district", "ganderbal district"], (3,), 2018, 2026),
    "Kedarnath": (["rudraprayag district"], (2, 3), 2018, 2026),
    "Statue of Unity": (["narmada district"], (1, 2, 3, 4), 2019, 2024),
}
SECONDARY = {  # counts the compiler marked as less reliable: tourism-department city totals and short or partly conflicting series
    "Ayodhya (all tourist visits)": (["ayodhya district"], (1, 2, 3, 4), 2021, 2024),
    "Badrinath": (["chamoli district"], (2, 3), 2018, 2022),
    "Sabarimala": (["pathanamthitta district"], (4,), 2022, 2025),
}


def hosts(first=2018):
    """Pulse districts by quarter with growth on the previous quarter measured against the state's other districts."""
    d = districts()
    d = d[d.year >= first].copy()
    d["dy"] = change(d, "log_count", 1)
    d["gap"] = d.dy - d.groupby(["state", "t"]).dy.transform("mean")
    return d


def calendar():
    e = pd.read_csv(DATA / "mass_gatherings" / "events.csv").dropna(subset=["start_date"])
    e = e[e.event.str.contains("|".join(PERIODIC))].copy()
    when = pd.to_datetime(e.start_date)
    e["year"], e["quarter"] = when.dt.year, when.dt.quarter
    # The Ajmer Urs fell in January-March every year to January 2025 (several dates are missing from the calendar),
    # so those quarters have no year without it. It reached October-December for the first time in December 2025.
    e = e[~(e.event.str.contains("Urs") & e.quarter.eq(1))]
    return e.rename(columns={"pulse_state": "host_state"})[["event", "host_state", "pulse_district", "year", "quarter", "attendance", "attendance_basis"]]


def gatherings(d, draws=20000, seed=7):
    """The host district in the event quarter against the same district in the same calendar quarter of years without the event.

    Both are growth on the previous quarter, against the state. `after` is the same comparison one
    quarter later, where a visit-driven rise should be given back. The placebo repeats the
    calculation with each event moved to one of the host's own years without one.
    """
    e = calendar()
    rows, pools = [], []
    for ev in e.itertuples():
        s = d[(d.state == ev.host_state) & (d.district == ev.pulse_district)].dropna(subset=["gap"])
        held = set(e[(e.host_state == ev.host_state) & (e.pulse_district == ev.pulse_district) & (e.quarter == ev.quarter)].year)
        same = s[s.quarter == ev.quarter]
        hit, quiet = same[same.year == ev.year].gap, same[~same.year.isin(held)]
        if hit.empty or len(quiet) < 3:
            continue
        next_quarter, carry = ev.quarter % 4 + 1, int(ev.quarter == 4)
        later = s[s.quarter == next_quarter]
        after, quiet_after = later[later.year == ev.year + carry].gap, later[~later.year.isin({y + carry for y in held})].gap
        people = s.population_2011.iloc[0]
        rows.append({"event": ev.event, "state": ev.host_state, "district": ev.pulse_district, "year": ev.year, "quarter": ev.quarter, "attendance": ev.attendance, "attendance_basis": ev.attendance_basis,
                     "attendance_per_resident": ev.attendance / people, "lift": hit.iloc[0] - quiet.gap.mean(), "quiet_years": len(quiet), "sd_quiet_years": quiet.gap.std(),
                     "after": after.iloc[0] - quiet_after.mean() if len(after) and len(quiet_after) >= 3 else np.nan})
        pools.append(np.array([g - quiet.gap[quiet.year != y].mean() for y, g in zip(quiet.year, quiet.gap)]))
    t = pd.DataFrame(rows)
    rng = np.random.default_rng(seed)

    def summary(name, mask):
        part, pool = t[mask], [pools[i] for i in np.flatnonzero(mask)]
        fake = np.mean([rng.choice(q, size=draws) for q in pool], axis=0)
        return {"group": name, "events": len(part), "host_districts": part.district.nunique(), "mean_lift": part.lift.mean(), "median_lift": part.lift.median(), "share_positive": (part.lift > 0).mean(),
                "placebo_low": np.quantile(fake, 0.025), "placebo_high": np.quantile(fake, 0.975), "p_placebo": float((np.abs(fake) >= abs(part.lift.mean())).mean()), "mean_after": part.after.mean()}

    large, crowd = (t.attendance >= 1e6).to_numpy(), t.attendance_per_resident.to_numpy()
    groups = [("all dated periodic gatherings", np.ones(len(t), bool)), ("reported attendance of a million or more", large), ("smaller or no figure", ~large),
              ("a million or more, 2018 to 2023", large & (t.year <= 2023).to_numpy()), ("a million or more, 2024 to 2026", large & (t.year >= 2024).to_numpy()),
              ("attendance above the district's population", crowd > 1), ("attendance below the district's population", crowd <= 1)]
    out = pd.DataFrame([summary(name, mask) for name, mask in groups if mask.sum()])
    counted = t.dropna(subset=["attendance_per_resident"])
    out["rank_correlation_of_lift_with_attendance_per_resident"], out["rank_correlation_p"] = spearmanr(counted.attendance_per_resident, counted.lift)
    out["events_with_a_figure"] = len(counted)
    return t, out


def counted_visitors(d, sites, label, draws=20000, seed=11):
    """Year-on-year change in a site's counted visitors against the change in its host district's transactions over the site's season.

    The outcome is the change in log transactions summed over the season's quarters, minus the same
    for the whole state. Each site keeps its own average (a site effect), so the slope compares a
    site's good years with its own poor ones. With a handful of sites the yardstick is a
    permutation: the visitor changes are shuffled across years within each site.
    """
    counts = pd.read_csv(DATA / "mass_gatherings" / "pilgrim_counts.csv")
    counts = counts[counts.month.isna() & counts.visitors.gt(0)]
    rows = []
    for site, (districts_, quarters, first, last) in sites.items():
        v = counts[counts.site.eq(site) & counts.year.between(first, last)].drop_duplicates("year", keep="last").set_index("year").visitors
        for name in districts_:
            s = d[d.district.eq(name) & d.quarter.isin(quarters)]
            state = d[d.state.eq(s.state.iloc[0]) & d.quarter.isin(quarters)]
            full = s.groupby("year").quarter.nunique().eq(len(quarters))
            own, whole = np.log(s.groupby("year").transaction_count.sum()[full]), np.log(state.groupby("year").transaction_count.sum())
            for year in v.index:
                if year - 1 in v.index and year in own.index and year - 1 in own.index:
                    rows.append({"site": site, "district": name, "year": year, "visitors": v[year], "change_in_log_visitors": np.log(v[year] / v[year - 1]),
                                 "change_in_log_transactions_against_state": (own[year] - own[year - 1]) - (whole[year] - whole[year - 1])})
    t = pd.DataFrame(rows).assign(sites=label)
    rng = np.random.default_rng(seed)

    def slope(frame, x):
        key = frame.site + frame.district
        xc, yc = x - x.groupby(key).transform("mean"), frame.change_in_log_transactions_against_state - frame.change_in_log_transactions_against_state.groupby(key).transform("mean")
        return float((xc * yc).sum() / (xc**2).sum()), float(np.corrcoef(xc, yc)[0, 1])

    out = []
    for name, part in (("all years", t), ("2023 onward", t[t.year >= 2023])):
        part = part[part.groupby(["site", "district"]).year.transform("size") > 1].reset_index(drop=True)
        if part.empty:
            continue
        b, r = slope(part, part.change_in_log_visitors)
        fake = np.array([slope(part, part.groupby(["site", "district"]).change_in_log_visitors.transform(lambda s: rng.permutation(s.to_numpy())))[0] for _ in range(draws // 10)])
        out.append({"sites": label, "years": name, "site_years": len(part), "hosts": part.district.nunique(), "elasticity": b, "correlation": r, "placebo_low": np.quantile(fake, 0.025),
                    "placebo_high": np.quantile(fake, 0.975), "p_permutation": float((np.abs(fake) >= abs(b)).mean())})
    return t, pd.DataFrame(out)


def arrivals(d, draws=5000, seed=13):
    """Year-on-year change in a district's counted tourist visits against the change in its transactions that year.

    State tourism departments count domestic and foreign visits by district: Kerala for 2017-2025 and
    Uttarakhand, by destination, for 2017-2024. Both changes are in logs over calendar years, and
    districts are compared within a state and year. With two states the yardstick is a permutation:
    the visit changes are shuffled among the districts of a state within each year.
    """
    v = pd.read_csv(DATA / "tourism_arrivals" / "district_period.csv")
    v = v[v.month.isna() & v.state.isin(["Kerala", "Uttarakhand"])]
    v = v.assign(state=v.state.str.lower(), visits=v.domestic_visits.fillna(0) + v.foreign_visits.fillna(0)).groupby(["state", "pulse_district", "year"], as_index=False).visits.sum()
    y = d[d.groupby(["state", "district", "year"]).quarter.transform("nunique").eq(4)].groupby(["state", "district", "year"], as_index=False).transaction_count.sum()
    t = v.merge(y, left_on=["state", "pulse_district", "year"], right_on=["state", "district", "year"]).sort_values(["state", "district", "year"])
    by = t.groupby(["state", "district"])
    t["dx"], t["dy"], t["gap"] = np.log(t.visits) - np.log(by.visits.shift(1)), np.log(t.transaction_count) - np.log(by.transaction_count.shift(1)), t.year - by.year.shift(1)
    t = t[t.gap.eq(1) & np.isfinite(t.dx)].dropna(subset=["dx", "dy"])
    rng = np.random.default_rng(seed)

    def slope(frame, x):
        key = [frame.state, frame.year]
        xc, yc = x - x.groupby(key).transform("mean"), frame.dy - frame.dy.groupby(key).transform("mean")
        return float((xc * yc).sum() / (xc**2).sum()), float(np.corrcoef(xc, yc)[0, 1])

    out = []
    for name, part in (("all years", t), ("2020 to 2022", t[t.year.between(2020, 2022)]), ("2023 onward", t[t.year >= 2023]), ("2023 onward, Kerala", t[(t.year >= 2023) & t.state.eq("kerala")]),
                       ("2023 onward, Uttarakhand", t[(t.year >= 2023) & t.state.eq("uttarakhand")])):
        part = part.reset_index(drop=True)
        b, r = slope(part, part.dx)
        fake = np.array([slope(part, part.groupby(["state", "year"]).dx.transform(lambda s: rng.permutation(s.to_numpy())))[0] for _ in range(draws)])
        out.append({"years": name, "district_years": len(part), "districts": part.district.nunique(), "elasticity": b, "correlation": r, "placebo_low": np.quantile(fake, 0.025), "placebo_high": np.quantile(fake, 0.975),
                    "p_permutation": float((np.abs(fake) >= abs(b)).mean())})
    return t[["state", "district", "year", "visits", "transaction_count", "dx", "dy"]], pd.DataFrame(out)


def main():
    g = areas()
    tables = {"phones_by_dependence": phones_by_dependence(g), "phones_checks": phones_checks(g), "phones_later_years": phones_later_years(g), "shocks": shocks(g), "phones_examples": phones_examples(g)}
    d = hosts()
    tables["gatherings"], tables["gatherings_summary"] = gatherings(d)
    primary, primary_fit = counted_visitors(d, COUNTED, "four series with registered or ticketed counts")
    secondary, secondary_fit = counted_visitors(d, {**COUNTED, **SECONDARY}, "with three less reliable series added")
    tables["counted_visitors"], tables["counted_visitors_fit"] = secondary.assign(primary=secondary.site.isin(COUNTED)), pd.concat([primary_fit, secondary_fit], ignore_index=True)
    tables["arrivals_fit"] = arrivals(d)[1]  # estimates only: the district figures are in data/tourism_arrivals
    save_tests("visitors", **tables)
    by, later, fairs, counted = tables["phones_by_dependence"], tables["phones_later_years"], tables["gatherings_summary"].set_index("group"), tables["counted_visitors_fit"]
    main_row = by[by.areas_group.eq("top 20%") & by.change.eq("quarter on quarter")].iloc[0]
    rest = by[by.areas_group.eq("bottom 80%") & by.change.eq("quarter on quarter")].iloc[0]
    held = later[later.areas_group.eq("top 20%") & later.change.eq("quarter on quarter") & later.year.eq("pooled")].iloc[0]
    big, recent = fairs.loc["reported attendance of a million or more"], counted[counted.years.eq("2023 onward")].iloc[0]
    log_idea("visitors", "A district's payments follow the visitors present in it", "734 district polygons; 14 host districts of gatherings; 5 hosts of counted pilgrimages", "2019 Q1 to 2026 Q3",
             "quarter-on-quarter change in log count on the change in log phones present (Speedtest devices), most visitor-dependent fifth of areas, state-by-quarter effects", main_row, "promising",
             note=(f"elasticity {rest.estimate:.3f} in the other four fifths; gatherings of a million or more lift the host {100 * np.expm1(big.mean_lift):.0f}% in the quarter (placebo p {big.p_placebo:.3f}, {int(big.events)} events in "
                   f"{int(big.host_districts)} districts, carried by Kumbh and Medaram); counted pilgrims 2023 on: elasticity {recent.elasticity:.2f}, permutation p {recent.p_permutation:.2f}; no year-on-year gain from phones in later years, and yearly tourist counts by district in Kerala and Uttarakhand show nothing"),
             holdout_r2=held.r2_oos)
    pd.set_option("display.width", 250)
    print(tables["gatherings"].drop(columns=["attendance_basis"]).round(3).to_string(index=False))
    print(tables["gatherings_summary"].round(3).to_string(index=False))
    print(tables["counted_visitors"].round(3).to_string(index=False))
    print(tables["counted_visitors_fit"].round(3).to_string(index=False))
    print(tables["arrivals_fit"].round(3).to_string(index=False))
    t = tables["phones_by_dependence"]
    print(t[["areas_group", "change", "estimate", "ci_low", "ci_high", "p", "p_wild", "partial_r2", "n", "areas"]].round(4).to_string(index=False))
    l = tables["phones_later_years"]
    print(l[l.year.eq("pooled")][["areas_group", "change", "n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high", "states_improved", "states"]].round(3).to_string(index=False))
    print(tables["shocks"].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
