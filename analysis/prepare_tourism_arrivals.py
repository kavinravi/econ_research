"""Parse the downloaded tourist-arrival PDFs into tidy tables.

Reads data/tourism_arrivals/raw/ (fetched by fetch_tourism_arrivals.py) and writes
  data/tourism_arrivals/district_period.csv    state x place x year x month (month blank = yearly)
  data/tourism_arrivals/state_year.csv         state totals as printed by each state publication
  data/tourism_arrivals/district_crosswalk.csv source district name -> PhonePe Pulse label

Every table is checked against the totals printed in the same PDF; the script stops if a
column does not add up, so a silent mis-parse cannot reach the CSVs.

The PDFs are untrusted downloads, so run isolated:
  .venv/bin/python -I analysis/prepare_tourism_arrivals.py
"""
import pathlib
import re
import sys

import pandas as pd
import pymupdf

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # -I drops the script directory from sys.path
from predictors import match_districts  # noqa: E402

OUT = HERE.parent / "data" / "tourism_arrivals"
RAW = OUT / "raw"
MONTHS = 12
INT = re.compile(r"^\d[\d,]*$")
CHECKS = []


def tokens(path, page):
    """Non-empty text lines of one PDF page (1-based), in reading order."""
    with pymupdf.open(path) as doc:
        return [line.strip() for line in doc[page - 1].get_text().splitlines() if line.strip()]


def pages(path):
    with pymupdf.open(path) as doc:
        return len(doc)


def number(token):
    return int(token.replace(",", ""))


def run_of_numbers(toks, start, limit):
    """Consecutive integer tokens from `start`, at most `limit` of them."""
    values = []
    for token in toks[start:start + limit]:
        if not INT.match(token):
            break
        values.append(number(token))
    return values


def check(label, got, printed):
    CHECKS.append((label, got, printed, got == printed))
    if got != printed:
        raise SystemExit(f"total does not match the printed total: {label}: parsed {got:,} printed {printed:,}")


# ---------------------------------------------------------------------------------------
# Kerala: Department of Tourism, Kerala Tourism Statistics
# ---------------------------------------------------------------------------------------

KERALA = {
    "ALAPPUZHA": "Alappuzha", "ERNAKULAM": "Ernakulam", "IDUKKI": "Idukki", "KANNUR": "Kannur",
    "KASARAGOD": "Kasaragod", "KASARGOD": "Kasaragod", "KOLLAM": "Kollam", "KOTTAYAM": "Kottayam",
    "KOZHIKODE": "Kozhikode", "KOZHIKKODE": "Kozhikode", "MALAPPURAM": "Malappuram", "PALAKKAD": "Palakkad",
    "PATHANAMTHITTA": "Pathanamthitta", "THIRUVANANTHAPURAM": "Thiruvananthapuram",
    "TRIVANDRUM": "Thiruvananthapuram", "THRISSUR": "Thrissur", "WAYANAD": "Wayanad",
}


def kerala_blocks(path, width):
    """Tables with one row per district and `width` integer columns; yields (page, {district: values})."""
    for page in range(1, pages(path) + 1):
        toks, block = tokens(path, page), {}
        for i, token in enumerate(toks):
            district = KERALA.get(token.upper())
            if district is None:
                continue
            values = run_of_numbers(toks, i + 1, width + 1)
            after = toks[i + width + 2] if i + width + 2 < len(toks) else ""
            if len(values) == width + 1 and after.upper() in KERALA:
                values = values[:width]  # the extra integer is the next row's serial number
            if len(values) == width and district not in block:
                block[district] = values
            elif block and len(block) < 14 and len(values) != width:
                block = {}  # a different table started
            if len(block) == 14:
                yield page, block
                block = {}


def kerala_state_totals():
    """Calendar-year state totals from the trend table of the latest summary PDF."""
    toks, out = tokens(RAW / "kerala_2025.pdf", 2), {}
    for i, token in enumerate(toks):
        if re.fullmatch(r"20\d\d", token) and i + 3 < len(toks) and INT.match(toks[i + 1]) and INT.match(toks[i + 3]):
            out[int(token)] = (number(toks[i + 1]), number(toks[i + 3]))  # domestic, foreign
    return out


def kerala():
    state = kerala_state_totals()
    rows = []
    # district x month, books for 2017 to 2019 (twelve months and a row total)
    monthly = {}
    for year in (2017, 2018, 2019):
        path = RAW / f"kerala_{year}.pdf"
        for page, block in kerala_blocks(path, MONTHS + 1):
            for district, values in block.items():
                if sum(values[:MONTHS]) != values[MONTHS]:
                    raise SystemExit(f"Kerala {year} p{page} {district}: months do not sum to the row total")
            total = sum(v[MONTHS] for v in block.values())
            kind = {state[year][0]: "domestic_visits", state[year][1]: "foreign_visits"}.get(total)
            if kind is None:
                continue  # another district x 13-column table, not arrivals
            check(f"Kerala {year} {kind} district x month, page {page}", total, state[year][kind == "foreign_visits"])
            for district, values in block.items():
                for month in range(MONTHS):
                    monthly.setdefault((district, year, month + 1), {})[kind] = values[month]
    for (district, year, month), v in monthly.items():
        both = len(v) == 2
        rows.append(dict(state="Kerala", source_place=district, place_kind="district", year=year, month=month,
                         domestic_visits=v.get("domestic_visits"), foreign_visits=v.get("foreign_visits"),
                         source_file=f"tourism_arrivals/raw/kerala_{year}.pdf",
                         note="district by month tables" if both else "district by month table printed for foreign tourists only"))
    # district x year 2017 to 2019: ten-year tables of the 2019 book (2010 to 2019)
    yearly = {}
    for page, block in kerala_blocks(RAW / "kerala_2019.pdf", 10):
        last = sum(v[9] for v in block.values())
        kind = {state[2019][0]: "domestic_visits", state[2019][1]: "foreign_visits"}.get(last)
        if kind is None:
            continue
        for offset, year in ((7, 2017), (8, 2018), (9, 2019)):
            check(f"Kerala {year} {kind} district x year, 2019 book page {page}",
                  sum(v[offset] for v in block.values()), state[year][kind == "foreign_visits"])
            for district, values in block.items():
                yearly.setdefault((district, year), {})[kind] = values[offset]
    for (district, year), v in yearly.items():
        assert len(v) == 2, (district, year)
        rows.append(dict(state="Kerala", source_place=district, place_kind="district", year=year, month=None,
                         source_file="tourism_arrivals/raw/kerala_2019.pdf", note="ten-year district tables of the 2019 book", **v))
    # district x year 2020 onward: yearly summary PDFs
    for year in range(2020, 2026):
        path = RAW / f"kerala_{year}.pdf"
        found = False
        for page, block in kerala_blocks(path, 2):
            foreign, domestic = (sum(v[i] for v in block.values()) for i in (0, 1))
            check(f"Kerala {year} domestic district x year, page {page}", domestic, state[year][0])
            check(f"Kerala {year} foreign district x year, page {page}", foreign, state[year][1])
            for district, (f, d) in block.items():
                rows.append(dict(state="Kerala", source_place=district, place_kind="district", year=year, month=None,
                                 domestic_visits=d, foreign_visits=f, source_file=f"tourism_arrivals/raw/kerala_{year}.pdf",
                                 note="district table of the yearly summary"))
            found = True
            break
        assert found, f"no district table in {path.name}"
    totals = [dict(state="Kerala", year=y, domestic_visits=d, foreign_visits=f, publisher="Department of Tourism, Kerala",
                   source_file="tourism_arrivals/raw/kerala_2025.pdf", note="trend table of the 2025 summary")
              for y, (d, f) in sorted(state.items()) if y >= 2017]
    return rows, totals


# ---------------------------------------------------------------------------------------
# Uttarakhand: Tourism Development Board, major tourist destinations
# ---------------------------------------------------------------------------------------

# serial number in the source table -> (name as printed in the latest table, district it lies in, caveat)
UTTARAKHAND = {
    1: ("Dehradun", "Dehradun", ""), 2: ("Rishikesh", "Dehradun", ""), 3: ("Mussoorie", "Dehradun", ""),
    4: ("Pauri", "Pauri Garhwal", ""), 5: ("Srinagar", "Pauri Garhwal", ""),
    6: ("Kotdwar (Swargashram, Chilla)", "Pauri Garhwal", ""),
    7: ("Rudraprayag (without Kedarnath)", "Rudraprayag", ""), 8: ("Kedarnath", "Rudraprayag", ""),
    9: ("Gopeshwar (Nandprayag, Mundoli, Tharali)", "Chamoli", ""),
    10: ("Joshimath (Govindghat, Ghangharia)", "Chamoli", ""), 11: ("Badrinath", "Chamoli", ""),
    12: ("Auli", "Chamoli", ""), 13: ("Hemkund Sahib", "Chamoli", ""), 14: ("Valley of Flowers", "Chamoli", ""),
    15: ("Tehri", "Tehri Garhwal", ""), 16: ("Uttarkashi (Harshil, Gangnani etc.)", "Uttarkashi", ""),
    17: ("Gangotri", "Uttarkashi", ""), 18: ("Yamunotri", "Uttarkashi", ""), 19: ("Haridwar", "Haridwar", ""),
    20: ("Almora", "Almora", ""), 21: ("Ranikhet", "Almora", ""), 22: ("Kausani & Bageshwar", "Bageshwar", ""),
    23: ("Pithoragarh", "Pithoragarh", ""), 24: ("Champawat", "Champawat", ""), 25: ("Nainital", "Nainital", ""),
    26: ("Kathgodam", "Nainital", ""),
    27: ("Corbett National Park", "Nainital",
         "park also extends into Pauri Garhwal and Almora; assigned to Nainital, where the Ramnagar entrance is"),
    28: ("Udham Singh Nagar", "Udham Singh Nagar", ""),
}
UTTARAKHAND_FILES = [  # file, page, years on the page
    ("uttarakhand_2000_2020.pdf", 6, (2015, 2016, 2017)), ("uttarakhand_2000_2020.pdf", 7, (2018, 2019, 2020)),
    ("uttarakhand_2021_2023.pdf", 1, (2021, 2022, 2023)), ("uttarakhand_2024.pdf", 1, (2024,)),
]


def uttarakhand():
    rows, totals = [], []
    for name, page, years in UTTARAKHAND_FILES:
        toks, width, serial, got = tokens(RAW / name, page), 3 * len(years), 1, {}
        i = 0
        while i < len(toks) and serial <= 28:
            if toks[i] == str(serial) and i + 1 < len(toks) and not INT.match(toks[i + 1]):
                j = i + 1
                while j < len(toks) and not INT.match(toks[j]):
                    j += 1
                printed = " ".join(toks[i + 1:j])
                values = run_of_numbers(toks, j, width)
                first = re.sub(r"[^a-z]", "", UTTARAKHAND[serial][0].lower())[:3]
                if len(values) == width and re.sub(r"[^a-z]", "", printed.lower())[:1] == first[:1]:
                    got[serial] = (printed, values)
                    serial, i = serial + 1, j + width
                    continue
            i += 1
        assert len(got) == 28, f"{name} page {page}: parsed {len(got)} of 28 destinations"
        at = max(k for k, token in enumerate(toks) if token == "Total" and len(run_of_numbers(toks, k + 1, width)) == width)
        printed_totals = run_of_numbers(toks, at + 1, width)
        for n, year in enumerate(years):
            cols = [3 * n, 3 * n + 1, 3 * n + 2]
            sums = [sum(v[c] for _, v in got.values()) for c in cols]
            if year >= 2017:
                check(f"Uttarakhand {year} Indian, {name} page {page}", sums[0], printed_totals[cols[0]])
                check(f"Uttarakhand {year} foreign, {name} page {page}", sums[1], printed_totals[cols[1]])
                totals.append(dict(state="Uttarakhand", year=year, domestic_visits=sums[0], foreign_visits=sums[1],
                                   publisher="Uttarakhand Tourism Development Board", source_file=f"tourism_arrivals/raw/{name}",
                                   note="printed Total row, which is the sum of the 28 major tourist destinations"))
                for serial, (printed, values) in got.items():
                    place, district, caveat = UTTARAKHAND[serial]
                    assert values[cols[0]] + values[cols[1]] == values[cols[2]], (name, year, printed)
                    rows.append(dict(state="Uttarakhand", source_place=place, place_kind="destination", district=district,
                                     year=year, month=None, domestic_visits=values[cols[0]], foreign_visits=values[cols[1]],
                                     source_file=f"tourism_arrivals/raw/{name}",
                                     note=f"lies in {district} district" + (f"; {caveat}" if caveat else "")))
    return rows, totals


# ---------------------------------------------------------------------------------------
# Tamil Nadu: Statistical Hand Book (Department of Economics and Statistics; source Commissioner of Tourism)
# ---------------------------------------------------------------------------------------

TAMIL_NADU_FILES = [("tamilnadu_des_handbook_tourism_2023-05.pdf", 3, 2020), ("tamilnadu_des_handbook_tourism_2025-07.pdf", 4, 2022)]
TAMIL_NADU_STATE = ("tamilnadu_des_handbook_tourism_2025-07.pdf", 3)


def tamil_nadu():
    rows, totals = [], []
    for name, page, year in TAMIL_NADU_FILES:
        toks, got = tokens(RAW / name, page), {}
        assert any(str(year) in token and "DISTRICT WISE" in " ".join(toks[k - 1:k + 1]).upper() for k, token in enumerate(toks)), (name, year)
        for i, token in enumerate(toks):
            if re.fullmatch(r"\d+\.", token) and i + 4 < len(toks) and not INT.match(toks[i + 1]):
                values = run_of_numbers(toks, i + 2, 3)
                if len(values) == 3:
                    assert values[0] + values[1] == values[2], (name, toks[i + 1])
                    got[re.sub(r"\s+", " ", toks[i + 1])] = values
        at = next(k for k, token in enumerate(toks) if token.upper() == "GRAND TOTAL")
        printed = run_of_numbers(toks, at + 1, 3)
        check(f"Tamil Nadu {year} domestic district x year", sum(v[0] for v in got.values()), printed[0])
        check(f"Tamil Nadu {year} foreign district x year", sum(v[1] for v in got.values()), printed[1])
        for district, (domestic, foreign, _) in got.items():
            rows.append(dict(state="Tamil Nadu", source_place=district, place_kind="district", year=year, month=None,
                             domestic_visits=domestic, foreign_visits=foreign, source_file=f"tourism_arrivals/raw/{name}",
                             note="Statistical Hand Book table 40.3"))
    toks = tokens(RAW / TAMIL_NADU_STATE[0], TAMIL_NADU_STATE[1])
    for i, token in enumerate(toks):
        m = re.fullmatch(r"(20\d\d)\**", token)
        values = run_of_numbers(toks, i + 1, 3) if m else []
        if m and len(values) == 3 and int(m.group(1)) >= 2017:
            off = values[0] + values[1] - values[2]
            totals.append(dict(state="Tamil Nadu", year=int(m.group(1)), domestic_visits=values[0], foreign_visits=values[1],
                               publisher="Commissioner of Tourism, Tamil Nadu (via Statistical Hand Book 2022-23)",
                               source_file=f"tourism_arrivals/raw/{TAMIL_NADU_STATE[0]}",
                               note="table 40.2" + (f"; printed total differs from domestic + foreign by {abs(off)}" if off else "")))
    return rows, totals


# ---------------------------------------------------------------------------------------

ALIASES = {
    ("Kerala", "Kasaragod"): "kasargod",
    ("Tamil Nadu", "Chengal pattu"): "chengalpattu", ("Tamil Nadu", "Sivagangai"): "sivaganga",
    ("Tamil Nadu", "Trichirappalli"): "tiruchirappalli", ("Tamil Nadu", "Thoothukkudi"): "thoothukudi",
    ("Tamil Nadu", "Thiruvallur"): "tiruvallur", ("Tamil Nadu", "Thiruvarur"): "tiruvarur",
    ("Tamil Nadu", "Villupuram"): "viluppuram", ("Tamil Nadu", "Nilgiris"): "the nilgiris",
    ("Tamil Nadu", "Tirupattur"): "tirupathur", ("Tamil Nadu", "Kanyakumari"): "kanniyakumari",
    ("Tamil Nadu", "Thirunelveli"): "tirunelveli",
}


def main():
    rows, totals = [], []
    for part in (kerala, uttarakhand, tamil_nadu):
        r, t = part()
        rows += r
        totals += t
    d = pd.DataFrame(rows)
    d["district"] = d.district.where(d.place_kind.eq("destination"), d.source_place)
    cross = match_districts(d[["state", "district"]], aliases=ALIASES)
    cross.to_csv(OUT / "district_crosswalk.csv", index=False)
    lookup = {(s, k): p for s, k, p in zip(cross.state, cross.source_district, cross.pulse_district)}
    d["pulse_district"] = [lookup.get((s.lower(), k)) for s, k in zip(d.state, d.district)]
    for col in ("year", "month", "domestic_visits", "foreign_visits"):
        d[col] = d[col].astype("Int64")
    cols = ["state", "source_place", "place_kind", "pulse_district", "year", "month", "domestic_visits", "foreign_visits", "source_file", "note"]
    d = d.sort_values(["state", "place_kind", "source_place", "year", "month"], na_position="first", ignore_index=True)
    assert not d.duplicated(["state", "source_place", "year", "month"]).any()
    d[cols].to_csv(OUT / "district_period.csv", index=False)
    s = pd.DataFrame(totals).sort_values(["state", "year"], ignore_index=True)
    s.to_csv(OUT / "state_year.csv", index=False)

    print(f"{len(CHECKS)} column totals checked against printed totals, all equal")
    print(f"district_period.csv {len(d)} rows; state_year.csv {len(s)} rows")
    print(d.assign(period=d.month.notna().map({True: "month", False: "year"}))
          .groupby(["state", "place_kind", "period"]).agg(rows=("year", "size"), first=("year", "min"), last=("year", "max"),
                                                          places=("source_place", "nunique"), matched=("pulse_district", lambda x: x.notna().sum())))
    print(cross.method.value_counts().to_string())
    print(cross[cross.method.ne("exact")].to_string(index=False))


if __name__ == "__main__":
    main()
