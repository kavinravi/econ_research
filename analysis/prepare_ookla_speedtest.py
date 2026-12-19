"""District x quarter and state x quarter panels of Speedtest speed and usage, from Ookla's open tiles.

Inputs: the India extracts that `fetch_ookla_speedtest.py` leaves in `.cache_raw/ookla/` (one per
network and quarter; a row is a zoom-16 tile, about 0.6 km wide, with the mean download and upload
speed and latency of the Speedtest runs taken in it during the quarter, and the number of tests and of
devices), the geoBoundaries district polygons (734, 2021 boundaries) with the states that
`prepare_district_crosswalk.py` gives them, and `data/boundaries/pulse_district_centroids.csv`, which
names the polygon each Pulse district uses. No network; the same inputs give the same files.

A tile belongs to the polygon that holds its centre. Per polygon (or state) and quarter: `tests`,
`devices` and `tiles` are sums over tiles (a device seen in two tiles counts twice); `download_mbps`,
`upload_mbps` and `latency_ms` are means over tiles weighted by tests, so they are means over tests;
`download_mbps_median_tile` is the unweighted median of the tile means. Quarters without a tile are
kept with zero counts and empty speeds. Pulse districts that use one polygon (a district created after
2021 and its parent) carry identical rows; collapse on state and `polygon_name`. Five Pulse districts
have no polygon and are left out. State rows are built from the tiles of the state's polygons.

Two checks on the point-in-polygon step, printed for every quarter. Of the tiles whose centre is inside
India's outline (the 36 state polygons), at least 99 percent must fall in a district polygon, and at
least 99.8 percent in a district polygon or in the one polygon the district file marks "DATA NOT
AVAILABLE" (Pakistan-administered Kashmir), which has no Pulse district. The share of all tiles of the
68-97.5 E, 6-37.5 N box that fall in a district polygon is looser, because the box also holds
Pakistan, Nepal, Bangladesh, Sri Lanka and parts of other neighbours, whose test volume moves on its
own: it must stay within a 15-point range per network and move less than 7 points in a quarter.

Counts are Speedtest runs, not subscribers, and people also run tests when a connection misbehaves.
"""

import json
import re

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapely
from fetch_ookla_speedtest import CACHE, FOLDER, NETWORKS, ZOOM, tile_centres, tile_xy
from prepare_district_crosswalk import FOLDER as BOUNDARIES
from prepare_district_crosswalk import RAW, load
from shapely.geometry import shape

MEASURES = ["tests", "devices", "tiles", "download_mbps", "upload_mbps", "latency_ms", "download_mbps_median_tile"]
UNMAPPED = "DATA NOT AVAILABLE"  # the district file's name for the polygon over Pakistan-administered Kashmir
MIN_OUTLINE_SHARE = 0.99  # of the tiles inside India's outline, the least share that must fall in a district polygon
MIN_ACCOUNTED_SHARE = 0.998  # the same, counting the unmapped polygon as found
MAX_BOX_SHARE_RANGE = 0.15  # allowed spread, over a network's quarters, of the share of box tiles in a district polygon
MAX_BOX_SHARE_STEP = 0.07  # and its largest allowed change from one quarter to the next


def extracts():
    """Network, year, quarter and path of every extract in the cache, in time order within network."""
    found = []
    for path in sorted(CACHE.glob("india_*.parquet")):
        name = re.fullmatch(r"india_(\d{4})-(\d\d)-01_performance_(mobile|fixed)_tiles\.parquet", path.name)
        found.append({"network": name.group(3), "year": int(name.group(1)), "quarter": (int(name.group(2)) + 2) // 3, "path": path})
    found = pd.DataFrame(found).sort_values(["network", "year", "quarter"], ascending=[False, True, True], ignore_index=True)
    for network, part in found.groupby("network"):
        periods = (part.year * 4 + part.quarter).tolist()
        assert periods[0] == 2019 * 4 + 1 and periods == list(range(periods[0], periods[0] + len(periods))), (network, periods)
    return found


def read(path):
    """One extract with an integer tile id (column * 65536 + row) in place of the quadkey."""
    tiles = pq.read_table(path).to_pandas()
    x, y = tile_xy(tiles.quadkey.to_numpy().astype("S"))
    tiles["tile"] = x * 2**ZOOM + y
    return tiles.drop(columns="quadkey")


def tile_quadkeys(tile):
    x, y = tile // 2**ZOOM, tile % 2**ZOOM
    bits = lambda v: (v[:, None] >> np.arange(ZOOM - 1, -1, -1)) & 1
    return (bits(x) + 2 * bits(y) + ord("0")).astype(np.uint8).view(f"S{ZOOM}").ravel()


def holder(tree, geometries):
    """Index of the geometry holding each point of the tree (-1 where none), and how many points lie in two."""
    geometry, point = tree.query(np.asarray(geometries), predicate="intersects")  # each geometry is prepared once
    order = np.lexsort((geometry, point))
    geometry, point = geometry[order], point[order]
    first = np.r_[True, point[1:] != point[:-1]]  # a point in two overlapping geometries goes to the first of them
    found = np.full(len(tree), -1)
    found[point[first]] = geometry[first]
    return found, int((~first).sum())


def outlines():
    """The 36 state polygons, and the polygon of the district file that has no district."""
    features = lambda name: json.loads((RAW / name).read_text())["features"]
    states = [shape(f["geometry"]).buffer(0) for f in features("geoBoundaries-IND-ADM1_simplified.geojson")]
    unmapped = [shape(f["geometry"]).buffer(0) for f in features("geoBoundaries-IND-ADM2_simplified.geojson") if f["properties"]["shapeName"] == UNMAPPED]
    assert len(states) == 36 and len(unmapped) == 1
    return states, unmapped


def measures(tiles, by):
    """Sums, test-weighted means and the median tile speed of the tiles in each group."""
    weighted = tiles[["avg_d_kbps", "avg_u_kbps", "avg_lat_ms"]].mul(tiles.tests, axis=0).assign(key=by)
    grouped = tiles.assign(key=by).groupby("key")
    out = grouped.agg(tests=("tests", "sum"), devices=("devices", "sum"), tiles=("tests", "size"), median=("avg_d_kbps", "median"))
    total = weighted.groupby("key").sum()
    out["download_mbps"] = total.avg_d_kbps / out.tests / 1000
    out["upload_mbps"] = total.avg_u_kbps / out.tests / 1000
    out["latency_ms"] = total.avg_lat_ms / out.tests
    out["download_mbps_median_tile"] = out.pop("median") / 1000
    return out[MEASURES]


def balanced(frame, units, files, unit):
    """Every unit in every quarter of every network, with zero counts where it had no tile."""
    periods = files[["network", "year", "quarter"]]
    grid = periods.merge(pd.DataFrame({unit: units}), how="cross")
    out = grid.merge(frame, how="left", on=["network", "year", "quarter", unit], validate="one_to_one")
    assert out.tests.notna().sum() == len(frame)
    counts = ["tests", "devices", "tiles"]
    out[counts] = out[counts].fillna(0).astype("int64")
    return out.round({"download_mbps": 3, "upload_mbps": 3, "latency_ms": 2, "download_mbps_median_tile": 3})


def main():
    polygons = load()[0].sort_values(["state", "district"], ignore_index=True)
    pulse = pd.read_csv(BOUNDARIES / "pulse_district_centroids.csv")
    without = pulse[pulse.polygon_source.eq("none")]
    pulse = pulse[pulse.polygon_source.ne("none")]
    number = {key: i for i, key in enumerate(zip(polygons.state, polygons.district))}
    pulse = pulse.assign(polygon=[number[key] for key in zip(pulse.state, pulse.polygon_name)])  # KeyError if the match moved
    assert len(pulse) == 785 and pulse.polygon.nunique() == len(polygons) == 734 and polygons.state.nunique() == 36

    files = extracts()
    tile = np.unique(np.concatenate([read(path).tile.to_numpy() for path in files.path]))
    tree = shapely.STRtree(shapely.points(*tile_centres(tile_quadkeys(tile))))
    owner, doubles = holder(tree, polygons.geometry)  # polygons are in (state, name) order
    states_outline, unmapped = outlines()
    india, in_unmapped = holder(tree, states_outline)[0] >= 0, holder(tree, unmapped)[0] >= 0
    state_of = polygons.state.to_numpy()

    districts, states, coverage = [], [], []
    for file in files.itertuples():
        tiles = read(file.path)
        place = np.searchsorted(tile, tiles.tile.to_numpy())
        tiles["polygon"] = owner[place]
        inside = tiles[tiles.polygon.ge(0)]
        period = dict(network=file.network, year=file.year, quarter=file.quarter)
        districts.append(measures(inside, inside.polygon.to_numpy()).rename_axis("polygon").reset_index().assign(**period))
        states.append(measures(inside, state_of[inside.polygon.to_numpy()]).rename_axis("state").reset_index().assign(**period))
        found = tiles.polygon.ge(0).to_numpy()
        coverage.append({**period, "box_tiles": len(tiles), "tiles": len(inside), "tests": inside.tests.sum(), "devices": inside.devices.sum(),
                         "share_of_box": len(inside) / len(tiles), "share_of_outline": (found & india[place]).sum() / india[place].sum(),
                         "share_accounted": ((found | in_unmapped[place]) & india[place]).sum() / india[place].sum()})
    coverage = pd.DataFrame(coverage)
    print(f"{len(files)} extracts, {len(tile)} distinct tiles in the box, {int((owner >= 0).sum())} in a district polygon, {doubles} centres in two polygons")
    print(coverage.assign(period=coverage.year.astype(str) + "Q" + coverage.quarter.astype(str)).drop(columns=["year", "quarter"])
          .round({"share_of_box": 4, "share_of_outline": 4, "share_accounted": 4}).to_string(index=False))
    assert coverage.share_of_outline.min() > MIN_OUTLINE_SHARE and coverage.share_accounted.min() > MIN_ACCOUNTED_SHARE
    for network, part in coverage.groupby("network"):
        spread, step = part.share_of_box.max() - part.share_of_box.min(), part.share_of_box.diff().abs().max()
        assert spread < MAX_BOX_SHARE_RANGE and step < MAX_BOX_SHARE_STEP, (network, spread, step)

    district = balanced(pd.concat(districts), range(len(polygons)), files, "polygon")
    district = pulse[["state", "district", "polygon", "polygon_name"]].merge(district, on="polygon")
    district["network"] = pd.Categorical(district.network, NETWORKS)
    district = district.sort_values(["network", "state", "district", "year", "quarter"], ignore_index=True)
    district = district[["state", "district", "year", "quarter", "network", *MEASURES, "polygon_name"]]
    assert len(district) == len(pulse) * len(files) and not district.duplicated(["state", "district", "year", "quarter", "network"]).any()

    state = balanced(pd.concat(states), sorted(polygons.state.unique()), files, "state")
    state["network"] = pd.Categorical(state.network, NETWORKS)
    state = state.sort_values(["network", "state", "year", "quarter"], ignore_index=True)[["state", "year", "quarter", "network", *MEASURES]]
    once = district.drop_duplicates(["state", "polygon_name", "year", "quarter", "network"])
    keys = ["network", "state", "year", "quarter"]
    assert (once.groupby(keys, observed=True)[["tests", "devices", "tiles"]].sum().to_numpy() == state.set_index(keys).sort_index()[["tests", "devices", "tiles"]].to_numpy()).all()

    FOLDER.mkdir(parents=True, exist_ok=True)
    district.to_csv(FOLDER / "district_quarter.csv", index=False)
    state.to_csv(FOLDER / "state_quarter.csv", index=False)

    print(f"district_quarter.csv {district.shape}, state_quarter.csv {state.shape}; Pulse districts without a polygon: {len(without)}")


if __name__ == "__main__":
    main()
