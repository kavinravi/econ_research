"""Region x month and region x quarter tables of Meta's Movement Distribution shares for India, and the
crosswalk from its regions (GADM 3.6 level 2) to Pulse districts.

Inputs: the India extracts that `fetch_meta_movement.py` keeps in `data/meta_movement/raw/` (a row is a
GADM region, a day and one of four distance categories, with the share of the region's sampled
Facebook users whose ping of the day fell in that category), the GADM 3.6 India shapefile in the
cache folder (not in the repository: GADM does not allow passing it on), the geoBoundaries district
polygons, and `data/boundaries/pulse_district_centroids.csv`. No network.

Tables. One row per GADM region and month (`district_month.csv`) or calendar quarter
(`district_quarter.csv`): the mean over days of the daily share in each category, `days` with data
and the days the period has. A day is Meta's `ds`, a Pacific Time day, which in India runs from about
13:00 one day to 13:00 the next. Days that two files both hold are counted once (the script checks
that the two copies agree). Noise makes a few daily shares slightly negative and the four shares
sum to 1 only on average; nothing is clipped or rescaled. `pulse_districts` lists the Pulse districts
the region stands for, separated by "; " (state first when it is not the region's own).

Crosswalk (`district_crosswalk.csv`), one row per Pulse district, plus one per GADM region that no
Pulse district points to. A Pulse district gets, in this order: the region with its name when the
state has one (`name_exact`; `name_alias` for a known old name or spelling; `name_fuzzy`, each read
by hand); the region holding the largest part of the district's own polygon (`overlap`: a district
created or renamed after GADM drew its boundaries, about 2014); the state's only region when GADM
draws the state as one (`single_region`, for districts without a polygon). `area_share` is the part
of the district's polygon inside the region it was given: a named match with a low share has other
borders today, an overlap match with a low share was cut from more than one region.
`largest_overlap_gadm_id` and `centroid_gadm_id` are two checks on the same question, whatever the
method. `has_data` says whether Meta reports the region at all.

Usage: `../.venv/bin/python -I prepare_meta_movement.py [--gadm PATH]`; the default path is where
`fetch_meta_movement.py` puts the shapefile.
"""

import argparse
import calendar
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # under `python -I` the script's folder is not on the path

import numpy as np
import pandas as pd
import shapefile
import shapely
from fetch_meta_movement import CACHE, FOLDER, GADM_FILE, RAW
from predictors import match_districts, pulse_districts, state_key
from prepare_district_crosswalk import FOLDER as BOUNDARIES
from prepare_district_crosswalk import RENAMED, SPELLING, area_km2, equal_area, load
from shapely.geometry import shape

SHARES = {"0": "share_0km", "(0, 10)": "share_0_10km", "[10, 100)": "share_10_100km", "100+": "share_100km_plus"}
LADAKH = {"Leh (Ladakh)", "Kargil"}  # GADM 3.6 has them in Jammu and Kashmir
# GADM names that are an old name or another spelling of a Pulse district and are not already in the
# lists of `prepare_district_crosswalk.py`: (Pulse state, GADM name) -> Pulse district key
ALIASES = {
    ("andaman and nicobar islands", "Nicobar Islands"): "nicobar", ("andhra pradesh", "Nellore"): "sri potti sriramulu nellore",
    ("chhattisgarh", "Baloda Bazar"): "balodabazar bhatapara", ("chhattisgarh", "Balrampur"): "balrampur ramanujganj",
    ("maharashtra", "Mumbai City"): "mumbai", ("uttar pradesh", "Sant Ravi Das Nagar"): "bhadohi",
    ("sikkim", "East Sikkim"): "gangtok", ("sikkim", "North Sikkim"): "mangan", ("sikkim", "South Sikkim"): "namchi",
    ("sikkim", "West Sikkim"): "gyalshing",
}
# fuzzy name matches read and accepted (each is the same district in another spelling); a new one stops the run
FUZZY_REVIEWED = {(state, name) for state, names in {
    "bihar": ["Purba Champaran"],
    "gujarat": ["Ahmadabad", "Banas Kantha", "Chhota Udaipur", "Panch Mahals", "Sabar Kantha"],
    "himachal pradesh": ["Lahul & Spiti"],
    "jharkhand": ["Hazaribagh", "Kodarma", "Saraikela-kharsawan"],
    "karnataka": ["Bagalkot", "Chamrajnagar", "Chikballapura", "Chikmagalur", "Tumkur", "Yadgir"],
    "kerala": ["Kasaragod"],
    "maharashtra": ["Buldana", "Garhchiroli", "Gondiya"],
    "mizoram": ["Lawangtlai"],
    "odisha": ["Anugul", "Jagatsinghapur", "Jajapur", "Nabarangapur"],
    "punjab": ["Shahid Bhagat Singh Nagar"],
    "rajasthan": ["Chittaurgarh", "Ganganagar", "Jalor", "Jhunjhunun"],
    "tamil nadu": ["Nagappattinam", "Thiruvallur", "Thiruvarur", "Thoothukkudi", "Virudunagar"],
    "telangana": ["Mahbubnagar", "Ranga Reddy"],
    "tripura": ["Sipahijala", "Unokoti"],
    "uttar pradesh": ["Baghpat", "Gautam Buddha Nagar", "Rae Bareli", "Siddharth Nagar"],
    "uttarakhand": ["Hardwar"],
    "west bengal": ["Darjiling", "Maldah", "Pashchim Medinipur", "Puruliya"],
}.items() for name in names}
FUZZY_REJECTED = set()  # fuzzy name matches that are different places: the polygons decide instead


def movement():
    """Every India row once, wide: region, day and the four shares."""
    files = sorted(RAW.glob("india_*.csv.gz"))
    rows = pd.concat([pd.read_csv(f, dtype={"distance_category_ping_fraction": float}).assign(file=f.name) for f in files])
    assert rows.country.eq("IND").all() and rows.polygon_level.eq(2).all()
    assert set(rows.home_to_ping_distance_category) == set(SHARES)
    key = ["gadm_id", "ds", "home_to_ping_distance_category"]
    spread = rows.groupby(key).distance_category_ping_fraction.agg(["min", "max", "size"])
    assert (spread["min"] == spread["max"]).all(), "a day held by two files has two different values"
    print(f"{len(files)} extracts, {len(rows)} rows, {int((spread['size'] > 1).sum())} region-day-categories held twice (identical)")
    rows = rows.drop_duplicates(key)
    names = rows.groupby("gadm_id").gadm_name.agg(["nunique", "first"])
    assert names["nunique"].eq(1).all()
    wide = rows.pivot(index=["gadm_id", "ds"], columns="home_to_ping_distance_category", values="distance_category_ping_fraction")
    wide = wide.rename(columns=SHARES)[list(SHARES.values())].reset_index()
    assert wide[list(SHARES.values())].notna().all().all(), "a region-day lacks a category"
    wide["date"] = pd.to_datetime(wide.ds)
    return wide, names["first"]


def periods(wide, by):
    """Mean daily shares per region and month or quarter, with the days behind them."""
    year, part = wide.date.dt.year, wide.date.dt.month if by == "month" else wide.date.dt.quarter
    grouped = wide.assign(year=year, **{by: part}).groupby(["gadm_id", "year", by])
    out = grouped[list(SHARES.values())].mean().round(6)
    out.insert(0, "days", grouped.ds.nunique())
    out = out.reset_index()
    months = lambda y, p: [p] if by == "month" else range(3 * p - 2, 3 * p + 1)
    out.insert(out.columns.get_loc("days") + 1, f"days_in_{by}",
               [sum(calendar.monthrange(y, m)[1] for m in months(y, p)) for y, p in zip(out.year, out[by])])
    assert (out.days <= out[f"days_in_{by}"]).all()
    return out


def gadm_regions(path):
    """GADM 3.6 level-2 regions of India with their polygon and the Pulse spelling of their state."""
    with zipfile.ZipFile(path) as z:
        part = lambda ext: io.BytesIO(z.read(f"gadm36_IND_2.{ext}"))
        reader = shapefile.Reader(shp=part("shp"), dbf=part("dbf"), shx=part("shx"))
        table = pd.DataFrame([r.as_dict() for r in reader.records()])
        table["geometry"] = [shape(s.__geo_interface__).buffer(0) for s in reader.shapes()]
    table = table.rename(columns={"GID_2": "gadm_id", "NAME_1": "gadm_state", "NAME_2": "gadm_name"})
    table["state"] = np.where(table.gadm_name.isin(LADAKH), "ladakh", table.gadm_state.map(state_key))
    assert len(table) == 666 and table.gadm_id.is_unique and not table.duplicated(["state", "gadm_name"]).any()
    return table[["gadm_id", "gadm_state", "gadm_name", "state", "geometry"]]


def crosswalk(regions, has_data):
    pulse = pulse_districts()
    assert set(regions.state) <= set(pulse.state)
    points = pd.read_csv(BOUNDARIES / "pulse_district_centroids.csv")
    pulse = pulse.merge(points, on=["state", "district"], how="left", validate="one_to_one")

    # 1. names within a state
    known = {(s, d): k for (s, d), k in {**SPELLING, **RENAMED, **ALIASES}.items()}
    names = match_districts(regions.rename(columns={"gadm_name": "district"})[["state", "district"]], aliases=known)
    fuzzy = names[names.method.eq("fuzzy")]
    pairs = set(zip(fuzzy.state, fuzzy.source_district))
    assert pairs <= FUZZY_REVIEWED | FUZZY_REJECTED, f"fuzzy name matches not yet read:\n{fuzzy[[p not in FUZZY_REVIEWED | FUZZY_REJECTED for p in zip(fuzzy.state, fuzzy.source_district)]].to_string()}"
    names = names[names.pulse_district.notna() & ~pd.Series(zip(names.state, names.source_district), index=names.index).isin(FUZZY_REJECTED)]
    assert not names.duplicated(["state", "pulse_district"]).any()
    by_name = names.merge(regions[["state", "gadm_name", "gadm_id"]], left_on=["state", "source_district"], right_on=["state", "gadm_name"])
    by_name = by_name.set_index(["state", "pulse_district"])

    # 2. the region holding each centroid, and the region holding most of each district's own polygon
    located = pulse.latitude.notna()
    tree = shapely.STRtree(regions.geometry.to_numpy())
    point_index, region_index = tree.query(shapely.points(pulse.longitude[located], pulse.latitude[located]), predicate="intersects")
    assert len(set(point_index)) == len(point_index), "a centroid lies in two GADM polygons"
    holder = pd.Series(regions.gadm_id.to_numpy()[region_index], index=pulse.index[located][point_index])
    pulse["centroid_gadm_id"] = holder.reindex(pulse.index)
    polygons = load()[0].set_index(["state", "district"]).geometry
    ids, geometry = regions.gadm_id.to_numpy(), regions.geometry.to_numpy()
    shares = {}  # (state, polygon name) -> {gadm_id: share of the polygon's area}
    for key in sorted(set(zip(pulse.state[located], pulse.polygon_name[located]))):
        own = polygons[key]
        hit = tree.query(own, predicate="intersects")
        part = shapely.area(equal_area(shapely.intersection(own, geometry[hit]))) / area_km2(own)
        shares[key] = dict(zip(ids[hit], np.round(part, 3)))
    single = regions.groupby("state").gadm_id.agg(["size", "first"])
    single = single[single["size"].eq(1)]["first"]

    # 3. name, then largest overlap, then the state's only region
    rows = []
    for r in pulse.itertuples():
        overlap = shares.get((r.state, r.polygon_name), {})
        largest = max(overlap, key=overlap.get) if overlap else None
        if (r.state, r.district) in by_name.index:
            named = by_name.loc[(r.state, r.district)]
            gadm_id, method, score = named.gadm_id, "name_" + named.method, named.score
        elif largest is not None:
            gadm_id, method, score = largest, "overlap", np.nan
        elif r.state in single.index:
            gadm_id, method, score = single[r.state], "single_region", np.nan
        else:
            gadm_id, method, score = None, "unmatched", np.nan
        rows.append({"state": r.state, "district": r.district, "gadm_id": gadm_id, "method": method, "name_score": score,
                     "area_share": overlap.get(gadm_id, 0.0) if overlap else np.nan, "largest_overlap_gadm_id": largest,
                     "centroid_gadm_id": r.centroid_gadm_id, "polygon_source": r.polygon_source})
    out = pd.DataFrame(rows)

    out = out.merge(regions[["gadm_id", "gadm_state", "gadm_name"]], on="gadm_id", how="left")
    unused = regions[~regions.gadm_id.isin(out.gadm_id)][["gadm_id", "gadm_state", "gadm_name"]].assign(method="no_pulse_district")
    out = pd.concat([out, unused], ignore_index=True)
    out["has_data"] = out.gadm_id.isin(has_data)
    columns = ["state", "district", "gadm_id", "gadm_state", "gadm_name", "has_data", "method", "name_score", "area_share",
               "largest_overlap_gadm_id", "centroid_gadm_id", "polygon_source"]
    return out[columns].sort_values(["state", "district", "gadm_id"], na_position="last", ignore_index=True)


def labels(xwalk, regions):
    """Per GADM region: the Pulse state key of its own state and the Pulse districts it stands for."""
    own_state = regions.set_index("gadm_id").state
    linked = xwalk.dropna(subset=["district", "gadm_id"])
    text = [d if s == own_state[g] else f"{s}: {d}" for s, d, g in zip(linked.state, linked.district, linked.gadm_id)]
    grouped = linked.assign(text=text).groupby("gadm_id").text
    out = pd.DataFrame({"pulse_districts": grouped.agg("; ".join), "n_pulse_districts": grouped.size()})
    out = out.reindex(regions.gadm_id).rename_axis("gadm_id").reset_index()
    out["n_pulse_districts"] = out.n_pulse_districts.fillna(0).astype(int)
    return out.merge(regions[["gadm_id", "gadm_state", "gadm_name", "state"]], on="gadm_id")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--gadm", type=Path, default=CACHE / "gadm" / GADM_FILE)
    args = parser.parse_args()
    assert args.gadm.exists(), f"{args.gadm} is missing: run fetch_meta_movement.py first"

    wide, names = movement()
    regions = gadm_regions(args.gadm)
    assert set(names.index) <= set(regions.gadm_id), "a Meta region is not in GADM 3.6"
    assert (names == regions.set_index("gadm_id").gadm_name.reindex(names.index)).all(), "a Meta region name differs from GADM 3.6"
    days = wide.ds.nunique()
    span = pd.date_range(wide.ds.min(), wide.ds.max()).strftime("%Y-%m-%d")
    print(f"{wide.gadm_id.nunique()} regions, {days} days from {span[0]} to {span[-1]}, days without data: {sorted(set(span) - set(wide.ds)) or 'none'}")
    print(f"regions per day: {wide.groupby('ds').gadm_id.nunique().agg(['min', 'max']).tolist()}")

    xwalk = crosswalk(regions, set(names.index))
    xwalk.to_csv(FOLDER / "district_crosswalk.csv", index=False)
    pulse_rows = xwalk[xwalk.district.notna()]
    print(f"crosswalk: {len(pulse_rows)} Pulse districts, methods {pulse_rows.method.value_counts().to_dict()}")
    print(f"  with a region: {int(pulse_rows.gadm_id.notna().sum())}; with a region that has data: {int(pulse_rows.has_data.sum())}")
    print("  Pulse districts without a region:\n" + pulse_rows[pulse_rows.gadm_id.isna()][["state", "district"]].to_string(index=False))
    no_data = pulse_rows[pulse_rows.gadm_id.notna() & ~pulse_rows.has_data]
    print(f"  Pulse districts whose region Meta does not report: {len(no_data)} in {sorted(no_data.state.unique())}")
    unused = xwalk[xwalk.district.isna()]
    print(f"  GADM regions no Pulse district points to: {len(unused)}, of which {int(unused.has_data.sum())} have data\n"
          + unused[["gadm_id", "gadm_state", "gadm_name", "has_data"]].to_string(index=False))

    tags = labels(xwalk, regions)
    front = ["gadm_id", "gadm_state", "gadm_name", "state", "pulse_districts", "n_pulse_districts"]
    for by in ("month", "quarter"):
        table = tags[front].merge(periods(wide, by), on="gadm_id", how="right", validate="one_to_many")
        table = table.sort_values(["gadm_state", "gadm_name", "year", by], ignore_index=True)
        table.to_csv(FOLDER / f"district_{by}.csv", index=False)
        print(f"district_{by}.csv: {len(table)} rows, {table.gadm_id.nunique()} regions, "
              f"periods {table[['year', by, 'days', f'days_in_{by}']].drop_duplicates().values.tolist()}")


if __name__ == "__main__":
    main()
