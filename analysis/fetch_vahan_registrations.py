"""Download the pinned VAHAN dashboard extract and write the source manifest.

The Ministry of Road Transport and Highways replaced the VAHAN dashboard
(vahan.parivahan.gov.in/vahan4dashboard) with the Parivahan Analytics portal in August 2026.
The new portal's report form sits behind a CAPTCHA and its chart feeds refuse state-level
requests, so nothing is scripted against it here. The files come from the public mirror
Vonter/india-vehicle-stats (Open Database License 1.0) at the commit its README names as the
last snapshot taken from the old dashboard. Files already present are not fetched again.
"""

import hashlib
import time
from pathlib import Path

import pandas as pd
import requests

RAW = Path(__file__).resolve().parents[1] / "data" / "vahan_registrations" / "raw"
COMMIT = "50c06a91a92efe9a86249dbe1db425d8b45bccb8"
BASE = f"https://raw.githubusercontent.com/Vonter/india-vehicle-stats/{COMMIT}/"
AGENT = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
RETRIEVED = "2026-12-18"
FILES = {
    "vehicle-statistics.parquet": ("data/vehicle-statistics.parquet", "original Parquet from mirror, pinned commit"),
    "mirror_README.md": ("README.md", "mirror documentation, pinned commit"),
    "mirror_DATA.md": ("DATA.md", "mirror data dictionary, pinned commit"),
    "mirror_LICENSE": ("LICENSE", "mirror license, pinned commit"),
}


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, (path, form) in FILES.items():
        target = RAW / name
        if not target.exists():
            reply = requests.get(BASE + path, headers=AGENT, timeout=300)
            reply.raise_for_status()
            target.write_bytes(reply.content)
            time.sleep(2)
        body = target.read_bytes()
        rows.append({"source_file": f"vahan_registrations/raw/{name}", "retrieved": RETRIEVED,
                     "source_url": BASE + path, "snapshot_form": form, "bytes": len(body),
                     "sha256": hashlib.sha256(body).hexdigest()})
    pd.DataFrame(rows).to_csv(RAW.parent / "sources_rows.csv", index=False)
    print(pd.DataFrame(rows)[["source_file", "bytes"]].to_string(index=False))


if __name__ == "__main__":
    main()
