"""Fetch the India part of Meta's Movement Distribution maps from the Humanitarian Data Exchange.

Source: "Movement Distribution", Data for Good at Meta, https://data.humdata.org/dataset/movement-distribution
(licence CC BY). Each file is a global CSV of 160 to 200 MB with one row per GADM region, day and
distance category: the share of Facebook app users with Location Services on, living in the region,
whose one randomly drawn location ping of the day was 0 km, 0 to 10 km, 10 to 100 km or 100 km or
more from home. India is reported for GADM 3.6 level-2 regions (districts as of about 2014).

Since March 2026 the page keeps only about 90 days: two files a month, and older files are deleted
(their links return 404 and no archive holds them). So this script adds, it never rebuilds: every run
cuts the India rows out of whichever files are on the page and have not been cut before, and leaves
earlier extracts alone. An extract whose global file has left the page cannot be fetched again; the
copy under `data/meta_movement/raw/` is then the only one. Run the script at least every two months.

Written to `data/meta_movement/raw/`: `india_<first day>_<last day>_<resource id>.csv.gz` (the India
rows, all seven columns, unchanged), `extracts.csv` (one line per extract: the global file it came
from, with size and sha256), and Meta's readme PDF. `data/meta_movement/sources_rows.csv` is written
from `extracts.csv`. Kept outside the repository, in the cache folder: the global files, the page's
catalogue record, and the GADM 3.6 India shapefile that `prepare_meta_movement.py` needs (GADM's
licence does not allow passing its files on).

Usage: `../.venv/bin/python -I fetch_meta_movement.py [--cache DIR] [--drop-originals]`. The cache
defaults to `.cache_raw/meta_movement/`. Global files already in the cache with the catalogue's size
are not downloaded again. `--drop-originals` deletes each global file once its extract is written.
"""

import argparse
import csv
import datetime
import gzip
import hashlib
import io
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "data" / "meta_movement"
RAW = FOLDER / "raw"
CACHE = ROOT / ".cache_raw" / "meta_movement"
PAGE = "https://data.humdata.org/dataset/movement-distribution"
API = "https://data.humdata.org/api/3/action/package_show?id=movement-distribution"
GADM_URL = "https://geodata.ucdavis.edu/gadm/gadm3.6/shp/gadm36_IND_shp.zip"
GADM_FILE = "gadm36_IND_shp.zip"
README_PDF = "movement-distribution-readme-data-for-good-at-meta.pdf"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; research-data-fetch/1.0)"}
PAUSE = 5  # seconds between requests
COUNTRY = "IND"
COLUMNS = ["gadm_id", "gadm_name", "country", "polygon_level", "home_to_ping_distance_category",
           "distance_category_ping_fraction", "ds"]
INDEX_COLUMNS = ["extract_file", "retrieved", "resource_id", "resource_name", "source_url", "hdx_last_modified",
                 "original_bytes", "original_sha256", "first_day", "last_day", "days", "india_rows", "india_regions",
                 "bytes", "sha256"]
SOURCE_COLUMNS = ["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url, path):
    """Stream a URL to a file (through a .part file), then pause."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    with requests.get(url, headers=HEADERS, stream=True, timeout=120) as response:
        response.raise_for_status()  # a refusal (403, 429) stops the run: do not retry by another route
        with open(part, "wb") as out:
            for block in response.iter_content(1 << 20):
                out.write(block)
    part.replace(path)
    time.sleep(PAUSE)


def read_index():
    path = RAW / "extracts.csv"
    if not path.exists():
        return []
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def write_table(path, columns, rows):
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def cut(original, resource_id):
    """Write the India rows of one global file as a gzip CSV; return its path and what it holds."""
    rows, days, regions = [], set(), set()
    with open(original, newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        assert header == COLUMNS, header
        country = header.index("country")
        for row in reader:
            if row[country] == COUNTRY:
                rows.append(row)
                regions.add(row[0])
                days.add(row[6])
    assert rows, f"no {COUNTRY} rows in {original.name}"
    rows.sort(key=lambda r: (r[6], r[0], r[4]))  # day, region, distance category: the global files are unordered
    text = io.StringIO()
    writer = csv.writer(text, quoting=csv.QUOTE_ALL, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    path = RAW / f"india_{min(days)}_{max(days)}_{resource_id[:8]}.csv.gz"
    with open(path, "wb") as out, gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0) as packed:
        packed.write(text.getvalue().encode("utf-8"))
    return path, {"first_day": min(days), "last_day": max(days), "days": len(days), "india_rows": len(rows),
                  "india_regions": len(regions)}


def source_rows(index, today, pdf_url):
    rows = []
    for e in index:
        form = (f"India rows (country = {COUNTRY}) of the global CSV \"{e['resource_name']}\" ({e['original_bytes']} bytes, "
                f"sha256 {e['original_sha256']}, HDX resource {e['resource_id']}, last modified {e['hdx_last_modified'][:10]}): "
                f"{e['india_rows']} rows, {e['india_regions']} GADM level-2 regions, days {e['first_day']} to {e['last_day']}, "
                "all seven columns unchanged, sorted by day, region and category, gzip; bytes and sha256 are those of the "
                "extract; the global file is not stored, and HDX deletes it after about 90 days")
        rows.append({"source_file": f"meta_movement/raw/{e['extract_file']}", "retrieved": e["retrieved"],
                     "source_url": e["source_url"], "snapshot_form": form, "bytes": e["bytes"], "sha256": e["sha256"]})
    pdf = RAW / README_PDF
    if pdf.exists():
        kept = {r["source_file"]: r for r in read_sources()}.get(f"meta_movement/raw/{README_PDF}")
        same = kept and kept["sha256"] == sha256(pdf)
        rows.append({"source_file": f"meta_movement/raw/{README_PDF}", "retrieved": kept["retrieved"] if same else today,
                     "source_url": pdf_url or (kept["source_url"] if kept else PAGE),
                     "snapshot_form": "original PDF (Meta's readme for the dataset, dated 13 December 2022)",
                     "bytes": pdf.stat().st_size, "sha256": sha256(pdf)})
    return rows


def read_sources():
    path = FOLDER / "sources_rows.csv"
    if not path.exists():
        return []
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--drop-originals", action="store_true")
    args = parser.parse_args()
    today = datetime.date.today().isoformat()
    originals = args.cache / "originals"
    for folder in (RAW, originals, args.cache / "api", args.cache / "gadm"):
        folder.mkdir(parents=True, exist_ok=True)

    response = requests.get(API, headers=HEADERS, timeout=120)
    response.raise_for_status()
    time.sleep(PAUSE)
    (args.cache / "api" / f"package_{today}.json").write_bytes(response.content)
    package = response.json()["result"]
    print(f"HDX: {package['title']}, licence {package['license_title']}, data dates {package['dataset_date']}, "
          f"last modified {package['last_modified'][:10]}, {len(package['resources'])} files")

    index, pdf_url = read_index(), None
    for resource in package["resources"]:
        url, name = resource["url"], resource["name"]
        if resource["format"].upper() == "PDF":
            target = RAW / README_PDF
            if not target.exists() or target.stat().st_size != resource["size"]:
                download(url, target)
                print(f"readme PDF: {target.stat().st_size} bytes")
            pdf_url = url
            continue
        if resource["format"].upper() != "CSV":
            print(f"skipped (not CSV): {name}")
            continue
        known = [e for e in index if e["resource_id"] == resource["id"]]
        if known and known[0]["original_bytes"] == str(resource["size"]) and known[0]["hdx_last_modified"] == resource["last_modified"] \
                and (RAW / known[0]["extract_file"]).exists():
            print(f"have {known[0]['extract_file']}")
            continue
        original = originals / f"{resource['id']}__{url.rsplit('/', 1)[1]}"
        if not original.exists() or original.stat().st_size != resource["size"]:
            print(f"downloading {name} ({resource['size']} bytes)")
            download(url, original)
        assert original.stat().st_size == resource["size"], (original, original.stat().st_size, resource["size"])
        for old in known:  # the page replaced this file: the new cut takes the place of the old one
            (RAW / old["extract_file"]).unlink(missing_ok=True)
            index.remove(old)
        path, held = cut(original, resource["id"])
        index.append({"extract_file": path.name, "retrieved": today, "resource_id": resource["id"], "resource_name": name,
                      "source_url": url, "hdx_last_modified": resource["last_modified"], "original_bytes": original.stat().st_size,
                      "original_sha256": sha256(original), **held, "bytes": path.stat().st_size, "sha256": sha256(path)})
        print(f"wrote {path.name}: {held['india_rows']} rows, {held['india_regions']} regions, {held['first_day']} to {held['last_day']}")
        if args.drop_originals:
            original.unlink()
        index.sort(key=lambda e: (e["first_day"], e["last_day"], e["resource_id"]))
        write_table(RAW / "extracts.csv", INDEX_COLUMNS, index)  # saved after every file, so a stopped run loses nothing

    on_page = {r["id"] for r in package["resources"]}
    gone = [e["extract_file"] for e in index if e["resource_id"] not in on_page]
    print(f"{len(index)} extracts, {len(gone)} of them from files no longer on the page")
    write_table(FOLDER / "sources_rows.csv", SOURCE_COLUMNS, source_rows(index, today, pdf_url))

    gadm = args.cache / "gadm" / GADM_FILE
    if not gadm.exists():
        download(GADM_URL, gadm)
    print(f"GADM 3.6 India shapefile: {gadm} ({gadm.stat().st_size} bytes, sha256 {sha256(gadm)})")


if __name__ == "__main__":
    main()
