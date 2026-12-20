"""Download tourist-arrival statistics published by Indian state governments into
data/tourism_arrivals/raw/ and list them in data/tourism_arrivals/sources_rows.csv.

Every file in MANIFEST is an open download (no login, key or form). The script sends a
generic User-Agent, pauses between requests, skips files already on disk and stops using a
host as soon as it answers 401/403/429. sources_rows.csv is rewritten from what is on disk.

Two further lists record what was looked for and not obtained on 2026-12-19/20:
  REFUSED      hosts that refused automated access; never requested by this script.
  UNREACHABLE  hosts that did not answer from the network this ran on (connection timeouts);
               requested only with --retry-unreachable.

Run: .venv/bin/python analysis/fetch_tourism_arrivals.py [--retry-unreachable]
"""
import csv
import datetime
import hashlib
import pathlib
import sys
import time
import urllib.parse

import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "tourism_arrivals"
RAW = OUT / "raw"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) research-data-fetch/1.0", "Accept": "*/*"}
PAUSE = 4.0

KT = "https://www.keralatourism.org/tourismstatistics/"
MOT = "https://tourism.gov.in/sites/default/files/"

# (file name in raw/, URL, what the file is)
MANIFEST = [
    # --- Kerala: Department of Tourism, "Kerala Tourism Statistics" (index: keralatourism.org/touriststatistics/)
    ("kerala_2017.pdf", KT + "tourist_statistics_2017_book20181221073646.pdf",
     "original PDF, Kerala Tourism Statistics 2017 (book)"),
    ("kerala_2018.pdf", KT + "tourist_statistics_2018_book20191211065455.pdf",
     "original PDF, Kerala Tourism Statistics 2018 (book)"),
    ("kerala_2019.pdf", KT + "tourist_statistics_2019_book20210306071249.pdf",
     "original PDF, Kerala Tourism Statistics 2019 (book)"),
    ("kerala_2020.pdf", KT + "tourist_statistics_202020220530122214.pdf",
     "original PDF, Kerala Tourism Statistics 2020 (summary)"),
    ("kerala_2021.pdf", KT + "tourist_statistics_202120220530122636.pdf",
     "original PDF, Kerala Tourism Statistics 2021 (summary)"),
    ("kerala_2022.pdf", KT + "tourist_statistics_202220241129175239.pdf",
     "original PDF, Kerala Tourism Statistics 2022 (summary)"),
    ("kerala_2023.pdf", KT + "tourist_statistics_202320241129175058.pdf",
     "original PDF, Kerala Tourism Statistics 2023 (summary)"),
    ("kerala_2024.pdf", KT + "tourists_statistics_202420250926131606.pdf",
     "original PDF, Kerala Tourism Statistics 2024 (summary)"),
    ("kerala_2025.pdf", KT + "tourists_statistics_202520260507114657.pdf",
     "original PDF, Kerala Tourism Statistics 2025 (summary)"),
    # --- Uttarakhand Tourism Development Board ------------------------------------------
    ("uttarakhand_2000_2020.pdf", "https://uttarakhandtourism.gov.in/assets/pdf/TouristStatistics2000_2020.pdf",
     "original PDF, Tourist statistics of major tourist destinations 2000 to 2020"),
    ("uttarakhand_2021_2023.pdf", "https://uttarakhandtourism.gov.in/assets/pdf/Statistic21-23.pdf",
     "original PDF, Tourist statistics of major tourist destinations 2021 to 2023"),
    ("uttarakhand_2024.pdf", "https://uttarakhandtourism.gov.in/assets/media/UTDB_media_1743665047Yearly_Report_Statistics_2024.pdf",
     "original PDF, Tourist statistics of major tourist destinations 2024"),
    # --- Tamil Nadu: Department of Economics and Statistics, Statistical Hand Book -------
    ("tamilnadu_des_handbook_tourism_2023-05.pdf", "https://des.tn.gov.in/sites/default/files/2023-05/tourism.pdf",
     "original PDF, Statistical Hand Book of Tamil Nadu 2020-21, chapter 40 Tourism"),
    ("tamilnadu_des_handbook_tourism_2025-07.pdf", "https://des.tn.gov.in/sites/default/files/2025-07/40.TOURISM.pdf",
     "original PDF, Statistical Hand Book of Tamil Nadu 2022-23, chapter 40 Tourism"),
]

# Did not answer from the network this script ran on (connection timed out or no route).
UNREACHABLE = [
    ("tamilnadu_statistics_2024.pdf", "https://tamilnadutourism.tn.gov.in/img/Statistics_2024.pdf",
     "original PDF, Tamil Nadu Tourism statistics 2024 (district table)"),
    ("gujarat_tourist_footfall_table.html", "https://commissionertourism.gujarat.gov.in/tourist-footfall/table",
     "original HTML, tourist footfall table (top destinations and districts of the month)"),
]

# Refused automated access: tourism.gov.in and pib.gov.in answered HTTP 403, and
# rbidocs.rbi.org.in answered with a JavaScript bot challenge instead of the PDF.
# Listed for the record only; this script never requests them.
REFUSED = [
    ("mot_compendium_2025.pdf", MOT + "2025-09/India%20Tourism%20Data%20Compendium%202025_1.pdf",
     "India Tourism Data Compendium 2025"),
    ("mot_compendium_2024.pdf", MOT + "2025-03/India%20Tourism%20Data%20Compendium%202024_1.pdf",
     "India Tourism Data Compendium 2024"),
    ("mot_its_2023.pdf", MOT + "2024-02/India%20Tourism%20Statistics%202023-English.pdf",
     "India Tourism Statistics 2023"),
    ("mot_its_2022.pdf", MOT + "2023-01/India%20Tourism%20Statistics%20English%202022%20%28Revised%29.pdf",
     "India Tourism Statistics 2022 (revised)"),
    ("mot_usq3180_2025-03-27.pdf", MOT + "2025-03/usq.3180%20for%2027.03.2025.pdf",
     "Ministry of Tourism reply to Lok Sabha unstarred question 3180 of 27.03.2025 (Uttar Pradesh district table)"),
    ("rbi_hsis_t13_domestic_tourist_visits.pdf",
     "https://rbidocs.rbi.org.in/rdocs/Publications/PDFs/13T_HSI30112026E572892C453241CD8CA5C4E2BDD9EB4B.PDF",
     "RBI Handbook of Statistics on Indian States, Table 13: State-wise Domestic Tourist Visits"),
    ("rbi_hsis_t178_foreign_tourist_visits.pdf",
     "https://rbidocs.rbi.org.in/rdocs/Publications/PDFs/178T_HSI30112026BEC688A8E82A418190D52EE7DF6CBB7A.PDF",
     "RBI Handbook of Statistics on Indian States, Table 178: State-wise Foreign Tourist Visits"),
    ("pib_prid2114404.html", "https://pib.gov.in/PressReleasePage.aspx?PRID=2114404",
     "PIB release with State/UT-wise domestic tourist visits annexure"),
    ("pib_prid2200323.html", "https://pib.gov.in/PressReleasePage.aspx?PRID=2200323",
     "PIB release with State/UT-wise foreign tourist visits annexure"),
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def looks_like(path, name):
    head = path.read_bytes()[:8]
    if name.endswith(".pdf"):
        return head.startswith(b"%PDF")
    if name.endswith(".xlsx"):
        return head.startswith(b"PK")
    if name.endswith(".xls"):
        return head.startswith(b"\xd0\xcf\x11\xe0")
    return True


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    rows_path = OUT / "sources_rows.csv"
    prior = {}
    if rows_path.exists():
        with open(rows_path, newline="") as f:
            prior = {r["source_file"]: r for r in csv.DictReader(f)}
    wanted = MANIFEST + (UNREACHABLE if "--retry-unreachable" in sys.argv else [])
    refused, rows = set(), []
    for name, url, form in wanted:
        path = RAW / name
        host = urllib.parse.urlsplit(url).netloc
        key = f"tourism_arrivals/raw/{name}"
        if not path.exists():
            if host in refused:
                print(f"skip {name}: {host} refused earlier", file=sys.stderr)
                continue
            try:
                r = requests.get(url, headers=HEADERS, timeout=(20, 120))
            except requests.RequestException as e:
                print(f"FAIL {name}: {type(e).__name__}", file=sys.stderr)
                time.sleep(PAUSE)
                continue
            if r.status_code in (401, 403, 429):
                refused.add(host)
                print(f"REFUSED {name}: HTTP {r.status_code} from {host}; not retrying this host", file=sys.stderr)
                time.sleep(PAUSE)
                continue
            if r.status_code != 200:
                print(f"FAIL {name}: HTTP {r.status_code}", file=sys.stderr)
                time.sleep(PAUSE)
                continue
            path.write_bytes(r.content)
            if not looks_like(path, name):
                refused.add(host)  # a challenge page instead of the file counts as a refusal
                print(f"REFUSED {name}: body is not the expected file type; removed", file=sys.stderr)
                path.unlink()
                time.sleep(PAUSE)
                continue
            print(f"got  {name} {path.stat().st_size:,} bytes")
            retrieved = datetime.date.today().isoformat()
            time.sleep(PAUSE)
        else:
            retrieved = prior.get(key, {}).get("retrieved") or datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
        rows.append({"source_file": key, "retrieved": retrieved, "source_url": url, "snapshot_form": form,
                     "bytes": path.stat().st_size, "sha256": sha256(path)})
    with open(rows_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} files listed in {rows_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
