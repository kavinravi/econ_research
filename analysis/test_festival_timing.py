"""Festival timing and payments: when Eid or Easter moves to another quarter, do the districts that celebrate it follow?

Id-ul-Fitr falls about eleven days earlier each year. Its month-long run-up (Ramadan) lay wholly
in April-June until 2022 and wholly in January-March from 2025, with 2023 and 2024 split between
the two. Id-ul-Zuha moved from July-September to April-June over 2022-2023, and Easter crosses
the March-April line in most years. The dates are known years ahead, so a festival that moves
payments would be a predictor that costs nothing.

Units are the 609 areas built from 2011 census districts, each with the 2011 share of its
people in each religious community. The regressor is share x exposure, where exposure is the
part of the festival's run-up that falls in the quarter (prepare_festival_calendar.py). The
four-quarter change in log payments is related to the four-quarter change in that regressor,
with area fixed effects and state-by-quarter fixed effects. In words: among the districts of
one state in one quarter, did those with more Muslims gain more on the year before when the
quarter gained Ramadan days? A coefficient of 0.10 means an area that is entirely Muslim has
10 percent more transactions in a quarter holding the whole run-up than in one holding none.

The main test, chosen before estimating anything: transactions on Muslim share x Id-ul-Fitr.
"""

import numpy as np
import pandas as pd

from predictors import DATA, Within, binned, census_clusters, change, cluster_panel, earlier, holdout_tests, leave_one_state_out, log_idea, save_tests

OUTCOMES = ["log_count", "log_value", "log_count_per_user", "log_users"]
STATE_QUARTER = ("unit", "state_t")
MAIN = [("muslim", "eid_al_fitr"), ("muslim", "eid_al_adha"), ("christian", "easter")]
OTHER = [("muslim", "muharram"), ("muslim", "milad_un_nabi"), ("hindu", "dussehra"), ("hindu", "diwali")]
WRONG = [("christian", "eid_al_fitr"), ("christian", "eid_al_adha"), ("muslim", "easter")]  # the community that does not keep the festival
NAMES = {"muslim_eid_al_fitr": "Muslim share x Id-ul-Fitr run-up", "muslim_eid_al_adha": "Muslim share x Id-ul-Zuha run-up",
         "christian_easter": "Christian share x Easter run-up", "muslim_muharram": "Muslim share x Muharram run-up",
         "muslim_milad_un_nabi": "Muslim share x Milad-un-Nabi run-up", "hindu_dussehra": "Hindu share x Dussehra run-up",
         "hindu_diwali": "Hindu share x Diwali run-up", "christian_eid_al_fitr": "Christian share x Id-ul-Fitr run-up",
         "christian_eid_al_adha": "Christian share x Id-ul-Zuha run-up", "muslim_easter": "Muslim share x Easter run-up"}


def shares():
    """2011 share of each community in every census area (0 to 1)."""
    codes, _ = census_clusters()
    r = pd.read_csv(DATA / "census2011_religion" / "district.csv")
    r["unit"] = r.census2011_code.map(codes)
    assert r.unit.notna().all()
    r = r.groupby("unit")[["population_total", "muslim", "christian", "hindu"]].sum()
    return r[["muslim", "christian", "hindu"]].div(r.population_total, axis=0)


def panel():
    d = cluster_panel().join(shares(), on="unit")
    e = pd.read_csv(DATA / "festival_calendar" / "quarter_exposure.csv")
    d = d.merge(e, on=["year", "quarter"], how="left", validate="many_to_one")
    for community, festival in MAIN + OTHER + WRONG:
        d[f"{community}_{festival}"] = d[community] * d[festival]
    d["state_t"] = d.state + "|" + d.t.astype(str)
    d["unit_season"] = d.unit.astype(str) + "|" + d.quarter.astype(str)
    return d.sort_values(["unit", "t"], ignore_index=True)


def changes(d, outcome, xs, k=4, shift=0):
    """Four-quarter changes; `shift` moves the calendar that many quarters later (a false calendar)."""
    xs = [xs] if isinstance(xs, str) else list(xs)
    e = d.assign(dy=change(d, outcome, k))
    for x in xs:
        e["d_" + x] = change(d, x, k)
        if shift:
            e["d_" + x] = earlier(e, "d_" + x, shift)["d_" + x]
    return e, ["d_" + x for x in xs]


def fit(d, outcome, xs, wild=False, **labels):
    e, dx = changes(d, outcome, xs, shift=labels.pop("shift", 0))
    return Within(e, "dy", dx, absorb=STATE_QUARTER).row(wild=wild, **labels) | {"outcome": outcome}


def main():
    d = panel()
    own = [f"{c}_{f}" for c, f in MAIN]

    # Each festival with its own community, alone and all three together
    rows = []
    for outcome in OUTCOMES:
        for x in own:
            rows.append(fit(d, outcome, x, wild=outcome in ("log_count", "log_value"), model="alone") | {"term": NAMES[x]})
            rows.append(fit(d, outcome, [x, *[o for o in own if o != x]], wild=outcome == "log_count", model="three together") | {"term": NAMES[x]})
    tests = pd.DataFrame(rows)

    # Other festivals, not part of the main test
    rows = [fit(d, outcome, f"{c}_{f}", wild=outcome == "log_count", model="alone") | {"term": NAMES[f"{c}_{f}"]}
            for outcome in ("log_count", "log_value") for c, f in OTHER]
    other = pd.DataFrame(rows)

    # Placebos: the wrong community (with the right one held fixed) and a calendar moved by two quarters
    rows = []
    for (c, f), (right_c, _) in zip(WRONG, [("muslim", 0), ("muslim", 0), ("christian", 0)]):
        rows.append(fit(d, "log_count", [f"{c}_{f}", f"{right_c}_{f}"], wild=True, placebo="community that does not keep the festival") | {"term": NAMES[f"{c}_{f}"]})
    # Two and six quarters put the false run-up in July-December, where Id-ul-Fitr never fell in these years
    for x in own:
        for shift in (2, -2, 6, -6):
            rows.append(fit(d, "log_count", x, wild=x == own[0], shift=shift, placebo=f"calendar moved {abs(shift)} quarters {'later' if shift > 0 else 'earlier'}") | {"term": NAMES[x]})
    placebo = pd.DataFrame(rows)

    # Samples and specifications for the main test
    x = "muslim_eid_al_fitr"
    troubled = d.state.isin(["jammu and kashmir", "ladakh", "manipur"])
    samples = [("all areas", d), ("without Jammu and Kashmir, Ladakh and Manipur", d[~troubled]), ("areas at least 5% Muslim", d[d.muslim >= 0.05]),
               ("without Kerala, West Bengal and Assam", d[~d.state.isin(["kerala", "west bengal", "assam"])])]
    rows = []
    for outcome in ("log_count", "log_value"):
        for name, frame in samples:
            rows.append(fit(frame, outcome, x, wild=name == "all areas", sample=name))
        e, dx = changes(d, outcome, x)
        rows.append(Within(e, "dy", dx, absorb=("unit", "t")).row(wild=True, sample="area and all-India quarter effects only") | {"outcome": outcome})
        rows.append(Within(d, outcome, x, absorb=("unit_season", "state_t")).row(wild=True, sample="levels, with each area's own seasons") | {"outcome": outcome})
        rows.append(leave_one_state_out(e, "dy", dx, absorb=STATE_QUARTER) | {"sample": "leave one state out", "outcome": outcome})
    robust = pd.DataFrame(rows)

    # Year by year: Ramadan moved into January-March in three steps, 2023, 2024 and 2025
    e, dx = changes(d, "log_count", x)
    for year in (2023, 2024, 2025):
        e[f"step_{year}"] = e[dx[0]].where(e.year.eq(year), 0.0).where(e[dx[0]].notna())
    steps = [f"step_{year}" for year in (2023, 2024, 2025)]
    yearly = pd.DataFrame([Within(e, "dy", [s, *[o for o in steps if o != s]], absorb=STATE_QUARTER).row(wild=True, year=int(s[-4:])) for s in steps])

    e, dx = changes(d, "log_count", x)
    moved = e[e[dx[0]].abs() > 0]
    bins = binned(moved, "dy", dx[0], absorb=STATE_QUARTER, bins=15)
    within = Within(e, "dy", dx, absorb=STATE_QUARTER)
    spread = pd.DataFrame([{"sd_muslim_share_within_state": float(d.drop_duplicates("unit").groupby("state").muslim.transform(lambda s: s - s.mean()).std()),
                            "sd_regressor_change_within_state_quarter": float(np.std(within.Xt[:, 0])),
                            "areas": int(d.unit.nunique()), "area_quarters_where_calendar_moved": int(len(moved.dropna(subset=["dy"])))}])

    holdout = pd.concat([holdout_tests(d, own if together else x, outcome=outcome, group="state_t", geography="district area", regressors_label="three festivals" if together else "Id-ul-Fitr")
                         for outcome in ("log_count", "log_value") for together in (False, True)])

    save_tests("festival_timing", tests=tests, other=other, placebo=placebo, robustness=robust, yearly=yearly, bins=bins, spread=spread, holdout=holdout)
    main_row = tests[(tests.term == NAMES[x]) & (tests.outcome == "log_count") & (tests.model == "alone")].iloc[0]
    gain = holdout[(holdout.year == "pooled") & (holdout.outcome == "log_count") & (holdout.regressors_label == "Id-ul-Fitr")].r2_oos.iloc[0]
    early = placebo[(placebo.term == NAMES[x]) & placebo.placebo.eq("calendar moved 2 quarters earlier")].iloc[0]
    log_idea("festival_timing", "Festivals that move between quarters carry payments with them", "609 district areas x quarter", "2019 Q1-2026 Q3",
             "four-quarter change in log count on four-quarter change in Muslim share x share of the Id-ul-Fitr run-up in the quarter, within state and quarter",
             main_row, "no signal",
             note=f"No lift: the estimate is negative. Year by year it is {yearly.estimate.iloc[0]:.2f} in 2023, {yearly.estimate.iloc[1]:.2f} in 2024 and {yearly.estimate.iloc[2]:.2f} in 2025, "
                  f"and a calendar moved two quarters earlier gives {early.estimate:.3f} (bootstrap p {early.p_wild:.3f}). Nothing for transaction value, Id-ul-Zuha or Easter.",
             holdout_r2=gain)
    for name, table in [("tests", tests), ("other", other), ("placebo", placebo), ("robustness", robust), ("yearly", yearly), ("spread", spread)]:
        print(f"\n== {name}")
        print(table.round(4).to_string(index=False))
    print("\n== holdout")
    print(holdout[holdout.year == "pooled"].round(4).to_string(index=False))
    return main_row, gain


if __name__ == "__main__":
    main()
