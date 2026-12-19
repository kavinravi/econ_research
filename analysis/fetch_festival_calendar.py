"""Download the Government of India holiday circulars for 2017-2026 from Wayback Machine captures.

Network step for `prepare_festival_calendar.py`. Each year the Department of Personnel and
Training issues "Holidays to be observed in Central Government Offices during the year ...".
The department's own file stores (dopt.gov.in/sites/default/files, documents.doptcirculars.nic.in)
no longer serve these paths from this network, so every file is the archived original (`id_`
captures return the bytes as first served). Writes `data/festival_calendar/raw/` and the
manifest `sources_rows.csv`. Files already present are kept.
"""

import hashlib
import sys
import time
from datetime import date

import pandas as pd
import requests
from prepare_pulse import DATA

FOLDER = DATA / "festival_calendar"
AGENT = {"User-Agent": "Mozilla/5.0"}
CIRCULARS = "documents.doptcirculars.nic.in/D2/D02est"
SITE = "dopt.gov.in/sites/default/files"
COLUMNS = ["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"]

# saved name: (Wayback timestamp, original address). The earliest captures of the 2021 and 2025
# circulars were cut off at 1 MiB by the crawler, so later complete captures are named here.
FILES = {
    "dopt_holidays_2017.pdf": ("20210924060339", f"https://{CIRCULARS}/12_8_2016-JCA-2-24062016A.pdf"),
    "dopt_holidays_2018.pdf": ("20240619151057", f"https://{CIRCULARS}/12_3_2017-JCA-2-14062017.pdf"),
    "dopt_holidays_2019.pdf": ("20180827190646", f"http://{CIRCULARS}/holiday%20list%202019%202m8fCo.pdf"),
    "dopt_holidays_2020.pdf": ("20190819163128", f"https://{SITE}/Holiday%20list%202020.pdf"),
    "dopt_holidays_2021.pdf": ("20221220145328", f"https://{CIRCULARS}/HolidaylistKKLde.pdf"),
    "dopt_holidays_2022.pdf": ("20210924071153", f"https://{CIRCULARS}/holiday%20list%2020220rsMX.pdf"),
    "dopt_holidays_2023.pdf": ("20220717230825", f"https://{CIRCULARS}/Naresh_NIC_1_20220616164953373JH62n.pdf"),
    "dopt_holidays_2024.pdf": ("20231129084328", f"https://{SITE}/Holiday%20to%20be%20observed%20in%20Central%20government%20offices%20during%20the%20year%202024.PDF"),
    "dopt_holidays_2025.pdf": ("20240901015019", f"https://{SITE}/List%20of%20holidays%202025.pdf"),
    "dopt_holidays_2026.pdf": ("20250909093922", f"https://{CIRCULARS}/Holidays%20to%20be%20observed%20in%20Central%20Government%20Offices%20during%20the%20year%2020265vgBs.pdf"),
}


def main():
    manifest = FOLDER / "sources_rows.csv"
    known = pd.read_csv(manifest).set_index("source_file") if manifest.exists() else pd.DataFrame()
    rows = []
    for name, (stamp, url) in FILES.items():
        path = FOLDER / "raw" / name
        key = "festival_calendar/raw/" + name
        if path.exists() and key in known.index:
            rows.append((key, *known.loc[key, COLUMNS[1:]]))
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(5):
            try:
                reply = requests.get(f"https://web.archive.org/web/{stamp}id_/{url}", headers=AGENT, timeout=180)
                if reply.status_code == 200 and reply.content[:5] == b"%PDF-" and b"%%EOF" in reply.content[-2048:]:
                    break
            except requests.RequestException:
                pass
            time.sleep(10 * (attempt + 1))
        else:
            print("FAILED", name, file=sys.stderr)
            continue
        path.write_bytes(reply.content)
        rows.append((key, date.today().isoformat(), reply.url, "Wayback Machine capture of the original PDF",
                     len(reply.content), hashlib.sha256(reply.content).hexdigest()))
        pd.DataFrame(rows, columns=COLUMNS).to_csv(manifest, index=False)
        time.sleep(3)
    out = pd.DataFrame(rows, columns=COLUMNS)
    out.to_csv(manifest, index=False)
    print(len(out), "of", len(FILES), "files,", out.bytes.sum(), "bytes")


if __name__ == "__main__":
    main()
