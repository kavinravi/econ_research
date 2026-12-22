"""Wikipedia page views of the places in each district: which articles, and their monthly views.

Three steps, each reading only files under `data/` (nothing is downloaded here, and nothing is imported
from the repository, so run it as `python -I prepare_wikipedia_pageviews.py <step>` from `analysis/`):

  candidates  reads the Wikipedia table dumps in `raw/dumps/` and writes `candidates.csv`: for every Pulse
              district its own article and the headquarters named in Wikipedia's list of districts, and for
              every district polygon the twelve most widely translated articles about places whose
              coordinates lie inside it. Also `redirects.csv`, the other titles that lead to those articles.
  articles    reads `candidates.csv` and the Wikidata records in `raw/entities/` and writes `articles.csv`:
              the district article, the headquarters (Wikidata's "capital" of the district where it has
              one), and up to six destinations per polygon, with the order in which views are fetched.
  tables      reads `articles.csv` and the page-view replies in `raw/pageviews/` and writes
              `article_month.csv`, `district_month.csv`, `district_quarter.csv` and `coverage.csv`.

`fetch_wikipedia_pageviews.py` does the downloading between the steps. See data/wikipedia_pageviews/README.md.
"""

import bz2
import difflib
import functools
import gzip
import hashlib
import html
import json
import pathlib
import re
import sys
import urllib.parse

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"
FOLDER = DATA / "wikipedia_pageviews"
RAW = FOLDER / "raw"
DUMPS = RAW / "dumps"
DUMP = "20261201"                    # the monthly table dumps of 1 December 2026
BOX = (6.0, 37.5, 68.0, 97.5)       # south, north, west, east: India with a margin
FIRST_MONTH = "2015-07"             # the page-view series begins on 1 July 2015
CANDIDATES = 12                     # places looked at per polygon, most widely translated first
DESTINATIONS = 6                    # destinations kept per polygon
CLOSE = 0.70                        # least similarity (0 to 1) for pairing a Pulse name with a differently spelled name in Wikipedia's list
NEAR = 0.3                          # degrees (about 30 km): how far outside its polygon a district's or headquarters' article may be placed
FIXED_FROM = "2017-07"              # an article is in the fixed set if it has views in every month from here on (two quarters before Pulse begins)
RECENT_PAGE = 45_000_000            # page ids above this were issued from about 2015 on (ids rise with time; not a dated record)

# Wikipedia namespaces that the article dump also lists; their pages are not articles.
NAMESPACES = ("Talk:", "User:", "Wikipedia:", "File:", "MediaWiki:", "Template:", "Help:", "Category:", "Portal:", "Draft:", "TimedText:", "Module:", "Book:", "Education Program:", "Gadget:", "Topic:")

# Kinds of coordinates (the `type:` an editor gave) that are not a place a visitor goes to see.
NOT_A_DESTINATION_TYPE = {"railwaystation", "airport", "edu", "adm1st", "adm2nd", "adm3rd", "adm4th", "adm2", "dist", "event", "river", "country", "school", "education", "hospital",
                          "busstation", "mil", "government", "office", "industrial", "orzg", "satellite"}
# Words in a title that mark an article as something other than a place to visit: transport, schools and
# hospitals, administrative units, constituencies, rivers and canals, industry, events and organisations.
NOT_A_DESTINATION_WORDS = re.compile(
    r"^\d{4}\b|\b(?:railway|railways|junction|metro|airport|airfield|air force|airbase|aerodrome|station|bus stand|terminus|highway|expressway|road|bridge|flyover|tunnel|port|harbour|"
    r"university|college|institute|institution|school|academy|vidyalaya|vidyapeeth|polytechnic|campus|hospital|medical|"
    r"district|division|subdivision|taluk|taluka|tehsil|tahsil|mandal|block|circle|constituency|assembly|lok sabha|vidhan sabha|municipality|municipal|corporation|panchayat|"
    r"cantonment|zone|ward|river|canal|basin|"
    r"dam|barrage|reservoir|power|thermal|nuclear|atomic|hydroelectric|refinery|plant|steel|mine|mines|mining|colliery|coalfield|factory|mill|mills|industrial|"
    r"company|limited|ltd|bank|stadium|ground|club|f\.c\.|election|battle|siege|massacre|riots?|earthquake|flood|floods|cyclone|accident|derailment|crash|attack|bombing|"
    r"kingdom|dynasty|state|estate|zamindari|principality|agency|diocese|archdiocese|eparchy|language|people|tribe|cuisine|list of|history of|geography of|economy of|tourism in|"
    r"transport in|education in|culture of|demographics of|treaty|sultanate|empire|legislative)\b", re.I)

# What a place is, from the English names of its Wikidata classes ("instance of"). Each class name is tested by
# itself. A place is kept as a destination when at least one of its classes is of a kind listed in KINDS and none
# matches NOT_A_DESTINATION_CLASS. Administrative units below the district (tehsil, mandal, block) count neither
# way, so a town whose record is also a mandal is kept and a bare mandal is not.
SETTLEMENT = r"city|cities|town|village|settlement|municipal|panchayat|notified area|township|neighbou?rhood|suburb|locality|urban area|metropolis|megacity|capital|cantonment|planned community|intentional community"
KINDS = [("hill station or resort", r"hill station|resort|tourist|ski\b"),
         ("religious site", r"temple|mandir|mosque|masjid|church|cathedral|basilica|gurdwara|monastery|gompa|shrine|dargah|pilgrim|stupa|vihara|matha?\b|ashram|satra|gopuram|synagogue|religious|holy"),
         ("fort, palace or monument", r"fort|palace|monument|mausoleum|tomb|memorial|archaeolog|ruins|heritage|historic site|castle|haveli|stepwell|cave|rock shelter|grotto|rock-cut|tower|minaret|column|statue|sculpture|museum|observatory|pavilion|architectural"),
         ("park or protected area", r"national park|sanctuary|wildlife|reserve|protected area|zoo|botanical|garden|park\b|wetland|ramsar"),
         ("natural feature", r"mountain|hill\b|hills\b|peak|summit|pass\b|glacier|valley|lake|waterfall|beach|island|archipelago|lagoon|backwater|spring|crater|volcano|cape\b"),
         ("city or town", SETTLEMENT)]
DESTINATION_CLASS = re.compile("|".join(pattern for _, pattern in KINDS), re.I)
# Not a place a visitor goes to see, or far larger than a district: transport and institutions, rivers, whole states
# and regions, mountain ranges and deserts, former states, events, organisations.
NOT_A_DESTINATION_CLASS = re.compile(
    r"railway|metro station|airport|air base|airfield|spaceport|moonport|space agency|launch service|road$|highway|bridge|checkpoint|"
    r"university|college|school|institute|madrasa|hospital|research|organi[sz]ation|agency|company|enterprise|business$|exchange|studio|club|newspaper|film|"
    r"^river$|^stream$|^canal$|tributary|^dam$|power station|power plant|"
    r"^state of india$|union territory|^district|^division|province|presidency|^territory$|disputed territory|limited recognition|princely state|historical country|former country|"
    r"former administrative territorial entity|zamindari|constituency|"
    r"region|hotspot|mountain range|^plateau$|^desert$|^coast$|igneous|^trap$|peninsula|"
    r"battle|conflict|rebellion|earthquake|explosion|^fire$|accident|bombing|assassination|military operation|displacement|^meeting$|election|^event|"
    r"^human$|family|ethnic|language|noble title|^age$|^stage$|^group$|^collection$|legislature|parliament|upper house|lower house|"
    r"particular church|catholic churches|archiepiscopal|religious movement|diocese|eparchy|disambiguation", re.I)


def destination(names):
    """Do an item's class names make it a place to visit?"""
    return any(DESTINATION_CLASS.search(n) for n in names) and not any(NOT_A_DESTINATION_CLASS.search(n) for n in names)


DIRECTIONS = {"purbi": "east", "purba": "east", "pashchim": "west", "paschim": "west", "pashchimi": "west", "uttar": "north", "dakshin": "south"}  # Pulse and Wikipedia mix Hindi and English
STATE_OF_SECTION = {"andaman and nicobar": "andaman and nicobar islands", "national capital territory of delhi": "delhi"}
SECTION = re.compile(r"^===\s*(.+?)\s*\(([A-Z]{2})\)\s*===\s*$")
LINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
TEXT = rb"'((?:[^'\\]|\\.)*)'"


def unescape(raw):
    """A string as MariaDB wrote it in a dump, back to text."""
    return re.sub(rb"\\(.)", lambda m: {b"0": b"\0", b"n": b"\n", b"r": b"\r", b"Z": b"\x1a"}.get(m.group(1), m.group(1)), raw).decode("utf-8", "replace")


def tuples(name):
    """The data lines of a table dump: one row of the table on each."""
    with gzip.open(DUMPS / name, "rb") as lines:
        for line in lines:
            if line.startswith(b"("):
                yield line


def key(name):
    """A district name reduced to what should agree between Pulse and Wikipedia."""
    name = name.lower().replace("&", " and ")
    name = re.sub(r"\(.*?\)|,.*$", " ", name)
    name = re.sub(r"\bdistrict\b", " ", name)
    name = re.sub(r"\b24\b", "twenty four", name)
    words = [DIRECTIONS.get(w, w) for w in re.sub(r"[^a-z0-9]+", " ", name).split()]
    if len(words) > 1 and words[-1] == "delhi" and words[0] != "new":  # Wikipedia's "East Delhi" is Pulse's "east district"
        words = words[:-1]
    return " ".join(words)


def view_file(project, title):
    """Where the page-view reply for a title is kept under raw/."""
    name = urllib.parse.quote(title.replace(" ", "_"), safe="(),'")
    if len(name) > 120:
        name = name[:120] + "~" + hashlib.sha1(title.encode()).hexdigest()[:10]
    return RAW / "pageviews" / project / f"{name}.json"


def entity_file(item):
    return RAW / "entities" / f"{item}.json.gz"


@functools.lru_cache(maxsize=None)
def _record(item):
    found = json.loads(gzip.decompress(entity_file(item).read_bytes()))["entities"]
    if not found:
        return {"label": None, "english": None, "hindi": None, "sitelinks": 0, "classes": [], "capitals": [], "located_in": [], "latitude": None, "longitude": None}
    e = next(iter(found.values()))  # a merged item answers under its new id

    def values(prop, current=False):
        claims = [c for c in e.get("claims", {}).get(prop, []) if c.get("rank") != "deprecated" and c["mainsnak"].get("snaktype") == "value"]
        if current:  # leave out a statement with an end date, and prefer one ranked "preferred"
            claims = [c for c in claims if "P582" not in c.get("qualifiers", {})]
            claims = [c for c in claims if c.get("rank") == "preferred"] or claims
        return [c["mainsnak"]["datavalue"]["value"] for c in claims]

    point = (values("P625") or [{}])[0]
    links = e.get("sitelinks", {})
    return {"label": e.get("labels", {}).get("en", {}).get("value"), "english": links.get("enwiki", {}).get("title"), "hindi": links.get("hiwiki", {}).get("title"), "sitelinks": len(links),
            "classes": [v["id"] for v in values("P31")], "capitals": [v["id"] for v in values("P36", current=True)], "located_in": [v["id"] for v in values("P131")],
            "latitude": point.get("latitude"), "longitude": point.get("longitude")}


def entity(item):
    """What is used of an item's Wikidata record, or None if the record has not been fetched."""
    return _record(item) if isinstance(item, str) and entity_file(item).exists() else None


def capitals(record):
    return record["capitals"] if record else []


# ---------------------------------------------------------------------------------------
# Step 1: candidates
# ---------------------------------------------------------------------------------------

def polygons():
    """The district polygons Pulse districts are keyed to: one row per state and polygon name, with its shape."""
    features = json.loads((DATA / "boundaries" / "raw" / "geoBoundaries-IND-ADM2_simplified.geojson").read_text())["features"]
    shapes = [(f["properties"]["shapeName"], shape(f["geometry"]).buffer(0)) for f in features]
    pulse = pd.read_csv(DATA / "osm_lodging" / "district.csv")[["state", "district", "polygon_name"]]
    centre = pd.read_csv(DATA / "boundaries" / "pulse_district_centroids.csv")[["state", "district", "latitude", "longitude", "polygon_source"]]
    pulse = pulse.merge(centre, on=["state", "district"], how="left", validate="one_to_one")
    rows = []
    for (state, name), part in pulse.groupby(["state", "polygon_name"], sort=True):
        hits = [i for i, (n, _) in enumerate(shapes) if n == name]
        if len(hits) > 1:  # seven names are borne by two polygons in different states: take the one its own district's centre lies in
            own = part[part.polygon_source.eq("own")].iloc[0]
            hits = [min(hits, key=lambda i: shapes[i][1].distance(shapely.Point(own.longitude, own.latitude)))]
        assert len(hits) == 1, (state, name)
        rows.append({"state": state, "polygon_name": name, "feature": hits[0], "geometry": shapes[hits[0]][1]})
    out = pd.DataFrame(rows)
    assert out.feature.is_unique and len(out) == 734
    return out, pulse


def listed():
    """Wikipedia's list of districts as saved in data/boundaries: state, the district's link and the headquarters' link."""
    text = (DATA / "boundaries" / "raw" / "wikipedia" / "List_of_districts_in_India.wiki").read_text(encoding="utf-8")
    state, cells, rows = None, [], []

    def flush():
        if state and len(cells) >= 4 and LINK.search(cells[2]):
            hq = LINK.search(cells[3])
            rows.append({"state": state, "listed_title": LINK.search(cells[2]).group(1).strip(), "listed_label": (LINK.search(cells[2]).group(2) or "").strip(),
                         "listed_headquarters": hq.group(1).strip() if hq else None})

    for line in text[text.index("== States =="):].splitlines():
        section = SECTION.match(line)
        if section:
            flush()
            name = section.group(1).lower()
            state, cells = STATE_OF_SECTION.get(name, name), []
        elif line.startswith("|-") or line.startswith("|}") or line.startswith("=="):
            flush()
            cells = []
            if line.startswith("==") and not section:
                state = None
        elif line.startswith("|"):
            cells += [c.strip() for c in line[1:].split("||")]
    return pd.DataFrame(rows).drop_duplicates(["state", "listed_title"], ignore_index=True)


def match_list(pulse, rows):
    """Pair each Pulse district with a row of Wikipedia's list in the same state.

    The same name first; then, for a district with a polygon of its own, the name the polygon bears (an
    older official spelling); then the closest spelling to either, if it is close enough and has no rival.
    """
    out = []
    for state, part in pulse.groupby("state"):
        there = rows[rows.state.eq(state)].reset_index(drop=True)
        names = [{key(r.listed_title), key(r.listed_label)} - {""} for r in there.itertuples()]
        free = set(range(len(there)))
        own = {r.district: {key(r.district)} | ({key(r.polygon_name)} if r.polygon_source == "own" else set()) for r in part.itertuples()}
        todo = list(part.district)
        for how, pick in (("same name", lambda d: {key(d)}), ("same name as the district's polygon", lambda d: own[d])):
            for district in list(todo):
                same = [i for i in free if pick(district) & names[i]]
                if len(same) == 1:
                    free.discard(same[0])
                    todo.remove(district)
                    out.append({"state": state, "district": district, **there.loc[same[0]].drop("state").to_dict(), "list_match": how})
        for district in list(todo):  # the list's name is some of the words of the Pulse name ("Kanker" in "north bastar kanker"), and of no other
            part_of = [i for i in free if any(set(n.split()) <= set(a.split()) for a in own[district] for n in names[i])]
            if len(part_of) == 1 and sum(any(set(n.split()) <= set(a.split()) for a in own[d] for n in names[part_of[0]]) for d in todo) == 1:
                free.discard(part_of[0])
                todo.remove(district)
                out.append({"state": state, "district": district, **there.loc[part_of[0]].drop("state").to_dict(), "list_match": "the list's name is part of the Pulse name"})
        scores = sorted(((max(difflib.SequenceMatcher(None, a, n).ratio() for a in own[d] for n in names[i]), d, i) for d in todo for i in free), reverse=True)
        used = set()
        for score, district, i in scores:
            if score < CLOSE or district in used or i not in free:
                continue
            if [s for s, d, j in scores if (d == district) != (j == i) and d not in used and j in free and s > score - 0.05]:
                continue  # another pairing is nearly as close: leave both unpaired
            used.add(district)
            free.discard(i)
            out.append({"state": state, "district": district, **there.loc[i].drop("state").to_dict(), "list_match": f"close spelling ({score:.2f})"})
    return pulse[["state", "district", "polygon_name", "polygon_source"]].merge(pd.DataFrame(out), on=["state", "district"], how="left", validate="one_to_one")


def page_index(wiki):
    """Page id and title of every page listed in the wiki's article dump."""
    ids, titles = [], []
    with bz2.open(DUMPS / f"{wiki}-{DUMP}-pages-articles-multistream-index.txt.bz2", "rt", encoding="utf-8") as lines:
        for line in lines:
            _, page, title = line.rstrip("\n").split(":", 2)
            ids.append(int(page))
            titles.append(html.unescape(title) if "&" in title else title)
    return pd.DataFrame({"page_id": np.array(ids, np.int64), "title": pd.array(titles, dtype="string")})


def redirect_table(wiki):
    """Redirects between articles: the redirecting page's id and the title it leads to."""
    row = re.compile(rb"\((\d+),0," + TEXT + rb",(?:''|NULL),")
    ids, targets = [], []
    for line in tuples(f"{wiki}-{DUMP}-redirect.sql.gz"):
        m = row.match(line)
        if m:
            ids.append(int(m.group(1)))
            targets.append(unescape(m.group(2)).replace("_", " "))
    return pd.DataFrame({"page_id": np.array(ids, np.int64), "target": pd.array(targets, dtype="string")})


def coordinates():
    """Articles' main coordinates inside the box round India: page id, latitude, longitude and the kind the editor gave."""
    row = re.compile(rb"\(\d+,(\d+),'earth',1,(-?[\d.]+),(-?[\d.]+),(?:NULL|-?\d+),(?:NULL|" + TEXT + rb"),")
    rows = []
    for line in tuples(f"enwiki-{DUMP}-geo_tags.sql.gz"):
        m = row.match(line)
        if m:
            lat, lon = float(m.group(2)), float(m.group(3))
            if BOX[0] <= lat <= BOX[1] and BOX[2] <= lon <= BOX[3]:
                rows.append((int(m.group(1)), lat, lon, unescape(m.group(4) or b"").lower()))
    return pd.DataFrame(rows, columns=["page_id", "latitude", "longitude", "coordinate_type"]).drop_duplicates("page_id")


def page_properties(wanted):
    """Wikidata id of each wanted page, and the ids of wanted pages that are disambiguation pages."""
    item, ambiguous = {}, set()
    row = re.compile(rb"\((\d+),'(wikibase_item|disambiguation)'," + TEXT)
    for line in tuples(f"enwiki-{DUMP}-page_props.sql.gz"):
        if b"'wikibase_item'" in line or b"'disambiguation'" in line:
            m = row.match(line)
            if m and int(m.group(1)) in wanted:
                if m.group(2) == b"disambiguation":
                    ambiguous.add(int(m.group(1)))
                else:
                    item[int(m.group(1))] = m.group(3).decode()
    return item, ambiguous


def language_links(wanted):
    """For each wanted page: in how many other language editions it has an article, and its Hindi title."""
    count, hindi = {}, {}
    hi = re.compile(rb"\(\d+,'hi'," + TEXT)
    for line in tuples(f"enwiki-{DUMP}-langlinks.sql.gz"):
        page = int(line[1:line.index(b",")])
        if page in wanted:
            count[page] = count.get(page, 0) + 1
            m = hi.match(line)
            if m and m.group(1):
                hindi[page] = unescape(m.group(1))
    return count, hindi


def candidates():
    shapes, pulse = polygons()
    print("reading the dumps ...", flush=True)
    pages = page_index("enwiki")
    redirect = redirect_table("enwiki")
    points = coordinates()
    print(f"{len(pages):,} pages, {len(redirect):,} redirects between articles, {len(points):,} articles with coordinates in the box", flush=True)
    is_redirect = pages.page_id.isin(redirect.page_id)
    articles = pages[~is_redirect & ~pages.title.str.startswith(NAMESPACES)]
    title_of = pages.set_index("page_id").title
    target_id = redirect.merge(articles.rename(columns={"page_id": "target_id", "title": "target"}), on="target")  # redirecting page -> the article it leads to
    resolve = pd.concat([articles.assign(target_id=articles.page_id, via_redirect=False)[["title", "target_id", "via_redirect"]],
                         target_id.assign(title=target_id.page_id.map(title_of), via_redirect=True)[["title", "target_id", "via_redirect"]]], ignore_index=True)

    # Which polygon holds each article's coordinates.
    tree = shapely.STRtree(shapely.points(points.longitude.to_numpy(), points.latitude.to_numpy()))
    geometry, point = tree.query(np.asarray(shapes.geometry), predicate="intersects")
    order = np.lexsort((geometry, point))
    geometry, point = geometry[order], point[order]
    first = np.r_[True, point[1:] != point[:-1]]
    points["polygon"] = -1
    points.iloc[point[first], points.columns.get_loc("polygon")] = geometry[first]
    where = points.set_index("page_id")

    def near(page, polygon):
        """True, False or None (no coordinates): does the article's point lie in the polygon or within NEAR degrees of it?"""
        if page not in where.index:
            return None
        return bool(shapes.geometry[polygon].distance(shapely.Point(where.longitude[page], where.latitude[page])) <= NEAR)

    # District articles and headquarters: the list first, then titles spelled as Pulse or the polygon spells the name.
    number = {(s, n): i for i, (s, n) in enumerate(zip(shapes.state, shapes.polygon_name))}
    seeds = match_list(pulse, listed())

    def spellings(r):
        plain = [r.district.replace(" district", "")] + ([re.sub(r"\(.*?\)", "", r.polygon_name).strip()] if r.polygon_source == "own" else [])
        return list(dict.fromkeys(plain))

    wanted_lower = set()
    for r in seeds.itertuples():
        for plain in spellings(r):
            wanted_lower.update(t.lower() for t in (f"{plain} district, {r.state}", f"{plain} district", f"{plain}, {r.state}", plain))
        wanted_lower.update(t.lower() for t in (r.listed_title, r.listed_headquarters) if isinstance(t, str))
    lookup = resolve.assign(lower=resolve.title.str.lower())
    by_lower = {k: v for k, v in lookup[lookup.lower.isin(wanted_lower)].groupby("lower")}

    def find(title, exact=True):
        """The article a title leads to, as (page id, reached through a redirect), or None. Capitals may differ only if `exact` is off."""
        hits = by_lower.get(title.lower())
        if hits is None:
            return None
        same = hits[hits.title.eq(title)]
        if len(same) == 0 and exact:
            return None
        hit = (same if len(same) else hits).iloc[0]
        return int(hit.target_id), bool(hit.via_redirect)

    rows = []
    for r in seeds.itertuples():
        polygon, district_page = number[(r.state, r.polygon_name)], None
        tries = [(r.listed_title, f"Wikipedia's list of districts, {r.list_match}", True)] if isinstance(r.listed_title, str) else []
        for plain in spellings(r):
            tries += [(f"{plain} district, {r.state}", "title spelled as Pulse or its polygon spells it, with the state", False), (f"{plain} district", "title spelled as Pulse or its polygon spells it", False)]
        for title, how, listed_row in tries:
            hit = find(title, listed_row)
            placed = near(hit[0], polygon) if hit else None
            if hit is None or (placed is False and not listed_row):  # a guessed title must not point somewhere else; Wikipedia's own list is trusted
                continue
            district_page = hit[0]
            rows.append({"state": r.state, "district": r.district, "polygon_name": r.polygon_name, "role": "district", "page_id": hit[0], "how_chosen": how, "asked_title": title, "via_redirect": hit[1],
                         "placed": {True: "in or near the polygon", False: "far from the polygon", None: "no coordinates"}[placed]})
            break
        tries = [(r.listed_headquarters, "headquarters (listed)", "headquarters in Wikipedia's list of districts", True)] if isinstance(r.listed_headquarters, str) else []
        for plain in spellings(r):
            tries += [(f"{plain}, {r.state}", "headquarters (same name)", "town with the district's name, with the state", False), (plain, "headquarters (same name)", "town with the district's name", False)]
        seen = {district_page}
        for title, role, how, listed_row in tries:
            hit = find(title, listed_row)
            if hit is None or hit[0] in seen:
                continue
            seen.add(hit[0])
            placed = near(hit[0], polygon)
            rows.append({"state": r.state, "district": r.district, "polygon_name": r.polygon_name, "role": role, "page_id": hit[0], "how_chosen": how, "asked_title": title, "via_redirect": hit[1],
                         "placed": {True: "in or near the polygon", False: "far from the polygon", None: "no coordinates"}[placed]})
    seeded = pd.DataFrame(rows)

    # Places inside each polygon, most widely translated first.
    inside = points[points.polygon.ge(0) & points.page_id.isin(articles.page_id)].copy()
    inside["title"] = inside.page_id.map(title_of)
    wanted = set(inside.page_id) | set(seeded.page_id)
    item, ambiguous = page_properties(wanted)
    links, hindi = language_links(wanted)
    inside["languages"] = inside.page_id.map(links).fillna(0).astype(int)
    seed_pages = set(seeded[seeded.role.eq("district")].page_id)
    drop = inside.coordinate_type.str.split(":").str[0].isin(NOT_A_DESTINATION_TYPE) | inside.title.str.contains(NOT_A_DESTINATION_WORDS) | inside.page_id.isin(ambiguous) | inside.page_id.isin(seed_pages)
    print(f"{len(inside):,} articles with coordinates in a district polygon; {int(drop.sum()):,} set aside by kind of coordinates or a word in the title", flush=True)
    places = inside[~drop].sort_values(["polygon", "languages", "page_id"], ascending=[True, False, True])
    places["candidate_rank"] = places.groupby("polygon").cumcount() + 1
    places = places[places.candidate_rank.le(CANDIDATES)]
    places = places.assign(state=shapes.state.to_numpy()[places.polygon], polygon_name=shapes.polygon_name.to_numpy()[places.polygon], district="", role="place", placed="in the polygon",
                           how_chosen="coordinates inside the polygon; ranked by number of language editions", asked_title=places.title, via_redirect=False)

    out = pd.concat([seeded, places[["state", "district", "polygon_name", "role", "page_id", "how_chosen", "asked_title", "via_redirect", "candidate_rank", "placed"]]], ignore_index=True)
    out["title"] = out.page_id.map(title_of)
    out["wikidata_id"] = out.page_id.map(item)
    out["languages"] = out.page_id.map(links).fillna(0).astype(int)
    out["hindi_title"] = out.page_id.map(hindi)
    out = out.merge(points[["page_id", "latitude", "longitude", "coordinate_type"]], on="page_id", how="left")
    out["disambiguation_page"] = out.page_id.isin(ambiguous)
    columns = ["state", "district", "polygon_name", "role", "candidate_rank", "page_id", "title", "wikidata_id", "languages", "hindi_title", "latitude", "longitude", "coordinate_type", "placed", "how_chosen", "asked_title", "via_redirect", "disambiguation_page"]
    out[columns].to_csv(FOLDER / "candidates.csv", index=False)

    # Other titles that lead to these articles: a page that was moved leaves its old title behind as one of them.
    others = target_id[target_id.target_id.isin(set(out.page_id))]
    others = pd.DataFrame({"page_id": others.target_id.to_numpy(), "title": others.target_id.map(title_of).to_numpy(), "redirect_page_id": others.page_id.to_numpy(), "redirect_title": others.page_id.map(title_of).to_numpy()})
    others.sort_values(["page_id", "redirect_page_id"]).to_csv(FOLDER / "redirects.csv", index=False)

    have = set(seeded[seeded.role.eq("district")].pipe(lambda x: x.state + "|" + x.district))
    missing = seeds[~(seeds.state + "|" + seeds.district).isin(have)]
    print(f"{len(seeds)} Pulse districts: {len(have)} with an article of their own; {len(places):,} places in {places.polygon.nunique()} polygons; {len(others):,} other titles lead to these articles")
    print(seeded.groupby(["role", "placed"]).size().to_string())
    print("no district article:", missing[["state", "district", "listed_title"]].to_string(index=False) if len(missing) else "none")
    return out


# ---------------------------------------------------------------------------------------
# Step 2: articles
# ---------------------------------------------------------------------------------------

PROJECTS = {"en": "en.wikipedia", "hi": "hi.wikipedia"}
TIER = {("headquarters", 0): 1, ("destination", 1): 2, ("district", 0): 3}   # then destination rank k in tier k + 2


def write(table, name):
    """Write a table whole or not at all: the fetch script reads `fetch_list.csv` while this script may be rewriting it."""
    part = FOLDER / (name + ".part")
    table.to_csv(part, index=False)
    part.replace(FOLDER / name)


def months():
    """Every month from July 2015 to the last full month before the newest page-view file was fetched."""
    files = list((RAW / "pageviews").glob("*/*.json"))
    last = pd.Timestamp.fromtimestamp(max(f.stat().st_mtime for f in files)).to_period("M") - 1 if files else pd.Timestamp.today().to_period("M") - 1
    return [str(m) for m in pd.period_range(FIRST_MONTH, last, freq="M")]


def series(project, title, index):
    """Monthly views of one title as fetched (zero in a month without any), or None if it has not been fetched."""
    path = view_file(project, title)
    if not isinstance(title, str) or not path.exists():
        return None
    items = json.loads(path.read_text(encoding="utf-8"))["items"]
    found = pd.Series({f"{i['timestamp'][:4]}-{i['timestamp'][4:6]}": float(i["views"]) for i in items}, dtype=float)
    return found.reindex(index).fillna(0.0)


def looks_moved(views, page_id):
    """Does a title's own series look like that of a page that was moved to this title after July 2015?

    Either nothing in the first six months on record although the page is older than the record, or a
    lasting step up: the middle value of six months at least four times that of the six months before,
    and at least 300 views a month higher.
    """
    v = views.to_numpy()
    if v[:6].sum() == 0:
        return bool(pd.notna(page_id) and page_id < RECENT_PAGE)
    for m in range(6, len(v) - 5):
        before, after = np.median(v[m - 6:m]), np.median(v[m:m + 6])
        if after >= 4 * before and after - before >= 300:
            return True
    return False


def articles():
    c = pd.read_csv(FOLDER / "candidates.csv")
    shapes, pulse = polygons()
    shape_of = {(s, n): g for s, n, g in zip(shapes.state, shapes.polygon_name, shapes.geometry)}
    known = c.dropna(subset=["wikidata_id"]).drop_duplicates("wikidata_id").set_index("wikidata_id")

    def labels(record):
        """English names of the classes an item is an instance of, or None while one of their records is still to be fetched."""
        found = [entity(k) for k in record["classes"]]
        return None if any(f is None for f in found) else [f["label"] or k for f, k in zip(found, record["classes"])]

    def placed(record, polygon, limit=NEAR):
        """Is Wikidata's own point for the item in or near the polygon? None when it has no point."""
        if record is None or record["latitude"] is None:
            return None
        return bool(polygon.distance(shapely.Point(record["longitude"], record["latitude"])) <= limit)

    def kind(names):
        return next((name for name, pattern in KINDS if any(re.search(pattern, n, re.I) for n in names)), "other place")

    districts_of = c[c.role.eq("district")].groupby(["state", "polygon_name"]).wikidata_id.agg(set).to_dict()

    def row(state, district, polygon_name, role, rank, item, record, how, names=None):
        dump = known.loc[item] if item in known.index else None
        title = (record or {}).get("english") or (dump.title if dump is not None else None)
        units = set(record["located_in"]) if record else set()  # what Wikidata says the item is "located in the administrative territorial entity" of
        says = "" if role == "district" or record is None else "nothing" if not units else "one of the polygon's districts" if units & districts_of.get((state, polygon_name), set()) else "another unit"
        return {"state": state, "district": district, "polygon_name": polygon_name, "role": role, "destination_rank": rank, "wikidata_id": item, "title": title,
                "hindi_title": (record["hindi"] if record else (dump.hindi_title if dump is not None else None)),
                "kind": {"district": "district", "headquarters": "headquarters town"}.get(role) or kind(names or []), "wikidata_classes": "; ".join(names or []),
                "sitelinks": record["sitelinks"] if record else np.nan, "languages": dump.languages if dump is not None else np.nan, "page_id": dump.page_id if dump is not None else np.nan,
                "title_in_dump": dump.title if dump is not None else None, "wikidata_located_in": says, "how_chosen": how}

    rows, undecided = [], set()   # polygons where a headquarters is still open: their destinations wait
    for r in pulse.itertuples():
        polygon, mine = shape_of[(r.state, r.polygon_name)], c[c.state.eq(r.state) & c.district.eq(r.district)]
        own = mine[mine.role.eq("district")]
        district_item = own.wikidata_id.iloc[0] if len(own) else None
        if len(own):
            record = entity(district_item)
            names = labels(record) if record else None
            rows.append(row(r.state, r.district, r.polygon_name, "district", np.nan, district_item, record, own.how_chosen.iloc[0] + f"; article's coordinates {own.placed.iloc[0]}", names))
        # Headquarters: Wikidata's capital of the district, else the town in Wikipedia's list, else a town that bears the district's name.
        chosen = None
        record = entity(district_item) if district_item else {"capitals": []}
        if record is None:
            undecided.add((r.state, r.polygon_name))
            continue
        options = [(item, "Wikidata: capital (P36) of the district", None) for item in record["capitals"]]
        options += [(m.wikidata_id, m.how_chosen, m) for m in mine[mine.role.str.startswith("headquarters")].sort_values("role").itertuples() if isinstance(m.wikidata_id, str)]
        for item, how, listed_row in options:
            capital = entity(item)
            names = labels(capital) if capital else None
            if capital is None or names is None:
                undecided.add((r.state, r.polygon_name))
                chosen = "wait"
                break
            if item == district_item or not capital["english"]:
                continue
            town = any(re.search(SETTLEMENT, n, re.I) for n in names)
            if listed_row is None and not town and item not in set(mine[mine.role.eq("headquarters (listed)")].wikidata_id):
                continue  # Wikidata's capital is neither a settlement nor the town in Wikipedia's list (a former princely state, an ancient site)
            if listed_row is not None and listed_row.role == "headquarters (same name)" and not town:
                continue  # a namesake must be a town
            by_wikidata = placed(capital, polygon)
            by_wikipedia = None if item not in known.index or pd.isna(known.latitude[item]) else bool(polygon.distance(shapely.Point(known.longitude[item], known.latitude[item])) <= NEAR)
            if listed_row is not None and listed_row.role == "headquarters (same name)" and not (by_wikidata or by_wikipedia):
                continue  # a namesake is taken only when it is shown to lie in or near the polygon
            if True in (by_wikidata, by_wikipedia) or (by_wikidata is None and by_wikipedia is None):
                where = "in or near the polygon" if True in (by_wikidata, by_wikipedia) else "no coordinates to check"
                chosen = row(r.state, r.district, r.polygon_name, "headquarters", np.nan, item, capital, f"{how}; {where}", names)
                break
        if isinstance(chosen, dict):
            rows.append(chosen)

    # Destinations: the polygon's places in order, leaving out its districts' own and headquarters articles and anything Wikidata classes as not a place to visit.
    taken = pd.DataFrame(rows)
    for (state, name), places in c[c.role.eq("place")].sort_values("candidate_rank").groupby(["state", "polygon_name"], sort=True):
        if (state, name) in undecided:
            continue
        used = set(taken[taken.state.eq(state) & taken.polygon_name.eq(name)].wikidata_id)
        polygon, rank = shape_of[(state, name)], 0
        for place in places.itertuples():
            if rank == DESTINATIONS:
                break
            if not isinstance(place.wikidata_id, str):
                continue  # an article with no Wikidata item
            record = entity(place.wikidata_id)
            names = labels(record) if record else None
            if record is None or names is None:
                break  # not fetched yet: later places wait, so that the order never changes
            if place.wikidata_id in used or not destination(names) or placed(record, polygon, 0.1) is False:
                continue
            rank += 1
            used.add(place.wikidata_id)
            rows.append(row(state, "", name, "destination", rank, place.wikidata_id, record, f"coordinates inside the polygon; place {int(place.candidate_rank)} of the polygon by number of language editions", names))

    out = pd.DataFrame(rows)
    out["destination_rank"] = out.destination_rank.astype("Int64")
    out["page_id"] = out.page_id.astype("Int64")
    order = {"district": 0, "headquarters": 1, "destination": 2}
    out = out.sort_values(["state", "polygon_name", "district", "role", "destination_rank"], key=lambda col: col.map(order) if col.name == "role" else col, ignore_index=True)
    write(out, "articles.csv")

    # The order in which views are asked for (the API allows ten requests a minute): English headquarters, each polygon's first
    # destination, district articles, then the further destinations rank by rank; other titles of pages that look moved follow
    # the tier their article is in; Hindi comes last, in the same order.
    index = months()
    other = pd.read_csv(FOLDER / "redirects.csv")
    other = other[other.redirect_page_id.gt(RECENT_PAGE)]
    queue = []
    for language, project in PROJECTS.items():
        for r in out.itertuples():
            title = r.title if language == "en" else r.hindi_title
            if not isinstance(title, str):
                continue
            tier = (0 if language == "en" else 100) + TIER.get((r.role, r.destination_rank if pd.notna(r.destination_rank) else 0), 2 + (r.destination_rank if pd.notna(r.destination_rank) else 0))
            queue.append({"project": project, "title": title, "tier": tier, "purpose": "article", "article": title, "state": r.state, "polygon_name": r.polygon_name})
            if language == "en" and isinstance(r.title_in_dump, str) and r.title_in_dump != title:  # moved since the dump: its views until then are under the dump's title
                queue.append({"project": project, "title": r.title_in_dump, "tier": tier + 0.5, "purpose": "other title", "article": title, "state": r.state, "polygon_name": r.polygon_name})
            views = series(project, title, index)
            if language == "en" and views is not None and pd.notna(r.page_id) and looks_moved(views, r.page_id):
                for old in other[other.page_id.eq(r.page_id)].redirect_title:
                    queue.append({"project": project, "title": old, "tier": tier + 0.5, "purpose": "other title", "article": title, "state": r.state, "polygon_name": r.polygon_name})
    # Within the first destinations the polygons that most live on visitors come first (the upper quarter by places to stay per
    # resident, from data/osm_lodging and the 2011 census), each followed by the older titles of its renamed pages, and the other
    # polygons follow in an order fixed by a hash of their names: a download stopped part-way then has the polygons the question
    # is about complete and a haphazard share of the rest, not the states at the end of the alphabet missing.
    lodging = pd.read_csv(DATA / "osm_lodging" / "district.csv")[["state", "district", "polygon_name", "lodging"]]
    lodging = lodging.merge(pd.read_csv(DATA / "population" / "india_district_census_2011.csv")[["state", "district", "population_2011"]], on=["state", "district"], how="left")
    per = lodging.groupby(["state", "polygon_name"]).agg(lodging=("lodging", "first"), people=("population_2011", lambda x: x.sum(min_count=1)))
    first = set(per.index[(per.lodging / per.people).rank(pct=True) > 0.75])
    queue = pd.DataFrame(queue)
    early = queue.tier.isin([2.0, 2.5])
    queue["turn"] = np.where(early, [0 if (s_, n_) in first else 1 for s_, n_ in zip(queue.state, queue.polygon_name)], 0)
    queue["lot"] = np.where(early, [hashlib.sha1(f"{s_}|{n_}".encode()).hexdigest()[:12] for s_, n_ in zip(queue.state, queue.polygon_name)], "")
    queue["block"] = np.where(early, 2.0, queue.tier)
    queue = queue.sort_values(["block", "turn", "tier", "lot", "state", "polygon_name"], kind="stable").drop(columns="block").drop_duplicates(["project", "title"], ignore_index=True)
    queue.insert(0, "fetch_order", range(1, len(queue) + 1))
    queue["fetched"] = [view_file(p, t).exists() for p, t in zip(queue.project, queue.title)]
    write(queue, "fetch_list.csv")

    print(out.groupby("role").size().to_string())
    print(f"{len(pulse) - out[out.role.eq('district')].shape[0]} Pulse districts without a district article, {len(pulse) - out[out.role.eq('headquarters')].shape[0]} without a headquarters article; "
          f"{len(undecided)} polygons wait for Wikidata records")
    print(out[out.role.eq("destination")].groupby("destination_rank").size().to_string())
    print(queue.groupby(["tier", "purpose"]).agg(titles=("title", "size"), fetched=("fetched", "sum")).to_string())
    return out


# ---------------------------------------------------------------------------------------
# Step 3: tables
# ---------------------------------------------------------------------------------------

def tables():
    a = pd.read_csv(FOLDER / "articles.csv")
    queue = pd.read_csv(FOLDER / "fetch_list.csv", keep_default_na=False)
    index = months()
    since = index.index(FIXED_FROM)

    # One series per language and article: its own title's views plus those of the other titles fetched for it.
    long, facts = [], []
    for language, project in PROJECTS.items():
        column = "title" if language == "en" else "hindi_title"
        for title in a[column].dropna().unique():
            own = series(project, title, index)
            if own is None:
                continue
            others = queue[queue.project.eq(project) & queue.purpose.eq("other title") & queue.article.eq(title)].title
            got = [s for s in (series(project, t, index) for t in others) if s is not None]
            other = sum(got) if got else own * 0
            total = own + other
            fixed = bool(len(got) == len(others) and (total.to_numpy()[since:] > 0).all())
            item = a.loc[a[column].eq(title), "wikidata_id"].iloc[0]
            long.append(pd.DataFrame({"language": language, "wikidata_id": item, "title": title, "month": index, "views": own.to_numpy(), "views_other_titles": other.to_numpy(), "views_all_titles": total.to_numpy()}))
            facts.append({"language": language, "wikidata_id": item, "title": title, "first_month_with_views": next((m for m, v in zip(index, total) if v > 0), None), "months_with_views": int((total > 0).sum()),
                          "views_all_titles": float(total.sum()), "share_under_other_titles": float(other.sum() / total.sum()) if total.sum() else np.nan,
                          "other_titles_listed": len(others), "other_titles_fetched": len(got), "in_fixed_set": fixed})
    long, facts = pd.concat(long, ignore_index=True), pd.DataFrame(facts)
    long["year"], long["month_of_year"] = long.month.str[:4].astype(int), long.month.str[5:].astype(int)
    for column in ("views", "views_other_titles", "views_all_titles"):
        long[column] = long[column].astype("int64")
    write(long[["language", "wikidata_id", "title", "year", "month_of_year", "month", "views", "views_other_titles", "views_all_titles"]], "article_month.csv")
    write(facts, "article_coverage.csv")

    # Districts by month. Columns ending `_fixed` add up only articles with views in every month from FIXED_FROM on.
    wide = {language: long[long.language.eq(language)].pivot(index="month", columns="title", values="views_all_titles").reindex(index) for language in PROJECTS}
    fixed = {language: set(facts[facts.language.eq(language) & facts.in_fixed_set].title) for language in PROJECTS}
    pulse = pd.read_csv(DATA / "osm_lodging" / "district.csv")[["state", "district", "polygon_name"]]
    blocks = []
    for r in pulse.itertuples():
        block = pd.DataFrame({"state": r.state, "district": r.district, "polygon_name": r.polygon_name, "month": index})
        here = a[a.state.eq(r.state) & a.polygon_name.eq(r.polygon_name)]
        for language in PROJECTS:
            column = "title" if language == "en" else "hindi_title"
            have = wide[language]

            def total(rows, only_fixed=False):
                titles = [t for t in rows[column].dropna().unique() if t in have.columns and (not only_fixed or t in fixed[language])]
                return (have[titles].sum(axis=1).to_numpy() if titles else np.full(len(index), np.nan)), len(titles)

            mine = here[here.district.eq(r.district)]
            block[f"{language}_district_views"], _ = total(mine[mine.role.eq("district")])
            block[f"{language}_headquarters_views"], _ = total(mine[mine.role.eq("headquarters")])
            block[f"{language}_destination_views"], block[f"{language}_destination_articles"] = total(here[here.role.eq("destination")])
            block[f"{language}_all_views"], block[f"{language}_all_articles"] = total(pd.concat([mine, here[here.role.eq("destination")]]))
            block[f"{language}_polygon_views"], block[f"{language}_polygon_articles"] = total(here)
            block[f"{language}_destination_views_fixed"], block[f"{language}_destination_articles_fixed"] = total(here[here.role.eq("destination")], True)
            block[f"{language}_polygon_views_fixed"], block[f"{language}_polygon_articles_fixed"] = total(here, True)
        blocks.append(block)
    month = pd.concat(blocks, ignore_index=True)
    month.insert(3, "year", month.month.str[:4].astype(int))
    month.insert(4, "month_of_year", month.month.str[5:].astype(int))
    views = [c for c in month.columns if "_views" in c]
    counts = [c for c in month.columns if "_articles" in c]
    write(month, "district_month.csv")
    month["quarter"] = (month.month_of_year - 1) // 3 + 1
    keys = ["state", "district", "polygon_name", "year", "quarter"]
    quarter = month.groupby(keys, as_index=False, sort=False).agg(months_on_file=("month", "size"), **{c: (c, lambda s: s.sum(min_count=1)) for c in views}, **{c: (c, "first") for c in counts})
    write(quarter, "district_quarter.csv")

    # Coverage and checks.
    en, hi = facts[facts.language.eq("en")], facts[facts.language.eq("hi")]
    polygons_ = a.drop_duplicates(["state", "polygon_name"]).shape[0]
    listed = queue[queue.purpose.eq("article")]
    one = month.drop_duplicates(["state", "polygon_name", "month"])
    last = one[one.month.eq(index[-1])]
    measures = [("Pulse districts", len(pulse)), ("district polygons", pulse.drop_duplicates(["state", "polygon_name"]).shape[0]),
                ("Pulse districts with a district article", a.role.eq("district").sum()), ("Pulse districts with a headquarters article", a.role.eq("headquarters").sum()),
                ("polygons with at least one destination chosen", a[a.role.eq("destination")].drop_duplicates(["state", "polygon_name"]).shape[0]),
                ("polygons with six destinations chosen", int((a[a.role.eq("destination")].groupby(["state", "polygon_name"]).size() == DESTINATIONS).sum())),
                ("destination articles chosen", a.role.eq("destination").sum()),
                *[(f"destinations that Wikidata places (P131) in: {k}", int(n)) for k, n in a[a.role.eq("destination")].wikidata_located_in.fillna("").value_counts().items()],
                *[(f"headquarters that Wikidata places (P131) in: {k}", int(n)) for k, n in a[a.role.eq("headquarters")].wikidata_located_in.fillna("").value_counts().items()],
                ("articles in the list (distinct Wikidata items)", a.wikidata_id.nunique()),
                ("articles with a Hindi title", a.drop_duplicates("wikidata_id").hindi_title.notna().sum()),
                ("English titles to fetch", listed.project.eq("en.wikipedia").sum()), ("English titles fetched", len(en)),
                ("English district articles fetched", a[a.role.eq("district")].title.isin(en.title).sum()), ("English headquarters articles fetched", a[a.role.eq("headquarters")].title.isin(en.title).sum()),
                *[(f"English destination articles fetched, rank {k}", a[a.role.eq("destination") & a.destination_rank.eq(k)].title.isin(en.title).sum()) for k in range(1, DESTINATIONS + 1)],
                ("Hindi titles to fetch", listed.project.eq("hi.wikipedia").sum()), ("Hindi titles fetched", len(hi)),
                ("English articles whose own series looks like a moved page", queue[queue.purpose.eq("other title")].article.nunique()),
                ("other titles listed for them", queue.purpose.eq("other title").sum()), ("other titles fetched", int(en.other_titles_fetched.sum())),
                ("English articles in the fixed set (views every month from %s)" % FIXED_FROM, int(en.in_fixed_set.sum())),
                ("polygons with a fixed-set series, all articles", int(last.en_polygon_articles_fixed.gt(0).sum())), ("polygons with a fixed-set series, destinations", int(last.en_destination_articles_fixed.gt(0).sum())),
                ("first month", index[0]), ("last month", index[-1]), ("months", len(index)), ("English views in all, millions", round(en.views_all_titles.sum() / 1e6, 1)),
                ("share of English views under other titles", round(float((long[long.language.eq("en")].views_other_titles.sum()) / max(1, long[long.language.eq("en")].views_all_titles.sum())), 4)),
                ("check: polygon totals in district_month equal the sum of their articles", bool(np.isclose(one.en_polygon_views.sum(), sum(wide["en"][t].sum() * a[a.title.eq(t)].drop_duplicates(["state", "polygon_name"]).shape[0] for t in wide["en"].columns)))),
                ("check: fetched English titles with a reply for every month", int((en.months_with_views == len(index)).sum()))]
    # How the article list compares with the other sources it could have been drawn from.
    c = pd.read_csv(FOLDER / "candidates.csv")
    head = a[a.role.eq("headquarters")].merge(c[c.role.eq("headquarters (listed)")][["state", "district", "wikidata_id"]].rename(columns={"wikidata_id": "listed"}), on=["state", "district"], how="left")
    dest = a[a.role.eq("destination")]
    measures += [*[(f"headquarters chosen by: {k}", int(n)) for k, n in head.how_chosen.str.replace(r";.*", "", regex=True).value_counts().items()],
                 ("check: headquarters chosen that is also the one in Wikipedia's list of districts", f"{int((head.wikidata_id == head.listed).sum())} of {int(head.listed.notna().sum())} districts with a listed headquarters"),
                 ("check: articles whose title on Wikidata now differs from the title in the dump of 1 December", int((a.drop_duplicates("wikidata_id").title_in_dump.notna() & (a.drop_duplicates("wikidata_id").title != a.drop_duplicates("wikidata_id").title_in_dump)).sum())),
                 ("check: rank correlation of language editions (dump, used for the order) with Wikidata's count of site links, destinations", round(float(dest.languages.corr(dest.sitelinks, method="spearman")), 3)),
                 *[(f"destinations of kind: {k}", int(n)) for k, n in dest.kind.value_counts().items()],
                 *[(f"first destinations (rank 1) of kind: {k}", int(n)) for k, n in dest[dest.destination_rank.eq(1)].kind.value_counts().items()]]
    for path in sorted((RAW / "checks").glob("daily_to_*.json")):  # the days of the running month that were out on the day of the check
        items = json.loads(path.read_text(encoding="utf-8"))["items"]
        measures.append((f"check: asked on {path.stem.split('_')[2]}, the newest day with views published", items[-1]["timestamp"][:8]))
    for path in sorted((RAW / "checks").glob("daily_2*.json")):  # daily figures of one month, fetched for a check
        items = json.loads(path.read_text(encoding="utf-8"))["items"]
        title, month_ = items[0]["article"].replace("_", " "), f"{items[0]['timestamp'][:4]}-{items[0]['timestamp'][4:6]}"
        monthly = long[long.language.eq("en") & long.title.eq(title) & long.month.eq(month_)].views
        measures.append((f"check: daily views of {title} in {month_} add up to the monthly figure", f"{sum(i['views'] for i in items)} against {int(monthly.iloc[0]) if len(monthly) else 'not fetched'}"))
    coverage = pd.DataFrame(measures, columns=["measure", "value"])
    write(coverage, "coverage.csv")
    print(coverage.to_string(index=False))


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "tables"
    {"candidates": candidates, "articles": articles, "tables": tables}[step]()
