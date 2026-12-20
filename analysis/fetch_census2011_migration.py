"""Download Census 2011 migration and age tables from Wayback Machine captures of censusindia.gov.in.

Network step for `prepare_census2011_migration.py`. Writes originals to
`data/census2011_migration/raw/` and the manifest `sources_rows.csv`. Files already present are
kept. The census site itself refuses connections from this network, so every file is the archived
original (`id_` captures return the bytes as first served).

  D-2  migrants by place of last residence, sex and duration of residence (district rows, every origin state)
  D-3  migrants by place of last residence, duration of residence and reason for migration (district rows)
  C-14 population in five-year age groups by residence and sex (district rows)
Each table is one workbook for India (code 00) and one per 2011 state or UT (01-35).

The archive holds no capture of the D-3 workbooks for India, Rajasthan, Uttar Pradesh, Bihar,
Madhya Pradesh and Maharashtra (codes 00, 08, 09, 10, 23, 27), nor of any D-5 workbook. Those are
tried once and reported as missing.

Also the migration chapter of the Economic Survey 2016-17 (indiabudget.gov.in, fetched directly),
whose Appendix I lists the districts with extreme cohort-based net migration scores.
"""

import hashlib
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

FOLDER = Path(__file__).resolve().parents[1] / "data" / "census2011_migration"
AGENT = {"User-Agent": "Mozilla/5.0"}
SITE = "http://censusindia.gov.in/2011census"
STATES = [f"{code:02d}" for code in range(36)]  # 00 is India, 01-35 the 2011 states and UTs
COLUMNS = ["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"]
MAGIC = {"xlsx": b"PK\x03\x04", "xls": b"\xd0\xcf\x11\xe0", "pdf": b"%PDF"}

FILES = {}
for code in STATES:
    FILES[f"DS-{code}00-D02-MDDS.XLSX"] = ("2020", f"{SITE}/d-series/D-2/DS-{code}00-D02-MDDS.XLSX")
    FILES[f"DS-{code}00-D03-MDDS.XLSX"] = ("2020", f"{SITE}/d-series/D-3/DS-{code}00-D03-MDDS.XLSX")
    FILES[f"DDW-{code}00C-14.xls"] = ("2019", f"{SITE}/C-series/c-14/DDW-{code}00C-14.xls")
FILES["economic_survey_2016-17_echap12.pdf"] = (None, "https://www.indiabudget.gov.in/budget2017-2018/es2016-17/echap12.pdf")


def fetch(stamp, url, magic):
    """Bytes of the file and the address it came from; None when there is no copy. `stamp` None fetches the site itself."""
    address = f"https://web.archive.org/web/{stamp}id_/{url}" if stamp else url
    for attempt in range(5):
        try:
            reply = requests.get(address, headers=AGENT, timeout=300)
        except requests.RequestException:
            reply = None
        if reply is not None and reply.status_code == 200 and reply.content[:4] == magic:
            return reply.content, reply.url
        if reply is not None and reply.status_code in (401, 403, 404, 429):
            return None  # not held, or refused: do not ask again
        time.sleep(15 * (attempt + 1))  # the archive was briefly offline, or the transfer broke
    return None


def main():
    manifest = FOLDER / "sources_rows.csv"
    known = pd.read_csv(manifest).set_index("source_file") if manifest.exists() else pd.DataFrame()
    (FOLDER / "raw").mkdir(parents=True, exist_ok=True)
    rows, missing = [], []
    for name, (stamp, url) in FILES.items():
        path = FOLDER / "raw" / name
        key = "census2011_migration/raw/" + name
        if path.exists() and key in known.index:
            rows.append((key, *known.loc[key, COLUMNS[1:]]))
            continue
        got = fetch(stamp, url, MAGIC[name.rsplit(".", 1)[1].lower()])
        time.sleep(3)
        if got is None:
            missing.append(name)
            continue
        content, address = got
        path.write_bytes(content)
        form = "Wayback Machine capture of the original file" if stamp else "original PDF"
        rows.append((key, date.today().isoformat(), address, form, len(content), hashlib.sha256(content).hexdigest()))
        pd.DataFrame(rows, columns=COLUMNS).to_csv(manifest, index=False)
    out = pd.DataFrame(rows, columns=COLUMNS)
    out.to_csv(manifest, index=False)
    print(len(out), "of", len(FILES), "files,", out.bytes.sum(), "bytes")
    print("no capture:", " ".join(missing), file=sys.stderr)


if __name__ == "__main__":
    main()
