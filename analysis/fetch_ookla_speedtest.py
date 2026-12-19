"""Fetch the India part of Ookla's open Speedtest tiles, mobile and fixed, every quarter from 2019 Q1.

Source: "Speedtest by Ookla Global Fixed and Mobile Network Performance Maps", an open dataset on AWS
(https://registry.opendata.aws/speedtest-global-performance/, licence CC BY-NC-SA 4.0). There is one
global parquet file per network and quarter (150 to 380 MB), one row per zoom-16 web-mercator tile
(about 610 m at the equator) that had tests in the quarter.

The global files are not downloaded whole. Their rows are sorted by quadkey, so the script reads, with
anonymous S3 range requests, only the row groups that can hold India and only six columns (the tile
polygon, which is most of the file, is a function of the quadkey and is left out). It keeps the tiles
whose centre lies in the box 68-97.5 E, 6-37.5 N and writes one small parquet per network and quarter
to `.cache_raw/ookla/`, outside the repository. `data/ookla_speedtest/sources_rows.csv` lists those
extracts, each with the size and S3 ETag of the global file it was cut from.

Usage: `../.venv/bin/python fetch_ookla_speedtest.py [mobile] [fixed]` (both by default). Extracts whose
global file still has the ETag recorded in them are not fetched again.
"""

import hashlib
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests
from pyarrow import fs

BUCKET = "ookla-open-data"
BASE = f"https://{BUCKET}.s3.amazonaws.com/"
ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache_raw" / "ookla"
FOLDER = ROOT / "data" / "ookla_speedtest"
RETRIEVED = "2026-12-18"
NETWORKS = ("mobile", "fixed")
ZOOM = 16
BOX = (68.0, 6.0, 97.5, 37.5)  # west, south, east, north
COVER_ZOOM = 6  # the box is covered by whole tiles of this zoom before the exact cut on tile centres
COLUMNS = ["quadkey", "avg_d_kbps", "avg_u_kbps", "avg_lat_ms", "tests", "devices"]


def tile_xy(quadkeys):
    """Column and row of each tile, from quadkeys of one length (digit = column bit + 2 * row bit)."""
    digits = np.asarray(quadkeys, dtype="S").view(np.uint8).reshape(len(quadkeys), -1).astype(np.int64) - ord("0")
    assert digits.size == 0 or (digits.min() >= 0 and digits.max() <= 3)
    weights = 1 << np.arange(digits.shape[1] - 1, -1, -1)
    return (digits & 1) @ weights, (digits >> 1) @ weights


def tile_bounds(x, y, zoom):
    """West, south, east, north of web-mercator tiles, in degrees."""
    n = 2.0**zoom
    latitude = lambda row: np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * row / n))))
    return x / n * 360 - 180, latitude(y + 1), (x + 1) / n * 360 - 180, latitude(y)


def tile_centres(quadkeys):
    """Longitude and latitude of the middle of each tile's bounds (the centroid of Ookla's tile polygon)."""
    x, y = tile_xy(quadkeys)
    west, south, east, north = tile_bounds(x, y, len(quadkeys[0]))
    return (west + east) / 2, (south + north) / 2


def box_prefixes():
    """Quadkey prefixes of the zoom-6 tiles that touch the box."""
    side = 2**COVER_ZOOM
    x, y = (a.ravel() for a in np.meshgrid(np.arange(side), np.arange(side)))
    west, south, east, north = tile_bounds(x, y, COVER_ZOOM)
    keep = (east > BOX[0]) & (west < BOX[2]) & (north > BOX[1]) & (south < BOX[3])
    bits = lambda v: (v[:, None] >> np.arange(COVER_ZOOM - 1, -1, -1)) & 1
    digits = bits(x[keep]) + 2 * bits(y[keep])
    return sorted("".join(map(str, row)) for row in digits)


def listing(network):
    """Key, size, ETag and upload date of every global file of one network, in time order."""
    prefix, token, found = f"parquet/performance/type={network}/", None, []
    while True:
        params = {"list-type": "2", "prefix": prefix, **({"continuation-token": token} if token else {})}
        reply = requests.get(BASE, params=params, timeout=120)
        reply.raise_for_status()
        for block in re.findall(r"<Contents>(.*?)</Contents>", reply.text, flags=re.S):
            field = lambda tag: re.search(f"<{tag}>([^<]*)</{tag}>", block).group(1)
            name = re.fullmatch(rf"{prefix}year=(\d{{4}})/quarter=([1-4])/(\d{{4}})-(\d\d)-01_performance_{network}_tiles\.parquet", field("Key"))
            if name is None:
                continue  # folder markers
            year, quarter = int(name.group(1)), int(name.group(2))
            assert (int(name.group(3)), int(name.group(4))) == (year, 3 * quarter - 2), field("Key")
            found.append({"network": network, "year": year, "quarter": quarter, "key": field("Key"), "bytes": int(field("Size")),
                          "etag": field("ETag").replace("&quot;", "").strip('"'), "uploaded": field("LastModified")[:10]})
        token = re.search(r"<NextContinuationToken>([^<]*)</NextContinuationToken>", reply.text)
        if token is None:
            break
        token = token.group(1)
    found = sorted(found, key=lambda f: (f["year"], f["quarter"]))
    periods = [f["year"] * 4 + f["quarter"] for f in found]
    assert periods and periods[0] == 2019 * 4 + 1 and periods == list(range(periods[0], periods[0] + len(periods))), periods
    return found


def extract_name(source):
    return f"india_{source['key'].rsplit('/', 1)[1]}"


def extract(s3, source, prefixes):
    """India-box tiles of one global file as an arrow table sorted by quadkey."""
    file = pq.ParquetFile(s3.open_input_file(f"{BUCKET}/{source['key']}"), pre_buffer=True)
    meta, names = file.metadata, file.schema_arrow.names
    column = names.index("quadkey")
    low, high = prefixes[0].ljust(ZOOM, "0"), prefixes[-1].ljust(ZOOM, "3")
    groups = []
    for g in range(meta.num_row_groups):
        stats = meta.row_group(g).column(column).statistics
        if stats is None or not stats.has_min_max or (stats.min <= high and stats.max >= low):
            groups.append(g)
    extra = [c for c in ("tile_x", "tile_y") if c in names]  # tile centres, in files from 2023 on: read only to check ours
    table = file.read_row_groups(groups, columns=COLUMNS + extra)
    lengths = pc.min_max(pc.utf8_length(table["quadkey"])).as_py()
    assert lengths == {"min": ZOOM, "max": ZOOM}, lengths
    table = table.filter(pc.is_in(pc.utf8_slice_codeunits(table["quadkey"], 0, COVER_ZOOM), value_set=pa.array(prefixes, table["quadkey"].type)))
    longitude, latitude = tile_centres(table["quadkey"].to_numpy(zero_copy_only=False).astype("S"))
    if extra:
        gap = max(np.abs(table["tile_x"].to_numpy() - longitude).max(), np.abs(table["tile_y"].to_numpy() - latitude).max())
        assert gap < 1e-4, gap  # a tile is about 0.0055 degrees wide
    inside = (longitude >= BOX[0]) & (longitude < BOX[2]) & (latitude >= BOX[1]) & (latitude < BOX[3])
    table = table.select(COLUMNS).filter(pa.array(inside))
    table = pa.table({"quadkey": table["quadkey"].cast(pa.string()), **{c: table[c].cast(pa.int64()) for c in COLUMNS[1:]}})
    assert all(table[c].null_count == 0 for c in COLUMNS) and pc.min(table["tests"]).as_py() >= 1
    table = table.sort_by("quadkey")
    assert pc.count_distinct(table["quadkey"]).as_py() == len(table) > 0
    return table.replace_schema_metadata({"source_key": source["key"], "source_etag": source["etag"], "source_bytes": str(source["bytes"]),
                                          "source_row_groups_read": f"{len(groups)} of {meta.num_row_groups}", "source_rows": str(meta.num_rows)})


def cached(source):
    """The extract's schema metadata if it is on disk and was cut from the file now in the bucket."""
    path = CACHE / extract_name(source)
    if not path.exists():
        return None
    meta = {k.decode(): v.decode() for k, v in (pq.read_schema(path).metadata or {}).items()}
    return meta if meta.get("source_etag") == source["etag"] else None


def source_row(source):
    path = CACHE / extract_name(source)
    meta = cached(source)
    form = (
        f"India extract of the global parquet {source['key'].rsplit('/', 1)[1]} ({source['bytes']} bytes, S3 ETag {source['etag']}, "
        f"uploaded {source['uploaded']}), which was not downloaded whole: columns {', '.join(COLUMNS)} of the "
        f"{pq.read_metadata(path).num_rows} tiles (of {meta['source_rows']}) whose centre lies in 68-97.5E, 6-37.5N, read with S3 range requests; "
        "bytes and sha256 are those of the extract; not stored in the repository, `python analysis/fetch_ookla_speedtest.py` builds it again in .cache_raw/"
    )
    return {"source_file": f"../.cache_raw/ookla/{path.name}", "retrieved": RETRIEVED, "source_url": BASE + source["key"],
            "snapshot_form": form, "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def main(networks):
    CACHE.mkdir(parents=True, exist_ok=True)
    FOLDER.mkdir(parents=True, exist_ok=True)
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2")
    prefixes = box_prefixes()
    sources = {network: listing(network) for network in NETWORKS}
    for network in networks:
        for source in sources[network]:  # in time order, so a run that stops early leaves no gap
            if cached(source):
                continue
            started = time.time()
            for attempt in range(3):
                try:
                    table = extract(s3, source, prefixes)
                    break
                except OSError as error:
                    if attempt == 2:
                        raise
                    print("retry", source["key"], str(error)[:80], flush=True)
                    time.sleep(10)
            temporary = CACHE / (extract_name(source) + ".part")
            pq.write_table(table, temporary, compression="zstd")
            temporary.replace(CACHE / extract_name(source))
            print(f"{network} {source['year']}Q{source['quarter']}: {len(table)} tiles, {time.time() - started:.0f}s", flush=True)
    rows = [source_row(s) for network in NETWORKS for s in sources[network] if cached(s)]
    pd.DataFrame(rows).to_csv(FOLDER / "sources_rows.csv", index=False)
    print(f"{len(rows)} extracts listed in sources_rows.csv")


if __name__ == "__main__":
    chosen = sys.argv[1:] or list(NETWORKS)
    assert set(chosen) <= set(NETWORKS), chosen
    main(chosen)
