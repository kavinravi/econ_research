"""Does the toll-traffic link hold when the plazas that could not be placed before are added?

test_fastag_tolls.py placed 776 of 1,345 toll plazas in a district (80% of FASTag transactions).
data/fastag_plaza_locations places another 433 from two lists the toll operator publishes. Only
the 215 placed with high or medium confidence are used here: checked against the plazas already
placed, 95% and 80% of those land in the same district, against 14% of placements that rest on
a list's district column alone.

The same comparison as the main test is run on four sets of plazas:
  as before                    the 776 placed plazas
  with the new plazas          those and the 215 new ones
  with the new plazas, and 34 earlier placements corrected
                               the new lists also disagree with 34 earlier placements, with high confidence
  only districts with no plaza before
                               district polygons that enter only through a new plaza: a test on places the
                               original estimate never saw

Tables written: estimates, later_years, coverage.

Run from the analysis directory:
    ../.venv/bin/python test_fastag_more_plazas.py
"""
import pandas as pd

from predictors import DATA, Within, holdout_tests, log_idea, save_tests
from test_fastag_tolls import CLASSES, areas, with_traffic

KEEP = ("high", "medium")


def placements():
    old = pd.read_csv(DATA / "fastag_tolls" / "plazas.csv").dropna(subset=["polygon_name"])[["plaza_id", "state", "polygon_name"]]
    new = pd.read_csv(DATA / "fastag_plaza_locations" / "plazas_located.csv")
    new = new[new.confidence.isin(KEEP)].dropna(subset=["polygon_name"])[["plaza_id", "state", "polygon_name"]]
    doubt = pd.read_csv(DATA / "fastag_plaza_locations" / "earlier_placements_in_doubt.csv")
    fixed = old.merge(doubt[["plaza_id", "new_state", "new_polygon_name"]], on="plaza_id", how="left")
    moved = fixed.new_polygon_name.notna()
    fixed.loc[moved, "state"], fixed.loc[moved, "polygon_name"] = fixed.new_state[moved], fixed.new_polygon_name[moved]
    fixed = fixed[["plaza_id", "state", "polygon_name"]]
    assert not set(old.plaza_id) & set(new.plaza_id)
    return {"as before": old, "with the new plazas": pd.concat([old, new]), "with the new plazas, and 34 earlier placements corrected": pd.concat([fixed, new])}, int(moved.sum())


def plaza_quarters(where):
    m = pd.read_csv(DATA / "fastag_tolls" / "plaza_month.csv").drop(columns=["state", "district"]).merge(where, on="plaza_id")
    m["unit"] = m.state + "|" + m.polygon_name
    m["t"] = m.year * 4 + (m.month - 1) // 3
    for name, columns in CLASSES.items():
        m[name] = m[columns].sum(axis=1, min_count=1)
    q = m.groupby(["plaza_id", "unit", "t"], as_index=False).agg(months=("month", "nunique"), cars=("cars", "sum"), goods=("goods", "sum"))
    return q[q.months.eq(3) & q.cars.gt(0) & q.goods.gt(0)]


LENSES = (("dy", 1, ("st",), "quarter on quarter"), ("dy", 1, ("st", "us"), "quarter on quarter, own seasonal pattern removed"), ("dy4", 4, ("st",), "year on year"))


def estimates(panels):
    rows = []
    for name, g in panels.items():
        for y, k, absorb, how in LENSES:
            s = g.dropna(subset=[y, f"cars_{k}", f"goods_{k}"])
            s = s[s.groupby("st").unit.transform("size") > 1]
            if s.unit.nunique() < 20:
                continue
            rows.append(Within(s, y, f"cars_{k}", absorb=absorb, cluster="state").row(wild=True, plazas=name, change=how, model="cars alone", areas=s.unit.nunique()))
            rows.append(Within(s, y, [f"cars_{k}", f"goods_{k}"], absorb=absorb, cluster="state").row(wild=False, plazas=name, change=how, model="cars beside goods", areas=s.unit.nunique()))
    return pd.DataFrame(rows)


def later_years(panels):
    return pd.concat([holdout_tests(g, ["log_toll_cars"], k=1, group="state_t", years=(2024, 2025, 2026), window=2, plazas=name) for name, g in panels.items() if not name.startswith("only")], ignore_index=True)


def coverage(sets):
    m = pd.read_csv(DATA / "fastag_tolls" / "plaza_month.csv")
    total = m.groupby("year").car_jeep_transactions.sum()
    rows = []
    for name, where in sets.items():
        inside = m[m.plaza_id.isin(where.plaza_id)]
        rows.append({"plazas": name, "plazas_placed": where.plaza_id.nunique(), "district_polygons": (where.state + "|" + where.polygon_name).nunique(),
                     **{f"share_of_car_crossings_{y}": inside[inside.year == y].car_jeep_transactions.sum() / total[y] for y in total.index}})
    return pd.DataFrame(rows)


def main():
    sets, moved = placements()
    base = areas()
    panels = {name: with_traffic(base, plaza_quarters(where)) for name, where in sets.items()}
    before = set(sets["as before"].state + "|" + sets["as before"].polygon_name)
    widest = panels["with the new plazas"]
    panels["only districts with no plaza before"] = widest[~widest.unit.isin(before)]
    e, later, cover = estimates(panels), later_years(panels), coverage(sets)
    save_tests("fastag_more_plazas", estimates=e, later_years=later, coverage=cover)
    pd.set_option("display.width", 250)
    print(cover.round(3).to_string(index=False))
    print(e[["plazas", "change", "model", "estimate", "ci_low", "ci_high", "p", "p_wild", "n", "areas", "clusters"]].round(4).to_string(index=False))
    print(later[["plazas", "year", "n_test", "r2_oos", "r2_low", "r2_high", "corr_oos", "corr_low", "corr_high", "states_improved", "states"]].round(4).to_string(index=False))

    def pick(plazas, how, model="cars alone"):
        return e[(e.plazas == plazas) & (e.change == how) & (e.model == model)].iloc[0]

    wide, unseen, unseen_year = pick("with the new plazas", "quarter on quarter"), pick("only districts with no plaza before", "quarter on quarter"), pick("only districts with no plaza before", "year on year")
    rule = later[(later.plazas == "with the new plazas") & later.year.astype(str).eq("pooled")].iloc[0]
    share = cover.set_index("plazas").loc["with the new plazas"]
    log_idea("fastag_more_plazas", "The toll-traffic link holds when 215 more plazas are placed, and in districts the first test never saw",
             f"{int(wide.areas)} district polygons with a located toll plaza x quarter", "2022 Q2 to 2026 Q3",
             "elasticity of transactions to car traffic, quarter on quarter within state and quarter, with the newly placed plazas added", wide, "promising",
             f"placed plazas now carry {share.share_of_car_crossings_2022:.0%} of 2022 car crossings and {share.share_of_car_crossings_2026:.0%} of 2026's (86% and 75% before); "
             f"in the {int(unseen.areas)} districts that enter only through a new plaza the elasticity is {unseen.estimate:.3f} ({unseen.ci_low:.3f} to {unseen.ci_high:.3f}; bootstrap p {unseen.p_wild:.3f}) "
             f"and year on year {unseen_year.estimate:.3f} ({unseen_year.ci_low:.3f} to {unseen_year.ci_high:.3f}; bootstrap p {unseen_year.p_wild:.3f}); "
             f"correcting {moved} earlier placements the new lists dispute leaves {pick('with the new plazas, and 34 earlier placements corrected', 'quarter on quarter').estimate:.3f}",
             holdout_r2=rule.r2_oos)
    return e, later, cover, moved


if __name__ == "__main__":
    main()
