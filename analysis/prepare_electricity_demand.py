"""Build state electricity tables from the saved CEA monthly and Grid-India daily files.

`state_month.csv` joins the Central Electricity Authority monthly power supply position
(energy requirement, energy supplied, peak demand, peak met) to monthly sums of the daily
energy met that Grid-India reports for each state. `state_day.csv.gz` keeps the daily values.
Rows that are not one Pulse state (the combined Jammu and Kashmir and Ladakh row, the Damodar
Valley Corporation, regions, bulk consumers, India) stay in the tables under `entity_type`.
"""

import re

import numpy as np
import pandas as pd
import pymupdf

from predictors import state_key
from prepare_pulse import DATA
from prepare_sources import save

FOLDER = DATA / "electricity_demand"
RAW = FOLDER / "raw"
START = "2017-01-01"
MERGER = "2022-06-01"  # first day the two western union territories are reported as one
GROUP = "jammu and kashmir and ladakh"
DVC = "damodar valley corporation"
DNHDD = "dadra and nagar haveli and daman and diu"
ALIASES = {
    "up": "uttar pradesh", "hp": "himachal pradesh", "mp": "madhya pradesh", "keralam": "kerala",
    "jammu and kashmir": GROUP, "j and k ut and ladakh ut": GROUP, "ut of j and k and ladakh": GROUP,
    "dvc": DVC, "damodar valley corporation jharkhand and west bengal": DVC,
    "dd": DNHDD, "dnh": DNHDD, "dnhddpdcl": DNHDD,
    "nr": "northern region", "wr": "western region", "sr": "southern region", "er": "eastern region",
    "ner": "north eastern region", "all india": "india",
}
PULSE = set(pd.read_csv(DATA / "phonepe_pulse" / "state_quarter.csv.gz", usecols=["state"]).state)
NUMBER = re.compile(r"^-?[\d,]+(\.\d+)?$")


def label(name):
    """Pulse spelling for a state, otherwise a plain lower-case name for the reporting unit."""
    key = state_key(re.sub(r"\(#*\)|[#*]", "", str(name)))
    if {"haveli", "daman"} & set(key.split()):
        return DNHDD
    return ALIASES.get(key, key)


def entity_type(name):
    if name in PULSE:
        return "state"
    if name in (GROUP, DVC, "india"):
        return {GROUP: "state_group", DVC: "utility", "india": "country"}[name]
    return "region" if name.endswith("region") and not name.startswith("others") else "other"


def cea_monthly():
    """One row per reporting unit and month from the compiled CEA reports."""
    d = pd.read_csv(RAW / "cea_monthly" / "power-supply-position-energy-and-peak.csv", parse_dates=["date"])
    d = d[d.date >= START]
    d = d.rename(columns={
        "state_name": "source_name", "energy_requirement": "energy_requirement_mu",
        "energy_supplied": "energy_met_mu", "peak_demand": "peak_demand_mw", "peak_met": "peak_demand_met_mw",
    }).assign(state=d.state_name.map(label))
    assert not d.duplicated(["state", "date"]).any()
    assert d.groupby("date").state.agg(lambda s: PULSE - {"ladakh", "jammu and kashmir"} <= set(s)).all()
    # CEA prints regional and national energy totals; the island territories are outside the regions.
    regions = d[d.level.eq("Region")].groupby("date").energy_met_mu.sum()
    india = d[d.level.eq("All India")].set_index("date").energy_met_mu
    assert (regions - india).abs().max() <= 3, (regions - india).abs().max()
    return d[["state", "source_name", "date", "energy_requirement_mu", "energy_met_mu",
              "peak_demand_mw", "peak_demand_met_mw"]]


def pdf_rows(path, marker):
    """Place name and figures of each table row on the report page that carries `marker`."""
    for page in pymupdf.open(path):
        lines = [text.strip() for text in page.get_text().splitlines() if text.strip()]
        if not any(marker in text for text in lines):
            continue
        i = 1
        while i < len(lines):
            if NUMBER.match(lines[i]) and not NUMBER.match(lines[i - 1]):
                j = i
                while j < len(lines) and NUMBER.match(lines[j]):
                    j += 1
                if j - i in (4, 8):
                    yield label(lines[i - 1].split("/")[-1]), [float(x.replace(",", "")) for x in lines[i:j]]
                i = j
            else:
                i += 1


def check_against_pdfs(cea):
    """The compiled table must repeat the original CEA reports kept as a sample."""
    kinds = {"energy": ("Energy Requirement", ["energy_requirement_mu", "energy_met_mu"]),
             "peak": ("Peak Demand", ["peak_demand_mw", "peak_demand_met_mw"])}
    compared, months = 0, {}
    for path in sorted((RAW / "cea_pdf").glob("*.pdf")):
        kind, month = path.stem.split("_")
        marker, columns = kinds[kind]
        table = pd.DataFrame([(name, *values) for name, values in pdf_rows(path, marker)])
        printed = table.groupby(0).sum()  # adds the two western territories printed apart before June 2022
        months[kind, month] = printed
        compiled = cea[cea.date.eq(month + "-01")].set_index("state")[columns]
        both = printed.index.intersection(compiled.index)
        assert len(both) >= 41, (path.name, len(both))
        assert (printed.loc[both, [1, 2]].to_numpy() == compiled.loc[both].to_numpy()).all(), path.name
        compared += len(both)
    # May 2026 energy is not on the CEA site; the compiled figure is April-to-June less April and June.
    june, april = months["energy", "2026-06"], months["energy", "2026-04"]
    may = (june[[5, 6]].to_numpy() - june[[1, 2]].to_numpy() - april.reindex(june.index)[[1, 2]].to_numpy())
    compiled = cea[cea.date.eq("2026-05-01")].set_index("state").reindex(june.index)
    gap = np.abs(may - compiled[["energy_requirement_mu", "energy_met_mu"]].to_numpy())
    assert np.nanmax(gap) <= 2, np.nanmax(gap)
    return compared, len(months)


def grid_daily():
    """Daily energy met by reporting unit, in million units, from the compiled Grid-India reports."""
    d = pd.read_csv(RAW / "grid_india_daily" / "POSOCO_data.csv")
    energy = d.filter(like=": EnergyMet").set_axis(pd.to_datetime(d.yyyymmdd.astype(str)))
    energy.columns = energy.columns.str.replace(": EnergyMet", "")
    energy = energy.where(energy > 0)  # the file writes 0 where a unit is not reported
    merged, apart = energy.pop("DNHDDPDCL"), energy.pop("DD") + energy.pop("DNH")
    assert merged[:"2022-05-31"].isna().all() and apart[MERGER:].isna().all()
    energy[DNHDD] = merged.fillna(apart)
    units = energy.drop(columns=["NR", "WR", "SR", "ER", "NER", "India"])
    gap = (units.sum(axis=1) / energy["India"] - 1)[START:].dropna()
    assert gap.abs().median() < 0.001 and (gap.abs() > 0.02).mean() < 0.01, gap.describe()
    long = energy.rename(columns=label).rename_axis(index="date", columns="state").stack().rename("energy_met_mu")
    return long.dropna().reset_index()


def main():
    cea = cea_monthly()
    compared, reports = check_against_pdfs(cea)
    print(f"CEA table equals {reports} original reports on {compared} unit-months")
    daily = grid_daily()
    names = pd.concat([
        cea.assign(source="cea_monthly")[["state", "source", "source_name"]],
        pd.read_csv(RAW / "grid_india_daily" / "POSOCO_data.csv", nrows=0).filter(like=": EnergyMet").columns
        .str.replace(": EnergyMet", "").to_frame(name="source_name").assign(
            source="grid_india_daily", state=lambda f: f.source_name.map(label)),
    ]).drop_duplicates()
    names["entity_type"] = names.state.map(entity_type)
    names["pulse_states"] = np.select(
        [names.entity_type.eq("state"), names.state.eq(GROUP)], [names.state, "jammu and kashmir; ladakh"], "")
    save("electricity_demand", "state_crosswalk.csv",
         names[["source", "source_name", "state", "entity_type", "pulse_states"]], ["source", "source_name"])

    daily = daily[daily.date >= START].assign(entity_type=lambda f: f.state.map(entity_type))
    assert not daily.duplicated(["state", "date"]).any()
    daily.sort_values(["state", "date"])[["state", "entity_type", "date", "energy_met_mu"]].to_csv(
        FOLDER / "state_day.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})

    sums = daily.assign(year=daily.date.dt.year, month=daily.date.dt.month).groupby(
        ["state", "year", "month"]).energy_met_mu.agg(daily_energy_met_mu="sum", daily_days="count").reset_index()
    cea = cea.assign(year=cea.date.dt.year, month=cea.date.dt.month)
    month = cea.drop(columns=["date", "source_name"]).merge(sums, on=["state", "year", "month"], how="outer")
    month.insert(1, "entity_type", month.state.map(entity_type))
    month["daily_energy_met_mu"] = month.daily_energy_met_mu.round(3)
    month["daily_days"] = month.daily_days.astype("Int64")
    save("electricity_demand", "state_month.csv", month, ["state", "year", "month"])

    places = month[month.entity_type.isin(["state", "state_group"])]
    both = places.dropna(subset=["energy_met_mu", "daily_energy_met_mu"])
    both = both[both.daily_days.eq(pd.to_datetime(both[["year", "month"]].assign(day=1)).dt.days_in_month)]
    ratio = np.log(both.daily_energy_met_mu / both.energy_met_mu)
    last = places.dropna(subset=["energy_met_mu"]).eval("year * 100 + month").max()
    print(f"{len(month)} unit-months, {places.state.nunique()} states and groups, CEA months to {last}, "
          f"daily to {daily.date.max().date()}")
    print(f"daily sum against CEA month: {len(both)} pairs, median absolute log gap {ratio.abs().median():.4f}, "
          f"share beyond 5 percent {(ratio.abs() > 0.05).mean():.3f}")


if __name__ == "__main__":
    main()
