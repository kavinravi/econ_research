"""Census 2011 population by religious community for the 640 districts, keyed by the census district code.

Source under `data/census2011_religion/raw/` (see `fetch_census2011_religion.py`): table C-1,
"Population by religious community", one workbook per state (districts, sub-districts, towns)
and the India workbook (India and state rows). Only the district rows for Total (rural plus
urban) persons are kept. `other_religions` is the census column "Other religions and
persuasions"; `not_stated` is "Religion not stated". Shares are percentages of the district total.
"""

import re

import pandas as pd
from prepare_pulse import DATA

FOLDER = DATA / "census2011_religion"
RAW = FOLDER / "raw"
RELIGIONS = {"Hindu": "hindu", "Muslim": "muslim", "Christian": "christian", "Sikh": "sikh", "Buddhist": "buddhist",
             "Jain": "jain", "Other religions and persuasions": "other_religions", "Religion not stated": "not_stated"}
COUNTS = ["population_total", *RELIGIONS.values()]


def workbook(code):
    """Persons rows of one C-1 workbook: state, district, tehsil and town codes, area name, Total/Rural/Urban, counts."""
    sheet = pd.read_excel(RAW / f"DDW{code:02d}C-01 MDDS.XLS", header=None, dtype=str)
    start = sheet.index[sheet[0].str.match(r"C01\d\d", na=False)][0]
    head = sheet.iloc[:start]
    community = head.iloc[2, 7:].ffill().str.replace(r"\s+", " ", regex=True).str.strip()
    persons = head.iloc[3, 7:].str.strip().eq("Persons")
    labels = [re.sub(r" ?\(incl.*", "", label) for label in community[persons]]  # "(incl.Unclassified Sect.)" in some books
    assert labels == ["Total", *RELIGIONS], labels
    body = sheet.iloc[start:]
    assert body[0].str.match(r"C01\d\d").all() and body[6].isin(["Total", "Rural", "Urban"]).all()
    out = body[[1, 2, 3, 4, 5, 6]].set_axis(["state", "district", "tehsil", "town", "area", "tru"], axis=1)
    out[["state", "district", "tehsil", "town"]] = out[["state", "district", "tehsil", "town"]].astype(int)
    out[COUNTS] = body[persons[persons].index].astype("int64").to_numpy()
    return out


def simple(name):
    return re.sub(r"[^a-z]", "", name.lower())


def main():
    india_book = workbook(0)
    india_book = india_book[india_book.tru.eq("Total")]
    india = india_book[india_book.state.eq(0)].iloc[0]
    printed_states = india_book[india_book.state.gt(0)].set_index("state")
    assert len(printed_states) == 35 and (printed_states[COUNTS].sum() == india[COUNTS]).all()

    books = [workbook(code) for code in range(1, 36)]
    for code, book in enumerate(books, 1):
        assert book.state.eq(code).all()
        state_row = book[book.district.eq(0) & book.tru.eq("Total")]
        assert len(state_row) == 1 and (state_row.iloc[0][COUNTS] == printed_states.loc[code, COUNTS]).all(), code
    every = pd.concat(books)
    whole = every[every.district.gt(0) & every.tehsil.eq(0) & every.town.eq(0)]  # district rows, not tehsil or town
    d = whole[whole.tru.eq("Total")]
    parts = whole[whole.tru.ne("Total")].groupby("district")[COUNTS].sum()
    assert (parts.reindex(d.district).to_numpy() == d[COUNTS].to_numpy()).all()  # rural + urban = total
    assert d.district.tolist() == list(range(1, 641))
    d = d.assign(area=d.area.str.replace("District - ", "", regex=False).str.strip()).set_index("district")  # Tripura has no prefix

    # the three checks the table must pass
    assert (d[list(RELIGIONS.values())].sum(axis=1) == d.population_total).all()  # religions sum to the total
    known = pd.read_csv(DATA / "census2011_districts" / "district.csv").set_index("census2011_code")
    assert known.index.tolist() == d.index.tolist() and (known.population_total == d.population_total).all()
    assert (d.groupby("state")[COUNTS].sum() == printed_states[COUNTS]).all().all()  # districts sum to each state
    assert (d[COUNTS].sum() == india[COUNTS]).all()  # and to India
    assert (known.census2011_state_code == d.state).all()
    renamed = [(a, b) for a, b in zip(d.area, known.census2011_district) if simple(a) != simple(b)]
    assert len(renamed) <= 5, renamed  # same districts under the same codes, a few spelling variants allowed

    out = known[["census2011_state", "census2011_district"]].join(d[COUNTS])
    for column in RELIGIONS.values():
        out[column + "_pct"] = (100 * out[column] / out.population_total).round(3)
    out.to_csv(FOLDER / "district.csv")
    print(len(out), "districts; India", int(india.population_total), "; name variants", renamed)
    print(out[[c + "_pct" for c in ["hindu", "muslim", "christian", "sikh"]]].describe().round(2).to_string())


if __name__ == "__main__":
    main()
