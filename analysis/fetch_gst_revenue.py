"""Download the GSTN statistics workbooks and list them in data/gst_revenue/sources_rows.csv.

The statistics page https://www.gst.gov.in/download/gststatistics sits behind a browser check,
but the files it links to are served directly from tutorial.gst.gov.in. Files already in raw/
are not downloaded again and keep the retrieval date recorded for them.
"""

import datetime
import hashlib
from pathlib import Path

import pandas as pd
import requests

FOLDER = Path(__file__).resolve().parents[1] / "data" / "gst_revenue"
STATISTICS = "https://tutorial.gst.gov.in/offlineutilities/gst_statistics/"
NEWS = "https://tutorial.gst.gov.in/downloads/news/"
YEARS = range(2017, 2027)  # financial years starting 1 April 2017 to 2026


def files():
    urls = {}
    for y in YEARS:
        urls[f"statewise_GST_collection_{y}-{(y + 1) % 100}.xlsx"] = STATISTICS
        urls[f"Settlement-of-IGST-to-State-{y}-{y + 1}.xlsx"] = STATISTICS
        if y >= 2018:  # e-way bill statistics start in July 2018
            urls[f"ewb-data-{y}-{(y + 1) % 100}.xlsx"] = STATISTICS
    urls["Gross_Net_Tax_collection.xlsx"] = STATISTICS  # national monthly sheets, kept for reference
    urls["REGISTRATION.xlsx"] = STATISTICS  # active taxpayers by state, kept for reference
    urls["final_gst_revenue_report_for_publishing_monthly_sep_2026.pdf"] = NEWS  # printed check of settlement
    return {name: base + name for name, base in urls.items()}


def main():
    raw = FOLDER / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    listing = FOLDER / "sources_rows.csv"
    known = pd.read_csv(listing).set_index("source_file").retrieved.to_dict() if listing.exists() else {}
    rows = []
    for name, url in files().items():
        path, key = raw / name, f"gst_revenue/raw/{name}"
        if not path.exists():
            reply = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=90)
            reply.raise_for_status()
            assert reply.content[:4] in (b"PK\x03\x04", b"%PDF"), name
            path.write_bytes(reply.content)
            known[key] = datetime.date.today().isoformat()
        data = path.read_bytes()
        rows.append({
            "source_file": key, "retrieved": known[key], "source_url": url,
            "snapshot_form": "original PDF" if name.endswith(".pdf") else "original XLSX",
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        })
    assert {p.name for p in raw.iterdir()} == set(files()), "raw/ holds a file this script does not list"
    pd.DataFrame(rows).to_csv(listing, index=False)


if __name__ == "__main__":
    main()
