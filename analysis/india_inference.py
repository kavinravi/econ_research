"""Fixed-effects regressions and placebo-rainfall inference for the national panel."""

import numpy as np
import pandas as pd
from scipy import linalg, sparse, stats


def codes(*columns):
    """Integer codes for the combinations of one or more label arrays."""
    if len(columns) == 1:
        return pd.factorize(np.asarray(columns[0]))[0]
    return pd.MultiIndex.from_arrays(columns).factorize()[0]


def distance_km(lon, lat):
    lon, lat = np.radians(lon), np.radians(lat)
    dlon, dlat = lon[:, None] - lon[None, :], lat[:, None] - lat[None, :]
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.sin(dlon / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


class Absorber:
    """Projects out fixed effects and, optionally, group-specific linear trends."""

    def __init__(self, effects, trends=()):
        n = len(effects[0])
        rows = np.arange(n)
        blocks = [sparse.csr_matrix((np.ones(n), (rows, c)), shape=(n, c.max() + 1)) for c in effects]
        blocks += [sparse.csr_matrix((x - x.mean(), (rows, c)), shape=(n, c.max() + 1)) for c, x in trends]
        self.D = sparse.hstack(blocks).tocsr()
        values, vectors = linalg.eigh((self.D.T @ self.D).toarray())
        keep = values > values.max() * 1e-10
        self.rank = int(keep.sum())
        self.half = vectors[:, keep] / np.sqrt(values[keep])  # pinv(D'D) = half half'

    def resid(self, M):
        M = np.asarray(M, float)
        return M - self.D @ (self.half @ (self.half.T @ (self.D.T @ M)))


class BlockAbsorber:
    """Separate absorbers for disjoint blocks of rows (effects that never span blocks)."""

    def __init__(self, n, blocks):
        self.n, self.blocks = n, blocks
        self.rank = sum(a.rank for _, a in blocks)

    def resid(self, M):
        M = np.asarray(M, float)
        out = np.empty_like(M)
        for rows, absorber in self.blocks:
            out[rows] = absorber.resid(M[rows])
        return out


class Model:
    """OLS of y on a few regressors after absorbing effects, with clustered errors.

    Effects nested in the clusters are not counted in the small-sample correction."""

    def __init__(self, y, absorber, cluster):
        self.absorber, self.n = absorber, len(y)
        self.yt = absorber.resid(y)
        self.cluster = np.asarray(cluster)
        self.G = int(self.cluster.max()) + 1
        self.C = sparse.csr_matrix((np.ones(self.n), (self.cluster, np.arange(self.n))), shape=(self.G, self.n))
        self.crit = stats.t.ppf(0.975, self.G - 1)

    def draws(self, X):
        """Coefficients and clustered standard errors for regressors of shape (n, r, k):
        r alternative regressor sets (for example placebo rainfall) fitted at once."""
        n, r, k = X.shape
        Xt = self.absorber.resid(X.reshape(n, r * k)).reshape(n, r, k)
        A = np.einsum("nrk,nrl->rkl", Xt, Xt)
        ok = np.linalg.cond(A) < 1e10  # a draw can leave a term with no variation
        A[~ok] = np.eye(k)
        Ainv = np.linalg.inv(A)
        beta = np.einsum("rkl,rl->rk", Ainv, np.einsum("nrk,n->rk", Xt, self.yt))
        resid = self.yt[:, None] - np.einsum("nrk,rk->nr", Xt, beta)
        sums = (self.C @ (Xt * resid[:, :, None]).reshape(n, r * k)).reshape(self.G, r, k)
        meat = np.einsum("grk,grl->rkl", sums, sums)
        correction = self.G / (self.G - 1) * (n - 1) / (n - k)
        cov = correction * Ainv @ meat @ Ainv
        se = np.sqrt(np.einsum("rkk->rk", cov))
        beta[~ok], se[~ok] = 0.0, np.inf
        return beta, se

    def fit(self, X):
        beta, se = self.draws(np.asarray(X, float)[:, None, :])
        return beta[0], se[0]

    def conley(self, X, lon, lat, period, unit, cutoff_km):
        """Standard errors allowing any dependence within a unit over time and a Bartlett
        spatial decay between units in the same period."""
        Xt = self.absorber.resid(np.asarray(X, float))
        bread = np.linalg.inv(Xt.T @ Xt)
        beta = bread @ Xt.T @ self.yt
        scores = Xt * (self.yt - Xt @ beta)[:, None]
        k = Xt.shape[1]
        meat = np.zeros((k, k))
        units = pd.DataFrame({"unit": unit, "lon": lon, "lat": lat}).drop_duplicates("unit").set_index("unit")
        kernel = np.clip(1 - distance_km(units.lon.to_numpy(), units.lat.to_numpy()) / cutoff_km, 0, None)
        position = pd.Series(np.arange(len(units)), index=units.index)[np.asarray(unit)].to_numpy()
        for p in np.unique(period):
            rows = np.flatnonzero(period == p)
            s = np.zeros((len(units), k))
            s[position[rows]] = scores[rows]
            meat += s.T @ kernel @ s
        within = np.zeros((len(units), k))
        np.add.at(within, position, scores)
        meat += within.T @ within - scores.T @ scores  # same unit, different periods
        return np.sqrt(np.clip(np.diag(bread @ meat @ bread), 0, None))


class RainDraws:
    """Actual and placebo rainfall for the rows of a panel.

    `history` maps a measure name to a (district, year) table of that measure. A placebo
    draw gives each sample year the full map of a different, randomly chosen earlier
    year, so spatial correlation in rainfall is kept and any link to payments is cut."""

    def __init__(self, history, sample_years, pool_years, reps, seed=0):
        self.history = history
        self.sample = np.asarray(sorted(sample_years))
        rng = np.random.default_rng(seed)
        pool = np.asarray(sorted(pool_years))
        assert not set(pool) & set(self.sample)
        # Row 0 is the actual assignment. Rows 1.. are placebo assignments.
        self.mapping = np.vstack([self.sample] + [rng.choice(pool, len(self.sample), replace=False)
                                                  for _ in range(reps)])
        self.reps = reps

    def values(self, measure, district, year, draws=slice(None)):
        """Array (rows, draws) of `measure` for each row's district and rain year."""
        table = self.history[measure]
        d = table.index.get_indexer(district)
        assert (d >= 0).all()
        mapped = self.mapping[draws][:, np.searchsorted(self.sample, year)]  # draws by rows
        return table.to_numpy()[d[None, :], table.columns.get_indexer(mapped.ravel()).reshape(mapped.shape)].T
