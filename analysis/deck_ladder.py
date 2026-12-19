"""Rebuild the control ladder (M0 to M6) of the subdivision-rainfall slide deck and test
each rung against placebo rainfall.

The deck's own code and district match are not in this repository. This rebuild uses the
weather department's subdivision rainfall with the district-to-subdivision split typed in
india_panel.py, and the repository's state income table, so rungs M3 to M6 use a slightly
larger sample than the deck's (the deck's income table covered fewer quarters).
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from india_panel import imd_month, subdivision_of
from patsy import dmatrix
from prepare_pulse import DATA
from scipy import linalg, stats

OUT = Path(__file__).parent / "results" / "india_rain"
REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
SINGLE = ["andaman and nicobar islands", "arunachal pradesh", "bihar", "chhattisgarh", "himachal pradesh",
          "jharkhand", "lakshadweep", "odisha", "punjab", "telangana", "uttarakhand"]
RUNGS = ["quarter dummies, linear trend, log state population", "+ state effects", "+ 5-df time spline",
         "+ last year's log state income", "district instead of state effects", "+ year-quarter effects",
         "+ state-specific linear trends"]


def rain_history():
    """Quarterly subdivision rainfall as a z-score on the 1971-2020 spread, as in the deck."""
    month = imd_month()
    month["quarter"] = (month.month - 1) // 3 + 1
    q = month.groupby(["subdivision", "year", "quarter"]).agg(
        rain=("rain_mm", "sum"), months=("rain_mm", "count"), normal=("normal_mm", "sum")).reset_index()
    q = q[q.months.eq(3)]
    sd = q[q.year.between(1971, 2020)].groupby(["subdivision", "quarter"]).rain.std().rename("sd")
    q = q.join(sd, on=["subdivision", "quarter"])
    q["z"] = (q.rain - q.normal) / q.sd
    return q


def panel(q):
    p = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz")
    p["subdivision"] = [subdivision_of(s, d) for s, d in zip(p.state, p.district)]
    p = p[p.transaction_count > 0]
    p = p[p.groupby(["state", "district"]).transaction_count.transform("size") > 4]
    p = p.merge(q[["subdivision", "year", "quarter", "z"]], on=["subdivision", "year", "quarter"], how="left")
    income = pd.read_csv(DATA / "mospi_income" / "state_fy.csv")
    income["log_income"] = np.log(income.per_capita_nsdp_inr)
    # The financial year before the one the quarter falls in (financial years start in April).
    p["fy_start"] = np.where(p.quarter >= 2, p.year, p.year - 1) - 1
    p = p.merge(income[["state", "fy_start", "log_income"]], on=["state", "fy_start"], how="left")
    people = pd.read_csv(DATA / "population" / "population_2024.csv")
    p = p.merge(people[["state", "projected_population_2024"]], on="state", how="left")
    p["log_pop"] = np.log(p.projected_population_2024)
    p["y"] = np.log(p.transaction_count)
    p["t"] = (p.year - 2018) * 4 + p.quarter - 1
    p["did"] = p.state + "|" + p.district
    return p.dropna(subset=["z", "y"]).reset_index(drop=True)


def onehot(values):
    c = pd.factorize(values)[0]
    m = np.zeros((len(c), c.max() + 1))
    m[np.arange(len(c)), c] = 1
    return m


def controls(d, rung):
    blocks = [np.ones((len(d), 1)), onehot(d.quarter)[:, 1:], d[["t"]].to_numpy(float),
              d[["log_pop"]].fillna(0).to_numpy()]
    if 1 <= rung < 4:
        blocks.append(onehot(d.state))
    if rung >= 2:
        blocks.append(np.asarray(dmatrix("cr(t, df=5) - 1", {"t": d.t.to_numpy(float)})))
    if rung >= 3:
        blocks.append(d[["log_income"]].to_numpy())
    if rung >= 4:
        blocks.append(onehot(d.did))
    if rung >= 5:
        blocks.append(onehot(d.t))
    if rung >= 6:
        blocks.append(onehot(d.state) * d[["t"]].to_numpy(float))
    return np.hstack(blocks)


class Design:
    """Controls projected out once, so each rainfall draw costs two matrix products."""

    def __init__(self, d, rung):
        Q, R, _ = linalg.qr(controls(d, rung), mode="economic", pivoting=True)
        keep = np.abs(np.diag(R)) > 1e-8 * np.abs(R[0, 0])
        self.Q, self.n, self.k = Q[:, keep], len(d), int(keep.sum()) + 2
        self.y = self.resid(d.y.to_numpy()[:, None])[:, 0]
        self.g = pd.factorize(d.subdivision)[0]
        self.G = self.g.max() + 1
        self.crit = stats.t.ppf(0.975, self.G - 1)

    def resid(self, M):
        return M - self.Q @ (self.Q.T @ M)

    def fit(self, z):
        """Slopes of a hinge at normal rainfall and their subdivision-clustered errors."""
        X = self.resid(np.column_stack([np.minimum(z, 0), np.maximum(z, 0)]))
        inv = np.linalg.inv(X.T @ X)
        b = inv @ (X.T @ self.y)
        e = self.y - X @ b
        s = np.column_stack([np.bincount(self.g, X[:, j] * e, self.G) for j in range(2)])
        c = self.G / (self.G - 1) * (self.n - 1) / (self.n - self.k)
        return b, np.sqrt(np.diag(c * inv @ (s.T @ s) @ inv))


def main():
    q = rain_history()
    d = panel(q)
    rng = np.random.default_rng(0)
    hist = q.pivot_table(index=["subdivision", "quarter"], columns="year", values="z")
    pool = [y for y in range(1971, 2018) if hist[y].notna().all()]
    with_income = d.dropna(subset=["log_income"]).reset_index(drop=True)
    samples = {r: (d if r < 3 else with_income) for r in range(7)}
    samples["single"] = with_income[with_income.state.isin(SINGLE)].reset_index(drop=True)
    rows = []
    for name, data in samples.items():
        rung = 3 if name == "single" else name
        des = Design(data, rung)
        b, se = des.fit(data.z.to_numpy())
        row = {"model": "M3, single-subdivision states" if name == "single" else f"M{name}",
               "controls": RUNGS[rung], "n": des.n, "clusters": int(des.G)}
        position = pd.Series(np.arange(len(hist)), index=[f"{s}|{k}" for s, k in hist.index]).reindex(
            (data.subdivision + "|" + data.quarter.astype(str)).to_numpy()).to_numpy()
        H, years = hist[pool].to_numpy(), data.year.to_numpy()
        null_b, null_t = np.empty((REPS, 2)), np.empty((REPS, 2))
        for r in range(REPS if rung >= 2 else 0):
            draw = rng.choice(len(pool), size=9, replace=False)
            pb, pse = des.fit(H[position, draw[years - 2018]])
            null_b[r], null_t[r] = pb, pb / pse
        for j, side in enumerate(["dry", "wet"]):
            sign = -1 if side == "dry" else 1  # "1 SD drier" is minus the slope below normal
            est = 100 * sign * b[j]
            row |= {f"{side}_estimate": est, f"{side}_ci_low": est - 100 * des.crit * se[j],
                    f"{side}_ci_high": est + 100 * des.crit * se[j],
                    f"{side}_p_cluster": 2 * stats.t.sf(abs(b[j] / se[j]), des.G - 1)}
            if rung >= 2:
                row |= {f"{side}_placebo_sd": 100 * null_b[:, j].std(),
                        f"{side}_p_placebo": (1 + (np.abs(null_t[:, j]) >= abs(b[j] / se[j])).sum()) / (REPS + 1),
                        f"{side}_cluster_false_positive_rate": float((np.abs(null_t[:, j]) > des.crit).mean())}
        rows.append(row)
    out = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT / "deck_ladder_placebo.csv", index=False)
    pd.set_option("display.width", 250)
    print(out.drop(columns="controls").round(3).to_string())


if __name__ == "__main__":
    main()
