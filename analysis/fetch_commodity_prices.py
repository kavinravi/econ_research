"""Download the World Bank's monthly commodity price table (the "Pink Sheet").

One workbook of monthly world prices in nominal US dollars for about seventy commodities from
1960, updated early each month. Free, no key.
"""
import hashlib
import re
from datetime import date
from pathlib import Path

import pandas as pd
import requests

RAW = Path(__file__).resolve().parents[1] / "data" / "commodity_prices" / "raw"
PAGE = "https://www.worldbank.org/en/research/commodity-markets"  # the workbook's address changes each year; this page links to the current one


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / "CMO-Historical-Data-Monthly.xlsx"
    agent = {"User-Agent": "python-requests"}
    page = requests.get(PAGE, headers=agent, timeout=120)
    page.raise_for_status()
    url = re.search(r"https://thedocs\.worldbank\.org/[^\"'\s<>]+?/CMO-Historical-Data-Monthly\.xlsx", page.text).group(0)
    reply = requests.get(url, headers=agent, timeout=120)
    reply.raise_for_status()
    path.write_bytes(reply.content)
    body = path.read_bytes()
    row = {"source_file": f"raw/{path.name}", "retrieved": date.today().isoformat(), "source_url": url, "snapshot_form": "workbook as served", "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    pd.DataFrame([row]).to_csv(RAW.parent / "sources_rows.csv", index=False)
    print(row)


if __name__ == "__main__":
    main()
