"""Build state-by-quarter labour-force rates (age 15+, current weekly status) from the PLFS API snapshots.

Values are kept as the API served them. `suspect` marks cells that should not be used as they stand:
April-September 2025, where the API's sex and sector cells are visibly scrambled (all-India urban
participation drops from 50 to 33 per cent and returns), and any cell where the unemployment rate
departs from 100 * (1 - WPR / LFPR) by more than rounding allows.
"""

import json

import pandas as pd

from predictors import state_key
from prepare_pulse import DATA
from prepare_sources import save

FOLDER = "mospi_plfs"
QUARTERS = {"Jan-Mar": 1, "Apr-Jun": 2, "Jul-Sep": 3, "Oct-Dec": 4}
SECTORS = {"urban": "urban", "rural": "rural", "rural + urban": "combined"}
MEASURES = {"lfpr": "lfpr_pct", "wpr": "wpr_pct", "ur": "unemployment_rate_pct"}
KEYS = ["state", "year", "quarter", "sector", "sex"]


def measure(name, column):
    lines = (DATA / FOLDER / "raw" / f"plfs_quarterly_{name}.jsonl").read_text().splitlines()
    raw = pd.DataFrame([record for line in lines for record in json.loads(line)["data"]])
    assert raw.unit.eq("%").all() and raw.AgeGroup.eq("15 years and above").all() and raw.frequency.eq("Quarterly").all()
    raw = raw.assign(state=raw.state.map(state_key), year=raw.year.astype(int), quarter=raw.quarter.map(QUARTERS),
                     sector=raw.sector.map(SECTORS), sex=raw.gender)
    return raw.set_index(KEYS).value.astype(float).rename(column)


def main():
    wide = pd.concat([measure(name, column) for name, column in MEASURES.items()], axis=1).reset_index()
    rates = wide[list(MEASURES.values())]
    assert (rates.isna() | ((rates >= 0) & (rates <= 100))).all().all() and wide[KEYS].notna().all().all()
    implied = 100 * (1 - wide.wpr_pct / wide.lfpr_pct)
    rounding = 5 * (1 + wide.wpr_pct / wide.lfpr_pct) / wide.lfpr_pct + 0.06
    scrambled = wide.year.eq(2025) & wide.quarter.isin([2, 3])
    broken = (implied - wide.unemployment_rate_pct).abs() > rounding
    print(int((broken & ~scrambled).sum()), "cells outside April-September 2025 break the rate identity")
    assert (broken & ~scrambled).sum() <= 15
    wide["suspect"] = scrambled | broken
    national = wide.state.eq("all india")
    save(FOLDER, "india_quarter.csv", wide[national].drop(columns="state"), KEYS[1:])
    states = wide[~national]
    pulse = pd.read_csv(DATA / "phonepe_pulse" / "state_quarter.csv.gz", usecols=["state"]).state.unique()
    assert set(states.state) <= set(pulse) and states.state.nunique() == 22
    save(FOLDER, "state_quarter.csv", states, KEYS)


if __name__ == "__main__":
    main()
