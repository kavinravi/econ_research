"""Build district and state tables of Udyam (MSME) registrations from `data/udyam_registrations/raw/`.

There is no open count of registrations by district and month, so no `district_month.csv` is made.
What the raw files support, and what this script writes, is:

- `district_year.csv`, `state_year.csv`: new registrations in each financial year (April to March),
  2021-22 to 2025-26, by size and by manufacturing / services / trading, read from the Ministry's
  annex to Lok Sabha Unstarred Question 2479. `state_year.csv` adds `with_udyam_assist`, the count
  of Udyam and Udyam Assist Platform registrations together from 2020-21, from Question 1883.
- `state_snapshots.csv`: registrations since 1 July 2020 by state, from Internet Archive captures of
  the MSME dashboard's state page and from the live page, with Udyam Assist registrations apart
  where shown.
- `district_snapshots.csv`: the same running totals by district, from captures of the dashboard's
  district page. Written only when such captures are in `raw/wayback/district/`; none are yet.
- `district_crosswalk.csv`: each source's district names matched to PhonePe Pulse labels. Pass
  `--review` to list fuzzy and unmatched names beside the Pulse labels still free.

Run with `python -I` (the raw files are untrusted downloads): the script adds this folder to the
import path itself.
"""
import gzip
import html
import re
import sys
from itertools import product
from pathlib import Path

import pandas as pd
import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from predictors import match_districts, state_key  # noqa: E402

FOLDER = Path(__file__).resolve().parents[1] / "data" / "udyam_registrations"
RAW = FOLDER / "raw"
REPLY = RAW / "docs" / "RSQ_2479_10082026.pdf"
COMBINED = RAW / "docs" / "AU1883_goP9ZQ.pdf"
SIZES = ["micro", "small", "medium"]
SECTORS = ["manufacturing", "services", "trading"]
ALIASES = {  # source -> {(Pulse state, source district): Pulse district}, for renamed or re-spelled districts
    "lok_sabha_2479": {
        ("andaman and nicobar islands", "Nikobars"): "nicobar",
        ("andhra pradesh", "Konaseema"): "dr br ambedkar konaseema",
        ("andhra pradesh", "Spsr Nellore"): "sri potti sriramulu nellore",
        ("andhra pradesh", "Y.S.R"): "ysr kadapa",
        ("assam", "Kamrup Metro"): "kamrup metropolitan",
        ("assam", "Karimganj"): "sribhumi",
        ("bihar", "Kaimur (Bhabua)"): "kaimur",
        ("bihar", "Purnia"): "purnea",
        ("chhattisgarh", "Balod Bazar"): "balodabazar bhatapara",
        ("chhattisgarh", "Balrampur"): "balrampur ramanujganj",
        ("chhattisgarh", "Kanker"): "north bastar kanker",
        ("gujarat", "Dohad"): "dahod",
        ("karnataka", "Ramanagara"): "bengaluru south",
        ("madhya pradesh", "East Nimar"): "khandwa",
        ("madhya pradesh", "Hoshangabad"): "narmadapuram",
        ("maharashtra", "Ahmednagar"): "ahilyanagar",
        ("maharashtra", "Aurangabad"): "chhatrapati sambhaji nagar",
        ("maharashtra", "Osmanabad"): "dharashiv",
        ("mizoram", "Saiha"): "siaha",
        ("odisha", "Baleshwar"): "balasore",
        ("odisha", "Sonepur"): "subarnapur",
        ("puducherry", "Pondicherry"): "puducherry",
        ("tamil nadu", "Tuticorin"): "thoothukudi",
        ("west bengal", "East Medinipur"): "purba medinipur",
        ("west bengal", "West Medinipur"): "paschim medinipur",
    },
    "dashboard": {},  # to be filled when district captures are available; see the README
}
OLD_STATES = {"dadar and nagar haveli": "dadra and nagar haveli and daman and diu"}  # the 2021 pages list the two parts apart


# ---------------------------------------------------------------------------------------
# Lok Sabha reply: registrations by district and financial year
# ---------------------------------------------------------------------------------------

def readings(cell):
    """Values a numeric cell may hold: its lines joined, or its first line alone.

    A long number wraps onto a second line; in the last row of a page the page number can also
    be picked up as a second line. The row's two sums decide between the readings.
    """
    lines = [part.replace(",", "").strip() for part in cell.split("\n") if part.strip()]
    texts = ["".join(lines)] + lines[:1] if len(lines) > 1 else lines or ["-"]
    return [0 if text == "-" else int(text) for text in dict.fromkeys(texts)]


def resolve(cells):
    """Seven counts (three sizes, total, three sectors) and how many of the two sums hold."""
    def sums(v):
        return (sum(v[:3]) == v[3]) + (sum(v[4:]) == v[3])
    best = max(product(*map(readings, cells)), key=sums)
    return list(best), sums(best)


def district_year():
    rows, totals, year, state = [], {}, None, None
    for page in pymupdf.open(REPLY):
        for table in page.find_tables().tables:
            for cells in table.extract():
                cells = [(cell or "").strip() for cell in cells]
                heading = re.search(r"(20\d\d)\s*-\s*(\d\d)\b", cells[0])
                if heading:
                    year, state = f"{heading.group(1)}-{heading.group(2)}", None
                elif cells[0].isdigit():
                    state = " ".join(cells[1].split()) or state
                    values, held = resolve(cells[3:10])
                    rows.append([year, int(cells[0]), state, " ".join(cells[2].split()), *values, held])
                elif "total" in cells[2].lower():
                    totals[year] = resolve(cells[3:10])[0]
                elif cells[2] and not any(cells[:2] + cells[3:]):  # a district name cut by a page break
                    rest = " ".join(cells[2].split())
                    rows[-1][3] += rest if len(rest) == 1 else " " + rest
                elif any(cells) and not cells[0].startswith(("Sl", "Referred")):
                    print("  unread row:", year, cells)
    columns = ["fiscal_year", "serial", "source_state", "source_district", *SIZES, "registrations", *SECTORS, "sums_held"]
    d = pd.DataFrame(rows, columns=columns)
    for year, group in d.groupby("fiscal_year"):
        if list(group.serial) != list(range(1, len(group) + 1)):
            raise ValueError(f"{year}: serial numbers are not 1..{len(group)}")
        found = group[[*SIZES, "registrations", *SECTORS]].sum().tolist()
        print(f"  {year}: {len(group)} districts, {found[3]:,} registrations, printed total {totals[year][3]:,}, "
              f"columns equal to printed totals: {found == totals[year]}, rows whose sums fail: {(group.sums_held < 2).sum()}")
    # The five tables list the same districts in the same order, but narrow columns break names in
    # the middle of a word and page breaks cut them, differently in each table. Take the reading
    # most tables agree on once spaces are ignored, spelled with the fewest breaks.
    for column in ["source_state", "source_district"]:
        squeezed = d[column].str.replace(" ", "").str.lower()
        agreed = squeezed.groupby(d.serial).agg(lambda names: names.mode().iloc[0])
        odd = squeezed.ne(d.serial.map(agreed))
        print(f"  {column}: {odd.sum()} of {len(d)} cells differ from the agreed reading" + (
            ": " + ", ".join(sorted(set(d[column][odd]))) if column == "source_district" and odd.any() else ""))
        spelling = d[~odd].assign(breaks=d[column].str.count(" ")).sort_values("breaks").groupby("serial")[column].first()
        d[column] = d.serial.map(spelling)
    return d


def state_year_with_assist():
    """Registrations by state and financial year, Udyam and Udyam Assist together (Question 1883)."""
    rows, years, printed = [], [], None
    for page in pymupdf.open(COMBINED):
        for table in page.find_tables().tables:
            for cells in table.extract():
                cells = ["".join((cell or "").split()) if i > 1 else " ".join((cell or "").split()) for i, cell in enumerate(cells)]
                if cells[1] == "State":
                    years = cells[2:]
                elif cells[0].isdigit():
                    rows += [[state_key(cells[1]), y, int(c.replace(",", ""))] for y, c in zip(years, cells[2:])]
                elif cells[1].startswith("Total"):
                    printed = [int(c.replace(",", "")) for c in cells[2:]]
    d = pd.DataFrame(rows, columns=["state", "fiscal_year", "with_udyam_assist"])
    found = d.groupby("fiscal_year").with_udyam_assist.sum().reindex(years).tolist()
    print(f"  Question 1883: {d.state.nunique()} states, {years[0]} to {years[-1]}, columns equal to printed totals: {found == printed}")
    return d


# ---------------------------------------------------------------------------------------
# Dashboard pages
# ---------------------------------------------------------------------------------------

def page_text(path):
    return gzip.decompress(path.read_bytes()).decode("utf-8", errors="replace")


def text_of(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def table_rows(page):
    """Cell texts of every table row, plus the row's HTML (for the links in it)."""
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, flags=re.S):
        out.append(([text_of(cell) for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)], row))
    return out


def count(text):
    return int(text.replace(",", ""))


def state_pages():
    """Running totals by state from every capture of the state page, and the page's state codes."""
    names = {"state/ut name": "source_state", "total udyam": "registrations", "micro": "micro", "small": "small",
             "medium": "medium", "imes (uap)": "udyam_assist", "total msmes": "with_udyam_assist"}
    rows, codes = [], {}
    files = [(p, p.name[:8], "archive") for p in sorted((RAW / "wayback" / "state").glob("*.html.gz"))]
    files += [(p, p.name[-18:-8].replace("-", ""), "live") for p in sorted((RAW / "live").glob("Udyam_Statewise_*.html.gz"))]
    for path, day, kind in files:
        page = page_text(path)
        table = page[page.find("tblExportMain"):]
        head = [text_of(h).lower() for h in re.findall(r"<th[^>]*>(.*?)</th>", table[:table.find("<tbody")], flags=re.S)]
        unknown = [h for h in head[1:] if h not in names and h != "district wise"]
        if unknown or "state/ut name" not in head:
            print(f"  {path.name}: columns not understood {head}")
            continue
        for cells, row in table_rows(table):
            if len(cells) == len(head) and cells[0].isdigit():
                record = {names[h]: c for h, c in zip(head, cells) if h in names}
                record = {k: v if k == "source_state" else count(v) for k, v in record.items()}
                rows.append({"snapshot_date": pd.Timestamp(day).date().isoformat(), "page": kind, **record})
                code = re.search(r"stid=(\d+)", row)
                if code and codes.setdefault(code.group(1), record["source_state"]) != record["source_state"]:
                    raise ValueError(f"state code {code.group(1)} names two states")
    d = pd.DataFrame(rows).drop_duplicates(["snapshot_date", "source_state"], keep="last")
    return d, codes


def district_pages(codes):
    """Running totals by district from every capture of a state's district page."""
    rows, empty = [], 0
    for path in sorted((RAW / "wayback" / "district").glob("*.html.gz")):
        stamp, code = re.match(r"(\d{14})_stid(\d+)", path.name).groups()
        page = page_text(path)
        found = [cells for cells, _ in table_rows(page[page.find("tblExportMain"):])
                 if len(cells) == 6 and cells[0].isdigit() and cells[1]]
        printed = re.search(r'lbltotal"[^>]*>\s*([\d,]+)', page)
        if not found or code not in codes:
            empty += 1
            continue
        if printed and sum(count(c[2]) for c in found) != count(printed.group(1)):
            print(f"  {path.name}: districts do not add up to the printed state total")
        for _, district, total, micro, small, medium in found:
            rows.append([codes[code], district, pd.Timestamp(stamp[:8]).date().isoformat(), stamp,
                         count(total), count(micro), count(small), count(medium)])
    print(f"  {empty} district captures hold no rows")
    d = pd.DataFrame(rows, columns=["source_state", "source_district", "snapshot_date", "capture", "registrations", *SIZES])
    last = d.groupby(["source_state", "snapshot_date"]).capture.transform("max")
    return d[d.capture.eq(last)].drop(columns="capture")


# ---------------------------------------------------------------------------------------
# Names and output
# ---------------------------------------------------------------------------------------

def crosswalk(table, source):
    names = table[["source_state", "source_district"]].drop_duplicates()
    names = names.rename(columns={"source_state": "state", "source_district": "district"})
    matched = match_districts(names, ALIASES[source])
    original = names.assign(key=names.state.map(state_key)).set_index(["key", "district"]).state
    matched["source_state"] = [original[(s, d)] for s, d in zip(matched.state, matched.source_district)]
    return matched.assign(note="", source=source)


def labelled(table, walk):
    table = table.assign(state=table.source_state.map(state_key))
    walk = walk[["state", "source_district", "pulse_district"]]
    table = table.merge(walk, how="left", on=["state", "source_district"], validate="many_to_one")
    lead = ["state", "source_district", "pulse_district"]
    return table[lead + [c for c in table.columns if c not in lead + ["source_state"]]]


def main():
    print("Lok Sabha reply")
    year = district_year()
    print("dashboard pages")
    state, codes = state_pages()
    district = district_pages(codes)
    walks = pd.concat([crosswalk(year, "lok_sabha_2479"), crosswalk(district, "dashboard")], ignore_index=True)
    walks.to_csv(FOLDER / "district_crosswalk.csv", index=False)
    print(walks.groupby(["source", "method"]).size().unstack(fill_value=0))
    if "--review" in sys.argv:  # list what still needs a human decision
        from predictors import pulse_districts
        pulse = pulse_districts()
        for name, group in walks.groupby("state"):
            free = sorted(set(pulse[pulse.state.eq(name)].district) - set(group.pulse_district.dropna()))
            lost = group[group.method.eq("unmatched")].source_district.tolist()
            fuzzy = [f"{a} -> {b}" for a, b in group[group.method.eq("fuzzy")][["source_district", "pulse_district"]].values]
            if lost or free or fuzzy:
                print(f"{name}\n  unmatched: {lost}\n  Pulse labels without a source: {free}\n  fuzzy: {fuzzy}")

    year = labelled(year, walks[walks.source.eq("lok_sabha_2479")]).drop(columns=["serial", "sums_held"])
    year.insert(4, "year_start", year.fiscal_year.str[:4].astype(int))
    year.sort_values(["state", "source_district", "fiscal_year"]).to_csv(FOLDER / "district_year.csv", index=False)
    by_state = year.groupby(["state", "fiscal_year"], as_index=False)[["registrations", *SIZES, *SECTORS]].sum()
    by_state = by_state.merge(state_year_with_assist(), how="outer", on=["state", "fiscal_year"], validate="one_to_one")
    by_state.insert(2, "year_start", by_state.fiscal_year.str[:4].astype(int))
    whole = [c for c in by_state.columns if c not in ["state", "fiscal_year", "year_start"]]
    by_state.astype({c: "Int64" for c in whole}).sort_values(["state", "fiscal_year"]).to_csv(FOLDER / "state_year.csv", index=False)

    if len(district):
        district = labelled(district, walks[walks.source.eq("dashboard")])
        district.sort_values(["state", "source_district", "snapshot_date"]).to_csv(FOLDER / "district_snapshots.csv", index=False)
    state = state.assign(state=state.source_state.map(state_key).replace(OLD_STATES)).drop(columns="source_state")
    counts = ["registrations", *SIZES, "udyam_assist", "with_udyam_assist"]
    state = state.reindex(columns=["state", "snapshot_date", "page", *counts])
    state = state.groupby(["state", "snapshot_date", "page"], as_index=False)[counts].sum(min_count=1)
    state = state.astype({"udyam_assist": "Int64", "with_udyam_assist": "Int64"})
    state.sort_values(["state", "snapshot_date"]).to_csv(FOLDER / "state_snapshots.csv", index=False)
    print(f"district_year {len(year)} rows; district_snapshots {len(district)} rows on {district.snapshot_date.nunique()} dates; "
          f"state_snapshots {len(state)} rows on {state.snapshot_date.nunique()} dates")


if __name__ == "__main__":
    main()
