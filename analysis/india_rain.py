"""Does rainfall move PhonePe payments? National district tests with placebo-rainfall inference.

Run `python india_rain.py select` first: it compares candidate fixed-effect designs on
placebo rainfall only, so the design is fixed before any real estimate is computed.
`python india_rain.py` then runs the pre-specified family of tests with that design,
`python india_rain.py robustness` repeats the main effect under other choices, and
`python india_rain.py exploratory` runs two checks added after the first results.

The family (26 terms, written down before the real rainfall was used):
  monsoon, linear       June-September anomaly, four outcome quarters             4
  monsoon, dry and wet  separate slopes below and above normal, four quarters     8
  monsoon, bands        deficient and excess seasons, four quarters               8
  same quarter          any quarter's anomaly, dry and wet slopes                 2
  rural districts       monsoon, linear, most rural third, four quarters          4
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from india_inference import Absorber, BlockAbsorber, Model, RainDraws, codes
from india_panel import imd_month, monsoon, payments, quarterly, rain_month, standardize, traits
from scipy import stats

OUT = Path(__file__).parent / "results" / "india_rain"
REPS = 2000
POOL = range(1981, 2017)      # monsoons that can stand in as placebos
SAMPLE = range(2017, 2027)    # monsoons that can matter for payments observed 2018-2026
# Quarter of the outcome relative to monsoon year m: (label, quarter, years after m).
HORIZONS = {"Jul-Sep": (3, 0), "Oct-Dec": (4, 0), "Jan-Mar next": (1, 1), "Apr-Jun next": (2, 1)}
PRE = {"Jan-Mar before": (1, 0)}
# Chosen by `select`: the smallest placebo standard error averaged over the four quarters.
PRIMARY = dict(state_year=True, trend=2, base=None)
BATCH = 250
# Hill and island states, where satellite rainfall estimates agree least with gauges.
HILLS = ["jammu and kashmir", "ladakh", "himachal pradesh", "uttarakhand", "sikkim", "arunachal pradesh",
         "nagaland", "manipur", "mizoram", "tripura", "meghalaya", "andaman and nicobar islands", "lakshadweep"]
# Candidate designs. `base` subtracts the district's own log payments in a quarter of the
# monsoon year before the rains (2 = Apr-Jun, 1 = Jan-Mar); "year" subtracts the same
# quarter a year earlier. `trend` is the degree of the district-specific time trend.
DESIGNS = {
    "district + year": dict(state_year=False, trend=0, base=None),
    "district + state-year": dict(state_year=True, trend=0, base=None),
    "district + year + district trend": dict(state_year=False, trend=1, base=None),
    "district + state-year + district trend": dict(state_year=True, trend=1, base=None),
    "district + state-year + district quadratic trend": dict(state_year=True, trend=2, base=None),
    "growth on a year earlier: district + state-year": dict(state_year=True, trend=0, base="year"),
    "change since Apr-Jun: district + state-year": dict(state_year=True, trend=0, base=2),
    "change since Apr-Jun: district + state-year + district trend": dict(state_year=True, trend=1, base=2),
    "change since Jan-Mar: district + state-year": dict(state_year=True, trend=0, base=1),
    "change since Jan-Mar: district + state-year + district trend": dict(state_year=True, trend=1, base=1),
}


def load(product="v3p0"):
    pay, t = payments(), traits()
    pay["id"] = pay.state + "|" + pay.district
    t["id"] = t.state + "|" + t.district
    t = t.set_index("id")
    rain = rain_month(product)
    mon, qtr = monsoon(rain), quarterly(rain)
    for frame in (mon, qtr):
        frame["id"] = frame.state + "|" + frame.district
    history = {"z": mon.pivot(index="id", columns="year", values="z"),
               "pct": mon.pivot(index="id", columns="year", values="pct")}
    for q in range(1, 5):
        history[f"q{q}"] = qtr[qtr.quarter.eq(q)].pivot(index="id", columns="year", values="z").clip(-3, 3)
    # Gauge-based alternative: each district takes its weather subdivision's monsoon anomaly.
    gauge = imd_month()
    gauge = gauge[gauge.month.between(6, 9)].groupby(["subdivision", "year"]).rain_mm.agg(["sum", "count"])
    gauge = gauge[gauge["count"].eq(4)]["sum"].rename("rain_mm").reset_index()
    gauge = standardize(gauge, ["subdivision"]).pivot(index="subdivision", columns="year", values="z")
    history["gauge"] = gauge.reindex(t.subdivision).set_axis(t.index)
    return pay, t, history


def monsoon_rows(pay, quarter, lead, base=None, outcome="log_count"):
    """Rows for one outcome quarter, tagged with the monsoon year that precedes it by `lead`."""
    d = pay[pay.quarter.eq(quarter)].copy()
    d["y"] = d[outcome]
    d["rain_year"] = d.year - lead
    if base == "year":  # change from the same quarter a year earlier
        ref = d[["id", "year", "y"]].assign(year=d.year + 1).rename(columns={"y": "y_ref"})
        d = d.merge(ref, on=["id", "year"])
    elif base is not None:  # change from a quarter of the monsoon year before the rains
        ref = pay.loc[pay.quarter.eq(base), ["id", "year", outcome]]
        ref = ref.rename(columns={"year": "rain_year", outcome: "y_ref"})
        d = d.merge(ref, on=["id", "rain_year"])
    if base is not None:
        d["y"] = d.y - d.y_ref
    return d.reset_index(drop=True)


def monsoon_model(d, state_year, trend=0, cluster="state", **_):
    effects = [codes(d.id), codes(d.state, d.rain_year) if state_year else codes(d.rain_year)]
    year = d.rain_year.to_numpy(float) - 2021
    trends = [(codes(d.id), year**power) for power in range(1, trend + 1)]
    return Model(d.y.to_numpy(), Absorber(effects, trends), codes(d[cluster]))


def terms(kind):
    """Names and builders of the regressors made from the rainfall measure."""
    if kind == "linear":
        return ["1 SD wetter"], "z", lambda v: v[..., None]
    if kind == "hinge":
        return ["1 SD drier", "1 SD wetter"], "z", lambda v: np.stack([np.maximum(-v, 0), np.maximum(v, 0)], -1)
    if kind == "category":  # the weather department's deficient and excess bands
        return ["deficient (20% below normal or worse)", "excess (20% above normal or more)"], "pct", \
            lambda v: np.stack([v <= -20, v >= 20], -1).astype(float)
    if kind == "extreme":  # added after the first results, so reported as exploratory
        return ["very dry (1.5 SD below normal or worse)", "very wet (1.5 SD above normal or more)"], "z", \
            lambda v: np.stack([v <= -1.5, v >= 1.5], -1).astype(float)
    raise ValueError(kind)


def summarize(label, names, beta, se, model, extra):
    """Row 0 of beta and se is the real rainfall. The rest are placebo draws."""
    rows = []
    for j, name in enumerate(names):
        null = beta[1:, j]
        sd = null.std()
        est = beta[0, j]
        t_null = beta[1:, j] / se[1:, j]
        rows.append({
            "test": label, "term": name, **extra, "n": model.n, "clusters": model.G,
            "estimate_pct": 100 * est, "se_state_cluster": 100 * se[0, j],
            "p_state_cluster": 2 * stats.t.sf(abs(est / se[0, j]), model.G - 1),
            "placebo_sd": 100 * sd,
            "ci_low": 100 * (est - np.quantile(null, 0.975)), "ci_high": 100 * (est - np.quantile(null, 0.025)),
            "p_placebo": (1 + (np.abs(null) >= abs(est)).sum()) / (len(null) + 1),
            "p_placebo_t": (1 + (np.abs(t_null) >= abs(est / se[0, j])).sum()) / (len(null) + 1),
            "cluster_test_false_positive_rate": float((np.abs(t_null) > model.crit).mean()),
            "z_stat": est / sd,
        })
    return rows, beta[:, :len(names)] / beta[1:, :len(names)].std(axis=0), beta[:, :len(names)]


def select(pay, history):
    """Placebo standard error of the Oct-Dec linear effect under each candidate design.
    Only placebo draws are used, so the choice cannot be steered by the real estimate."""
    draws = RainDraws(history, SAMPLE, POOL, 500, seed=1)
    rows = []
    for name, opt in DESIGNS.items():
        for horizon, (quarter, lead) in HORIZONS.items():
            if opt["base"] == quarter and lead == 0:
                continue  # the outcome quarter is the reference quarter
            d = monsoon_rows(pay, quarter, lead, opt["base"])
            model = monsoon_model(d, **opt)
            z = draws.values("z", d.id, d.rain_year, slice(1, None))
            beta, se = model.draws(z[..., None])
            rows.append({"design": name, "horizon": horizon, "n": model.n,
                         "placebo_sd_pct": 100 * beta[:, 0].std(),
                         "cluster_false_positive": float((np.abs(beta[:, 0] / se[:, 0]) > model.crit).mean())})
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "design_choice.csv", index=False)
    wide = out.pivot(index="design", columns="horizon", values="placebo_sd_pct")[list(HORIZONS)]
    wide["mean"] = wide.mean(axis=1)
    print(wide.round(3).sort_values("mean").to_string())
    rate = out.pivot(index="design", columns="horizon", values="cluster_false_positive")[list(HORIZONS)]
    print(rate.round(3).reindex(wide.sort_values("mean").index).to_string())


def run(d, model, draws, kind, label, extra, measure_rows=None, measure=None):
    """Fit real and placebo rainfall for one model. Returns result rows, the standardized
    statistics (draws by terms) used for the family-wise tests, and the raw coefficients."""
    names, default, build = terms(kind)
    betas, ses = [], []
    for start in range(0, draws.reps + 1, BATCH):
        chunk = slice(start, min(start + BATCH, draws.reps + 1))
        values = (measure_rows(chunk) if measure_rows
                  else draws.values(measure or default, d.id, d.rain_year, chunk))
        b, e = model.draws(build(values))
        betas.append(b)
        ses.append(e)
    return summarize(label, names, np.vstack(betas), np.vstack(ses), model, extra)


def same_quarter(pay, draws, outcome="log_count", trend=2, lag=0):
    """All quarters stacked: the quarter's own anomaly, with every effect and trend specific
    to the quarter of the year, so each quarter is compared only with itself in other years.
    `lag` uses the anomaly of the quarter that many quarters earlier instead."""
    d = pay.sort_values(["quarter", "id", "year"]).reset_index(drop=True)
    d["y"], d["rain_year"] = d[outcome], d.year
    blocks = []
    for q in range(1, 5):
        rows = np.flatnonzero(d.quarter.eq(q))
        part = d.iloc[rows]
        year = part.year.to_numpy(float) - 2021
        blocks.append((rows, Absorber([codes(part.id), codes(part.state, part.year)],
                                      [(codes(part.id), year**k) for k in range(1, trend + 1)])))
    model = Model(d.y.to_numpy(), BlockAbsorber(len(d), blocks), codes(d.state))

    def measure_rows(chunk):
        out = np.empty((len(d), len(range(*chunk.indices(draws.reps + 1)))))
        for q in range(1, 5):
            rows = np.flatnonzero(d.quarter.eq(q))
            source, back = (q - 1 - lag) % 4 + 1, int(q - lag < 1)
            out[rows] = draws.values(f"q{source}", d.id.iloc[rows], d.year.iloc[rows] - back, chunk)
        return out
    return d, model, measure_rows


def family(pay, trait, history, outcome="log_count", design=PRIMARY, seed=0):
    draws = RainDraws(history, SAMPLE, POOL, REPS, seed=seed)
    rural = trait.index[trait.rural_share_2011 >= trait.rural_share_2011.quantile(2 / 3)]
    rows, stats_, pooled = [], [], {}

    def add(result, group, sample="all districts"):
        table, standardized, beta = result
        for j, r in enumerate(table):
            r["family"] = group
            pooled.setdefault((r["test"], r["term"], sample), []).append(beta[:, j])
        rows.extend(table)
        stats_.append(standardized)

    for horizon, (quarter, lead) in HORIZONS.items():
        d = monsoon_rows(pay, quarter, lead, design["base"], outcome)
        model = monsoon_model(d, **design)
        extra = {"outcome_quarter": horizon, "sample": "all districts"}
        add(run(d, model, draws, "linear", "monsoon, linear", extra), "monsoon, linear")
        add(run(d, model, draws, "hinge", "monsoon, dry and wet", extra), "monsoon, dry and wet")
        add(run(d, model, draws, "category", "monsoon, bands", extra), "monsoon, bands")
        dr = d[d.id.isin(rural)].reset_index(drop=True)
        add(run(dr, monsoon_model(dr, **design), draws, "linear", "monsoon, linear",
                {"outcome_quarter": horizon, "sample": "most rural third"}), "rural districts", "most rural third")
    d, model, measure_rows = same_quarter(pay, draws, outcome)
    add(run(d, model, draws, "hinge", "same quarter, dry and wet",
            {"outcome_quarter": "same quarter", "sample": "all districts"}, measure_rows), "same quarter")

    out = pd.DataFrame(rows)
    z = np.abs(np.hstack(stats_))  # draws by terms; row 0 is the real rainfall
    peak = z[1:].max(axis=1)
    out["p_family_adjusted"] = [(1 + (peak >= z[0, j]).sum()) / (REPS + 1) for j in range(z.shape[1])]
    omnibus = {"terms": z.shape[1], "largest_abs_z": float(z[0].max()),
               "term": f"{out.test[z[0].argmax()]} | {out.term[z[0].argmax()]} | "
                       f"{out.outcome_quarter[z[0].argmax()]} | {out['sample'][z[0].argmax()]}",
               "placebo_95th_percentile": float(np.quantile(peak, 0.95)),
               "p_omnibus": float((1 + (peak >= z[0].max()).sum()) / (REPS + 1)),
               # A second summary that adds up evidence across terms instead of taking the peak.
               "p_sum_of_squares": float((1 + ((z[1:] ** 2).sum(axis=1) >= (z[0] ** 2).sum()).sum()) / (REPS + 1))}
    return out, omnibus, pd.DataFrame(year_average(pooled))


def year_average(pooled):
    """Average of the four quarterly effects: the effect on payments over the twelve months
    from the start of the monsoon. The placebo draws are shared by the four quarters, so
    the average has its own placebo distribution."""
    rows = []
    for (test, term, sample), betas in pooled.items():
        if len(betas) != len(HORIZONS):
            continue
        b = np.mean(betas, axis=0)
        est, null = b[0], b[1:]
        rows.append({"test": test, "term": term, "sample": sample, "estimate_pct": 100 * est,
                     "placebo_sd": 100 * null.std(), "ci_low": 100 * (est - np.quantile(null, 0.975)),
                     "ci_high": 100 * (est - np.quantile(null, 0.025)),
                     "ci90_low": 100 * (est - np.quantile(null, 0.95)),
                     "ci90_high": 100 * (est - np.quantile(null, 0.05)),
                     "p_placebo": (1 + (np.abs(null) >= abs(est)).sum()) / (len(null) + 1)})
    return rows


def falsification(pay, history, design=PRIMARY):
    """Payments in January-March cannot respond to the monsoon that follows them."""
    draws = RainDraws(history, SAMPLE, POOL, REPS, seed=0)
    (quarter, lead), = PRE.values()
    d = monsoon_rows(pay, quarter, lead, design["base"])
    table, *_ = run(d, monsoon_model(d, **design), draws, "linear", "falsification",
                   {"outcome_quarter": "Jan-Mar before the monsoon", "sample": "all districts"})
    return pd.DataFrame(table)


def linear_rows(pay, draws, design, label, outcome="log_count", measure="z", keep=None):
    rows = []
    for horizon, (quarter, lead) in HORIZONS.items():
        d = monsoon_rows(pay, quarter, lead, design["base"], outcome)
        if keep is not None:
            d = d[keep(d)].reset_index(drop=True)
        # A rainfall source can lack a season somewhere (one gauge subdivision in 2025).
        d = d[np.isfinite(draws.values(measure, d.id, d.rain_year, slice(0, 1))[:, 0])].reset_index(drop=True)
        table, *_ = run(d, monsoon_model(d, **design), draws, "linear", label,
                        {"outcome_quarter": horizon}, measure=measure)
        rows.extend(table)
    return rows


def robustness(pay, trait, history, reps=1000, only=None):
    """The monsoon linear effect under other designs, samples, outcomes and rainfall sources."""
    draws = RainDraws(history, SAMPLE, POOL, reps, seed=2)
    year_only = dict(state_year=False, trend=2, base=None)
    people = trait.population_2011
    variants = [
        ("primary design", {}),
        ("change since Apr-Jun, state-year effects", {"design": dict(state_year=True, trend=0, base=2)}),
        ("change since Apr-Jun, plus district trend", {"design": dict(state_year=True, trend=1, base=2)}),
        ("linear instead of quadratic district trend", {"design": dict(state_year=True, trend=1, base=None)}),
        ("rupee value instead of count", {"outcome": "log_value"}),
        ("transactions per registered user", {"outcome": "log_per_user"}),
        ("without hill and island states", {"keep": lambda d: ~d.state.isin(HILLS)}),
        ("without Apr 2020 to Jun 2021 (lockdowns)",
         {"keep": lambda d: ~((d.year * 4 + d.quarter).between(2020 * 4 + 2, 2021 * 4 + 2))}),
        ("larger half of districts by 2011 population",
         {"keep": lambda d: d.id.map(people).to_numpy() >= people.median()}),
        ("year effects only (rain varies across states)", {"design": year_only}),
        ("year effects only, gauge rainfall by subdivision",
         {"design": year_only | {"cluster": "subdivision"}, "measure": "gauge"}),
    ]
    pay = pay.assign(subdivision=pay.id.map(trait.subdivision))
    rows = []
    for label, opt in variants:
        if only and label not in only:
            continue
        rows.extend(linear_rows(pay, draws, opt.get("design", PRIMARY), label, opt.get("outcome", "log_count"),
                                opt.get("measure", "z"), opt.get("keep")))
    return pd.DataFrame(rows)


def exploratory(pay, history, reps=1000):
    """Very dry and very wet seasons. Not part of the pre-specified family."""
    draws = RainDraws(history, SAMPLE, POOL, reps, seed=4)
    rows = []
    for horizon, (quarter, lead) in HORIZONS.items():
        d = monsoon_rows(pay, quarter, lead)
        z = draws.values("z", d.id, d.rain_year, slice(0, 1))[:, 0]
        table, *_ = run(d, monsoon_model(d, **PRIMARY), draws, "extreme", "monsoon, extremes",
                        {"outcome_quarter": horizon, "share_very_dry": float((z <= -1.5).mean()),
                         "share_very_wet": float((z >= 1.5).mean())})
        rows.extend(table)
    d, model, measure_rows = same_quarter(pay, draws)
    z = measure_rows(slice(0, 1))[:, 0]
    table, *_ = run(d, model, draws, "extreme", "same quarter, extremes",
                    {"outcome_quarter": "same quarter", "share_very_dry": float((z <= -1.5).mean()),
                     "share_very_wet": float((z >= 1.5).mean())}, measure_rows)
    rows.extend(table)
    return pd.DataFrame(rows)


def lags(pay, history, reps=1000):
    """Any quarter's rainfall and payments in that quarter and the next two. The slide deck
    flagged a borderline effect two quarters on. Not part of the pre-specified family."""
    draws = RainDraws(history, SAMPLE, POOL, reps, seed=5)
    rows = []
    for lag in range(3):
        d, model, measure_rows = same_quarter(pay, draws, lag=lag)
        table, *_ = run(d, model, draws, "linear", "any quarter, straight line",
                        {"quarters_after_the_rain": lag}, measure_rows)
        rows.extend(table)
    return pd.DataFrame(rows)


def conley_rows(pay, trait, history):
    """Conventional spatial standard errors for the primary linear effects, for comparison."""
    rows = []
    for horizon, (quarter, lead) in HORIZONS.items():
        d = monsoon_rows(pay, quarter, lead)
        model = monsoon_model(d, **PRIMARY)
        z = history["z"].to_numpy()[history["z"].index.get_indexer(d.id), history["z"].columns.get_indexer(d.rain_year)]
        lon, lat = d.id.map(trait.lon).to_numpy(), d.id.map(trait.lat).to_numpy()
        beta, se = model.fit(z[:, None])
        row = {"outcome_quarter": horizon, "estimate_pct": 100 * beta[0], "se_state_cluster": 100 * se[0]}
        for km in (200, 400, 800):
            row[f"se_spatial_{km}km"] = 100 * model.conley(z[:, None], lon, lat, d.rain_year.to_numpy(), d.id, km)[0]
        rows.append(row)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 250)
    if sys.argv[1:] == ["select"]:
        select(*load()[::2])
        sys.exit()
    pay, trait, history = load()
    if sys.argv[1:] == ["robustness"]:
        table = robustness(pay, trait, history)
        other = robustness(pay, trait, load("v2p0")[2], only=["primary design"])
        other = other.assign(test="second rainfall product (CHIRPS v2)")
        table = pd.concat([table, other], ignore_index=True)
        table.to_csv(OUT / "robustness.csv", index=False)
        conley_rows(pay, trait, history).to_csv(OUT / "spatial_errors.csv", index=False)
        print(table.pivot(index="test", columns="outcome_quarter", values="estimate_pct")[list(HORIZONS)].round(2).to_string())
        print(table.pivot(index="test", columns="outcome_quarter", values="placebo_sd")[list(HORIZONS)].round(2).to_string())
        print(table.pivot(index="test", columns="outcome_quarter", values="p_placebo")[list(HORIZONS)].round(3).to_string())
        print(pd.read_csv(OUT / "spatial_errors.csv").round(3).to_string())
        sys.exit()
    if sys.argv[1:] == ["exploratory"]:
        exploratory(pay, history).to_csv(OUT / "exploratory_extremes.csv", index=False)
        table = lags(pay, history)
        table.to_csv(OUT / "exploratory_lags.csv", index=False)
        print(table[["quarters_after_the_rain", "n", "estimate_pct", "placebo_sd", "ci_low", "ci_high",
                     "p_state_cluster", "p_placebo"]].round(3).to_string())
        sys.exit()
    tests, omnibus, average = family(pay, trait, history)
    tests.to_csv(OUT / "family_tests.csv", index=False)
    average.to_csv(OUT / "year_average.csv", index=False)
    pd.DataFrame([omnibus]).to_csv(OUT / "omnibus.csv", index=False)
    falsification(pay, history).to_csv(OUT / "falsification.csv", index=False)
    show = ["family", "term", "outcome_quarter", "n", "estimate_pct", "placebo_sd", "ci_low", "ci_high",
            "p_state_cluster", "p_placebo", "p_family_adjusted", "cluster_test_false_positive_rate"]
    print(tests[show].round(3).to_string())
    print(omnibus)
    print(average.round(3).to_string())
