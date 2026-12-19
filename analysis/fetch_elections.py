"""Download the Wikipedia pages behind the election calendar into data/elections/raw/.

Year pages ("2017 elections in India" ... "2026 elections in India") list every assembly election
and link to its own page. Each linked page, and the 2019 and 2024 general election pages, is saved
as the rendered HTML served by Wikipedia's REST API. Existing files are left alone.
"""

import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

RAW = Path(__file__).resolve().parents[1] / "data" / "elections" / "raw"
API = "https://en.wikipedia.org/api/rest_v1/page/html/"
AGENT = {"User-Agent": "election-calendar-fetch/0.1 (research script; python-requests)"}
YEARS = range(2017, 2027)
GENERAL = ["2019_Indian_general_election", "2024_Indian_general_election"]
EXTRA = {  # pages cited by raw/manual_dates.csv for dates the election pages do not state
    "toi_2018-10-06_ec_announces_dates_five_states.html": "https://timesofindia.indiatimes.com/india/ec-announces-assembly-election-dates-for-5-states-results-on-december-11/articleshow/66098094.cms",
    "pib_1508553.html": "https://www.pib.gov.in/PressReleasePage.aspx?PRID=1508553",
    "business-standard_2017-10-12_himachal_polls.html": "https://www.business-standard.com/article/news-ians/himachal-polls-on-nov-9-gujarat-date-later-117101200813_1.html",
}
BROWSER = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"}
ASSEMBLY = re.compile(r"^\./((20\d\d)_[A-Za-z_]+_Legislative_Assembly_election)$")


def fetch(title):
    path = RAW / f"wikipedia_{title}.html"
    if not path.exists():
        for attempt in range(5):
            reply = requests.get(API + title, headers=AGENT, timeout=60)
            if reply.status_code != 429:
                break
            time.sleep(10 * (attempt + 1))
        reply.raise_for_status()
        path.write_bytes(reply.content)
        time.sleep(1)
    return path


def assembly_titles(year):
    """Titles of the assembly election pages for that year linked from the year page."""
    soup = BeautifulSoup(fetch(f"{year}_elections_in_India").read_text(), "lxml")
    found = []
    for link in soup.find_all("a", href=ASSEMBLY):
        title, link_year = ASSEMBLY.match(link["href"]).groups()
        if int(link_year) == year and title not in found:
            found.append(title)
    return found


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    for title in GENERAL:
        fetch(title)
    for name, url in EXTRA.items():
        if not (RAW / name).exists():
            (RAW / name).write_bytes(requests.get(url, headers=BROWSER, timeout=60).content)
    for year in YEARS:
        titles = assembly_titles(year)
        print(year, len(titles), [t.split("_", 1)[1].replace("_Legislative_Assembly_election", "") for t in titles])
        for title in titles:
            fetch(title)


if __name__ == "__main__":
    main()
