"""Does the monsoon move the things that are supposed to carry it to payments?

Each link uses the same design and placebo-rainfall inference as india_rain.py:
district effects, state-by-year effects and a district quadratic trend, with the monsoon
(June-September) anomaly of the district.

  rain -> public-works employment   MGNREGA persondays, financial years 2014-2024
  rain -> kharif crop output        district production of the main monsoon crops
  rain -> farm wages                men's field-labour wages, agricultural years 2014-2023
  rain -> night lights              annual VIIRS radiance of 2011 Census districts, 2012-2024
  crop output -> payments           the last step, with state-clustered errors only

`python india_mechanism.py` runs every link whose input table is present.
"""

import sys

import numpy as np
import pandas as pd
from india_inference import RainDraws
from india_panel import monsoon, rain_month, standardize
from india_rain import HORIZONS, OUT, PRIMARY, load, monsoon_model, monsoon_rows, run
from scipy import stats
from prepare_pulse import DATA

REPS = 2000
FIRST_PLACEBO_YEAR = 1981


def rain_effect(d, history, label, kinds=("linear", "hinge", "category"), design=PRIMARY, seed=3):
    """Effect of the monsoon anomaly on d.y. `d` needs id, state, rain_year and y. Placebo
    years are all monsoons before the first year of the outcome."""
    d = d[d.id.isin(history["z"].index)].reset_index(drop=True)
    d = d[d.groupby("id").y.transform("size") >= 5].reset_index(drop=True)
    years = sorted(d.rain_year.unique())
    draws = RainDraws(history, years, range(FIRST_PLACEBO_YEAR, min(years)), REPS, seed=seed)
    model = monsoon_model(d, **design)
    rows = []
    for kind in kinds:
        table, *_ = run(d, model, draws, kind, label, {"districts": d.id.nunique(),
                                                     "years": f"{min(years)}-{max(years)}"})
        rows.extend(table)
    return rows


def public_works():
    m = pd.read_csv(DATA / "mgnrega_employment" / "india_district_fy.csv")
    m = m[m.fy_start.between(2014, 2024) & (m.persondays > 0)]  # financial year 2025 is incomplete
    return pd.DataFrame({"id": m.state + "|" + m.district, "state": m.state, "rain_year": m.fy_start,
                         "persondays": np.log(m.persondays),
                         "households": np.log(m.households_worked.clip(lower=1))})


LINKS = {}


def link(name):
    def register(function):
        LINKS[name] = function
        return function
    return register


@link("public_works")
def link_public_works(pay, history):
    m = public_works()
    rows = []
    for column, label in [("persondays", "public-works persondays"), ("households", "public-works households")]:
        rows += rain_effect(m.assign(y=m[column]), history, f"rain -> {label}")
    return rows


# Monsoon-season food grains, pulses and oilseeds, all reported in tonnes. Cotton and jute
# (bales) and sugarcane (a twelve-month crop) are left out.
BASKET = ["rice", "maize", "bajra", "jowar", "ragi", "small millets", "arhar tur", "moong green gram", "urad",
          "moth", "other kharif pulses", "horse gram", "cowpea lobia", "guar seed", "soyabean", "groundnut",
          "sesamum", "castor seed", "niger seed", "sunflower"]
LAST_REPORT_YEAR = 2022  # the official report form ends here; later years come from a mirror


def kharif_output(crops=BASKET, last_year=LAST_REPORT_YEAR):
    """Monsoon-season area, production and yield of a set of crops by payments district and
    agricultural year. Rice also counts its autumn and winter crops and maize its autumn
    crop, which is how the eastern states label their monsoon harvests."""
    c = pd.read_csv(DATA / "des_crops_apy" / "district_crop_season_year.csv")
    seasons = np.where(c.crop.eq("rice"), c.season.isin(["kharif", "autumn", "winter"]),
                       np.where(c.crop.eq("maize"), c.season.isin(["kharif", "autumn"]), c.season.eq("kharif")))
    c = c[seasons & c.crop.isin(crops) & c.production_unit.eq("tonnes") & c.agri_year_start.le(last_year)]
    c = c[(c.area_ha > 0) & (c.production > 0)]
    # Some rows repeat another season's exact figures for the same district, year and crop.
    c = c.drop_duplicates(["state", "district", "agri_year_start", "crop", "area_ha", "production"])
    names = pd.read_csv(DATA / "des_crops_apy" / "pulse_district_match.csv")
    c = c.merge(names, on=["state", "district"])
    c["id"] = c.pulse_state + "|" + c.pulse_district
    g = c.groupby(["id", "pulse_state", "agri_year_start"])[["area_ha", "production"]].sum().reset_index()
    g = g[g.groupby("id").area_ha.transform("mean") >= 1000]  # districts with almost no farming
    out = pd.DataFrame({"id": g.id, "state": g.pulse_state, "rain_year": g.agri_year_start,
                        "production": np.log(g.production), "area": np.log(g.area_ha)})
    out["yield"] = out.production - out.area
    # Drop district-years more than four-fold away from the district's usual output or yield:
    # these are source errors or boundary changes, not harvests.
    for column in ("production", "yield"):
        out = out[(out[column] - out.groupby("id")[column].transform("median")).abs() <= np.log(4)]
    return out.reset_index(drop=True)


@link("crops")
def link_crops(pay, history):
    k = kharif_output()
    rows = []
    for column, label in [("production", "kharif output"), ("yield", "kharif yield"), ("area", "kharif area")]:
        rows += rain_effect(k.assign(y=k[column]), history, f"rain -> {label}")
    rice = kharif_output(["rice"])
    rows += rain_effect(rice.assign(y=rice.production), history, "rain -> monsoon rice output", kinds=("linear", "hinge"))
    longer = kharif_output(last_year=2024)
    rows += rain_effect(longer.assign(y=longer.production), history, "rain -> kharif output, to 2024-25",
                        kinds=("linear",))
    return rows


@link("crops_to_payments")
def link_crops_to_payments(pay, _):
    """Do payments rise after a better-than-usual harvest? Payments are measured as the
    change since April-June of the same year, with district and state-by-year effects.
    There is no placebo for crop output, so the errors are clustered by state only."""
    rows = []
    for last_year, label in [(LAST_REPORT_YEAR, "official reports"), (2024, "with two mirror years")]:
        k = kharif_output(last_year=last_year)
        for horizon, (quarter, lead) in HORIZONS.items():
            if quarter == 2:
                continue  # April-June of the next year is itself a reference quarter
            d = monsoon_rows(pay, quarter, lead, base=2).merge(k[["id", "rain_year", "production"]],
                                                              on=["id", "rain_year"])
            d = d[d.groupby("id").y.transform("size") >= 3].reset_index(drop=True)
            model = monsoon_model(d, state_year=True, trend=0)
            beta, se = model.fit(d[["production"]].to_numpy())
            rows.append({"test": "kharif output -> payments", "term": "payments elasticity to kharif output",
                         "crop_years": label, "outcome_quarter": horizon,
                         "years": f"{d.rain_year.min()}-{d.rain_year.max()}", "districts": d.id.nunique(),
                         "n": model.n, "elasticity": beta[0], "se_state_cluster": se[0],
                         "ci_low": beta[0] - model.crit * se[0], "ci_high": beta[0] + model.crit * se[0],
                         "p_state_cluster": 2 * stats.t.sf(abs(beta[0] / se[0]), model.G - 1)})
    return rows


FIELD = ["ploughman", "sower", "weeder", "reaper_harvester", "field_labour"]


def farm_wages(months):
    """Men's field-labour wage by payments district and agricultural year (July-June), as
    the centre-weighted mean over the given months and the field operations reported."""
    w = pd.read_csv(DATA / "awi_wages" / "district_month_india.csv")
    names = pd.read_csv(DATA / "awi_wages" / "pulse_district_match_india.csv")
    names = names[names.how.ne("unmatched")]
    w = w[w.sex.eq("men") & w.occupation.isin(FIELD) & w.month.isin(months)].merge(names, on=["state", "district"])
    w["id"] = w.pulse_state + "|" + w.pulse_district
    w["total"] = w.wage_inr_per_day * w.centre_rows
    g = w.groupby(["id", "pulse_state", "agri_year_start"])[["total", "centre_rows"]].sum().reset_index()
    return pd.DataFrame({"id": g.id, "state": g.pulse_state, "rain_year": g.agri_year_start,
                         "y": np.log(g.total / g.centre_rows)})


@link("farm_wages")
def link_farm_wages(pay, history):
    rows = rain_effect(farm_wages([10, 11, 12]), history, "rain -> farm wage, October-December")
    rows += rain_effect(farm_wages(range(1, 13)), history, "rain -> farm wage, July to June",
                        kinds=("linear", "hinge"))
    return rows


def census_units():
    """Monsoon history on 2011 Census districts, the units of the night-lights panel. A
    census district takes the mean rainfall of the present-day districts inside it."""
    census = pd.read_csv(DATA / "population" / "india_district_census_2011.csv")
    census["unit"] = "census " + census.census_code.astype(str)
    totals = monsoon(rain_month()).merge(census[["state", "district", "unit"]], on=["state", "district"])
    totals = totals.groupby(["unit", "year"], as_index=False).rain_mm.mean()
    totals = standardize(totals, ["unit"])
    history = {m: totals.pivot(index="unit", columns="year", values=m) for m in ("z", "pct")}
    state = census.groupby("unit").state.agg(lambda x: x.mode()[0])
    return history, state


@link("night_lights")
def link_night_lights(pay, _):
    history, state = census_units()
    v = pd.read_csv(DATA / "viirs_nightlights" / "raw" / "nightlights_district_panel.csv")
    v["id"] = "census " + v.district_id.astype(str)
    v = v[v.id.isin(state.index) & (v["mean"] > 0)]
    rows = []
    for lead, label in [(0, "same calendar year"), (1, "following calendar year")]:
        d = pd.DataFrame({"id": v.id, "state": v.id.map(state), "rain_year": v.year - lead, "y": np.log(v["mean"])})
        rows += rain_effect(d, history, f"rain -> night lights, {label}", kinds=("linear", "hinge"))
    return rows


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    OUT.mkdir(parents=True, exist_ok=True)
    pay, trait, history = load()
    wanted = sys.argv[1:] or list(LINKS)
    for name in wanted:
        table = pd.DataFrame(LINKS[name](pay, history))
        table.to_csv(OUT / f"mechanism_{name}.csv", index=False)
        show = ["test", "term", "crop_years", "outcome_quarter", "years", "districts", "n", "estimate_pct",
                "elasticity", "placebo_sd", "se_state_cluster", "ci_low", "ci_high", "p_state_cluster", "p_placebo",
                "cluster_test_false_positive_rate"]
        print(table[[c for c in show if c in table]].round(3).to_string())
