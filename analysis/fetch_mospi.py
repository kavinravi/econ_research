"""Download the MoSPI eSankhyiki open-API snapshots behind data/mospi_hces, mospi_cpi and mospi_plfs.

Run from analysis/: ../.venv/bin/python fetch_mospi.py [hces] [cpi] [plfs]   (no argument = all three)

Every raw file is JSON lines: one API response body per line, exactly as received (the larger CPI
files are gzipped). The API pages its answers, so a file holds every page of one query; each query
is checked against the record count the API reports. A run rewrites the folder's sources_rows.csv.
"""

import csv
import gzip
import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import requests

API = "https://api.mospi.gov.in/api"
DATA = Path(__file__).resolve().parents[1] / "data"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "Mozilla/5.0"
# 2012-base group totals: general, food and beverages, pan and tobacco, clothing and footwear,
# housing, fuel and light, miscellaneous, consumer food price index.
OVERALL = "0.99,1.99,2.99,3.99,4.99,5.99,6.99,7.99"


def fetch(url):
    for attempt in range(6):
        try:
            reply = SESSION.get(url, timeout=120)
            body = reply.text.strip()
            if reply.ok and "\n" not in body and json.loads(body).get("statusCode") is True:
                return body
        except (requests.RequestException, ValueError):
            pass
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(url)


def many(urls):
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(fetch, urls))


def pages(query, limit):
    """Every page of one query, in order, reconciled with the API's own record count."""
    url = f"{API}/{query}&limit={limit}&page="
    first = fetch(url + "1")
    meta = json.loads(first)["meta_data"]
    bodies = [first] + many([url + str(p) for p in range(2, meta["totalPages"] + 1)])
    records = [json.dumps(r, sort_keys=True) for b in bodies for r in json.loads(b)["data"]]
    assert len(records) == len(set(records)) == meta["totalRecords"], (query, len(records), meta)
    return bodies, url + "1.." + str(meta["totalPages"])


def save(folder, name, bodies, url, rows):
    path = DATA / folder / "raw" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    blob = ("\n".join(bodies) + "\n").encode()
    form = "API JSON, one response per line"
    if name.endswith(".gz"):
        blob, form = gzip.compress(blob, mtime=0), form + ", gzipped"
    path.write_bytes(blob)
    rows.append([f"{folder}/raw/{name}", date.today().isoformat(), url, form, len(blob), hashlib.sha256(blob).hexdigest()])
    print(name, len(bodies), "responses", len(blob), "bytes", flush=True)


def manifest(folder, rows):
    with open(DATA / folder / "sources_rows.csv", "w", newline="") as handle:
        out = csv.writer(handle)
        out.writerow(["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"])
        out.writerows(rows)


def hces():
    rows = []
    bodies, url = pages("hces/getHcesRecords?indicator_code=1&Format=JSON", 100)
    save("mospi_hces", "hces_mpce.jsonl", bodies, url, rows)
    manifest("mospi_hces", rows)


def cpi():
    rows = []
    for year in range(2017, 2026):
        query = f"cpi/getCPIIndex?base_year=2012&series=Current&year={year}&subgroup_code={OVERALL}&Format=JSON"
        bodies, url = pages(query, 200)
        save("mospi_cpi", f"cpi_base2012_{year}.jsonl.gz", bodies, url, rows)
    # 2024 base: no filter returns division totals alone, so ask state by state and month by month.
    # The API lists the 13 divisions for each sector before any finer level; 39 rows cover them.
    query = "cpi/getCPIData?base_year=2024&level=Group&series=Current&year={}&month_code={}&state_code={}&limit=39"
    for year in (2025, 2026):
        urls = [f"{API}/" + query.format(year, month, state) for month in range(1, 13) for state in range(1, 38)]
        bodies = [b for b in many(urls) if json.loads(b)["data"]]
        for body in bodies:
            top = [r for r in json.loads(body)["data"] if r["group"] is None]
            assert top and len(top) % 13 == 0 and len({r["division"] for r in top}) == 13, body[:300]
        url = f"{API}/" + query.format(year, "1..12", "1..37")
        save("mospi_cpi", f"cpi_base2024_{year}.jsonl.gz", bodies, url, rows)
    bodies, url = pages("cpi/getCPIData?base_year=2024&level=Group&series=Back", 100)
    save("mospi_cpi", "cpi_base2024_back_all_india.jsonl", bodies, url, rows)
    manifest("mospi_cpi", rows)


def plfs():
    rows = []
    for code, name in ((1, "lfpr"), (2, "wpr"), (3, "ur")):
        bodies, url = pages(f"plfs/getData?indicator_code={code}&frequency_code=2&age_code=1&Format=JSON", 100)
        save("mospi_plfs", f"plfs_quarterly_{name}.jsonl", bodies, url, rows)
    manifest("mospi_plfs", rows)


if __name__ == "__main__":
    for product in sys.argv[1:] or ["hces", "cpi", "plfs"]:
        {"hces": hces, "cpi": cpi, "plfs": plfs}[product]()
