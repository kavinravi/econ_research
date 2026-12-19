"""Assign each VAHAN transport office to a Pulse district and build district-month registrations.

Reads only files under `data/`: the pinned dashboard extract, the Pulse district labels, and the
pages saved by `fetch_vahan_districts.py` in `data/vahan_registrations/raw/rto_lists/`
(Wikipedia's list of transport office codes at a pinned revision, and the lead sections of the
pages of towns). An office gets a district in one of three ways:

  name   the office name, without words such as RTO or SDM, is a Pulse district of its state
         (also the part in brackets or after a comma, and any office of a one-district territory)
  list   the office's code is in the saved list, which names its district or a town whose saved
         page names it
  alias  the code is not in the list, or the list has another office under it: the district comes
         from the list row of the same town name, from the saved page titled like the office, or
         from a saved page chosen by hand for the office's town (`TITLES`)

Everything else stays `unresolved`, with the reason in `note`. Where the list and a town page
disagree the town page wins, because the list still carries districts that have since been
divided; the note records both. Hand tables only reconcile spellings and point to pages: the
district itself always comes from a saved page, whose pinned URL is in `source_url`.

Offices are summed to districts. A district without an office of its own is registered at a
neighbour's office and appears only in `district_coverage.csv`. An office keeps one district for
all months, the one its town is in today, so a district created after 2021 carries its office's
earlier registrations too; sum to `census2011_cluster` for series that ignore such splits.
"""

import json
import re
import unicodedata
from urllib.parse import quote

import pandas as pd
from bs4 import BeautifulSoup

from predictors import _similarity, district_key, pulse_districts, state_key
from prepare_pulse import DATA
from prepare_sources import save
from prepare_vahan_registrations import CATEGORY, CLASS, LAST, STATES

FOLDER = DATA / "vahan_registrations"
PAGES = FOLDER / "raw" / "rto_lists"
LIST_FILE = "wikipedia_rto_list.html"
LIST_URL = "https://en.wikipedia.org/w/index.php?title=List_of_Regional_Transport_Office_districts_in_India&oldid=1389389547"
PAGE_URL = "https://en.wikipedia.org/w/index.php?title={}&oldid={}"
KEYS = ["state", "district", "year", "month"]
GROUPS = {  # same definitions as the state table
    "registrations_total": (CATEGORY, None),
    "registrations_two_wheeler": (CATEGORY, ["TWO WHEELER(NT)", "TWO WHEELER(T)", "TWO WHEELER (Invalid Carriage)"]),
    "registrations_car": (CLASS, ["Motor Car"]),
}

KIND = (r"\b(DY\.?\s*)?(REGIONAL TRANSPORT OFFICE|RTO OFFICE|UNIT OFFICE|MVI OFFICE|RA\(MV\)|ARTO|SRTO|RTO|DTO|RTA"
        r"|RLA|SDM|MVI|UO|OFFICE)\b")
SIDES = {"east", "west", "north", "south", "central", "rural", "urban", "city", "first", "second", "i", "ii"}


def registrations():
    """Office-month-name counts for the two registration partitions, cleaned as in the state table."""
    d = pd.read_parquet(FOLDER / "raw" / "vehicle-statistics.parquet")
    d = d[d.Metric.isin([CATEGORY, CLASS]) & (d.Year * 12 + d.Month <= LAST)]
    names = d[["State", "RTO", "RTO Name", "Year", "Month"]].dropna().sort_values(["Year", "Month"], kind="stable")
    cell = ["State", "RTO", "Year", "Month", "Metric", "Name"]
    d = d.groupby(cell, as_index=False).Count.max()  # MH58 is listed under two names in 2026
    d["Name"] = d.Name.str.lstrip("-").str.strip()
    return d, names


def offices(d, names):
    """One row per office: latest name in the file, any earlier name, and 2025 registrations."""
    out = d[["State", "RTO"]].drop_duplicates().sort_values(["State", "RTO"], ignore_index=True)
    seen = names.groupby(["State", "RTO"])["RTO Name"].agg(lambda s: list(dict.fromkeys(s)))
    out["office_name"] = [(seen.get(k) or [""])[-1] for k in zip(out.State, out.RTO)]
    out["earlier_name"] = ["; ".join((seen.get(k) or [""])[:-1]) for k in zip(out.State, out.RTO)]
    year = d[d.Metric.eq(CATEGORY) & d.Year.eq(2025)].groupby(["State", "RTO"]).Count.sum()
    out["registrations_2025"] = [int(year.get(k, 0)) for k in zip(out.State, out.RTO)]
    out["state"] = out.State.map(STATES).map(state_key)
    out["office"] = out.State + out.RTO.astype(str).str.zfill(2)
    return out


def place_key(text):
    """Matching key of a place name or page title, without a trailing state or bracketed note."""
    text = re.sub(r"\([^)]*\)", " ", str(text)).split(",")[0]
    return district_key("".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)))


def name_keys(name):
    """Keys an office name may match as a district: bare name, bracketed name, name after a comma, name without a side."""
    bare = re.sub(KIND, " ", name.upper())
    plain = re.sub(r"\([^)]*\)", " ", bare)
    keys = [district_key(part) for part in [plain] + re.findall(r"\(([^)]*)\)", bare) + plain.split(",")[1:]]
    words = keys[0].split()
    while words and words[-1] in SIDES:
        words = words[:-1]
    return [k for k in keys + [" ".join(words)] if k]


def cells(tr):
    return tr.find_all(["th", "td"], recursive=False)


def list_rows():
    """Rows of the saved code list: state code, office number, letter suffix, location and district cells."""
    soup = BeautifulSoup((PAGES / LIST_FILE).read_text(encoding="utf-8"), "lxml")
    for junk in soup.select("sup.reference, style, .mw-editsection"):
        junk.decompose()
    rows = []
    for table in soup.select("table.wikitable"):
        heading = table.find_previous("h2")
        code = heading.get_text(" ", strip=True)[:2] if heading else ""
        header, carry = None, {}
        for tr in table.find_all("tr"):
            row, col, pending = [], 0, cells(tr)
            while pending or col in carry:
                if col in carry:
                    value, left = carry[col]
                    carry[col] = (value, left - 1)
                    if left == 1:
                        del carry[col]
                    row.append(value)
                    col += 1
                    continue
                c = pending.pop(0)
                links = [a["title"] for a in c.find_all("a", title=True)
                         if "/wiki/" in a.get("href", "") and "redlink" not in a.get("href", "")]
                value = (re.sub(r"\s+", " ", c.get_text(" ", strip=True)), links, c.name)
                span = int(re.sub(r"\D", "", c.get("rowspan", "1")) or 1)
                for _ in range(int(re.sub(r"\D", "", c.get("colspan", "1")) or 1)):
                    row.append(value)
                    if span > 1:
                        carry[col] = (value, span - 1)
                    col += 1
            if header is None:
                if row and all(c[2] == "th" for c in row):
                    header = [c[0] for c in row]
                continue
            if header[0] != "Code" or code not in STATES or len(row) < len(header):
                continue
            col = dict(zip(header, row))
            where = next((col[h] for h in header if "ocation" in h), ("", [], ""))
            district = [col[h] for h in ["District", "Superordinate division", "Jurisdiction area", "Jurisdiction"] if h in col]
            for number, suffix in dict.fromkeys(re.findall(rf"{code}\s*[-−‑ ]?\s*(\d+)([A-Z]{{0,2}})\b", row[0][0])):
                rows.append({"State": code, "RTO": int(number), "suffix": suffix, "code": row[0][0], "location": where[0],
                             "location_links": where[1],
                             "district_cells": [(c[0], c[1], True) for c in district] + [(where[0], [], False)]})
    return pd.DataFrame(rows)


def town_title(name):
    """Page title to try for an office that the code list does not place: its bare name in title case."""
    bare = re.sub(r"\([^)]*\)", " ", re.sub(KIND, " ", name.upper()))
    return " ".join(w.capitalize() for w in re.sub(r"[^A-Z ]", " ", bare).split())


def attach_rows(office, rows):
    """Give each office its row of the code list: by code, else by a location of the same name in the state."""
    plain = rows[rows.suffix.eq("")]
    by_code = {k: g for k, g in plain.groupby(["State", "RTO"])}
    taken = set(by_code) & set(zip(office.State, office.RTO))
    spare = rows[[(s, n) not in taken or bool(x) for s, n, x in zip(rows.State, rows.RTO, rows.suffix)]]
    by_name = {}
    for r in spare.itertuples():
        for key in {place_key(re.split(r"[:(]", r.location)[0]), place_key(r.location)} - {""}:
            by_name.setdefault((r.State, key), []).append(r.Index)
    found = []
    for o in office.itertuples():
        if (o.State, o.RTO) in by_code:
            found.append(("code", list(by_code[(o.State, o.RTO)].index)))
            continue
        keys = [place_key(town_title(o.office_name))] + [SPELLINGS.get((o.State, o.RTO), "")]
        hit = next((by_name[(o.State, k)] for k in keys if (o.State, k) in by_name), None)
        found.append(("location", hit) if hit and len(hit) == 1 else ("", []))
    return found


# (state code, office number) -> key of the list location that the office name is another spelling of
SPELLINGS = {
    ("CH", 1): "chandigarh", ("HP", 123): "bali chowki", ("TN", 508): "madurantakam", ("TN", 517): "paramathi velur",
    ("TN", 535): "omalur", ("TN", 582): "gudalur", ("TN", 583): "thiruverumbur", ("TN", 584): "manapparai",
    ("TN", 585): "kulithalai", ("TN", 593): "kangayam", ("TN", 611): "ambasamudram", ("TN", 613): "vazhapadi",
    ("TN", 617): "vedasandur", ("TN", 621): "musiri", ("TN", 623): "sirkazhi", ("TN", 629): "iluppur",
    ("TN", 634): "thiruthani", ("TN", 639): "thirukazhugundram",
}
# (state code, office number) -> title of the saved page of the office's town, chosen by hand where the name alone
# finds no page or the list puts another office under the code. The page, not this table, supplies the district.
TITLES = {
    ("AP", 126): "Atmakur, Nellore district", ("AP", 130): "Ichchapuram", ("AP", 204): "Proddatur",
    ("AP", 307): "Chilakaluripet", ("AP", 321): "Atmakur, Nandyal district", ("AP", 337): "Kovvur",
    ("AP", 426): "Sullurpeta", ("AP", 602): "Dharmavaram, Sri Sathya Sai district", ("AP", 603): "Srikalahasti",
    ("AP", 605): "Ramachandrapuram, Konaseema district", ("AP", 637): "Palakollu",
    ("AP", 837): "Devarapalle, East Godavari district", ("AP", 905): "Chinturu mandal",
    ("AR", 2): "Yupia", ("AR", 24): "Pakke-Kessang district", ("AR", 25): "Lepa Rada district",
    ("AS", 1): "Kamrup Metropolitan district", ("AS", 28): "Baksa district", ("HP", 129): "Dehra Gopipur",
    ("MH", 43): "Vashi", ("MH", 54): "Bhadgaon, Maharashtra", ("MP", 5): "Hoshangabad", ("PB", 63): "Khadur Sahib",
    ("PB", 87): "Morinda, Punjab", ("PB", 95): "Urmar Tanda", ("TN", 512): "Sholinganallur taluk",
    ("TN", 644): "Alangulam, Tenkasi", ("UP", 321): "Lucknow", ("WB", 18): "Arambagh", ("WB", 32): "Haldia",
    ("WB", 50): "Ghatal", ("WB", 52): "Tehatta",
}


# Offices whose name is a district name but whose district is another, as the saved list shows: KA05 Bengaluru
# South is an office of Bengaluru Urban (the district of that name is the former Ramanagara), and Mumbai's West
# and East offices serve the suburban district. AS01 KAMRUP is the Guwahati office (the file has a separate
# KAMRUP(RURAL), AS25): the list places the code at Guwahati, the seat of Kamrup Metropolitan district on that
# district's saved page, while the Guwahati page itself lists both Kamrup districts.
NOT_NAMED = {("AS", 1), ("KA", 5), ("MH", 2), ("MH", 3)}
STATEWIDE = "state-wide or city-wide authority, not an office of one district"
MOVED = ("the file names this code {} in months to May 2025 and {} from June 2025, offices in different parts of "
         "Delhi; the saved list places the code at the first")
HELD = {  # (state code, office number) -> why the office is left unresolved
    ("DL", 51): STATEWIDE, ("DL", 52): STATEWIDE, ("DL", 53): STATEWIDE, ("HP", 62): STATEWIDE, ("HR", 70): STATEWIDE,
    ("KL", 15): STATEWIDE, ("KL", 99): STATEWIDE, ("PB", 1): STATEWIDE,
    ("DL", 12): MOVED.format("VASANT VIHAR", "NORTH (BURARI)"),
    ("DL", 13): MOVED.format("SURAJMAL VIHAR", "NORTH WEST (ROHINI-II)"),
}


def plan():
    """Offices with their name match, list rows and page titles; the list; Pulse labels; all titles needed."""
    d, names = registrations()
    office, rows = offices(d, names), list_rows()
    labels = {s: g.set_index("district_key").district.to_dict() for s, g in pulse_districts().groupby("state")}
    office["named"] = [next((labels[s][k] for k in name_keys(n) if k in labels[s]), "") if c not in NOT_NAMED else ""
                       for c, s, n in zip(zip(office.State, office.RTO), office.state, office.office_name)]
    attached = attach_rows(office, rows)
    office["row_how"], office["rows"] = [a for a, _ in attached], [b for _, b in attached]
    titles = []
    for o in office.itertuples():
        town = town_title(o.office_name)
        linked = [t for i in o.rows for t in rows.location_links[i]]
        guess = [town, f"{town}, {STATES[o.State]}"] if town and not linked else []
        titles.append([] if o.named else [TITLES[(o.State, o.RTO)]] if (o.State, o.RTO) in TITLES else linked + guess)
    office["titles"] = titles
    return d, office, rows, labels, sorted({t for ts in titles for t in ts})


def saved_pages():
    """Saved town pages by the title asked for, and the set of titles already asked for."""
    pages, asked = {}, set()
    for path in sorted(PAGES.glob("town_pages_*.json")):
        body = json.loads(path.read_text(encoding="utf-8"))
        moved = {m["from"]: m["to"] for m in body["query"].get("normalized", [])}
        moved2 = {m["from"]: m["to"] for m in body["query"].get("redirects", [])}
        found = {p["title"]: p for p in body["query"]["pages"] if not p.get("missing") and not p.get("invalid")}
        for title in body["titles_asked"]:
            asked.add(title)
            final = moved.get(title, title)
            final = moved2.get(final, final)
            if final in found:
                page = found[final]
                pages[title] = (final, page["revisions"][0]["revid"], page["revisions"][0]["slots"]["main"]["content"])
    return pages, asked


STATE_WORDS = {"AN": ["Andaman"], "DD": ["Dadra and Nagar Haveli", "Daman", "Diu"], "PY": ["Puducherry", "Pondicherry"],
               "UK": ["Uttarakhand", "Uttaranchal"]}
RENAMED = {  # (state code, district key on a saved page) -> Pulse district key, for other spellings and new names
    ("AP", "nellore"): "sri potti sriramulu nellore", ("AP", "anantapur"): "ananthapuramu",
    ("AP", "anantapuramu"): "ananthapuramu", ("AP", "sri sathya sai"): "sri sathyasai",
    ("AP", "konaseema"): "dr br ambedkar konaseema", ("AP", "kadapa"): "ysr kadapa", ("AP", "anakapalle"): "anakapalli",
    ("AS", "karimganj"): "sribhumi", ("BR", "east champaran"): "purbi champaran",
    ("BR", "west champaran"): "pashchim champaran", ("CG", "kanker"): "north bastar kanker",
    ("CG", "baloda bazar"): "balodabazar bhatapara", ("GJ", "panchmahal"): "panchmahals", ("GJ", "mehsana"): "mahesana",
    ("GJ", "dang"): "dangs", ("GJ", "chhota udaipur"): "chhotaudepur", ("GJ", "devbhoomi dwarka"): "devbhumi dwarka",
    ("HP", "lahul and spiti"): "lahaul and spiti", ("HR", "gurgaon"): "gurugram",
    ("KA", "bangalore urban"): "bengaluru urban", ("KA", "bangalore rural"): "bengaluru rural",
    ("KA", "tumkur"): "tumakuru", ("KA", "tumkuru"): "tumakuru", ("KA", "chikmagalur"): "chikkamagaluru",
    ("KA", "bagalkot"): "bagalkote", ("KA", "shimoga"): "shivamogga", ("KA", "bijapur"): "vijayapura",
    ("KA", "mysore"): "mysuru", ("KL", "kasaragod"): "kasargod", ("KL", "eranakulam"): "ernakulam",
    ("MH", "aurangabad"): "chhatrapati sambhaji nagar", ("MH", "ahmednagar"): "ahilyanagar",
    ("MH", "mumbai city"): "mumbai", ("PB", "firozpur"): "ferozepur",
    ("PB", "nawanshahr"): "shaheed bhagat singh nagar", ("PB", "shahid bhagat singh nagar"): "shaheed bhagat singh nagar",
    ("PB", "muktsar"): "sri muktsar sahib", ("PB", "sahibzada ajit singh nagar"): "sas nagar", ("PB", "mohali"): "sas nagar",
    ("PY", "pondicherry"): "puducherry", ("RJ", "didwana kuchaman"): "deedwana kuchaman",
    ("RJ", "ganganagar"): "sri ganganagar", ("RJ", "salumbar"): "salumber", ("TN", "kanyakumari"): "kanniyakumari",
    ("TN", "tiruchirapalli"): "tiruchirappalli", ("TN", "nilgiris"): "the nilgiris", ("TN", "thiruppur"): "tiruppur",
    ("TN", "kanchipuram"): "kancheepuram", ("TN", "thiruvallur"): "tiruvallur",
    ("UP", "gautam buddha nagar"): "gautambuddha nagar", ("UP", "baghpat"): "bagpat",
    ("WB", "east medinipur"): "purba medinipur", ("WB", "midnapore east"): "purba medinipur",
    ("WB", "north dinajpur"): "uttar dinajpur", ("AP", "vishakhapatnam"): "visakhapatnam", ("BR", "purnia"): "purnea",
    ("CG", "koriya"): "korea", ("CG", "balrampur"): "balrampur ramanujganj", ("GJ", "kutch"): "kachchh",
    ("HR", "mewat"): "nuh", ("JH", "hazaribagh"): "hazaribag", ("JH", "sahebganj"): "sahibganj",
    ("JK", "bandipora"): "bandipore", ("KA", "chikkaballapura"): "chikkaballapur",
    ("KA", "chamarajanagara"): "chamarajanagar", ("KA", "yadgir"): "yadgiri", ("TN", "tirupattur"): "tirupathur",
    ("TN", "thiruvannamalai"): "tiruvannamalai", ("TR", "sipahijala"): "sepahijala", ("UP", "badaun"): "budaun",
    # renamed in 2025; data/boundaries/raw/wikipedia/List_of_districts_of_Karnataka.wiki and the district crosswalk
    ("KA", "ramanagara"): "bengaluru south", ("KA", "bengaluru north"): "bengaluru rural",
    ("AP", "dr b r ambedkar konaseema"): "dr br ambedkar konaseema",
    ("MP", "hoshangabad"): "narmadapuram",  # renamed in 2022; data/boundaries/india_district_crosswalk.csv
}


def page_districts(code, title, text):
    """District names a saved page gives for a place in the state `code`, and where on the page they stand.

    None if the page is a list of namesakes or is about a place elsewhere. The infobox is read first, then a
    title that is itself a district; a district linked in the opening text is the weakest reading and is marked.
    """
    if re.search(r"may refer to|\{\{\s*(disambiguation|geodis|place name disambiguation|dab|hndis)", text, re.I):
        return None
    text = re.sub(r"<ref[^>]*?/>|<ref.*?</ref>|<!--.*?-->", " ", text, flags=re.S)
    states = STATE_WORDS.get(code, [STATES[code]])
    field = {(kind, n): value for kind, n, value in re.findall(
        r"^\s*\|\s*subdivision_(type|name)(\d*)\s*=(.*?)(?=^\s*\|\s*\w+\s*=|^\s*\}\}\s*$|\Z)", text, flags=re.M | re.S)}
    shown = {k: re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", value) for k, value in field.items()}
    box_state = [field.get(("name", n), "") for (kind, n), value in shown.items()
                 if kind == "type" and re.search(r"state|union territory", value, re.I)]
    if not any(s.lower() in " ".join(box_state or [text]).lower() for s in states):
        return None
    for (kind, n), value in sorted(shown.items()):
        if kind == "type" and re.search(r"district", value, re.I) and not re.search(r"sub-?\s?district", value, re.I):
            name = field.get(("name", n), "")
            # a link is read by its target and, where that is an older page name, by the name it shows
            found = [target.strip() + "|" + (label or target).strip()
                     for target, label in re.findall(r"\[\[([^\]|#]+)(?:\|([^\]]*))?\]\]", name)]
            found = found or [re.sub(r"\{\{[^{}]*\}\}|'+|<[^>]*>", " ", name).strip()]
            seat = re.findall(r"headquarters of (?:the )?(?:newly formed )?\[\[([^\]|#]+)", text)
            if len(found) > 1 and seat and any(f.split("|")[0] == seat[0].strip() for f in found):
                return [seat[0].strip()], "infobox lists several, opening text names it the seat of this one"
            if any(found):
                return [f for f in found if f], "infobox"
    if re.search(r"\bdistrict(,|$)", title, re.I):
        return [title], "title"
    prose = re.findall(r"\[\[([^\]|#]*\bdistricts?\b[^\]|#]*)", text, flags=re.I)
    prose = [p for p in prose if not re.match(r"\s*(List of|Category:|File:)", p, re.I) and not p.lower().startswith("district")]
    return prose[:1], "opening text"


def to_label(code, name, labels):
    """Pulse label of a district name within a state; `target|shown` tries a link's text, then its target."""
    for part in name.split("|")[::-1]:
        key = place_key(part)
        key = RENAMED.get((code, key), key)
        if key in labels[state_key(STATES[code])]:
            return labels[state_key(STATES[code])][key]


def cell_districts(code, district_cells, labels):
    """Pulse districts that the district cells of a list row name: linked pages, `X district` phrases, whole cells."""
    found = set()
    for text, links, whole in district_cells:  # of the location cell only the phrases count
        for name in links + [text] * whole:
            found.add(to_label(code, name, labels))
        for phrase in re.findall(r"((?:[A-Z0-9][\w.'–-]*\s+){1,4})[Dd]istrict", text):
            words = phrase.split()
            found.add(next((to_label(code, " ".join(words[i:]), labels) for i in range(len(words))
                            if to_label(code, " ".join(words[i:]), labels)), None))
    return sorted(found - {None})


def resolve(office, rows, labels, pages):
    """Method, district, source and note for every office."""
    out = []
    for o in office.itertuples():
        key = (o.State, o.RTO)
        if key in HELD:
            out.append(("unresolved", "", "", HELD[key]))
            continue
        if len(labels[o.state]) == 1:
            out.append(("name", next(iter(labels[o.state].values())), "", "the territory is a single Pulse district"))
            continue
        if o.named:
            out.append(("name", o.named, "", ""))
            continue
        listed = cell_districts(o.State, [c for i in o.rows for c in rows.district_cells[i]], labels)
        towns = {}
        for title in o.titles:
            if title in pages:
                final, revision, text = pages[title]
                found, part = page_districts(o.State, final, text) or ([], "")
                found = {to_label(o.State, f, labels) for f in found}
                if (o.State, o.RTO) in TITLES and part == "title":  # a district page chosen by hand must fit the office
                    towns_named = [t for i in o.rows for t in rows.location_links[i]]
                    assert any(t in text for t in towns_named) or _similarity(
                        place_key(final), place_key(town_title(o.office_name))) >= 0.8, (o.office, final)
                if len(found) == 1 and None not in found:
                    final = f"{final} ({part})"
                    towns.setdefault(found.pop(), (final, PAGE_URL.format(quote(pages[title][0].replace(" ", "_")), revision)))
        hand = (o.State, o.RTO) in TITLES
        method = "list" if o.row_how == "code" and not hand else "alias"
        where = "its code" if o.row_how == "code" else "a row of the same name" if o.row_how else "no row"
        listed = [] if hand and o.row_how == "code" and len(towns) == 1 else listed  # the row may be another office's
        if len(towns) == 1:
            (district, (final, url)), = towns.items()
            if listed == [district]:
                out.append((method, district, LIST_URL, f"list ({where}) and the page of {final} agree"))
            elif len(listed) == 1:
                out.append((method, district, url, f"page of {final}; the list ({where}) names {listed[0]}"))
            else:
                out.append((method, district, url, f"page of {final}" + (", chosen by hand for this office's town" if hand
                                                                         else f", the town the list gives ({where})" if o.rows else "")))
        elif len(listed) == 1 and not towns:
            out.append((method, listed[0], LIST_URL, f"list ({where})"))
        else:
            why = [f"list names {'; '.join(listed)}"] * (len(listed) > 0) + \
                  [f"town pages name {'; '.join(sorted(towns))}"] * (len(towns) > 0) or \
                  ["no row in the list and no page of that name" if not o.rows else "the list row gives no single district"]
            out.append(("unresolved", "", "", "; ".join(why)))
    return pd.DataFrame(out, columns=["method", "pulse_district", "source_url", "note"], index=office.index)


def main():
    d, office, rows, labels, titles = plan()
    pages, asked = saved_pages()
    assert set(titles) <= asked, "run fetch_vahan_districts.py: pages not yet saved for " + str(sorted(set(titles) - asked)[:5])
    office = pd.concat([office, resolve(office, rows, labels, pages)], axis=1)
    office["note"] = [f"{note}; earlier name in the file: {earlier}".lstrip("; ") if earlier else note
                      for note, earlier in zip(office.note, office.earlier_name)]
    assert office.method.isin(["name", "alias", "list", "unresolved"]).all() and len(office) == 1322
    assert (office.method.eq("unresolved") == office.pulse_district.eq("")).all()
    assert (office.method.isin(["alias", "list"]) == office.source_url.ne("")).all()
    pulse = pulse_districts()
    assert set(zip(office.state, office.pulse_district)) - {(s, "") for s in office.state} <= set(zip(pulse.state, pulse.district))
    columns = ["state", "office", "office_name", "pulse_district", "method", "source_url", "note", "registrations_2025"]
    save("vahan_registrations", "office_district.csv", office[columns], ["state", "office"])

    solved = office[office.method.ne("unresolved")].rename(columns={"pulse_district": "district"})
    d = d.merge(solved[["State", "RTO", "state", "district"]], on=["State", "RTO"]).rename(columns={"Year": "year", "Month": "month"})
    parts = {"offices": d[d.Metric.eq(CATEGORY)].groupby(KEYS).RTO.nunique()}
    for column, (metric, names) in GROUPS.items():
        part = d[d.Metric.eq(metric)]
        if names is not None:
            assert set(names) <= set(part.Name), column
            part = part[part.Name.isin(names)]
        parts[column] = part.groupby(KEYS).Count.sum()
    out = pd.DataFrame(parts).reset_index()
    out = out[out.registrations_total.notna()]  # a district-month enters when one of its offices reports the partition
    counts = list(GROUPS)
    out[counts + ["offices"]] = out[counts + ["offices"]].fillna(0).astype("int64")
    assert (out.registrations_two_wheeler <= out.registrations_total).all() and out.offices.ge(1).all()
    state = pd.read_csv(FOLDER / "state_month.csv")
    both = out.groupby(["state", "year", "month"])[counts].sum().join(state.set_index(["state", "year", "month"])[counts], rsuffix="_state")
    assert (both.registrations_total <= both.registrations_total_state).all()  # never more than the state table
    save("vahan_registrations", "district_month.csv", out[KEYS + counts + ["offices"]], KEYS)

    cover = []
    for name, group in pulse.groupby("state"):
        mine = office[office.state.eq(name)]
        have = set(solved[solved.state.eq(name)].district)
        without = sorted(set(group.district) - have)
        total = mine.registrations_2025.sum()
        cover.append({"state": name, "in_source": len(mine) > 0, "offices_total": len(mine),
                      "offices_resolved": int(mine.method.ne("unresolved").sum()),
                      "offices_by_name": int(mine.method.eq("name").sum()), "offices_by_list": int(mine.method.eq("list").sum()),
                      "offices_by_alias": int(mine.method.eq("alias").sum()),
                      "share_2025_registrations_resolved": round(mine.registrations_2025[mine.method.ne("unresolved")].sum() / total, 4) if total else None,
                      "pulse_districts": len(group), "pulse_districts_with_office": len(have),
                      "pulse_districts_without_office": len(without), "districts_without_office": "; ".join(without)})
    cover = pd.DataFrame(cover)
    save("vahan_registrations", "district_coverage.csv", cover, ["state"])
    known = office[office.method.ne("unresolved")]
    print(office.method.value_counts().to_dict(), "| share of 2025 registrations resolved:",
          round(known.registrations_2025.sum() / office.registrations_2025.sum(), 4))
    print("district-months:", len(out), "| districts:", out[["state", "district"]].drop_duplicates().shape[0],
          "| Pulse districts in covered states without an office:", int(cover.pulse_districts_without_office[cover.in_source].sum()))
    print(cover[cover.in_source].sort_values("share_2025_registrations_resolved").head(6)
          [["state", "offices_total", "offices_resolved", "share_2025_registrations_resolved"]].to_string(index=False))


if __name__ == "__main__":
    main()
