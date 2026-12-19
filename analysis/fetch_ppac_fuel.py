"""Download PPAC state-wise fuel sales: the annual workbook and the state table of each Ready Reckoner.

The Ready Reckoner PDFs run to 30 MB, so `raw/` keeps only the page(s) holding the state-wise
sales table, cut out with PyMuPDF. `sources_rows.csv` records the size and SHA-256 of each
saved file and, in `snapshot_form`, of the full PDF it was cut from.
Usage: python fetch_ppac_fuel.py [label ...]   (no labels = everything not yet in raw/)
"""

import csv
import hashlib
import sys
import tempfile
import time
from pathlib import Path

import pymupdf
import requests

FOLDER = Path(__file__).resolve().parents[1] / "data" / "ppac_fuel"
RAW = FOLDER / "raw"
SITE = "https://ppac.gov.in/"
REPORT = SITE + "download.php?file=rep_studies/"
RETRIEVED = "2026-12-18"
WHOLE = {
    "statewise_sales_2008_2026.xlsx": SITE + "uploads/page-images/1787137273_Statewise_Sales-POL_Consumption_Final.xlsx",
    "statewise_sales_2008_2023_earlier_release.xlsx": SITE + "uploads/page-images/1683807656_c4aeb1df55f356141c1d.xlsx",
    "ppac_state_wise_page.html": SITE + "consumption/state-wise",
    "ppac_archive_reports_page.html": SITE + "archives/reports",
}
# All-India monthly consumption by product: the years offered on the public product-wise page.
MONTHLY = SITE + "AjaxController/getConsumptionPetroleumProductsData"
MONTHLY_YEARS = ["2023-2024", "2024-2025", "2025-2026", "2026-2027"]
# label -> file under rep_studies. h1_YYYY = April-September of YYYY, fy_YYYY = year starting April YYYY.
# Not usable: 1734679687_Ready-Reckoner-H1FY-2024-25.pdf is page images without text, and the monthly
# editions (1705060770_MRR_November_2023.pdf, 1763968411_Monthly_RR_September_2025_Final_241125.pdf)
# carry no state table. The archive lists no edition for 2018-19 or for April-September 2022.
# 1733897159_PPAC_Ready_Reckoner.pdf (December 2024) was not retrieved: the server closed the connection
# on each of four attempts on 18 December 2026.
RECKONERS = {
    "h1_2017": "1670316979_201712201009314742733ReadyReckonerNov2017.pdf",
    "h1_2018": "1670329476_201811290601344803072ReadyReckonerNov2018.pdf",
    "h1_2019": "1673591844_201912060336500305462ReadyReckonerNov2019WebVersion.pdf",
    "h1_2020": "1670408731_202101120159244134186PPACRRNov2020WebVersion.pdf",
    "h1_2021": "1670476574_202202170453060477533ReadyReckonerDec2021Final09.02.2022.pdf",
    "fy_2016": "1670316624_201706301015077775859ReadyReckoner,June2017.pdf",
    "fy_2017": "1670329209_201806290521342834814ReadyReckonerJune2018web.pdf",
    "fy_2019": "1670408568_202008180837240568039PPACRRJune2020webversion.pdf",
    "fy_2020": "1670473880_202109010920476205160PPACRRJuly2021webversion.pdf",
    "fy_2021": "1670476664_202208200733046465328ReadyReckonerJune_2022.pdf",
    "fy_2022": "1689760261_PPAC_READY_RECKONER-FY2022-23_web_compressed-compressed-min_compressed.pdf",
    "fy_2023": "1717754089_Ready_Reckoner_March_2024_Ver01.pdf",
    "fy_2024": "1747978983_Final_Ready_Reckoner_FY_2024-25_Ver01.pdf",
    "fy_2025": "1784899305_The_PPAC_Ready_Reckoner_FY_2025–26_Final.pdf",
}


def get(url, path, attempts=4):
    for attempt in range(attempts):
        try:
            with requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, stream=True, timeout=(30, 120)) as r:
                r.raise_for_status()
                expected = int(r.headers.get("Content-Length", 0))
                with open(path, "wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        f.write(chunk)
            assert not expected or path.stat().st_size == expected, (url, path.stat().st_size, expected)
            return
        except (requests.RequestException, AssertionError):
            if attempt == attempts - 1:
                raise
            time.sleep(20)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_log(log, rows):
    with log.open("w", newline="") as f:
        writer = csv.DictWriter(f, ["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"])
        writer.writeheader()
        writer.writerows(rows[k] for k in sorted(rows))


def state_table_pages(doc):
    """Pages that print sales and per-capita sales of LPG, MS and HSD for every state."""
    pages = []
    for number, page in enumerate(doc):
        text = " ".join(page.get_text().lower().split())
        if all(k in text for k in ("chandigarh", "per capita", "lpg", "hsd", "kerala")) and "sales" in text:
            pages.append(number)
    return pages


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    log = FOLDER / "sources_rows.csv"
    rows = {r["source_file"]: r for r in csv.DictReader(log.open())} if log.exists() else {}
    wanted = sys.argv[1:]
    for name, url in WHOLE.items():
        path = RAW / name
        if (wanted and name not in wanted) or (not wanted and path.exists()):
            continue
        get(url, path)
        form = "original HTML" if name.endswith("html") else "original XLSX"
        rows[f"ppac_fuel/raw/{name}"] = dict(source_file=f"ppac_fuel/raw/{name}", retrieved=RETRIEVED, source_url=url,
                                             snapshot_form=form, bytes=path.stat().st_size, sha256=digest(path))
    for fy in MONTHLY_YEARS:
        path = RAW / f"india_products_month_{fy}.json"
        if (wanted and path.name not in wanted) or (not wanted and path.exists()):
            continue
        r = requests.post(MONTHLY, data={"financialYear": fy, "reportBy": 1, "pageId": 43},
                          headers={"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest"}, timeout=60)
        r.raise_for_status()
        path.write_bytes(r.content)
        rows[f"ppac_fuel/raw/{path.name}"] = dict(
            source_file=f"ppac_fuel/raw/{path.name}", retrieved=RETRIEVED, source_url=MONTHLY,
            snapshot_form=f"JSON response to POST financialYear={fy}, reportBy=1, pageId=43 (table behind {SITE}consumption/products-wise)",
            bytes=path.stat().st_size, sha256=digest(path))
    write_log(log, rows)
    for label, file in RECKONERS.items():
        path = RAW / f"ready_reckoner_{label}_state_sales.pdf"
        if (wanted and label not in wanted) or (not wanted and path.exists()):
            continue
        with tempfile.TemporaryDirectory() as tmp:
            full = Path(tmp) / "full.pdf"
            try:
                get(REPORT + file, full)
                doc = pymupdf.open(full)
                pages = state_table_pages(doc)
                assert pages, "no state table found"
                cut = pymupdf.open()
                for p in pages:
                    cut.insert_pdf(doc, from_page=p, to_page=p)
                cut.save(path, garbage=3, deflate=True)
            except Exception as error:  # report and move on; a later run retries the missing ones
                print(label, "FAILED", repr(error)[:200])
                continue
            form = (f"pages {', '.join(str(p + 1) for p in pages)} of the original PDF "
                    f"({full.stat().st_size} bytes, sha256 {digest(full)})")
        rows[f"ppac_fuel/raw/{path.name}"] = dict(source_file=f"ppac_fuel/raw/{path.name}", retrieved=RETRIEVED,
                                                  source_url=REPORT + file, snapshot_form=form,
                                                  bytes=path.stat().st_size, sha256=digest(path))
        print(label, "pages", pages, path.stat().st_size, flush=True)
        write_log(log, rows)
    write_log(log, rows)


if __name__ == "__main__":
    main()
