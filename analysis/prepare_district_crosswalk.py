"""Crosswalk from Pulse district labels to Census 2011 districts, and district centroids.

Inputs, all under `data/boundaries/raw/` (see `fetch_district_crosswalk.py`): geoBoundaries gbOpen
ADM2 (735 district polygons, 2021 boundaries) and ADM1, the DataMeet Census 2011 district polygons
(640 districts with their census code, plus code 0 for the area not enumerated), and Wikipedia
pages for districts created after the polygons were drawn.

A Pulse district gets its 2011 parent in one of three ways (`method`):
  name       it carries the name of a 2011 district (`same`), or a new name for one (`renamed`);
  overlay    it was created after 2011 and has a polygon: the parent is the 2011 district holding
             most of its area, and `other_parents` are those holding at least 10 percent;
  documented it has no polygon: parents are read from the Wikipedia page named in `source_url`.
The two polygon sets were digitised separately, so overlay shares carry a few points of noise.
`census2011_cluster` is the smallest group of 2011 districts closed under every parent link
(lowest code in the group); aggregating to clusters instead of parents avoids misallocation.
"""

import json

import numpy as np
import pandas as pd
import shapefile
import shapely
from predictors import district_key, match_districts, pulse_districts, state_key
from prepare_pulse import DATA
from shapely.geometry import shape

FOLDER = DATA / "boundaries"
RAW = FOLDER / "raw"
EARTH_RADIUS_KM = 6371.0072
MIN_SHARE = 10  # percent of a new district's area that makes a 2011 district a parent
WIKI = "https://en.wikipedia.org/wiki/"

# 2011 names that are the same word in another spelling: (current state, 2011 or polygon name) -> Pulse name
SPELLING = {
    ("andhra pradesh", "Anantapur"): "ananthapuramu", ("andhra pradesh", "Y.S.R."): "ysr kadapa",
    ("andhra pradesh", "Kadapa(YSR)"): "ysr kadapa",
    ("bihar", "Kaimur (Bhabua)"): "kaimur", ("bihar", "Purnia"): "purnea", ("bihar", "Saran (chhapra)"): "saran",
    ("chhattisgarh", "Dakshin Bastar Dantewada"): "dantewada", ("chhattisgarh", "Koriya"): "korea",
    ("chhattisgarh", "Uttar Bastar Kanker"): "north bastar kanker", ("chhattisgarh", "Kabeerdham"): "kabirdham",
    ("gujarat", "Dohad"): "dahod", ("gujarat", "The Dangs"): "dangs",
    ("jammu and kashmir", "Badgam"): "budgam", ("jammu and kashmir", "Punch"): "poonch",
    ("jammu and kashmir", "Shupiyan"): "shopian",
    ("jharkhand", "Pashchimi Singhbhum"): "west singhbhum", ("jharkhand", "Purbi Singhbhum"): "east singhbhum",
    ("madhya pradesh", "Khandwa (East Nimar)"): "khandwa", ("madhya pradesh", "East Nimar"): "khandwa",
    ("madhya pradesh", "Khargone (West Nimar)"): "khargone", ("madhya pradesh", "West Nimar"): "khargone",
    ("madhya pradesh", "Narsimhapur"): "narsinghpur",
    ("maharashtra", "Bid"): "beed", ("maharashtra", "Raigarh"): "raigad", ("mizoram", "Saiha"): "siaha",
    ("odisha", "Baleshwar"): "balasore", ("odisha", "Baudh"): "boudh", ("odisha", "Bauda"): "boudh",
    ("odisha", "Debagarh"): "deogarh", ("punjab", "Firozpur"): "ferozepur", ("rajasthan", "Dhaulpur"): "dholpur",
    ("tripura", "Sipahijula"): "sepahijala",
    ("uttar pradesh", "Kheri"): "lakhimpur kheri", ("uttarakhand", "Garhwal"): "pauri garhwal",
    ("west bengal", "Haora"): "howrah", ("west bengal", "Hugli"): "hooghly", ("west bengal", "Koch Bihar"): "cooch behar",
}
# 2011 districts that now carry a different name
RENAMED = {
    ("assam", "Karimganj"): "sribhumi", ("haryana", "Gurgaon"): "gurugram", ("haryana", "Mewat"): "nuh",
    ("karnataka", "Bangalore"): "bengaluru urban", ("karnataka", "Bangalore Rural"): "bengaluru rural",
    ("karnataka", "Belgaum"): "belagavi", ("karnataka", "Bellary"): "ballari", ("karnataka", "Bijapur"): "vijayapura",
    ("karnataka", "Gulbarga"): "kalaburagi", ("karnataka", "Mysore"): "mysuru",
    ("karnataka", "Ramanagara"): "bengaluru south", ("karnataka", "Shimoga"): "shivamogga",
    ("madhya pradesh", "Hoshangabad"): "narmadapuram",
    ("maharashtra", "Ahmadnagar"): "ahilyanagar", ("maharashtra", "Aurangabad"): "chhatrapati sambhaji nagar",
    ("maharashtra", "Osmanabad"): "dharashiv",
    ("punjab", "Muktsar"): "sri muktsar sahib", ("punjab", "Sahibzada Ajit Singh Nagar"): "sas nagar",
    ("sikkim", "East District"): "gangtok", ("sikkim", "North District"): "mangan",
    ("sikkim", "South District"): "namchi", ("sikkim", "West District"): "gyalshing",
    ("uttar pradesh", "Allahabad"): "prayagraj", ("uttar pradesh", "Faizabad"): "ayodhya",
    ("uttar pradesh", "Jyotiba Phule Nagar"): "amroha", ("uttar pradesh", "Kanshiram Nagar"): "kasganj",
    ("uttar pradesh", "Kansiram Nagar"): "kasganj", ("uttar pradesh", "Mahamaya Nagar"): "hathras",
    ("uttar pradesh", "Sant Ravidas Nagar (Bhadohi)"): "bhadohi",
    ("uttar pradesh", "Sant Ravi Das Nagar(bhadohi)"): "bhadohi",
}
# polygon names of districts created after 2011 that fuzzy matching cannot settle
POLYGON = {
    ("chhattisgarh", "Baloda Bazar"): "balodabazar bhatapara", ("chhattisgarh", "Balrampur"): "balrampur ramanujganj",
    ("gujarat", "Batod"): "botad", ("madhya pradesh", "Agar"): "agar malwa",
    ("telangana", "Bhadradri"): "bhadradri kothagudem", ("telangana", "Jayashankar"): "jayashankar bhupalpally",
    ("telangana", "Jogulamba"): "jogulamba gadwal", ("telangana", "Komaram Bheem"): "kumuram bheem asifabad",
    ("telangana", "Medchal"): "medchal malkajgiri", ("telangana", "Warangal (R)"): "warangal",
    ("telangana", "Warangal (U)"): "hanumakonda", ("west bengal", "Barddhaman"): "purba bardhaman",
    ("assam", "Karbi Anglong East"): "karbi anglong", ("assam", "Karbi Anglong West"): "west karbi anglong",
}
POLYGON_STATE = {"Yanam": "puducherry"}  # interior point of the simplified enclave falls in Andhra Pradesh

# Pulse districts without a polygon: (state, Pulse name) -> (2011 parents, main first; Wikipedia page; note)
DOCUMENTED = {
    ("andhra pradesh", "alluri sitharama raju"): (["Visakhapatnam", "East Godavari"], "Alluri_Sitharama_Raju_district", "main parent by order of mention"),
    ("andhra pradesh", "anakapalli"): (["Visakhapatnam"], "Anakapalli_district", ""),
    ("andhra pradesh", "annamayya"): (["Chittoor", "Y.S.R."], "Annamayya_district", "main parent by order of mention"),
    ("andhra pradesh", "bapatla"): (["Prakasam", "Guntur"], "Bapatla_district", "main parent by order of mention"),
    ("andhra pradesh", "dr br ambedkar konaseema"): (["East Godavari"], "Konaseema_district", ""),
    ("andhra pradesh", "eluru"): (["West Godavari", "Krishna"], "Eluru_district", "main parent by order of mention"),
    ("andhra pradesh", "kakinada"): (["East Godavari"], "Kakinada_district", ""),
    ("andhra pradesh", "markapuram"): (["Prakasam"], "Markapuram_district", "formed 31 December 2025"),
    ("andhra pradesh", "nandyal"): (["Kurnool"], "Nandyal_district", ""),
    ("andhra pradesh", "ntr"): (["Krishna"], "NTR_district", ""),
    ("andhra pradesh", "palnadu"): (["Guntur"], "Palnadu_district", ""),
    ("andhra pradesh", "parvathipuram manyam"): (["Vizianagaram", "Srikakulam"], "Parvathipuram_Manyam_district", "main parent by order of mention"),
    ("andhra pradesh", "polavaram"): (["East Godavari"], "Polavaram_district", "formed 31 December 2025 from the Rampachodavaram division, which Alluri Sitharama Raju district took from East Godavari"),
    ("andhra pradesh", "sri sathyasai"): (["Anantapur"], "Sri_Sathya_Sai_district", ""),
    ("andhra pradesh", "tirupati"): (["Chittoor", "Sri Potti Sriramulu Nellore"], "Tirupati_district", "main parent by order of mention"),
    ("arunachal pradesh", "bichom"): (["West Kameng", "East Kameng"], "Bichom_district", "27 villages from West Kameng and 28 from East Kameng"),
    ("arunachal pradesh", "itanagar capital complex"): (["Papum Pare"], "Papum_Pare_district", "a subdivision of Papum Pare with its own deputy commissioner"),
    ("arunachal pradesh", "keyi panyor"): (["Lower Subansiri"], "Keyi_Panyor_district", ""),
    ("assam", "bajali"): (["Barpeta"], "Bajali_district", ""),
    ("assam", "tamulpur"): (["Baksa"], "List_of_districts_of_Assam", ""),
    ("chhattisgarh", "khairagarh chhuikhadan gandai"): (["Rajnandgaon"], "Khairagarh-Chhuikhadan-Gandai_district", ""),
    ("chhattisgarh", "manendragarh chirmiri bharatpur"): (["Koriya"], "Manendragarh-Chirmiri-Bharatpur_district", ""),
    ("chhattisgarh", "mohla manpur ambagarh chouki"): (["Rajnandgaon"], "Mohla-Manpur-Ambagarh_Chowki_district", ""),
    ("chhattisgarh", "sakti"): (["Janjgir-champa"], "Sakti_district", ""),
    ("chhattisgarh", "sarangarh bilaigarh"): (["Raigarh", "Raipur"], "Sarangarh-Bilaigarh_district", "carved from Raigarh and Baloda Bazar, itself part of Raipur in 2011"),
    ("goa", "kushavati"): (["South Goa"], "Kushavati_district", "formed 31 December 2025"),
    ("gujarat", "vav tharad"): (["Banas Kantha"], "Vav-Tharad_district", ""),
    ("haryana", "charkhi dadri"): (["Bhiwani"], "Charkhi_Dadri_district", ""),
    ("haryana", "hansi"): (["Hisar"], "Hansi_district", "notified 22 December 2025"),
    ("karnataka", "vijayanagara"): (["Bellary"], "Vijayanagara_district", ""),
    ("madhya pradesh", "maihar"): (["Satna"], "Maihar_district", ""),
    ("madhya pradesh", "mauganj"): (["Rewa"], "Mauganj_district", ""),
    ("madhya pradesh", "pandhurna"): (["Chhindwara"], "Pandhurna_District", ""),
    ("meghalaya", "eastern west khasi hills"): (["West Khasi Hills"], "Eastern_West_Khasi_Hills_district", ""),
    ("nagaland", "chumoukedima"): (["Dimapur"], "List_of_districts_of_Nagaland", ""),
    ("nagaland", "niuland"): (["Dimapur"], "List_of_districts_of_Nagaland", ""),
    ("nagaland", "tseminyu"): (["Kohima"], "List_of_districts_of_Nagaland", ""),
    ("nagaland", "noklak"): (["Tuensang"], "Noklak_district", ""),
    ("nagaland", "shamator"): (["Tuensang"], "Shamator_district", ""),
    ("nagaland", "meluri"): (["Phek"], "Meluri_district", ""),
    ("manipur", "jiribam"): (["Imphal East"], "Jiribam_district", "has a polygon, but the 2011 map labels the Jiribam exclave of Imphal East as Imphal West"),
    ("punjab", "malerkotla"): (["Sangrur"], "Malerkotla_district", ""),
    ("rajasthan", "balotra"): (["Barmer"], "Balotra_district", ""),
    ("rajasthan", "deedwana kuchaman"): (["Nagaur"], "Didwana", ""),
    ("rajasthan", "deeg"): (["Bharatpur"], "Deeg_district", ""),
    ("rajasthan", "khairthal tijara"): (["Alwar"], "Khairthal-Tijara_district", ""),
    ("rajasthan", "kotputli behror"): (["Alwar", "Jaipur"], "Kotputli-Behror_district", "which parent gave more is not sourced"),
    ("rajasthan", "phalodi"): (["Jodhpur"], "Phalodi_district", ""),
    ("rajasthan", "salumber"): (["Udaipur"], "Salumbar_district", ""),
    ("sikkim", "pakyong"): (["East District"], "Pakyong_district", ""),
    ("sikkim", "soreng"): (["West District"], "Soreng_district", ""),
}
# Parent known only in part, or not at all
UNRESOLVED = {
    ("rajasthan", "beawar"): (["Ajmer"], "Ajmer_district", "Beawar tehsil was in Ajmer district; whether other districts also gave area is not sourced"),
    ("delhi", "central north"): ([], "List_of_districts_of_Delhi", "carved out of existing districts on 1 January 2026; which ones is not sourced"),
    ("delhi", "old delhi"): ([], "List_of_districts_of_Delhi", "carved out of existing districts on 1 January 2026; which ones is not sourced"),
    ("delhi", "outer north"): ([], "List_of_districts_of_Delhi", "carved out of existing districts on 1 January 2026; which ones is not sourced"),
    ("jammu and kashmir", "mirpur"): ([], "Mirpur_District", "Pakistan-administered; not enumerated in Census 2011"),
    ("jammu and kashmir", "muzaffarabad"): ([], "Muzaffarabad_District", "Pakistan-administered; not enumerated in Census 2011"),
}
STATE_PAGE = {"punjab": "List_of_districts_of_Punjab,_India"}
# The 2011 map draws Imphal East and Imphal West as one polygon coded 278 and gives code 277 to the Jiribam exclave.
VIIRS_ID = {("manipur", "imphal west district"): 278, ("manipur", "jiribam district"): 277}
IMPHAL = "night-lights id 278 covers Imphal East and Imphal West together; id 277 covers Jiribam"
DELHI = "Delhi was redrawn in 2012 and in 2026: parents come from the overlay, and Delhi is one cluster"


def equal_area(geometry):
    """Lambert cylindrical equal-area coordinates in km on the authalic sphere."""
    return shapely.transform(geometry, lambda c: np.column_stack(
        [np.radians(c[:, 0]) * EARTH_RADIUS_KM, np.sin(np.radians(c[:, 1])) * EARTH_RADIUS_KM]))


def area_km2(geometry):
    return equal_area(geometry).area


def load():
    features = lambda name: json.loads((RAW / name).read_text())["features"]
    states = {state_key(f["properties"]["shapeName"]): shape(f["geometry"]).buffer(0)
              for f in features("geoBoundaries-IND-ADM1_simplified.geojson")}
    assert len(states) == 36

    def state_now(geometry):
        point = geometry.representative_point()
        hit = [s for s, g in states.items() if g.contains(point)]
        return hit[0] if len(hit) == 1 else max(states, key=lambda s: states[s].intersection(geometry).area)

    current = pd.DataFrame([{"district": f["properties"]["shapeName"], "geometry": shape(f["geometry"]).buffer(0)}
                            for f in features("geoBoundaries-IND-ADM2_simplified.geojson")])
    current["state"] = [POLYGON_STATE.get(d) or state_now(g) for d, g in zip(current.district, current.geometry)]
    current = current[current.district.ne("DATA NOT AVAILABLE")].reset_index(drop=True)
    assert len(current) == 734 and not current.duplicated(["state", "district"]).any()

    reader = shapefile.Reader(str(RAW / "census2011_districts_datameet.shp"))
    census = pd.DataFrame([r.as_dict() for r in reader.records()])
    census["geometry"] = [shape(s.__geo_interface__).buffer(0) for s in reader.shapes()]
    census = census[census.censuscode.gt(0)].rename(columns={"DISTRICT": "district", "censuscode": "code"})
    census = census.sort_values("code", ignore_index=True)
    assert census.code.tolist() == list(range(1, 641))
    census["state"] = census.geometry.map(state_now)
    moved = census[census.state.ne(census.ST_NM.map(state_key)) & census.ST_NM.ne("Dadara & Nagar Havelli")]
    assert moved.state.value_counts().to_dict() == {"telangana": 10, "ladakh": 2}, moved
    return current, census


def crosswalk(current, census):
    pulse = pulse_districts()
    label = {(s, k): d for s, d, k in zip(pulse.state, pulse.district, pulse.district_key)}
    code_of = {(s, district_key(d)): c for s, d, c in zip(census.state, census.district, census.code)}
    census = census.set_index("code")

    named = match_districts(census[["state", "district"]], aliases={**SPELLING, **RENAMED})
    named = named.merge(census.reset_index()[["state", "district", "code"]].rename(columns={"district": "source_district"}))
    assert set(named[named.method.eq("unmatched")].source_district) == {"Jaintia Hills", "Barddhaman"}
    named = named.dropna(subset="pulse_district")
    named = named[named.state.ne("delhi")]  # same names, different territory since 2012
    assert not named.duplicated(["state", "pulse_district"]).any()
    renamed_keys = {(s, district_key(d)) for s, d in RENAMED}

    shapes = match_districts(current[["state", "district"]], aliases={**SPELLING, **RENAMED, **POLYGON})
    assert shapes.pulse_district.notna().all() and not shapes.duplicated(["state", "pulse_district"]).any()
    polygon = current.merge(shapes.rename(columns={"source_district": "district"})).set_index(["state", "pulse_district"])

    tree = shapely.STRtree(census.geometry.tolist())
    codes = census.index.to_numpy()

    def shares(geometry):
        total = area_km2(geometry)
        found = {codes[j]: 100 * area_km2(geometry.intersection(census.geometry.iloc[j])) / total for j in tree.query(geometry)}
        return pd.Series(found).sort_values(ascending=False)

    rows = {}
    for r in named.itertuples():
        relation = "renamed" if (r.state, district_key(r.source_district)) in renamed_keys else "same"
        rows[r.state, r.pulse_district] = dict(code=r.code, relation=relation, others=[], method="name", page="", note="")
    for table, fixed in [(DOCUMENTED, None), (UNRESOLVED, "unresolved")]:
        for (state, key), (parents, page, note) in table.items():
            found = [code_of[state, district_key(p)] for p in parents]
            relation = fixed or ("carved_from_several" if len(found) > 1 else "carved_from_one")
            assert (state, label[state, key]) not in rows, key
            rows[state, label[state, key]] = dict(code=found[0] if found else None, relation=relation, others=found[1:],
                                                  method="documented", page=page, note=note)
    for (state, district), r in polygon.iterrows():
        if (state, district) in rows:
            continue
        s = shares(r.geometry)
        others = [int(c) for c in s.index[1:] if s[c] >= MIN_SHARE]
        relation = "carved_from_several" if others else "carved_from_one"
        if not others and district_key(census.district[s.index[0]]) == district_key(district):
            relation = "same"  # only reachable in Delhi
        rows[state, district] = dict(code=int(s.index[0]), relation=relation, others=others, method="overlay",
                                     page=STATE_PAGE.get(state, "List_of_districts_of_" + state.title().replace(" ", "_")),
                                     note=DELHI if state == "delhi" else "")
    rows["manipur", "imphal west district"]["note"] = rows["manipur", "imphal east district"]["note"] = IMPHAL
    assert set(rows) == set(zip(pulse.state, pulse.district)), set(zip(pulse.state, pulse.district)) ^ set(rows)

    group = {c: c for c in codes}  # union-find over 2011 codes

    def root(c):
        while group[c] != c:
            c = group[c]
        return c

    links = [(r["code"], other) for r in rows.values() for other in r["others"]]
    delhi = census.index[census.state.eq("delhi")]
    for one, other in links + [(delhi[0], c) for c in delhi[1:]]:
        a, b = sorted((root(one), root(other)))
        group[b] = a
    out = []
    for (state, district), r in rows.items():
        code = r["code"]
        own = polygon.geometry.get((state, district))
        inside = None if own is None or code is None else 100 * area_km2(own.intersection(census.geometry[code])) / area_km2(own)
        out.append({
            "state": state, "district": district,
            "census2011_state": census.ST_NM[code] if code else None,
            "census2011_district": census.district[code] if code else None,
            "census2011_code": code, "viirs_district_id": VIIRS_ID.get((state, district), code), "relation": r["relation"],
            "other_parents": "; ".join(census.district[c] for c in r["others"]),
            "other_parent_codes": ";".join(f"{c:03d}" for c in r["others"]),
            "census2011_cluster": root(code) if code else (root(delhi[0]) if state == "delhi" else None),
            "method": r["method"], "parent_area_share_pct": None if inside is None else round(inside, 1),
            "source_url": WIKI + r["page"] if r["page"] else "", "note": r["note"],
        })
    out = pd.DataFrame(out).sort_values(["state", "district"], ignore_index=True)
    for col in ["census2011_code", "viirs_district_id", "census2011_cluster"]:
        out[col] = out[col].astype("Int64")
    out.insert(out.columns.get_loc("census2011_cluster") + 1, "parent_pulse_districts",
               out.groupby("census2011_code").district.transform("size").astype("Int64"))
    return out, polygon


def centroids(xwalk, polygon):
    """Interior point and area of each Pulse district's polygon, or of its parent's when it has none."""
    holder = xwalk.dropna(subset="census2011_code")
    holder = holder[holder.method.eq("name")].set_index("census2011_code")  # Pulse district keeping the 2011 identity
    rows = []
    for r in xwalk.itertuples():
        key, source = (r.state, r.district), "own"
        if key not in polygon.index:
            code = r.census2011_code
            key, source = ((holder.state[code], holder.district[code]), "parent") if pd.notna(code) else (None, "none")
        if key is None:
            rows.append({"state": r.state, "district": r.district, "polygon_source": source})
            continue
        geometry = polygon.geometry[key]
        point = geometry.centroid if geometry.contains(geometry.centroid) else geometry.representative_point()
        rows.append({"state": r.state, "district": r.district, "latitude": round(point.y, 4), "longitude": round(point.x, 4),
                     "area_km2": round(area_km2(geometry), 1), "polygon_source": source,
                     "polygon_name": polygon.district[key], "polygon_district": key[1]})
    out = pd.DataFrame(rows)
    out["districts_sharing_polygon"] = out.groupby(["state", "polygon_district"]).district.transform("size").astype("Int64")
    return out.drop(columns="polygon_district")


def main():
    current, census = load()
    xwalk, polygon = crosswalk(current, census)
    lights = pd.read_csv(DATA / "viirs_nightlights" / "raw" / "nightlights_district_panel.csv", usecols=["district_id", "district_name"]).drop_duplicates()
    lights = lights.set_index("district_id").district_name
    assert (lights[census.code].to_numpy() == census.district.to_numpy()).all()  # night-lights ids are census codes
    assert not xwalk.duplicated(["state", "district"]).any() and len(xwalk) == 790
    orphans = census[~census.code.isin(xwalk.census2011_code)]  # 2011 districts that are nobody's main parent
    assert orphans.state.eq("delhi").all(), orphans
    print("2011 districts that are no Pulse district's main parent:", orphans.district.tolist())
    xwalk.to_csv(FOLDER / "india_district_crosswalk.csv", index=False)
    points = centroids(xwalk, polygon)
    assert len(points) == 790 and points.polygon_source.eq("own").sum() == len(polygon)
    points.to_csv(FOLDER / "india_district_centroids.csv", index=False)
    print(xwalk.relation.value_counts().to_dict(), xwalk.method.value_counts().to_dict())
    print(points.polygon_source.value_counts().to_dict(), "clusters:", xwalk.census2011_cluster.nunique())


if __name__ == "__main__":
    main()
