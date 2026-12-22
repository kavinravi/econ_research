"""Nitrogen dioxide over each district, by month and quarter, from the monthly world grids that `fetch_tropomi_no2.py` saves.

Each grid (KNMI/TEMIS, TROPOMI monthly mean tropospheric NO2 column, 0.125 degree cells, text) is read whole, its
header and row labels are checked, and the cells whose centre lies in the box 6-38 N, 68-98 E are kept. A cell belongs
to the geoBoundaries district polygon that holds its centre. A polygon that holds no cell centre takes the one cell
whose centre is nearest its centroid (`nearest_cell_used` = 1). A district's value for a month is the mean of its
cells that have a value, each weighted by the cosine of its latitude (cells are narrower towards the pole), and is
left empty when fewer than half of its cells have a value. A quarter's value is the mean of its months' values.
February to April 2018 are on the site but marked there as outdated; they are listed and not used in any quarter.

Run as `python -I prepare_tropomi_no2.py` from `analysis/` or from the repository root. Nothing is imported from the
repository and nothing in `raw/` is executed. Writes `district_month.csv`, `district_quarter.csv` and `coverage.csv`
to `data/tropomi_no2/`.
"""

import gzip
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape

DATA = Path(__file__).resolve().parents[1] / "data"
FOLDER = DATA / "tropomi_no2"
GRIDS = FOLDER / "raw" / "grids"
BOUNDARIES = DATA / "boundaries"
STEP, COLUMNS, ROWS = 0.125, 2880, 1440
SOUTH, NORTH, WEST, EAST = 6.0, 38.0, 68.0, 98.0
UNDEFINED = -999
FIRST_USED = (2018, 5)  # the archive page: "Official reprocessed data is available as of 01 May 2018. Data prior to that is outdated"
HEADER = (r"TROPOMI monthly-mean tropospheric NO2 columns, version 1\.0", r"Year (\d{4}) Month +(\d+), units: 1e13 molecules/cm2, undef=-999",
          r"Longitudes: +2880 bins centered on 179\.9375 W to 179\.9375 E +\(0\.125 degree steps\)", r"Latitudes : +1440 bins centered on +89\.9375 S to +89\.9375 N +\(0\.125 degree steps\)")
LATITUDES = -90 + STEP / 2 + STEP * np.arange(ROWS)
LONGITUDES = -180 + STEP / 2 + STEP * np.arange(COLUMNS)


def read_grid(path, year, month):
    """The world grid of one month as integers in units of 1e13 molecules per cm2, south to north and west to east."""
    lines = gzip.decompress(path.read_bytes()).split(b"\n")
    for pattern, line in zip(HEADER, lines):
        found = re.fullmatch(pattern, line.decode("ascii").strip())
        assert found, (path.name, line)
        if found.groups():
            assert (int(found.group(1)), int(found.group(2))) == (year, month), (path.name, line)
    labels = [float(line[4:]) for line in lines[4:] if line.startswith(b"lat=")]
    assert np.allclose(labels, LATITUDES), path.name
    body = b"".join(line for line in lines[4:] if line and not line.startswith(b"lat="))
    assert len(body) == 4 * ROWS * COLUMNS, (path.name, len(body))
    return np.frombuffer(body, dtype="S4").astype(np.int32).reshape(ROWS, COLUMNS)


def polygons():
    """The 734 district polygons with the Pulse spelling of their state and the Pulse districts that share each."""
    pulse = pd.read_csv(BOUNDARIES / "pulse_district_centroids.csv")
    pulse = pulse[pulse.polygon_source.ne("none")]
    own = pulse[pulse.polygon_source.eq("own")]
    rows = []
    for feature in json.loads((BOUNDARIES / "raw" / "geoBoundaries-IND-ADM2_simplified.geojson").read_text())["features"]:
        name = feature["properties"]["shapeName"]
        if name == "DATA NOT AVAILABLE":
            continue
        geometry = shape(feature["geometry"]).buffer(0)
        # Seven names are used in two states (Aurangabad, Bilaspur, ...): the namesake whose listed centre is nearest is taken.
        same = own[own.polygon_name.eq(name)]
        apart = np.hypot(same.longitude - geometry.centroid.x, same.latitude - geometry.centroid.y).sort_values()
        assert len(apart) and apart.iloc[0] < 1 and (len(apart) == 1 or apart.iloc[1] > 2), name
        rows.append({"state": same.state[apart.index[0]], "polygon_name": name, "geometry": geometry})
    out = pd.DataFrame(rows).sort_values(["state", "polygon_name"], ignore_index=True)
    assert len(out) == 734 and not out.duplicated(["state", "polygon_name"]).any()
    sharing = pulse.sort_values("district").groupby(["state", "polygon_name"]).district.agg(pulse_districts="; ".join, districts_sharing_polygon="size").reset_index()
    out = out.merge(sharing, on=["state", "polygon_name"], how="left", validate="one_to_one")
    assert out.pulse_districts.notna().all() and out.districts_sharing_polygon.sum() == len(pulse)
    return out


def cells_of(polys):
    """Which cells of the box belong to which polygon: arrays of polygon number, row and column, and the polygons given their nearest cell."""
    rows, columns = np.flatnonzero((LATITUDES > SOUTH) & (LATITUDES < NORTH)), np.flatnonzero((LONGITUDES > WEST) & (LONGITUDES < EAST))
    row, column = (a.ravel() for a in np.meshgrid(rows, columns, indexing="ij"))
    tree = shapely.STRtree(shapely.points(LONGITUDES[column], LATITUDES[row]))
    polygon, point = tree.query(polys.geometry.to_numpy(), predicate="intersects")
    order = np.lexsort((polygon, point))
    polygon, point = polygon[order], point[order]
    first = np.r_[True, point[1:] != point[:-1]]  # a centre on a shared edge goes to the first of the two polygons
    polygon, point = polygon[first], point[first]
    empty = np.setdiff1d(np.arange(len(polys)), polygon)
    nearest = []
    for i in empty:
        centre = polys.geometry[i].centroid
        nearest.append(np.argmin(((LONGITUDES[column] - centre.x) * np.cos(np.radians(centre.y))) ** 2 + (LATITUDES[row] - centre.y) ** 2))
    polygon, point = np.r_[polygon, empty], np.r_[point, np.array(nearest, dtype=int)]
    return polygon, row[point], column[point], empty, int((~first).sum()), len(row)


def main():
    polys = polygons()
    polygon, row, column, empty, on_edge, in_box = cells_of(polys)
    n = len(polys)
    weight = np.cos(np.radians(LATITUDES[row]))
    cells = np.bincount(polygon, minlength=n)
    own_cells = np.ones(len(polygon), bool)
    own_cells[len(polygon) - len(empty):] = False  # the borrowed nearest cells are left out of all-India sums
    print(f"{in_box} cell centres in the box, {int(own_cells.sum())} inside one of the {n} district polygons ({on_edge} on a shared edge); "
          f"{len(empty)} polygons hold no centre and take the nearest cell; cells per polygon: median {int(np.median(cells))}, largest {cells.max()}")
    cell_km2 = (6371.0072 * np.radians(STEP)) ** 2 * weight
    area = pd.read_csv(BOUNDARIES / "pulse_district_centroids.csv").drop_duplicates(["state", "polygon_name"]).set_index(["state", "polygon_name"]).area_km2
    listed = area.reindex(pd.MultiIndex.from_frame(polys[["state", "polygon_name"]])).to_numpy()
    summed = np.bincount(polygon[own_cells], cell_km2[own_cells], minlength=n)
    print(f"area of the cells counted in polygons {summed.sum():,.0f} km2 against {listed.sum():,.0f} km2 of polygon area listed in pulse_district_centroids.csv ({summed.sum() / listed.sum():.4f})")

    stamps = pd.read_csv(FOLDER / "grid_files.csv").set_index(["year", "month"]).last_modified
    files = sorted(GRIDS.glob("no2_*.asc.gz"))
    months, coverage = [], []
    for path in files:
        year, month = int(path.name[4:8]), int(path.name[8:10])
        values = read_grid(path, year, month)[row, column]
        has = values != UNDEFINED
        valued = np.bincount(polygon[has], minlength=n)
        total, mass = np.bincount(polygon[has], weight[has] * values[has], minlength=n), np.bincount(polygon[has], weight[has], minlength=n)
        with np.errstate(invalid="ignore", divide="ignore"):
            no2 = np.where(2 * valued >= cells, total / mass / 100, np.nan)  # 1e13 -> 1e15 molecules per cm2
        outdated = (year, month) < FIRST_USED
        months.append(polys[["state", "polygon_name", "pulse_districts", "districts_sharing_polygon"]].assign(
            year=year, month=month, no2_1e15_molec_cm2=np.round(no2, 4), cells=cells, cells_with_value=valued, nearest_cell_used=np.isin(np.arange(n), empty).astype(int), outdated=int(outdated)))
        inside = has & own_cells
        coverage.append({"year": year, "month": month, "outdated": int(outdated), "file_last_changed": stamps.get((year, month), ""), "cells_in_polygons": int(own_cells.sum()),
                         "share_of_cells_with_value": round(float(inside.sum() / own_cells.sum()), 4), "polygons": n, "polygons_with_value": int(np.isfinite(no2).sum()),
                         "polygons_with_every_cell_valued": int((valued == cells).sum()), "lowest_cell_value_1e15": values[inside].min() / 100, "cells_at_or_below_zero": int((values[inside] <= 0).sum()),
                         "mean_no2_1e15_molec_cm2": round(float((weight[inside] * values[inside]).sum() / weight[inside].sum() / 100), 4)})
    month_table = pd.concat(months, ignore_index=True).sort_values(["state", "polygon_name", "year", "month"], ignore_index=True)
    coverage = pd.DataFrame(coverage)
    expected = pd.period_range(f"{files[0].name[4:8]}-{files[0].name[8:10]}", f"{files[-1].name[4:8]}-{files[-1].name[8:10]}", freq="M")
    assert len(files) == len(expected), "a month is missing between the first and the last grid"

    used = month_table[month_table.outdated.eq(0)].assign(quarter=lambda x: (x.month - 1) // 3 + 1)
    keys = ["state", "polygon_name", "pulse_districts", "districts_sharing_polygon", "year", "quarter"]
    quarter_table = used.groupby(keys, as_index=False).agg(no2_1e15_molec_cm2=("no2_1e15_molec_cm2", "mean"), valid_months=("no2_1e15_molec_cm2", "count"), months_on_file=("month", "size"), cells=("cells", "first"),
                                                           fewest_cells_with_value=("cells_with_value", "min"), nearest_cell_used=("nearest_cell_used", "first"))
    quarter_table["no2_1e15_molec_cm2"] = quarter_table.no2_1e15_molec_cm2.round(4)
    quarter_table = quarter_table.sort_values(["state", "polygon_name", "year", "quarter"], ignore_index=True)

    month_table.to_csv(FOLDER / "district_month.csv", index=False)
    quarter_table.to_csv(FOLDER / "district_quarter.csv", index=False)
    coverage.to_csv(FOLDER / "coverage.csv", index=False)

    # What the tables hold, and checks that the grid sits the right way round.
    print(f"{len(files)} monthly grids, {files[0].name[4:10]} to {files[-1].name[4:10]}; district_month {len(month_table):,} rows, district_quarter {len(quarter_table):,} rows")
    print(f"district-months with a value: {month_table.no2_1e15_molec_cm2.notna().mean():.4f}; at or below zero: {int(month_table.no2_1e15_molec_cm2.le(0).sum())}")
    full = quarter_table[quarter_table.months_on_file.eq(3)]
    print(f"district-quarters with three months on file: {len(full):,}; with three valid months: {int(full.valid_months.eq(3).sum()):,} ({full.valid_months.eq(3).mean():.4f}); "
          f"quarter value at or below zero: {int(full.no2_1e15_molec_cm2.le(0).sum())}")
    by_quarter = full.assign(valid=full.valid_months.eq(3)).groupby("quarter").valid.mean()
    print("share of district-quarters with three valid months, by calendar quarter:", by_quarter.round(4).to_dict())
    by_month = coverage[coverage.outdated.eq(0)].groupby("month").agg(share_of_cells_with_value=("share_of_cells_with_value", "mean"), mean_no2=("mean_no2_1e15_molec_cm2", "mean")).round(3)
    print("average over years, by calendar month:\n" + by_month.T.to_string())
    average = month_table[month_table.outdated.eq(0)].groupby(["state", "polygon_name"]).no2_1e15_molec_cm2.mean().sort_values()
    print("highest average NO2:\n" + average.tail(12).round(2).to_string())
    print("lowest average NO2:\n" + average.head(6).round(2).to_string())
    delhi = month_table[month_table.state.eq("delhi") & month_table.month.eq(4) & month_table.year.isin([2019, 2020, 2021])].groupby("year").no2_1e15_molec_cm2.mean()
    print("Delhi districts, average April NO2 (April 2020 was a month of national lockdown):", delhi.round(2).to_dict())
    print("polygons given their nearest cell:", ", ".join(f"{s}|{p}" for s, p in zip(polys.state[empty], polys.polygon_name[empty])))


if __name__ == "__main__":
    main()
