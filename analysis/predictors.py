"""Shared tools for testing whether an outside series predicts PhonePe payments.

Keys: every source is joined to the restated Pulse panels on the Pulse spelling of the
state and, for districts, on the Pulse district label. `match_districts` builds the
crosswalk from a source's own district names and reports every name it could not place.
"""

import fcntl
import re
from difflib import SequenceMatcher

import numpy as np
import pandas as pd
from prepare_pulse import DATA, normalize
from scipy import sparse, stats

STATE_ALIASES = {
    "a and n islands": "andaman and nicobar islands",
    "andaman and nicobar": "andaman and nicobar islands",
    "andaman and nicobar island": "andaman and nicobar islands",
    "andaman nicobar": "andaman and nicobar islands",
    "andaman nicobar islands": "andaman and nicobar islands",
    "arunanchal pradesh": "arunachal pradesh",
    "chattisgarh": "chhattisgarh",
    "chhatisgarh": "chhattisgarh",
    "dadra and nagar haveli": "dadra and nagar haveli and daman and diu",
    "daman and diu": "dadra and nagar haveli and daman and diu",
    "dnh and dd": "dadra and nagar haveli and daman and diu",
    "the dadra and nagar haveli and daman and diu": "dadra and nagar haveli and daman and diu",
    "delhi nct": "delhi",
    "nct of delhi": "delhi",
    "nct delhi": "delhi",
    "new delhi": "delhi",
    "jammu kashmir": "jammu and kashmir",
    "jammu and kashmir ut": "jammu and kashmir",
    "j and k": "jammu and kashmir",
    "ladakh ut": "ladakh",
    "lakshwadeep": "lakshadweep",
    "orissa": "odisha",
    "pondicherry": "puducherry",
    "tamilnadu": "tamil nadu",
    "telengana": "telangana",
    "uttaranchal": "uttarakhand",
    "uttrakhand": "uttarakhand",
}
NUMBER_WORDS = {"24": "twenty four"}


def state_key(name):
    """Pulse spelling of a state or union territory name."""
    key = normalize(str(name))
    return STATE_ALIASES.get(key, key)


def district_key(name):
    """Lower-case district name without punctuation or the word 'district'."""
    words = [NUMBER_WORDS.get(w, w) for w in normalize(str(name)).split()]
    return " ".join(w for w in words if w not in {"district", "dist"})


def pulse_districts():
    """State, Pulse district label and matching key for every district in the restated release."""
    d = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz", usecols=["state", "district"])
    d = d.drop_duplicates().sort_values(["state", "district"], ignore_index=True)
    return d.assign(district_key=d.district.map(district_key))


def _similarity(a, b):
    squeeze = SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio()
    tokens = SequenceMatcher(None, " ".join(sorted(a.split())), " ".join(sorted(b.split()))).ratio()
    return max(squeeze, tokens)


def match_districts(source, aliases=None, cutoff=0.84, margin=0.05):
    """Crosswalk from a source's (state, district) names to Pulse district labels.

    `source` needs columns `state` and `district`. `aliases` maps (state, source district key)
    to a Pulse district key, for renamed or re-spelled districts that fuzzy matching cannot
    or should not decide. Names are matched within a state: exact key, then alias, then the
    closest unused Pulse key when it clears `cutoff` and beats the runner-up by `margin`.
    Returns one row per distinct source name with `pulse_district` (missing when unmatched),
    `method` and `score`. Review every fuzzy row before using the crosswalk.
    """
    aliases = {(state_key(s), district_key(d)): district_key(p) for (s, d), p in (aliases or {}).items()}
    names = source[["state", "district"]].drop_duplicates().rename(columns={"district": "source_district"})
    names = names.assign(state=names.state.map(state_key), source_key=names.source_district.map(district_key))
    pulse = pulse_districts()
    rows = []
    for state, group in names.groupby("state"):
        labels = pulse[pulse.state.eq(state)].set_index("district_key").district.to_dict()
        pending = []
        for name, key in zip(group.source_district, group.source_key):
            alias = aliases.get((state, key))
            if key in labels:
                rows.append((state, name, labels[key], "exact", 1.0))
            elif alias in labels:
                rows.append((state, name, labels[alias], "alias", 1.0))
            else:
                pending.append((name, key))
        used = {label for s, _, label, _, _ in rows if s == state}
        free = {k: v for k, v in labels.items() if v not in used}
        for name, key in pending:
            scores = sorted(((_similarity(key, k), k) for k in free), reverse=True)
            best, runner = (scores + [(0.0, None)] * 2)[:2]
            if best[0] >= cutoff and best[0] - runner[0] >= margin:
                rows.append((state, name, free[best[1]], "fuzzy", round(best[0], 3)))
            else:
                rows.append((state, name, None, "unmatched", round(best[0], 3)))
    out = pd.DataFrame(rows, columns=["state", "source_district", "pulse_district", "method", "score"])
    return out.sort_values(["state", "source_district"], ignore_index=True)


def strip_notes(text):
    """Drop footnote markers such as * or (P) that publishers attach to place names."""
    return re.sub(r"\s*(\(.*?\)|[*#@$^]+)\s*$", "", str(text)).strip()


# ---------------------------------------------------------------------------------------
# Panels and models
# ---------------------------------------------------------------------------------------

OUTCOMES = ["log_count", "log_value", "log_count_per_user", "log_users"]


def pulse_panel(level="district"):
    """Restated Pulse panel with a unit key, a quarter index `t` and log outcomes."""
    d = pd.read_csv(DATA / "phonepe_pulse" / f"{level}_quarter.csv.gz")
    d["unit"] = d.state if level == "state" else d.state + "|" + d.district
    d["t"] = d.year * 4 + d.quarter - 1
    count, value, users = d.transaction_count, d.transaction_value_inr, d.registered_users
    d["log_count"] = np.log(count.where(count > 0))
    d["log_value"] = np.log(value.where(value > 0))
    d["log_users"] = np.log(users.where(users > 0))
    d["log_count_per_user"] = d.log_count - d.log_users
    d["log_ticket"] = d.log_value - d.log_count
    if level == "state":  # counts by published category: person-to-person, retail, utility
        c = pd.read_csv(DATA / "phonepe_pulse" / "transaction_categories.csv.gz")
        c = c.pivot(index=["state", "year", "quarter"], columns="category", values="payment_count")
        c = np.log(c.where(c > 0)).rename(columns=lambda name: f"log_{name.lower()}_count").reset_index()
        d = d.merge(c, how="left", on=["state", "year", "quarter"], validate="one_to_one")
    return d.sort_values(["unit", "t"], ignore_index=True)


def census_clusters():
    """Census 2011 district code -> cluster and Pulse district -> cluster, as two Series.

    A cluster is the smallest group of 2011 districts that no present-day district straddles,
    so Pulse and census counts can both be summed to it. Delhi is one cluster.
    """
    c = pd.read_csv(DATA / "boundaries" / "india_district_crosswalk.csv", dtype={"other_parent_codes": "string"})
    c = c.dropna(subset=["census2011_cluster"])
    pulse = pd.Series(c.census2011_cluster.astype(int).to_numpy(), index=c.state + "|" + c.district)
    main = c[["census2011_code", "census2011_cluster"]].rename(columns={"census2011_code": "code"})
    other = c.assign(code=c.other_parent_codes.str.split(r"[,;|]\s*"))[["code", "census2011_cluster"]].explode("code")
    codes = pd.concat([main, other]).dropna().astype(float).astype(int).drop_duplicates().set_index("code").census2011_cluster
    assert codes.index.is_unique and pulse.index.is_unique
    return codes, pulse


def cluster_panel():
    """Pulse summed to Census 2011 clusters by quarter, with the same log outcomes as `pulse_panel`."""
    _, pulse = census_clusters()
    d = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz")
    d["cluster"] = (d.state + "|" + d.district).map(pulse)
    sums = ["transaction_count", "transaction_value_inr", "registered_users"]
    d = d.dropna(subset=["cluster"]).groupby(["state", "cluster", "year", "quarter"], as_index=False)[sums].sum(min_count=1)
    assert d.groupby("cluster").state.nunique().max() == 1
    d["cluster"] = d.cluster.astype(int)
    d["unit"], d["t"] = d.cluster, d.year * 4 + d.quarter - 1
    d["log_count"] = np.log(d.transaction_count.where(d.transaction_count > 0))
    d["log_value"] = np.log(d.transaction_value_inr.where(d.transaction_value_inr > 0))
    d["log_users"] = np.log(d.registered_users.where(d.registered_users > 0))
    d["log_count_per_user"] = d.log_count - d.log_users
    return d.sort_values(["unit", "t"], ignore_index=True)


def within_fit(df, y, xs, absorb=("state",)):
    """Joint fit of `y` on `xs` after absorbing fixed effects: coefficients and within R-squared."""
    d = df.dropna(subset=[y, *xs, *absorb])
    Z = _absorb(d[[y, *xs]].to_numpy(float), [pd.factorize(d[a])[0] for a in absorb])
    beta = np.linalg.lstsq(Z[:, 1:], Z[:, 0], rcond=None)[0]
    resid = Z[:, 0] - Z[:, 1:] @ beta
    return pd.Series(beta, index=xs), 1 - float(resid @ resid) / float(Z[:, 0] @ Z[:, 0]), len(d)


def held_out_state_r2(df, y, xs, group="state"):
    """Within-state R-squared when each state's districts are predicted from the other states' coefficients."""
    d = df.dropna(subset=[y, *xs, group])
    d = d[d.groupby(group)[y].transform("size") > 1]
    Z = _absorb(d[[y, *xs]].to_numpy(float), [pd.factorize(d[group])[0]])
    states = d[group].to_numpy()
    error = 0.0
    for s in np.unique(states):
        test = states == s
        beta = np.linalg.lstsq(Z[~test, 1:], Z[~test, 0], rcond=None)[0]
        error += float(((Z[test, 0] - Z[test, 1:] @ beta) ** 2).sum())
    return 1 - error / float(Z[:, 0] @ Z[:, 0])


def grouped_state_panel(groups):
    """State Pulse panel summed to groups of states (`groups` maps a state to its group's name).

    For sources that report several states as one row. Clusters are the groups.
    """
    d = pd.read_csv(DATA / "phonepe_pulse" / "state_quarter.csv.gz")
    d["state"] = d.state.map(lambda s: groups.get(s, s))
    sums = ["transaction_count", "transaction_value_inr", "registered_users"]
    d = d.groupby(["state", "year", "quarter"], as_index=False)[sums].sum(min_count=1)
    d["unit"], d["t"] = d.state, d.year * 4 + d.quarter - 1
    d["log_count"], d["log_value"], d["log_users"] = np.log(d.transaction_count), np.log(d.transaction_value_inr), np.log(d.registered_users)
    d["log_count_per_user"] = d.log_count - d.log_users
    return d.sort_values(["unit", "t"], ignore_index=True)


def earlier(df, cols, k):
    """Values of `cols` k quarters earlier for the same unit (k < 0 looks ahead)."""
    cols = [cols] if isinstance(cols, str) else list(cols)
    past = df[["unit", "t", *cols]].assign(t=lambda x: x.t + k)
    return df[["unit", "t"]].merge(past, how="left", on=["unit", "t"], validate="many_to_one")[cols].set_axis(df.index)


def change(df, col, k=4):
    """k-quarter change within a unit, missing wherever either end is missing."""
    return df[col] - earlier(df, col, k)[col]


def capped_change(df, outcome="log_count", k=4, group="t", cap=3.0, rounds=5):
    """k-quarter change in `outcome` with erratic movements pulled back to a cap.

    District movements are heavy-tailed: a twentieth of the districts, mostly small ones in the
    north-east and Jammu and Kashmir, carry half of the unexplained variance, and least squares
    listens to them most. Here each movement is measured against the place's own average and its
    group's average that quarter ("t": all places, "state_t": the places of its state). Where
    that residual is more than `cap` robust standard deviations from zero (1.4826 x the quarter's
    median absolute residual) the change is moved back to the cap. The averages are then
    recomputed from the capped values, `rounds` times. Nothing about any predictor is used.
    """
    dy = change(df, outcome, k)
    ok = dy.notna().to_numpy()
    groups = df.t.astype(str) if group == "t" else df.state + "|" + df.t.astype(str)
    codes = [pd.factorize(df.unit[ok])[0], pd.factorize(groups[ok])[0]]
    raw, quarter = dy[ok].to_numpy(float), df.t[ok].to_numpy()
    capped = raw.copy()
    for _ in range(rounds):
        fitted = capped - _absorb(capped, codes)[:, 0]
        resid = pd.Series(raw - fitted)
        limit = cap * 1.4826 * resid.abs().groupby(quarter).transform("median")
        capped = fitted + resid.clip(-limit, limit).to_numpy()
    out = dy.copy()
    out[ok] = capped
    return out


def _absorb(M, codes, tol=1e-9):
    """Sweep group means out of each column of M for every set of integer group codes."""
    M = np.array(M, float)
    M = M[:, None] if M.ndim == 1 else M
    sums = [sparse.csr_matrix((np.ones(len(c)), (c, np.arange(len(c))))) for c in codes]
    inverse = [1 / np.asarray(S.sum(axis=1)).ravel() for S in sums]
    for _ in range(500):
        step = 0.0
        for S, inv in zip(sums, inverse):
            means = S.T @ ((S @ M) * inv[:, None])
            step = max(step, float(np.abs(means).max(initial=0.0)))
            M -= means
        if step < tol * max(1.0, float(np.abs(M).max(initial=0.0))) or len(sums) == 1:
            break
    return M


class Within:
    """OLS with absorbed fixed effects. Inference on the first regressor in `x`.

    Standard errors are clustered (default by state). `wild()` gives the restricted wild
    cluster bootstrap-t p-value, the safer number when clusters are few or unequal.
    """

    def __init__(self, df, y, x, absorb=("unit", "t"), cluster="state"):
        x = [x] if isinstance(x, str) else list(x)
        df = df.dropna(subset=[y, *x, *absorb, cluster])
        self.y, self.x, self.n = y, x, len(df)
        self.codes = [pd.factorize(df[a])[0] for a in absorb]
        self.group = pd.factorize(df[cluster])[0]
        self.G = self.group.max() + 1
        Z = _absorb(df[[y, *x]].to_numpy(float), self.codes)
        self.yt, self.Xt = Z[:, 0], Z[:, 1:]
        self.q = self._partial(self.Xt[:, 0])  # regressor of interest net of the others
        self.ey = self._partial(self.yt)
        self.qq = float(self.q @ self.q)
        self.beta = float(self.q @ self.ey) / self.qq
        self.resid = self.ey - self.beta * self.q
        self.correction = self.G / (self.G - 1) * (self.n - 1) / (self.n - len(x))
        self.se = self._se(self.resid[:, None])[0]
        self.partial_r2 = self.beta**2 * self.qq / float(self.ey @ self.ey)
        self.units = df[absorb[0]].nunique()

    def _partial(self, v):
        others = self.Xt[:, 1:]
        if others.shape[1] == 0:
            return v
        return v - others @ np.linalg.lstsq(others, v, rcond=None)[0]

    def _se(self, resid):
        S = sparse.csr_matrix((self.q, (self.group, np.arange(self.n))), shape=(self.G, self.n))
        return np.sqrt(self.correction * ((S @ resid) ** 2).sum(axis=0)) / self.qq

    def wild(self, reps=4999, seed=0, null=0.0):
        """Bootstrap p-value for the first coefficient equal to `null`."""
        rng = np.random.default_rng(seed)
        webb = np.sqrt(np.array([0.5, 1.0, 1.5]))
        points = np.array([-1.0, 1.0]) if self.G >= 12 else np.concatenate([-webb, webb])
        restricted = self.ey - null * self.q
        observed = abs(self.beta - null) / self.se
        exceed, done = 0, 0
        while done < reps:
            b = min(500, reps - done)
            draws = rng.choice(points, size=(self.G, b))[self.group] * restricted[:, None]
            draws = _absorb(draws, self.codes)
            others = self.Xt[:, 1:]
            if others.shape[1]:
                draws -= others @ np.linalg.lstsq(others, draws, rcond=None)[0]
            coef = self.q @ draws / self.qq
            t = np.abs(coef) / self._se(draws - np.outer(self.q, coef))
            exceed += int((t >= observed - 1e-12).sum())
            done += b
        return exceed / reps

    def row(self, wild=False, **labels):
        t = self.beta / self.se
        crit = stats.t.ppf(0.975, self.G - 1)
        out = {
            **labels,
            "outcome": self.y,
            "term": self.x[0],
            "estimate": self.beta,
            "se": self.se,
            "ci_low": self.beta - crit * self.se,
            "ci_high": self.beta + crit * self.se,
            "p": 2 * stats.t.sf(abs(t), self.G - 1),
            "partial_r2": self.partial_r2,
            "n": self.n,
            "units": self.units,
            "clusters": self.G,
        }
        if wild:
            out["p_wild"] = self.wild()
        return out


def growth_tests(df, x, outcomes=OUTCOMES, k=4, shifts=(0, 1, -4), controls=(), wild=True, **labels):
    """Does the k-quarter change in `x` move with the k-quarter change in payments?

    Unit and quarter fixed effects, so each unit is compared with its own average growth and
    with the all-India change that quarter. `shift` moves the regressor: 0 is the same quarter,
    1 uses the previous quarter's change, and -4 uses next year's change. A next-year coefficient
    as large as the same-quarter one says the two series share a trend, not that x leads payments.
    """
    d = df.copy()
    d["dx"] = change(d, x, k)
    rows = []
    for outcome in outcomes:
        d["dy"] = change(d, outcome, k)
        for shift in shifts:
            d["dx_shift"] = earlier(d, "dx", shift)["dx"] if shift else d.dx
            fit = Within(d, "dy", ["dx_shift", *controls])
            rows.append(fit.row(wild=wild, **labels) | {"outcome": outcome, "term": x, "shift": shift, "k": k})
    return pd.DataFrame(rows)


def holdout_tests(df, xs, outcome="log_count", shift=0, years=(2023, 2024, 2025, 2026), k=4, group="t", rows=None, draws=1999, cap=None, window=None, **labels):
    """Does a rule learned in earlier years explain differences between places in a later year?

    No past payments enter as a predictor. The outcome is the k-quarter change in log payments
    and each series in `xs` enters as its own k-quarter change (moved `shift` quarters earlier).
    Both sides are measured against the mean of the place's `group` that quarter: all places
    ("t") or the places of its state ("state_t"). The benchmark says every place changed by its
    group's mean, which is all that can be said without outside data. The model adds
    coefficient x relative change in x, with coefficients fitted on all earlier quarters.

    `r2_oos` is the share of the benchmark's squared error that the model removes in the
    evaluation year (negative when the rule misleads), `gain_pct` the same as a fall in
    root-mean-square error and `r2_train` the share on the fitting quarters. `r2_oos_main` uses
    instead the coefficients of the main tests, which also set aside each place's average growth
    (unit fixed effects). `corr_oos` is the correlation between predicted and actual relative
    change in the evaluation year: it stays positive when the direction of a link holds but its
    size does not. The pooled interval resamples states. `rows` is an optional mask of the
    unit-quarters to use, so that several models can share one sample. `cap` swaps the outcome
    for `capped_change`, so that a few erratic places do not decide the result. `window` fits the
    rule on only that many years before the evaluation year, for a relation whose size drifts.
    """
    xs = [xs] if isinstance(xs, str) else list(xs)
    d = df[["unit", "state", "year", "quarter", "t"]].copy()
    d["dy"] = change(df, outcome, k) if cap is None else capped_change(df, outcome, k, group, cap)
    for x in xs:
        d[x] = change(df, x, k)
    if shift:
        d[xs] = earlier(d, xs, shift)
    d["group"] = d.t.astype(str) if group == "t" else d.state + "|" + d.t.astype(str)
    d = d.dropna() if rows is None else d[np.asarray(rows, bool)].dropna()
    d = d[d.groupby("group").unit.transform("size") > 1].reset_index(drop=True)  # a place alone in its group has nothing to be compared with
    relative = d[["dy", *xs]] - d.groupby("group")[["dy", *xs]].transform("mean")
    y, X = relative.dy.to_numpy(float), relative[xs].to_numpy(float)
    rows, errors = [], []
    for year in years:
        train, test = ((d.year < year) & (d.year >= year - (window or 9999))).to_numpy(), (d.year == year).to_numpy()
        if test.sum() == 0 or train.sum() < 50 or np.allclose(X[train], 0):  # no rule can be learned from a series that has not moved yet
            continue
        coef = np.linalg.lstsq(X[train], y[train], rcond=None)[0]
        Z = _absorb(d.loc[train, ["dy", *xs]].to_numpy(float), [pd.factorize(d.loc[train, a])[0] for a in ("unit", "group")])
        main = np.linalg.lstsq(Z[:, 1:], Z[:, 0], rcond=None)[0]
        e0, e1, e2 = y**2, (y - X @ coef) ** 2, (y - X @ main) ** 2
        errors.append(d.loc[test, ["state", "year"]].assign(e0=e0[test], e1=e1[test], e2=e2[test], actual=y[test], predicted=(X @ coef)[test]))
        rows.append({"year": year, "n_train": int(train.sum()), "n_test": int(test.sum()),
                     "rmse_baseline": np.sqrt(e0[test].mean()), "rmse_with_x": np.sqrt(e1[test].mean()),
                     "r2_oos": 1 - e1[test].sum() / e0[test].sum(), "r2_train": 1 - e1[train].sum() / e0[train].sum(),
                     "r2_oos_main": 1 - e2[test].sum() / e0[test].sum(), "corr_oos": np.corrcoef(y[test], (X @ coef)[test])[0, 1],
                     **{f"coef_{x}": c for x, c in zip(xs, coef)}, **{f"main_coef_{x}": c for x, c in zip(xs, main)}})
    if not rows:
        return pd.DataFrame()
    e = pd.concat(errors)
    by_state = e.groupby("state")[["e0", "e1"]].sum()
    improved = int((by_state.e1 < by_state.e0).sum())
    picks = np.random.default_rng(0).integers(len(by_state), size=(draws, len(by_state)))
    resampled = 1 - by_state.e1.to_numpy()[picks].sum(axis=1) / by_state.e0.to_numpy()[picks].sum(axis=1)
    # The same resampled states give an interval for the correlation between predicted and actual.
    m = e.assign(n=1.0, ap=e.actual * e.predicted, aa=e.actual**2, pp=e.predicted**2).groupby("state")[["n", "actual", "predicted", "ap", "aa", "pp"]].sum()
    n, a, q, ap, aa, pp = (m[c].to_numpy()[picks].sum(axis=1) for c in m.columns)
    with np.errstate(invalid="ignore", divide="ignore"):
        corr = (ap - a * q / n) / np.sqrt((aa - a**2 / n) * (pp - q**2 / n))
    pooled = {"year": "pooled", "n_test": len(e), "rmse_baseline": np.sqrt(e.e0.mean()), "rmse_with_x": np.sqrt(e.e1.mean()),
              "r2_oos": 1 - e.e1.sum() / e.e0.sum(), "r2_low": np.quantile(resampled, 0.025), "r2_high": np.quantile(resampled, 0.975),
              "r2_oos_main": 1 - e.e2.sum() / e.e0.sum(), "corr_oos": np.corrcoef(e.actual, e.predicted)[0, 1],
              "corr_low": np.nanquantile(corr, 0.025), "corr_high": np.nanquantile(corr, 0.975),
              "states_improved": improved, "states": len(by_state), "p_state_sign": float(stats.binomtest(improved, len(by_state)).pvalue)}
    out = pd.DataFrame([*rows, pooled])
    out["gain_pct"] = 100 * (1 - out.rmse_with_x / out.rmse_baseline)
    return out.assign(outcome=outcome, regressors="+".join(xs), shift=shift, k=k, compared_within="quarter" if group == "t" else "state and quarter",
                      fitted_on="all earlier years" if window is None else f"the {window} years before", **labels)


def screen(df, x, group="t", k=4, outcome="log_count", years=(2023, 2024, 2025, 2026), wild=True, cap=None,
           periods=(("through 2022", None, 2022), ("2023 to 2024", 2023, 2024), ("2025 onward", 2025, None)), **labels):
    """One lead against the bar for a usable predictor of transactions, as a table and a verdict.

    Rows of the table: the estimate over all years; the same with the lead measured a quarter
    earlier and a year later (the timing check: a year-later estimate as large as the main one
    means a shared trend); the estimate within each period, to see whether the relation still
    holds in recent years; and the later-years test from `holdout_tests`. `group` is "t" to
    compare a place with all places that quarter, or "state_t" to compare it with its own state.
    The verdict passes a lead only if the main estimate is clear of zero, the year-later one is
    not, the most recent period agrees in sign and is clear of zero at 10%, and the rule fitted
    on earlier years ranks places better than chance in later ones. `cap` runs every row on
    `capped_change` in place of the raw change.
    """
    d = df[["unit", "state", "year", "quarter", "t"]].copy()
    d["dy"], d["dx"] = change(df, outcome, k) if cap is None else capped_change(df, outcome, k, group, cap), change(df, x, k)
    d["st"] = d.state + "|" + d.t.astype(str)
    d["before"], d["after"] = earlier(d, ["dx"], 1)["dx"], earlier(d, ["dx"], -4)["dx"]
    absorb = ("unit", "t") if group == "t" else ("unit", "st")
    rows = []

    def fit(frame, col, test, bootstrap):
        f = frame.dropna(subset=["dy", col])
        if len(f) < 60 or f.state.nunique() < 6 or np.isclose(f[col].std(), 0):
            return
        rows.append(Within(f, "dy", col, absorb=absorb).row(wild=bootstrap, test=test) | {"term": x, "outcome": outcome})

    fit(d, "dx", "all years", wild)
    fit(d, "before", "a quarter earlier", False)
    fit(d, "after", "a year later", False)
    for label, low, high in periods:
        fit(d[d.year.ge(low or 0) & d.year.le(high or 9999)], "dx", label, wild and high is None)
    table = pd.DataFrame(rows).set_index("test")
    later = holdout_tests(df, x, outcome=outcome, years=years, k=k, group=group, cap=cap)
    later = later[later.year.eq("pooled")].iloc[0] if len(later) else pd.Series(dtype=float)
    main, recent = table.loc["all years"], table.iloc[-1]
    p_main = main.get("p_wild", main.p) if pd.notna(main.get("p_wild", np.nan)) else main.p
    p_recent = recent.get("p_wild", recent.p) if pd.notna(recent.get("p_wild", np.nan)) else recent.p
    checks = {"clear of zero": p_main < 0.05,
              "not a shared trend": "a year later" not in table.index or table.loc["a year later"].p > 0.05 or np.sign(table.loc["a year later"].estimate) != np.sign(main.estimate),
              "holds in the latest period": np.sign(recent.estimate) == np.sign(main.estimate) and p_recent < 0.10,
              "ranks places in later years": bool(len(later)) and later.corr_low > 0,
              "explains later differences": bool(len(later)) and later.r2_low > 0}
    table = table.assign(k=k, compared_within="quarter" if group == "t" else "state and quarter", outcome_capped_at=cap, **labels)
    summary = {**labels, "outcome_capped_at": cap, "term": x, "outcome": outcome, "estimate": main.estimate, "ci_low": main.ci_low, "ci_high": main.ci_high, "p": main.p, "p_wild": main.get("p_wild", np.nan),
               "partial_r2": main.partial_r2, "n": main.n, "clusters": main.clusters,
               "a_quarter_earlier": table.estimate.get("a quarter earlier", np.nan), "a_year_later": table.estimate.get("a year later", np.nan),
               "a_year_later_p": table.p.get("a year later", np.nan), "latest_period": table.index[-1], "latest_estimate": recent.estimate, "latest_p": p_recent,
               **{f"later_{c}": later.get(c, np.nan) for c in ("r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high", "states_improved", "states")},
               **{f"check: {name}": bool(ok) for name, ok in checks.items()}, "passed": int(sum(checks.values())), "verdict": "passes" if all(checks.values()) else "fails: " + ", ".join(n for n, ok in checks.items() if not ok)}
    return table.reset_index(), pd.Series(summary)


def event_study(df, start, outcome, leads=4, lags=6, wild=False, **kwargs):
    """Outcome by quarter relative to each unit's first treated quarter.

    `start` holds the quarter index `t` of first treatment and is missing for never-treated
    units, which serve as controls together with not-yet-treated quarters. The quarter before
    treatment is the reference. Quarters further out than the window are binned at its ends.
    """
    d = df.copy()
    rel = (d.t - d[start]).clip(-leads, lags)
    names = {}
    for r in range(-leads, lags + 1):
        if r != -1:
            names[r] = f"rel_{'m' if r < 0 else 'p'}{abs(r)}"
            d[names[r]] = rel.eq(r).astype(float)
    rows = []
    for r, name in names.items():
        fit = Within(d, outcome, [name, *[n for n in names.values() if n != name]], **kwargs)
        rows.append(fit.row(wild=wild) | {"relative_quarter": r, "binned": r in (-leads, lags)})
    return pd.DataFrame(rows).drop(columns="term")


def binned(df, y, x, absorb=("unit", "t"), bins=20, **labels):
    """Binned scatter for a chart: `y` and `x` net of the fixed effects, averaged within equal-sized bins of `x`."""
    d = df.dropna(subset=[y, x, *absorb])
    Z = _absorb(d[[y, x]].to_numpy(float), [pd.factorize(d[a])[0] for a in absorb])
    r = pd.DataFrame({"y": Z[:, 0], "x": Z[:, 1]})
    r["bin"] = pd.qcut(r.x, bins, labels=False, duplicates="drop")
    return r.groupby("bin").agg(x=("x", "mean"), y=("y", "mean"), n=("y", "size")).reset_index().assign(**labels)


def leave_one_state_out(df, y, x, **kwargs):
    """Range of the first coefficient when each state is dropped in turn."""
    x = [x] if isinstance(x, str) else list(x)
    d = df.dropna(subset=[y, *x])
    betas = pd.Series({s: Within(d[d.state.ne(s)], y, x, **kwargs).beta for s in d.state.unique()})
    return {"loo_min": betas.min(), "loo_max": betas.max(), "loo_most_influential": (betas - betas.median()).abs().idxmax()}


# ---------------------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------------------

RESULTS = DATA.parent / "analysis" / "results" / "predictors"
SUMMARY_COLUMNS = ["idea", "hypothesis", "geography", "period", "primary_test", "estimate", "ci_low", "ci_high",
                   "p", "p_wild", "n", "clusters", "holdout_r2", "verdict", "note"]


def save_tests(idea, **tables):
    """Write each table to results/predictors/<idea>_<name>.csv."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(RESULTS / f"{idea}_{name}.csv", index=False, float_format="%.6g")


def log_idea(idea, hypothesis, geography, period, primary_test, row, verdict, note="", holdout_r2=None):
    """Keep one line per idea in results/predictors/summary.csv, nulls included.

    `holdout_r2` is the pooled `r2_oos` of `holdout_tests` for the primary test.
    """
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / "summary.csv"
    new = {"idea": idea, "hypothesis": hypothesis, "geography": geography, "period": period,
           "primary_test": primary_test, "holdout_r2": holdout_r2, "verdict": verdict, "note": note,
           **{k: row.get(k) for k in ["estimate", "ci_low", "ci_high", "p", "p_wild", "n", "clusters"]}}
    with open(path, "a") as lock:  # test scripts may run side by side
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = pd.read_csv(path).reindex(columns=SUMMARY_COLUMNS) if path.stat().st_size else pd.DataFrame(columns=SUMMARY_COLUMNS)
        out = pd.concat([old[old.idea.ne(idea)], pd.DataFrame([new])], ignore_index=True)[SUMMARY_COLUMNS]
        out.sort_values("idea").to_csv(path, index=False, float_format="%.5g")


def register_sources(folder):
    """Move a folder's `sources_rows.csv` into the manifest `data/sources.csv`, keeping its line endings."""
    import csv
    import io

    rows = pd.read_csv(DATA / folder / "sources_rows.csv")
    manifest = DATA / "sources.csv"
    assert list(rows.columns) == list(pd.read_csv(manifest, nrows=0).columns)
    known = set(pd.read_csv(manifest).source_file)
    for file, size in zip(rows.source_file, rows.bytes):
        assert (DATA / file).stat().st_size == size, file
    text = io.StringIO()
    csv.writer(text, lineterminator="\r\n").writerows(rows[~rows.source_file.isin(known)].itertuples(index=False))
    with open(manifest, "ab") as out:
        out.write(text.getvalue().encode())
    (DATA / folder / "sources_rows.csv").unlink()
