"""Census 2011 district indicators for the 640 districts, keyed by the census district code.

Sources under `data/census2011_districts/raw/` (see `fetch_census2011_districts.py`):
  Primary Census Abstract, India/state/district workbook: population, literates, workers, SC and ST;
  table A-1: area in square km;
  table HH-12, one workbook per state: households availing banking services and owning each asset;
  table HH-7, one workbook per state: households by main source of lighting.
HH tables count normal households and leave out institutional ones. Shares are percentages.
"""

import pandas as pd
from predictors import _similarity, district_key
from prepare_pulse import DATA

FOLDER = DATA / "census2011_districts"
RAW = FOLDER / "raw"
HH12 = ["hh_enumerated", "hh_banking", "hh_radio", "hh_television", "hh_computer_internet", "hh_computer_no_internet",
        "hh_landline_only", "hh_mobile_only", "hh_landline_and_mobile", "hh_bicycle", "hh_two_wheeler", "hh_car",
        "hh_tv_computer_phone_vehicle", "hh_no_listed_asset"]
HH7 = ["hh_enumerated", "hh_lighting_electricity", "hh_lighting_kerosene", "hh_lighting_solar", "hh_lighting_other_oil",
       "hh_lighting_other", "hh_no_lighting"]


def abstract():
    pca = pd.read_excel(RAW / "DDW_PCA0000_2011_Indiastatedist.xlsx")
    total = pca[pca.TRU.eq("Total")].set_index("District")
    india, states = total[total.Level.eq("India")].iloc[0], total[total.Level.eq("STATE")]
    d = total[total.Level.eq("DISTRICT")]
    assert d.index.tolist() == list(range(1, 641)) and len(states) == 35
    counts = [c for c in d.columns if c.startswith(("No_HH", "TOT_", "P_", "MAIN", "MARG", "NON_"))]
    assert (d[counts].sum() == india[counts]).all() and (states[counts].sum() == india[counts]).all()
    part = lambda tru: pca[pca.Level.eq("DISTRICT") & pca.TRU.eq(tru)].set_index("District").TOT_P
    assert (part("Rural") + part("Urban") == d.TOT_P).all()
    state_name = states.set_index("State").Name
    out = pd.DataFrame({
        "census2011_state_code": d.State, "census2011_state": d.State.map(state_name), "census2011_district": d.Name,
        "population_total": d.TOT_P, "population_rural": part("Rural"), "population_urban": part("Urban"),
        "households_total": d.No_HH, "population_age_0_6": d.P_06, "literates": d.P_LIT,
        "sc_population": d.P_SC, "st_population": d.P_ST,
        "workers_total": d.TOT_WORK_P, "workers_main": d.MAINWORK_P, "workers_marginal": d.MARGWORK_P,
        "cultivators": d.MAIN_CL_P + d.MARG_CL_P, "agricultural_labourers": d.MAIN_AL_P + d.MARG_AL_P,
        "household_industry_workers": d.MAIN_HH_P + d.MARG_HH_P, "other_workers": d.MAIN_OT_P + d.MARG_OT_P,
    })
    kinds = ["cultivators", "agricultural_labourers", "household_industry_workers", "other_workers"]
    assert (out[kinds].sum(axis=1) == out.workers_total).all()
    return out.rename_axis("census2011_code")


def area(population):
    a = pd.read_excel(RAW / "A-1_NO_OF_VILLAGES_TOWNS_HOUSEHOLDS_POPULATION_AND_AREA.xlsx", header=None, skiprows=4, dtype={0: str, 1: str})
    total = a[a[5].eq("Total")]
    d = total[total[3].eq("DISTRICT")]
    d = d.set_index(d[1].astype(int))
    assert d.index.tolist() == list(range(1, 641)) and (d[10] == population).all()
    states = total[total[3].eq("STATE")].set_index(0)[13].astype(float)
    sums = d.groupby(0)[13].sum()
    short = sums[(sums - states).abs() > 1]  # Jammu & Kashmir's state area includes territory that was not enumerated
    assert short.index.tolist() == ["01"], short
    return d[13].astype(float)


def households(table, names):
    """District totals of one HH table, checked against each state row and the India workbook."""
    frames, state_rows = [], []
    for code in range(1, 36):
        x = pd.read_excel(RAW / f"DDW-{table}-{code:02d}00.xls", header=None, dtype=str)
        x = x[x[0].eq(table) & x[6].eq("Total")]
        assert x[1].eq(f"{code:02d}").all()
        values = x.iloc[:, 7:].astype("int64").set_axis(names, axis=1)
        whole = x[3].eq("00000") & x[4].eq("000000")
        state, d = values[whole & x[2].eq("000")], values[whole & x[2].ne("000")]
        assert len(state) == 1 and x[5][d.index].str.startswith("District - ").all()
        assert (d.sum() == state.iloc[0]).all(), (table, code)
        frames.append(d.set_index(x[2][d.index].astype(int)))
        state_rows.append(state.iloc[0])
    india = pd.read_excel(RAW / f"DDW-{table}-0000.xls", header=None, dtype=str)
    india = india[india[0].eq(table) & india[6].eq("Total") & india[5].str.contains("INDIA")].iloc[0, 7:].astype("int64")
    assert (pd.DataFrame(state_rows).sum().to_numpy() == india.to_numpy()).all()
    out = pd.concat(frames)
    assert sorted(out.index) == list(range(1, 641))
    return out.sort_index()


def main():
    d = abstract()
    d["area_km2"] = area(d.population_total)
    assets, lighting = households("HH4012", HH12), households("HH2507", HH7)
    assert (assets.hh_enumerated == lighting.hh_enumerated).all()
    d = d.join(assets).join(lighting.drop(columns="hh_enumerated"))

    pct = lambda part, whole: (100 * part / whole).round(3)
    d["urban_share_pct"] = pct(d.population_urban, d.population_total)
    d["population_per_km2"] = (d.population_total / d.area_km2).round(1)
    d["literacy_rate_pct"] = pct(d.literates, d.population_total - d.population_age_0_6)  # of population aged 7 and over
    d["sc_share_pct"], d["st_share_pct"] = pct(d.sc_population, d.population_total), pct(d.st_population, d.population_total)
    d["work_participation_pct"] = pct(d.workers_total, d.population_total)
    for kind in ["cultivators", "agricultural_labourers", "household_industry_workers", "other_workers"]:
        d[kind[:-1] + "_share_pct"] = pct(d[kind], d.workers_total)
    d["hh_mobile"] = d.hh_mobile_only + d.hh_landline_and_mobile
    for col in ["banking", "television", "computer_internet", "mobile", "two_wheeler", "car", "radio", "no_listed_asset", "lighting_electricity"]:
        d[f"hh_{col}_pct"] = pct(d[f"hh_{col}"], d.hh_enumerated)

    # Codes must mean the same districts as in the Pulse crosswalk, and carry the current state in Pulse spelling.
    xwalk = pd.read_csv(DATA / "boundaries" / "india_district_crosswalk.csv").dropna(subset="census2011_code")
    names = xwalk.drop_duplicates("census2011_code").set_index("census2011_code").census2011_district
    names = names.reindex(d.index)
    score = [1.0 if pd.isna(b) else _similarity(district_key(a), district_key(b)) for a, b in zip(d.census2011_district, names)]
    odd = d.census2011_district[pd.Series(score, index=d.index) < 0.7]
    print("names that differ between the abstract and the 2011 map:", dict(zip(odd, names[odd.index])))
    assert len(odd) <= 8
    state_now = xwalk.groupby("census2011_code").state.agg(lambda s: s.mode()[0])
    d.insert(0, "state", state_now.reindex(d.index))
    d["state"] = d.state.fillna(d.groupby("census2011_state").state.transform("first"))
    assert d.state.notna().all() and d.state.nunique() == 36
    d.reset_index().to_csv(FOLDER / "district.csv", index=False)
    # The usual per-source crosswalk, here one 2011 district to one or more Pulse districts.
    links = xwalk.assign(source_district=xwalk.census2011_code.map(d.census2011_district), pulse_district=xwalk.district,
                         method=xwalk.relation, score=xwalk.parent_area_share_pct.div(100).round(3))
    links = links[["state", "source_district", "census2011_code", "pulse_district", "method", "score"]]
    assert not links.duplicated(["state", "pulse_district"]).any()
    links.sort_values(["census2011_code", "pulse_district"]).to_csv(FOLDER / "district_crosswalk.csv", index=False)
    print(len(d), "districts,", d.shape[1], "columns; population", d.population_total.sum())


if __name__ == "__main__":
    main()
