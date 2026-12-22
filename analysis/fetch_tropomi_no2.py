"""Fetch monthly mean tropospheric NO2 columns from the TROPOMI instrument, as published by KNMI's TEMIS service.

Source: https://www.temis.nl/airpollution/no2col/no2month_tropomi.php ("Monthly mean tropospheric NO2 from
TROPOMI, version 1.0"). For each month the page links one gzipped text file of the whole world on a 0.125
degree grid ("TOMS format", about 5 MB). The script

  1. reads robots.txt of the site and of the host its data links point to, saves what each answered, and
     stops if a robots.txt disallows the paths used here (on 22 December 2026 neither had one: the site
     answered 404, and the file host 403 "AccessDenied", which is what it answers for any file not there),
  2. saves the pages that state the terms of use, the data versions and the range of dates on offer,
  3. opens the page of each month from February 2018 to the last complete month, takes the address of the
     data file from the link on that page, and downloads it,
  4. writes `sources_rows.csv` (address, date, size and SHA-256 of every file) and `grid_files.csv` (the
     month each file is for and the date the server says it was last changed).

Everything goes to `data/tropomi_no2/raw/`. A file already there is not fetched again. Any refusal of a page
or a data file (401, 403, 429, a robots.txt disallow) stops the run. Four seconds pass between requests, and
a server error (5xx) is tried again twice after a longer wait. No login, no key.

Usage: `../.venv/bin/python fetch_tropomi_no2.py [last month as YYYYMM]`; then `python -I prepare_tropomi_no2.py`.
"""

import csv
import hashlib
import re
import sys
import time
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib import robotparser

import requests

FOLDER = Path(__file__).resolve().parents[1] / "data" / "tropomi_no2"
RAW = FOLDER / "raw"
SITE = "https://www.temis.nl"
ARCHIVE = SITE + "/airpollution/no2col/no2month_tropomi.php"
TERMS = SITE + "/airpollution/no2.php"
VERSIONS = SITE + "/airpollution/no2col/tropomi_no2_data_versions.php"
FORMAT_NOTE = "https://d37onar3vnbj2y.cloudfront.net/static/docs/README_TOMSASCII.pdf"  # linked from TERMS as "Reading instructions for ASCII TOMS dataformat"
FILE_HOST = "https://d1qb6yzwaaq4he.cloudfront.net"  # where every month's page points for its data file
AGENT = "research-data-fetch/1.0"
PAUSE = 4.0
FIRST = (2018, 2)  # the archive page: "Data is available for the dates 01 February 2018 to ..."
WORLD = 9  # the "Region" value of the whole-world page; the data file is the same world grid for every region
REFUSALS = {401, 403, 407, 429, 451}


class Refused(Exception):
    pass


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found, self.href = [], None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href, self.text = dict(attrs).get("href"), ""

    def handle_data(self, data):
        if self.href is not None:
            self.text += data

    def handle_endtag(self, tag):
        if tag == "a" and self.href is not None:
            self.found.append((self.href, " ".join(self.text.split())))
            self.href = None


def get(session, url, refuse=True):
    """One request after a pause. A server error (5xx) is tried again twice, a minute and then two minutes later; a refusal ends the run."""
    for wait in (0, 60, 120):
        time.sleep(PAUSE + wait)
        r = session.get(url, timeout=120)
        if r.status_code < 500:
            break
        print(f"{r.status_code} for {url}", flush=True)
    if refuse and r.status_code in REFUSALS:
        raise Refused(f"{r.status_code} for {url}: stopping, nothing further is requested")
    return r


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def months(last):
    y, m = FIRST
    while (y, m) <= last:
        yield y, m
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)


def main():
    today = date.today()
    last = (int(sys.argv[1][:4]), int(sys.argv[1][4:])) if len(sys.argv) > 1 else ((today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12))
    session = requests.Session()
    session.headers["User-Agent"] = AGENT
    fetched = {}  # path -> (address, kind of copy)

    # 1. robots.txt of the site whose pages are read and of the host of the data files. A missing file means no rule is stated.
    # The file host answers 403 "AccessDenied" for robots.txt, as it does for any address that holds no file (seen by asking
    # for a made-up file name on 22 December 2026), so that answer is recorded and not read as a refusal of the data files.
    for host, name, paths in ((SITE, "robots_www_temis_nl.txt", (ARCHIVE, TERMS, VERSIONS)), (FILE_HOST, "robots_file_host.txt", (FILE_HOST + "/tropomi/no2/",))):
        robots = get(session, host + "/robots.txt", refuse=False)
        save(RAW / "pages" / name, f"HTTP {robots.status_code}\n".encode() + robots.content)
        fetched[RAW / "pages" / name] = (host + "/robots.txt", "HTTP status line followed by the response body")
        if robots.status_code == 200:
            rules = robotparser.RobotFileParser()
            rules.parse(robots.text.splitlines())
            for url in paths:
                if not rules.can_fetch(AGENT, url):
                    raise Refused(f"robots.txt disallows {url}")
        elif host == SITE and robots.status_code in REFUSALS:
            raise Refused(f"robots.txt answered {robots.status_code}")
        print(f"{host}/robots.txt: {robots.status_code}")

    # 2. The pages that state the terms, the data versions and the dates on offer, and the note on the file format.
    for url, name in ((TERMS, "no2.html"), (VERSIONS, "tropomi_no2_data_versions.html"), (ARCHIVE, "no2month_tropomi.html"), (FORMAT_NOTE, "README_TOMSASCII.pdf")):
        path = RAW / "pages" / name
        if not path.exists():
            r = get(session, url)
            r.raise_for_status()
            save(path, r.content)
        fetched[path] = (url, "original PDF" if name.endswith(".pdf") else "original HTML")

    # 3. One page and one data file per month.
    listing = []
    for y, m in months(last):
        page_url = f"{ARCHIVE}?Region={WORLD}&Year={y}&Month={m:02d}"
        page = RAW / "pages" / f"month_{y}{m:02d}.html"
        if not page.exists():
            r = get(session, page_url)
            r.raise_for_status()
            save(page, r.content)
        fetched[page] = (page_url, "original HTML")
        parser = Links()
        parser.feed(page.read_text(errors="replace"))
        links = [href for href, text in parser.found if href and href.endswith(".asc.gz")]
        if len(links) != 1:
            print(f"{y}-{m:02d}: the page links {len(links)} data files; skipped")
            listing.append({"year": y, "month": m, "page": page_url, "data_address": "", "source_file": "", "last_modified": "", "bytes": ""})
            continue
        url = "https:" + links[0] if links[0].startswith("//") else requests.compat.urljoin(page_url, links[0])
        assert re.fullmatch(rf".*/no2_{y}{m:02d}\.asc\.gz", url), url
        grid, stamp = RAW / "grids" / f"no2_{y}{m:02d}.asc.gz", RAW / "grids" / f"no2_{y}{m:02d}.last_modified.txt"
        if not grid.exists():
            r = get(session, url)
            r.raise_for_status()
            assert r.content[:2] == b"\x1f\x8b", f"{url} is not a gzip file"
            save(grid, r.content)
            stamp.write_text(r.headers.get("Last-Modified", ""))
            print(f"{y}-{m:02d}: {len(r.content):,} bytes, last changed {r.headers.get('Last-Modified', 'not stated')}", flush=True)
        fetched[grid] = (url, "original gzipped text grid")
        listing.append({"year": y, "month": m, "page": page_url, "data_address": url, "source_file": f"tropomi_no2/raw/grids/{grid.name}",
                        "last_modified": stamp.read_text().strip() if stamp.exists() else "", "bytes": grid.stat().st_size})

    # 4. What was fetched.
    with open(FOLDER / "grid_files.csv", "w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(listing[0]))
        writer.writeheader()
        writer.writerows(listing)
    with open(FOLDER / "sources_rows.csv", "w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"])
        for path, (url, form) in sorted(fetched.items()):
            retrieved = date.fromtimestamp(path.stat().st_mtime).isoformat()
            writer.writerow([path.relative_to(FOLDER.parent).as_posix(), retrieved, url, form, path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest()])
    print(f"{sum(bool(row['source_file']) for row in listing)} monthly grids of {len(listing)} months asked for; {len(fetched)} files listed in sources_rows.csv")


if __name__ == "__main__":
    try:
        main()
    except Refused as refusal:
        sys.exit(f"REFUSED: {refusal}")
