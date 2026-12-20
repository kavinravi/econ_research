"""Download state-level retail-investing sources and list them in data/retail_investing/sources_rows.csv.

Mutual funds: the Association of Mutual Funds in India (AMFI) page "Classified Average AUM"
(https://www.amfiindia.com/aum-data/classified-average-aum, type "State wise", all mutual funds)
reads one JSON document per month from the site's own endpoint /api/statewise-data. Each document
is the "State/UT wise contribution to AAUM of category of schemes" table for that month, summed
over all fund houses. A month that AMFI has not uploaded comes back with an empty table and is
not saved.

Stock-market investors: the exchanges and one depository refused scripted requests on
19 and 20 December 2026 and are not used: www.nseindia.com and nsearchives.nseindia.com (connection reset
on every request, including robots.txt), www.bseindia.com (403 Access Denied) and
www.cdslindia.com (403 browser challenge). What is fetched instead is the one open document found
with state-level counts, a Lok Sabha answer whose Annexure A gives unique demat account holders by
state for 2020 to 2024 (OTHER_FILES, one plain request each).

AMFI's terms of use restrict storing and republishing site content (see the README): check them
before committing or sharing what this script downloads.

Files already in raw/ are not downloaded again and keep the retrieval date recorded for them.
Requests carry a generic User-Agent, no cookies and no identifying details, and are spaced out.
"""

import datetime
import hashlib
import json
import time
from pathlib import Path

import pandas as pd
import requests

FOLDER = Path(__file__).resolve().parents[1] / "data" / "retail_investing"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) research-data-fetch"}
PAUSE = 1.5  # seconds between requests
AMFI_API = "https://www.amfiindia.com/api/statewise-data?MF_ID=0&date=01-{mon}-{year}"
AMFI_FIRST = (2017, 1)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]

# name in raw/ -> (url, snapshot_form)
OTHER_FILES = {
    "loksabha_AU1026_2024-12-02.pdf": (
        "https://sansad.in/getFile/loksabhaquestions/annex/183/AU1026_ConbyL.pdf?source=pqals",
        "original PDF, Lok Sabha unstarred question 1026 answered 2 December 2024 (Ministry of Finance); "
        "Annexure A: unique demat account holders with depositories by state, 2020 to October 2024",
    ),
}


def amfi_months():
    today = datetime.date.today()
    year, month = AMFI_FIRST
    while (year, month) <= (today.year, today.month):
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def fetch(url):
    reply = requests.get(url, headers=HEADERS, timeout=90)
    reply.raise_for_status()
    time.sleep(PAUSE)
    return reply.content


def main():
    raw = FOLDER / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    listing = FOLDER / "sources_rows.csv"
    known = pd.read_csv(listing).set_index("source_file").retrieved.to_dict() if listing.exists() else {}
    today = datetime.date.today().isoformat()
    wanted = {}
    for year, month in amfi_months():
        name = f"amfi_statewise_{year}-{month:02d}.json"
        url = AMFI_API.format(mon=MONTHS[month - 1], year=year)
        form = ("JSON reply of the AMFI site's own endpoint behind the page 'Classified Average AUM', "
                "type 'State wise', all mutual funds; one row per state plus 'Grand Total'")
        path = raw / name
        if not path.exists():
            content = fetch(url)
            rows = json.loads(content).get("data") or []
            if not rows:  # month not uploaded
                continue
            stamps = {r["MnthYr"][:10] for r in rows if "MnthYr" in r}  # the 'Grand Total' row has none
            assert len(rows) > 30 and stamps == {f"{year}-{month:02d}-01"}, name
            path.write_bytes(content)
            known[f"retail_investing/raw/{name}"] = today
        wanted[name] = (url, form)
    for name, (url, form) in OTHER_FILES.items():
        path = raw / name
        if not path.exists():
            content = fetch(url)
            assert content[:4] in (b"%PDF", b"PK\x03\x04") or content[:1] in (b"{", b"["), name
            path.write_bytes(content)
            known[f"retail_investing/raw/{name}"] = today
        wanted[name] = (url, form)
    rows = []
    for name, (url, form) in wanted.items():
        data, key = (raw / name).read_bytes(), f"retail_investing/raw/{name}"
        rows.append({"source_file": key, "retrieved": known.get(key, today), "source_url": url,
                     "snapshot_form": form, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    assert {p.name for p in raw.iterdir()} == set(wanted), "raw/ holds a file this script does not list"
    pd.DataFrame(rows).to_csv(listing, index=False)
    print(f"{len(rows)} files listed in {listing}")


if __name__ == "__main__":
    main()
