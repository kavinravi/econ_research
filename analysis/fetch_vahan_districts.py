"""Download the pages behind the office-to-district table of `prepare_vahan_districts.py`.

Saves, under `data/vahan_registrations/raw/rto_lists/`, Wikipedia's list of transport office codes
at a pinned revision and, through the MediaWiki API, the lead section (wikitext) of the page of
every town that the preparation needs: the towns the list links for offices whose name is not a
district, and the towns whose name an unlisted office carries. Pages already saved are not
fetched again, so run it again after adding titles to `prepare_vahan_districts.TITLES`.
Writes the manifest `data/vahan_registrations/sources_rows_districts.csv`.
"""

import hashlib
import json
import time
from urllib.parse import quote

import pandas as pd
import requests

from prepare_vahan_districts import FOLDER, LIST_FILE, LIST_URL, PAGES, plan, saved_pages

AGENT = {"User-Agent": "research-data-fetch/1.0 (python-requests)"}
API = ("https://en.wikipedia.org/w/api.php?action=query&prop=revisions&rvprop=ids%7Ctimestamp%7Ccontent&rvslots=main"
       "&rvsection=0&redirects=1&format=json&formatversion=2&titles=")
RETRIEVED = "2026-12-18"
BATCH = 50


def get(url):
    """One polite request: a pause after each, and a single wait-and-retry when the server asks to slow down."""
    reply = requests.get(url, headers=AGENT, timeout=120)
    if reply.status_code == 429:
        time.sleep(int(reply.headers.get("Retry-After", 60)) + 5)
        reply = requests.get(url, headers=AGENT, timeout=120)
    reply.raise_for_status()
    time.sleep(6)
    return reply.content


def main():
    PAGES.mkdir(parents=True, exist_ok=True)
    if not (PAGES / LIST_FILE).exists():
        (PAGES / LIST_FILE).write_bytes(get(LIST_URL + "&action=render"))
    asked = saved_pages()[1]
    missing = [t for t in plan()[-1] if t not in asked]
    number = len(list(PAGES.glob("town_pages_*.json")))
    for start in range(0, len(missing), BATCH):
        number += 1
        url = API + quote("|".join(missing[start:start + BATCH]), safe="|")
        body = json.loads(get(url))
        assert "batchcomplete" in body, url
        body["source_url"], body["titles_asked"] = url, missing[start:start + BATCH]
        (PAGES / f"town_pages_{number:03d}.json").write_text(json.dumps(body, ensure_ascii=False, indent=0), encoding="utf-8")
    rows = []
    for path in sorted(PAGES.iterdir()):
        body = path.read_bytes()
        api = path.suffix == ".json"
        rows.append({"source_file": f"vahan_registrations/raw/rto_lists/{path.name}", "retrieved": RETRIEVED,
                     "source_url": json.loads(body)["source_url"] if api else LIST_URL + "&action=render",
                     "snapshot_form": "MediaWiki API response with lead-section wikitext, request URL added" if api
                     else "page HTML at a pinned revision",
                     "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    pd.DataFrame(rows).to_csv(FOLDER / "sources_rows_districts.csv", index=False)
    print(len(missing), "titles fetched;", len(rows), "files in manifest")


if __name__ == "__main__":
    main()
