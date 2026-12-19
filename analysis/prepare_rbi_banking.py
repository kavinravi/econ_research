"""Build district and state tables of bank offices, deposits and credit from RBI's quarterly statements.

Source: Statements 4A (district) and 3A (state) of "Quarterly Statistics on Deposits and Credit of
Scheduled Commercial Banks", as saved by `fetch_rbi_banking.py`. The rows behind each statement give
offices, deposits and credit in rupees by bank group and population group. RBI's displayed tables add
regional rural banks until December 2022 and leave them out from March 2023, so the main columns here
exclude them throughout and the `rrb_` columns carry them while they are published.
"""

import re

import pandas as pd

from predictors import match_districts, pulse_districts, state_key
from prepare_pulse import DATA
from prepare_sources import save

FOLDER = DATA / "rbi_banking"
PERIODS = ["2004_2017", "2017_2022", "2023_2026"]
FIRST = "2016-17:Q4"  # quarter ending March 2017
LAYOUT = {
    "district": ["bank_group", "region", "source_state", "source_district", "group"],
    "state": ["bank_group", "group", "region", "state_code", "source_state"],
}
MEASURES = {"Measure 1": "offices", "Measure 2": "deposits_inr_crore", "Measure 3": "credit_inr_crore"}
VALUES = list(MEASURES.values())
GROUPS = {"RURAL": "rural", "SEMI URBAN": "semi_urban", "URBAN": "urban", "METROPOLITAN": "metropolitan"}
RRB = "REGIONAL RURAL BANKS"
COUNTS = {"exact": 668, "fuzzy": 59, "alias": 54, "unmatched": 14}  # crosswalk methods, pinned after review
# RBI spellings and former names that fuzzy matching cannot place. Splits and mergers are left unmatched.
ALIASES = {
    ("andhra pradesh", "konaseema"): "dr br ambedkar konaseema", ("andhra pradesh", "y s r"): "ysr kadapa",
    ("andhra pradesh", "dr b r ambedkar konaseema"): "dr br ambedkar konaseema",
    ("maharashtra", "chhatrapati sambhajinagar"): "chhatrapati sambhaji nagar",
    ("assam", "karimganj"): "sribhumi", ("assam", "sibsagar"): "sivasagar", ("bihar", "purnia"): "purnea",
    ("chhattisgarh", "balodabazar"): "balodabazar bhatapara", ("chhattisgarh", "balrampur"): "balrampur ramanujganj",
    ("chhattisgarh", "dakshin bastar dantewada"): "dantewada", ("chhattisgarh", "koriya"): "korea",
    ("chhattisgarh", "uttar bastar kanker"): "north bastar kanker",
    **{("delhi", f"{name} delhi"): name for name in ["central", "east", "north", "north east", "north west", "south", "south east", "south west", "west"]},
    ("gujarat", "dohad"): "dahod", ("haryana", "mewat"): "nuh", ("jammu and kashmir", "badgam"): "budgam",
    ("jharkhand", "paschimi singhbhum"): "west singhbhum", ("jharkhand", "purbi singhbhum"): "east singhbhum",
    ("karnataka", "ramanagara"): "bengaluru south", ("karnataka", "udipi"): "udupi",
    ("madhya pradesh", "east nimar"): "khandwa", ("madhya pradesh", "west nimar"): "khargone",
    ("madhya pradesh", "narsimhapur"): "narsinghpur", ("maharashtra", "ahmadnagar"): "ahilyanagar",
    ("maharashtra", "aurangabad"): "chhatrapati sambhaji nagar", ("maharashtra", "osmanabad"): "dharashiv",
    ("maharashtra", "bid"): "beed", ("mizoram", "saiha"): "siaha", ("odisha", "baleshwar"): "balasore",
    ("odisha", "keonjhar"): "kendujhar", ("odisha", "khurda"): "khordha", ("odisha", "nawapara"): "nuapada",
    ("odisha", "sonepur"): "subarnapur", ("punjab", "muktsar"): "sri muktsar sahib",
    ("punjab", "sahibzada ajit singh nagar"): "sas nagar", ("sikkim", "east sikkim"): "gangtok",
    ("sikkim", "west sikkim"): "gyalshing", ("sikkim", "north sikkim"): "mangan", ("sikkim", "south sikkim"): "namchi",
    ("telangana", "warangal urban"): "hanumakonda", ("telangana", "warangal rural"): "warangal",
    ("uttar pradesh", "kheri"): "lakhimpur kheri", ("uttar pradesh", "sant ravidas nagar"): "bhadohi",
    ("uttarakhand", "garhwal"): "pauri garhwal", ("west bengal", "haora"): "howrah",
    ("west bengal", "hugli"): "hooghly", ("west bengal", "koch bihar"): "cooch behar",
}


def rows(kind):
    """Rows behind a statement from March 2017: one per quarter, place, bank group and population group."""
    frames = []
    for period in PERIODS:
        raw = pd.read_csv(FOLDER / "raw" / f"{kind}_{period}_rows.csv.gz", sep=";", dtype=str)
        raw = raw[raw["Fiscal Quarter"].ge(FIRST)]
        assert raw["Census Flag"].eq("2011").all() and raw["Dimension 5"].notna().all()
        frames.append(raw.rename(columns=dict(zip([f"Dimension {i}" for i in range(1, 6)], LAYOUT[kind])) | MEASURES))
    out = pd.concat(frames, ignore_index=True).rename(columns={"Fiscal Quarter": "fiscal_quarter"})
    start, part = out.fiscal_quarter.str[:4].astype(int), out.fiscal_quarter.str[-1].astype(int)
    out["year"], out["quarter"] = start + (part == 4), part % 4 + 1  # April-June is fiscal Q1
    out["offices"] = out.offices.astype(int)
    out[VALUES[1:]] = out[VALUES[1:]].astype(float) / 1e7  # rupees to crore
    out["group"] = out.group.map(GROUPS)
    assert out.group.notna().all() and out.fiscal_quarter.nunique() == 39 and not out.duplicated(LAYOUT[kind] + ["fiscal_quarter"]).any()
    assert set(out.loc[out.bank_group.eq(RRB), "fiscal_quarter"]) == set(out.fiscal_quarter[out.fiscal_quarter.lt("2022-23:Q4")])
    return out


def printed(kind, period):
    """The statement as RBI displays it: every place and printed total, all banks shown, in crore."""
    sheet = pd.read_excel(FOLDER / "raw" / f"{kind}_{period}_report.xlsx", sheet_name="As per Census 2011", header=None)
    head = next(i for i, row in sheet.iterrows() if any(re.fullmatch(r"\d{4}-\d{2}:Q\d", str(v)) for v in row))
    assert "₹ Crores" in " ".join(map(str, sheet.loc[:head].values.ravel()))
    quarters, columns = sheet.loc[head].dropna().iloc[3:], sheet.loc[head + 1].dropna()
    assert len(columns) == 3 * len(quarters) and columns.iloc[:3].str.split().str[0].tolist() == ["Number", "Deposit", "Credit"]
    body = sheet.loc[head + 2:]
    body = body[pd.to_numeric(body[columns.index[0]], errors="coerce").notna()]
    labels = body.loc[:, :columns.index[0] - 1].apply(lambda row: "|".join(row.dropna()), axis=1)
    parts = []
    for n, quarter in enumerate(quarters):
        block = body[columns.index[3 * n:3 * n + 3]].apply(pd.to_numeric, errors="coerce").set_axis(VALUES, axis=1)
        parts.append(block.assign(labels=labels, fiscal_quarter=quarter))
    return pd.concat(parts, ignore_index=True).dropna(subset=VALUES, how="all").query("fiscal_quarter >= @FIRST")


def check_printed(kind, data):
    """Sums of the rows must reproduce every place RBI displays and its all-India line."""
    place = ["source_state", "source_district"] if kind == "district" else ["source_state"]
    if kind == "district":  # the displayed table shows the whole of Delhi as one district, New Delhi
        data = data.assign(source_district=data.source_district.mask(data.source_state.eq("NCT OF DELHI"), "NEW DELHI"))
    by_place = data.groupby(["fiscal_quarter"] + place)[VALUES].sum()
    national = data.groupby("fiscal_quarter")[VALUES].sum()
    seen = lines = 0
    for period in PERIODS:
        table = printed(kind, period)
        names = table["labels"].str.split("|", expand=True)
        shown = table[names[2].notna() & (kind == "district" or names[0].eq("All Population Groups"))]
        index = pd.MultiIndex.from_arrays([shown.fiscal_quarter] + [names.loc[shown.index, i] for i in range(3 - len(place), 3)])
        gap = (shown.set_index(index)[VALUES] - by_place.reindex(index).to_numpy()).abs()
        total = table[table["labels"].eq("ALL-INDIA")].set_index("fiscal_quarter")[VALUES]
        assert len(shown) and gap.notna().all().all() and gap.max().max() < 0.001 and not (total - national.reindex(total.index)).abs().gt(0.01).any().any(), (kind, period)
        assert kind == "state" or shown.offices.min() == 3, "RBI displays no district with fewer than three offices"
        seen, lines = seen + len(shown), lines + len(total)
    # The district table omits places with one or two offices and rows still carried under a former name, and its
    # 2023-2026 edition prints no all-India line. The state table omits the two union territories merged in 2020
    # for the eleven quarters from June 2017 to December 2019, although its all-India line includes them.
    assert (seen, len(by_place), lines) == {"district": (27784, 28591, 24), "state": (1383, 1405, 39)}[kind], (kind, seen, len(by_place), lines)


def tidy(data, keys):
    """Offices, deposits and credit excluding regional rural banks, split by population group, plus the RRB columns."""
    rural_banks = data.bank_group.eq(RRB)
    total = data[~rural_banks].groupby(keys, dropna=False)[VALUES].sum()
    split = data[~rural_banks].pivot_table(index=keys, columns="group", values=VALUES, aggfunc="sum", dropna=False)
    split = split[[(v, g) for v in VALUES for g in GROUPS.values()]]
    split.columns = [f"{v.split('_')[0]}_{g}" + ("_inr_crore" if v.endswith("crore") else "") for v, g in split.columns]
    regional = data[rural_banks].groupby(keys, dropna=False)[VALUES].sum().add_prefix("rrb_")
    out = total.join(split).join(regional).reset_index()
    late = out.year.gt(2022)
    assert out.loc[late, regional.columns].isna().all().all() and out.offices.gt(0).all()
    for column in out.columns[out.columns.str.contains("offices")]:
        out[column] = out[column].astype("Int64")
    return out.round(6)


def main():
    district, state = rows("district"), rows("state")
    by_state = ["fiscal_quarter", "source_state"]
    gap = (district.groupby(by_state)[VALUES].sum() - state.groupby(by_state)[VALUES].sum()).abs()
    assert gap.notna().all().all() and gap.max().max() < 1e-4, "district rows must add up to the state statement"
    check_printed("district", district)
    check_printed("state", state)

    # Pulse geography: one merged union territory, and Leh and Kargil in Ladakh before RBI separates it in December 2019.
    district["state"] = district.source_state.map(state_key)
    district.loc[district.state.eq("jammu and kashmir") & district.source_district.isin(["KARGIL", "LEH LADAKH"]), "state"] = "ladakh"
    assert set(district.state) == set(pulse_districts().state)
    states = tidy(district, ["state", "year", "quarter"])
    assert len(states) == 36 * 39 and abs(states.deposits_inr_crore.sum() + states.rrb_deposits_inr_crore.sum() - state.deposits_inr_crore.sum()) < 1
    save("rbi_banking", "state_quarter.csv", states, ["state", "year", "quarter"])

    # Follow RBI's display rule: a district with one or two reporting offices in a quarter is not shown.
    size = district.groupby(["fiscal_quarter", "source_state", "source_district"]).offices.transform("sum")
    assert district[size.lt(3)].drop_duplicates(["fiscal_quarter", "source_state", "source_district"]).shape[0] == 569
    district = district[size.ge(3)]
    cross = match_districts(district.rename(columns={"source_district": "district"}), ALIASES)
    span = district.assign(t=district.year * 10 + district.quarter).groupby(["state", "source_district"]).t.agg(["min", "max", "nunique"])
    cross = cross.join(span.set_axis(["first_quarter", "last_quarter", "quarters"], axis=1), on=["state", "source_district"])
    for column in ["first_quarter", "last_quarter"]:
        cross[column] = cross[column].floordiv(10).astype(str) + "Q" + cross[column].mod(10).astype(str)
    assert cross.method.value_counts().to_dict() == COUNTS, cross.method.value_counts().to_dict()
    save("rbi_banking", "district_crosswalk.csv", cross, ["state", "source_district"])

    # One row per Pulse district and quarter. A former name that RBI still carries beside the current one is added to it.
    district = district.merge(cross[["state", "source_district", "pulse_district"]])
    district["district"] = district.pulse_district
    district["place"] = district.pulse_district.fillna(district.source_district)
    keys = ["state", "place", "year", "quarter"]
    label = district.groupby(keys).agg(district=("district", "first"), source_district=("source_district", lambda v: "; ".join(sorted(set(v)))))
    table = tidy(district, keys).join(label, on=keys)
    table = table[["state", "district", "source_district"] + [c for c in table if c not in {"state", "district", "source_district", "place"}]]
    assert not table.dropna(subset="district").duplicated(["state", "district", "year", "quarter"]).any()
    save("rbi_banking", "district_quarter.csv", table, ["state", "source_district", "year", "quarter"])

    panel = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz", usecols=["state", "district", "year", "quarter"])
    coverage = []
    for (year, quarter), group in table.groupby(["year", "quarter"]):
        target = panel[panel.year.eq(year) & panel.quarter.eq(quarter)]
        have = set(zip(group.state, group.district.fillna("")))
        missing = sorted(f"{s}: {d}" for s, d in zip(target.state, target.district) if (s, d) not in have)
        coverage.append({
            "year": year, "quarter": quarter, "rbi_places": len(group), "rbi_places_matched": int(group.district.notna().sum()),
            "pulse_districts": len(target) or None, "pulse_districts_without_rbi": len(missing) if len(target) else None,
            "pulse_districts_without_rbi_names": "; ".join(missing),
        })
    coverage = pd.DataFrame(coverage).astype({"pulse_districts": "Int64", "pulse_districts_without_rbi": "Int64"})
    save("rbi_banking", "coverage.csv", coverage, ["year", "quarter"])


if __name__ == "__main__":
    main()
