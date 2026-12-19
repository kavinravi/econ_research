"""Download the SFLC.in internet shutdown tracker (listing pages, one page per incident, summary counts)
and the Access Now STOP workbook.

Pages are cached in a scratch folder (first argument) and then packed, byte for byte, into two
tar.gz archives under data/internet_shutdowns/raw/. Run once; prepare_internet_shutdowns.py needs no network.
"""

import gzip
import io
import json
import re
import sys
import tarfile
import time
from pathlib import Path

import requests

BASE = "https://internetshutdowns.in"
RAW = Path(__file__).resolve().parents[1] / "data" / "internet_shutdowns" / "raw"
API = ["get-shutdowns-year", "getAllShutdowns/", "get-graph-network/", "get-graph-nature/", "get-graph-time/"]


def get(session, url, path, pause=0.3):
    if not path.exists():
        for attempt in range(5):
            reply = session.get(url, timeout=90)
            if reply.status_code == 200:
                break
            time.sleep(5 * (attempt + 1))
        reply.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(reply.content)
        time.sleep(pause)
    return path.read_bytes()


def pack(name, folder):
    """Tar the cached pages in name order with fixed metadata so the archive is reproducible."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for path in sorted(folder.iterdir()):
            info = tarfile.TarInfo(f"{folder.name}/{path.name}")
            info.size, info.mtime, info.mode = path.stat().st_size, 0, 0o644
            tar.addfile(info, path.open("rb"))
    with open(RAW / name, "wb") as out, gzip.GzipFile(fileobj=out, mode="wb", mtime=0) as zipped:
        zipped.write(buffer.getvalue())


def main(cache):
    cache = Path(cache)
    RAW.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"

    for endpoint in API:
        name = "sflc_" + endpoint.strip("/").replace("-", "_") + ".json"
        (RAW / name).write_bytes(get(session, f"{BASE}/{endpoint}", cache / "api" / name))
    states = [row["fields"]["state"] for row in json.loads(json.loads((RAW / "sflc_getAllShutdowns.json").read_text())["msg"])]
    for endpoint in ["getShutdowns", "getStateWise"]:  # district counts, and the latest 20 incidents with UTC timestamps
        replies = {}
        for state in states:
            body = get(session, f"{BASE}/{endpoint}/?state={requests.utils.quote(state)}", cache / endpoint / f"{state}.json")
            replies[state] = json.loads(json.loads(body)["msg"])
        (RAW / f"sflc_{endpoint}_by_state.json").write_text(json.dumps(replies, indent=1, sort_keys=True))
    book = "https://docs.google.com/spreadsheets/d/1DvPAuHNLp5BXGb0nnZDGNoiIwEeu2ogdXEIDvT4Hyfk/export?format=xlsx"
    (RAW / "accessnow_keepiton_stop_2016_2025.xlsx").write_bytes(get(session, book, cache / "accessnow.xlsx"))

    first = get(session, f"{BASE}/india-shutdowns/", cache / "sflc_listing" / "page_001.html").decode()
    pages = int(re.search(r"Page 1 of (\d+)", first)[1])
    links = []
    for page in range(1, pages + 1):
        html = get(session, f"{BASE}/india-shutdowns/?page={page}", cache / "sflc_listing" / f"page_{page:03d}.html").decode()
        links += re.findall(r'href="(/india-shutdowns/(\d+)/[^"]+/)"', html)
    links = sorted(set(links), key=lambda link: int(link[1]))
    print(pages, "listing pages,", len(links), "incidents")
    for n, (href, key) in enumerate(links):
        get(session, BASE + href, cache / "sflc_incident" / f"{int(key):04d}.html")
        if n % 100 == 0:
            print(n, flush=True)
    pack("sflc_listing_pages.tar.gz", cache / "sflc_listing")
    pack("sflc_incident_pages.tar.gz", cache / "sflc_incident")


if __name__ == "__main__":
    main(sys.argv[1])
