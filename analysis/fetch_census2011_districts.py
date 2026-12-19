"""Download Census 2011 district tables from Wayback Machine captures of censusindia.gov.in.

Network step for `prepare_census2011_districts.py`. Writes originals to
`data/census2011_districts/raw/` and the manifest `sources_rows.csv`. Files already present
are kept. The census site itself did not answer from this network, so every file is the
archived original (`id_` captures return the bytes as first served).
"""

import hashlib
import sys
import time
from datetime import date

import pandas as pd
import requests
from prepare_pulse import DATA

FOLDER = DATA / "census2011_districts"
AGENT = {"User-Agent": "Mozilla/5.0"}
SITE = "http://www.censusindia.gov.in"
STATES = [f"{code:02d}" for code in range(36)]  # 00 is India, 01-35 the 2011 states and UTs

FILES = {
    "DDW_PCA0000_2011_Indiastatedist.xlsx": ("2018", f"{SITE}/pca/DDW_PCA0000_2011_Indiastatedist.xlsx"),
    "A-1_NO_OF_VILLAGES_TOWNS_HOUSEHOLDS_POPULATION_AND_AREA.xlsx": ("2025", "https://censusindia.gov.in/nada/index.php/catalog/42526/download/46152/A-1_NO_OF_VILLAGES_TOWNS_HOUSEHOLDS_POPULATION_AND_AREA.xlsx"),
}
for table in ["HH4012", "HH2507"]:  # HH-12 banking and assets, HH-7 main source of lighting
    for code in STATES:
        FILES[f"DDW-{table}-{code}00.xls"] = ("2015", f"{SITE}/2011census/Hlo-series/Hl-data/DDW-{table}-{code}00.xls")


def main():
    files = FILES
    manifest = FOLDER / "sources_rows.csv"
    known = pd.read_csv(manifest).set_index("source_file") if manifest.exists() else pd.DataFrame()
    rows = []
    for name, (stamp, url) in files.items():
        path = FOLDER / "raw" / name
        key = "census2011_districts/raw/" + name
        if path.exists() and key in known.index:
            rows.append((key, *known.loc[key, ["retrieved", "source_url", "snapshot_form", "bytes", "sha256"]]))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(4):
            try:
                reply = requests.get(f"https://web.archive.org/web/{stamp}id_/{url}", headers=AGENT, timeout=120)
                if reply.status_code == 200 and len(reply.content) > 2000:
                    break
            except requests.RequestException:
                pass
            time.sleep(5 * (attempt + 1))
        else:
            print("FAILED", name, file=sys.stderr)
            continue
        path.write_bytes(reply.content)
        rows.append((key, date.today().isoformat(), reply.url, "Wayback Machine capture of the original file", len(reply.content), hashlib.sha256(reply.content).hexdigest()))
        time.sleep(1)
    out = pd.DataFrame(rows, columns=["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"])
    out.to_csv(manifest, index=False)
    print(len(out), "of", len(files), "files,", out.bytes.sum(), "bytes")


if __name__ == "__main__":
    main()
