"""Build state monthly per-capita consumption expenditure (MPCE) from the HCES API snapshot."""

import json

import pandas as pd

from predictors import state_key
from prepare_pulse import DATA
from prepare_sources import save

FOLDER = "mospi_hces"
COLUMNS = {"Without Imputation": "mpce_inr", "With Imputation": "mpce_with_imputation_inr"}


def main():
    lines = (DATA / FOLDER / "raw" / "hces_mpce.jsonl").read_text().splitlines()
    raw = pd.DataFrame([record for line in lines for record in json.loads(line)["data"]])
    assert raw.unit.eq("₹").all() and raw.indicator.nunique() == 1 and len(raw) == 37 * 2 * 2 * 2
    raw["value"] = raw.value.astype(int)
    wide = raw.pivot(index=["state", "year", "sector"], columns="imputation_type", values="value")
    wide = wide.rename(columns=COLUMNS).reset_index().rename(columns={"year": "survey_year"})
    wide["sector"] = wide.sector.str.lower()
    # Imputation adds the value of items received free through social welfare programmes.
    assert (wide.mpce_with_imputation_inr >= wide.mpce_inr).all() and wide.mpce_inr.gt(0).all()
    keep = ["survey_year", "sector", "mpce_inr", "mpce_with_imputation_inr"]
    national = wide.state.eq("All India")
    save(FOLDER, "india.csv", wide.loc[national, keep], ["survey_year", "sector"])
    states = wide[~national].assign(state=lambda d: d.state.map(state_key))
    pulse = pd.read_csv(DATA / "phonepe_pulse" / "state_quarter.csv.gz", usecols=["state"]).state.unique()
    assert set(states.state) == set(pulse) and len(states) == 36 * 2 * 2
    save(FOLDER, "state.csv", states[["state"] + keep], ["state", "survey_year", "sector"])


if __name__ == "__main__":
    main()
