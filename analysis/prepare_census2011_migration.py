"""Census 2011 migration measures for the 640 districts, keyed by the census district code.

Sources under `data/census2011_migration/raw/` (see `fetch_census2011_migration.py`):
  D-2, one workbook per state: migrants by place of last residence, sex and duration of residence;
  D-3, one workbook per state: the same by reason for migration;
  C-14, one workbook per state: population in five-year age groups by residence and sex;
  Economic Survey 2016-17, chapter 12, Appendix I: districts with extreme net migration scores.
Population and children aged 0-6 come from the Primary Census Abstract already in
`data/census2011_districts/raw/`.

Not every state workbook is held (the README lists the gaps). The script uses the workbooks named in
`sources_rows.csv`; a district whose state lacks a table keeps empty cells for that table, and the
columns `has_d2`, `has_d3` and `has_c14` say which tables it has.

A migrant is a person whose place of last residence differs from the place of enumeration. Every
count here is for the district where the person was enumerated in 2011 (rural and urban together),
so these tables measure hosting. The census does not tabulate migrants by district of origin.

Writes `district.csv`, `district_origin_state.csv`, `district_age.csv`, `state_matrix.csv` and
`district_crosswalk.csv`.
"""

import re
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
FOLDER = DATA / "census2011_migration"
RAW = FOLDER / "raw"
D2_FILE, D3_FILE, C14_FILE = "DS-{:02d}00-D02-MDDS.XLSX", "DS-{:02d}00-D03-MDDS.XLSX", "DDW-{:02d}00C-14.xls"
# States in code order 01-35, spelled as the tables spell the state of last residence.
STATES = ["Jammu & Kashmir", "Himachal Pradesh", "Punjab", "Chandigarh", "Uttarakhand", "Haryana", "NCT of Delhi",
          "Rajasthan", "Uttar Pradesh", "Bihar", "Sikkim", "Arunachal Pradesh", "Nagaland", "Manipur", "Mizoram",
          "Tripura", "Meghalaya", "Assam", "West Bengal", "Jharkhand", "Odisha", "Chhattisgarh", "Madhya Pradesh",
          "Gujarat", "Daman & Diu", "Dadra & Nagar Haveli", "Maharashtra", "Andhra Pradesh", "Karnataka", "Goa",
          "Lakshadweep", "Kerala", "Tamil Nadu", "Puducherry", "Andaman & Nicobar Islands"]
ORIGINS = {"Total": "any", "Elsewhere in the district of enumeration": "same_district",
           "In other districts of the state of enumeration": "other_district",
           "States in India beyond the state of enumeration": "other_state", "Last residence outside India": "abroad"}
ORIGINS |= {name: f"{code:02d}" for code, name in enumerate(STATES, 1)}  # a state of last residence, by its code
BANDS = ["all", "lt1y", "1_4y", "5_9y", "0_9y", "10y_plus"]  # years lived in the place of enumeration
D2_BANDS = ["all", "lt1y", "1_4y", "5_9y", "10_19y", "20y_plus", "not_stated"]
D2 = ["table", "state", "district", "area", "last", "last_part", "part"] + [f"{s}_{b}" for b in D2_BANDS for s in "pmf"]
D3_BANDS = {"All durations of residence": "all", "Duration of residence less than 1 year": "lt1y",
            "Duration of residence 1-4 years": "1_4y", "Duration of residence 5-9 years": "5_9y",
            "Duration of residence 10 years and above": "10y_plus"}
REASONS = ["mig", "work", "business", "education", "marriage", "after_birth", "with_household", "other"]
D3 = ["table", "state", "district", "area", "part", "duration", "last", "last_part"] + [f"{r}_{s}" for r in REASONS for s in "pmf"]
KEPT = [f"{r}_{s}" for r in ["mig", "work", "business"] for s in "pm"]
AGES = ["All ages", "0-4", "5-9", "10-14", "15-19", "20-24", "25-29", "30-34", "35-39", "40-44", "45-49", "50-54",
        "55-59", "60-64", "65-69", "70-74", "75-79", "80+", "Age not stated"]
PARTS = [f"{s}_{part}" for part in ["total", "rural", "urban"] for s in "mf"]
C14 = ["table", "state", "district", "area", "age"] + [f"{s}_{part}" for part in ["total", "rural", "urban"] for s in "pmf"]

# Economic Survey 2016-17, chapter 12, Appendix I, Table 1: districts whose cohort-based migration metric for
# 2001-11 is above 15 per cent (net in-migration) or below minus 15 per cent (net out-migration), by 2011 state
# code, spelled as printed. Delhi stands for its nine districts.
SURVEY_IN = {4: ["Chandigarh"], 6: ["Gurgaon"], 7: ["Delhi"], 9: ["Gautam Buddha Nagar"], 18: ["Sonitpur"],
             23: ["Indore", "Bhopal"], 24: ["Surat", "Valsad"], 25: ["Daman"], 26: ["Dadra and Nagar Haveli"],
             27: ["Thane", "Mumbai Suburban", "Pune"], 28: ["Rangareddy"], 29: ["Bangalore"],
             33: ["Thiruvallur", "Chennai", "Kancheepuram", "Erode", "Coimbatore"], 34: ["Yanam", "Puducherry"]}
SURVEY_OUT = {2: ["Hamirpur"],
              5: ["Uttarkashi", "Chamoli", "Rudra Prayag", "Tehri Garhwal", "Pauri Garhwal", "Pithoragarh", "Bageshwar",
                  "Almora", "Champawat"],
              8: ["Churu", "Jhunjhunun", "Pali"],
              9: ["Muzaffarnagar", "Bijnor", "Moradabad", "Rampur", "Jyotiba Phule Nagar", "Meerut", "Baghpat",
                  "Bulandshahr", "Hathras", "Etah", "Mainpuri", "Budaun", "Bareilly", "Shahjahanpur", "Unnao",
                  "Rae Bareli", "Farrukhabad", "Kannauj", "Auraiya", "Kanpur Dehat", "Hamirpur", "Fatehpur",
                  "Pratapgarh", "Kaushambi", "Faizabad", "Ambedkar Nagar", "Sultanpur", "Shravasti", "Basti",
                  "Sant Kabir Nagar", "Gorakhpur", "Kushinagar", "Deoria", "Azamgarh", "Mau", "Ballia", "Jaunpur",
                  "Ghazipur", "Sant Ravi Das Nagar"],
              10: ["Darbhanga", "Gopalganj", "Siwan", "Saran", "Sheikhpura", "Bhojpur", "Buxar", "Jehanabad"],
              18: ["Nalbari", "Darrang"], 20: ["Dhanbad", "Lohardaga", "Gumla"], 21: ["Bolangir", "Ganjam"],
              23: ["Jhabua", "Betul"], 24: ["Amreli"], 27: ["Ratnagiri", "Sindhudurg"], 29: ["Bidar"]}
SURVEY_NAMES = {"Pauri Garhwal": "Garhwal", "Hathras": "Mahamaya Nagar", "Shravasti": "Shrawasti", "Bolangir": "Balangir",
                "Sant Ravi Das Nagar": "Sant Ravidas Nagar (Bhadohi)"}  # printed name: name in the 2011 census


def key(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower().replace("&", "and"))


def held(pattern):
    """State codes (0 is the India workbook) whose workbook is on disk and in the download manifest."""
    listed = set(pd.read_csv(FOLDER / "sources_rows.csv").source_file.str.rsplit("/", n=1).str[-1])
    return [code for code in range(36) if pattern.format(code) in listed and (RAW / pattern.format(code)).exists()]


def read(name, table, columns):
    """Body rows of one census workbook, as text, with the columns named."""
    x = pd.read_excel(RAW / name, header=None, dtype=str)
    x = x[x[0].eq(table)]
    assert x.shape[1] == len(columns) and len(x), name
    x = x.set_axis(columns, axis=1)
    x[columns[1:3]] = x[columns[1:3]].astype(int)
    return x


def d2(code):
    """Migrants by where they last lived and how long ago they came: one row per area and origin."""
    x = read(D2_FILE.format(code), "D0302", D2)
    x = x[x.part.eq("Total") & x.last_part.eq("Total")]
    x = x.assign(origin=x["last"].str.strip().map(ORIGINS)).dropna(subset="origin").set_index(["state", "district", "origin"])
    assert not x.index.duplicated().any() and x.index.get_level_values("origin").nunique() == len(ORIGINS), code
    x = x[D2[7:]].astype("int64")
    for s in "pmf":
        assert (x[[f"{s}_{b}" for b in D2_BANDS[1:]]].sum(axis=1) == x[f"{s}_all"]).all(), code
    assert (x.p_all == x.m_all + x.f_all).all()
    out = pd.DataFrame(index=x.index)
    for s in "pm":
        for band in ["all", "lt1y", "1_4y", "5_9y"]:
            out[f"mig_{s}_{band}"] = x[f"{s}_{band}"]
        out[f"mig_{s}_0_9y"] = x[f"{s}_lt1y"] + x[f"{s}_1_4y"] + x[f"{s}_5_9y"]
        out[f"mig_{s}_10y_plus"] = x[f"{s}_10_19y"] + x[f"{s}_20y_plus"]
    return out


def d3(code):
    """The same rows by reason for migration: all reasons (`mig`), work or employment, and business."""
    x = read(D3_FILE.format(code), "D0603", D3)
    x = x[x.part.eq("Total") & x.last_part.eq("Total")]
    x = x.assign(origin=x["last"].str.strip().map(ORIGINS), band=x.duration.str.strip().map(D3_BANDS))
    assert x.band.notna().all(), code
    x = x.dropna(subset="origin").set_index(["state", "district", "origin", "band"])
    assert not x.index.duplicated().any(), code
    x = x[D3[8:]].astype("int64")
    for s in "pmf":
        assert (x[[f"{r}_{s}" for r in REASONS[1:]]].sum(axis=1) == x[f"mig_{s}"]).all(), code
    wide = x[KEPT].unstack("band")
    assert wide.notna().all().all(), code
    wide.columns = [f"{measure}_{band}" for measure, band in wide.columns]
    for stem in KEPT:
        wide[f"{stem}_0_9y"] = wide[f"{stem}_lt1y"] + wide[f"{stem}_1_4y"] + wide[f"{stem}_5_9y"]
    return wide[[f"{stem}_{band}" for stem in KEPT for band in BANDS]]


def c14(code):
    """Population by age group, residence and sex: one row per area and age group."""
    x = read(C14_FILE.format(code), "C4114", C14)
    x["age"] = x.age.str.strip()
    assert x.groupby(["state", "district"]).age.agg(list).map(lambda a: a == AGES).all(), code
    return x.set_index(["state", "district", "age"])[C14[5:]].astype("int64")


def same(a, b):
    """True when two frames hold the same numbers under the same labels."""
    return len(a) == len(b) and bool(a.reindex(b.index)[b.columns].eq(b).all().all())


def checked(frames, india, table):
    """Stack state workbooks whose districts add up to the state row, and whose state row is the one in the India workbook."""
    blocks = india.drop(0, level="state").xs(0, level="district")  # index: state, then origin or age group
    assert same(blocks.groupby(level=1).sum(), india.xs((0, 0))), table  # the 35 states add up to India
    for x in frames:  # index: state, district, and origin or age group; district 0 is the state row
        state = x.xs(0, level="district")
        assert same(x.drop(0, level="district").groupby(level=[0, 2]).sum(), state), (table, x.index[0])
        assert same(blocks.reindex(state.index), state), (table, x.index[0])
    return pd.concat(frames), blocks


def migrants():
    """D-2 and D-3 rows for the states held, and D-2 state rows for all 35 states from the India workbook."""
    two, states = checked([d2(code) for code in held(D2_FILE) if code], d2(0), "D-2")
    named = two[two.index.get_level_values("origin").str.isdigit()]  # the 35 origin states add up to "other states"
    assert same(named.groupby(["state", "district"]).sum(), two.xs("other_state", level="origin"))
    frames = [d3(code) for code in held(D3_FILE) if code]
    for x in frames:
        assert same(x.drop(0, level="district").groupby(level=[0, 2]).sum(), x.xs(0, level="district")), ("D-3", x.index[0])
    three = pd.concat(frames)
    twin = two.reindex(three.index)  # empty where a state has D-3 but not D-2
    both = twin.notna().all(axis=1)
    differ = {b: int((three.loc[both, [f"mig_{s}_{b}" for s in "pm"]] != twin.loc[both, [f"mig_{s}_{b}" for s in "pm"]]).any(axis=1).sum()) for b in BANDS}
    print("rows where D-3 all-reason counts differ from D-2, by duration band:", differ, "of", int(both.sum()))
    assert not any(differ.values())
    return two, states, three.drop(columns=[c for c in three if c.startswith("mig_")])


def ages():
    """Males and females by residence at all ages and in the working ages, and the full table by age group, from C-14."""
    c, _ = checked([c14(code) for code in held(C14_FILE) if code], c14(0), "C-14")
    c = c.drop(0, level="district")  # in the order of the workbooks, so age groups keep the order of the table
    total = c.xs("All ages", level="age")
    assert same(c.drop("All ages", level="age").groupby(["state", "district"]).sum(), total)
    pick = lambda groups: c[c.index.get_level_values("age").isin(groups)].groupby(["state", "district"]).sum()
    assert AGES[4:13][0] == "15-19" and AGES[4:13][-1] == "55-59" and AGES[5:9] == ["20-24", "25-29", "30-34", "35-39"]
    out = pd.DataFrame(index=total.index)
    for stem, frame in [("pop", total), ("age15_59", pick(AGES[4:13])), ("age20_39", pick(AGES[5:9]))]:
        for part in PARTS:
            out[f"{stem}_{part}"] = frame[part]
    by_age = c.droplevel("state").rename_axis(["census2011_code", "age_group"])[PARTS]
    by_age = by_age.reset_index().sort_values("census2011_code", kind="stable")
    return out.droplevel("state").rename_axis("census2011_code").sort_index(), by_age


def abstract():
    """Population and children aged 0-6 by sex and residence, from the Primary Census Abstract."""
    pca = pd.read_excel(DATA / "census2011_districts" / "raw" / "DDW_PCA0000_2011_Indiastatedist.xlsx")
    pca = pca[pca.Level.eq("DISTRICT")]
    index = pd.Index(range(1, 641), name="census2011_code")
    part = {name: pca[pca.TRU.eq(name)].set_index("District").reindex(index) for name in ["Total", "Rural", "Urban"]}
    out = pd.DataFrame({"pop_p_total": part["Total"].TOT_P}, index=index)
    for stem, column in [("pop", "TOT_{}"), ("age0_6", "{}_06")]:
        for name in part:
            for s in "mf":
                out[f"{stem}_{s}_{name.lower()}"] = part[name][column.format(s.upper())]
    assert out.notna().all().all() and (out.pop_p_total == out.pop_m_total + out.pop_f_total).all()
    return out


def survey(d):
    """Flags for the districts the Economic Survey lists as high net in- or out-migration."""
    import pymupdf
    text = " ".join(" ".join(page.get_text() for page in pymupdf.open(RAW / "economic_survey_2016-17_echap12.pdf")).split())
    names = {(state, key(name)): code for code, state, name in zip(d.index, d.census2011_state_code, d.census2011_district)}
    flags = pd.DataFrame(0, index=d.index, columns=["survey_high_in_migration", "survey_high_out_migration"])
    for column, listed in [("survey_high_in_migration", SURVEY_IN), ("survey_high_out_migration", SURVEY_OUT)]:
        for state, printed in listed.items():
            for name in printed:
                assert name in text, name
                if name == "Delhi":
                    flags.loc[d.census2011_state_code.eq(7), column] = 1
                    continue
                flags.loc[names[state, key(SURVEY_NAMES.get(name, name))], column] = 1
    assert not (flags.sum(axis=1) > 1).any()
    return flags


def main():
    keys = pd.read_csv(DATA / "census2011_districts" / "district.csv", index_col="census2011_code",
                       usecols=["census2011_code", "state", "census2011_state_code", "census2011_state", "census2011_district", "population_total"])
    assert keys.index.tolist() == list(range(1, 641))
    keys["census2011_district"] = keys.census2011_district.str.strip()
    d = keys.join(abstract())
    assert (d.pop_p_total == d.pop("population_total")).all()

    people, by_age = ages()
    assert same(d.loc[people.index, [f"pop_{part}" for part in PARTS]], people[[f"pop_{part}" for part in PARTS]])  # C-14 agrees with the abstract
    d = d.join(people.drop(columns=[f"pop_{part}" for part in PARTS]))
    by_age.to_csv(FOLDER / "district_age.csv", index=False)

    two, states, three = migrants()
    district = lambda x: x.drop(0, level="district").droplevel("state").rename_axis(["census2011_code", "origin"])
    two_d, three_d = district(two), district(three)
    for origin in ["any", "other_district", "other_state"]:
        d = d.join(two_d.xs(origin, level="origin").rename(columns=lambda c: c.replace("mig_", f"mig_{origin}_")))
    for origin in ["other_district", "other_state"]:
        d = d.join(three_d.xs(origin, level="origin").rename(columns=lambda c: re.sub(r"^(work|business)_", rf"\1_{origin}_", c)))
    for table, pattern in [("d2", D2_FILE), ("d3", D3_FILE), ("c14", C14_FILE)]:
        d[f"has_{table}"] = d.census2011_state_code.isin(held(pattern)).astype(int)
    for table, stems in [("d2", ("mig_",)), ("d3", ("work_", "business_")), ("c14", ("age15_59_", "age20_39_"))]:
        columns = [c for c in d if c.startswith(stems)]
        assert (d[columns].notna().all(axis=1) == d[f"has_{table}"].eq(1)).all(), table
    counts = [c for c in d if c.startswith(("pop_", "age", "mig_", "work_", "business_"))]
    d[counts] = d[counts].astype("Int64")

    # Area names in the migration tables must be the districts the codes stand for.
    area = pd.concat([read(D2_FILE.format(code), "D0302", D2).drop_duplicates("district") for code in held(D2_FILE) if code])
    area = area[area.district.ne(0)].set_index("district").area
    odd = {a: d.census2011_district[code] for code, a in area.items() if key(a) != key(d.census2011_district[code])}
    print("names that differ between D-2 and the abstract:", odd)
    assert len(odd) <= 12 and len(area) == d.has_d2.sum()

    d = d.join(survey(d))
    d.reset_index().to_csv(FOLDER / "district.csv", index=False)

    # Each district's migrants by the state they last lived in, and the same for whole states.
    short = [f"{stem}_{band}" for stem in KEPT for band in ["all", "0_9y"]]
    def by_state(x2, x3):
        x = x2.join(x3)[short]
        x = x[x.index.get_level_values("origin").map(lambda o: o.isdigit() or o == "abroad")].reset_index("origin")
        x["last_state_code"] = x.origin.map(lambda o: 0 if o == "abroad" else int(o))
        x["last_state"] = x.last_state_code.map(lambda o: "Outside India" if o == 0 else STATES[o - 1])
        x[short] = x[short].astype("Int64")
        return x.drop(columns="origin").set_index(["last_state_code", "last_state"], append=True)[short].sort_index()
    origin = by_state(two_d, three_d).reset_index()
    origin.insert(1, "census2011_state_code", origin.census2011_code.map(d.census2011_state_code))
    origin = origin[origin.census2011_state_code.ne(origin.last_state_code)]
    origin.to_csv(FOLDER / "district_origin_state.csv", index=False)
    matrix = by_state(states, three.xs(0, level="district")).reset_index()  # all 35 states of enumeration, from the India workbook
    matrix = matrix[matrix.state.ne(matrix.last_state_code)].rename(columns={"state": "state_code"})
    matrix.insert(1, "state", matrix.state_code.map(lambda o: STATES[o - 1]))
    assert len(matrix) == 35 * 35 and matrix.mig_p_all.notna().all()  # 34 other states and abroad, for each state
    matrix.to_csv(FOLDER / "state_matrix.csv", index=False)

    # The Pulse links are the ones made for the other Census 2011 tables.
    links = pd.read_csv(DATA / "census2011_districts" / "district_crosswalk.csv")
    assert links.census2011_code.dropna().isin(d.index).all() and not links.duplicated(["state", "pulse_district"]).any()
    links.to_csv(FOLDER / "district_crosswalk.csv", index=False)

    for table, pattern in [("D-2", D2_FILE), ("D-3", D3_FILE), ("C-14", C14_FILE)]:
        have = held(pattern)
        print(table, "held for", len([c for c in have if c]), "states,", int(d.census2011_state_code.isin(have).sum()), "districts; not held:",
              ", ".join((["India"] if 0 not in have else []) + [STATES[c - 1] for c in range(1, 36) if c not in have]))
    print(len(d), "districts,", d.shape[1] + 1, "columns;", links.census2011_code.dropna().nunique(), "districts linked to",
          links.pulse_district.nunique(), "Pulse labels in", len(links), "rows")
    print("migrants", d.mig_any_p_all.sum(), "from other states", d.mig_other_state_p_all.sum(), "for work, where tabulated",
          d.work_other_state_p_all.sum(), "; survey flags", d.survey_high_in_migration.sum(), d.survey_high_out_migration.sum())


if __name__ == "__main__":
    main()
