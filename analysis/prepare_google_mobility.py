"""Build state and district mobility tables from Google's COVID-19 Community Mobility Reports.

Each daily value is the percent change in visits (or, for `residential`, time spent at home)
from the median for the same weekday in 3 January to 6 February 2020. Google leaves a day
blank when too few people were counted, so every mean is published with its number of days.
"""

import zipfile

import pandas as pd

from predictors import match_districts, state_key
from prepare_pulse import DATA

FOLDER = DATA / "google_mobility"
SERIES = ["retail_and_recreation", "grocery_and_pharmacy", "parks", "transit_stations", "workplaces", "residential"]
FIRST, LAST = pd.Timestamp("2020-02-15"), pd.Timestamp("2022-10-15")
SINGLE_DISTRICT = ["Chandigarh"]  # published at state level only; the territory is one district
MOVED = {("Kerala", "Mahe"): "puducherry"}  # Google files this Puducherry district under Kerala
ALIASES = {  # (Pulse state, Google district): Pulse district, for renamed or re-spelled districts
    ("andhra pradesh", "YSR District"): "ysr kadapa",
    ("assam", "Karimganj"): "sribhumi",
    ("bihar", "Purnia"): "purnea",
    ("chhattisgarh", "Baloda Bazar"): "balodabazar bhatapara",
    ("chhattisgarh", "Balrampur"): "balrampur ramanujganj",
    ("chhattisgarh", "Kanker"): "north bastar kanker",
    ("chhattisgarh", "Kawardha"): "kabirdham",
    ("chhattisgarh", "Koriya"): "korea",
    ("delhi", "Central Delhi"): "central",
    ("delhi", "East Delhi"): "east",
    ("delhi", "North Delhi"): "north",
    ("delhi", "North East Delhi"): "north east",
    ("delhi", "North West Delhi"): "north west",
    ("delhi", "South Delhi"): "south",
    ("delhi", "South East Delhi"): "south east",
    ("delhi", "South West Delhi"): "south west",
    ("delhi", "West Delhi"): "west",
    ("gujarat", "Kutch"): "kachchh",
    ("gujarat", "Mehsana"): "mahesana",
    ("haryana", "Gurgaon"): "gurugram",
    ("haryana", "Mewat"): "nuh",
    ("karnataka", "Bangalore Rural"): "bengaluru rural",
    ("karnataka", "Bangalore Urban"): "bengaluru urban",
    ("karnataka", "Bellary"): "ballari",
    ("karnataka", "Bijapur"): "vijayapura",
    ("karnataka", "Gulbarga"): "kalaburagi",
    ("karnataka", "Ramanagara"): "bengaluru south",
    ("karnataka", "Shimoga"): "shivamogga",
    ("madhya pradesh", "Agar"): "agar malwa",
    ("madhya pradesh", "Hoshangabad"): "narmadapuram",
    ("maharashtra", "Ahmednagar"): "ahilyanagar",
    ("maharashtra", "Aurangabad district"): "chhatrapati sambhaji nagar",
    ("maharashtra", "Osmanabad"): "dharashiv",
    ("mizoram", "Saiha"): "siaha",
    ("puducherry", "Pondicherry"): "puducherry",
    ("punjab", "Sahibzada Ajit Singh Nagar"): "sas nagar",
    ("rajasthan", "Dhaulpur"): "dholpur",
    ("sikkim", "East Sikkim"): "gangtok",
    ("sikkim", "North Sikkim"): "mangan",
    ("sikkim", "South Sikkim"): "namchi",
    ("sikkim", "West Sikkim"): "gyalshing",
    ("uttar pradesh", "Badaun"): "budaun",
    ("uttar pradesh", "Kanshi Ram Nagar"): "kasganj",
    ("uttar pradesh", "Sant Ravidas Nagar"): "bhadohi",
    ("west bengal", "West Medinipur"): "paschim medinipur",
}
NOTES = {
    ("Kerala", "Mahe"): "Google lists Mahe under Kerala; it is a district of Puducherry",
    ("Chandigarh", "Chandigarh"): "single-district territory; Google's state-level series",
    ("West Bengal", "Bardhaman"): "undivided district; Pulse reports Purba and Paschim Bardhaman separately",
}


def load():
    with zipfile.ZipFile(FOLDER / "raw" / "IN_Region_Mobility_Report_2020_2022.zip") as archive:
        frame = pd.concat([pd.read_csv(archive.open(name)) for name in sorted(archive.namelist())], ignore_index=True)
    frame = frame.rename(columns={s + "_percent_change_from_baseline": s + "_pct" for s in SERIES})
    frame["date"] = pd.to_datetime(frame.date)
    assert frame.country_region_code.eq("IN").all() and frame.metro_area.isna().all()
    assert frame.date.min() == FIRST and frame.date.max() == LAST
    assert not frame.duplicated(["sub_region_1", "sub_region_2", "date"]).any()
    india = frame[frame.sub_region_1.isna()]
    assert len(india) == (LAST - FIRST).days + 1 and india[[s + "_pct" for s in SERIES]].notna().all().all()
    return frame[frame.sub_region_1.notna()].rename(columns={"sub_region_1": "source_state", "sub_region_2": "source_district"})


def window(table, freq):
    """Days of each calendar month or quarter that fall inside Google's reporting window."""
    period = pd.PeriodIndex.from_fields(year=table.year, **{freq: table[freq]}, freq=freq[0].upper())
    start = period.start_time.where(period.start_time > FIRST, FIRST)
    end = period.end_time.normalize().where(period.end_time < LAST, LAST)
    covered = (end - start).days + 1
    return covered.to_numpy(), covered.to_numpy() < period.end_time.day_of_year - period.start_time.day_of_year + 1


def aggregate(daily, keys, freq):
    """Mean of each daily series and its number of published days, by month or quarter."""
    stamp = {"year": daily.date.dt.year, freq: getattr(daily.date.dt, freq)}
    groups = daily.assign(**stamp).groupby(keys + ["year", freq], dropna=False)
    out = groups[[s + "_pct" for s in SERIES]].mean().round(3)
    days = groups[[s + "_pct" for s in SERIES]].count().rename(columns=lambda c: c.replace("_pct", "_days"))
    out = out.join(days).reset_index()
    out.insert(len(keys) + 2, "days_in_window", window(out, freq)[0])
    out.insert(len(keys) + 3, "partial_period", window(out, freq)[1])
    assert not out.duplicated(keys + ["year", freq]).any()
    assert (out[[s + "_days" for s in SERIES]].max(axis=1) <= out.days_in_window).all()
    return out


def main():
    daily = load()
    values = [s + "_pct" for s in SERIES]

    # States: the two former territories that Pulse reports as one are averaged day by day.
    states = daily[daily.source_district.isna()].assign(state=lambda f: f.source_state.map(state_key))
    assert states.source_state.nunique() == 36 and states.state.nunique() == 35
    merged = states.groupby(["state", "date"], as_index=False)[values].mean()
    names = states.groupby("state").source_state.agg(lambda s: "; ".join(sorted(set(s)))).rename("source_state")
    merged = merged.join(names, on="state")
    for freq in ("month", "quarter"):
        table = aggregate(merged, ["state", "source_state"], freq)
        assert not table.duplicated(["state", "year", freq]).any()
        table.to_csv(FOLDER / f"state_{freq}.csv", index=False)

    # Districts: Google's own names, matched to Pulse labels within the Pulse state.
    single = daily[daily.source_district.isna() & daily.source_state.isin(SINGLE_DISTRICT)]
    districts = pd.concat([daily[daily.source_district.notna()], single.assign(source_district=single.source_state)])
    moved = pd.Series(zip(districts.source_state, districts.source_district), index=districts.index).map(MOVED)
    districts["state"] = moved.fillna(districts.source_state.map(state_key))
    names = districts[["state", "source_state", "source_district"]].drop_duplicates()
    assert not names.duplicated(["state", "source_district"]).any()
    crosswalk = match_districts(names.rename(columns={"source_district": "district"}), ALIASES)
    crosswalk = crosswalk.merge(names, on=["state", "source_district"], validate="one_to_one")
    crosswalk["note"] = [NOTES.get(key, "") for key in zip(crosswalk.source_state, crosswalk.source_district)]
    matched = crosswalk.dropna(subset=["pulse_district"])
    assert not matched.duplicated(["state", "pulse_district"]).any()
    assert crosswalk[crosswalk.method.eq("unmatched")].source_district.tolist() == ["Bardhaman"]
    crosswalk.to_csv(FOLDER / "district_crosswalk.csv", index=False)

    label = crosswalk.set_index(["state", "source_district"]).pulse_district.rename("district")
    districts = districts.join(label, on=["state", "source_district"])
    for freq in ("month", "quarter"):
        table = aggregate(districts, ["state", "district", "source_state", "source_district"], freq)
        assert not table.duplicated(["state", "source_district", "year", freq]).any()
        assert not table.dropna(subset=["district"]).duplicated(["state", "district", "year", freq]).any()
        table.to_csv(FOLDER / f"district_{freq}.csv", index=False)
    print(crosswalk.method.value_counts().to_string())


if __name__ == "__main__":
    main()
