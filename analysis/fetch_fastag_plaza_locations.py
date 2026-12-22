"""Download the two plaza lists that `prepare_fastag_plaza_locations.py` reads.

Both are published by Indian Highways Management Company Limited (IHMCL), the company that prints the monthly
FASTag reports in `data/fastag_tolls`:

* "Plaza Master" workbook, linked from https://ihmcl.co.in/etc-infrastructure/ ("click here to view the
  complete list"): plaza code, name, town, state, latitude and longitude, plaza type, live date.
* "National Highway (NH) Fee Plazas" PDF: plaza code, name, state, district, highway section, highway number,
  project unit, regional office.

ihmcl.co.in/robots.txt (read 22 December 2026) allows ordinary automated reading and bars only named
"training" crawlers. Two files, one request each, a pause between them, a generic User-Agent. A file already
in `raw/ihmcl/` is not fetched again. `sources_rows.csv` gets one row per file (address, date, size, hash).

The prepare script also reads the two OpenStreetMap files that `fetch_fastag_tolls.py` saved under
`data/fastag_tolls/raw/osm/`; nothing is fetched from OpenStreetMap here.

Run as `python analysis/fetch_fastag_plaza_locations.py`.
"""

import csv
import datetime
import hashlib
import pathlib
import time
import urllib.request

FOLDER = pathlib.Path(__file__).resolve().parents[1] / "data" / "fastag_plaza_locations"
AGENT = "research-data-fetch/1.0"
PAUSE = 10          # seconds between requests
HEADER = ["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"]
FILES = [("Plaza-Master-for-IHMCL.xlsx", "https://ihmcl.co.in/wp-content/uploads/2023/03/Plaza-Master-for-IHMCL.xlsx",
          "original workbook, plaza master with coordinates, last changed February 2023"),
         ("NH-Fee-Plaza.pdf", "https://ihmcl.co.in/wp-content/uploads/2025/09/NH-Fee-Plaza.pdf",
          "original PDF, list of national highway fee plazas with districts, September 2025")]


def main():
    target = FOLDER / "raw" / "ihmcl"
    target.mkdir(parents=True, exist_ok=True)
    known = {}
    if (FOLDER / "sources_rows.csv").exists():
        with open(FOLDER / "sources_rows.csv", newline="") as handle:
            known = {row["source_file"]: row for row in csv.DictReader(handle)}
    rows = []
    for name, url, form in FILES:
        path, label = target / name, f"fastag_plaza_locations/raw/ihmcl/{name}"
        if path.exists():
            body = path.read_bytes()
            seen = known.get(label, {}).get("retrieved") or datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
        else:
            request = urllib.request.Request(url, headers={"User-Agent": AGENT})
            with urllib.request.urlopen(request, timeout=120) as answer:
                body = answer.read()
            path.write_bytes(body)
            seen = datetime.date.today().isoformat()
            time.sleep(PAUSE)
        rows.append({"source_file": label, "retrieved": seen, "source_url": url, "snapshot_form": form, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    with open(FOLDER / "sources_rows.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "files;", sum(r["bytes"] for r in rows), "bytes")


if __name__ == "__main__":
    main()
