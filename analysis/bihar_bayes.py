"""Bayesian estimates for the Bihar chain: rainfall -> Kharif rice -> (wages) -> PhonePe counts.

Two complementary calculations.

1. A normal prior updated with each cluster-robust frequentist estimate. This keeps
   the district-clustered uncertainty and shows directly how much a prior matters.
2. The note's network fitted as a linear model with Student-t errors (PyMC), which
   gives a posterior for the indirect effect a*b. Its errors are independent across
   district-years, so read its intervals as a lower bound on the uncertainty.

Run after bihar_rain_rice.py: python analysis/bihar_bayes.py
"""

import numpy as np
import pandas as pd
import pymc as pm
from bihar_inference import panel, posterior_normal
from bihar_rain_rice import OUT, SEED, STUDY
from scipy import stats

# Priors. "weak" only rules out absurd magnitudes. "informed" encodes a specific
# economic argument and is flagged wherever it is used.
PRIORS = {
    # a: change in log rice output for one SD more monsoon rain.
    "a": {"weak": (0.0, 0.5)},
    # b: elasticity of Q4 payment counts to rice output.
    "b": {
        "weak": (0.0, 1.0),
        # Kharif rice is roughly 3% of Bihar's income, so an income-proportional
        # response with local spending multipliers implies an elasticity near 0.04.
        "informed": (0.04, 0.04),
        # Same scale, centred on no effect.
        "skeptical": (0.0, 0.04),
    },
    "direct": {"weak": (0.0, 0.5)},
}
ROPE = 0.02  # |elasticity| below this is treated as practically zero


def summarize(name, draws, prior, rope=None):
    row = {"quantity": name, "prior": prior, "mean": draws.mean(), "sd": draws.std(ddof=1),
           "cri_low": np.percentile(draws, 2.5), "cri_high": np.percentile(draws, 97.5),
           "p_positive": (draws > 0).mean()}
    if rope is not None:
        row["p_within_rope"] = (np.abs(draws) < rope).mean()
    return row


def conjugate():
    """Posterior for each path from its robust estimate, under each prior."""
    rain = pd.read_csv(OUT / "rain_to_rice.csv")
    pay = pd.read_csv(OUT / "rice_to_payments.csv")
    a = rain[rain.model.eq("chirps_v3|2018-2023|jjas|linear") & rain.outcome.eq("log_rice_mt")].iloc[0]
    b = pay[pay.model.eq("q4 count")].iloc[0]
    rng = np.random.default_rng(SEED)
    rows = []
    a_mean, a_sd = posterior_normal(a.estimate, a.se_cluster, *PRIORS["a"]["weak"])
    a_draws = rng.normal(a_mean, a_sd, 200_000)
    rows.append(summarize("a: rain to rice", a_draws, "weak N(0, 0.5)") | {"se_used": "district clusters"})
    for se_name, se in [("district clusters", b.se_cluster), ("spatial, 150 km", b.se_conley)]:
        for label, (m, s) in PRIORS["b"].items():
            mean, sd = posterior_normal(b.estimate, se, m, s)
            b_draws = rng.normal(mean, sd, 200_000)
            tag = f"{label} N({m:g}, {s:g})"
            rows.append(summarize("b: rice to payments", b_draws, tag, ROPE) | {"se_used": se_name})
            rows.append(summarize("a*b: rain to payments through rice", a_draws * b_draws, tag)
                        | {"se_used": se_name})
    # Savage-Dickey ratio for b = 0 against each prior, from the normal approximation.
    for label, (m, s) in PRIORS["b"].items():
        mean, sd = posterior_normal(b.estimate, b.se_conley, m, s)
        rows.append({"quantity": "Bayes factor for b = 0 over the prior", "prior": f"{label} N({m:g}, {s:g})",
                     "mean": stats.norm.pdf(0, mean, sd) / stats.norm.pdf(0, m, s), "se_used": "spatial, 150 km"})
    return pd.DataFrame(rows)


def network(df, rain="jjas_z", mediator="log_rice_mt", outcome="log_count_q4", b_prior="weak", extra=None):
    """Linear Gaussian network with district and year effects and Student-t errors.

    `extra` optionally names a second mediator placed between rice and payments.
    The panel may be unbalanced.
    """
    cols = [rain, mediator, outcome] + ([extra] if extra else [])
    df = df.dropna(subset=cols).sort_values(["district_key", "year"])
    district, year = pd.factorize(df.district_key)[0], pd.factorize(df.year)[0]
    G, T = int(district.max()) + 1, int(year.max()) + 1
    values = df[cols].to_numpy(float)
    # Regressors enter as within-district, within-year deviations. With free district
    # and year effects this leaves every slope unchanged and makes sampling easy.
    Z = np.hstack([np.eye(G)[district], np.eye(T)[year][:, 1:]])
    within = values - Z @ np.linalg.lstsq(Z, values, rcond=None)[0]
    z, m = within[:, 0], within[:, 1]
    centred = values - values.mean(axis=0)

    def effects(name, scale):
        return (pm.Normal(f"district_{name}", 0, scale, shape=G)[district]
                + pm.ZeroSumNormal(f"year_{name}", scale, shape=T)[year])

    def likelihood(name, mu, observed):
        sigma = pm.HalfNormal(f"sigma_{name}", 0.5)
        nu = pm.Gamma(f"nu_{name}", 2, 0.1)
        pm.StudentT(name, nu=nu, mu=mu, sigma=sigma, observed=observed)

    with pm.Model():
        a = pm.Normal("a", *PRIORS["a"]["weak"])
        likelihood("rice", effects("rice", 3) + a * z, centred[:, 1])
        b = pm.Normal("b", *PRIORS["b"][b_prior])
        direct = pm.Normal("direct", *PRIORS["direct"]["weak"])
        if extra:
            w = within[:, 3]
            d = pm.Normal("d", 0, 1)  # rice to the added mediator
            likelihood("mediator", effects("mediator", 3) + d * m + pm.Normal("rain_to_mediator", 0, 0.5) * z,
                       centred[:, 3])
            e = pm.Normal("e", 0, 1)  # added mediator to payments
            likelihood("payments", effects("payments", 3) + e * w + b * m + direct * z, centred[:, 2])
            pm.Deterministic("indirect_via_mediator", a * d * e)
        else:
            likelihood("payments", effects("payments", 3) + b * m + direct * z, centred[:, 2])
        pm.Deterministic("indirect", a * b)
        idata = pm.sample(2000, tune=2000, chains=4, cores=4, target_accept=0.95,
                          random_seed=SEED, progressbar=False)
    return idata


def network_table(idata, label, names=("a", "b", "indirect", "direct")):
    import arviz as az

    rows = []
    for name in names:
        draws = np.asarray(idata.posterior[name]).ravel()
        row = summarize(name, draws, label, ROPE if name == "b" else None)
        row["rhat"] = float(az.rhat(idata, var_names=[name])[name])
        row["ess_bulk"] = float(az.ess(idata, var_names=[name])[name])
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    conjugate().to_csv(OUT / "bayes_robust_update.csv", index=False)
    study = panel("v3p0").query(f"{STUDY[0]} <= year <= {STUDY[1]}")
    tables = [network_table(network(study, b_prior=p), f"b prior: {p}") for p in ("weak", "informed")]
    # The same network with the farm wage placed between rice and payments.
    wage_names = ("a", "d", "e", "b", "indirect_via_mediator", "indirect", "direct")
    tables.append(network_table(network(study, extra="log_wage_men_q4"), "with farm wage, weak priors", wage_names))
    pd.concat(tables).to_csv(OUT / "bayes_network.csv", index=False)


if __name__ == "__main__":
    main()
