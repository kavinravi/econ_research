"""Migration and payments: do districts that send workers away, or host them, have a seasonal pattern of their own?

PhonePe counts a payment where it is made. Migrant workers go home for festivals and for farm
work, so a district that sends men away should gain transactions in the quarters they are home
and a district that hosts them should lose. The 2011 Census gives two measures:

  men away   women per man at ages 20 to 39 (table C-14): high where men work elsewhere
  hosting    recent male migrants from other states (under ten years; table D-2) per man

Each is put in within-state standard deviations and interacted with the calendar quarter. Growth
on the previous quarter is compared among the districts of a state, each district keeping its own
average growth, and always beside rural share by calendar quarter (`test_rural_season.py`),
because sending districts are more rural. The later-years test asks whether the migration
measures add to the rural rule.
"""
import numpy as np
import pandas as pd

from predictors import DATA, Within, census_clusters, holdout_tests, log_idea, save_tests
from test_rural_season import panel as rural_panel

MEASURES = {"men_away": "women per man at ages 20 to 39", "hosting": "recent male migrants from other states per man"}
PERIODS = (("2022 to 2023", 2022, 2023), ("2024 to 2026", 2024, 2026), ("2022 to 2026", 2022, 2026))
SEASON = [f"rural_q{q}_so_far" for q in (1, 2, 3, 4)]


def panel():
    c = pd.read_csv(DATA / "census2011_migration" / "district.csv")
    c["unit"] = c.census2011_code.map(census_clusters()[0])
    g = c.dropna(subset=["unit"]).groupby("unit")[["age20_39_f_total", "age20_39_m_total", "mig_other_state_m_0_9y", "pop_m_total"]].sum(min_count=1)
    traits = pd.DataFrame({"men_away": np.log(g.age20_39_f_total / g.age20_39_m_total), "hosting": np.log1p(1000 * g.mig_other_state_m_0_9y / g.pop_m_total)})
    d = rural_panel()
    for name in MEASURES:
        raw = d.unit.map(traits[name])
        gap = raw - raw.groupby(d.state).transform("mean")
        d[name] = gap / gap[~d.unit.duplicated()].std()
        for q in (1, 2, 3, 4):
            d[f"{name}_q{q}"] = d[name] * d.quarter.eq(q)
            d[f"{name}_q{q}_so_far"] = d.groupby("unit")[f"{name}_q{q}"].cumsum()
    return d


def by_quarter(d):
    """Extra growth in each calendar quarter per standard deviation of the measure, beside rural share in that quarter."""
    rows = []
    for name, label in MEASURES.items():
        for period, first, last in PERIODS:
            h = d[d.year.between(first, last)].dropna(subset=["dy", name])
            for q in (1, 2, 3, 4):
                rows.append(Within(h, "dy", [f"{name}_q{q}", f"rural_q{q}"], absorb=("unit", "st"), cluster="state").row(wild=period == "2022 to 2026", measure=label, period=period, quarter=q, areas=h.unit.nunique()))
    return pd.DataFrame(rows)


def later_years(d):
    rows = d[list(MEASURES)].notna().all(axis=1).to_numpy()
    rules = [("rural share x calendar quarter", SEASON)] + [(f"{label} x calendar quarter", [f"{name}_q{q}_so_far" for q in (1, 2, 3, 4)]) for name, label in MEASURES.items()]
    rules.append(("rural share and both migration measures x calendar quarter", SEASON + [f"{name}_q{q}_so_far" for name in MEASURES for q in (1, 2, 3, 4)]))
    return pd.concat([holdout_tests(d, xs, k=1, group="state_t", years=(2024, 2025, 2026), window=2, rows=rows, rule=name) for name, xs in rules], ignore_index=True)


def main():
    d = panel()
    tables = {"by_quarter": by_quarter(d), "later_years": later_years(d)}
    save_tests("migration", **tables)
    b, later = tables["by_quarter"], tables["later_years"]
    pooled = later[later.year.astype(str).eq("pooled")].set_index("rule")
    main_row = b[b.measure.eq(MEASURES["men_away"]) & b.period.eq("2022 to 2026") & b.quarter.eq(3)].iloc[0]
    rural, both = pooled.loc["rural share x calendar quarter"], pooled.loc["rural share and both migration measures x calendar quarter"]
    log_idea("migration", "Districts that send workers away or host them have a seasonal pattern of their own", f"{int(main_row.areas)} district areas x quarter", "2022 Q1 to 2026 Q3",
             "quarter-on-quarter change in log count on within-state women per man at ages 20-39 (in standard deviations) in July-September, beside rural share that quarter; area and state-by-quarter effects",
             main_row, "weak", note=f"adds little to the rural rule in later years: {100 * rural.r2_oos:.1f}% to {100 * both.r2_oos:.1f}% of quarter-to-quarter differences explained", holdout_r2=both.r2_oos)
    pd.set_option("display.width", 250)
    print(b[["measure", "period", "quarter", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "areas"]].round(4).to_string(index=False))
    print(pooled[["n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high"]].round(3).to_string())


if __name__ == "__main__":
    main()
