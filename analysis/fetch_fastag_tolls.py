"""Download the monthly FASTag toll reports of the Indian Highways Management Company (IHMCL), and a map of toll booths.

IHMCL lists three monthly series at https://ihmcl.co.in/etc-transaction-reports/ and this script takes every
file linked under each of them, into `data/fastag_tolls/raw/<series>/`:

* `plaza`        "VC Wise Monthly ETC FASTag Report": one row per toll plaza with the count and rupee amount of
                 FASTag transactions by vehicle class (yearly zip archives for 2022 to 2024, one PDF a month
                 from 2025, PDF and Excel from April 2026).
* `annual_pass`  "Monthly Annual Pass Report" (from August 2025).
* `mlff`         "Monthly Data for Toll Plazas on MLFF based tolling" (from May 2026).

Where to put a plaza on the map comes from two open lists. `raw/nhai_tis_mirror/` holds the plazas of the
National Highways Authority's toll information system (tis.nhai.gov.in) with their coordinates, as the public
GitHub project geohacker/toll-plazas-india scraped them on 1 March 2022, its last full copy (the site itself
did not answer from here). `raw/osm/` holds two Overpass API replies: every toll booth and toll gantry in
India, and every named settlement within 5 km of one (a plaza is usually called after the village beside it).
(c) OpenStreetMap contributors, Open Database Licence 1.0.

A file already in `raw/` is not downloaded again (delete it to refresh), so a rerun only asks for the page
and for what is new. There is a pause between requests. `report_files.csv` says
which series, year and month the page gives for each file. Run as `python fetch_fastag_tolls.py` from
`analysis/`; add `--no-osm` to skip the map request.
"""

import csv
import datetime
import hashlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from bs4 import BeautifulSoup
from prepare_pulse import DATA

FOLDER = DATA / "fastag_tolls"
PAGE = "https://ihmcl.co.in/etc-transaction-reports/"
AGENT = "Mozilla/5.0 (X11; Linux x86_64) research-data-fetch"
API_AGENT = "research-data-fetch/1.0"          # the Overpass API answers 406 to a browser-style name
PAUSE = 2.0
SERIES = {
    "VC Wise Monthly ETC FASTag Report": "plaza",
    "Monthly Annual Pass Report": "annual_pass",
    "Monthly Data for Toll Plazas on MLFF based tolling": "mlff",
}
MONTHS = {name: i + 1 for i, name in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
OVERPASS = "https://overpass-api.de/api/interpreter"
BOX = "6.0,68.0,37.5,97.5"          # south, west, north, east: India with a margin; points outside India drop out in the district join
QUERY = f"""[out:json][timeout:900];
(nwr["barrier"="toll_booth"]({BOX});
 nwr["highway"="toll_gantry"]({BOX}););
out tags center qt;"""
NEAR = f"""[out:json][timeout:900];
(nwr["barrier"="toll_booth"]({BOX});
 nwr["highway"="toll_gantry"]({BOX});)->.booths;
node(around.booths:5000)["place"~"^(city|town|village|hamlet|suburb|neighbourhood|locality|isolated_dwelling)$"];
out body qt;"""
MIRROR = "https://raw.githubusercontent.com/geohacker/toll-plazas-india/master/data/01-03-2022/tolls-with-metadata.csv"
HEADER = "source_file,retrieved,source_url,snapshot_form,bytes,sha256"


def get(url, data=None, timeout=300, agent=AGENT):
    request = urllib.request.Request(url, data=data, headers={"User-Agent": agent})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return reply.read()


def listing(html):
    """Every report linked on the page: series, year and month as the page labels them, and the address."""
    soup = BeautifulSoup(html, "lxml")
    series = year = month = None
    found = []
    for tag in soup.find_all(["p", "h4", "strong", "a"]):
        text = tag.get_text(" ", strip=True)
        if tag.name == "p":
            if text in SERIES:
                series, year, month = SERIES[text], None, None
            elif text.startswith("Disclaimer"):
                series = None
        elif series is None:
            continue
        elif tag.name == "h4" and re.fullmatch(r"20\d\d", text):
            year, month = int(text), None
        elif tag.name == "strong" and text[:3].lower() in MONTHS:
            month = MONTHS[text[:3].lower()]
        elif tag.name == "a" and re.search(r"/wp-content/uploads/.+\.(pdf|xlsx|zip)$", tag.get("href", ""), re.I):
            url = tag["href"]
            kind = url.rsplit(".", 1)[1].lower()
            label = MONTHS.get(text[:3].lower(), month)          # 2025 and earlier name the month in the link itself
            found.append({"series": series, "year": year, "month": "" if kind == "zip" else label, "format": kind,
                          "file": f"raw/{series}/{url.rsplit('/', 1)[1]}", "source_url": url})
    return found


def main():
    today = datetime.date.today().isoformat()
    FOLDER.mkdir(parents=True, exist_ok=True)
    known = {}
    if (FOLDER / "sources_rows.csv").exists():
        with open(FOLDER / "sources_rows.csv", newline="") as handle:
            known = {row["source_file"]: row for row in csv.DictReader(handle)}
    rows = []

    def keep(path, url, form, body=None):
        name = f"fastag_tolls/{path.relative_to(FOLDER)}"
        if body is None and path.exists():          # already here: keep its row, or describe the file as it stands
            had = path.read_bytes()
            seen = datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
            rows.append(known.get(name) or {"source_file": name, "retrieved": seen, "source_url": url, "snapshot_form": form,
                                            "bytes": len(had), "sha256": hashlib.sha256(had).hexdigest()})
            return False
        if body is None:
            body = get(url)
            time.sleep(PAUSE)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        rows.append({"source_file": name, "retrieved": today, "source_url": url, "snapshot_form": form,
                     "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
        return True

    html = get(PAGE)
    time.sleep(PAUSE)
    keep(FOLDER / "raw" / "etc_transaction_reports.html", PAGE, "original HTML of the page that lists the reports", html)
    files = listing(html.decode("utf-8", "replace"))
    assert len(files) >= 50 and len({f["file"] for f in files}) == len(files), len(files)
    for f in files:
        when = f"{f['year']}" if f["format"] == "zip" else f"{f['year']}-{int(f['month']):02d}"
        form = {"pdf": "original PDF", "xlsx": "original Excel workbook", "zip": "original zip archive of that year's monthly files"}[f["format"]]
        fresh = keep(FOLDER / f["file"], f["source_url"], f"{form}, series {f['series']}, {when}")
        print("downloaded" if fresh else "kept", f["file"], flush=True)
    with open(FOLDER / "report_files.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["series", "year", "month", "format", "file", "source_url"])
        writer.writeheader()
        writer.writerows(files)

    def save():
        listed = {r["source_file"] for r in rows}
        extra = [row for name, row in known.items() if name not in listed and (DATA / name).exists()]          # rows another step added stay
        with open(FOLDER / "sources_rows.csv", "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=HEADER.split(","), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows + extra)

    save()
    path = FOLDER / "raw" / "nhai_tis_mirror" / "tolls-with-metadata_2022-03-01.csv"
    form = "CSV from the public GitHub mirror geohacker/toll-plazas-india: the highway authority's toll information system as scraped on 1 March 2022"
    if not path.exists():
        keep(path, MIRROR, form, get(MIRROR, agent=API_AGENT))
        time.sleep(PAUSE)
    else:
        keep(path, MIRROR, form)
    replies = {"india_toll_booths_overpass.json": (QUERY, "every toll booth and toll gantry"),
               "india_places_near_toll_booths_overpass.json": (NEAR, "every named settlement within 5 km of a toll booth or gantry")}
    for name, (query, what) in replies.items():
        path = FOLDER / "raw" / "osm" / name
        form = f"Overpass API reply (JSON), {what}: the query is in analysis/fetch_fastag_tolls.py"
        if path.exists() or "--no-osm" in sys.argv:
            if path.exists():
                keep(path, OVERPASS, form)
            continue
        for attempt in range(4):          # the public server answers 502 or 504 when busy
            try:
                body = get(OVERPASS, urllib.parse.urlencode({"data": query}).encode(), timeout=1200, agent=API_AGENT)
                break
            except urllib.error.HTTPError as error:
                if error.code not in (429, 502, 503, 504) or attempt == 3:
                    raise
                time.sleep(60 * (attempt + 1))
        keep(path, OVERPASS, form, body)
        time.sleep(30)
    save()
    print(len(files), "report files listed;", len(rows), "rows in sources_rows.csv")


if __name__ == "__main__":
    main()
