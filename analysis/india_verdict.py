"""Turn the national estimates into a verdict: which effect sizes the data rule out, how
the estimates compare with what farm income alone would predict, and Bayes factors.

Run after india_rain.py and india_mechanism.py: `python india_verdict.py`.

Assumptions that are not estimated from the data (all stated in the report):
  CLAIM        the slide deck's headline, about 2-4% fewer transactions per SD drier
               quarter, encoded as Normal(-3, 1)
  WIDE         an agnostic prior on the effect of one SD of monsoon rain, Normal(0, 2)
  FARM_SHARE   monsoon-season crops as a share of district income, 5% (2.5% to 10%)
  PASS_THROUGH payments move one-for-one with income
"""

import numpy as np
import pandas as pd
from india_rain import OUT
from scipy import stats

CLAIM = (-3.0, 1.0)
WIDE = (0.0, 2.0)
FARM_SHARE, FARM_SHARE_RANGE = 0.05, (0.025, 0.10)
PASS_THROUGH = 1.0
BOUND = 2.0  # smallest effect that would matter, percent per SD: the low end of the deck's claim
POWER = stats.norm.ppf(0.975) + stats.norm.ppf(0.80)  # detectable effect in standard errors


def read(name):
    return pd.read_csv(OUT / name)


def pick(table, **where):
    for column, value in where.items():
        table = table[table[column].eq(value)]
    assert len(table) == 1, (where, len(table))
    return table.iloc[0]


def bayes_factor_null(estimate, sd, prior_mean, prior_sd):
    """Evidence for no effect against a normal prior on the effect: values above 1 favour
    no effect. The estimate is treated as normal with the placebo standard error."""
    return stats.norm.pdf(estimate, 0, sd) / stats.norm.pdf(estimate, prior_mean, np.hypot(sd, prior_sd))


def fieller(numerator, sd_numerator, denominator, sd_denominator, level=0.95):
    """Interval for a ratio of two independent normal estimates."""
    c = stats.norm.ppf(0.5 + level / 2)
    a = denominator**2 - c**2 * sd_denominator**2
    b = -2 * numerator * denominator
    k = numerator**2 - c**2 * sd_numerator**2
    if a <= 0:
        return -np.inf, np.inf
    root = np.sqrt(b**2 - 4 * a * k)
    return (-b - root) / (2 * a), (-b + root) / (2 * a)


def headline():
    """The estimates the verdict rests on, each with its placebo interval."""
    average, tests = read("year_average.csv"), read("family_tests.csv")
    rows = []
    for label, row in [
        ("monsoon 1 SD wetter, next 12 months", pick(average, term="1 SD wetter", test="monsoon, linear", sample="all districts")),
        ("monsoon 1 SD drier than normal, next 12 months", pick(average, term="1 SD drier")),
        ("monsoon 1 SD wetter than normal, next 12 months", pick(average, term="1 SD wetter", test="monsoon, dry and wet")),
        ("deficient monsoon, next 12 months", pick(average, term="deficient (20% below normal or worse)")),
        ("excess monsoon, next 12 months", pick(average, term="excess (20% above normal or more)")),
        ("most rural third: monsoon 1 SD wetter, next 12 months", pick(average, sample="most rural third")),
        ("quarter 1 SD drier than normal, same quarter", pick(tests, family="same quarter", term="1 SD drier")),
        ("quarter 1 SD wetter than normal, same quarter", pick(tests, family="same quarter", term="1 SD wetter")),
    ]:
        low, high = row.ci_low, row.ci_high
        rows.append({"estimate": label, "estimate_pct": row.estimate_pct, "placebo_sd": row.placebo_sd,
                     "ci_low": low, "ci_high": high, "p_placebo": row.p_placebo,
                     "largest_effect_in_interval": max(abs(low), abs(high)),
                     f"interval_inside_{BOUND:g}pct": bool(-BOUND < low and high < BOUND),
                     "detectable_effect_80pct_power": POWER * row.placebo_sd})
    return pd.DataFrame(rows)


def verdict():
    h = headline().set_index("estimate")
    crops = read("mechanism_crops.csv")
    first = pick(crops, test="rain -> kharif output", term="1 SD drier")
    dry = h.loc["monsoon 1 SD drier than normal, next 12 months"]
    same = h.loc["quarter 1 SD drier than normal, same quarter"]
    linear = h.loc["monsoon 1 SD wetter, next 12 months"]
    benchmark = first.estimate_pct * FARM_SHARE * PASS_THROUGH
    low, high = fieller(dry.estimate_pct, dry.placebo_sd, first.estimate_pct, first.placebo_sd)
    out = {
        "first_stage_dry_pct": first.estimate_pct, "first_stage_dry_sd": first.placebo_sd,
        "first_stage_dry_p": first.p_placebo,
        "benchmark_dry_pct": benchmark,
        "benchmark_dry_low": first.estimate_pct * FARM_SHARE_RANGE[1],
        "benchmark_dry_high": first.estimate_pct * FARM_SHARE_RANGE[0],
        "payments_dry_pct": dry.estimate_pct, "payments_dry_sd": dry.placebo_sd,
        # Evidence for no effect against each alternative (above 1 favours no effect).
        "bf_null_vs_deck_claim_same_quarter": bayes_factor_null(same.estimate_pct, same.placebo_sd, *CLAIM),
        "bf_null_vs_deck_claim_monsoon": bayes_factor_null(dry.estimate_pct, dry.placebo_sd, *CLAIM),
        "bf_null_vs_wide_prior": bayes_factor_null(linear.estimate_pct, linear.placebo_sd, *WIDE),
        "bf_null_vs_farm_benchmark": bayes_factor_null(dry.estimate_pct, dry.placebo_sd, benchmark, abs(benchmark)),
        # Payments elasticity to rain-driven crop losses: dry-side payment effect over dry-side output effect.
        "implied_elasticity": dry.estimate_pct / first.estimate_pct,
        "implied_elasticity_low": low, "implied_elasticity_high": high,
        "benchmark_elasticity": FARM_SHARE * PASS_THROUGH,
        # Monsoons needed for 80% power against the farm-income benchmark. Each test here uses nine.
        "monsoons_to_detect_benchmark": 9 * (POWER * dry.placebo_sd / abs(benchmark)) ** 2,
    }
    return h.reset_index(), pd.Series(out)


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    h, v = verdict()
    h.to_csv(OUT / "verdict_headline.csv", index=False)
    v.rename("value").rename_axis("quantity").reset_index().to_csv(OUT / "verdict.csv", index=False)
    print(h.round(3).to_string())
    print(v.round(3).to_string())
