"""Download the public files behind data/shrine_visitors/ into data/shrine_visitors/raw/ and list
everything in raw/ in data/shrine_visitors/sources_rows.csv.

Every address in MANIFEST is an open download (no login, key or form). The script sends a generic
User-Agent, pauses between requests, skips files already on disk and stops using a host as soon
as it answers 401/403/429 or sends something that is not the expected kind of file.
sources_rows.csv is rewritten from what is on disk.

Most of the rows in data/shrine_visitors/counts.csv are NOT downloads. They were read from web
pages, by hand or through a page-reading tool, and typed into the files named in TRANSCRIBED
below, each row with the address it came from. This script cannot re-create those files; it only
lists them (size and checksum) beside the downloads.

Run: .venv/bin/python analysis/fetch_shrine_visitors.py
"""
import csv
import datetime
import hashlib
import pathlib
import sys
import time
import urllib.parse

import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "shrine_visitors"
RAW = OUT / "raw"
HEADERS = {"User-Agent": "research-data-fetch/1.0", "Accept": "*/*"}
PAUSE = 4.0

UK = "https://uttarakhandtourism.gov.in/assets/"

# (file name in raw/, URL, what the file is)
MANIFEST = [
    # --- Uttarakhand Tourism Development Board: yearly visitors at major destinations.
    #     Listed on https://www.uttarakhandtourism.gov.in/page/market-research-and-statistics
    ("uttarakhand_2000_2020.pdf", UK + "pdf/TouristStatistics2000_2020.pdf",
     "original PDF, Tourist statistics of major tourist destinations 2000 to 2020"),
    ("uttarakhand_2021_2023.pdf", UK + "pdf/Statistic21-23.pdf",
     "original PDF, Tourist statistics of major tourist destinations 2021 to 2023"),
    ("uttarakhand_2024.pdf", UK + "media/UTDB_media_1743665047Yearly_Report_Statistics_2024.pdf",
     "original PDF, Tourist statistics of major tourist destinations 2024"),
    ("uttarakhand_2025.pdf", UK + "media/UTDB_media_1785820386Uttarakhand_Tourist_Footfall-2025.pdf",
     "original PDF, Tourist footfall at major tourist destinations 2025"),
]

# Files in raw/ that were typed in, not downloaded: (file name, address, what the file is)
TRANSCRIBED = [
    ("ttd_darshan_listing.csv", "https://news.tirumala.org/category/darshan/",
     "transcription, not a copy of the pages: titles and addresses of the posts listed on pages 1 to 361 of the "
     "category (https://news.tirumala.org/category/darshan/page/N/), read through a page-reading tool"),
    ("ttd_post_figures.csv", "https://news.tirumala.org/category/darshan/",
     "transcription: the figure in the text of the few posts whose title gives none; each row has the post's address"),
    ("hand_compiled_rows.csv", "(many; see the source_url column of the file)",
     "hand-compiled table: one figure per row with the address and the wording it was read from"),
    ("char_dham_season_dates.csv", "(many; see the source_url column of the file)",
     "hand-compiled table: opening and closing dates of the Char Dham shrines, each with its address"),
]

# Hosts this script never requests, and why:
#   maavaishnodevi.org        Shrine Board yatra statistics; robots.txt answered HTTP 403 "Request blocked".
#                             Not used again. The board's monthly table is in hand_compiled_rows.csv only as
#                             it appeared in web-search result text, and the rows say so.
#   news.tirumala.org         TTD daily darshan bulletins. robots.txt was served once to this kind of
#                             script (it allows everything but /wp-admin/); after that the host accepted
#                             connections from this machine and never answered (22 December 2026). The
#                             listing pages were then read through a page-reading tool, a few at a time,
#                             and typed into ttd_darshan_listing.csv. No copy of the pages is kept.
#   tourism.gov.in, pib.gov.in  refused an earlier download from this project with HTTP 403.
NOT_DOWNLOADED = ["maavaishnodevi.org", "news.tirumala.org", "tourism.gov.in", "pib.gov.in"]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def looks_like(path, name):
    head = path.read_bytes()[:8]
    if name.endswith(".pdf"):
        return head.startswith(b"%PDF")
    if name.endswith(".xlsx"):
        return head.startswith(b"PK")
    return True


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    rows_path = OUT / "sources_rows.csv"
    prior = {}
    if rows_path.exists():
        with open(rows_path, newline="") as f:
            prior = {r["source_file"]: r for r in csv.DictReader(f)}
    refused, rows = set(), []
    for name, url, form in MANIFEST:
        path = RAW / name
        host = urllib.parse.urlsplit(url).netloc
        key = f"shrine_visitors/raw/{name}"
        if not path.exists():
            if host in refused:
                print(f"skip {name}: {host} refused earlier", file=sys.stderr)
                continue
            try:
                r = requests.get(url, headers=HEADERS, timeout=(20, 120))
            except requests.RequestException as e:
                print(f"FAIL {name}: {type(e).__name__}", file=sys.stderr)
                time.sleep(PAUSE)
                continue
            if r.status_code in (401, 403, 429):
                refused.add(host)
                print(f"REFUSED {name}: HTTP {r.status_code} from {host}; not retrying this host", file=sys.stderr)
                time.sleep(PAUSE)
                continue
            if r.status_code != 200:
                print(f"FAIL {name}: HTTP {r.status_code}", file=sys.stderr)
                time.sleep(PAUSE)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(r.content)
            if not looks_like(path, name):
                refused.add(host)  # a challenge page instead of the file counts as a refusal
                print(f"REFUSED {name}: body is not the expected file type; removed", file=sys.stderr)
                path.unlink()
                time.sleep(PAUSE)
                continue
            print(f"got  {name} {path.stat().st_size:,} bytes")
            retrieved = datetime.date.today().isoformat()
            time.sleep(PAUSE)
        else:
            retrieved = prior.get(key, {}).get("retrieved") or datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
        rows.append({"source_file": key, "retrieved": retrieved, "source_url": url, "snapshot_form": form,
                     "bytes": path.stat().st_size, "sha256": sha256(path)})
    for name, url, form in TRANSCRIBED:
        path = RAW / name
        if not path.exists():
            print(f"MISSING {name}: typed-in file is not in raw/", file=sys.stderr)
            continue
        key = f"shrine_visitors/raw/{name}"
        digest = sha256(path)
        old = prior.get(key, {})
        retrieved = old.get("retrieved") if old.get("sha256") == digest else None
        retrieved = retrieved or datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
        rows.append({"source_file": key, "retrieved": retrieved, "source_url": url, "snapshot_form": form,
                     "bytes": path.stat().st_size, "sha256": digest})
    with open(rows_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} files listed in {rows_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
