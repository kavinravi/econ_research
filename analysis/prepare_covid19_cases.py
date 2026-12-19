"""Build monthly COVID-19 confirmed cases and deaths from the covid19india.org archive.

The volunteer tracker published cumulative counts by day, for states from 30 January 2020
and for districts from 26 April 2020, and stopped on 31 October 2021. Monthly new counts
are differences between month-end cumulative counts.
"""

import pandas as pd

from predictors import match_districts, state_key
from prepare_pulse import DATA

FOLDER = DATA / "covid19_cases"
COUNTS = {"Confirmed": "confirmed", "Deceased": "deceased"}
ALIASES = {  # (state, tracker district): Pulse district
    ("andhra pradesh", "Anantapur"): "ananthapuramu",
    ("andhra pradesh", "S.P.S. Nellore"): "sri potti sriramulu nellore",
    ("arunachal pradesh", "Capital Complex"): "itanagar capital complex",
    ("arunachal pradesh", "Upper Dibang Valley"): "dibang valley",
    ("bihar", "East Champaran"): "purbi champaran",
    ("bihar", "West Champaran"): "pashchim champaran",
    ("bihar", "Purnia"): "purnea",
    ("chhattisgarh", "Baloda Bazar"): "balodabazar bhatapara",
    ("chhattisgarh", "Balrampur"): "balrampur ramanujganj",
    ("chhattisgarh", "Dakshin Bastar Dantewada"): "dantewada",
    ("chhattisgarh", "Koriya"): "korea",
    ("chhattisgarh", "Uttar Bastar Kanker"): "north bastar kanker",
    ("gujarat", "Kutch"): "kachchh",
    ("gujarat", "Mehsana"): "mahesana",
    ("jammu and kashmir", "Punch"): "poonch",
    ("karnataka", "Ramanagara"): "bengaluru south",
    ("ladakh", "Leh"): "leh ladakh",
    ("madhya pradesh", "Hoshangabad"): "narmadapuram",
    ("maharashtra", "Ahmednagar"): "ahilyanagar",
    ("maharashtra", "Aurangabad"): "chhatrapati sambhaji nagar",
    ("maharashtra", "Osmanabad"): "dharashiv",
    ("mizoram", "Saiha"): "siaha",
}


def monthly(daily, keys, first_month_is_new):
    """Month-end cumulative counts and their month-to-month changes."""
    daily = daily.sort_values("Date").assign(year=daily.Date.dt.year, month=daily.Date.dt.month)
    out = daily.groupby(keys + ["year", "month"], as_index=False).last()
    out = out.rename(columns={"Date": "last_date"} | {c: v + "_cumulative" for c, v in COUNTS.items()})
    for name in COUNTS.values():
        change = out.groupby(keys)[name + "_cumulative"].diff()
        out["new_" + name] = change.fillna(out[name + "_cumulative"]) if first_month_is_new else change
        out["new_" + name] = out["new_" + name].astype("Int64")
    columns = ["last_date"] + [c + "_cumulative" for c in COUNTS.values()] + ["new_" + c for c in COUNTS.values()]
    return out[keys + ["year", "month"] + columns]


def main():
    raw = FOLDER / "raw"
    districts = pd.read_csv(raw / "districts.csv", parse_dates=["Date"])
    states = pd.read_csv(raw / "states.csv", parse_dates=["Date"])
    assert not districts.duplicated(["Date", "State", "District"]).any()
    assert not states.duplicated(["Date", "State"]).any()

    # District rows add up to the state file, and the states to the national row, on the last day.
    end = states.Date.max()
    assert end == districts.Date.max() == pd.Timestamp("2021-10-31")
    final = states[states.Date.eq(end)].set_index("State")[list(COUNTS)]
    by_state = districts[districts.Date.eq(end)].groupby("State")[list(COUNTS)].sum()
    assert by_state.equals(final.loc[by_state.index])
    assert (final.drop(index="India").sum() == final.loc["India"]).all()

    states = states[~states.State.isin(["India", "State Unassigned"])]
    states = states.assign(state=states.State.map(state_key))
    assert states.state.nunique() == 36
    state_month = monthly(states, ["state"], first_month_is_new=True)
    assert (state_month.groupby("state").new_confirmed.sum() == final.rename(index=state_key).Confirmed[state_month.state.unique()]).all()
    state_month.to_csv(FOLDER / "state_month.csv", index=False)

    districts = districts.assign(state=districts.State.map(state_key)).rename(columns={"District": "source_district"})
    names = districts[["state", "source_district"]].drop_duplicates()
    crosswalk = match_districts(names.rename(columns={"source_district": "district"}), ALIASES)
    assert not crosswalk.dropna(subset=["pulse_district"]).duplicated(["state", "pulse_district"]).any()
    crosswalk.to_csv(FOLDER / "district_crosswalk.csv", index=False)
    label = crosswalk.set_index(["state", "source_district"]).pulse_district.rename("district")
    district_month = monthly(districts, ["state", "source_district"], first_month_is_new=False)
    district_month.insert(1, "district", district_month.join(label, on=["state", "source_district"]).district)
    assert not district_month.dropna(subset=["district"]).duplicated(["state", "district", "year", "month"]).any()
    # Named districts are observed on the last day of nearly every month; `last_date` shows the exceptions.
    assert district_month.dropna(subset=["district"]).last_date.dt.is_month_end.mean() > 0.999
    district_month.to_csv(FOLDER / "district_month.csv", index=False)
    print(crosswalk.method.value_counts().to_string())


if __name__ == "__main__":
    main()
