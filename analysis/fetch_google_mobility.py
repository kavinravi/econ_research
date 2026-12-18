"""Fetch Google's COVID-19 Community Mobility Reports and keep the three India files.

The global archive (about 98 MB, one CSV per country and year) is downloaded to a temporary
folder. The 2020, 2021 and 2022 India members are copied byte for byte, with their original
names and timestamps, into one zip under `raw/`. Google stopped updating the reports on
15 October 2022, so the archive is final.
"""

import hashlib
import tempfile
import zipfile
from pathlib import Path

import pandas as pd
import requests

URL = "https://www.gstatic.com/covid19/mobility/Region_Mobility_Report_CSVs.zip"
FOLDER = Path(__file__).resolve().parents[1] / "data" / "google_mobility"
RAW = FOLDER / "raw" / "IN_Region_Mobility_Report_2020_2022.zip"
MEMBERS = [f"{year}_IN_Region_Mobility_Report.csv" for year in (2020, 2021, 2022)]
RETRIEVED = "2026-12-16"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    RAW.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        world = Path(tmp) / "world.zip"
        with requests.get(URL, headers={"User-Agent": "Mozilla/5.0"}, stream=True, timeout=600) as reply:
            reply.raise_for_status()
            with open(world, "wb") as out:
                for chunk in reply.iter_content(1 << 20):
                    out.write(chunk)
        world_hash, world_bytes = sha256(world), world.stat().st_size
        with zipfile.ZipFile(world) as source, zipfile.ZipFile(RAW, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as india:
            for name in MEMBERS:
                info = zipfile.ZipInfo(name, date_time=source.getinfo(name).date_time)
                info.compress_type = zipfile.ZIP_DEFLATED
                india.writestr(info, source.read(name))
    form = (
        f"India members ({', '.join(MEMBERS)}) copied unchanged from the global zip "
        f"({world_bytes} bytes, sha256 {world_hash}) and re-zipped"
    )
    row = {
        "source_file": str(RAW.relative_to(FOLDER.parent)),
        "retrieved": RETRIEVED,
        "source_url": URL,
        "snapshot_form": form,
        "bytes": RAW.stat().st_size,
        "sha256": sha256(RAW),
    }
    pd.DataFrame([row]).to_csv(FOLDER / "sources_rows.csv", index=False)
    print(row)


if __name__ == "__main__":
    main()
