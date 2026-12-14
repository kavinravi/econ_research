"""Panel construction and inference tools for the Bihar rainfall, rice, wages and payments pilot.

Every model has district and harvest-year fixed effects. Standard errors are clustered
by district, with a spatial alternative, a wild cluster bootstrap and, for rainfall
regressors, a randomization test that reassigns whole historical monsoon maps.
"""

import numpy as np
import pandas as pd
from prepare_bihar import district_key
from prepare_pulse import DATA
from scipy import stats

BASELINE = (1991, 2020)  # rainfall normal period used in the original note
MONTHS = {6: "jun", 7: "jul", 8: "aug", 9: "sep"}
WINDOWS = {"jjas": (6, 9), "jas": (7, 9)}
FIELD_OPERATIONS = ["ploughman", "sower", "weeder", "reaper_harvester"]
# Wage windows: the harvest quarter, the post-monsoon half-year and the full agricultural year.
WAGE_WINDOWS = {"q4": (10, 11, 12), "post": (10, 11, 12, 1, 2, 3), "year": tuple(range(1, 13))}


def rain_history(product="v3p0"):
    """District-year rainfall totals and z-scores for every year in the CHIRPS file."""
    r = pd.read_csv(DATA / "chirps_rainfall" / "district_month.csv")
    r = r[r["product"].eq(product)]
    series = {
        name: r[r.month.between(m0, m1)].groupby(["district_key", "year"]).rain_mm.sum()
        for name, (m0, m1) in WINDOWS.items()
    }
    series |= {
        name: r[r.month.eq(m)].set_index(["district_key", "year"]).rain_mm
        for m, name in MONTHS.items()
    }
    out = pd.DataFrame({f"{k}_mm": v for k, v in series.items()}).reset_index()
    base = out[out.year.between(*BASELINE)].groupby("district_key")
    for name in series:
        mean = out.district_key.map(base[f"{name}_mm"].mean())
        sd = out.district_key.map(base[f"{name}_mm"].std())
        out[f"{name}_z"] = (out[f"{name}_mm"] - mean) / sd
        out[f"{name}_pct"] = 100 * (out[f"{name}_mm"] / mean - 1)
    return out


def payments():
    """Restated Pulse counts by district and harvest year for the quarters around harvest."""
    d = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz")
    d = d[d.state.eq("bihar")].assign(district_key=lambda x: x.district.map(district_key))
    frames = []
    # Kharif rice is harvested in October to December. Q1 and Q2 belong to the next year.
    for quarter, shift, name in [(3, 0, "q3"), (4, 0, "q4"), (1, 1, "next_q1"), (2, 1, "next_q2")]:
        q = d[d.quarter.eq(quarter)].assign(year=lambda x: x.year - shift)
        q = q.set_index(["district_key", "year"])[
            ["transaction_count", "transaction_value_inr", "registered_users"]
        ]
        q.columns = [f"count_{name}", f"value_{name}", f"users_{name}"]
        frames.append(q)
    return pd.concat(frames, axis=1).reset_index()


def rice():
    c = pd.read_csv(DATA / "bihar_des_crops" / "district_crop_year.csv")
    c = c[c.crop.eq("rice")].rename(columns={"agri_year_start": "year"})
    key = ["district_key", "year"]
    # Kharif rice is the Aghani (winter) plus Bhadai (autumn) crop, as in the original note.
    kharif = c[c.season.isin(["aghani", "bhadai"])].groupby(key)[["area_ha", "production_mt"]].sum()
    kharif.columns = ["rice_area_ha", "rice_mt"]
    kharif["rice_yield_kg_ha"] = 1000 * kharif.rice_mt / kharif.rice_area_ha
    aghani = c[c.season.eq("aghani")].set_index(key).production_mt.rename("aghani_mt")
    return kharif.join(aghani).reset_index()


def census():
    c = pd.read_csv(DATA / "population" / "raw" / "bihar_district_a01_2011.csv")
    c["district_key"] = c.district_name.map(district_key)
    wide = c.pivot(index="district_key", columns="residence", values="population")
    area = c[c.residence.eq("Total")].set_index("district_key").area_km2
    return pd.DataFrame(
        {
            "population_2011": wide["Total"],
            "rural_share_2011": wide["Rural"] / wide["Total"],
            "area_km2": area,
        }
    ).reset_index()


def farm_wages():
    """Field-labour daily wage by district and harvest year, from Agricultural Wages in India.

    The agricultural year runs July to June, so harvest year 2018 uses the 2018-19 volume.
    Each month's wage is the mean over the four field operations and reporting centres.
    """
    w = pd.read_csv(DATA / "awi_wages" / "district_month.csv")
    w = w[w.occupation.isin(FIELD_OPERATIONS)]
    key = ["district_key", "agri_year_start", "sex"]
    monthly = w.groupby([*key, "month"]).wage_inr_per_day.mean().reset_index()
    columns = {}
    for name, months in WAGE_WINDOWS.items():
        mean = monthly[monthly.month.isin(months)].groupby(key).wage_inr_per_day.mean().unstack("sex")
        columns |= {f"wage_{sex}_{name}": mean[sex] for sex in ("men", "women")}
    out = pd.DataFrame(columns).reset_index().rename(columns={"agri_year_start": "year"})
    # Some centres report wages far below every neighbour (90 rupees against 300), printed
    # that way in the source. They are kept and flagged for a robustness check.
    typical = out.groupby("year").wage_men_q4.transform("median")
    out["wage_suspect"] = out.wage_men_q4 < 0.5 * typical
    return out


def public_works():
    """MGNREGA employment by district. Financial year April to March, labelled by its first year."""
    m = pd.read_csv(DATA / "mgnrega_employment" / "district_fy.csv")
    m = m.rename(columns={"fy_start": "year", "persondays": "mgnrega_persondays",
                          "households_worked": "mgnrega_households"})
    return m[["district_key", "year", "mgnrega_persondays", "mgnrega_households"]]


def panel(product="v3p0"):
    """One row per district and harvest year, 2014 onward. Payments begin in 2018."""
    p = rice().merge(rain_history(product), on=["district_key", "year"], validate="1:1")
    p = p.merge(payments(), on=["district_key", "year"], how="left", validate="1:1")
    p = p.merge(farm_wages(), on=["district_key", "year"], how="left", validate="1:1")
    p = p.merge(public_works(), on=["district_key", "year"], how="left", validate="1:1")
    p["wage_suspect"] = p.wage_suspect.eq(True)  # district-years without a wage are not suspect
    p = p.merge(census(), on="district_key", validate="m:1")
    p = p.merge(
        pd.read_csv(DATA / "boundaries" / "bihar_district_centroids.csv"),
        on="district_key",
        validate="m:1",
    )
    # Rice dependence is fixed before the study period: 2014-2017 mean output per 2011 resident.
    pre = p[p.year.between(2014, 2017)].groupby("district_key").rice_mt.mean()
    p["rice_kg_per_person_pre"] = 1000 * p.district_key.map(pre) / p.population_2011
    for name in ["rice_mt", "rice_area_ha", "rice_yield_kg_ha", "aghani_mt"]:
        p[f"log_{name}"] = np.log(p[name])
    for name in [c for c in p.columns if c.startswith(("count_", "value_", "users_", "wage_men", "wage_women", "mgnrega_"))]:
        p[f"log_{name}"] = np.log(p[name])
    for window in WINDOWS:
        p[f"{window}_dry"] = (p[f"{window}_z"] < -1).astype(float)
        p[f"{window}_wet"] = (p[f"{window}_z"] > 1).astype(float)
        p[f"{window}_z2"] = p[f"{window}_z"] ** 2
    return p.sort_values(["district_key", "year"]).reset_index(drop=True)


def distance_km(lon, lat):
    lon, lat = np.radians(lon), np.radians(lat)
    dlon, dlat = lon[:, None] - lon[None, :], lat[:, None] - lat[None, :]
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.sin(dlon / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def dummies(values):
    codes = pd.factorize(values)[0]
    return np.eye(codes.max() + 1)[codes], codes


class Fit:
    """OLS with district and year effects absorbed. Coefficients refer to the x columns."""

    def __init__(self, df, y, x, trend=False, district_effects=True):
        df = df.dropna(subset=[y, *x]).reset_index(drop=True)
        self.df, self.yname, self.xnames, self.trend = df, y, list(x), trend
        self.y = df[y].to_numpy(float)
        self.X = df[self.xnames].to_numpy(float)
        D, self.group = dummies(df.district_key)
        T, self.period = dummies(df.year)
        # First-differenced models drop the district effects and keep the year effects.
        Z = [D, T[:, 1:]] if district_effects else [T]
        if trend:  # district-specific linear trends absorb uneven adoption growth
            Z.append(D * (df.year.to_numpy(float) - df.year.mean())[:, None])
        Z = np.hstack(Z)
        self.MZ = np.eye(len(df)) - Z @ np.linalg.pinv(Z)
        self.Xt, self.yt = self.MZ @ self.X, self.MZ @ self.y
        self.bread = np.linalg.inv(self.Xt.T @ self.Xt)
        self.beta = self.bread @ self.Xt.T @ self.yt
        self.resid = self.yt - self.Xt @ self.beta
        self.n, self.k = self.X.shape
        self.G = self.group.max() + 1
        # District effects and trends are nested in the clusters and are not counted.
        self.k_dof = self.k + T.shape[1]
        self.correction = self.G / (self.G - 1) * (self.n - 1) / (self.n - self.k_dof)
        self.dist = distance_km(df.lon.to_numpy(), df.lat.to_numpy())

    def _sandwich(self, weights):
        scores = self.Xt * self.resid[:, None]
        return self.bread @ (scores.T @ weights @ scores) @ self.bread

    def cov_cluster(self):
        sums = np.zeros((self.G, self.k))
        np.add.at(sums, self.group, self.Xt * self.resid[:, None])
        return self.correction * self.bread @ (sums.T @ sums) @ self.bread

    def with_x(self, X):
        """Same sample, outcome and fixed effects with a replacement regressor matrix."""
        other = object.__new__(Fit)
        other.__dict__.update(self.__dict__)
        other.X = np.asarray(X, float)
        other.k = other.X.shape[1]
        other.Xt = self.MZ @ other.X
        other.bread = np.linalg.inv(other.Xt.T @ other.Xt)
        other.beta = other.bread @ other.Xt.T @ self.yt
        other.resid = self.yt - other.Xt @ other.beta
        return other

    def cov_conley(self, cutoff_km=150.0):
        """Arbitrary dependence within a district, Bartlett spatial decay within a year."""
        same_district = self.group[:, None] == self.group[None, :]
        same_year = self.period[:, None] == self.period[None, :]
        w = np.where(same_year, np.clip(1 - self.dist / cutoff_km, 0, None), 0.0)
        w[same_district] = 1.0
        return self.correction * self._sandwich(w)

    def table(self, cutoff_km=150.0):
        se = np.sqrt(np.diag(self.cov_cluster()))
        t = self.beta / se
        crit = stats.t.ppf(0.975, self.G - 1)
        return pd.DataFrame(
            {
                "outcome": self.yname,
                "term": self.xnames,
                "estimate": self.beta,
                "se_cluster": se,
                "t": t,
                "p_cluster": 2 * stats.t.sf(np.abs(t), self.G - 1),
                "ci_low": self.beta - crit * se,
                "ci_high": self.beta + crit * se,
                "se_conley": np.sqrt(np.clip(np.diag(self.cov_conley(cutoff_km)), 0, None)),
                "n": self.n,
                "districts": self.G,
                "trend": self.trend,
            }
        )

    def wald(self, cov=None):
        """Joint test that every x coefficient is zero, F reference with G - 1 df."""
        cov = self.cov_cluster() if cov is None else cov
        w = float(self.beta @ np.linalg.solve(cov, self.beta)) / self.k
        return w, stats.f.sf(w, self.k, self.G - 1)

    def partial_r(self, j=0):
        """Correlation between y and x_j after removing the fixed effects and other x."""
        q = self._q(j)
        ey = self.yt if self.k == 1 else self._residualize(self.yt, j)
        return float(q @ ey / np.sqrt((q @ q) * (ey @ ey)))

    def _residualize(self, v, j):
        others = np.delete(self.Xt, j, axis=1)
        return v - others @ np.linalg.lstsq(others, v, rcond=None)[0]

    def _q(self, j):
        return self.Xt[:, j] if self.k == 1 else self._residualize(self.Xt[:, j], j)

    def _wild_weights(self, reps, seed):
        rng = np.random.default_rng(seed)
        return rng.choice([-1.0, 1.0], size=(self.G, reps))[self.group]

    def _wild_p(self, j, b0, weights):
        """Restricted wild cluster bootstrap-t (Rademacher weights by district)."""
        q = self._q(j)
        qq = q @ q
        M = self.MZ - self.Xt @ self.bread @ self.Xt.T
        y0 = self.yt - b0 * self.Xt[:, j]
        restricted = y0 if self.k == 1 else self._residualize(y0, j)
        cluster = np.eye(self.G)[self.group].T

        def tstat(numerator, residuals):
            s = cluster @ (q[:, None] * residuals)
            return numerator / np.sqrt(self.correction * (s**2).sum(axis=0))

        observed = tstat(np.array([q @ y0]), (M @ self.y)[:, None])[0]
        # MZ is reapplied because year effects do not commute with the district weights.
        draws = self.MZ @ (weights * restricted[:, None])
        boot = tstat(q @ draws, M @ draws)
        return float((np.abs(boot) >= abs(observed) - 1e-12).mean())

    def wild(self, j=0, reps=9999, seed=0, level=0.05):
        """Bootstrap p-value for a zero coefficient and the interval from test inversion."""
        w = self._wild_weights(reps, seed)
        p = self._wild_p(j, 0.0, w)
        b, se = self.beta[j], np.sqrt(self.cov_cluster()[j, j])
        bounds = []
        for sign in (-1, 1):
            inside, outside = b, b + sign * 2 * stats.t.ppf(0.975, self.G - 1) * se
            while self._wild_p(j, outside, w) >= level:
                outside += sign * se
            for _ in range(18):
                mid = (inside + outside) / 2
                if self._wild_p(j, mid, w) >= level:
                    inside = mid
                else:
                    outside = mid
            bounds.append((inside + outside) / 2)
        return p, bounds[0], bounds[1]


def placebo_rain_test(fit, history, builder, reps=4999, seed=0):
    """Randomization test for the rainfall terms of a fitted model.

    Each draw hands the sample years a random set of distinct historical monsoons,
    keeping every year's full spatial map intact. This respects spatial correlation
    in rainfall and is valid under the null that the outcome ignores rainfall, if
    monsoon years are exchangeable. `builder` turns a frame holding the reassigned
    rainfall history columns into the model's regressor matrix. Returns one p-value
    per term, a joint p-value and the clustered test's placebo rejection rate.
    """
    rng = np.random.default_rng(seed)
    t_obs = fit.beta / np.sqrt(np.diag(fit.cov_cluster()))
    w_obs = fit.wald()[0]
    years = np.sort(fit.df.year.unique())
    pool = np.sort(history.year.unique())
    columns = [c for c in history.columns if c not in ("district_key", "year")]
    wide = {c: history.pivot(index="district_key", columns="year", values=c) for c in columns}
    rows = wide[columns[0]].index.get_indexer(fit.df.district_key)
    position = pd.Series(np.arange(len(pool)), index=pool)
    t_draws, w_draws = [], []
    for _ in range(reps):
        mapping = pd.Series(rng.choice(pool, size=len(years), replace=False), index=years)
        cols = position[mapping[fit.df.year].to_numpy()].to_numpy()
        fake = pd.DataFrame({c: wide[c].to_numpy()[rows, cols] for c in columns})
        X = builder(fake)
        # A draw can leave a term with no variation inside districts and years, for
        # example no dry district-year at all. Such a term gets a zero statistic.
        keep = np.linalg.norm(fit.MZ @ X, axis=0) > 1e-8
        t, w = np.zeros(fit.k), 0.0
        if keep.any() and np.linalg.matrix_rank(fit.MZ @ X[:, keep]) == keep.sum():
            f = fit.with_x(X[:, keep])
            t[keep] = f.beta / np.sqrt(np.diag(f.cov_cluster()))
            w = f.wald()[0] * keep.sum() / fit.k
        t_draws.append(t)
        w_draws.append(w)
    t_draws, w_draws = np.array(t_draws), np.array(w_draws)
    p_terms = (1 + (np.abs(t_draws) >= np.abs(t_obs)).sum(axis=0)) / (reps + 1)
    p_joint = (1 + (w_draws >= w_obs).sum()) / (reps + 1)
    # Share of placebo monsoons that the clustered t-test would call significant at 5%.
    # A correctly sized test gives 0.05. More means the clustered errors are too small.
    false_positive = (np.abs(t_draws) > stats.t.ppf(0.975, fit.G - 1)).mean(axis=0)
    return p_terms, float(p_joint), false_positive


def demean_two_way(values, district, year):
    """Exact two-way within transformation for a balanced panel (rows district by year)."""
    grid = values.reshape(district, year, -1)
    grid = grid - grid.mean(axis=1, keepdims=True) - grid.mean(axis=0, keepdims=True) + grid.mean(
        axis=(0, 1), keepdims=True
    )
    return grid.reshape(district * year, -1)


def posterior_normal(estimate, se, prior_mean, prior_sd):
    """Normal prior updated with a normal likelihood for the estimate (robust se)."""
    precision = 1 / se**2 + 1 / prior_sd**2
    mean = (estimate / se**2 + prior_mean / prior_sd**2) / precision
    return mean, np.sqrt(1 / precision)
