"""District rainfall, centroids and public works for every district in the payments data.

The large inputs (rainfall grids, national boundary files, the national MGNREGA table)
are not stored in the repository. `python prepare_india.py fetch` downloads them into
.cache_raw/, and data/sources.csv records the size and hash of each file used.
"""

import json
import subprocess
import sys
import time

import numpy as np
import pandas as pd
import shapefile
import shapely
from prepare_pulse import DATA, normalize
from scipy import sparse
from scipy.io import netcdf_file
from shapely.geometry import shape
from shapely.ops import unary_union

CACHE = DATA.parent / ".cache_raw"
AGENT = "research-data-fetch/1.0"
GEOBOUNDARIES = ("https://www.geoboundaries.org/data/snapshots/"
                 "1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/IND/{0}/"
                 "geoBoundaries-IND-{0}.geojson")
CHIRPS = ("https://iridl.ldeo.columbia.edu/SOURCES/.UCSB/.CHIRPS/.{0}/.monthly/.global/.precipitation/"
          "X/(68E)/(97.6E)/RANGEEDGES/Y/(6N)/(37.6N)/RANGEEDGES/T/(Jan%20{1})/(Dec%20{2})/RANGEEDGES/data.nc")
MGNREGA = ("https://ckan.indiadataportal.com/dataset/12259aba-a89a-458d-bf04-1db040b05bfd/resource/"
           "c8027530-9633-4cd7-aff2-7975cc52a482/download/employment-generated.csv")
# The Census site refused connections when this was written, so its workbook comes from
# the Wayback Machine capture of the same address.
CENSUS = ("https://web.archive.org/web/20261204144126id_/https://censusindia.gov.in/nada/index.php/catalog/"
          "42526/download/46152/A-1_NO_OF_VILLAGES_TOWNS_HOUSEHOLDS_POPULATION_AND_AREA.xlsx")
DATAMEET = ("https://raw.githubusercontent.com/datameet/maps/5e8f101b1db1638a602feea26f49021d57f7f556/"
            "Districts/Census_2011/2011_Dist.{0}")
BLOCKS = [(y, min(y + 4, 2026)) for y in range(1981, 2027, 5)]

# The boundary file is geoBoundaries gbOpen ADM2 (735 districts, about 2020). The payments
# data use 790 districts on 2026 boundaries. Each payments district is given the polygon
# of the same district under an older spelling, or of the district(s) it was carved from.
# Keys and values are normalized names within the same state unless a state is named.
SPELLING = {
    "andaman and nicobar islands": {"nicobar": "nicobars"},
    "andhra pradesh": {"ananthapuramu": "anantapur", "ysr kadapa": "kadapa ysr"},
    "arunachal pradesh": {"lepa rada": "leparada"},
    "assam": {"sribhumi": "karimganj", "karbi anglong": "karbi anglong east",
              "west karbi anglong": "karbi anglong west"},
    "bihar": {"kaimur": "kaimur bhabua", "purbi champaran": "purba champaran", "purnea": "purnia"},
    "chhattisgarh": {"balodabazar bhatapara": "baloda bazar", "balrampur ramanujganj": "balrampur",
                     "bemetara": "bemetra", "dantewada": "dakshin bastar dantewada",
                     "gaurela pendra marwahi": "gaurella pendra marwahi", "kabirdham": "kabeerdham",
                     "korea": "koriya", "north bastar kanker": "uttar bastar kanker"},
    "gujarat": {"ahmedabad": "ahmadabad", "aravalli": "aravali", "banaskantha": "banas kantha",
                "botad": "batod", "chhotaudepur": "chhota udaipur", "dahod": "dohad",
                "dangs": "the dangs", "panchmahals": "panch mahals", "sabarkantha": "sabar kantha"},
    "haryana": {"gurugram": "gurgaon", "nuh": "mewat"},
    "himachal pradesh": {"lahaul and spiti": "lahul and spiti"},
    "jammu and kashmir": {"baramulla": "baramula", "budgam": "badgam", "poonch": "punch",
                          "shopian": "shupiyan"},
    "jharkhand": {"east singhbhum": "purbi singhbhum", "hazaribag": "hazaribagh", "koderma": "kodarma",
                  "seraikela kharsawan": "saraikela kharsawan", "west singhbhum": "pashchimi singhbhum"},
    "karnataka": {"bagalkote": "bagalkot", "ballari": "bellary", "belagavi": "belgaum",
                  "bengaluru rural": "bangalore rural", "bengaluru south": "ramanagara",
                  "bengaluru urban": "bangalore", "chikkaballapur": "chikkaballapura",
                  "chikkamagaluru": "chikmagalur", "kalaburagi": "gulbarga", "mysuru": "mysore",
                  "shivamogga": "shimoga", "tumakuru": "tumkur", "vijayapura": "bijapur",
                  "yadgiri": "yadgir"},
    "kerala": {"kasargod": "kasaragod"},
    "madhya pradesh": {"agar malwa": "agar", "khandwa": "khandwa east nimar",
                       "khargone": "khargone west nimar", "narmadapuram": "hoshangabad",
                       "narsinghpur": "narsimhapur"},
    "maharashtra": {"ahilyanagar": "ahmadnagar", "beed": "bid", "buldhana": "buldana",
                    "chhatrapati sambhaji nagar": "aurangabad", "dharashiv": "osmanabad",
                    "gondia": "gondiya", "raigad": "raigarh"},
    "meghalaya": {"ri bhoi": "ribhoi"},
    "mizoram": {"siaha": "saiha"},
    "odisha": {"angul": "anugul", "balasore": "baleshwar", "boudh": "baudh", "deogarh": "debagarh",
               "jagatsinghpur": "jagatsinghapur", "jajpur": "jajapur", "nabarangpur": "nabarangapur"},
    "punjab": {"ferozepur": "firozpur", "sas nagar": "sahibzada ajit singh nagar",
               "shaheed bhagat singh nagar": "shahid bhagat singh nagar", "sri muktsar sahib": "muktsar"},
    "rajasthan": {"chittorgarh": "chittaurgarh", "dholpur": "dhaulpur", "jalore": "jalor",
                  "jhunjhunu": "jhunjhunun", "sri ganganagar": "ganganagar"},
    "sikkim": {"gangtok": "east district", "gyalshing": "west district", "mangan": "north district",
               "namchi": "south district"},
    "tamil nadu": {"chengalpattu": "chengalputtu", "thoothukudi": "thoothukkudi",
                   "tiruvallur": "thiruvallur", "tiruvarur": "thiruvarur"},
    "telangana": {"bhadradri kothagudem": "bhadradri", "hanumakonda": "warangal u",
                  "hyderabad": "hydrabad", "jayashankar bhupalpally": "jayashankar",
                  "jogulamba gadwal": "jogulamba", "kumuram bheem asifabad": "komaram bheem",
                  "medchal malkajgiri": "medchal", "warangal": "warangal r",
                  "yadadri bhuvanagiri": "yadadri bhongiri"},
    "tripura": {"sepahijala": "sipahijula", "unakoti": "unokoti"},
    "uttar pradesh": {"amroha": "jyotiba phule nagar", "ayodhya": "faizabad", "bagpat": "baghpat",
                      "barabanki": "bara banki", "bhadohi": "sant ravidas nagar bhadohi",
                      "gautambuddha nagar": "gautam buddha nagar", "hathras": "mahamaya nagar",
                      "kasganj": "kanshiram nagar", "lakhimpur kheri": "kheri",
                      "maharajganj": "mahrajganj", "prayagraj": "allahabad", "raebareli": "rae bareli",
                      "shamli": "samli", "shravasti": "shrawasti"},
    "uttarakhand": {"haridwar": "hardwar", "pauri garhwal": "garhwal"},
    "west bengal": {"cooch behar": "koch bihar", "darjeeling": "darjiling", "hooghly": "hugli",
                    "howrah": "haora", "malda": "maldah", "paschim bardhaman": "paschim barddhaman",
                    "purba bardhaman": "barddhaman", "purulia": "puruliya"},
}
# Districts created after the boundary file was drawn, and the districts they came from.
PARENTS = {
    "andhra pradesh": {
        "alluri sitharama raju": ["visakhapatnam", "east godavari"], "anakapalli": ["visakhapatnam"],
        "annamayya": ["kadapa ysr", "chittoor"], "bapatla": ["guntur", "prakasam"],
        "dr br ambedkar konaseema": ["east godavari"], "eluru": ["west godavari", "krishna"],
        "kakinada": ["east godavari"], "markapuram": ["prakasam"], "nandyal": ["kurnool"],
        "ntr": ["krishna"], "palnadu": ["guntur"],
        "parvathipuram manyam": ["vizianagaram", "srikakulam"], "polavaram": ["east godavari"],
        "sri sathyasai": ["anantapur"], "tirupati": ["chittoor", "sri potti sriramulu nellore"]},
    "arunachal pradesh": {"bichom": ["west kameng", "east kameng"],
                          "itanagar capital complex": ["papum pare"],
                          "keyi panyor": ["lower subansiri"]},
    "assam": {"bajali": ["barpeta"], "tamulpur": ["baksa"]},
    "chhattisgarh": {"khairagarh chhuikhadan gandai": ["rajnandgaon"],
                     "manendragarh chirmiri bharatpur": ["koriya"],
                     "mohla manpur ambagarh chouki": ["rajnandgaon"], "sakti": ["janjgir champa"],
                     "sarangarh bilaigarh": ["raigarh", "baloda bazar"]},
    "delhi": {"central north": ["north", "central"], "old delhi": ["central"],
              "outer north": ["north west", "north"]},
    "goa": {"kushavati": ["south goa"]},
    "gujarat": {"vav tharad": ["banas kantha"]},
    "haryana": {"charkhi dadri": ["bhiwani"], "hansi": ["hisar"]},
    "karnataka": {"vijayanagara": ["bellary"]},
    "madhya pradesh": {"maihar": ["satna"], "mauganj": ["rewa"], "pandhurna": ["chhindwara"]},
    "meghalaya": {"eastern west khasi hills": ["west khasi hills"]},
    "nagaland": {"chumoukedima": ["dimapur"], "meluri": ["phek"], "niuland": ["dimapur"],
                 "noklak": ["tuensang"], "shamator": ["tuensang"], "tseminyu": ["kohima"]},
    "punjab": {"malerkotla": ["sangrur"]},
    "rajasthan": {"balotra": ["barmer"], "beawar": ["ajmer"], "deedwana kuchaman": ["nagaur"],
                  "deeg": ["bharatpur"], "khairthal tijara": ["alwar"],
                  "kotputli behror": ["jaipur", "alwar"], "phalodi": ["jodhpur"],
                  "salumber": ["udaipur"]},
    "sikkim": {"pakyong": ["east district"], "soreng": ["west district"]},
}
# Yanam belongs to Puducherry but lies inside the Andhra Pradesh state polygon.
ELSEWHERE = {("puducherry", "yanam"): ("andhra pradesh", ["yanam"])}
# Two districts in the payments data lie outside the boundary file and have one row each.
NO_POLYGON = {("jammu and kashmir", "mirpur"), ("jammu and kashmir", "muzaffarabad")}


def download(url, path, pause=3):
    if path.exists() and path.stat().st_size:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    for attempt in range(3):
        done = subprocess.run(["curl", "-sS", "-g", "-L", "-m", "3000", "-A", AGENT, "-o", str(part), url])
        if done.returncode == 0:
            part.rename(path)
            break
        time.sleep(20)
    else:
        raise RuntimeError(f"could not fetch {url}")
    time.sleep(pause)


def fetch():
    for level in ("ADM1", "ADM2"):
        download(GEOBOUNDARIES.format(level), CACHE / "boundaries" / f"geoBoundaries-IND-{level}.geojson")
    for product in ("v3p0", "v2p0"):
        for start, end in BLOCKS:
            download(CHIRPS.format(product, start, end),
                     CACHE / "chirps" / f"chirps_{product}_monthly_india_bbox_{start}_{end}.nc")
    download(MGNREGA, CACHE / "mgnrega" / "employment-generated.csv")
    download(CENSUS, CACHE / "census" / "A-1_2011.xlsx")
    for ext in ("shp", "dbf", "shx", "prj"):
        download(DATAMEET.format(ext), CACHE / "census" / "datameet" / f"2011_Dist.{ext}", pause=1)


def pulse_districts():
    d = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz")
    d = d[["state", "district"]].drop_duplicates()
    d["key"] = d.district.str.removesuffix(" district").map(normalize)
    return d.sort_values(["state", "key"]).reset_index(drop=True)


def boundary_polygons():
    """ADM2 polygons keyed by (state, district), the state found from the ADM1 polygons."""
    root = CACHE / "boundaries"
    states = []
    for f in json.loads((root / "geoBoundaries-IND-ADM1.geojson").read_text())["features"]:
        name = normalize(f["properties"]["shapeName"])
        name = {"andaman and nicobar": "andaman and nicobar islands"}.get(name, name)
        states.append((name, shape(f["geometry"]).buffer(0)))
    out = {}
    for f in json.loads((root / "geoBoundaries-IND-ADM2.geojson").read_text())["features"]:
        polygon = shape(f["geometry"]).buffer(0)
        point = polygon.representative_point()
        state = next((n for n, g in states if g.contains(point)), None)
        if state is None:  # Lakshadweep's islands fall outside its simplified state polygon
            state = min(states, key=lambda s: s[1].distance(point))[0]
        key = (state, normalize(f["properties"]["shapeName"]))
        assert key not in out, key
        out[key] = polygon
    return out


def district_match():
    """One row per payments district: the boundary polygons that stand in for it."""
    available = set(boundary_polygons())
    rows = []
    for state, district, key in pulse_districts().itertuples(index=False):
        if (state, key) in NO_POLYGON:
            continue
        if (state, key) in ELSEWHERE:
            poly_state, names, how = *ELSEWHERE[state, key], "exact"
        elif key in PARENTS.get(state, {}):
            poly_state, names, how = state, PARENTS[state][key], "parent district"
        elif key in SPELLING.get(state, {}):
            poly_state, names, how = state, [SPELLING[state][key]], "older name"
        else:
            poly_state, names, how = state, [key], "exact"
        assert all((poly_state, n) in available for n in names), (state, key, names)
        rows.append({"state": state, "district": district, "boundary_state": poly_state,
                     "boundary_districts": " + ".join(names), "how": how})
    return pd.DataFrame(rows)


def matched_polygons(match):
    polygons = boundary_polygons()
    return [unary_union([polygons[r.boundary_state, n] for n in r.boundary_districts.split(" + ")])
            for r in match.itertuples()]


def centroids(match):
    points = [g.centroid for g in matched_polygons(match)]
    return match[["state", "district"]].assign(lon=[p.x for p in points], lat=[p.y for p in points])


def grid_weights(match, lon, lat, valid):
    """Sparse district-by-cell weights: cos(latitude) over the land cells inside each polygon.
    A district too small to hold a cell centre takes the nearest land cell to its centroid."""
    xx, yy = np.meshgrid(lon, lat)
    rows, cols, vals, cells = [], [], [], []
    for i, polygon in enumerate(matched_polygons(match)):
        x0, y0, x1, y1 = polygon.bounds
        js = np.flatnonzero((lon >= x0) & (lon <= x1))
        ks = np.flatnonzero((lat >= y0) & (lat <= y1))
        inside = np.zeros(xx.shape, bool)
        if len(js) and len(ks):
            box = np.ix_(ks, js)
            inside[box] = shapely.contains_xy(polygon, xx[box], yy[box]) & valid[box]
        if not inside.any():
            c = polygon.centroid
            distance = np.where(valid, np.hypot((xx - c.x) * np.cos(np.radians(c.y)), yy - c.y), np.inf)
            assert distance.min() < 0.5, (match.iloc[i].to_dict(), distance.min())
            inside.flat[distance.argmin()] = True
            cells.append(0)
        else:
            cells.append(int(inside.sum()))
        idx = np.flatnonzero(inside)
        w = np.cos(np.radians(yy.flat[idx]))
        rows += [i] * len(idx)
        cols += idx.tolist()
        vals += (w / w.sum()).tolist()
    return sparse.csr_matrix((vals, (rows, cols)), shape=(len(match), xx.size)), cells


def rainfall(match, product="v3p0"):
    """District-month means of the 0.05 degree CHIRPS grid, January 1981 onward."""
    frames, weights, cells = [], None, None
    for path in sorted((CACHE / "chirps").glob(f"chirps_{product}_monthly_india_bbox_*.nc")):
        with netcdf_file(path, "r", mmap=False) as f:
            # The IRI subset labels longitude by the western cell edge and latitude by the centre.
            lon = f.variables["X"].data.astype(float) + 0.025
            lat = f.variables["Y"].data.astype(float)
            months = np.floor(f.variables["T"].data).astype(int)  # months since January 1960
            var = f.variables["precipitation"]
            assert var.units == b"mm/month", var.units
            rain = var.data.astype(np.float32)
            missing = rain == var.missing_value
        centred = lambda v: np.abs((v * 20) % 1 - 0.5).max() < 1e-3  # .025 or .075
        assert centred(lon) and centred(lat), path.name
        if weights is None:
            valid = ~missing.any(axis=0)
            weights, cells = grid_weights(match, lon, lat, valid)
            grid = (lon.copy(), lat.copy())
        assert np.array_equal(grid[0], lon) and np.array_equal(grid[1], lat), path.name
        flat = np.where(missing, 0, rain).reshape(len(months), -1)
        assert not (weights @ missing.reshape(len(months), -1).T.astype(np.float32)).any(), path.name
        values = (weights @ flat.T).T  # months by districts
        frame = pd.DataFrame(values, columns=pd.MultiIndex.from_frame(match[["state", "district"]]))
        frame.index = pd.MultiIndex.from_arrays([1960 + months // 12, months % 12 + 1], names=["year", "month"])
        frames.append(frame.stack(["state", "district"], future_stack=True).rename("rain_mm").reset_index())
    out = pd.concat(frames).sort_values(["state", "district", "year", "month"])
    out = out.merge(match[["state", "district"]].assign(grid_cells=cells), on=["state", "district"])
    assert not out.duplicated(["state", "district", "year", "month"]).any() and out.rain_mm.notna().all()
    return out[["state", "district", "year", "month", "rain_mm", "grid_cells"]]


def census(match):
    """2011 Census population and rural share of the 2011 district that covers most of each
    payments district. A district created since 2011 takes the figures of the district it
    lay in, so the rural share describes the wider 2011 district."""
    sheet = pd.read_excel(CACHE / "census" / "A-1_2011.xlsx", header=None, dtype=str)
    sheet = sheet[sheet[3].eq("DISTRICT")]
    table = pd.DataFrame({"census_code": sheet[1].astype(int), "census_district": sheet[4].str.strip(),
                          "residence": sheet[5].str.strip(), "population": sheet[10].astype(float),
                          "area_km2": pd.to_numeric(sheet[13], errors="coerce")})
    people = table.pivot(index="census_code", columns="residence", values="population")
    assert len(people) == 640 and (people.Rural + people.Urban).equals(people.Total)
    total = table[table.residence.eq("Total")].set_index("census_code")
    reader = shapefile.Reader(str(CACHE / "census" / "datameet" / "2011_Dist"))
    old = [(record["censuscode"], shape(s.__geo_interface__).buffer(0))
           for s, record in zip(reader.shapes(), reader.records()) if record["censuscode"]]
    tree = shapely.STRtree([g for _, g in old])
    rows = []
    for polygon in matched_polygons(match):
        near = tree.query(polygon)
        overlap = [polygon.intersection(old[i][1]).area for i in near]
        code = old[near[int(np.argmax(overlap))]][0]
        rows.append({"census_code": code, "census_district": total.census_district[code],
                     "population_2011": people.Total[code], "rural_share_2011": people.Rural[code] / people.Total[code],
                     "area_km2_2011": total.area_km2[code], "overlap_share": max(overlap) / polygon.area})
    return pd.concat([match[["state", "district"]].reset_index(drop=True), pd.DataFrame(rows)], axis=1)


MGNREGA_STATES = {"andaman and nicobar": "andaman and nicobar islands", "pondicherry": "puducherry",
                  "the dadra and nagar haveli and daman and diu": "dadra and nagar haveli and daman and diu",
                  "dn haveli and dd": "dadra and nagar haveli and daman and diu"}
# The employment table's district spellings, where they differ from the payments data.
MGNREGA_SPELLING = {
    "andaman and nicobar islands": {"nicobars": "nicobar", "south andamans": "south andaman"},
    "andhra pradesh": {"dr b r ambedkar konaseema": "dr br ambedkar konaseema",
                       "sri sathya sai": "sri sathyasai", "y s r kadapa": "ysr kadapa"},
    "arunachal pradesh": {"leparada": "lepa rada"},
    "assam": {"kamrup metro": "kamrup metropolitan", "marigaon": "morigaon",
              "south salmara mancachar": "south salmara mankachar"},
    "bihar": {"kaimur bhabua": "kaimur", "purnia": "purnea"},
    "chhattisgarh": {"dakshin bastar dantewada": "dantewada", "gariyaband": "gariaband",
                     "kabeerdham": "kabirdham", "uttar bastar kanker": "north bastar kanker",
                     "manendragarh chirmiri bharatpur m c b": "manendragarh chirmiri bharatpur"},
    "gujarat": {"arvalli": "aravalli", "banas kantha": "banaskantha", "panch mahals": "panchmahals",
                "sabar kantha": "sabarkantha"},
    "jammu and kashmir": {"bandipora": "bandipore"},
    "jharkhand": {"east singhbum": "east singhbhum", "hazaribagh": "hazaribag", "sahebganj": "sahibganj",
                  "saraikela kharsawan": "seraikela kharsawan"},
    "karnataka": {"chikkaballapura": "chikkaballapur", "yadgir": "yadgiri"},
    "kerala": {"kasaragod": "kasargod"},
    "lakshadweep": {"lakshadweep district": "lakshadweep"},
    "madhya pradesh": {"khandwa east nimar": "khandwa", "khargone west nimar": "khargone",
                       "narsimhapur": "narsinghpur"},
    "maharashtra": {"chhatrapati sambhajinagar": "chhatrapati sambhaji nagar"},
    "odisha": {"anugola": "angul", "baleshwar": "balasore", "baragada": "bargarh", "debagada": "deogarh",
               "jagatsinghapur": "jagatsinghpur", "kandhamala": "kandhamal", "kataka": "cuttack",
               "kendrapada": "kendrapara", "nayagada": "nayagarh", "sundaragada": "sundargarh"},
    "punjab": {"s a s nagar": "sas nagar", "shahid bhagat singh nagar": "shaheed bhagat singh nagar"},
    "rajasthan": {"ganganagar": "sri ganganagar"},
    "tamil nadu": {"thiruvallur": "tiruvallur", "thiruvarur": "tiruvarur", "thoothukkudi": "thoothukudi"},
    "telangana": {"jagitial": "jagtial", "jangoan": "jangaon", "medchal": "medchal malkajgiri",
                  "jayashankar bhupalapally": "jayashankar bhupalpally", "ranga reddy": "rangareddy"},
    "uttar pradesh": {"baghpat": "bagpat", "bara banki": "barabanki", "kheri": "lakhimpur kheri",
                      "gautam buddha nagar": "gautambuddha nagar", "mahrajganj": "maharajganj",
                      "rae bareli": "raebareli", "shrawasti": "shravasti"},
    "west bengal": {"north 24 parganas": "north twenty four parganas",
                    "south 24 parganas": "south twenty four parganas"},
}


def public_works():
    """MGNREGA employment by district and financial year, summed over gram panchayats.
    `district` is the payments-data name where the employment table's district has one."""
    keep = ["state_name", "district_name", "year", "emp_demand_hh", "emp_avail_hh", "emp_avail_pers",
            "emp_avail_central_persondays", "emp_avail_states_persondays", "fam_completed_100_days"]
    parts = []
    for chunk in pd.read_csv(CACHE / "mgnrega" / "employment-generated.csv", usecols=keep,
                             chunksize=500_000, low_memory=False):
        chunk["persondays"] = chunk.emp_avail_central_persondays + chunk.emp_avail_states_persondays
        parts.append(chunk.groupby(["state_name", "district_name", "year"]).agg(
            gram_panchayats=("emp_avail_hh", "size"),
            households_demanding_work=("emp_demand_hh", "sum"),
            households_worked=("emp_avail_hh", "sum"),
            persons_worked=("emp_avail_pers", "sum"),
            persondays=("persondays", "sum"),
            households_100_days=("fam_completed_100_days", "sum")).reset_index())
    out = pd.concat(parts).groupby(["state_name", "district_name", "year"]).sum().reset_index()
    out["state"] = out.state_name.map(normalize).replace(MGNREGA_STATES)
    key = out.district_name.map(normalize)
    key = [MGNREGA_SPELLING.get(s, {}).get(k, k) for s, k in zip(out.state, key)]
    pulse = pulse_districts().set_index(["state", "key"]).district
    out["district"] = pulse.reindex(pd.MultiIndex.from_arrays([out.state, key])).to_numpy()
    out["fy_start"] = out.year.str[:4].astype(int)  # 2018-2019 runs April 2018 to March 2019
    out = out.rename(columns={"district_name": "source_district"}).drop(columns=["state_name", "year"])
    assert not out.dropna(subset="district").duplicated(["state", "district", "fy_start"]).any()
    first = ["state", "district", "source_district", "fy_start"]
    return out[first + [c for c in out.columns if c not in first]].sort_values(["state", "source_district", "fy_start"])


if __name__ == "__main__":
    if sys.argv[1:] == ["fetch"]:
        fetch()
        sys.exit()
    match = district_match()
    match.to_csv(DATA / "boundaries" / "india_district_match.csv", index=False)
    centroids(match).round(4).to_csv(DATA / "boundaries" / "india_district_centroids.csv", index=False)
    census(match).round(4).to_csv(DATA / "population" / "india_district_census_2011.csv", index=False)
    for product in ("v3p0", "v2p0"):
        if list((CACHE / "chirps").glob(f"chirps_{product}_*.nc")):
            rainfall(match, product).round({"rain_mm": 2}).to_csv(
                DATA / "chirps_rainfall" / f"india_district_month_{product}.csv.gz", index=False)
    if (CACHE / "mgnrega" / "employment-generated.csv").exists():
        public_works().to_csv(DATA / "mgnrega_employment" / "india_district_fy.csv", index=False)
