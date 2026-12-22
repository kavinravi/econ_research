"""Check the hand-compiled road-opening tables and write them with PhonePe Pulse district labels.

Reads   data/highway_openings/hand_openings.csv    one line per opened stretch of road
        data/highway_openings/hand_districts.csv   one line per stretch and district, district by its everyday name
Writes  data/highway_openings/openings.csv
        data/highway_openings/districts.csv        the same lines with the Pulse `state`, `district` and `polygon_name`
        data/highway_openings/checks.csv           per stretch: district lines by role, and whether its districts touch

Run from the repository root or from analysis/:   python3 -I analysis/prepare_highway_openings.py
Standalone: it imports nothing from the repository. It reads no payment data. The only other files it
opens are the list of Pulse district labels with their polygons (data/boundaries/pulse_district_centroids.csv)
and the district polygons (data/boundaries/raw/geoBoundaries-IND-ADM2_simplified.geojson).

To change a row, edit the hand_ files and run this again; do not edit openings.csv or districts.csv.
The script stops with a list if a district name cannot be matched to a Pulse label, a date does not
parse, a stretch has no district line, or a district line names a stretch that does not exist.
"""
import collections
import csv
import datetime as dt
import json
import os
import re
import sys

import shapely
from shapely.geometry import shape

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
OUT = os.path.join(DATA, "highway_openings")
FIRST, LAST = dt.date(2019, 1, 1), dt.date(2026, 11, 30)

KINDS = {"greenfield expressway", "bypass or ring road", "major bridge or sea link", "tunnel on a highway"}
ROLES = ["terminal", "served", "bypassed"]
EXPECTED = {"up", "down", "unclear"}
PRECISION = {"day", "month", "on_or_before"}
SAYS = {"trade", "traffic", "routing"}  # what the source beside a district line reports

OPEN_COLS = ["stretch_id", "road", "stretch", "length_km", "opened", "date_precision", "kind", "tolled_from",
             "source_url", "note"]
DIST_COLS = ["stretch_id", "road", "stretch", "opened", "date_precision", "kind", "state", "district",
             "polygon_name", "role", "expected", "evidence", "source_says", "other_roles_same_polygon",
             "new_road_in_same_district",
             "town", "basis"]

# Everyday or older names -> the name PhonePe Pulse uses (without the word "district"), by state.
ALIASES = {
    "andhra pradesh": {"anantapur": "ananthapuramu", "nellore": "sri potti sriramulu nellore", "kadapa": "ysr kadapa",
                       "ysr": "ysr kadapa", "konaseema": "dr br ambedkar konaseema", "sri sathya sai": "sri sathyasai",
                       "alluri sitarama raju": "alluri sitharama raju", "ntr district": "ntr",
                       "anakapalle": "anakapalli", "spsr nellore": "sri potti sriramulu nellore"},
    "assam": {"kamrup metro": "kamrup metropolitan", "kamrup rural": "kamrup", "karimganj": "sribhumi"},
    "bihar": {"east champaran": "purbi champaran", "purba champaran": "purbi champaran",
              "west champaran": "pashchim champaran", "purnia": "purnea", "kaimur bhabua": "kaimur"},
    "chhattisgarh": {"baloda bazar": "balodabazar bhatapara", "balodabazar": "balodabazar bhatapara",
                     "kanker": "north bastar kanker", "janjgir-champa": "janjgir champa",
                     "gaurela-pendra-marwahi": "gaurela pendra marwahi", "kawardha": "kabirdham",
                     "koriya": "korea", "sarangarh-bilaigarh": "sarangarh bilaigarh"},
    "delhi": {"north delhi": "north", "south delhi": "south", "east delhi": "east", "west delhi": "west",
              "central delhi": "central", "north west delhi": "north west", "north east delhi": "north east",
              "south west delhi": "south west", "south east delhi": "south east"},
    "gujarat": {"kutch": "kachchh", "banas kantha": "banaskantha", "sabar kantha": "sabarkantha",
                "panchmahal": "panchmahals", "panch mahals": "panchmahals", "chhota udaipur": "chhotaudepur",
                "chhota udepur": "chhotaudepur", "mehsana": "mahesana", "dang": "dangs", "ahmadabad": "ahmedabad",
                "vav-tharad": "vav tharad", "dohad": "dahod"},
    "haryana": {"gurgaon": "gurugram", "mewat": "nuh"},
    "himachal pradesh": {"lahaul spiti": "lahaul and spiti", "lahaul-spiti": "lahaul and spiti"},
    "jammu and kashmir": {"bandipora": "bandipore", "badgam": "budgam", "shupiyan": "shopian", "punch": "poonch",
                          "baramula": "baramulla"},
    "jharkhand": {"hazaribagh": "hazaribag", "kodarma": "koderma", "purbi singhbhum": "east singhbhum",
                  "pashchimi singhbhum": "west singhbhum", "saraikela kharsawan": "seraikela kharsawan",
                  "seraikela-kharsawan": "seraikela kharsawan"},
    "karnataka": {"ramanagara": "bengaluru south", "ramanagaram": "bengaluru south", "bangalore rural": "bengaluru rural",
                  "bangalore urban": "bengaluru urban", "bangalore": "bengaluru urban", "bengaluru": "bengaluru urban",
                  "mysore": "mysuru", "tumkur": "tumakuru", "belgaum": "belagavi", "bellary": "ballari",
                  "gulbarga": "kalaburagi", "bijapur": "vijayapura", "shimoga": "shivamogga",
                  "chikmagalur": "chikkamagaluru", "chikkaballapura": "chikkaballapur", "bagalkot": "bagalkote",
                  "yadgir": "yadgiri", "davangere": "davanagere", "chamarajanagara": "chamarajanagar",
                  # Bengaluru Rural district was renamed Bengaluru North in 2025; Pulse keeps the old name
                  "bengaluru north": "bengaluru rural"},
    "kerala": {"kasaragod": "kasargod", "trivandrum": "thiruvananthapuram"},
    "ladakh": {"leh": "leh ladakh"},
    "madhya pradesh": {"hoshangabad": "narmadapuram", "narsimhapur": "narsinghpur", "east nimar": "khandwa",
                       "west nimar": "khargone", "agar": "agar malwa"},
    "maharashtra": {"ahmednagar": "ahilyanagar", "ahmadnagar": "ahilyanagar", "aurangabad": "chhatrapati sambhaji nagar",
                    "chhatrapati sambhajinagar": "chhatrapati sambhaji nagar", "osmanabad": "dharashiv",
                    "bid": "beed", "buldana": "buldhana", "gondiya": "gondia", "raigarh": "raigad",
                    "mumbai city": "mumbai"},
    "meghalaya": {"ribhoi": "ri bhoi"},
    "odisha": {"anugul": "angul", "baleshwar": "balasore", "baudh": "boudh", "debagarh": "deogarh",
               "jagatsinghapur": "jagatsinghpur", "jajapur": "jajpur", "khurda": "khordha", "keonjhar": "kendujhar",
               "nabarangapur": "nabarangpur", "sonepur": "subarnapur", "bolangir": "balangir"},
    "punjab": {"firozpur": "ferozepur", "mohali": "sas nagar", "sahibzada ajit singh nagar": "sas nagar",
               "nawanshahr": "shaheed bhagat singh nagar", "shahid bhagat singh nagar": "shaheed bhagat singh nagar",
               "muktsar": "sri muktsar sahib", "ropar": "rupnagar", "tarn taran sahib": "tarn taran"},
    "rajasthan": {"chittaurgarh": "chittorgarh", "dhaulpur": "dholpur", "jalor": "jalore", "jhunjhunun": "jhunjhunu",
                  "ganganagar": "sri ganganagar", "kotputli-behror": "kotputli behror",
                  "khairthal-tijara": "khairthal tijara", "didwana-kuchaman": "deedwana kuchaman",
                  "didwana kuchaman": "deedwana kuchaman"},
    "sikkim": {"east sikkim": "gangtok", "west sikkim": "gyalshing", "north sikkim": "mangan", "south sikkim": "namchi"},
    "tamil nadu": {"kanchipuram": "kancheepuram", "kanyakumari": "kanniyakumari", "nilgiris": "the nilgiris",
                   "tuticorin": "thoothukudi", "thoothukkudi": "thoothukudi", "trichy": "tiruchirappalli",
                   "tirupattur": "tirupathur", "villupuram": "viluppuram", "thiruvallur": "tiruvallur",
                   "thiruvarur": "tiruvarur", "chengalpet": "chengalpattu", "tiruchirapalli": "tiruchirappalli"},
    "telangana": {"ranga reddy": "rangareddy", "medchal-malkajgiri": "medchal malkajgiri",
                  "medchal": "medchal malkajgiri", "yadadri": "yadadri bhuvanagiri",
                  "bhadradri": "bhadradri kothagudem", "warangal urban": "hanumakonda", "warangal rural": "warangal",
                  "komaram bheem": "kumuram bheem asifabad", "jayashankar": "jayashankar bhupalpally",
                  "jogulamba": "jogulamba gadwal", "sircilla": "rajanna sircilla"},
    "uttar pradesh": {"allahabad": "prayagraj", "faizabad": "ayodhya", "rae bareli": "raebareli",
                      "bara banki": "barabanki", "baghpat": "bagpat", "gautam buddha nagar": "gautambuddha nagar",
                      "gautam buddh nagar": "gautambuddha nagar", "noida": "gautambuddha nagar",
                      "kanpur": "kanpur nagar", "badaun": "budaun", "badayun": "budaun", "kheri": "lakhimpur kheri",
                      "sant ravidas nagar": "bhadohi", "jyotiba phule nagar": "amroha", "kanshiram nagar": "kasganj",
                      "mahamaya nagar": "hathras", "mahrajganj": "maharajganj", "shrawasti": "shravasti",
                      "siddharth nagar": "siddharthnagar", "bulandshahar": "bulandshahr"},
    "uttarakhand": {"hardwar": "haridwar", "pauri": "pauri garhwal", "garhwal": "pauri garhwal", "tehri": "tehri garhwal"},
    "west bengal": {"north 24 parganas": "north twenty four parganas", "south 24 parganas": "south twenty four parganas",
                    "hugli": "hooghly", "haora": "howrah", "barddhaman": "purba bardhaman",
                    "east bardhaman": "purba bardhaman", "west bardhaman": "paschim bardhaman",
                    "east midnapore": "purba medinipur", "west midnapore": "paschim medinipur",
                    "koch bihar": "cooch behar", "darjiling": "darjeeling", "maldah": "malda", "puruliya": "purulia",
                    "east medinipur": "purba medinipur", "west medinipur": "paschim medinipur"},
}
STATE_ALIASES = {"jammu & kashmir": "jammu and kashmir", "j&k": "jammu and kashmir", "nct of delhi": "delhi",
                 "orissa": "odisha", "pondicherry": "puducherry", "uttaranchal": "uttarakhand",
                 "dadra and nagar haveli": "dadra and nagar haveli and daman and diu",
                 "daman and diu": "dadra and nagar haveli and daman and diu",
                 "andaman & nicobar": "andaman and nicobar islands"}


def squash(text):
    return re.sub(r"[^a-z0-9]", "", text.lower().replace("&", "and"))


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def pulse_labels():
    """(state, squashed name) -> (pulse district label, polygon name), for labels that have a polygon."""
    table, by_state = {}, collections.defaultdict(dict)
    for r in read(os.path.join(DATA, "boundaries", "pulse_district_centroids.csv")):
        if r["polygon_source"] == "none":
            continue
        name = r["district"][:-len(" district")] if r["district"].endswith(" district") else r["district"]
        table[(r["state"], squash(name))] = (r["district"], r["polygon_name"], float(r["latitude"]), float(r["longitude"]))
        by_state[r["state"]][name] = r["district"]
    return table, by_state


def match(state, district, table):
    state = state.strip().lower()
    state = STATE_ALIASES.get(state, state)
    name = re.sub(r"\s+district$", "", district.strip().lower())
    name = ALIASES.get(state, {}).get(name, name)
    return state, table.get((state, squash(name)))


def polygons(used, table):
    """Geometry for each (state, polygon_name) in use. Seven polygon names occur in two states; the one
    nearest the Pulse district's own centre is taken."""
    path = os.path.join(DATA, "boundaries", "raw", "geoBoundaries-IND-ADM2_simplified.geojson")
    with open(path, encoding="utf-8") as f:
        feats = json.load(f)["features"]
    by_name = collections.defaultdict(list)
    for ft in feats:
        by_name[ft["properties"]["shapeName"]].append(shapely.make_valid(shape(ft["geometry"])))
    centre = {}
    for (state, _), (_, poly, lat, lon) in table.items():
        centre.setdefault((state, poly), shapely.Point(lon, lat))
    out = {}
    for key in used:
        cands = by_name.get(key[1], [])
        if cands:
            out[key] = min(cands, key=lambda g: g.distance(centre[key]))
    return out


def groups(keys, geom):
    """Number of connected groups among the polygons, two polygons being joined when they touch
    (within about 2 km, because the outlines are simplified)."""
    keys = [k for k in dict.fromkeys(keys) if k in geom]
    parent = {k: k for k in keys}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if geom[a].distance(geom[b]) < 0.02:
                parent[find(a)] = find(b)
    return len({find(k) for k in keys})


def main():
    table, by_state = pulse_labels()
    openings = read(os.path.join(OUT, "hand_openings.csv"))
    districts = read(os.path.join(OUT, "hand_districts.csv"))
    problems = []

    ids = collections.Counter(o["stretch_id"] for o in openings)
    problems += ["stretch_id used twice: " + k for k, n in ids.items() if n > 1]
    by_id = {o["stretch_id"]: o for o in openings}
    for o in openings:
        tag = o["stretch_id"]
        try:
            day = dt.date.fromisoformat(o["opened"])
            if not FIRST <= day <= LAST:
                problems.append(f"{tag}: opened {o['opened']} is outside {FIRST} to {LAST}")
            if o["date_precision"] == "month" and day.day != 15:
                problems.append(f"{tag}: month precision must be written as the 15th")
        except ValueError:
            problems.append(f"{tag}: opened '{o['opened']}' is not a date")
        if o["tolled_from"]:
            try:
                dt.date.fromisoformat(o["tolled_from"])
            except ValueError:
                problems.append(f"{tag}: tolled_from '{o['tolled_from']}' is not a date")
        if o["date_precision"] not in PRECISION:
            problems.append(f"{tag}: date_precision '{o['date_precision']}'")
        if o["kind"] not in KINDS:
            problems.append(f"{tag}: kind '{o['kind']}'")
        if "http" not in o["source_url"]:
            problems.append(f"{tag}: no source address")
        try:
            float(o["length_km"] or 0)  # blank = length not found
        except ValueError:
            problems.append(f"{tag}: length_km '{o['length_km']}'")

    out_rows, unmatched = [], []
    for d in districts:
        tag = d["stretch_id"]
        if tag not in by_id:
            problems.append(f"district line for unknown stretch {tag}")
            continue
        state, hit = match(d["state"], d["district"], table)
        if hit is None:
            unmatched.append((tag, d["state"], d["district"]))
            continue
        if d["role"] not in ROLES:
            problems.append(f"{tag} {d['district']}: role '{d['role']}'")
        if d["expected"] not in EXPECTED:
            problems.append(f"{tag} {d['district']}: expected '{d['expected']}'")
        if d["evidence"] not in ("source", "geometry"):
            problems.append(f"{tag} {d['district']}: evidence '{d['evidence']}'")
        if d["evidence"] == "geometry" and not d["basis"].startswith("geometry only"):
            problems.append(f"{tag} {d['district']}: geometry evidence but basis is not 'geometry only'")
        if d["evidence"] == "source" and "http" not in d["basis"]:
            problems.append(f"{tag} {d['district']}: source evidence but no address in basis")
        if (d["evidence"] == "source") != (d["source_says"] in SAYS) or (d["evidence"] != "source" and d["source_says"]):
            problems.append(f"{tag} {d['district']}: source_says '{d['source_says']}' does not fit evidence '{d['evidence']}'")
        o = by_id[tag]
        out_rows.append({"stretch_id": tag, "road": o["road"], "stretch": o["stretch"], "opened": o["opened"],
                         "date_precision": o["date_precision"], "kind": o["kind"], "state": state, "district": hit[0], "polygon_name": hit[1], "role": d["role"],
                         "expected": d["expected"], "evidence": d["evidence"], "town": d["town"], "basis": d["basis"],
                         "source_says": d["source_says"],
                         "new_road_in_same_district": d["new_road_in_same_district"]})
    if unmatched:
        print("district names not matched to a Pulse label:")
        for tag, state, name in unmatched:
            st = STATE_ALIASES.get(state.strip().lower(), state.strip().lower())
            print(f"  {tag}: {state} / {name}   (labels in that state: {', '.join(sorted(by_state.get(st, {})))[:400]})")
    seen = collections.Counter((r["stretch_id"], r["state"], r["district"], r["role"]) for r in out_rows)
    problems += [f"same district and role twice in one stretch: {k}" for k, n in seen.items() if n > 1]
    have = {r["stretch_id"] for r in out_rows}
    problems += [f"stretch without a district line: {o['stretch_id']}" for o in openings if o["stretch_id"] not in have]
    if problems or unmatched:
        print("\n".join(problems))
        sys.exit(f"{len(problems)} problems, {len(unmatched)} unmatched district names: nothing written")

    # The unit of analysis is the polygon (several Pulse labels can share one). For each line: which other
    # roles does the same polygon have for the same stretch; and, for bypassed lines, does the new road itself
    # run inside the polygon (yes when the polygon also has a served or terminal line, else the hand value).
    roles_here = collections.defaultdict(set)
    for r in out_rows:
        roles_here[(r["stretch_id"], r["state"], r["polygon_name"])].add(r["role"])
    for r in out_rows:
        others = roles_here[(r["stretch_id"], r["state"], r["polygon_name"])] - {r["role"]}
        r["other_roles_same_polygon"] = " and ".join(k for k in ROLES if k in others)
        hand = r["new_road_in_same_district"]
        if r["role"] != "bypassed":
            if hand:
                problems.append(f"{r['stretch_id']} {r['district']}: new_road_in_same_district is for bypassed lines only")
        elif others:
            r["new_road_in_same_district"] = "yes"
        elif hand not in ("yes", "no", "unsure"):
            problems.append(f"{r['stretch_id']} {r['district']}: bypassed line needs new_road_in_same_district")
    if problems:
        print("\n".join(problems))
        sys.exit(f"{len(problems)} problems: nothing written")

    openings.sort(key=lambda o: (o["opened"], o["road"], o["stretch"]))
    order = {o["stretch_id"]: i for i, o in enumerate(openings)}
    out_rows.sort(key=lambda r: (order[r["stretch_id"]], ROLES.index(r["role"]), r["state"], r["district"]))
    write(os.path.join(OUT, "openings.csv"), OPEN_COLS, openings)
    write(os.path.join(OUT, "districts.csv"), DIST_COLS, out_rows)

    geom = polygons({(r["state"], r["polygon_name"]) for r in out_rows}, table)
    checks = []
    for o in openings:
        rows = [r for r in out_rows if r["stretch_id"] == o["stretch_id"]]
        n = collections.Counter(r["role"] for r in rows)
        checks.append({"stretch_id": o["stretch_id"], "road": o["road"], "stretch": o["stretch"], "opened": o["opened"],
                       "terminal": n["terminal"], "served": n["served"], "bypassed": n["bypassed"],
                       "polygons": len({(r["state"], r["polygon_name"]) for r in rows}),
                       "groups_of_touching_polygons": groups([(r["state"], r["polygon_name"]) for r in rows], geom)})
    write(os.path.join(OUT, "checks.csv"), ["stretch_id", "road", "stretch", "opened", "terminal", "served", "bypassed",
                                            "polygons", "groups_of_touching_polygons"], checks)

    print(f"{len(openings)} stretches on {len({o['road'] for o in openings})} roads; {len(out_rows)} district lines, "
          f"{len({(r['state'], r['district']) for r in out_rows})} Pulse districts on "
          f"{len({(r['state'], r['polygon_name']) for r in out_rows})} polygons; 0 unmatched")
    print("\n| year | stretches | km | " + " | ".join(ROLES) + " |\n|---|---|---|---|---|---|")
    years = sorted({o["opened"][:4] for o in openings})
    for y in years + ["all"]:
        op = [o for o in openings if y == "all" or o["opened"][:4] == y]
        rr = collections.Counter(r["role"] for r in out_rows if y == "all" or r["opened"][:4] == y)
        print(f"| {y} | {len(op)} | {sum(float(o['length_km'] or 0) for o in op):,.0f} | " + " | ".join(str(rr[k]) for k in ROLES) + " |")
    print("\n| role | lines | expected up | down | unclear | with a source | geometry only |\n|---|---|---|---|---|---|---|")
    for k in ROLES:
        rr = [r for r in out_rows if r["role"] == k]
        e = collections.Counter(r["expected"] for r in rr)
        v = collections.Counter(r["evidence"] for r in rr)
        print(f"| {k} | {len(rr)} | {e['up']} | {e['down']} | {e['unclear']} | {v['source']} | {v['geometry']} |")
    print("\n| what the source reports | terminal | served | bypassed |\n|---|---|---|---|")
    for k in ("trade", "traffic", "routing"):
        print(f"| {k} | " + " | ".join(str(sum(r["role"] == ro and r["source_says"] == k for r in out_rows)) for ro in ROLES) + " |")
    print("\n| kind | stretches |\n|---|---|")
    for k, n in collections.Counter(o["kind"] for o in openings).most_common():
        print(f"| {k} | {n} |")
    print("\ndate precision:", dict(collections.Counter(o["date_precision"] for o in openings)))
    print("stretches with no length found:", sum(1 for o in openings if not o["length_km"]))
    by = [r for r in out_rows if r["role"] == "bypassed"]
    print("\n| bypassed lines | all | expected down | down with a source |\n|---|---|---|---|")
    for label, test in (("new road runs in the same polygon", "yes"), ("new road does not enter the polygon", "no"),
                        ("not sure", "unsure")):
        rr = [r for r in by if r["new_road_in_same_district"] == test]
        print(f"| {label} | {len(rr)} | {sum(r['expected'] == 'down' for r in rr)} | "
              f"{sum(r['expected'] == 'down' and r['evidence'] == 'source' for r in rr)} |")
    split = [c for c in checks if c["groups_of_touching_polygons"] > 1]
    print(f"\nstretches whose districts do not all touch ({len(split)}):")
    for c in split:
        print(f"  {c['stretch_id']}: {c['road']} / {c['stretch']} -> {c['groups_of_touching_polygons']} groups")


if __name__ == "__main__":
    main()
