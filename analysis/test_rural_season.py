"""The monsoon stall: do rural districts' transactions slow every July to September?

A district's rural share is the share of its 2011 population living in villages. The outcome is
the quarter-on-quarter change in log transactions, compared with the other districts of the same
state in the same quarter. Nothing here is fitted on past payments: the predictor is the rural
share times the calendar quarter, both known in advance.

Tables written:
  by_quarter   within-state slope of growth on rural share for every quarter since 2018
  pooled       the July-September slope against the district's other quarters, by period, and
               the slope on normal seasonal rain: how much rainier a quarter normally is than the
               one before (1991 to 2017 mean), alone and beside rural share
  later_years  seasonal slopes fitted on earlier years, scored on each later year
  bands        median growth by calendar quarter for four bands of rural share
  traits       what else goes with a deeper July-September dip, alone and next to rural share
  rain_checks  the normal-rain slope from two rain sources, and whether Tamil Nadu's rural
               districts stall in October-December, when its rain falls
               and whether a wetter July-September than usual deepens that year's stall
  state_profiles  normal rain and the rural slope by calendar quarter in three states
  halves       each state's more rural half of districts against its less rural half
  robustness   the 2024-26 slope with each state left out, beside how far PhonePe had spread,
               and against rural shares shuffled within each state
  checks       the same seasonal slopes for phones running speed tests, for payment categories
               by state, and for all-app UPI by state and month and, for 2026, by district and
               month (NPCI figures for every UPI app, not PhonePe data)
"""
import numpy as np
import pandas as pd

from predictors import (DATA, Within, capped_change, census_clusters, change, cluster_panel, holdout_tests, leave_one_state_out, log_idea, match_districts,
                        pulse_panel, save_tests, state_key)

BANDS = ([0, 0.5, 0.75, 0.9, 1.0], ["under 50% rural", "50 to 75%", "75 to 90%", "over 90% rural"])
PERIODS = (("2019 to 2026", 2019, 2026), ("2019 to 2021", 2019, 2021), ("2022 to 2023", 2022, 2023), ("2024 to 2026", 2024, 2026))
DROPPED_CROPS = ["total foodgrain", "oilseeds total", "pulses total"]


def census():
    codes, pulse = census_clusters()
    c = pd.read_csv(DATA / "census2011_districts" / "district.csv")
    c["cluster"] = c.census2011_code.map(codes)
    return c.dropna(subset=["cluster"]), codes, pulse


def area_traits():
    """One row per census area: rural share and the traits that could explain a seasonal dip."""
    c, codes, pulse = census()
    g = c.groupby("cluster")[["population_total", "population_rural", "cultivators", "agricultural_labourers", "workers_total", "st_population", "literates"]].sum()
    t = pd.DataFrame({"rural": g.population_rural / g.population_total, "cultivators": g.cultivators / g.workers_total, "farm_labourers": g.agricultural_labourers / g.workers_total,
                      "tribal": g.st_population / g.population_total, "literacy": g.literates / g.population_total})
    r = pd.read_csv(DATA / "census2011_religion" / "district.csv")
    r = r.assign(cluster=r.census2011_code.map(codes)).dropna(subset=["cluster"]).groupby("cluster")[["population_total", "hindu"]].sum()
    t["hindu"] = r.hindu / r.population_total
    a = pd.read_csv(DATA / "des_crops_apy" / "district_crop_season_year.csv")
    a = a[a.agri_year_start.between(2013, 2017) & ~a.crop.isin(DROPPED_CROPS)].merge(pd.read_csv(DATA / "des_crops_apy" / "pulse_district_match.csv"), on=["state", "district"])
    a = a.assign(cluster=(a.pulse_state + "|" + a.pulse_district).map(pulse)).dropna(subset=["cluster"])
    area = a.groupby("cluster").area_ha.sum()
    t["monsoon_crop_share"] = a[a.season.isin(["kharif", "autumn"])].groupby("cluster").area_ha.sum() / area
    t["winter_crop_share"] = a[a.season.isin(["rabi", "winter"])].groupby("cluster").area_ha.sum() / area
    for crop, name in (("rice", "rice_share"), ("wheat", "wheat_share"), ("sugarcane", "sugarcane_share")):
        t[name] = a[a.crop.eq(crop)].groupby("cluster").area_ha.sum().reindex(area.index).fillna(0) / area
    rain = pd.read_csv(DATA / "chirps_rainfall" / "india_district_month_v3p0.csv.gz")
    rain = rain.assign(cluster=(rain.state + "|" + rain.district).map(pulse)).dropna(subset=["cluster"])
    normal = rain[rain.year.between(1991, 2017)].groupby(["cluster", "month"]).rain_mm.mean().unstack()
    t["normal_monsoon_rain_m"] = normal[[7, 8, 9]].sum(axis=1) / 1000
    works = pd.read_csv(DATA / "mgnrega_employment" / "india_district_fy.csv")
    works = works.assign(cluster=(works.state + "|" + works.district).map(pulse)).dropna(subset=["cluster"])
    t["public_works_days_per_rural_person"] = works[works.fy_start.between(2018, 2022)].groupby("cluster").persondays.sum() / 5 / g.population_rural
    return t


def panel(cap=None):
    d = cluster_panel()
    d["rural"] = d.unit.map(area_traits().rural)
    d["dy"] = change(d, "log_count", 1) if cap is None else capped_change(d, "log_count", k=1, group="state_t", cap=cap)
    d["st"] = d.state + "|" + d.t.astype(str)
    for q in (1, 2, 3, 4):
        d[f"rural_q{q}"] = d.rural * d.quarter.eq(q)
        d[f"rural_q{q}_so_far"] = d.groupby("unit")[f"rural_q{q}"].cumsum()       # its one-quarter change is rural x (quarter is q)
    d = d.merge(normal_rain(), on=["unit", "quarter"], how="left").sort_values(["unit", "t"], ignore_index=True)
    d["rain_step"] = d.normal_rain_m - d.groupby("unit").normal_rain_m.shift(1)    # how much rainier this quarter normally is than the last
    d["rain_step_so_far"] = d.rain_step.fillna(0).groupby(d.unit).cumsum().where(d.normal_rain_m.notna())
    return d.dropna(subset=["rural"])


def normal_rain():
    """Census area by calendar quarter: rain the quarter normally brings (metres, 1991 to 2017 mean, CHIRPS)."""
    _, pulse = census_clusters()
    rain = pd.read_csv(DATA / "chirps_rainfall" / "india_district_month_v3p0.csv.gz")
    rain = rain.assign(unit=(rain.state + "|" + rain.district).map(pulse)).dropna(subset=["unit"])
    monthly = rain[rain.year.between(1991, 2017)].groupby(["unit", "month"]).rain_mm.mean().reset_index()
    return (monthly.assign(quarter=(monthly.month - 1) // 3 + 1).groupby(["unit", "quarter"]).rain_mm.sum() / 1000).rename("normal_rain_m").reset_index()


def by_quarter(d):
    rows = []
    for (year, quarter), h in d.dropna(subset=["dy"]).groupby(["year", "quarter"]):
        rows.append(Within(h, "dy", "rural", absorb=("state",)).row(year=year, quarter=quarter))
    return pd.DataFrame(rows)


def pooled(d, label):
    rows = []
    for period, first, last in PERIODS:
        h = d[d.year.between(first, last)].dropna(subset=["dy"])
        for q in (1, 2, 3, 4):
            rows.append(Within(h, "dy", f"rural_q{q}", absorb=("unit", "st")).row(wild=(q == 3), period=period, quarter=q, compared="districts of the same state", outcome_change=label))
        rows.append(Within(h, "dy", "rural_q3", absorb=("unit", "t")).row(wild=True, period=period, quarter=3, compared="all districts", outcome_change=label))
        wet = h.dropna(subset=["rain_step"])
        rows.append(Within(wet, "dy", "rain_step", absorb=("unit", "st")).row(wild=True, period=period, quarter="all", compared="districts of the same state", outcome_change=label))
        rows.append(Within(wet, "dy", ["rain_step", "rural_q2", "rural_q3", "rural_q4"], absorb=("unit", "st")).row(wild=True, period=period, quarter="all, beside rural share x quarter", compared="districts of the same state", outcome_change=label))
    return pd.DataFrame(rows)


def later_years(d, cap):
    """Seasonal slopes fitted on earlier years and scored on each later one.

    Fitted on all earlier years, the rule carries the pandemic years, when the swings were about
    three times as large, so it gets the direction right and the size wrong. Fitted on the two
    years before, it uses only the recent size.
    """
    xs, out = [f"rural_q{q}_so_far" for q in (1, 2, 3, 4)], []
    for window, years in ((None, (2022, 2023, 2024, 2025, 2026)), (2, (2024, 2025, 2026))):
        out += [holdout_tests(d, xs, k=1, group=group, cap=cap, years=years, window=window, predictor="rural share x four calendar quarters") for group in ("state_t", "t")]
        out += [holdout_tests(d, "rural_q3_so_far", k=1, group="state_t", cap=cap, years=years, window=window, predictor="rural share x July-September only")]
        out += [holdout_tests(d, "rain_step_so_far", k=1, group="state_t", cap=cap, years=years, window=window, predictor="normal seasonal rain")]
        out += [holdout_tests(d, xs + ["rain_step_so_far"], k=1, group="state_t", cap=cap, years=years, window=window, predictor="rural share x four calendar quarters, and normal seasonal rain")]
    return pd.concat(out).assign(outcome_capped_at=cap)


def bands(d):
    h = d[d.year.between(2022, 2026)].dropna(subset=["dy"])
    h = h.assign(band=pd.cut(h.rural, BANDS[0], labels=BANDS[1], include_lowest=True))
    out = h.groupby(["band", "quarter"], observed=True).dy.median().unstack().add_prefix("median_growth_q")
    return out.assign(areas=h.groupby("band", observed=True).unit.nunique()).reset_index()


def dip(d):
    """Per area: July-September growth minus the other quarters' growth, relative to the state, 2022 to 2026."""
    h = d[d.year.between(2022, 2026)].dropna(subset=["dy"])
    relative = h.dy - h.groupby("st").dy.transform("mean")
    return relative[h.quarter.eq(3)].groupby(h.unit).mean() - relative[h.quarter.ne(3)].groupby(h.unit).mean()


def traits(d):
    t = area_traits().join(dip(d).rename("dip"), how="inner").join(d.groupby("unit").state.first())
    spread = lambda v: (v - v.groupby(t.state.reindex(v.index)).transform("mean")).std()
    rows = []
    for col in [c for c in t.columns if c not in ("dip", "state")]:
        h = t.dropna(subset=[col, "rural", "dip"]).copy()
        h["z"], h["z_rural"] = h[col] / spread(h[col]), h.rural / spread(h.rural)
        alone = Within(h, "dip", "z", absorb=("state",)).row()
        row = {"trait": col, "areas": alone["n"], "alone": alone["estimate"], "alone_ci_low": alone["ci_low"], "alone_ci_high": alone["ci_high"], "alone_p": alone["p"], "alone_share_explained": alone["partial_r2"]}
        if col != "rural":
            beside = Within(h, "dip", ["z", "z_rural"], absorb=("state",)).row()
            row |= {"beside_rural": beside["estimate"], "beside_rural_ci_low": beside["ci_low"], "beside_rural_ci_high": beside["ci_high"], "beside_rural_p": beside["p"],
                    "rural_beside_trait": Within(h, "dip", ["z_rural", "z"], absorb=("state",)).beta}
        rows.append(row)
    return pd.DataFrame(rows)


def robustness(d, shuffles=500, seed=5):
    """The 2024 to 2026 July-September slope under three challenges."""
    f = d[d.year.between(2024, 2026)].dropna(subset=["dy"]).copy()
    real = Within(f, "dy", "rural_q3", absorb=("unit", "st"))
    rows = [real.row(check="2024 to 2026, as estimated")]
    left_out = leave_one_state_out(f, "dy", "rural_q3", absorb=("unit", "st"))
    rows.append({"check": "each state left out in turn", "estimate": np.nan, "ci_low": left_out["loo_min"], "ci_high": left_out["loo_max"], "note": f"range of estimates; most influential state {left_out['loo_most_influential']}"})
    # Is it rurality, or how far PhonePe had spread? Last year's transactions per resident enter as a control, alone and in July-September.
    c, _, _ = census()
    per_resident = np.log(d.transaction_count / d.unit.map(c.groupby("cluster").population_total.sum()))
    spread = per_resident.groupby([d.unit, d.year]).mean().rename("spread").reset_index().assign(year=lambda x: x.year + 1)
    g = f.merge(spread, on=["unit", "year"], how="left").dropna(subset=["spread"])
    g["spread_q3"] = g.spread * g.quarter.eq(3)
    rows.append(Within(g, "dy", ["rural_q3", "spread_q3", "spread"], absorb=("unit", "st")).row(check="beside last year's transactions per resident x July-September"))
    rows.append(Within(g, "dy", ["spread_q3", "rural_q3", "spread"], absorb=("unit", "st")).row(check="last year's transactions per resident x July-September, beside rural share"))
    # Rural shares dealt at random among the districts of each state.
    rng, areas = np.random.default_rng(seed), f.drop_duplicates("unit")[["unit", "state", "rural"]]
    fake = []
    for _ in range(shuffles):
        dealt = areas.assign(dealt=areas.groupby("state").rural.transform(lambda v: rng.permutation(v.to_numpy()))).set_index("unit").dealt
        fake.append(Within(f.assign(dealt_q3=f.unit.map(dealt) * f.quarter.eq(3)), "dy", "dealt_q3", absorb=("unit", "st")).beta)
    fake = np.array(fake)
    rows.append({"check": f"rural shares shuffled within each state, {shuffles} times", "estimate": np.nan, "ci_low": fake.min(), "ci_high": fake.max(),
                 "p": (np.abs(fake) >= abs(real.beta)).mean(), "note": "range of shuffled estimates; p is the share at least as large as the real one"})
    return pd.DataFrame(rows)


def rain_checks(d):
    """Is the rain link an artefact of the fine rain grid, and does the stall follow the local rainy season?

    The normal-rain slope is refitted with the weather department's own gauge normals, which exist
    only for 36 subdivisions. Tamil Nadu gets most of its rain in October-December, so if rain
    itself stalled rural payments its rural districts would stall then.
    """
    from india_panel import subdivision_of
    _, pulse = census_clusters()
    names = pulse.rename("unit").reset_index()
    names["subdivision"] = [subdivision_of(*key.split("|", 1)) for key in names.iloc[:, 0]]
    gauge = pd.read_csv(DATA / "imd_rainfall" / "subdivision_month.csv").groupby(["subdivision", "month"]).normal_mm.mean().reset_index()
    gauge = (gauge.assign(quarter=(gauge.month - 1) // 3 + 1).groupby(["subdivision", "quarter"]).normal_mm.sum() / 1000).rename("gauge_rain_m").reset_index()
    d = d.assign(subdivision=d.unit.map(names.dropna().groupby("unit").subdivision.agg(lambda v: v.mode().iat[0]))).merge(gauge, on=["subdivision", "quarter"], how="left")
    d = d.sort_values(["unit", "t"], ignore_index=True)
    d["gauge_step"], d["tt"] = d.gauge_rain_m - d.groupby("unit").gauge_rain_m.shift(1), d.t.astype(str)
    h, rows = d[d.year.between(2024, 2026)].dropna(subset=["dy", "rain_step", "gauge_step"]), []
    for compared, absorb in (("all districts", ("unit", "tt")), ("districts of the same state", ("unit", "st"))):
        for col, source in (("rain_step", "satellite and gauges on a 5 km grid (CHIRPS), 1991 to 2017"), ("gauge_step", "gauges by 36 weather subdivisions (IMD), 1971 to 2020")):
            rows.append(Within(h, "dy", [col, "rural_q2", "rural_q3", "rural_q4"], absorb=absorb).row(
                wild=True, check="growth per metre a quarter is normally rainier than the last, beside rural share x quarter", rain_normals=source, compared=compared, period="2024 to 2026"))
    tamil = d[d.state.eq("tamil nadu") & d.year.between(2022, 2026)].dropna(subset=["dy"])
    for q, months in ((2, "April-June"), (3, "July-September"), (4, "October-December")):
        others = [f"rural_q{k}" for k in (2, 3, 4) if k != q]
        rows.append(Within(tamil, "dy", [f"rural_q{q}"] + others, absorb=("unit", "tt"), cluster="unit").row(
            check=f"Tamil Nadu: slope on rural share in {months}, against January-March", rain_normals=f"{tamil[tamil.quarter.eq(q)].normal_rain_m.mean():.2f} m of normal rain that quarter",
            compared="districts of Tamil Nadu", period="2022 to 2026"))
    # That year's rain: does a wetter July-September than the district's usual deepen that year's stall?
    rain = pd.read_csv(DATA / "chirps_rainfall" / "india_district_month_v3p0.csv.gz")
    rain = rain.assign(unit=(rain.state + "|" + rain.district).map(pulse), quarter=(rain.month - 1) // 3 + 1).dropna(subset=["unit"])
    rain = rain.groupby(["unit", "year", "quarter", "month"]).rain_mm.mean().groupby(["unit", "year", "quarter"]).agg(["sum", "size"]).reset_index()
    rain = rain[rain["size"] == 3].rename(columns={"sum": "rain_mm"})
    usual = rain[rain.year.between(1991, 2017)].groupby(["unit", "quarter"]).rain_mm.agg(["mean", "std"]).reset_index()
    rain = rain.merge(usual, on=["unit", "quarter"]).assign(rain_sd=lambda x: (x.rain_mm - x["mean"]) / x["std"])
    ahead = rain.assign(year=rain.year - 1)[["unit", "year", "quarter", "rain_sd"]].rename(columns={"rain_sd": "next_year_rain_sd"})
    wet = d[d.quarter.eq(3)].merge(rain[["unit", "year", "quarter", "rain_sd"]], on=["unit", "year", "quarter"]).merge(ahead, on=["unit", "year", "quarter"], how="left")
    source, state = "CHIRPS, in SDs of the district's 1991 to 2017 record", "districts of the same state"
    h = wet[wet.year.between(2019, 2026)].dropna(subset=["dy", "rain_sd"])
    rows.append(Within(h, "dy", "rain_sd", absorb=("unit", "st")).row(wild=True, check="July-September growth per SD that year's July-September rain is above the district's usual",
                                                                      rain_normals=source, compared=state, period="2019 to 2026"))
    # Does a wetter quarter deepen the stall in rural districts? Next year's rain cannot cause this year's stall, so it is the placebo.
    for col, first, last, label in (("rain_sd", 2019, 2026, "that year's rain"), ("rain_sd", 2022, 2026, "that year's rain"), ("next_year_rain_sd", 2019, 2025, "placebo: the next year's rain")):
        h = wet[wet.year.between(first, last)].dropna(subset=["dy", col])
        h = h.assign(rain_x_rural=h[col] * h.rural)
        rows.append(Within(h, "dy", ["rain_x_rural", col], absorb=("unit", "st")).row(wild=True, check=f"extra July-September growth per SD of rain for a fully rural district over a fully urban one, {label}",
                                                                                      rain_normals=source, compared=state, period=f"{first} to {last}"))
    return pd.DataFrame(rows)


def state_profiles(d, states=("uttar pradesh", "bihar", "tamil nadu"), first=2022):
    """For a few states: the rain each calendar quarter normally brings, and how rural districts grow against urban ones that quarter."""
    rows = []
    for state in states:
        h = d[d.state.eq(state) & d.year.ge(first)].dropna(subset=["dy"]).assign(tt=lambda x: x.t.astype(str))
        for q in (1, 2, 3, 4):
            g = h[h.quarter.eq(q)]
            rows.append(Within(g, "dy", "rural", absorb=("tt",), cluster="unit").row(state=state, quarter=q, normal_rain_m=g.groupby("unit").normal_rain_m.first().mean(), areas=g.unit.nunique(), period=f"{first} to 2026"))
    return pd.DataFrame(rows)


def halves(d, first=2024):
    """Each state's more rural half of districts against its less rural half, by calendar quarter: the finding with no regression."""
    h = d[d.year.ge(first)].dropna(subset=["dy"])
    h = h[h.groupby("state").unit.transform("nunique") >= 6].copy()
    h["more_rural"] = h.rural > h.groupby("st").rural.transform("median")
    h["slower_than_state_median"] = h.dy < h.groupby("st").dy.transform("median")
    gap = h.groupby(["st", "quarter", "more_rural"]).dy.mean().unstack()
    gap = (gap[True] - gap[False]).rename("gap").reset_index()
    median = (np.expm1(h.dy) * 100).groupby([h.quarter, h.more_rural]).median().unstack()
    return pd.DataFrame({"median_growth_pct_less_rural_half": median[False], "median_growth_pct_more_rural_half": median[True],
                         "state_quarters": gap.groupby("quarter").gap.size(), "state_quarters_where_rural_half_grew_slower": gap.groupby("quarter").gap.agg(lambda v: (v < 0).sum()),
                         "mean_gap_log_points": gap.groupby("quarter").gap.mean(),
                         "share_of_rural_half_districts_below_state_median": h[h.more_rural].groupby("quarter").slower_than_state_median.mean()}).reset_index().assign(period=f"{first} to 2026")


def seasonal_slopes(h, outcome, absorb, label, first=2022):
    h = h.assign(dy=change(h, outcome, 1))
    rows = []
    for q in (1, 2, 3, 4):
        f = h[h.quarter.eq(q) & h.year.ge(first)].dropna(subset=["dy", "rural"])
        rows.append(Within(f, "dy", "rural", absorb=absorb).row(check=label, period=f"calendar quarter {q}"))
    return rows


def checks():
    c, codes, pulse = census()
    g = c.groupby("cluster")[["population_total", "population_rural"]].sum()
    rows = []
    # Phones running speed tests, by district polygon.
    names = pd.read_csv(DATA / "ookla_speedtest" / "district_quarter.csv")[["state", "district", "polygon_name"]].drop_duplicates()
    names = names.assign(cluster=(names.state + "|" + names.district).map(pulse), unit=names.state + "|" + names.polygon_name).dropna(subset=["cluster"]).drop_duplicates(["unit", "cluster"])
    by_polygon = names.join(g, on="cluster").groupby("unit")[["population_total", "population_rural"]].sum()
    from test_ookla_speedtest import panel as phones
    o = phones()
    o["rural"], o["st"] = o.unit.map(by_polygon.population_rural / by_polygon.population_total), o.state + "|" + o.t.astype(str)
    rows += seasonal_slopes(o, "log_devices", ("st",), "phones running a speed test, districts of the same state")
    rows += seasonal_slopes(o, "log_count", ("st",), "transactions on the same district polygons")
    # Payment categories by state, against the national quarter.
    by_state = c.groupby("state")[["population_total", "population_rural"]].sum()
    s = pulse_panel("state")
    s["rural"] = s.state.map(by_state.population_rural / by_state.population_total)
    for outcome, label in (("log_count", "all transactions"), ("log_p2p_count", "person-to-person"), ("log_retail_count", "merchant"), ("log_utility_count", "recharges and bills")):
        rows += seasonal_slopes(s, outcome, ("t",), f"states, {label}")
    # All-app UPI by state and month, from NPCI: not PhonePe data.
    u = pd.read_csv(DATA / "npci_upi" / "all_upi_state_month.csv").dropna(subset=["transaction_count"]).sort_values(["state", "year", "month"])
    u["rural"], u["m"] = u.state.map(by_state.population_rural / by_state.population_total), u.year * 12 + u.month
    u["dy"] = np.log(u.transaction_count).groupby(u.state).diff().where(u.groupby("state").m.diff().eq(1))
    for month, f in u.dropna(subset=["dy", "rural"]).assign(unit=lambda x: x.state).groupby("month"):
        rows.append(Within(f, "dy", "rural", absorb=("m",)).row(check="states, all-app UPI by month", period=f"calendar month {month}"))
    # All-app UPI by district and month, March to October 2026. Only districts whose names match exactly are used.
    v = pd.read_csv(DATA / "npci_upi" / "all_upi_district_month.csv").dropna(subset=["transaction_count"])
    v["district"] = v.district_source_slug.str.replace("-", " ")
    names = match_districts(v).query("method == 'exact'")
    names["cluster"] = (names.state + "|" + names.pulse_district).map(pulse)
    v = v.assign(state_key=v.state.map(state_key)).merge(names.rename(columns={"state": "state_key", "source_district": "district"})[["state_key", "district", "cluster"]], on=["state_key", "district"])
    v = v.dropna(subset=["cluster"]).groupby(["state", "cluster", "month"], as_index=False).transaction_count.sum().sort_values(["cluster", "month"])
    v["rural"], v["unit"] = v.cluster.map(g.population_rural / g.population_total), v.cluster
    v["dy"] = np.log(v.transaction_count).groupby(v.cluster).diff().where(v.groupby("cluster").month.diff().eq(1))
    for month, f in v.dropna(subset=["dy", "rural"]).groupby("month"):
        rows.append(Within(f, "dy", "rural", absorb=("state",)).row(check="districts of the same state, all-app UPI by month, 2026", period=f"calendar month {month}"))
    halves = v[v.month.between(4, 9)].assign(q=lambda x: (x.month - 1) // 3 + 1).groupby(["state", "unit", "rural", "q"]).transaction_count.agg(["sum", "size"]).reset_index()
    halves = halves[halves["size"].eq(3)].pivot(index=["state", "unit", "rural"], columns="q", values="sum").dropna().reset_index()
    halves["dy"] = np.log(halves[3] / halves[2])
    rows.append(Within(halves, "dy", "rural", absorb=("state",)).row(check="districts of the same state, all-app UPI, 2026", period="July-September over April-June"))
    p26 = cluster_panel()
    p26 = p26.assign(rural=p26.unit.map(g.population_rural / g.population_total), dy=change(p26, "log_count", 1)).query("year == 2026 and quarter == 3").dropna(subset=["dy", "rural"])
    rows.append(Within(p26, "dy", "rural", absorb=("state",)).row(check="districts of the same state, PhonePe, 2026", period="July-September over April-June"))
    return pd.DataFrame(rows)


def main():
    raw, capped = panel(), panel(cap=3.0)
    quarters = by_quarter(raw)
    pool = pd.concat([pooled(raw, "as reported"), pooled(capped, "erratic movements capped")])
    later = pd.concat([later_years(raw, None), later_years(raw, 3.0)])
    band, trait, check, robust = bands(raw), traits(capped), checks(), robustness(raw)
    save_tests("rural_season", by_quarter=quarters, pooled=pool, later_years=later, bands=band, traits=trait, checks=check, robustness=robust, rain_checks=rain_checks(raw), halves=halves(raw),
               state_profiles=state_profiles(raw))
    pool["quarter"] = pool.quarter.astype(str)
    main_row = pool[pool.period.eq("2019 to 2026") & pool.quarter.eq("3") & pool.compared.eq("districts of the same state") & pool.outcome_change.eq("as reported")].iloc[0]
    score = later[later.year.eq("pooled") & later.predictor.eq("rural share x four calendar quarters") & later.compared_within.eq("state and quarter") & later.outcome_capped_at.isna() & later.fitted_on.str.contains("2 years")].iloc[0]
    q3 = quarters[quarters.quarter.eq(3) & quarters.year.ge(2018)]
    log_idea("rural_season", "Rural districts' transactions stall every July to September", f"{raw.unit.nunique()} district areas x quarter", "2019 Q1 to 2026 Q3",
             "quarter-on-quarter change in log count on rural share x (quarter is July-September), area and state-quarter effects", main_row, verdict="promising",
             note=f"negative in {int((q3.estimate < 0).sum())} of {len(q3)} years; 2024-26 from the two years before: correlation {score.corr_oos:.2f} ({score.corr_low:.2f} to {score.corr_high:.2f}), "
                  f"share explained {score.r2_oos:.3f} ({score.r2_low:.3f} to {score.r2_high:.3f})", holdout_r2=score.r2_oos)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    print(quarters.pivot(index="year", columns="quarter", values="estimate").round(3).to_string())
    print(pool[["outcome_change", "compared", "period", "quarter", "estimate", "ci_low", "ci_high", "p", "p_wild", "partial_r2", "n", "clusters"]].round(4).to_string(index=False))
    print(later[["predictor", "compared_within", "fitted_on", "outcome_capped_at", "year", "n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high", "states_improved", "states"]].round(3).to_string(index=False))
    print(band.round(3).to_string(index=False))
    print(trait.round(4).to_string(index=False))
    print(check[["check", "period", "estimate", "ci_low", "ci_high", "p", "n"]].round(3).to_string(index=False))
    print(robust[["check", "estimate", "ci_low", "ci_high", "p", "note"]].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
