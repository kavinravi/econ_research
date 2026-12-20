"""Download every place to stay that OpenStreetMap maps in India (hotels, guest houses, hostels, resorts and similar).

One Overpass API request; the reply is saved untouched in `data/osm_lodging/raw/`. OpenStreetMap data are
(c) OpenStreetMap contributors, Open Database Licence 1.0. Mapping is volunteer work and is more complete
in cities and tourist areas, so read the counts as a rough measure of how much a district lives off visitors.
"""

import datetime
import hashlib
import time
import urllib.error
import urllib.parse
import urllib.request

from prepare_pulse import DATA

FOLDER = DATA / "osm_lodging"
URL = "https://overpass-api.de/api/interpreter"
KINDS = "hotel|guest_house|hostel|motel|resort|chalet|apartment"
BOX = "6.0,68.0,37.5,97.5"          # south, west, north, east: India with a margin; places outside India drop out in the district join
QUERY = f"""[out:json][timeout:900];
nwr["tourism"~"^({KINDS})$"]({BOX});
out tags center qt;"""


def main():
    raw = FOLDER / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(URL, data=urllib.parse.urlencode({"data": QUERY}).encode(), headers={"User-Agent": "research-data-fetch/1.0"})
    for attempt in range(4):          # the public server answers 502 or 504 when busy
        try:
            with urllib.request.urlopen(request, timeout=1200) as reply:
                body = reply.read()
            break
        except urllib.error.HTTPError as error:
            if error.code not in (429, 502, 503, 504) or attempt == 3:
                raise
            time.sleep(60 * (attempt + 1))
    path = raw / "india_lodging_overpass.json"
    path.write_bytes(body)
    row = f"osm_lodging/raw/{path.name},{datetime.date.today()},{URL},\"Overpass API reply (JSON) to the query in analysis/fetch_osm_lodging.py\",{len(body)},{hashlib.sha256(body).hexdigest()}\n"
    (FOLDER / "sources_rows.csv").write_text("source_file,retrieved,source_url,snapshot_form,bytes,sha256\n" + row)
    print(path, len(body))


if __name__ == "__main__":
    main()
