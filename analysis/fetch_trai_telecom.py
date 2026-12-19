"""Download TRAI quarterly Performance Indicators reports and write the source manifest.

Reads the report listing on trai.gov.in, keeps the quarterly issues for quarters ending
December 2017 or later (plus the one erratum), and saves each PDF unchanged as
`data/trai_telecom/raw/qpir_<year>q<quarter>.pdf`. Files already present are not fetched again.
"""

import hashlib
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

RAW = Path(__file__).resolve().parents[1] / "data" / "trai_telecom" / "raw"
LISTING = "https://www.trai.gov.in/release-publication/reports/performance-indicators-reports"
AGENT = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
QUARTER_END = {"march": 1, "june": 2, "september": 3, "december": 4, "decemberr": 4}
RETRIEVED = "2026-12-16"


def get(url, tries=4):
    for attempt in range(tries):
        try:
            reply = requests.get(url, headers=AGENT, timeout=180)
            reply.raise_for_status()
            return reply.content
        except requests.RequestException as error:
            print("retry", url, error)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(url)


def listing_pages():
    for page in range(2):
        path = RAW / f"listing_page{page}.html"
        if not path.exists():
            path.write_bytes(get(f"{LISTING}?page={page}" if page else LISTING))
        yield path, f"{LISTING}?page={page}" if page else LISTING


def reports():
    """(file name, url) of each quarterly report from the December 2017 quarter onwards."""
    found = {}
    for path, _ in listing_pages():
        soup = BeautifulSoup(path.read_bytes(), "lxml")
        for link in soup.find_all("a", href=re.compile(r"\.pdf", re.I)):
            row = link.find_parent("tr") or link.find_parent("li") or link.parent.parent
            title = row.get_text(" ", strip=True)
            if "Performance Indicator" not in title or "Yearly" in title:
                continue
            match = re.search(r"(March|June|September|Decemberr?),?\s*(20\d\d)", title)
            if not match:
                continue
            year, quarter = int(match[2]), QUARTER_END[match[1].lower()]
            if (year, quarter) < (2017, 4):
                continue
            name = f"qpir_{year}q{quarter}" + ("_errata" if "ERRATA" in title else "") + ".pdf"
            found[name] = urljoin(LISTING, link["href"])
    return dict(sorted(found.items()))


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    wanted = reports()
    quarters = [n for n in wanted if "errata" not in n]
    assert quarters[0] == "qpir_2017q4.pdf" and len(quarters) == len(set(quarters)) >= 36, quarters
    rows = []
    for path, url in listing_pages():
        rows.append((path, url, "original HTML"))
    for name, url in wanted.items():
        path = RAW / name
        if not path.exists():
            body = get(url)
            assert body[:5] == b"%PDF-", (name, body[:40])
            path.write_bytes(body)
            print("saved", name, len(body))
            time.sleep(2)
        rows.append((path, url, "original PDF"))
    manifest = pd.DataFrame(
        [
            {
                "source_file": f"trai_telecom/raw/{path.name}",
                "retrieved": RETRIEVED,
                "source_url": url,
                "snapshot_form": form,
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            for path, url, form in rows
        ]
    )
    manifest.to_csv(RAW.parent / "sources_rows.csv", index=False)
    print(manifest[["source_file", "bytes"]].to_string())


if __name__ == "__main__":
    main()
