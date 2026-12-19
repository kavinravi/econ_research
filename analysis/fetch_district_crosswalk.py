"""Download the polygon files and reference pages behind the all-India district crosswalk.

Network step for `prepare_district_crosswalk.py`. Writes originals to `data/boundaries/raw/`
and the manifest `data/boundaries/sources_rows.csv`. Existing files are kept, not re-downloaded.
"""

import hashlib
import sys
import time
from datetime import date
from urllib.parse import quote

import pandas as pd
import requests
from prepare_pulse import DATA

RAW = DATA / "boundaries" / "raw"
AGENT = {"User-Agent": "Mozilla/5.0"}
GB = "https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/IND"
DATAMEET = "https://raw.githubusercontent.com/datameet/maps/b3fbbde595310b397a55d718e0958ce249a4fa1f/Districts/Census_2011"
WIKI = "https://en.wikipedia.org/w/index.php?action=raw&title="
# Wikipedia pages used as documentary evidence of when a district was formed and from what.
PAGES = [
    "List of districts in India",
    "List of districts of Andhra Pradesh",
    "List of districts of Arunachal Pradesh",
    "List of districts of Assam",
    "List of districts of Chhattisgarh",
    "List of districts of Delhi",
    "List of districts of Goa",
    "List of districts of Gujarat",
    "List of districts of Haryana",
    "List of districts of Karnataka",
    "List of districts of Madhya Pradesh",
    "List of districts of Maharashtra",
    "List of districts of Manipur",
    "List of districts of Meghalaya",
    "List of districts of Mizoram",
    "List of districts of Nagaland",
    "List of districts of Punjab, India",
    "List of districts of Rajasthan",
    "List of districts of Sikkim",
    "List of districts of Tamil Nadu",
    "List of districts of Telangana",
    "List of districts of Tripura",
    "List of districts of Uttar Pradesh",
    "List of districts of West Bengal",
]

# Pages of districts created after the polygons were drawn, fetched in batches through the MediaWiki API.
API = "https://en.wikipedia.org/w/api.php?action=query&prop=revisions&rvprop=content%7Ctimestamp&rvslots=main&redirects=1&format=json&formatversion=2&titles="
BATCHES = [['Alluri Sitharama Raju district', 'Anakapalli district', 'Annamayya district', 'Bapatla district', 'Dr. B. R. Ambedkar Konaseema district', 'Eluru district', 'Kakinada district', 'Markapuram district', 'Nandyal district', 'NTR district', 'Palnadu district', 'Parvathipuram Manyam district', 'Polavaram district', 'Sri Sathya Sai district', 'Tirupati district', 'Bichom district', 'Itanagar Capital Complex district', 'Keyi Panyor district', 'Bajali district', 'Tamulpur district', 'Khairagarh-Chhuikhadan-Gandai district', 'Manendragarh-Chirmiri-Bharatpur district', 'Mohla-Manpur-Ambagarh Chowki district', 'Sakti district', 'Sarangarh-Bilaigarh district', 'Central North Delhi district', 'Old Delhi district', 'Outer North Delhi district', 'Shahdara district', 'Kushavati district'],
           ['Vav-Tharad district', 'Charkhi Dadri district', 'Hansi district', 'Vijayanagara district', 'Maihar district', 'Mauganj district', 'Pandhurna district', 'Eastern West Khasi Hills district', 'Chümoukedima district', 'Meluri district', 'Niuland district', 'Noklak district', 'Shamator district', 'Tseminyü district', 'Malerkotla district', 'Balotra district', 'Beawar district', 'Didwana-Kuchaman district', 'Deeg district', 'Khairthal-Tijara district', 'Kotputli-Behror district', 'Phalodi district', 'Salumbar district', 'Pakyong district', 'Soreng district', 'Mirpur district', 'Muzaffarabad district'],
           ['Nagaur district', 'Papum Pare district', 'Ajmer district', 'Pali district', 'Itanagar Capital Region', 'Beawar', 'Didwana'],
           ['Jiribam district']]

FILES = {
    "geoBoundaries-IND-ADM2_simplified.geojson": (f"{GB}/ADM2/geoBoundaries-IND-ADM2_simplified.geojson", "original GeoJSON, publisher's simplified geometry"),
    "geoBoundaries-IND-ADM1_simplified.geojson": (f"{GB}/ADM1/geoBoundaries-IND-ADM1_simplified.geojson", "original GeoJSON, publisher's simplified geometry"),
    **{f"census2011_districts_datameet.{ext}": (f"{DATAMEET}/2011_Dist.{ext}", "original shapefile part, pinned commit") for ext in ["shp", "shx", "dbf", "prj"]},
    **{"wikipedia/" + p.replace(" ", "_").replace(",", "") + ".wiki": (WIKI + quote(p.replace(" ", "_")), "page wikitext") for p in PAGES},
    **{f"wikipedia/new_district_pages_{n}.json": (API + quote("|".join(batch)), "MediaWiki API response with page wikitext") for n, batch in enumerate(BATCHES, 1)},
}


def main():
    rows = []
    for name, (url, form) in FILES.items():
        path = RAW / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            reply = requests.get(url, headers=AGENT, timeout=180)
            if reply.status_code != 200 or not reply.content:
                print("FAILED", reply.status_code, name, file=sys.stderr)
                continue
            path.write_bytes(reply.content)
            time.sleep(0.5)
        data = path.read_bytes()
        rows.append(("boundaries/raw/" + name, date.today().isoformat(), url, form, len(data), hashlib.sha256(data).hexdigest()))
    manifest = DATA / "boundaries" / "sources_rows.csv"
    new = pd.DataFrame(rows, columns=["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"])
    if manifest.exists():  # keep the first retrieval date of files already listed
        old = pd.read_csv(manifest)
        new = new.merge(old[["source_file", "sha256", "retrieved"]], on=["source_file", "sha256"], how="left", suffixes=("", "_old"))
        new["retrieved"] = new.retrieved_old.fillna(new.retrieved)
        new = new.drop(columns="retrieved_old")
    new.to_csv(manifest, index=False)
    print(len(new), "files,", new.bytes.sum(), "bytes")


if __name__ == "__main__":
    main()
