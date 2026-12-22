"""Coordinates and districts for the toll plazas that `prepare_fastag_tolls.py` left without a place.

`data/fastag_tolls/plazas.csv` lists 1,345 plazas of the monthly FASTag reports; 569 of them have no
coordinates because their printed name matched nothing in the two lists tried there (the highway authority's
toll information system as mirrored in March 2022, and names on OpenStreetMap). This script places as many of
the 569 as it can from two more lists published by the company that prints the reports (IHMCL), which use
the same plaza names:

* the "Plaza Master" workbook linked on IHMCL's "ETC Infrastructure" page (February 2023): plaza code, name,
  town, state and a latitude,longitude pair for 1,233 plazas;
* the "National Highway (NH) Fee Plazas" list (PDF, September 2025): plaza code, name, state, district,
  highway, project unit and regional office for 1,173 plazas, no coordinates.

The two are joined on the plaza code. Neither is clean (the workbook repeats one plaza's coordinates under
other plazas, the list's district column is wrong in a fair share of rows: both are measured against the
plazas already placed, `checks_lists.csv`), so a point is only taken as firm when a second source agrees:
the district the list names, a toll booth OpenStreetMap maps within 2 km, or a settlement of the plaza's name
on OpenStreetMap within 10 km. Plazas the workbook does not hold are looked for among OpenStreetMap
settlements beside a mapped toll booth (the files `fetch_fastag_tolls.py` saved), now with the list's
spelling and district to go by. `hand_matches.csv` holds what a person decided where the rules cannot: a
report name paired with a list row or a workbook code that spells it differently, a district that a page read
by hand names (with the page's address), a workbook point thrown out. What is left with a district but no
point is kept as a district-only row (no coordinates): medium confidence when a page read by hand names the
district, low when only the list does.

Acceptance rule, as in `prepare_fastag_tolls.py`: a point must lie within 150 km of an already-located plaza
of the same project unit; a same-name match may instead lie within 150 km of a located plaza of the same
regional office; `acceptance_rule` says which (`project_unit_new`: the unit has no plaza in plazas.csv and the
nearest is one this script placed with high confidence; `no_located_plaza_to_compare`: neither office has
one). A district-only row must have its district polygon within 150 km of the unit's located plazas; the
regional office is allowed only if the unit has none or a page read by hand names the district (letting the
list's district column alone lean on the regional office added nine plazas, seven of them in districts far
from the unit's own town). `confidence` is high when two independent sources agree, medium for one source
that nothing contradicts, low otherwise (README).

Nothing under `data/fastag_tolls` is changed. Run as `python -I prepare_fastag_plaza_locations.py` from
`analysis/`; the script imports nothing from the repository.
"""

import difflib
import json
import pathlib
import re

import numpy as np
import openpyxl
import pandas as pd
import pymupdf
import shapely
from shapely.geometry import shape

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"
FOLDER = DATA / "fastag_plaza_locations"
TOLLS = DATA / "fastag_tolls"
BOUNDARIES = DATA / "boundaries"
MASTER_URL = "https://ihmcl.co.in/wp-content/uploads/2023/03/Plaza-Master-for-IHMCL.xlsx"
LIST_URL = "https://ihmcl.co.in/wp-content/uploads/2025/09/NH-Fee-Plaza.pdf"
OSM_URL = "https://www.openstreetmap.org/copyright"
FAR_KM = 150          # a point further than this from its office's located plazas is not believed
BESIDE_KM = 2.0       # a mapped toll booth this close to a point confirms it
SAME_KM = 10.0        # points this close are one place; a same-named settlement this close confirms a point
EDGE_KM = 15.0        # a point this close to the district the list names is not counted as contradicting it
BOOTH_KM = 5.5        # a settlement stands for the toll booth this close to it, as in prepare_fastag_tolls.py
LIST_EDGES = [50.8, 70.0, 117.4, 241.0, 282.1, 357.2, 559.0, 606.4, 669.1, 726.0]          # column edges of the list PDF, in points
COMMON = {"road", "village", "main", "bypass", "phase", "entry", "exit", "expressway", "bridge", "elevated", "north", "south", "section",
          "border", "nagar", "junction", "highway", "check", "barrier", "state", "national", "tollway", "tollways", "project", "infra",
          "infrastructure", "interchange", "virtual", "split", "plaza", "kalan", "khurd", "buzurg", "bujurg"}
OFFICE = {"bathinda": "bhatinda", "amaravatiap": "amravatibza", "chhatrapatisambhajinagar": "aurangabad", "westup": "lucknowwest", "dellhi": "delhi",
          "bangaloreexpressway": "piubengaluruexpressway", "khammami": "khammam", "khammamii": "khammam2", "vascodagama": "vascodagam",
          "thiruvananthapuram": "thiruvanathapuram", "berhampur": "behrampur"}
DISTRICT = {"kutch": "kachchh", "eastnimar": "khandwa", "westnimar": "khargone", "ahilyanagar": "ahmednagar", "dharashiv": "osmanabad",
            "osmanabaddharashiv": "osmanabad", "chhatrapatisambhajinagar": "aurangabad", "csambhajinagar": "aurangabad", "allahabad": "prayagraj",
            "gurgaon": "gurugram", "mewat": "nuh", "kabirdham": "kabeerdham", "bangalorerural": "bengalururural", "bangaloreurban": "bengaluruurban",
            "bagalorerural": "bengalururural", "bangalorerual": "bengalururural", "gulbarga": "kalaburagi", "bellary": "ballari", "bijapur": "vijayapura",
            "belgaum": "belagavi", "shimoga": "shivamogga", "tumkur": "tumakuru", "mysore": "mysuru", "hoshangabad": "narmadapuram",
            "narmdapuram": "narmadapuram", "faizabad": "ayodhya", "sbsnagar": "shahidbhagatsinghnagar", "nellore": "sripottisriramulunellore", "spsrnellore": "sripottisriramulunellore", "kadapa": "ysr",
            "ysrkadapa": "ysr", "anantapur": "ananthapuramu", "ananthapur": "ananthapuramu", "trichy": "tiruchirappalli", "ropar": "rupnagar",
            "thoothukudituticorin": "thoothukkudi", "tuticorin": "thoothukkudi", "chhindwada": "chhindwara", "keonjher": "kendujhar",
            "keonjhar": "kendujhar", "dewaria": "deoria", "paschimburdwan": "paschimbardhaman", "purbaburdwan": "purbabardhaman",
            "eastchamparan": "purbachamparan", "westchamparan": "pashchimchamparan", "berhampur": "ganjam", "palwalhodal": "palwal",
            "agraup": "agra", "mehsana": "mahesana", "dwarka": "devbhumidwarka", "south24parganas": "southtwentyfourparganas",
            "sasnagar": "sasnagar", "mohali": "sasnagar", "vijayangara": "vijayanagara", "ujjian": "ujjain", "varansi": "varanasi",
            "ghazibad": "ghaziabad", "fatepur": "fatehpur", "jahanabad": "jehanabad", "sidharthnagar": "siddharthnagar", "ammu": "jammu"}
STATE = {"odisa": "odisha", "panjab": "punjab"}


def tidy(text):
    return re.sub(r"\s+", " ", str(text).replace("\xa0", " ").replace("Â", " ")).strip().lower()


def letters(text):
    return re.sub(r"[^a-z0-9]", "", tidy(text))


def core(name):
    """A plaza name without the words every plaza name has, for comparing spellings."""
    name = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9()/ ]", " ", tidy(name)))
    name = re.sub(r"(?<=[a-z]{4})(toll ?plaza|fee ?plaza)\b", r" \1", name)          # "DahegamToll Plaza"
    name = re.sub(r"\b(tollplaza|tollways?|toll|fee|user|plaza|paza|pllaza|plaz|plz|pl|tp|mlff|limited|ltd|old nh ?\d+[a-z]?|nh ?\d+[a-z]?|km ?\d+( \d+)?|ch ?\d+ \d+)\b", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def forms(name):
    """Spellings to look a name up by: all of it, the part outside brackets, the part inside, each side of a slash; spaces dropped."""
    whole = core(name)
    parts = [re.sub(r"[()/]", " ", whole), re.sub(r"\([^)]*\)?", " ", whole).replace("/", " "), " ".join(re.findall(r"\(([^)]*)", whole)).replace("/", " ")]
    parts += re.sub(r"[()]", " ", whole).split("/") if "/" in whole else []
    return list(dict.fromkeys(f.replace(" ", "") for f in parts if len(f.replace(" ", "")) >= 4))


def words(name):
    return {w for w in re.sub(r"[()/]", " ", core(name)).split() if len(w) >= 5 and w not in COMMON}


def office(text):
    key = letters(text)
    return OFFICE.get(key, key)


def state_key(name):
    key = re.sub(r"\s+", " ", str(name).lower().replace("&", " and ")).strip()
    key = {"andaman and nicobar": "andaman and nicobar islands"}.get(key, key)
    return STATE.get(key, key)


def district_key(name):
    key = re.sub(r"\b(district|dist|distt)\b", " ", re.sub(r"[^a-z0-9 ]", " ", str(name).lower().replace("&", " and ")))
    key = re.sub(r"\s+", "", key)
    return DISTRICT.get(key, key)


def kilometres(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(h))


def polygons():
    """District polygons in the order `prepare_district_crosswalk.load` gives them (state, then district)."""
    features = lambda name: json.loads((BOUNDARIES / "raw" / name).read_text())["features"]
    states = {state_key(f["properties"]["shapeName"]): shape(f["geometry"]).buffer(0) for f in features("geoBoundaries-IND-ADM1_simplified.geojson")}

    def state_now(geometry):
        point = geometry.representative_point()
        hit = [s for s, g in states.items() if g.contains(point)]
        return hit[0] if len(hit) == 1 else max(states, key=lambda s: states[s].intersection(geometry).area)

    current = pd.DataFrame([{"district": f["properties"]["shapeName"], "geometry": shape(f["geometry"]).buffer(0)}
                            for f in features("geoBoundaries-IND-ADM2_simplified.geojson")])
    current["state"] = [{"Yanam": "puducherry"}.get(d) or state_now(g) for d, g in zip(current.district, current.geometry)]
    current = current[current.district.ne("DATA NOT AVAILABLE")]
    return current.sort_values(["state", "district"], ignore_index=True)


def holder(lon, lat, geometries):
    """Index of the polygon holding each point (-1 where none); a point on a shared edge goes to the first polygon."""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    found = np.full(len(lon), -1)
    if len(lon):
        tree = shapely.STRtree(shapely.points(lon, lat))
        geometry, point = tree.query(np.asarray(geometries), predicate="intersects")
        order = np.lexsort((geometry, point))
        geometry, point = geometry[order], point[order]
        first = np.r_[True, point[1:] != point[:-1]]
        found[point[first]] = geometry[first]
    return found


def plaza_master():
    """IHMCL's plaza master workbook: code, name, town, state, coordinates."""
    book = openpyxl.load_workbook(FOLDER / "raw" / "ihmcl" / "Plaza-Master-for-IHMCL.xlsx", read_only=True, data_only=True)
    rows = list(book.worksheets[0].iter_rows(values_only=True))
    frame = pd.DataFrame(rows[1:], columns=[str(c).strip() for c in rows[0]])
    geo = frame["Geo Codes"].astype(str).str.extract(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$").astype(float)
    out = pd.DataFrame({"code": frame["Plaza Code"].astype(int), "name": frame["Plaza Name"].astype(str).str.strip(),
                        "town": frame["City"].map(lambda v: tidy(v).title()), "state": frame["State"].astype(str).str.strip(),
                        "kind": frame["Plaza Type"].astype(str).str.strip().str.lower(), "lat": geo[0], "lon": geo[1]})
    swapped = out.lat.gt(40) & out.lon.lt(40)          # one row carries longitude under latitude
    out.loc[swapped, ["lat", "lon"]] = out.loc[swapped, ["lon", "lat"]].to_numpy()
    spot = out.lat.round(5).astype(str) + "," + out.lon.round(5).astype(str)
    names = out.groupby(spot).name.agg(lambda s: len({letters(re.sub(r"nh ?\d+", "", core(n))) for n in s}))
    out["shared_point"] = spot.map(names).gt(1).to_numpy()          # the same coordinates under differently named plazas
    return out


def fee_plaza_list():
    """Rows of the 'National Highway (NH) Fee Plazas' PDF, read in printed order: a row starts at each serial number."""
    document = pymupdf.open(FOLDER / "raw" / "ihmcl" / "NH-Fee-Plaza.pdf")
    rows, expect = [], 1
    for number, page in enumerate(document):
        for w in sorted(page.get_text("words"), key=lambda w: (w[5], w[6], w[7])):
            column = int(np.searchsorted(LIST_EDGES, (w[0] + w[2]) / 2)) - 1
            if not 0 <= column <= 8 or (number == 0 and w[3] < 92):          # outside the table, or its title and heading
                continue
            if column == 0 and w[4] == str(expect):
                rows.append([[] for _ in range(9)])
                expect += 1
            if rows:
                rows[-1][column].append(w[4])
    frame = pd.DataFrame([[" ".join(c) for c in r] for r in rows], columns=["serial", "code", "name", "state", "district", "section", "highway", "piu", "ro"])
    assert frame.serial.astype(int).tolist() == list(range(1, len(frame) + 1)) and len(frame) > 1100 and frame.name.ne("").all()
    frame["code"] = pd.to_numeric(frame.code, errors="coerce").astype("Int64")
    return frame


class Districts:
    """Turns a state and district as a list writes them into district polygons."""

    def __init__(self, polys, pulse):
        self.pool = {}
        for s, d, k in zip(pulse.state, pulse.district, pulse.polygon):
            self.pool.setdefault(s, []).append((district_key(d), k))
        for k, (s, d) in enumerate(zip(polys.state, polys.district)):
            self.pool.setdefault(s, []).append((district_key(d), k))
        self.everywhere = [(key, k) for pool in self.pool.values() for key, k in pool]

    def find(self, state, district):
        """Polygons the text may mean and how it was matched: in the state it names, by close spelling, or in another state."""
        found, how = set(), set()
        if state_key(state) not in self.pool and state_key(district) in self.pool:          # the two columns swapped
            state, district = district, state
        for part in re.split(r"[,/]| and ", str(district)):
            key = district_key(part)
            if len(key) < 3:
                continue
            pool = self.pool.get(state_key(state))
            hit = {k for name, k in pool if name == key} if pool else set()
            kind = "state"
            if not hit and pool:
                score = {k: max(difflib.SequenceMatcher(None, key, name).ratio() for name, kk in pool if kk == k) for k in {k for _, k in pool}}
                best = max(score.values())
                if best >= 0.84:
                    hit, kind = {k for k, v in score.items() if v == best}, "state_close_spelling"
            if not hit:          # the state column is wrong: the one district of that name anywhere, believed only if in reach of the plaza's offices
                hit, kind = {k for name, k in self.everywhere if name == key}, "other_state"
                hit = hit if len(hit) == 1 else set()
            found |= hit
            how |= {kind} if hit else set()
        return found, " ; ".join(sorted(how))


def osm_points():
    """Toll booths OpenStreetMap maps, and named points: booths with a name, settlements standing for the booth beside them."""
    read = lambda name: json.loads((TOLLS / "raw" / "osm" / name).read_text())["elements"]
    called = lambda tags: list(dict.fromkeys(tags.get(k) for k in ("name", "name:en", "alt_name", "official_name", "int_name") if tags.get(k)))
    booths, named = [], []
    for e in read("india_toll_booths_overpass.json"):
        where = e if e["type"] == "node" else e.get("center")
        if where and "lat" in where:
            booths.append((where["lat"], where["lon"]))
            named += [("osm_toll_booth", name, where["lat"], where["lon"], f"{e['type']}/{e['id']}") for name in called(e.get("tags", {}))]
    booths = np.array(booths)
    places = [(name, e["lat"], e["lon"], f"node/{e['id']}") for e in read("india_places_near_toll_booths_overpass.json") for name in called(e["tags"])]
    nearest = shapely.STRtree(shapely.points(booths[:, 1], booths[:, 0])).nearest(shapely.points([p[2] for p in places], [p[1] for p in places]))
    named += [("osm_place_near_booth", name, *booths[b], ref) for (name, lat, lon, ref), b in zip(places, nearest) if kilometres(lat, lon, *booths[b]) <= BOOTH_KM]
    return booths, pd.DataFrame(named, columns=["source", "name", "lat", "lon", "osm"])


def close(a, pool, cutoff):
    """Entries of `pool` (a dict keyed by spelling) spelt nearly like `a`, with the score."""
    if len(a) < 5:
        return []
    near = difflib.get_close_matches(a, [k for k in pool if k[:1] == a[:1] or len(a) >= 8], n=6, cutoff=cutoff)
    return [(round(difflib.SequenceMatcher(None, a, k).ratio(), 3), k) for k in near if k != a]


def main():
    plazas = pd.read_csv(TOLLS / "plazas.csv")
    months = pd.read_csv(TOLLS / "plaza_month.csv", usecols=["plaza_id", "year", "transactions"])
    polys = polygons()
    pulse = pd.read_csv(BOUNDARIES / "pulse_district_centroids.csv")
    pulse = pulse[pulse.polygon_source.ne("none")]
    number = {key: i for i, key in enumerate(zip(polys.state, polys.district))}
    pulse = pulse.assign(polygon=[number[key] for key in zip(pulse.state, pulse.polygon_name)])
    labels = pulse.groupby("polygon").district.agg("|".join)
    districts = Districts(polys, pulse)

    placed = plazas[plazas.latitude.notna()].copy()
    placed["polygon"] = holder(placed.longitude, placed.latitude, polys.geometry)
    assert (polys.district.reindex(placed.polygon).to_numpy() == placed.polygon_name.to_numpy()).all()          # same polygons as prepare_fastag_tolls.py
    assert (labels.reindex(placed.polygon).to_numpy() == placed.district.to_numpy()).all()
    todo = plazas[plazas.latitude.isna()].sort_values("transactions_total", ascending=False).reset_index(drop=True)
    split = lambda text: [t.strip() for t in str(text).split(" ; ") if t.strip() and t.strip() != "nan"]
    anchors = pd.DataFrame([{"plaza_id": r.plaza_id, "piu": office(piu), "ro": "", "lat": r.latitude, "lon": r.longitude} for r in placed.itertuples() for piu in split(r.piu)]
                           + [{"plaza_id": r.plaza_id, "piu": "", "ro": office(ro), "lat": r.latitude, "lon": r.longitude} for r in placed.itertuples() for ro in split(r.ro)])

    master, listed = plaza_master(), fee_plaza_list()
    master["polygon"] = holder(master.lon, master.lat, polys.geometry)
    found = [districts.find(s, d) for s, d in zip(listed.state, listed.district)]
    listed["polygons"], listed["district_matched"] = [f[0] for f in found], [f[1] for f in found]
    booths, named = osm_points()
    named["polygon"] = holder(named.lon, named.lat, polys.geometry)
    named = named[named.polygon.ge(0)].reset_index(drop=True)
    booth_tree = shapely.STRtree(shapely.points(booths[:, 1], booths[:, 0]))

    def to_booth(lat, lon):
        b = booth_tree.nearest(shapely.points(lon, lat))
        return float(kilometres(lat, lon, *booths[b]))

    index = {"master": {}, "listed": {}, "named": {}}
    exact = {"master": {}, "listed": {}}
    for key, frame in (("master", master), ("listed", listed), ("named", named)):
        for i, name in enumerate(frame.name):
            for form in forms(name):
                index[key].setdefault(form, []).append(i)
            if key in exact:
                exact[key].setdefault(letters(name), []).append(i)
    code_row = {int(c): i for i, c in enumerate(master.code)}
    hand = pd.read_csv(FOLDER / "hand_matches.csv", dtype=str).fillna("")
    assert set(hand.plaza_id) <= set(todo.plaza_id), set(hand.plaza_id) - set(todo.plaza_id)
    assert set(hand.action) <= {"same_as_master_code", "same_as_list_serial", "district", "reject_master_point"}, set(hand.action)

    def rule(lat, lon, pius, ros, strong, extra, plaza_id):
        """Which office rule a point passes, and the distance to the nearest located plaza of the same office."""
        def nearest(frame):
            return float(kilometres(lat, lon, frame.lat.to_numpy(), frame.lon.to_numpy()).min()) if len(frame) else None
        others = anchors[anchors.plaza_id.ne(plaza_id)]          # matters only in the back-test, where the plaza itself is among the located
        by_piu = nearest(others[others.piu.isin(pius)])
        if by_piu is not None and by_piu <= FAR_KM:
            return "project_unit", by_piu
        by_new = nearest(extra[extra.piu.isin(pius) & extra.plaza_id.ne(plaza_id)]) if len(extra) else None
        if by_piu is None and by_new is not None and by_new <= FAR_KM:
            return "project_unit_new", by_new          # the unit has no plaza in plazas.csv; the nearest is one placed here with high confidence
        by_ro = nearest(others[others.ro.isin(ros)])
        if by_ro is not None and by_ro <= FAR_KM and (strong or by_piu is None):
            return "regional_office", by_ro
        if by_piu is None and by_ro is None and strong:
            return "no_located_plaza_to_compare", None          # as in prepare_fastag_tolls.py: a same-name match under offices that have no located plaza
        return "", by_piu if by_piu is not None else by_ro

    def to_polygons(lat, lon, wanted):
        """Kilometres from a point to the nearest of some district polygons (0 inside)."""
        best = np.inf
        for k in wanted:
            (x1, y1), (x2, y2) = shapely.shortest_line(shapely.Point(lon, lat), polys.geometry[k]).coords
            best = min(best, float(kilometres(y1, x1, y2, x2)))
        return best

    def reach(polygon, pius, ros, strong, plaza_id):
        """Whether a district polygon is within reach of the located plazas of a plaza's offices: (rule passed, kilometres)."""
        mine = anchors[anchors.piu.isin(pius) & anchors.plaza_id.ne(plaza_id)]
        wider = anchors[anchors.ro.isin(ros) & anchors.plaza_id.ne(plaza_id)]
        for frame, passed in ((mine, "project_unit"), (wider, "regional_office")):
            if len(frame) and (passed == "project_unit" or strong or not len(mine)):
                (x1, y1), (x2, y2) = shapely.shortest_line(polys.geometry[polygon], shapely.MultiPoint(list(zip(frame.lon, frame.lat)))).coords
                km = float(kilometres(y1, x1, y2, x2))
                if km <= FAR_KM:
                    return passed, km
        return "", (km if len(mine) or len(wider) else np.nan)

    def candidates(plaza):
        """Rows of the two lists and named map points that may be this plaza: (tier, score, source, row, how matched)."""
        names = split(plaza.names_printed)
        pius, ros = {office(x) for x in split(plaza.piu)}, {office(x) for x in split(plaza.ro)}
        mine = list(dict.fromkeys(f for n in names for f in forms(n)))
        whole = {letters(n) for n in names}
        by_hand = hand[hand.plaza_id.eq(plaza.plaza_id)]
        ministry = lambda found: {"morth" if o.startswith("morth") else o for o in found}          # the list writes MoRTH for Morth MH, MP and RJ
        same_unit = lambda i: office(listed.piu[i]) in ministry(pius)
        same_office = lambda i: same_unit(i) or office(listed.ro[i]) in ministry(ros) or not (pius or ros)
        rows = []          # the list first: it carries the offices, so a namesake elsewhere drops out
        for h in by_hand[by_hand.action.eq("same_as_list_serial")].itertuples():
            rows.append((0, 1.0, "listed", int(h.key) - 1, "paired_by_hand"))
        if not rows:
            for i in sorted({i for w in whole for i in exact["listed"].get(w, [])} | {i for f in mine for i in index["listed"].get(f, [])}):
                if same_office(i):
                    rows.append((0, 1.0, "listed", i, "same_name"))
        if not rows:
            for f in mine:
                for score, key in close(f, index["listed"], 0.82):
                    rows += [(1, score, "listed", i, "close_spelling") for i in index["listed"][key] if same_unit(i)]
            rows = [r for r in rows if r[1] == max(x[1] for x in rows)]
        out = list(rows)
        for tier, score, _, i, kind in rows:          # the workbook row with the list row's code
            if pd.notna(listed.code[i]) and int(listed.code[i]) in code_row:
                out.append((tier, score, "master", code_row[int(listed.code[i])], kind))
        for h in by_hand[by_hand.action.eq("same_as_master_code")].itertuples():
            out.append((0, 1.0, "master", code_row[int(h.key)], "paired_by_hand"))
        for i in sorted({i for w in whole for i in exact["master"].get(w, [])} | {i for f in mine for i in index["master"].get(f, [])}):
            out.append((0, 1.0, "master", i, "same_name"))
        if not any(r[2] == "master" for r in out):
            for f in mine:
                out += [(1, score, "master", i, "close_spelling") for score, key in close(f, index["master"], 0.88) for i in index["master"][key]]
        spellings = list(dict.fromkeys(mine + [f for r in rows for f in forms(listed.name[r[3]])]))          # the list may spell the village better
        for f in spellings:
            out += [(2 if named.source[i] == "osm_toll_booth" else 3, 1.0, "named", i, "same_name") for i in index["named"].get(f, [])]
            out += [(4, score, "named", i, "close_spelling") for score, key in close(f, index["named"], 0.88) for i in index["named"][key]
                    if named.source[i] == "osm_place_near_booth" and len(f) >= 6]
        for w in sorted(set().union(*[words(n) for n in names + [listed.name[r[3]] for r in rows]]) - set(spellings)):
            out += [(5, 1.0, "named", i, "one_word_of_name") for i in index["named"].get(w, []) if named.source[i] == "osm_place_near_booth"]
        return sorted(set(out)), pius, ros

    def place(plaza, extra):
        """Where a plaza is: a dictionary with a point or a district and how it was found, or only a `reason` why not."""
        found, pius, ros = candidates(plaza)
        by_hand = hand[hand.plaza_id.eq(plaza.plaza_id)]
        rows = [listed.iloc[r[3]] for r in found if r[2] == "listed"]
        row = rows[0] if rows else None
        wanted = set().union(*[r.polygons for r in rows]) if rows else set()          # district polygons the list names
        if any("other_state" in r.district_matched for r in rows):
            wanted = {k for k in wanted if reach(k, pius, ros, False, plaza.plaza_id)[0]}
        page = by_hand[by_hand.action.eq("district")]          # a district a page read by hand names
        said = {number[tuple(k.split("|"))] for k in page.key}
        out = {"plaza_id": plaza.plaza_id, "list_name": row["name"] if rows else "", "list_state": row.state if rows else "", "list_district": row.district if rows else "",
               "list_highway": row.highway if rows else "", "netc_code": "" if not rows or pd.isna(row.code) else str(int(row.code)),
               "evidence_url": " ; ".join(dict.fromkeys(u for u in by_hand.evidence_url if u)), "hand_note": " ; ".join(n for n in by_hand.note if n)}

        def judged(lat, lon, polygon):
            """Sources that agree with a point's district, and whether the list or a page contradicts it."""
            agree = (["list_district"] if polygon in wanted else []) + (["page_read_by_hand"] if polygon in said else [])
            edge = to_polygons(lat, lon, wanted) if wanted and polygon not in wanted else 0.0
            against = bool(said and polygon not in said) or edge > EDGE_KM
            note = "" if not edge else "the list names the adjoining district" if edge <= EDGE_KM else "the list names another district"
            return agree, against, note

        points = []
        for tier, score, source, i, kind in found:
            if source != "listed":
                frame = master if source == "master" else named
                points.append({"tier": tier, "score": score, "source": source, "row": i, "kind": kind, "lat": float(frame.lat[i]), "lon": float(frame.lon[i]),
                               "polygon": int(frame.polygon[i]), "name": frame.name[i]})
        reasons = []
        kept = []
        for p in points:
            strong = p["tier"] <= 0 or (p["tier"] == 2 and p["kind"] == "same_name")          # only a same-name match may lean on the regional office
            p["rule"], p["km"] = rule(p["lat"], p["lon"], pius, ros, strong, extra, plaza.plaza_id) if p["polygon"] >= 0 else ("", None)
            if p["rule"]:
                kept.append(p)
            elif p["source"] != "named":
                reasons.append(f"workbook point for {p['name']} is "
                               + ("outside India" if p["polygon"] < 0 else f"{p['km']:.0f} km from the nearest located plaza of its offices" if p["km"] is not None else "under offices with no located plaza"))
        from_master = [p for p in kept if p["source"] == "master"] if not len(by_hand[by_hand.action.eq("reject_master_point")]) else []
        if from_master:
            spread = max(float(kilometres(a["lat"], a["lon"], b["lat"], b["lon"])) for a in from_master for b in from_master)
            linked = [p for p in from_master if out["netc_code"] and str(master.code[p["row"]]) == out["netc_code"]]
            if spread > SAME_KM and not linked:
                from_master = [p for p in from_master if p["polygon"] in wanted | said]          # namesakes: the list's district decides, or nothing does
                if len({p["polygon"] for p in from_master}) != 1:
                    from_master = []
                    reasons.append("the workbook has two plazas of this name in reach and the list does not say which")
            for p in (linked or sorted(from_master, key=lambda p: (p["tier"], -p["score"])))[:1]:
                agree, against, note = judged(p["lat"], p["lon"], p["polygon"])
                near = [q for q in kept if q["source"] == "named" and q["tier"] <= 4 and kilometres(p["lat"], p["lon"], q["lat"], q["lon"]) <= SAME_KM]
                agree += ["osm_settlement_of_that_name"] if near else []
                beside = to_booth(p["lat"], p["lon"])
                agree += ["osm_toll_booth_beside"] if beside <= BESIDE_KM and not master.shared_point[p["row"]] else []
                if (master.shared_point[p["row"]] or p["kind"] == "close_spelling" or (said and p["polygon"] not in said)) and not agree:
                    reasons.append(f"workbook point for {p['name']} not used: " + ("a page read by hand names another district" if said else "the same coordinates stand under other plazas"
                                   if master.shared_point[p["row"]] else "the name is only close and nothing else points there"))
                    continue
                only_booth = agree == ["osm_toll_booth_beside"]          # a booth beside shows the point is a toll plaza, not which one
                grade = "high" if agree and not (against and only_booth) else "low" if against and not agree else "medium"
                return {**out, **p, "location_source": "ihmcl_plaza_master_2023", "source_url": MASTER_URL, "matched_name": p["name"], "agreeing": " ; ".join(agree),
                        "confidence": grade, "km_to_osm_toll_booth": round(beside, 2), "note": note}
        from_map = [p for p in kept if p["source"] == "named"]
        if wanted | said:          # the map must agree with the district the list or the page names
            from_map = [p for p in from_map if p["polygon"] in wanted | said]
        else:
            from_map = [p for p in from_map if p["tier"] <= 3]          # with no list to go by, only the same name
        if from_map:
            top = min(p["tier"] for p in from_map)
            best = [p for p in from_map if p["tier"] == top]
            spread = max(float(kilometres(a["lat"], a["lon"], b["lat"], b["lon"])) for a in best for b in best)
            if spread <= SAME_KM:          # a name found beside two different plazas decides nothing
                p = max(best, key=lambda p: (p["score"], -p["row"]))
                agree, against, note = judged(p["lat"], p["lon"], p["polygon"])
                grade = ("high" if agree else "medium") if top <= 3 else "medium"
                return {**out, **p, "location_source": named.source[p["row"]], "source_url": OSM_URL, "matched_name": p["name"], "agreeing": " ; ".join(agree),
                        "confidence": grade, "km_to_osm_toll_booth": 0.0, "note": ""}
            reasons.append("OpenStreetMap has the name beside two different toll booths")
        district = said if said else wanted if not wanted or len(wanted) == 1 else set()
        if len(district) == 1:          # no point: the district a page or the list names, if it is in reach of the plaza's offices
            polygon = next(iter(district))
            passed, km = reach(polygon, pius, ros, bool(said), plaza.plaza_id)          # a page read by hand may lean on the regional office, the list alone may not
            if passed:
                agree = (["list_district"] if polygon in wanted else []) + (["page_read_by_hand"] if said else [])
                against = bool(said and wanted and polygon not in wanted)
                return {**out, "tier": 9, "score": np.nan, "kind": "district_only", "lat": np.nan, "lon": np.nan, "polygon": polygon, "rule": passed, "km": km,
                        "location_source": "page_read_by_hand" if said else "ihmcl_fee_plaza_list_2025", "source_url": " ; ".join(dict.fromkeys(page.evidence_url)) if said else LIST_URL,
                        "matched_name": row["name"] if rows else "", "agreeing": " ; ".join(agree) if said else "", "confidence": "medium" if said else "low",
                        "km_to_osm_toll_booth": np.nan,
                        "note": "no coordinates: the district a page read by hand names" + (", which is not the list's" if against else "") if said else "no coordinates: only the district the list names"}
            reasons.append(f"the district named ({polys.district[polygon]}) is {km:.0f} km from the located plazas of the plaza's offices" if km == km else "its offices have no located plaza to compare with")
        elif len(wanted) > 1:
            reasons.append("the list names more than one district")
        elif rows:
            reasons.append(f"in the list, but its district column ({row.state}, {row.district}) could not be read as a district of that state")
        if not found:
            reasons.append("name found in neither list nor beside a mapped toll booth")
        return {**out, "reason": " ; ".join(dict.fromkeys(reasons)) or "name found only on the map, and not within reach of the plaza's offices"}

    extra = pd.DataFrame(columns=["plaza_id", "piu", "lat", "lon"])
    for _ in range(2):          # second pass: units with no plaza in plazas.csv lean on the firm placements of the first
        tried = [place(plaza, extra) for plaza in todo.itertuples()]
        chosen = [c for c in tried if "reason" not in c]
        firm = {c["plaza_id"]: c for c in chosen if c["confidence"] == "high" and c["rule"] != "project_unit_new" and c["lat"] == c["lat"]}
        extra = pd.DataFrame([{"plaza_id": r.plaza_id, "piu": office(piu), "lat": firm[r.plaza_id]["lat"], "lon": firm[r.plaza_id]["lon"]}
                              for r in todo.itertuples() if r.plaza_id in firm for piu in split(r.piu)], columns=["plaza_id", "piu", "lat", "lon"])
    base = todo[["plaza_id", "names_printed", "piu", "ro", "first_month", "last_month", "transactions_total"]]
    out = base.merge(pd.DataFrame(chosen), on="plaza_id")
    out["state"], out["polygon_name"], out["district"] = out.polygon.map(polys.state), out.polygon.map(polys.district), out.polygon.map(labels)
    out = out.rename(columns={"lat": "latitude", "lon": "longitude", "kind": "match_kind", "rule": "acceptance_rule", "km": "km_to_nearest_located_plaza_of_office",
                              "agreeing": "agreeing_sources"})
    out["km_to_nearest_located_plaza_of_office"] = out.km_to_nearest_located_plaza_of_office.round(1)
    columns = ["plaza_id", "names_printed", "piu", "ro", "transactions_total", "latitude", "longitude", "location_source", "source_url", "match_kind", "matched_name",
               "confidence", "state", "district", "polygon_name", "acceptance_rule", "km_to_nearest_located_plaza_of_office", "agreeing_sources", "km_to_osm_toll_booth",
               "netc_code", "list_name", "list_state", "list_district", "list_highway", "note", "evidence_url", "hand_note"]
    out[columns].to_csv(FOLDER / "plazas_located.csv", index=False)
    left = base.merge(pd.DataFrame([c for c in tried if "reason" in c])[["plaza_id", "list_name", "list_state", "list_district", "list_highway", "reason"]], on="plaza_id")
    left.to_csv(FOLDER / "plazas_not_located.csv", index=False)
    seen = pd.read_csv(FOLDER / "hand_check_top40.csv")          # the 40 busiest placements, each looked at by a person: must still be the rows looked at
    top = out.head(40)
    assert seen.plaza_id.tolist() == top.plaza_id.tolist() and np.allclose(seen.latitude, top.latitude, equal_nan=True) and np.allclose(seen.longitude, top.longitude, equal_nan=True) and seen.confidence.tolist() == top.confidence.tolist()

    # how good the two lists are, measured on the plazas prepare_fastag_tolls.py had already placed
    rows = []
    for r in placed.itertuples():
        names = split(r.names_printed)
        a = sorted({i for n in names for i in exact["master"].get(letters(n), [])} | {i for n in names for f in forms(n) for i in index["master"].get(f, [])})
        b = sorted({i for n in names for i in exact["listed"].get(letters(n), [])} | {i for n in names for f in forms(n) for i in index["listed"].get(f, [])})
        if len(a) == 1 and master.polygon[a[0]] >= 0:
            rows.append({"plaza_id": r.plaza_id, "check": "master", "km": float(kilometres(r.latitude, r.longitude, master.lat[a[0]], master.lon[a[0]])),
                         "agrees": master.polygon[a[0]] == r.polygon, "already_placed_by": f"{r.location_source} {r.match_kind}"})
        if len(b) == 1 and listed.polygons[b[0]]:
            rows.append({"plaza_id": r.plaza_id, "check": "list", "km": np.nan, "agrees": r.polygon in listed.polygons[b[0]], "already_placed_by": f"{r.location_source} {r.match_kind}"})
    measured = pd.DataFrame(rows)
    both = measured.pivot(index="plaza_id", columns="check", values="agrees").dropna().astype(bool)
    close_by = set(measured[measured.check.eq("master") & measured.km.le(1)].plaza_id)
    lines = []
    for label, part in (("all already-placed plazas found under one name", measured), ("of which placed from the highway authority's list by the same name", measured[measured.already_placed_by.eq("nhai_tis_2022 same_name")])):
        m, l = part[part.check.eq("master")], part[part.check.eq("list")]
        lines += [{"compared": label, "measure": "plaza master point: plazas compared", "value": len(m)},
                  {"compared": label, "measure": "plaza master point: share within 1 km of the earlier point", "value": round(m.km.le(1).mean(), 4)},
                  {"compared": label, "measure": "plaza master point: share within 10 km", "value": round(m.km.le(10).mean(), 4)},
                  {"compared": label, "measure": "plaza master point: share in the same district polygon", "value": round(m.agrees.mean(), 4)},
                  {"compared": label, "measure": "fee plaza list district: plazas compared", "value": len(l)},
                  {"compared": label, "measure": "fee plaza list district: share naming the polygon of the earlier point", "value": round(l.agrees.mean(), 4)}]
    firm = measured[measured.check.eq("list") & measured.plaza_id.isin(close_by)]
    lines += [{"compared": "plazas where the plaza master and the earlier point lie within 1 km of each other", "measure": "fee plaza list district: plazas compared", "value": len(firm)},
              {"compared": "plazas where the plaza master and the earlier point lie within 1 km of each other", "measure": "fee plaza list district: share naming that polygon", "value": round(firm.agrees.mean(), 4)},
              {"compared": "already-placed plazas found in both lists", "measure": "plazas compared", "value": len(both)},
              {"compared": "already-placed plazas found in both lists", "measure": "share where master point and list district both name the earlier point's polygon", "value": round((both.master & both["list"]).mean(), 4)},
              {"compared": "already-placed plazas found in both lists", "measure": "share where only the master point does", "value": round((both.master & ~both["list"]).mean(), 4)},
              {"compared": "already-placed plazas found in both lists", "measure": "share where only the list district does", "value": round((~both.master & both["list"]).mean(), 4)},
              {"compared": "already-placed plazas found in both lists", "measure": "share where neither does", "value": round((~both.master & ~both["list"]).mean(), 4)}]
    joined = [(master.polygon[code_row[int(c)]], p) for c, p in zip(listed.code, listed.polygons) if pd.notna(c) and int(c) in code_row and p and master.polygon[code_row[int(c)]] >= 0]
    lines += [{"compared": "all plazas the two lists share a code for", "measure": "plazas compared", "value": len(joined)},
              {"compared": "all plazas the two lists share a code for", "measure": "share where the master point lies in the district the list names", "value": round(float(np.mean([k in p for k, p in joined])), 4)}]
    pd.DataFrame(lines).to_csv(FOLDER / "checks_lists.csv", index=False)

    # back-test: the same rules run on the plazas already placed, as if they had no place and without themselves among the located plazas
    back = []
    for plaza in placed.itertuples():
        c = place(plaza, extra)
        point = "reason" not in c and c["lat"] == c["lat"]
        back.append({"confidence": "not placed" if "reason" in c else c["confidence"], "placed_as": "nothing" if "reason" in c else "point" if point else "district only",
                     "same_polygon": "reason" not in c and c["polygon"] == plaza.polygon,
                     "km": float(kilometres(c["lat"], c["lon"], plaza.latitude, plaza.longitude)) if point else np.nan,
                     "from_authority_list": f"{plaza.location_source} {plaza.match_kind}" == "nhai_tis_2022 same_name",
                     "plaza_id": plaza.plaza_id, "piu": plaza.piu, "transactions_total": plaza.transactions_total,
                     "earlier_source": plaza.location_source, "earlier_match_kind": plaza.match_kind, "earlier_matched_name": plaza.matched_name,
                     "earlier_latitude": plaza.latitude, "earlier_longitude": plaza.longitude, "earlier_state": plaza.state, "earlier_polygon_name": plaza.polygon_name,
                     "new_latitude": c.get("lat"), "new_longitude": c.get("lon"), "new_state": "" if "reason" in c else polys.state[c["polygon"]],
                     "new_polygon_name": "" if "reason" in c else polys.district[c["polygon"]], "new_source": c.get("location_source", ""),
                     "new_matched_name": c.get("matched_name", ""), "agreeing_sources": c.get("agreeing", ""), "list_district": c.get("list_district", ""),
                     "list_highway": c.get("list_highway", "")})
    back = pd.DataFrame(back)
    doubt = back[back.confidence.eq("high") & ~back.same_polygon].sort_values("transactions_total", ascending=False).rename(columns={"km": "km_between"})
    doubt = doubt.assign(km_between=doubt.km_between.round(1))[["plaza_id", "piu", "transactions_total", "earlier_source", "earlier_match_kind", "earlier_matched_name", "earlier_latitude",
                                                                 "earlier_longitude", "earlier_state", "earlier_polygon_name", "new_latitude", "new_longitude", "new_state", "new_polygon_name",
                                                                 "km_between", "new_source", "new_matched_name", "agreeing_sources", "list_district", "list_highway"]]
    doubt.to_csv(FOLDER / "earlier_placements_in_doubt.csv", index=False)
    tested = []
    for label, part in (("all 776 already-placed plazas", back), ("of which placed earlier from the highway authority's list by the same name", back[back.from_authority_list])):
        for (grade, kind), g in part.groupby(["confidence", "placed_as"]):
            tested.append({"compared": label, "confidence": grade, "placed_as": kind, "plazas": len(g),
                           "share_in_same_district_polygon": round(g.same_polygon.mean(), 4) if kind != "nothing" else np.nan,
                           "share_within_10_km": round(g.km.le(10).mean(), 4) if kind == "point" else np.nan})
    tested = pd.DataFrame(tested)
    tested.to_csv(FOLDER / "checks_backtest.csv", index=False)

    # share of each year's transactions placed, before and after
    months = months[months.year.between(2022, 2026)]
    grade = out.set_index("plaza_id").confidence
    months = months.assign(before=months.plaza_id.isin(placed.plaza_id), grade=months.plaza_id.map(grade),
                           point=months.plaza_id.isin(out[out.latitude.notna()].plaza_id))
    table = []
    for year, part in list(months.groupby("year")) + [("2022-2026", months)]:
        total = part.transactions.sum()
        share = lambda mask: round(part.transactions[mask].sum() / total, 4)
        table.append({"year": year, "transactions": int(total), "plazas": part.plaza_id.nunique(), "share_placed_before": share(part.before),
                      "share_placed_after_all": share(part.before | part.grade.notna()), "share_placed_after_with_coordinates": share(part.before | part.point),
                      "share_placed_after_high_and_medium": share(part.before | part.grade.isin(["high", "medium"])),
                      "share_placed_after_high_only": share(part.before | part.grade.eq("high")),
                      "added_high": share(part.grade.eq("high")), "added_medium": share(part.grade.eq("medium")), "added_low": share(part.grade.eq("low")),
                      "share_still_unplaced": share(~part.before & part.grade.isna())})
    table = pd.DataFrame(table)
    table.to_csv(FOLDER / "checks.csv", index=False)

    total = todo.transactions_total.sum()
    print(f"{len(todo)} plazas without a place, {total:,} transactions; placed here: {len(out)} ({out.transactions_total.sum() / total:.1%} of those transactions)")
    print(out.groupby("confidence").agg(plazas=("plaza_id", "size"), transactions=("transactions_total", "sum")).assign(share=lambda d: (d.transactions / total).round(4)).to_string())
    print(out.groupby(["location_source", "match_kind", "confidence"]).agg(plazas=("plaza_id", "size"), transactions=("transactions_total", "sum")).assign(share=lambda d: (d.transactions / total).round(4)).to_string())
    print(out.groupby("acceptance_rule").agg(plazas=("plaza_id", "size"), transactions=("transactions_total", "sum")).to_string())
    print(pd.DataFrame(lines).to_string(index=False))
    print(tested.to_string(index=False))
    print("already-placed plazas that these rules put, with high confidence, in another district polygon:", len(doubt), f"{doubt.transactions_total.sum():,} transactions;",
          "more than 10 km from the earlier point:", int(doubt.km_between.gt(10).sum()))
    print(table.to_string(index=False))
    print("hand check of the 40 busiest placements:", seen.on_the_highway_under_that_unit.value_counts().to_dict(),
          "; a mapped toll booth within 0.3 km for", int(seen.km_to_osm_toll_booth.le(0.3).sum()), "of the", int(seen.latitude.notna().sum()), "with a point")
    print("not located:", len(left), f"{left.transactions_total.sum():,}", "; the busiest:", ", ".join(left.plaza_id.head(15)))


if __name__ == "__main__":
    main()
