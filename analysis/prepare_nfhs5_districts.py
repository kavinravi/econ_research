"""District welfare and digital-inclusion indicators from the India Policy Insights workbook.

The workbook gives 122 indicators estimated from NFHS-4 (2015-16) and NFHS-5 (2019-21) unit
records for 720 districts on 2022 boundaries. `to_pulse` (shared with prepare_niti_mpi.py) keys
a district table to Pulse labels and gives districts created later their parent's values.
"""

import re
from pathlib import Path

import pandas as pd
import pymupdf

from predictors import district_key, match_districts, pulse_districts, state_key

DATA = Path(__file__).resolve().parents[1] / "data"
FOLDER = DATA / "nfhs5_districts"
BOOK = FOLDER / "raw" / "IPI_District_Data.xlsx"
# Workbook indicator ID -> column stem, and the factsheet wording of the same measure where one exists.
SUBSET = {
    105: ("women_own_mobile", None),
    102: ("women_internet", None),
    116: ("women_literate", "Women who are literate"),
    115: ("men_literate", None),
    113: ("women_10yr_school", "Women with 10 or more years of schooling"),
    112: ("men_10yr_school", None),
    111: ("female_ever_school", "Female population age 6 years and above who ever attended school"),
    110: ("women_working", None),
    95: ("electricity", "Population living in households with electricity"),
    100: ("improved_sanitation", "Population living in households that use an improved sanitation facility"),
    101: ("improved_water", "Population living in households with an improved drinking-water source"),
    96: ("clean_cooking_fuel", "Households using clean fuel for cooking"),
    10: ("health_insurance", "Households with any usual member covered under a health insurance"),
    1: ("bpl_card", None),
}
EVERYONE = 117  # population below 15: its headcount divided by its prevalence is the district population
SAMPLE = {  # official IIPS factsheets kept to show how far the modelled estimates sit from the print
    "BR_Patna.pdf": ("bihar", "Patna"),
    "UP_Agra.pdf": ("uttar pradesh", "Agra"),
    "RJ_Ajmer.pdf": ("rajasthan", "Ajmer"),
    "WB_Koch_Bihar.pdf": ("west bengal", "Koch Bihar"),
    "AR_Tawang.pdf": ("arunachal pradesh", "Tawang"),
    "HR_Charkhi_Dadri.pdf": ("haryana", "Charkhi Dadri"),
}
# Renamed or re-spelled districts: (state, source name) -> Pulse district key.
ALIASES = {
    ("andhra pradesh", "Y.S.R."): "ysr kadapa",
    ("assam", "Karimganj"): "sribhumi",
    ("bihar", "Buxer"): "buxar",
    ("bihar", "Kaimur (Bhabua)"): "kaimur",
    ("bihar", "Purnia"): "purnea",
    ("chhattisgarh", "Baloda Bazar"): "balodabazar bhatapara",
    ("chhattisgarh", "Balrampur"): "balrampur ramanujganj",
    ("chhattisgarh", "Koriya"): "korea",
    ("chhattisgarh", "Uttar Bastar Kanker"): "north bastar kanker",
    ("gujarat", "Dohad"): "dahod",
    ("gujarat", "The Dangs"): "dangs",
    ("haryana", "Gurgaon"): "gurugram",
    ("haryana", "Mewat"): "nuh",
    ("jammu and kashmir", "Badgam"): "budgam",
    ("jammu and kashmir", "Punch"): "poonch",
    ("jammu and kashmir", "Shupiyan"): "shopian",
    ("jharkhand", "Pashchimi Singhbhum"): "west singhbhum",
    ("jharkhand", "Purbi Singhbhum"): "east singhbhum",
    ("karnataka", "Bangalore"): "bengaluru urban",
    ("karnataka", "Bangalore Rural"): "bengaluru rural",
    ("karnataka", "Belgaum"): "belagavi",
    ("karnataka", "Bellary"): "ballari",
    ("karnataka", "Bijapur"): "vijayapura",
    ("karnataka", "Gulbarga"): "kalaburagi",
    ("karnataka", "Mysore"): "mysuru",
    ("karnataka", "Ramanagara"): "bengaluru south",
    ("karnataka", "Shimoga"): "shivamogga",
    ("ladakh", "Leh"): "leh ladakh",
    ("madhya pradesh", "Hoshangabad"): "narmadapuram",
    ("madhya pradesh", "Khandwa (East Nimar)"): "khandwa",
    ("madhya pradesh", "Khargone (West Nimar)"): "khargone",
    ("madhya pradesh", "Narsimhapur"): "narsinghpur",
    ("maharashtra", "Ahmadnagar"): "ahilyanagar",
    ("maharashtra", "Aurangabad"): "chhatrapati sambhaji nagar",
    ("maharashtra", "Bid"): "beed",
    ("maharashtra", "Osmanabad"): "dharashiv",
    ("maharashtra", "Raigarh"): "raigad",
    ("mizoram", "Saiha"): "siaha",
    ("odisha", "Baleshwar"): "balasore",
    ("odisha", "Baudh"): "boudh",
    ("odisha", "Debagarh"): "deogarh",
    ("punjab", "Firozpur"): "ferozepur",
    ("punjab", "Muktsar"): "sri muktsar sahib",
    ("punjab", "Sahibzada Ajit Singh Nagar"): "sas nagar",
    ("rajasthan", "Dhaulpur"): "dholpur",
    ("sikkim", "East District"): "gangtok",
    ("sikkim", "North District"): "mangan",
    ("sikkim", "South District"): "namchi",
    ("sikkim", "West District"): "gyalshing",
    ("telangana", "Warangal Rural"): "warangal",
    ("telangana", "Warangal Urban"): "hanumakonda",
    ("uttar pradesh", "Allahabad"): "prayagraj",
    ("uttar pradesh", "Faizabad"): "ayodhya",
    ("uttar pradesh", "Jyotiba Phule Nagar"): "amroha",
    ("uttar pradesh", "Kanshiram Nagar"): "kasganj",
    ("uttar pradesh", "Kheri"): "lakhimpur kheri",
    ("uttar pradesh", "Mahamaya Nagar"): "hathras",
    ("uttar pradesh", "Sant Ravidas Nagar"): "bhadohi",
    ("uttarakhand", "Garhwal"): "pauri garhwal",
    ("west bengal", "Haora"): "howrah",
    ("west bengal", "Hugli"): "hooghly",
    ("west bengal", "Koch Bihar"): "cooch behar",
}
# Pulse districts whose Census 2011 parent holds several source districts: (state, Pulse key) -> source name.
# Parentage as documented in data/boundaries/india_district_crosswalk.csv and the Wikipedia lists it cites.
PARENTS = {
    ("andhra pradesh", "markapuram"): "Prakasam",
    ("andhra pradesh", "polavaram"): "Alluri Sitharama Raju",
    ("chhattisgarh", "gaurela pendra marwahi"): "Bilaspur",
    ("meghalaya", "eastern west khasi hills"): "West Khasi Hills",
    ("telangana", "mulugu"): "Jayashankar Bhupalapally",
    ("telangana", "narayanpet"): "Mahbubnagar",
}


def to_pulse(source, folder, aliases, parents=None, clean=str):
    """Key `source` (state, district, values) to Pulse labels and write the crosswalk.

    Names are matched after `clean`; the tables keep them as published. A Pulse district
    absent from the source takes the values of the source district it was carved from: the
    one named in `parents`, else the only source district sharing its Census 2011 parent in
    the boundary crosswalk. Such rows have inherited_from_parent = 1.
    """
    walk = match_districts(source.assign(district=source.district.map(clean)), aliases)
    printed = {(state_key(s), clean(d)): d for s, d in zip(source.state, source.district)}
    assert len(printed) == len(source)
    walk["source_district"] = [printed[key] for key in zip(walk.state, walk.source_district)]
    walk.to_csv(folder / "district_crosswalk.csv", index=False)
    source = source.assign(state=source.state.map(state_key)).rename(columns={"district": "source_district"})
    own = source.merge(walk.dropna(subset=["pulse_district"]), on=["state", "source_district"])
    own = own.rename(columns={"pulse_district": "district"}).drop(columns=["method", "score"])
    assert not own.duplicated(["state", "district"]).any()
    census = pd.read_csv(DATA / "boundaries" / "india_district_crosswalk.csv")[["state", "district", "census2011_code"]]
    family = own[["state", "district", "source_district"]].merge(census, on=["state", "district"])
    pulse = pulse_districts().merge(census, on=["state", "district"], how="left")
    rows, orphans = [], []
    for item in pulse[~pulse.set_index(["state", "district"]).index.isin(own.set_index(["state", "district"]).index)].itertuples():
        kin = family[family.state.eq(item.state) & family.census2011_code.eq(item.census2011_code)].source_district
        named = (parents or {}).get((item.state, item.district_key))
        if named is None and len(kin) != 1:
            orphans.append((item.state, item.district, sorted(kin)))
            continue
        (parent,) = own.index[own.state.eq(item.state) & own.source_district.eq(named or kin.iloc[0])]
        rows.append({**own.loc[parent], "district": item.district, "inherited_from_parent": 1, "parent_district": own.district[parent]})
    print(f"{folder.name}: {len(own)} of {len(walk)} source districts matched, {len(rows)} Pulse districts inherit, {len(orphans)} left out")
    for orphan in orphans:
        print("  no single parent:", *orphan)
    out = pd.concat([own.assign(inherited_from_parent=0, parent_district=None), pd.DataFrame(rows)], ignore_index=True)
    lead = ["state", "district", "source_district", "inherited_from_parent", "parent_district"]
    return out[lead + [c for c in out.columns if c not in lead]].sort_values(["state", "district"], ignore_index=True)


def factsheet(path):
    """NFHS-5 column of one official district factsheet for the indicators named in SUBSET."""
    text = "\n".join(page.get_text() for page in pymupdf.open(path))
    found = {}
    for stem, wording in SUBSET.values():
        if wording:
            found[stem] = float(re.search(re.escape(wording) + r"[^\n]*\(%\)\s*\n\s*([\d.]+)\s*\n", text)[1])
    return found


def main():
    sheet = lambda name, skip: pd.read_excel(BOOK, sheet_name=name, header=None, skiprows=skip)
    labels = sheet("Label Dictionary", 2)
    place = labels[[0, 1, 3, 5]].dropna(subset=[0]).set_axis(["district_id", "district", "state", "aspirational"], axis=1)
    name = labels[[6, 7]].dropna(subset=[6]).set_axis(["indicator_id", "indicator"], axis=1)
    kind = dict(labels[[8, 9]].dropna(subset=[8]).values)
    spec = sheet("Indicator-Specific Data", 1).set_axis(
        ["indicator_id", "category", "direction", "change", "india_pct_2016", "india_pct_2021", "india_change", "india_headcount_2021"], axis=1
    )
    name = name.merge(spec[["indicator_id", "category", "direction"]], on="indicator_id")
    name = name.assign(indicator=name.indicator.str.strip(), category=name.category.map(kind), higher_is_better=name.direction.eq(1).astype(int))
    data = sheet("Indicator-District Data", 1)[[0, 1, 2, 3, 4, 7, 10, 11, 12]].set_axis(
        ["district_id", "indicator_id", "pct_2021", "pct_low_2021", "pct_high_2021", "headcount_2021", "pct_2016", "pct_low_2016", "pct_high_2016"], axis=1
    )
    assert len(name) == 122 and len(data) == 720 * 122 and not data.duplicated(["district_id", "indicator_id"]).any()
    assert data.district_id.isin(place.district_id).all()
    assert data.loc[data.indicator_id.isin(SUBSET), ["pct_2021", "pct_2016"]].stack().dropna().between(0, 100).all()
    place = place[place.district_id.isin(data.district_id)].assign(state=lambda p: p.state.map(state_key), district=lambda p: p.district.str.strip())
    assert place.state.nunique() == 36 and not place.duplicated(["state", "district"]).any()

    wide = place[["district_id", "state", "district"]].assign(aspirational_district=place.aspirational.eq("Yes").astype(int))
    for year in (2021, 2016):
        table = data.pivot(index="district_id", columns="indicator_id", values=f"pct_{year}")[list(SUBSET)]
        table.columns = [f"{stem}_pct_{year}" for stem, _ in SUBSET.values()]
        wide = wide.merge(table.dropna(axis=1, how="all"), left_on="district_id", right_index=True)
    people = data[data.indicator_id.eq(EVERYONE)].set_index("district_id")
    wide["ipi_population_2021"] = wide.district_id.map((people.headcount_2021 / people.pct_2021 * 100).round())
    assert abs(wide.ipi_population_2021.sum() / 1e6 - 1363) < 1, wide.ipi_population_2021.sum()

    out = to_pulse(wide, FOLDER, ALIASES, PARENTS)
    out.loc[out.inherited_from_parent.eq(1), "ipi_population_2021"] = None  # a count cannot be inherited
    out.rename(columns={"district_id": "ipi_district_id"}).to_csv(FOLDER / "district.csv", index=False)
    long = out.loc[out.inherited_from_parent.eq(0), ["district_id", "state", "district", "source_district"]].merge(data, on="district_id")
    long = long.merge(name[["indicator_id", "indicator", "category", "higher_is_better"]], on="indicator_id")
    front = ["state", "district", "source_district", "indicator_id", "indicator", "category", "higher_is_better"]
    long[front + list(data.columns[2:])].sort_values(front[:4]).to_csv(FOLDER / "district_long.csv.gz", index=False)

    check = []
    for file, (state, district) in SAMPLE.items():
        row = wide[wide.state.eq(state) & wide.district.eq(district)].iloc[0]
        for stem, value in factsheet(FOLDER / "raw" / file).items():
            check.append([state, district, file, stem, value, round(row[f"{stem}_pct_2021"], 1)])
    check = pd.DataFrame(check, columns=["state", "source_district", "factsheet_file", "indicator", "factsheet_pct_2021", "ipi_pct_2021"])
    check.to_csv(FOLDER / "factsheet_check.csv", index=False)
    gap = (check.ipi_pct_2021 - check.factsheet_pct_2021).abs()
    print(f"factsheet check: {len(check)} values, median gap {gap.median():.1f} points, largest {gap.max():.1f}")


if __name__ == "__main__":
    main()
