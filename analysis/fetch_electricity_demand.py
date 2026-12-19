"""Download the electricity demand sources into data/electricity_demand/raw and list them.

Three sources: the compiled Grid-India daily state table kept by Robbie Andrew, the India Data
Portal table of the Central Electricity Authority (CEA) monthly power supply position, and a
sample of the original CEA monthly PDFs used to check that table. Needs the network.
"""

import hashlib
import re
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

FOLDER = Path(__file__).resolve().parents[1] / "data" / "electricity_demand"
AGENT = {"User-Agent": "Mozilla/5.0"}
ANDREW = "https://robbieandrew.github.io/india/data/"
PORTAL = "https://ckandev.indiadataportal.com/"
RESOURCE = "dataset/6b0ff86f-1a92-40a6-93fa-086be0334c8e/resource/c8defaeb-6bba-4c6e-b330-4c7b5bb0a568/download/"
FILES = {
    "grid_india_daily/POSOCO_data.csv": (ANDREW + "POSOCO_data.csv", "compiled CSV (mirror of Grid-India daily reports)"),
    "grid_india_daily/POSOCO_metadata.json": (ANDREW + "POSOCO_metadata.json", "original JSON (column metadata of the mirror)"),
    "cea_monthly/power-supply-position-energy-and-peak.csv": (
        PORTAL + RESOURCE + "power-supply-position-energy-and-peak.csv",
        "compiled CSV (mirror of CEA monthly reports)",
    ),
    "cea_monthly/package_show_power.json": (
        PORTAL + "api/3/action/package_show?id=power",
        "original JSON (catalog notes of the mirror)",
    ),
}
# CEA lists one PDF per month on each page; the months below are the checking sample.
LISTING = "https://cea.nic.in/reports/dashboardView?headingId=107&subHeadingId=1003&subSubHeadingId={}&lang=en"
PAGES = {"energy": 10010, "peak": 10011}
SAMPLE = ["2017-01", "2018-07", "2019-12", "2021-05", "2022-06", "2023-05", "2024-02", "2025-04", "2026-06", "2026-10"]
EXTRA = {"energy": ["2026-04"], "peak": []}  # April 2026 energy checks the derived May 2026 figures


def get(url):
    response = requests.get(url, headers=AGENT, timeout=120)
    response.raise_for_status()
    time.sleep(0.7)
    return response.content


def main():
    files = dict(FILES)
    for kind, page in PAGES.items():
        rows = BeautifulSoup(get(LISTING.format(page)), "lxml").select("tr.report-item")
        links = {r["data-date"]: r.find("a", href=re.compile("download-pdf")) for r in rows}
        for month in SAMPLE + EXTRA[kind]:
            url = "https://cea.nic.in" + links[month]["href"].split(";")[0]
            files[f"cea_pdf/{kind}_{month}.pdf"] = (url, "original PDF")
    listing = []
    for name, (url, form) in files.items():
        path = FOLDER / "raw" / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(get(url))
        body = path.read_bytes()
        assert not name.endswith(".pdf") or body.startswith(b"%PDF"), name
        listing.append({
            "source_file": f"electricity_demand/raw/{name}",
            "retrieved": date.today().isoformat(),
            "source_url": url,
            "snapshot_form": form,
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        })
    pd.DataFrame(listing).to_csv(FOLDER / "sources_rows.csv", index=False)
    print(len(listing), "files,", sum(r["bytes"] for r in listing), "bytes")


if __name__ == "__main__":
    main()
