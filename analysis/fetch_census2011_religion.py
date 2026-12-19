"""Download Census 2011 table C-1, population by religious community, from Wayback Machine captures.

Network step for `prepare_census2011_religion.py`. Writes the 36 workbooks (00 is India with the
state rows, 01-35 one per state with its districts, sub-districts and towns) to
`data/census2011_religion/raw/` and the manifest `sources_rows.csv`. Files already present are
kept. The census site itself did not answer from this network, so every file is the archived
original (`id_` captures return the bytes as first served).
"""

import hashlib
import sys
import time
from datetime import date

import pandas as pd
import requests
from prepare_pulse import DATA

FOLDER = DATA / "census2011_religion"
AGENT = {"User-Agent": "Mozilla/5.0"}
SITE = "http://www.censusindia.gov.in/2011census/C-01"
STATES = [f"{code:02d}" for code in range(36)]  # 00 is India, 01-35 the 2011 states and UTs
FILES = {f"DDW{code}C-01 MDDS.XLS": f"{SITE}/DDW{code}C-01%20MDDS.XLS" for code in STATES}
COLUMNS = ["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"]


def main():
    manifest = FOLDER / "sources_rows.csv"
    known = pd.read_csv(manifest).set_index("source_file") if manifest.exists() else pd.DataFrame()
    rows = []
    for name, url in FILES.items():
        path = FOLDER / "raw" / name
        key = "census2011_religion/raw/" + name
        if path.exists() and key in known.index:
            rows.append((key, *known.loc[key, COLUMNS[1:]]))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(5):
            try:
                reply = requests.get(f"https://web.archive.org/web/2015id_/{url}", headers=AGENT, timeout=120)
                if reply.status_code == 200 and reply.content[:4] == b"\xd0\xcf\x11\xe0":  # OLE2 workbook
                    break
            except requests.RequestException:
                pass
            time.sleep(10 * (attempt + 1))
        else:
            print("FAILED", name, file=sys.stderr)
            continue
        path.write_bytes(reply.content)
        rows.append((key, date.today().isoformat(), reply.url, "Wayback Machine capture of the original file",
                     len(reply.content), hashlib.sha256(reply.content).hexdigest()))
        pd.DataFrame(rows, columns=COLUMNS).to_csv(manifest, index=False)
        time.sleep(2)
    out = pd.DataFrame(rows, columns=COLUMNS)
    out.to_csv(manifest, index=False)
    print(len(out), "of", len(FILES), "files,", out.bytes.sum(), "bytes")


if __name__ == "__main__":
    main()
