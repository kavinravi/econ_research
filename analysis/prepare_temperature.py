"""Build district-by-month and district-by-quarter heat tables from the IMD 1 degree daily temperature grids.

Input: the files fetch_temperature.py leaves in `data/temperature/raw/` and the PhonePe Pulse district
centroids in `data/boundaries/pulse_district_centroids.csv`. No network.

Days: every day from 1 January 2017. Years that IMD has published as a yearly archive file use that file;
later days use the real-time daily files, which are a separate IMD analysis on the same grid. The last
archive year exists in both forms and `realtime_vs_archive.csv` compares them district by month.

Unusually hot days: a day counts when its maximum is at or above the district's own 90th (95th) percentile
for that calendar month. The percentiles come from the archive years only, and the counts are left empty
for real-time periods: on the same days of the overlap year the real-time files give about twice as many
such days as the archive and the two counts are almost unrelated across districts, so a real-time count
cannot continue the archive series. Set REALTIME_PERCENTILE_COUNTS to True to pool all days and fill them.

Districts: a district takes the grid cell that contains its centroid when that cell has data in both the
archive and the real-time files, otherwise the nearest such cell within MAX_KM of the centroid, otherwise
nothing. A district keeps the same cell in every period. `grid_source` says which cell and which files.

Output in `data/temperature/`: `district_month.csv`, `district_quarter.csv`, `realtime_vs_archive.csv`.

Usage: `.venv/bin/python analysis/prepare_temperature.py`
"""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
FOLDER = DATA / "temperature"
RAW = FOLDER / "raw"
FIRST_YEAR = 2017
SIDE, LAT0, LON0 = 31, 7.5, 67.5  # 31 x 31 cells, first cell centred on 7.5 N 67.5 E, 1 degree apart
MAX_KM = 150  # furthest a substitute cell's centre may be from a district centroid
MIN_SHARE = 0.5  # a cell "has data" in a product when at least this share of its days are not missing
REALTIME_PERCENTILE_COUNTS = False  # True: percentiles over archive and real-time days, counts filled for both
FILES = {"tmax": ("MaxT_{}.GRD", "max1_{}.grd"), "tmin": ("MinT_{}.GRD", "min1_{}.grd")}
ARCHIVE, REALTIME = "IMD 1deg yearly archive", "IMD 1deg real-time daily files"
COUNTS = ["days_tmax_ge_35", "days_tmax_ge_40", "days_tmax_ge_p90", "days_tmax_ge_p95"]
COLUMNS = ["days", "tmax_mean_c", "tmin_mean_c", *COUNTS]


def read_grid(path, days):
    """Days x 31 x 31 array in degrees Celsius, rows south to north, columns west to east; 99.9 becomes NaN."""
    grid = np.fromfile(path, dtype="<f4").astype("float64")
    assert grid.size == days * SIDE * SIDE, path
    return np.where(grid > 90, np.nan, grid).reshape(days, SIDE, SIDE)


def read_archive(variable, years):
    return np.concatenate([read_grid(RAW / FILES[variable][0].format(y), (date(y + 1, 1, 1) - date(y, 1, 1)).days) for y in years])


def read_realtime(variable, days):
    """One grid per day in `days`; a day with no file is all NaN."""
    cube = np.full((len(days), SIDE, SIDE), np.nan)
    for n, day in enumerate(days):
        path = RAW / "realtime" / FILES[variable][1].format(day.strftime("%d%m%Y"))
        if path.exists():
            cube[n] = read_grid(path, 1)[0]
    return cube


def kilometres(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def assign_cells(centroids, usable):
    """Give each district a cell number (row * 31 + column, or -1) and a description of how it was chosen."""
    rows, cols = np.nonzero(usable)
    cell_lat, cell_lon = LAT0 + rows, LON0 + cols
    cells, notes = [], []
    for lat, lon in zip(centroids.latitude, centroids.longitude):
        if np.isnan(lat):
            cells.append(-1)
            notes.append("none: district has no centroid")
            continue
        row, col = int(np.floor(lat - LAT0 + 0.5)), int(np.floor(lon - LON0 + 0.5))
        if 0 <= row < SIDE and 0 <= col < SIDE and usable[row, col]:
            cells.append(row * SIDE + col)
            notes.append(f"cell {LAT0 + row}N {LON0 + col}E contains centroid")
            continue
        distance = kilometres(lat, lon, cell_lat, cell_lon)
        nearest = distance.argmin()
        if distance[nearest] <= MAX_KM:
            cells.append(rows[nearest] * SIDE + cols[nearest])
            notes.append(f"cell {cell_lat[nearest]}N {cell_lon[nearest]}E nearest with data, {distance[nearest]:.0f} km from centroid")
        else:
            cells.append(-1)
            notes.append(f"none: no IMD cell with data within {MAX_KM} km of centroid")
    return np.array(cells), notes


def summarise(tmax, tmin, p90, p95, keys):
    """Cell-by-period table. `tmax`, `tmin`, `p90`, `p95` are day x cell frames; `keys` label each day's period."""
    valid = tmax.notna()
    parts = {
        "days": valid.groupby(keys).sum(),
        "tmax_mean_c": tmax.groupby(keys).mean().round(2),
        "tmin_mean_c": tmin.groupby(keys).mean().round(2),
        "days_tmax_ge_35": (tmax >= 35).groupby(keys).sum(),
        "days_tmax_ge_40": (tmax >= 40).groupby(keys).sum(),
        "days_tmax_ge_p90": (tmax >= p90).groupby(keys).sum(),
        "days_tmax_ge_p95": (tmax >= p95).groupby(keys).sum(),
    }
    table = pd.concat({name: part.stack(future_stack=True) for name, part in parts.items()}, axis=1)
    table.loc[table.days == 0, COUNTS] = np.nan  # no reading is not the same as no hot day
    table[COUNTS] = table[COUNTS].astype("Int64")
    return table.rename_axis(index=[*table.index.names[:-1], "cell"]).reset_index()


def to_districts(table, districts, periods):
    """One row per district and period, in district order; districts with no cell get empty readings."""
    frame = districts.merge(periods, how="cross").merge(table, how="left", on=[*periods.columns[:2], "cell"])
    frame["days"] = frame.days.fillna(0).astype(int)
    frame["grid_source"] = np.where(frame.cell < 0, frame.note, frame.source + "; " + frame.note)
    return frame.drop(columns=["cell", "note", "source"])


def main():
    years = [y for y in range(FIRST_YEAR, date.today().year + 1) if all((RAW / FILES[v][0].format(y)).exists() for v in FILES)]
    assert years == list(range(FIRST_YEAR, years[-1] + 1)), years
    archive_days = pd.date_range(f"{FIRST_YEAR}-01-01", f"{years[-1]}-12-31")
    stamps = sorted(pd.to_datetime(p.stem[-8:], format="%d%m%Y") for p in (RAW / "realtime").glob("max1_*.grd"))
    later_days = pd.date_range(f"{years[-1] + 1}-01-01", max([*stamps, archive_days[-1]]))  # empty if nothing newer
    overlap_days = pd.date_range(f"{years[-1]}-01-01", f"{years[-1]}-12-31")
    days = archive_days.append(later_days)

    archive = {v: read_archive(v, years) for v in FILES}
    later = {v: read_realtime(v, later_days) for v in FILES}
    overlap = {v: read_realtime(v, overlap_days) for v in FILES}
    absent = [d.date().isoformat() for d, grid in zip(later_days, later["tmax"]) if np.isnan(grid).all()]
    print(f"archive {years[0]}-{years[-1]}, real-time {later_days[0].date()} to {later_days[-1].date()}" if len(later_days) else f"archive {years[0]}-{years[-1]} only")
    print(len(absent), "real-time days with no maximum temperature grid:", absent)

    in_archive = np.isfinite(archive["tmax"]).mean(axis=0) >= MIN_SHARE
    in_realtime = np.isfinite(np.concatenate([overlap["tmax"], later["tmax"]])).mean(axis=0) >= MIN_SHARE if stamps else in_archive
    usable = in_archive & in_realtime
    print(f"cells with data: archive {in_archive.sum()}, real-time {in_realtime.sum()}, both {usable.sum()}")

    centroids = pd.read_csv(DATA / "boundaries" / "pulse_district_centroids.csv")
    assert not centroids[["state", "district"]].duplicated().any()
    cells, notes = assign_cells(centroids, usable)
    districts = centroids[["state", "district"]].assign(cell=cells, note=notes)
    used = sorted(set(cells[cells >= 0]))

    def frame(cube, index):
        return pd.DataFrame(cube.reshape(len(cube), SIDE * SIDE)[:, used], index=index, columns=used)

    tmax = pd.concat([frame(archive["tmax"], archive_days), frame(later["tmax"], later_days)])
    tmin = pd.concat([frame(archive["tmin"], archive_days), frame(later["tmin"], later_days)])
    # each cell's own 90th and 95th percentile of daily maximum temperature, by calendar month
    basis = tmax if REALTIME_PERCENTILE_COUNTS else tmax.loc[archive_days]
    cuts = {q: basis.groupby(basis.index.month).quantile(q) for q in (0.90, 0.95)}
    daily_cut = lambda q, index: pd.DataFrame(cuts[q].loc[index.month].to_numpy(), index=index, columns=used)
    p90, p95 = daily_cut(0.90, days), daily_cut(0.95, days)

    year, month, quarter = (pd.Series(getattr(days, name), days, name=name) for name in ["year", "month", "quarter"])
    for unit, key in [("month", month), ("quarter", quarter)]:
        table = summarise(tmax, tmin, p90, p95, [year, key])
        periods = pd.concat([year, key], axis=1).drop_duplicates().reset_index(drop=True)
        periods["source"] = np.where(periods.year <= years[-1], ARCHIVE, REALTIME)
        out = to_districts(table, districts, periods)
        if not REALTIME_PERCENTILE_COUNTS:
            out.loc[out.year > years[-1], ["days_tmax_ge_p90", "days_tmax_ge_p95"]] = pd.NA
        assert len(out) == len(districts) * len(periods) and not out[["state", "district", "year", unit]].duplicated().any()
        out[["state", "district", "year", unit, *COLUMNS, "grid_source"]].to_csv(FOLDER / f"district_{unit}.csv", index=False)
        print(f"district_{unit}.csv: {len(out)} rows, {len(districts)} districts, {len(periods)} {unit}s, {(out.days > 0).sum()} rows with readings")

    # the last archive year from both kinds of file: same days, same cells, same percentile cut-offs
    both = []
    for label, cubes, index in [("archive", archive, archive_days), ("realtime", overlap, overlap_days)]:
        a, b = frame(cubes["tmax"], index).loc[overlap_days], frame(cubes["tmin"], index).loc[overlap_days]
        keys = [pd.Series(overlap_days.year, overlap_days, name="year"), pd.Series(overlap_days.month, overlap_days, name="month")]
        table = summarise(a, b, daily_cut(0.90, overlap_days), daily_cut(0.95, overlap_days), keys)
        both.append(table.set_index(["year", "month", "cell"]).add_suffix("_" + label))
    compare = districts[districts.cell >= 0].drop(columns="note").merge(pd.concat(both, axis=1).reset_index(), on="cell").drop(columns="cell")
    compare = compare.sort_values(["state", "district", "year", "month"])
    compare.to_csv(FOLDER / "realtime_vs_archive.csv", index=False)
    gap = compare.tmax_mean_c_realtime - compare.tmax_mean_c_archive
    print(f"realtime_vs_archive.csv: {len(compare)} district-months of {years[-1]}; real-time minus archive monthly mean tmax: "
          f"mean {gap.mean():+.2f} C, mean absolute {gap.abs().mean():.2f} C, 95th percentile absolute {gap.abs().quantile(0.95):.2f} C; "
          f"district-days at 40 C or more: archive {compare.days_tmax_ge_40_archive.sum()}, real-time {compare.days_tmax_ge_40_realtime.sum()}")
    print("cell choice:", pd.Series(notes).str.replace(r"^cell \S+ \S+ |, \d+ km from centroid", "", regex=True).value_counts().to_dict())
    print("districts sharing their cell with another district:", int(districts[districts.cell >= 0].cell.duplicated(keep=False).sum()), "of", int((districts.cell >= 0).sum()), "in", len(used), "cells")


if __name__ == "__main__":
    main()
