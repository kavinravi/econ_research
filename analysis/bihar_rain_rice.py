"""Bihar pilot with formal inference: monsoon rainfall, Kharif rice, wages and PhonePe counts.

Rebuilds the comparisons in the December 2026 internal note from public sources, then
adds standard errors, p-values, intervals, power and a mediation decomposition. The
note's unmeasured node is filled with district farm wages and public-works employment.
Run from the repository root: python analysis/bihar_rain_rice.py
"""

from pathlib import Path

import numpy as np
import pandas as pd
from bihar_inference import Fit, demean_two_way, panel, placebo_rain_test, rain_history
from scipy import stats

OUT = Path(__file__).resolve().parent / "results" / "bihar_rain_rice"
STUDY = (2018, 2023)  # harvest years in the original note
SEED = 20261213
WILD_REPS, PLACEBO_REPS, PAIRS_REPS = 9999, 4999, 4999

RAIN_SPECS = {
    "dry_wet": lambda w: ([f"{w}_dry", f"{w}_wet"], lambda h: np.column_stack(
        [h[f"{w}_z"] < -1, h[f"{w}_z"] > 1]).astype(float)),
    "linear": lambda w: ([f"{w}_z"], lambda h: h[[f"{w}_z"]].to_numpy()),
    "quadratic": lambda w: ([f"{w}_z", f"{w}_z2"], lambda h: np.column_stack(
        [h[f"{w}_z"], h[f"{w}_z"] ** 2])),
}


def estimate(df, y, x, label, history=None, builder=None, trend=False, wild=True, district_effects=True):
    """One model with every inference method attached to each coefficient."""
    fit = Fit(df, y, x, trend, district_effects)
    t = fit.table()
    t.insert(0, "model", label)
    t["years"] = f"{df.year.min()}-{df.year.max()}"
    t["partial_r"] = [fit.partial_r(j) for j in range(fit.k)]
    t["p_joint_cluster"] = fit.wald()[1]
    if wild:
        boot = [fit.wild(j, WILD_REPS, SEED) for j in range(fit.k)]
        t["p_wild"], t["wild_low"], t["wild_high"] = zip(*boot)
    if history is not None:
        columns = ["district_key", "year", *sorted({c for c in history.columns if c.endswith("_z")})]
        p_terms, p_joint, false_positive = placebo_rain_test(fit, history[columns], builder, PLACEBO_REPS, SEED)
        t["p_placebo"], t["p_joint_placebo"] = p_terms, p_joint
        t["cluster_test_placebo_rejection_rate"] = false_positive
    return t


def rain_models(df, history, outcomes, tag, trend=False):
    rows = []
    for y in outcomes:
        for window in ("jjas", "jas"):
            for spec, make in RAIN_SPECS.items():
                x, builder = make(window)
                rows.append(estimate(df, y, x, f"{tag}|{window}|{spec}", history, builder, trend=trend))
    return pd.concat(rows, ignore_index=True)


def differences(df, columns):
    """Year-on-year changes within district. The first study year is lost."""
    d = df.sort_values(["district_key", "year"]).copy()
    for c in columns:
        d[f"d_{c}"] = d.groupby("district_key")[c].diff()
    return d.dropna(subset=[f"d_{c}" for c in columns])


def leave_one_year_out(df, y, x, **kwargs):
    rows = []
    for year in sorted(df.year.unique()):
        kept = df[df.year.ne(year)]
        rows.append(Fit(kept, y, x, **kwargs).table().assign(dropped_year=year))
    return pd.concat(rows, ignore_index=True)


def replication(p3, p2):
    """The note's headline numbers next to the rebuilt ones for both CHIRPS versions."""
    note = {
        ("jjas", "dry"): (-10.5, 39), ("jjas", "wet"): (9.4, 63),
        ("jas", "dry"): (1.2, 47), ("jas", "wet"): (1.5, 51),
    }
    rows = []
    for (window, side), (pct, n) in note.items():
        row = {"statistic": f"{window.upper()} {side}: rice output difference, percent", "note": pct, "note_n": n}
        for name, p in [("chirps_v3", p3), ("chirps_v2", p2)]:
            fit = Fit(p, "log_rice_mt", [f"{window}_dry", f"{window}_wet"])
            row[name] = 100 * np.expm1(fit.beta[int(side == "wet")])
            row[f"{name}_n"] = int(p[f"{window}_{side}"].sum())
        rows.append(row)
    fit = Fit(p3, "log_rice_yield_kg_ha", ["jjas_dry", "jjas_wet"])
    rows.append({"statistic": "JJAS dry: rice yield difference, percent", "note": -9.3,
                 "chirps_v3": 100 * np.expm1(fit.beta[0]),
                 "chirps_v2": 100 * np.expm1(Fit(p2, "log_rice_yield_kg_ha", ["jjas_dry", "jjas_wet"]).beta[0])})
    rows.append({"statistic": "Raw correlation, log rice and log Q4 count", "note": 0.329,
                 "chirps_v3": p3.log_rice_mt.corr(p3.log_count_q4)})
    for quarter, value in [("q4", -0.045), ("q3", 0.021), ("next_q1", -0.046)]:
        rows.append({"statistic": f"Adjusted correlation, log rice and log {quarter} count", "note": value,
                     "chirps_v3": Fit(p3, f"log_count_{quarter}", ["log_rice_mt"]).partial_r()})
    return pd.DataFrame(rows)


def power(fit_table):
    """What the rice-to-payments design could and could not have detected."""
    row = fit_table.iloc[0]
    df = row.districts - 1
    rows = []
    for name, se in [("district clusters", row.se_cluster), ("spatial, 150 km", row.se_conley)]:
        rows.append({
            "errors": name, "estimate": row.estimate, "se": se,
            # Smallest true elasticity found at 5% with 80% power.
            "mde_80": (stats.t.ppf(0.975, df) + stats.t.ppf(0.80, df)) * se,
            # The 90% interval gives the equivalence margin the data support at 5%.
            "equivalence_low": row.estimate - stats.t.ppf(0.95, df) * se,
            "equivalence_high": row.estimate + stats.t.ppf(0.95, df) * se,
        })
    return pd.DataFrame(rows)


def mediation(df, rain="jjas_z", outcome="log_count_q4", mediator="log_rice_mt"):
    """Product-of-coefficients decomposition with a district (pairs) bootstrap.

    a: rain to rice. b: rice to payments holding rain fixed. Total c = a*b + direct.
    """
    df = df.sort_values(["district_key", "year"])
    G, T = df.district_key.nunique(), df.year.nunique()
    assert len(df) == G * T
    values = df[[rain, mediator, outcome]].to_numpy(float).reshape(G, T, 3)

    def paths(sample):
        z, m, y = demean_two_way(sample.reshape(-1, 3), len(sample), T).T
        a = z @ m / (z @ z)
        b, direct = np.linalg.lstsq(np.column_stack([m, z]), y, rcond=None)[0]
        total = z @ y / (z @ z)
        return np.array([a, b, a * b, direct, total, total / a])

    names = ["a_rain_to_rice", "b_rice_to_payments", "indirect_a_times_b", "direct_rain",
             "total_rain", "iv_rice_elasticity"]
    point = paths(values)
    rng = np.random.default_rng(SEED)
    draws = np.array([paths(values[rng.integers(0, G, G)]) for _ in range(PAIRS_REPS)])
    out = pd.DataFrame({"path": names, "estimate": point, "boot_se": draws.std(axis=0, ddof=1),
                        "boot_low": np.percentile(draws, 2.5, axis=0),
                        "boot_high": np.percentile(draws, 97.5, axis=0)})
    out.insert(0, "specification", f"{rain} -> {mediator} -> {outcome}")
    return out


def anderson_rubin(df, rain="jjas_z", outcome="log_count_q4", endogenous="log_rice_mt"):
    """Weak-instrument-robust interval for the rain-instrumented rice elasticity."""
    first = Fit(df, endogenous, [rain])
    f_stat = float(first.table().t.iloc[0] ** 2)
    grid = np.linspace(-3, 3, 2401)
    accepted = []
    for b0 in grid:
        shifted = df.assign(_ar=df[outcome] - b0 * df[endogenous])
        if Fit(shifted, "_ar", [rain]).table().p_cluster.iloc[0] >= 0.05:
            accepted.append(b0)
    bounded = accepted and accepted[0] > grid[0] and accepted[-1] < grid[-1]
    return pd.DataFrame([{
        "instrument": rain, "first_stage_F": f_stat,
        "iv_estimate": Fit(df, outcome, [rain]).beta[0] / first.beta[0],
        "ar_low": accepted[0] if accepted else np.nan,
        "ar_high": accepted[-1] if accepted else np.nan,
        "ar_bounded_within_plus_minus_3": bool(bounded),
    }])


def chain(df, mediator, rain="jjas_z", rice="log_rice_mt", outcome="log_count_q4"):
    """Rain -> rice -> mediator -> payments on an unbalanced panel, district bootstrap.

    The total rain effect splits exactly into four routes: through rice and then the
    mediator, through rice alone, through the mediator alone, and the remainder.
    """
    d = df.dropna(subset=[rain, rice, mediator, outcome])
    year = pd.factorize(d.year)[0]
    blocks = [(g[[rain, rice, mediator, outcome]].to_numpy(float), year[d.district_key.eq(k).to_numpy()])
              for k, g in d.groupby("district_key")]

    def paths(sample):
        values = np.vstack([blocks[i][0] for i in sample])
        district = np.repeat(np.arange(len(sample)), [len(blocks[i][0]) for i in sample])
        period = np.concatenate([blocks[i][1] for i in sample])
        Z = np.hstack([np.eye(len(sample))[district], np.eye(year.max() + 1)[period][:, 1:]])
        z, m, w, y = (values - Z @ np.linalg.lstsq(Z, values, rcond=None)[0]).T
        a = z @ m / (z @ z)
        d_, g = np.linalg.lstsq(np.column_stack([m, z]), w, rcond=None)[0]
        e, b, direct = np.linalg.lstsq(np.column_stack([w, m, z]), y, rcond=None)[0]
        return np.array([a, d_, g, e, b, a * d_ * e, a * b, g * e, direct, z @ y / (z @ z)])

    names = ["a_rain_to_rice", "d_rice_to_mediator", "g_rain_to_mediator", "e_mediator_to_payments",
             "b_rice_to_payments", "via_rice_and_mediator", "via_rice_only", "via_mediator_only",
             "direct_rain", "total_rain"]
    point = paths(np.arange(len(blocks)))
    rng = np.random.default_rng(SEED)
    draws = np.array([paths(rng.integers(0, len(blocks), len(blocks))) for _ in range(PAIRS_REPS)])
    out = pd.DataFrame({"path": names, "estimate": point, "boot_se": draws.std(axis=0, ddof=1),
                        "boot_low": np.percentile(draws, 2.5, axis=0),
                        "boot_high": np.percentile(draws, 97.5, axis=0)})
    out.insert(0, "specification", f"{rain} -> {rice} -> {mediator} -> {outcome}")
    out["n"], out["districts"] = len(d), len(blocks)
    return out


def income_and_wages(s3, long, history):
    """Every link through the note's unmeasured node, for farm wages and public works."""
    rain = (history, lambda h: h[["jjas_z"]].to_numpy())
    clean = s3[~s3.wage_suspect]
    wage, work, pay = "log_wage_men_q4", "log_mgnrega_persondays", "log_count_q4"
    models = [
        # Monsoon to wages. Field labour, men, in the harvest quarter unless stated.
        ("rain to wage", s3, wage, ["jjas_z"], rain, {}),
        ("rain to wage, without suspect wages", clean, wage, ["jjas_z"], rain, {}),
        ("rain to wage, October to March", s3, "log_wage_men_post", ["jjas_z"], rain, {}),
        ("rain to wage, full agricultural year", s3, "log_wage_men_year", ["jjas_z"], rain, {}),
        ("rain to wage, women", s3, "log_wage_women_q4", ["jjas_z"], rain, {}),
        ("rain to wage, 2015-2023", long[long.year.between(2015, 2023)], wage, ["jjas_z"], rain, {}),
        # Rice output to wages.
        ("rice to wage", s3, wage, ["log_rice_mt"], None, {}),
        ("rice to wage, without suspect wages", clean, wage, ["log_rice_mt"], None, {}),
        ("rice to wage, October to March", s3, "log_wage_men_post", ["log_rice_mt"], None, {}),
        ("rice to wage, full agricultural year", s3, "log_wage_men_year", ["log_rice_mt"], None, {}),
        ("rice to wage, women", s3, "log_wage_women_q4", ["log_rice_mt"], None, {}),
        ("rice to wage, 2015-2023", long[long.year.between(2015, 2023)], wage, ["log_rice_mt"], None, {}),
        # Wages to payments, and the note's rice comparison once wages are held fixed.
        ("wage to payments", s3, pay, [wage], None, {}),
        ("wage to payments, without suspect wages", clean, pay, [wage], None, {}),
        ("wage to payments, district trends", s3, pay, [wage], None, {"trend": True}),
        ("wage to payments, rupee value", s3, "log_value_q4", [wage], None, {}),
        ("wage to payments, next q1 on October to March wage", s3, "log_count_next_q1", ["log_wage_men_post"], None, {}),
        ("wage and rice to payments", s3, pay, [wage, "log_rice_mt"], None, {}),
        ("wage and rice to payments, district trends", s3, pay, [wage, "log_rice_mt"], None, {"trend": True}),
        # Public works (MGNREGA persondays in the financial year that contains the harvest).
        ("rain to public works", s3, work, ["jjas_z"], rain, {}),
        ("rain to public works, 2014-2024", long, work, ["jjas_z"], rain, {}),
        ("rice to public works", s3, work, ["log_rice_mt"], None, {}),
        ("rice to public works, 2014-2024", long, work, ["log_rice_mt"], None, {}),
        ("public works to payments", s3, pay, [work], None, {}),
        ("public works to payments, district trends", s3, pay, [work], None, {"trend": True}),
        ("public works and rice to payments", s3, pay, [work, "log_rice_mt"], None, {}),
    ]
    rows = []
    for label, df, y, x, placebo, options in models:
        history_, builder = placebo if placebo else (None, None)
        rows.append(estimate(df, y, x, label, history_, builder, **options))
    return pd.concat(rows, ignore_index=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    full = {v: panel(v) for v in ("v3p0", "v2p0")}
    hist = {v: rain_history(v) for v in full}
    study = {v: p[p.year.between(*STUDY)].copy() for v, p in full.items()}
    s3, s2 = study["v3p0"], study["v2p0"]
    full["v3p0"].to_csv(OUT / "district_year_panel.csv", index=False)

    replication(s3, s2).to_csv(OUT / "replication.csv", index=False)

    # 1. Rainfall to rice: output, yield and area, in the note's sample and beyond it.
    rice_outcomes = ["log_rice_mt", "log_rice_yield_kg_ha", "log_rice_area_ha"]
    long = full["v3p0"][full["v3p0"].year.between(2014, 2024)]
    first = pd.concat([
        rain_models(s3, hist["v3p0"], rice_outcomes, "chirps_v3|2018-2023"),
        rain_models(s2, hist["v2p0"], ["log_rice_mt"], "chirps_v2|2018-2023"),
        rain_models(long, hist["v3p0"], ["log_rice_mt"], "chirps_v3|2014-2024"),
    ], ignore_index=True)
    months = ["jun_z", "jul_z", "aug_z", "sep_z"]
    first = pd.concat([first, estimate(s3, "log_rice_mt", months, "chirps_v3|2018-2023|months|linear",
                                       hist["v3p0"], lambda h: h[months].to_numpy())], ignore_index=True)
    first.to_csv(OUT / "rain_to_rice.csv", index=False)

    # Leave one harvest year out of the note's dry and wet comparison and the linear model.
    pd.concat([
        leave_one_year_out(s3, "log_rice_mt", ["jjas_dry", "jjas_wet"]),
        leave_one_year_out(s3, "log_rice_mt", ["jjas_z"]),
    ]).to_csv(OUT / "rain_to_rice_leave_one_year_out.csv", index=False)

    # 2. Rice to payments: the note's adjusted correlation as a regression slope.
    s3 = s3.assign(
        log_count_per_user_q4=s3.log_count_q4 - s3.log_users_q4,
        rice_dependence=(s3.rice_kg_per_person_pre - s3.rice_kg_per_person_pre.mean())
        / s3.rice_kg_per_person_pre.std(),
    )
    s3["log_rice_x_dependence"] = s3.log_rice_mt * s3.rice_dependence
    with_2024 = full["v3p0"][full["v3p0"].year.between(2018, 2024)]
    changes = differences(s3, ["log_count_q4", "log_value_q4", "log_rice_mt"])
    second = [
        estimate(s3, "log_count_q4", ["log_rice_mt"], "q4 count"),
        estimate(s3, "log_count_q3", ["log_rice_mt"], "q3 count (before harvest)"),
        estimate(s3, "log_count_next_q1", ["log_rice_mt"], "next q1 count"),
        estimate(s3, "log_count_next_q2", ["log_rice_mt"], "next q2 count"),
        estimate(s3, "log_value_q4", ["log_rice_mt"], "q4 value"),
        estimate(s3, "log_count_per_user_q4", ["log_rice_mt"], "q4 count per registered user"),
        estimate(s3, "log_users_q4", ["log_rice_mt"], "q4 registered users"),
        estimate(s3, "log_count_q4", ["log_rice_mt"], "q4 count, district trends", trend=True),
        estimate(s3, "log_value_q4", ["log_rice_mt"], "q4 value, district trends", trend=True),
        estimate(changes, "d_log_count_q4", ["d_log_rice_mt"], "q4 count, year-on-year changes",
                 district_effects=False),
        estimate(changes[changes.year.ne(2020)], "d_log_count_q4", ["d_log_rice_mt"],
                 "q4 count, year-on-year changes, without 2020", district_effects=False),
        estimate(changes, "d_log_value_q4", ["d_log_rice_mt"], "q4 value, year-on-year changes",
                 district_effects=False),
        estimate(s3, "log_count_q4", ["log_aghani_mt"], "q4 count, Aghani rice only"),
        estimate(with_2024, "log_count_q4", ["log_rice_mt"], "q4 count, 2018-2024"),
        estimate(s3, "log_count_q4", ["log_rice_mt", "log_rice_x_dependence"],
                 "q4 count, by pre-period rice dependence"),
    ]
    second = pd.concat(second, ignore_index=True)
    second.to_csv(OUT / "rice_to_payments.csv", index=False)
    power(second[second.model.eq("q4 count")]).to_csv(OUT / "power.csv", index=False)
    pd.concat([
        leave_one_year_out(s3, "log_count_q4", ["log_rice_mt"]).assign(model="q4 count"),
        leave_one_year_out(s3, "log_count_q4", ["log_rice_mt"], trend=True).assign(model="q4 count, district trends"),
    ]).to_csv(OUT / "rice_to_payments_leave_one_year_out.csv", index=False)

    # 3. Reduced form: does the monsoon move payments at all?
    reduced = pd.concat([
        rain_models(s3, hist["v3p0"], ["log_count_q4", "log_count_next_q1"], "chirps_v3|2018-2023"),
        rain_models(s2, hist["v2p0"], ["log_count_q4"], "chirps_v2|2018-2023"),
        rain_models(s3, hist["v3p0"], ["log_count_q4", "log_value_q4"], "chirps_v3|2018-2023|district trends",
                    trend=True),
        rain_models(s3, hist["v3p0"], ["log_value_q4"], "chirps_v3|2018-2023"),
    ], ignore_index=True)
    reduced.to_csv(OUT / "rain_to_payments.csv", index=False)

    # 4. The chain as a whole.
    pd.concat([
        mediation(s3, "jjas_z"), mediation(s3, "jas_z"), mediation(s3, "jjas_dry"),
        mediation(s2, "jjas_z").assign(specification=lambda d: d.specification + " (CHIRPS v2)"),
    ]).to_csv(OUT / "mediation.csv", index=False)
    anderson_rubin(s3).to_csv(OUT / "instrument.csv", index=False)

    # 5. The note's unmeasured node: farm wages and public-works employment.
    income_and_wages(s3, long, hist["v3p0"]).to_csv(OUT / "income_and_wages.csv", index=False)
    pd.concat([
        chain(s3, "log_wage_men_q4"),
        chain(s3[~s3.wage_suspect], "log_wage_men_q4").assign(
            specification=lambda d: d.specification + " (without suspect wages)"),
        chain(s3, "log_wage_men_post"),
        chain(s3, "log_mgnrega_persondays"),
    ]).to_csv(OUT / "chain_with_wages.csv", index=False)


if __name__ == "__main__":
    main()
