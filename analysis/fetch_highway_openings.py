"""Download the Wikipedia articles used as the starting inventory for data/highway_openings/.

The opening dates in data/highway_openings/openings.csv were compiled by hand; each row carries
the address the date was taken from (mostly press and government releases, which are not copied
here). This script only keeps a dated copy of the Wikipedia list "Expressways of India" and of the
article on each road, which is where the search for roads started.

  python3 analysis/fetch_highway_openings.py

Public pages only, one request every 6 seconds, a generic User-Agent, nothing fetched twice (a page
already in raw/ is kept). Wikipedia's robots.txt allows /wiki/ pages to unnamed clients and
disallows /w/ and /api/, so only /wiki/ addresses are requested, and each address is checked
against the saved robots.txt before it is asked for. The client is called "research-data-reader"
and not "research-data-fetch" because the robots.txt bars an offline-copying program named
"Fetch", and Python's robots parser applies that rule to any client whose name contains the word.
Text is CC BY-SA 4.0.
"""
import csv
import datetime as dt
import hashlib
import os
import sys
import time
import urllib.parse
import urllib.robotparser

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "highway_openings")
RAW = os.path.join(OUT, "raw", "wikipedia")
UA = "research-data-reader/1.0"
BASE = "https://en.wikipedia.org/wiki/"
PAUSE = 6.0

PAGES = [
    # the inventory lists
    "Expressways_of_India",
    "List_of_expressways_in_Maharashtra",
    "List_of_expressways_in_West_Bengal",
    "Expressways_in_Uttar_Pradesh",
    "Bharatmala",
    # roads named in the brief
    "Purvanchal_Expressway",
    "Bundelkhand_Expressway",
    "Gorakhpur_Link_Expressway",
    "Ganga_Expressway",
    "Delhi–Meerut_Expressway",
    "Delhi–Mumbai_Expressway",
    "Dwarka_Expressway",
    "Mumbai–Nagpur_Expressway",
    "Bangalore–Mysore_Expressway",
    "Bengaluru–Chennai_Expressway",
    "Amritsar–Jamnagar_Expressway",
    "Delhi–Dehradun_Expressway",
    "Delhi–Amritsar–Katra_Expressway",
    "Raipur-Visakhapatnam_Expressway",
    "Ahmedabad–Dholera_Expressway",
    "Awadh_Expressway",
    "Mumbai_Trans_Harbour_Link",
    "Coastal_Road_(Mumbai)",
    # other roads on the list page that opened, wholly or partly, in 2019-2026
    "Trans-Haryana_Expressway",
    "Urban_Extension_Road-II",
    "Sohna_Elevated_Corridor",
    "Satellite_Town_Ring_Road",
    "Lucknow_Outer_Ring_Road_(NH_230)",
    "Ring_Road,_Jaipur",
    "Western_Peripheral_Expressway",
    "Raipur–Bilaspur_Expressway",
    "Raipur–Naya_Raipur_Expressway",
    "Amas–Darbhanga_Expressway",
    "Raipur-Ranchi-Dhanbad_Expressway",
    "Hyderabad–Indore_Expressway",
    "Kalyani_Expressway",
    "Kona_Expressway",
    "Durg–Raipur–Arang_Expressway",
    "Ambala-Shamli_Expressway",
    "Bengaluru–Vijayawada_Expressway",
    "Nagpur-Vijayawada_Expressway",
    "Ludhiana–Bathinda–Ajmer_Expressway",
    "Varanasi–Kolkata_Expressway",
    "Raipur–Hyderabad_Expressway",
    "Nashik–Chennai_Expressway",
    "Faridabad–Noida–Ghaziabad_Expressway",
    "Outer_Ring_Road,_Chennai",
    "National_Highway_19_(India)",
    "National_Highway_348_(India)",
    "National_Highway_352A_(India)",
    "National_Highway_716B_(India)",
    "National_Highway_275_(India)",
    "National_Highway_152D_(India)",
    "National_Highway_148N_(India)",
    "National_Highway_148NA_(India)",
    "National_Highway_754K_(India)",
    # bridges and tunnels
    "Atal_Tunnel",
    "Banihal_Qazigund_Road_Tunnel",
    "Z-Morh_Tunnel",
    "Sela_Tunnel",
    "Sudarshan_Setu",
    "Zuari_Bridge",
    "Atal_Setu,_Goa",
    "Munger_Ganga_Bridge",
    "Kacchi_Dargah–Bidupur_Bridge",
    "Loknayak_Ganga_Path",
    "Kuthiran_Tunnel",
]


def main():
    os.makedirs(RAW, exist_ok=True)
    s = requests.Session()
    s.headers["User-Agent"] = UA
    robots_path = os.path.join(RAW, "robots.txt")
    if not os.path.exists(robots_path):
        r = s.get("https://en.wikipedia.org/robots.txt", timeout=60)
        r.raise_for_status()
        with open(robots_path, "wb") as f:
            f.write(r.content)
        time.sleep(PAUSE)
    rp = urllib.robotparser.RobotFileParser()
    with open(robots_path, encoding="utf-8") as f:
        rp.parse(f.read().splitlines())

    today = dt.date.today().isoformat()
    log_path = os.path.join(OUT, "sources_rows.csv")
    log = {}
    if os.path.exists(log_path):
        with open(log_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                log[row["source_file"]] = row

    missing = []
    for title in PAGES:
        url = BASE + urllib.parse.quote(title, safe="_(),-")
        name = title.replace("/", "_") + ".html"
        path = os.path.join(RAW, name)
        rel = "highway_openings/raw/wikipedia/" + name
        if not os.path.exists(path):
            if not rp.can_fetch(UA, url):
                print("robots.txt disallows", url, file=sys.stderr)
                missing.append(title)
                continue
            r = s.get(url, timeout=60)
            time.sleep(PAUSE)
            if r.status_code == 404:
                print("no such article:", title)
                missing.append(title)
                continue
            if r.status_code != 200:
                print("refused (HTTP %d), stopping: %s" % (r.status_code, url), file=sys.stderr)
                break
            with open(path, "wb") as f:
                f.write(r.content)
            print("saved", name, len(r.content))
            log.pop(rel, None)
        if rel not in log:
            with open(path, "rb") as f:
                data = f.read()
            log[rel] = {"source_file": rel, "retrieved": today, "source_url": url,
                        "snapshot_form": "html page as served", "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest()}

    with open(log_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["source_file", "retrieved", "source_url", "snapshot_form",
                                          "bytes", "sha256"], lineterminator="\n")
        w.writeheader()
        for rel in sorted(log):
            w.writerow(log[rel])
    print(len(log), "files logged;", len(missing), "titles not found:", ", ".join(missing))


if __name__ == "__main__":
    main()
