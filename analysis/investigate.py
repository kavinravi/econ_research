"""Run the exploratory comparisons from the local source tables."""

from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from prepare_sources import DATA, normalize, state

OUT = Path(__file__).resolve().parent / "results" / "exploratory"
OUT.mkdir(parents=True, exist_ok=True)
KEY = ["state", "year", "quarter"]
FY = ["state", "fy_start"]


def read(source, filename):
    return pd.read_csv(DATA / source / filename)


def export(df, name):
    df.to_csv(OUT / name, index=False)


def fit(x, y):
    paired = pd.concat([x, y], axis=1).dropna()
    r = paired.iloc[:, 0].corr(paired.iloc[:, 1])
    return len(paired), r, r**2


def state_panel(source):
    s = read(source, "state_quarter.csv.gz")
    cats = read(source, "transaction_categories.csv.gz")
    cats = cats.loc[cats.state != "india"].pivot(
        index=KEY, columns="category", values="payment_count"
    )
    s = s.merge(cats, on=KEY, validate="1:1")
    assert s[cats.columns].sum(axis=1).eq(s.transaction_count).all()
    # Fiscal year starts on April 1. Keep stock measures only at March quarter-end.
    s["fy_start"] = s.year - s.quarter.eq(1).astype(int)
    return s


def fiscal_panel(s):
    names = ["transaction_count", "transaction_value_inr", "P2P", "Retail", "Utility"]
    flow = s.groupby(FY)[names].sum(min_count=4)
    full = s.groupby(FY).size().eq(4)
    f = (
        flow[full]
        .reset_index()
        .merge(
            s.loc[s.quarter.eq(1), FY + ["registered_users", "registered_merchants"]],
            on=FY,
            validate="1:1",
        )
    )
    for source, name in [
        ("mospi_income", "state_fy.csv"),
        ("mca_registrations", "companies_state_fy.csv"),
        ("mca_registrations", "llps_state_fy.csv"),
        ("dgcis_exports", "state_fy.csv"),
        ("rbi_remittances", "destination_state_fy.csv"),
    ]:
        addition = read(source, name)
        if "months_reported" in addition:
            addition = addition[addition.months_reported.eq(12)].drop(
                columns="months_reported"
            )
        if (
            source == "mospi_income"
        ):  # FY2018-19 Jammu & Kashmir income still includes Ladakh.
            addition = addition[
                ~(addition.state.eq("jammu and kashmir") & addition.fy_start.lt(2019))
            ]
        if source == "dgcis_exports":  # Source has no distinct Ladakh series.
            addition = addition[~addition.state.eq("jammu and kashmir")]
        f = f.merge(addition, on=FY, how="left", validate="1:1")
    f = f.rename(columns={"share_pct": "inward_remittance_share_pct"})
    f["p2p_count_national_share_pct"] = (
        100 * f.P2P / f.groupby("fy_start").P2P.transform("sum")
    )
    export(f, "state_fiscal_year.csv")
    return f


def income_benchmark(latest, legacy):
    # Same geographic sample for payments and lights. Weighted by pixels within state.
    lights = read("viirs_nightlights", "raw/nightlights_district_panel.csv")
    lights = lights[lights.year.eq(2023)].copy()
    lights["state"] = lights.state_name.map(state)
    lights = lights[~lights.state.isin(["andhra pradesh", "jammu and kashmir"])]
    bystate = lights.groupby("state")[["sum", "valid_pixel_count"]].sum()
    bystate["mean_radiance"] = bystate["sum"] / bystate.valid_pixel_count
    d = read("mospi_income", "state_fy.csv").query("fy_start==2023")
    population = read("population", "population_2024.csv")
    d = d.merge(population, on="state", validate="1:1")
    for vintage, p in [("legacy", legacy), ("restated", latest)]:
        q = p[p.year.eq(2024) & p.quarter.eq(1)][
            ["state", "registered_users", "transaction_count", "transaction_value_inr"]
        ]
        q = q.set_index("state").add_prefix(vintage + "_").reset_index()
        d = d.merge(q, on="state", validate="1:1")
        for v in ["registered_users", "transaction_count", "transaction_value_inr"]:
            d[vintage + "_" + v + "_per_resident"] = (
                d[vintage + "_" + v] / d.projected_population_2024
            )
    d = d.merge(bystate[["mean_radiance"]], on="state", how="left", validate="1:1")
    export(d, "income_benchmark.csv")
    common = d.dropna(subset=["mean_radiance", "per_capita_nsdp_inr"])
    fits = []
    for sample, df in [
        ("common lights and payments", common),
        ("all available income", d),
    ]:
        for x in [
            "legacy_registered_users_per_resident",
            "restated_registered_users_per_resident",
            "restated_transaction_count_per_resident",
            "restated_transaction_value_inr_per_resident",
            "mean_radiance",
        ]:
            if x == "mean_radiance" and df is d:
                continue
            n, r, r2 = fit(df[x], df.per_capita_nsdp_inr)
            loo = [
                fit(omit[x], omit.per_capita_nsdp_inr)[2]
                for st in df.state
                for omit in [df[df.state.ne(st)]]
            ]
            fits.append((sample, x, n, r, r2, min(loo), max(loo)))
    export(
        pd.DataFrame(
            fits,
            columns=[
                "sample",
                "predictor",
                "n",
                "pearson_r",
                "r_squared",
                "min_leave_one_out_r2",
                "max_leave_one_out_r2",
            ],
        ),
        "income_fits.csv",
    )
    fig, axes = plt.subplots(
        1, 2, figsize=(9.4, 3.9), sharey=True, layout="constrained"
    )
    for ax, x, label in zip(
        axes,
        ["legacy_registered_users_per_resident", "mean_radiance"],
        [
            "Registered PhonePe users per 100 residents",
            "Mean night-light radiance (nW/cm²/sr)",
        ],
    ):
        scale = 100 if x.startswith("legacy") else 1
        a = common[x] * scale
        b = common.per_capita_nsdp_inr / 100000
        ax.scatter(a, b, c="#226589", s=25, alpha=0.85, zorder=3)
        ax.plot(
            np.sort(a), np.polyval(np.polyfit(a, b, 1), np.sort(a)), color="#c45c30"
        )
        ax.set_xlabel(label)
        ax.grid(axis="y", alpha=0.17)
        ax.set_title(f"R² = {a.corr(b) ** 2:.2f}", loc="left")
        for st in ["goa", "sikkim", "bihar"]:
            i = common.index[common.state.eq(st)]
            if len(i):
                ax.annotate(
                    st.title(),
                    (a.loc[i[0]], b.loc[i[0]]),
                    xytext=(4, -13)
                    if x == "mean_radiance" and st == "sikkim"
                    else (4, 2),
                    textcoords="offset points",
                    fontsize=8,
                )
    axes[0].set_ylabel("FY 2023–24 income (₹ lakh per person)")
    fig.savefig(OUT / "income_and_payments.png", dpi=160)
    plt.close(fig)


def rainfall(s):
    w = read("imd_rainfall", "subdivision_month.csv")
    # Only single, whole state/UT names. The Jammu & Kashmir subdivision includes Ladakh.
    w["state"] = w.subdivision.map(state)
    w = w[w.state.isin(set(s.state) - {"jammu and kashmir"})].copy()
    w["quarter"] = (w.month - 1) // 3 + 1
    w = w.groupby(KEY)[["rain_mm", "normal_mm"]].sum(min_count=3).dropna().reset_index()
    d = w.merge(s, on=KEY, validate="1:1")
    d["rain_anomaly_mm"] = d.rain_mm - d.normal_mm
    d["log_payments_per_user"] = np.log(d.transaction_count / d.registered_users)
    d["log_count"] = np.log(d.transaction_count)
    d["log_value_per_user"] = np.log(d.transaction_value_inr / d.registered_users)
    d["log_retail_per_user"] = np.log(d.Retail / d.registered_users)
    lag_vars = [
        "rain_anomaly_mm",
        "log_payments_per_user",
        "log_count",
        "log_value_per_user",
        "log_retail_per_user",
    ]
    prev = d[KEY + lag_vars].copy()
    prev["year"] += 1
    d = d.merge(
        prev.rename(columns={v: "prev_" + v for v in lag_vars}),
        on=KEY,
        how="left",
        validate="1:1",
    )
    d["rain_change_100mm"] = (d.rain_anomaly_mm - d.prev_rain_anomaly_mm) / 100
    for v in lag_vars[1:]:
        d["yoy_" + v] = d[v] - d["prev_" + v]
    d["period"] = d.year.astype(str) + "Q" + d.quarter.astype(str)
    export(
        d[
            KEY
            + [
                "rain_mm",
                "normal_mm",
                "rain_anomaly_mm",
                "transaction_count",
                "registered_users",
                "rain_change_100mm",
            ]
            + ["yoy_" + v for v in lag_vars[1:]]
        ],
        "state_quarter_rainfall.csv",
    )
    observations = []
    for spec, subset in [
        ("full", d),
        ("study years", d[d.year.le(2024)]),
        (
            "excluding island UTs",
            d[~d.state.isin(["andaman and nicobar islands", "lakshadweep"])],
        ),
    ]:
        for v in lag_vars[1:]:
            y = "yoy_" + v
            sample = subset.dropna(subset=[y, "rain_change_100mm"]).copy()
            model = smf.ols(
                y + " ~ rain_change_100mm + C(state) + C(period)", sample
            ).fit(cov_type="cluster", cov_kwds={"groups": sample.state}, use_t=True)
            beta = model.params["rain_change_100mm"]
            lo, hi = model.conf_int().loc["rain_change_100mm"]
            observations.append(
                (
                    spec,
                    v,
                    len(sample),
                    sample.state.nunique(),
                    beta,
                    100 * np.expm1(beta),
                    100 * np.expm1(lo),
                    100 * np.expm1(hi),
                )
            )
    export(
        pd.DataFrame(
            observations,
            columns=[
                "sample",
                "outcome_log_change_yoy",
                "n",
                "states",
                "log_coefficient",
                "change_pct_per_100mm",
                "ci95_low_pct",
                "ci95_high_pct",
            ],
        ),
        "rainfall_fits.csv",
    )


def district_lights():
    # Two state panels with full one-to-one district-name coverage in both vintages of geography.
    d = read("phonepe_pulse", "district_quarter.csv.gz")
    d = d[d.state.isin(["bihar", "kerala"]) & d.year.between(2018, 2024)].copy()
    d["district_key"] = d.district.str.removesuffix(" district").map(normalize)
    key = ["state", "district_key", "year"]
    annual = d.groupby(key)[["transaction_count", "transaction_value_inr"]].sum(
        min_count=4
    )
    users = d[d.quarter.eq(4)].set_index(key).registered_users
    annual = annual.join(users).reset_index()
    lights = read("viirs_nightlights", "raw/nightlights_district_panel.csv")
    lights["state"] = lights.state_name.map(state)
    lights = lights[
        lights.state.isin(["bihar", "kerala"]) & lights.year.between(2018, 2024)
    ].copy()
    aliases = {
        "kaimur bhabua": "kaimur",
        "purba champaran": "purbi champaran",
        "purnia": "purnea",
        "saran chhapra": "saran",
        "kasaragod": "kasargod",
    }
    lights["district_key"] = lights.district_name.map(normalize).replace(aliases)
    p = annual.merge(
        lights[
            key
            + ["district_id", "district_name", "mean", "median", "valid_pixel_count"]
        ],
        on=key,
        how="outer",
        indicator=True,
        validate="1:1",
    )
    assert (
        p._merge.eq("both").all()
        and len(p) == 52 * 7
        and p.transaction_count.notna().all()
    )
    p = p.drop(columns="_merge").rename(
        columns={"mean": "mean_radiance", "median": "median_radiance"}
    )
    export(p, "bihar_kerala_district_year.csv")
    metrics = ["transaction_count", "transaction_value_inr", "mean_radiance"]
    end = p.loc[p.year.eq(2024)].set_index(["state", "district_key"])[metrics]
    start = p.loc[p.year.eq(2018)].set_index(["state", "district_key"])[metrics]
    changes = np.log(end / start).add_prefix("log_change_").reset_index()
    export(changes, "bihar_kerala_district_changes.csv")


def payment_history_and_emigration(latest):
    history = []
    for vintage in ["phonepe_pulse_legacy", "phonepe_pulse"]:
        data = read(vintage, "transaction_categories.csv.gz")
        india = data[data.state.eq("india")].copy()
        india["share_of_count_pct"] = (
            100
            * india.payment_count
            / india.groupby(["year", "quarter"]).payment_count.transform("sum")
        )
        india["release"] = vintage
        history.append(india)
    export(pd.concat(history, ignore_index=True), "national_payment_mix_by_release.csv")
    data = (
        latest.groupby(["state", "year"])[["P2P", "transaction_count"]]
        .sum(min_count=4)
        .dropna()
        .reset_index()
    )
    clearance = read("mea_emigration", "origin_state_calendar_year.csv")
    # Boundaries for the earlier Jammu and Kashmir clearance reports include Ladakh.
    clearance = clearance[
        ~(
            clearance.state.isin(["jammu and kashmir", "ladakh"])
            & clearance.year.le(2020)
        )
    ]
    data = data.merge(clearance, on=["state", "year"], how="left", validate="1:1")
    export(data, "payments_and_emigration_calendar_year.csv")


def main():
    latest = state_panel("phonepe_pulse")
    legacy = state_panel("phonepe_pulse_legacy")
    payment_history_and_emigration(latest)
    f = fiscal_panel(latest)
    income_benchmark(latest, legacy)
    rainfall(latest)
    district_lights()
    # Within-year comparisons of annual growth remove a common national growth component.
    comparisons = []
    last = f.copy()
    last.fy_start += 1
    keys = FY + [
        "transaction_count",
        "transaction_value_inr",
        "companies",
        "merchandise_exports_usd_million",
    ]
    d = f.merge(last[keys], on=FY, suffixes=("", "_prev"), validate="1:1")
    for outcome in ["companies", "merchandise_exports_usd_million"]:
        metrics = ["transaction_count", outcome]
        good = (d[metrics] > 0).all(axis=1) & (
            d[[x + "_prev" for x in metrics]] > 0
        ).all(axis=1)
        sub = d[good].copy()
        for x in metrics:
            sub[x + "_growth"] = np.log(sub[x] / sub[x + "_prev"])
            sub[x + "_net"] = sub[x + "_growth"] - sub.groupby("fy_start")[
                x + "_growth"
            ].transform("mean")
        n, r, _ = fit(sub.transaction_count_net, sub[outcome + "_net"])
        comparisons.append(
            (outcome, n, sub.state.nunique(), sub.fy_start.min(), sub.fy_start.max(), r)
        )
    export(
        pd.DataFrame(
            comparisons,
            columns=[
                "outcome",
                "n",
                "states",
                "first_fy_start",
                "last_fy_start",
                "within_year_growth_r",
            ],
        ),
        "fiscal_growth_associations.csv",
    )


if __name__ == "__main__":
    main()
