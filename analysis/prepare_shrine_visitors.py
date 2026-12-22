"""Build the tables in data/shrine_visitors/ from what is in data/shrine_visitors/raw/.

Inputs (all under data/shrine_visitors/raw/):
  uttarakhand_*.pdf            Uttarakhand Tourism Development Board yearly tables (downloaded by
                               fetch_shrine_visitors.py); the shrine rows are read by program.
  ttd_darshan_listing.csv      Titles and addresses of the daily "pilgrims who had darshan" bulletins
                               on TTD News, as listed on its Darshan category pages (pipe-separated:
                               page|pos|url|title). Transcribed through a page-reading tool.
  ttd_post_figures.csv         What the text of 56 of those posts says (opened because the title gave
                               no figure, an impossible figure, or the same figure or date as the post
                               next to it). Pipe-separated.
  hand_compiled_rows.csv       Figures read by hand from official pages and the press, each with the
                               address and the sentence it came from.
  char_dham_season_dates.csv   Opening and closing dates of the Char Dham shrines, read by hand.

Also read, never written: data/osm_lodging/district.csv (PhonePe Pulse district labels and the
polygon each belongs to), data/boundaries/raw/geoBoundaries-IND-ADM2_simplified.geojson (to check
that each site lies in the polygon it is assigned to) and data/mass_gatherings/pilgrim_counts.csv
(the earlier, coarser table, for a comparison only). No payment data is opened.

Outputs: counts.csv, sites.csv, site_month.csv, site_period.csv, tirumala_daily.csv,
season_dates.csv, checks.csv.

Standalone on purpose: run as  .venv/bin/python -I analysis/prepare_shrine_visitors.py
"""
import calendar
import csv
import datetime as dt
import json
import pathlib
import re
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "shrine_visitors"
RAW = OUT / "raw"
FIRST, LAST = dt.date(2018, 1, 1), dt.date(2026, 11, 30)  # window asked for

OFFICIAL = "count by the managing body (official page or file)"
PRESS = "count by the managing body, quoted in press"
THIRD = "count by the managing body, tabulated by a third party"
OFF_EST = "official estimate"
PRESS_EST = "press estimate"
BASIS_RANK = {OFFICIAL: 0, THIRD: 1, PRESS: 2, OFF_EST: 3, PRESS_EST: 4}
BASIS_IN = {"count by the managing body (official page)": OFFICIAL, PRESS: PRESS, THIRD: THIRD,
            OFF_EST: OFF_EST, PRESS_EST: PRESS_EST}

COUNT_COLS = ["site", "state", "district", "polygon_name", "period_start", "period_end", "visitors", "basis",
              "publisher", "source_url", "note", "period_kind", "visitor_type", "seen"]
SEEN_FILE = "file read by program"
SEEN_PAGE = "page read"
SEEN_NOT = "search-result text only, page not opened"
SEEN_OLD = "carried over from the earlier table, not re-read"
SEEN_TTD = "summed here from the daily bulletins"
NOT_OPENED = ("search-result text only", "search snippet only", "search-result headline", "search-result snippet only",
              "seen only in a search-result", "page not opened")

# ---------------------------------------------------------------------------------------------
# Sites: Pulse labels of the host district(s) (first = where the site itself stands), an
# approximate position used only to check the polygon, and a one-line judgement of the count.
# The judgements were written from the sources alone, before any payment figure was looked at.
# ---------------------------------------------------------------------------------------------
UK, JK, UP, GJ, MH, DL, AN = ("uttarakhand", "jammu and kashmir", "uttar pradesh", "gujarat", "maharashtra",
                              "delhi", "andaman and nicobar islands")
# name: (state, [districts], (lat, lon) or None, season months "typical", how counted / judgement)
SITES = {
    "Tirumala (TTD)": ("andhra pradesh", ["tirupati district"], (13.6833, 79.3472), "1-12",
        "Good: the temple body posts the number of pilgrims who had darshan every day; summed here from those posts. "
        "Months with every day present agree with the monthly figures its executive officer states to within 0.2%. "
        "The site has no posts for 13 May-4 Jul 2018, 26 Oct-1 Dec 2018 and 22 Mar-4 Jun 2019, so six months are missing."),
    "Mata Vaishno Devi": (JK, ["reasi district"], (33.0308, 74.9490), "1-12",
        "Good: every pilgrim is issued a yatra slip/RFID card at Katra and the Shrine Board publishes monthly "
        "totals; the board's table was seen only as search-result text, confirmed month by month against press "
        "reports from 2020 on."),
    "Amarnath Yatra": (JK, ["anantnag district", "ganderbal district"], (34.2149, 75.5008), "7-8",
        "Good for season totals (registered yatris counted at the cave by the Shrine Board); some final totals "
        "are rounded in the press; no split between the Pahalgam and Baltal routes."),
    "Kedarnath": (UK, ["rudraprayag district"], (30.7352, 79.0669), "5-11",
        "Good: temple-committee head count to 2021, registration-based count from 2022; state yearly table "
        "and daily bulletin agree within 1% where both exist."),
    "Badrinath": (UK, ["chamoli district"], (30.7433, 79.4938), "5-11",
        "Fair: state yearly table 2018-2025, but for 2024 it prints 17.7 lakh against 14.35 lakh in the state "
        "daily bulletin, and press totals for 2025 differ by cut-off date."),
    "Gangotri": (UK, ["uttarkashi district"], (30.9947, 78.9398), "5-11",
        "Weak for year-to-year changes: two official series disagree (state yearly table against closing-day "
        "figures from the daily bulletin): 2022 7.8 against 6.2 lakh, 2023 7.1 against 9.1 lakh, 2024 5.4 against 8.2 lakh."),
    "Yamunotri": (UK, ["uttarkashi district"], (31.0140, 78.4600), "5-11",
        "Weak for year-to-year changes: two official series disagree (state yearly table against closing-day "
        "figures from the daily bulletin): 2022 6.2 against 4.9 lakh, 2023 5.6 against 7.4 lakh, 2024 5.2 against 7.1 lakh."),
    "Hemkund Sahib": (UK, ["chamoli district"], (30.6990, 79.6160), "5-10",
        "Fair: state yearly table 2018-2025; press figures differ from it by 45% or more in 2019, 2021, 2023 and 2025."),
    "Valley of Flowers": (UK, ["chamoli district"], (30.7280, 79.6050), "6-10",
        "Good but tiny: national-park entry permits, state yearly table 2018-2025 (under 21,000 a year)."),
    "Char Dham total": (UK, ["rudraprayag district", "chamoli district", "uttarkashi district"], None, "5-11",
        "Sum over shrines in three districts, with or without Hemkund Sahib depending on the source; use the "
        "shrine rows, this one is kept for cross-checks."),
    "Sabarimala": ("kerala", ["pathanamthitta district"], (9.4346, 77.0814), "11-1",
        "Fair: Devaswom Board / police counts of virtual-queue and spot bookings; full-season totals only "
        "from 2022-23, earlier seasons only as part-season snapshots."),
    "Kashi Vishwanath Dham": (UP, ["varanasi district"], (25.3109, 83.0107), "1-12",
        "Fair: head-count machines at the gates since the corridor opened (13 Dec 2021), released by the "
        "trust's CEO; counts entries, not people, and nothing comparable exists before the corridor."),
    "Mahakaleshwar temple, Ujjain": ("madhya pradesh", ["ujjain district"], (23.1828, 75.7682), "1-12",
        "Weak: head-count machines are mentioned for 2023 only; figures are for the Shravan month or rounded "
        "year-to-date statements, no full-year series."),
    "Shirdi Sai Baba temple": (MH, ["ahilyanagar district"], (19.7645, 74.4770), "1-12",
        "Not a count: only rounded estimates were found."),
    "Ram temple, Ayodhya": (UP, ["ayodhya district"], (26.7956, 82.1943), "1-12",
        "Not a count: rounded cumulative estimates by officials since the opening on 22 January 2024."),
    "Kartarpur Corridor (Dera Baba Nanak)": ("punjab", ["gurdaspur district"], (32.035, 75.03), "1-12",
        "Good but small: immigration counts of pilgrims crossing; mostly seen as search-result text."),
    "Statue of Unity": (GJ, ["narmada district"], (21.8380, 73.7191), "1-12",
        "Fair: ticketed entry, but the yearly figures come from press reports that name no source, and the "
        "one financial-year figure from the state disagrees with them; months only for Nov 2018 to Feb 2019."),
    "Taj Mahal": (UP, ["agra district"], (27.1751, 78.0421), "1-12",
        "Good as a count (ASI tickets, financial years, domestic and foreign); here mostly rounded press "
        "copies of the ministry's table, with 2018-19 and 2020-21 missing. Children under 15 enter free."),
    "Agra Fort": (UP, ["agra district"], (27.1795, 78.0211), "1-12", "ASI ticket counts by financial year; a few years only, mostly press copies."),
    "Fatehpur Sikri": (UP, ["agra district"], (27.0945, 77.6679), "1-12", "ASI ticket counts by financial year; a few years only, press copies."),
    "Itimad-ud-Daulah's Tomb": (UP, ["agra district"], (27.1929, 78.0310), "1-12", "ASI ticket count, one year only."),
    "Qutub Minar": (DL, ["south district"], (28.5245, 77.1855), "1-12", "ASI ticket counts by financial year; a few years only, mostly press copies."),
    "Red Fort": (DL, ["central district"], (28.6562, 77.2410), "1-12", "ASI ticket counts by financial year; a few years only, mostly press copies."),
    "Humayun's Tomb": (DL, ["south east district"], (28.5933, 77.2507), "1-12", "ASI ticket counts by financial year; a few years only, press copies."),
    "Sun Temple, Konark": ("odisha", ["puri district"], (19.8876, 86.0945), "1-12", "ASI ticket counts by financial year; a few years only, press copies."),
    "Udayagiri and Khandagiri Caves": ("odisha", ["khordha district"], (20.2631, 85.7857), "1-12", "ASI ticket count, one year only."),
    "Khajuraho (Western Group)": ("madhya pradesh", ["chhatarpur district"], (24.8525, 79.9220), "1-12", "ASI ticket counts, one or two years only."),
    "Golconda Fort": ("telangana", ["hyderabad district"], (17.3833, 78.4011), "1-12", "ASI ticket counts, one or two years only."),
    "Hampi": ("karnataka", ["vijayanagara district"], (15.3350, 76.4600), "1-12", "ASI ticket count, one year only."),
    "Mamallapuram": ("tamil nadu", ["chengalpattu district"], (12.6269, 80.1927), "1-12", "ASI ticket count, one year only."),
    "Ellora Caves": (MH, ["chhatrapati sambhaji nagar district"], (20.0258, 75.1780), "1-12", "ASI ticket counts, one or two years only."),
    "Bibi Ka Maqbara": (MH, ["chhatrapati sambhaji nagar district"], (19.9015, 75.3203), "1-12", "ASI ticket counts, one or two years only."),
    "Aurangabad ASI monuments (Ajanta, Ellora, Bibi Ka Maqbara, Daulatabad, Aurangabad Caves)":
        (MH, ["chhatrapati sambhaji nagar district"], None, "1-12", "ASI ticket counts for five monuments together; a few years, press copies."),
    "Chittorgarh Fort": ("rajasthan", ["chittorgarh district"], (24.8879, 74.6451), "1-12", "ASI ticket count, one year only."),
    "Kaziranga National Park": ("assam", ["golaghat district", "nagaon district"], (26.5775, 93.1711), "10-5",
        "Fair: park-authority visitor counts by tourist year (the park is shut in the monsoon); three years and two months, method not described."),
    "Gir (Sasan Gir)": (GJ, ["gir somnath district", "junagadh district", "amreli district"], (21.1695, 70.5966), "10-6", "Forest-department permit counts; two years only."),
    "Gir safaris (Sasan and Devalia)": (GJ, ["gir somnath district", "junagadh district"], (21.1695, 70.5966), "10-6", "Forest-department permit counts; one year only."),
    "Girnar Ropeway": (GJ, ["junagadh district"], (21.5270, 70.5050), "1-12", "Operator's ticket counts; two figures only."),
    "Gulmarg Gondola": (JK, ["baramulla district"], (34.0484, 74.3805), "1-12", "Cable-car ticket counts for a few years; not a continuous series."),
    "Atal Tunnel, Rohtang (vehicles)": ("himachal pradesh", ["lahaul and spiti district", "kullu district"], (32.40, 77.15), "1-12",
        "Police counts of VEHICLES through the tunnel, not people; 2021-2023 with three months of 2022."),
    "Leh district tourist arrivals": ("ladakh", ["leh ladakh district"], (34.1526, 77.5771), "1-12", "Tourism-office arrival figures for 2024-2025 and two June months; method not described."),
    "Kargil district tourist arrivals": ("ladakh", ["kargil district"], (34.5539, 76.1349), "1-12", "Tourism-office arrival figures, a few only; method not described."),
    "Ladakh tourist arrivals (Leh and Kargil)": ("ladakh", ["leh ladakh district", "kargil district"], None, "1-12", "Territory totals over two districts; method not described."),
    "Andaman and Nicobar tourist arrivals (whole territory)": (AN, ["south andaman district", "north and middle andaman district", "nicobar district"], None, "1-12",
        "Good: arrivals recorded at the port and airport, published by the territory's statistics office for financial years 2018-19 to 2023-24; the figure is for all three districts, entry is through South Andaman."),
    "Cellular Jail, Port Blair": (AN, ["south andaman district"], (11.6740, 92.7480), "1-12", "Ticket count, one year only."),
    "Cellular Jail light and sound show": (AN, ["south andaman district"], (11.6740, 92.7480), "1-12", "Ticket count, one year only."),
    "Netaji Subhash Chandra Bose Island light and sound show": (AN, ["south andaman district"], (11.676, 92.762), "1-12", "Ticket count, one year only."),
    "Mysuru Palace": ("karnataka", ["mysuru district"], (12.3052, 76.6552), "1-12", "Palace Board ticket counts for a few years, press copies."),
    "Mysuru Zoo": ("karnataka", ["mysuru district"], (12.3020, 76.6640), "1-12", "Zoo gate counts by financial year 2020-21 to 2024-25, press copies."),
    "Ranthambhore National Park": ("rajasthan", ["sawai madhopur district"], (26.0173, 76.5026), "10-6", "Park ticket count, one year only."),
    "Science City, Ahmedabad": (GJ, ["ahmedabad district"], (23.0806, 72.4949), "1-12", "One figure only."),
}

# The boundary file draws Chengalpattu town inside the polygon it names "Kancheepuram" and Kanchipuram
# town inside the one it names "Chengalputtu": the two names are the wrong way round in that file.
# The Pulse label (chengalpattu district) is the right one for Mamallapuram and is what is written.
KNOWN_POLYGON_EXCEPTIONS = {
    "Mamallapuram": "falls in the polygon the boundary file names Kancheepuram (that file has the names of "
                    "Kancheepuram and Chengalpattu the wrong way round); Pulse label kept",
}

# Days on which the temple was shut to pilgrims: no bulletin was posted and the count is zero.
# Source: ThePrint/PTI, 5 June 2020: "The ban on entry of devotees, enforced on 20 March, was being
# lifted from June 11"; a trial run with staff and local people ran from 8 June (not counted here).
# The listing itself has a bulletin for 20 March 2020 (5,994) and then none until 11 June 2020.
TTD_CLOSED = [(dt.date(2020, 3, 21), dt.date(2020, 6, 10),
               "https://theprint.in/india/tirumalas-lord-balaji-temple-to-reopen-on-11-june-only-6000-devotees-a-day-allowed/436328")]
MONTH_OK = 0.8   # a month is given as a month only if at least this share of its days has a bulletin
YEAR_OK = 0.95   # the same for a year

SOURCE_NOTE_TTD = ("Sum of the daily figures in the titles of TTD's 'pilgrims who had darshan' bulletins; "
                   "see tirumala_daily.csv.")


def fail(msg):
    sys.exit("prepare_shrine_visitors: " + msg)


# ---------------------------------------------------------------------------------------------
# Geography
# ---------------------------------------------------------------------------------------------
def load_pulse():
    d = pd.read_csv(ROOT / "data" / "osm_lodging" / "district.csv", dtype=str)
    return {(r.state, r.district): r.polygon_name for r in d.itertuples()}


def polygon_check(pulse):
    """Each site's approximate position must fall in the polygon of its first host district."""
    from shapely.geometry import Point, shape
    gj = json.loads((ROOT / "data" / "boundaries" / "raw" / "geoBoundaries-IND-ADM2_simplified.geojson").read_text())
    polys = [(f["properties"].get("shapeName"), shape(f["geometry"])) for f in gj["features"]]
    rows = []
    for site, (state, dists, pos, _, _) in SITES.items():
        want = pulse[(state, dists[0])]
        if pos is None:
            rows.append((site, want, "", "no single position (several places)"))
            continue
        pt = Point(pos[1], pos[0])
        hit = [n for n, g in polys if g.contains(pt)]
        allowed = {pulse[(state, x)] for x in dists}
        ok = bool(hit) and hit[0] in allowed
        verdict = "inside" if ok else "OUTSIDE the assigned polygon"
        if not ok and site in KNOWN_POLYGON_EXCEPTIONS:
            verdict = KNOWN_POLYGON_EXCEPTIONS[site]
        rows.append((site, want, hit[0] if hit else "", verdict))
    return rows


# ---------------------------------------------------------------------------------------------
# Uttarakhand Tourism Development Board yearly tables
# ---------------------------------------------------------------------------------------------
UK_NAMES = {"kedarnath": "Kedarnath", "badrinath": "Badrinath", "gangotri": "Gangotri", "yamunotri": "Yamunotri",
            "hemkund sahib": "Hemkund Sahib", "hemkunth sahib": "Hemkund Sahib",
            "valley of flowers": "Valley of Flowers", "velly of flower": "Valley of Flowers"}
UK_FILES = [("uttarakhand_2000_2020.pdf", None, "https://uttarakhandtourism.gov.in/assets/pdf/TouristStatistics2000_2020.pdf"),
            ("uttarakhand_2021_2023.pdf", [2021, 2022, 2023], "https://uttarakhandtourism.gov.in/assets/pdf/Statistic21-23.pdf"),
            ("uttarakhand_2024.pdf", [2024],
             "https://uttarakhandtourism.gov.in/assets/media/UTDB_media_1743665047Yearly_Report_Statistics_2024.pdf"),
            ("uttarakhand_2025.pdf", [2025],
             "https://uttarakhandtourism.gov.in/assets/media/UTDB_media_1785820386Uttarakhand_Tourist_Footfall-2025.pdf")]


def read_uttarakhand():
    import pdfplumber
    rows, checked = [], 0
    for fn, fixed_years, url in UK_FILES:
        with pdfplumber.open(RAW / fn) as pdf:
            for pg in pdf.pages:
                text = pg.extract_text() or ""
                years = fixed_years
                if years is None:
                    m = re.search(r"from (\d{4}) to (\d{4})", text)
                    if not m:
                        continue
                    years = list(range(int(m.group(1)), int(m.group(2)) + 1))
                for line in text.splitlines():
                    m = re.match(r"^(?:\d+\s+)?([A-Za-z ]+?)\s+((?:\d+\s*)+)$", line.strip())
                    if not m or m.group(1).strip().lower() not in UK_NAMES:
                        continue
                    nums = [int(x) for x in m.group(2).split()]
                    if len(nums) != 3 * len(years):
                        fail(f"{fn}: unexpected number of figures in line {line!r}")
                    for i, y in enumerate(years):
                        ind, frn, tot = nums[3 * i:3 * i + 3]
                        checked += 1
                        if ind + frn != tot:
                            fail(f"{fn}: Indian + Foreign != Total for {line!r}")
                        if y < FIRST.year:
                            continue
                        rows.append({
                            "site": UK_NAMES[m.group(1).strip().lower()], "period_start": f"{y}-01-01",
                            "period_end": f"{y}-12-31", "visitors": tot, "basis": OFFICIAL,
                            "publisher": "Uttarakhand Tourism Development Board, yearly table of visitors at major destinations",
                            "source_url": url, "period_kind": "year", "visitor_type": "total", "seen": SEEN_FILE,
                            "note": f"Printed total for the calendar year (Indian {ind:,} + foreign {frn:,}); the place is open "
                                    "only for its season, so this is the season total. The table does not say how the count was made.",
                        })
    return rows, checked


# ---------------------------------------------------------------------------------------------
# TTD daily bulletins
# ---------------------------------------------------------------------------------------------
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS.update({"sept": 9, "febraury": 2, "feburary": 2, "janaury": 1, "decemeber": 12, "novemeber": 11, "ocotber": 10,
               "agust": 8, "augest": 8})
NEW_DATE_RE = re.compile(r"\bon\s*(?:\d\s+)?(\d{1,2})\s*[.\-/:]\s*(\d{1,2})\s*[.\-/:]\s*(\d{2,4})(?!\d)", re.I)  # also "on 0 06.02.2025"
CLOCK_RE = re.compile(r"\d{1,2}(?:\s*[:.\-]\s*\d{1,2})?\s*(?:am|pm)\b", re.I)
NUM_RE = re.compile(r"\d{1,3}(?:\s*,\s*\d{2,4})+|\d+")  # also "11, 013" and "1,05,298"
MOST_IN_A_DAY = 200000  # the largest daily figures in the bulletins are a little over 1 lakh; anything above this is a misprint
# the figure is sometimes typed "78, 624" or "57.505"
OLD_RE = re.compile(r"about\s+(\d{1,3}(?:\s*[,.]\s*\d{2,3})*|\d+)\s+pilgrims?\s+had\b(.*?)\bon\s+([A-Za-z]+)\.?\s*(\d{1,2})\b", re.I)


def parse_title(title):
    """What a bulletin title says: (style, year, month, day, count, part_day, hours_stated)."""
    t = " ".join(title.replace("\u201c", '"').replace("\u201d", '"').strip().strip('"').split())
    m = NEW_DATE_RE.search(t)
    if m and re.search(r"pilgrims", t, re.I):
        y = int(m.group(3))
        y = y + 2000 if y < 100 else y
        rest = t[m.end():]
        hours = bool(CLOCK_RE.search(t))
        nums = [re.sub(r"\D", "", x) for x in NUM_RE.findall(CLOCK_RE.sub(" ", rest))]
        nums = [x for x in nums if len(x) >= 3]
        return "dated", y, int(m.group(2)), int(m.group(1)), int(nums[0]) if nums else None, False, hours
    m = OLD_RE.search(t)
    if m and m.group(3).lower() in MONTHS:
        part = bool(re.search(r"\bfrom\b.*\bto\b|\bupto\b|\bup to\b|\btill\b", m.group(2), re.I))
        return "undated", None, MONTHS[m.group(3).lower()], int(m.group(4)), int(re.sub(r"\D", "", m.group(1))), part, False
    return None, None, None, None, None, False, False


def safe_date(y, m, d):
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def nearest(month, day, ref):
    """The date with this month and day that lies nearest to ref."""
    c = [x for x in (safe_date(y, month, day) for y in (ref.year - 1, ref.year, ref.year + 1)) if x]
    return min(c, key=lambda x: abs((x - ref).days)) if c else None


def read_ttd():
    """Returns (bulletins, daily): every listed post with what its title says, and one row per day
    that has a full-day figure. Older titles ("About 67,835 Pilgrims had Darshan on November 26")
    carry no year; the listing runs backwards in time, so each takes the year that keeps it next to
    the post listed before it. A title whose date is more than ten days away from its neighbours,
    with the following posts not agreeing with it, is treated as a misprint and left out."""
    path = RAW / "ttd_darshan_listing.csv"
    if not path.exists():
        return pd.DataFrame(), pd.DataFrame()
    recs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("page|"):
                continue
            parts = line.split("|")
            if len(parts) < 4 or not parts[0].strip().isdigit():
                fail(f"ttd listing: cannot read line {line!r}")
            recs.append({"page": int(parts[0]), "pos": int(parts[1]), "url": parts[2].strip(),
                         "title": "|".join(parts[3:]).strip().strip('"')})
    d = pd.DataFrame(recs).drop_duplicates(["page", "pos"]).sort_values(["page", "pos"]).reset_index(drop=True)
    P = [parse_title(t) for t in d.title]
    # A few posts were opened and read because their title gives no figure, a figure that cannot be
    # right, or the same figure or date as the post next to it (the bulletin is made by copying the
    # one before, and the title is sometimes left unchanged). What the text of the post says wins.
    extra = {}
    if (RAW / "ttd_post_figures.csv").exists():
        e = pd.read_csv(RAW / "ttd_post_figures.csv", sep="|", dtype=str, keep_default_na=False)
        extra = {r.url.strip(): (dt.date.fromisoformat(r.date_used) if r.date_used.strip() else None,
                                 int(r.pilgrims_in_text), r.part_day.strip() == "yes")
                 for r in e.itertuples() if r.pilgrims_in_text.strip()}
    out, prev = [], None
    for i, r in enumerate(d.to_dict("records")):
        style, y, mon, day, count, part, hours = P[i]
        date, flags = None, []
        text_date = None
        if r["url"] in extra:
            text_date, text_count, text_part = extra[r["url"]]
            if text_part and not part:
                part = True
                flags.append("the text of the post shows this is a part-day figure")
            if style is None and text_date is not None:
                style, y, mon, day = "dated", text_date.year, text_date.month, text_date.day
                flags.append("date in title is misprinted; see ttd_post_figures.csv")
            elif count is None:
                flags.append("figure read from the text of the post, the title gives none")
            elif text_count != count:
                flags.append(f"the text of the post gives a different figure from its title ({count}); text kept")
            else:
                flags.append("text of the post read, same figure as the title")
            count = text_count
        kind = "other" if style is None else "part_day" if part else "full_day" if count is not None else "no_figure_in_title"
        if style is not None:
            cand = safe_date(y, mon, day) if style == "dated" else (nearest(mon, day, prev) if prev else None)
            if text_date is not None and cand != text_date:
                flags.append(f"the post was opened and gives a different date from its listed title ({cand}); see ttd_post_figures.csv")
                cand = text_date
            if cand is None:
                flags.append("date in title cannot be read")
            elif prev is None or abs((cand - prev).days) <= 10 or text_date is not None:
                date, prev = cand, cand
            else:
                # a real gap (for example the 2020 closure) shows in the posts that follow as well
                agree = 0
                for j in range(i + 1, min(i + 9, len(P))):
                    s2, y2, m2, d2 = P[j][:4]
                    if s2 is None:
                        continue
                    c2 = safe_date(y2, m2, d2) if s2 == "dated" else nearest(m2, d2, cand)
                    if c2 and abs((c2 - cand).days) <= 6:
                        agree += 1
                if agree >= 2:
                    date, prev = cand, cand
                else:
                    flags.append("date in title is out of sequence with its neighbours; left out")
        if hours and kind == "full_day":
            flags.append("darshan hours given in the title")
        if kind == "full_day" and count is not None and count > MOST_IN_A_DAY:
            kind = "misprint"
            flags.append("figure in title is not a possible daily count; left out")
        # the address was usually typed with the figure in it; when the two differ the title is kept
        slug = r["url"].rstrip("/").rsplit("/", 1)[-1]
        slug_nums = [] if "rs-300" in slug else [n for n in re.findall(r"\d{4,}", slug) if not (date and n == str(date.year))]
        if kind == "full_day" and count is not None and slug_nums and str(count) not in slug_nums:
            flags.append("address shows a different figure")
        out.append({**r, "date": date, "pilgrims": count, "kind": kind, "flags": "; ".join(flags)})
    b = pd.DataFrame(out)
    full = b[(b.kind == "full_day") & b.date.notna()].copy()
    full["pilgrims"] = full.pilgrims.astype(int)
    # the same day posted more than once: keep the post listed first (the newest), note the others
    full = full.sort_values(["date", "page", "pos"])
    others = {}
    for date, g in full.groupby("date"):
        vals = list(g.pilgrims)
        others[date] = "; ".join(str(v) for v in vals[1:])
    daily = full.drop_duplicates("date", keep="first").copy()
    daily["other_figures_same_day"] = daily.date.map(others)
    daily = daily.sort_values("date").reset_index(drop=True)
    same = daily.pilgrims.eq(daily.pilgrims.shift()) & (daily.date - daily.date.shift()).eq(dt.timedelta(days=1))
    daily.loc[same, "flags"] = daily.loc[same, "flags"].map(lambda x: "; ".join(v for v in [x, "same figure as the day before"] if v))
    daily["closed"] = False
    have, shut = set(daily.date), []
    for a, z, url in TTD_CLOSED:
        for i in range((z - a).days + 1):
            day = a + dt.timedelta(days=i)
            if day not in have:
                shut.append({"date": day, "pilgrims": 0, "closed": True, "url": url, "title": "", "other_figures_same_day": "",
                             "flags": "temple shut to pilgrims (COVID-19), no bulletin; counted as zero"})
    if shut:
        daily = pd.concat([daily, pd.DataFrame(shut)], ignore_index=True).sort_values("date").reset_index(drop=True)
    return b, daily


def ttd_rows(daily):
    """Month and year sums of the daily figures, in the layout of counts.csv. A month (year) with
    fewer than MONTH_OK (YEAR_OK) of its days is written as a run of days, not as a month (year)."""
    rows, months = [], []
    if daily.empty:
        return rows, pd.DataFrame()
    pub = "Tirumala Tirupati Devasthanams, TTD News daily darshan bulletins"
    url = "https://news.tirumala.org/category/darshan/"
    d = daily[(daily.date >= FIRST) & (daily.date <= LAST)].copy()
    d["y"] = d.date.map(lambda x: x.year)
    d["m"] = d.date.map(lambda x: x.month)
    for (y, m), g in d.groupby(["y", "m"]):
        n = calendar.monthrange(y, m)[1]
        months.append({"year": y, "month": m, "visitors": int(g.pilgrims.sum()), "days_covered": len(g), "days_in_period": n,
                       "days_closed": int(g.closed.sum()), "first": g.date.min(), "last": g.date.max()})
    mt = pd.DataFrame(months)
    mt["whole"] = mt.days_covered >= MONTH_OK * mt.days_in_period
    for r in mt.itertuples():
        miss = r.days_in_period - r.days_covered
        shut = f" {r.days_closed} of these days the temple was shut to pilgrims and count as zero." if r.days_closed else ""
        if r.whole:
            rows.append({"site": "Tirumala (TTD)", "period_start": f"{r.year}-{r.month:02d}-01",
                         "period_end": f"{r.year}-{r.month:02d}-{r.days_in_period:02d}", "visitors": r.visitors, "basis": OFFICIAL,
                         "publisher": pub, "source_url": url, "seen": SEEN_TTD, "period_kind": "month", "visitor_type": "total",
                         "note": SOURCE_NOTE_TTD + f" {r.days_covered} of {r.days_in_period} days are covered"
                                 + (f"; the {miss} missing days are NOT filled in, so this is a little low "
                                    "(site_month.csv has a filled-in figure)." if miss else ".") + shut})
        else:
            span = (r.last - r.first).days + 1
            rows.append({"site": "Tirumala (TTD)", "period_start": r.first.isoformat(), "period_end": r.last.isoformat(),
                         "visitors": r.visitors, "basis": OFFICIAL, "publisher": pub, "source_url": url, "seen": SEEN_TTD, "period_kind": "other",
                         "visitor_type": "total",
                         "note": SOURCE_NOTE_TTD + f" PART OF A MONTH: only {r.days_covered} of the {r.days_in_period} days of "
                                 f"{calendar.month_name[r.month]} {r.year} have a bulletin ({r.days_covered} of the {span} days in this "
                                 "period); the site lists none for the rest." + shut})
    for y, g in mt.groupby("year"):
        end = LAST if y == LAST.year else dt.date(y, 12, 31)
        days = (end - dt.date(y, 1, 1)).days + 1
        cov = int(g.days_covered.sum())
        if cov < YEAR_OK * days:
            continue
        miss = days - cov
        shut = int(g.days_closed.sum())
        rows.append({"site": "Tirumala (TTD)", "period_start": f"{y}-01-01", "period_end": end.isoformat(),
                     "visitors": int(g.visitors.sum()), "basis": OFFICIAL, "publisher": pub, "source_url": url, "seen": SEEN_TTD,
                     "period_kind": "year" if y != LAST.year else "cumulative_to_date", "visitor_type": "total",
                     "note": SOURCE_NOTE_TTD + f" {cov} of {days} days are covered"
                             + (f"; the {miss} missing days are NOT filled in, so this is a little low." if miss else ".")
                             + (f" {shut} of these days the temple was shut to pilgrims and count as zero." if shut else "")})
    return rows, mt


# ---------------------------------------------------------------------------------------------
# Hand-compiled rows
# ---------------------------------------------------------------------------------------------
def read_hand():
    d = pd.read_csv(RAW / "hand_compiled_rows.csv", dtype=str, keep_default_na=False)
    rows = []
    for r in d.to_dict("records"):
        if not r["source_url"].strip():
            fail(f"hand-compiled row without an address: {r['site']} {r['period_start']}")
        note = r["note"].strip()
        if r["quote"].strip():
            note = (note + " " if note else "") + "Source wording: \"" + r["quote"].strip().replace('"', "'") + "\""
        low = r["note"].lower()
        seen = (SEEN_OLD if "carried over from data/mass_gatherings" in low else
                SEEN_NOT if any(k in low for k in NOT_OPENED) else SEEN_PAGE)
        rows.append({"site": r["site"], "period_start": r["period_start"], "period_end": r["period_end"], "seen": seen,
                     "visitors": int(r["visitors"]), "basis": BASIS_IN[r["basis"]], "publisher": r["publisher"],
                     "source_url": r["source_url"].strip(), "note": note, "period_kind": r["period_kind"],
                     "visitor_type": r["visitor_type"] or "total"})
    return rows


# ---------------------------------------------------------------------------------------------
# One figure per site and period, chosen by a fixed rule
# ---------------------------------------------------------------------------------------------
def choose(g):
    """Order of preference: official page or file, third-party tabulation of official data, count quoted
    in the press, official estimate, press estimate; then a page other than Wikipedia; then a figure not
    rounded to thousands; then the later cut-off; then the larger figure."""
    g = g.assign(_rank=g.basis.map(BASIS_RANK), _round=(g.visitors % 1000 == 0).astype(int),
                 _wiki=g.publisher.str.startswith("Wikipedia").astype(int))
    g = g.sort_values(["_rank", "_wiki", "_round", "period_end", "visitors"], ascending=[True, True, True, False, False])
    return g.iloc[0]


def period_label(kind, start, end):
    s, e = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if kind == "financial_year" or (kind == "season" and e.year > s.year):
        return f"{s.year}-{str(e.year)[2:]}"
    return str(s.year)


def main():
    pulse = load_pulse()
    for site, (state, dists, *_ ) in SITES.items():
        for x in dists:
            if (state, x) not in pulse:
                fail(f"{site}: ({state}, {x}) is not a Pulse district label")

    uk_rows, uk_checked = read_uttarakhand()
    bulletins, daily = read_ttd()
    t_rows, t_months = ttd_rows(daily)
    hand = read_hand()

    rows = t_rows + uk_rows + hand
    for r in rows:
        if r["site"] not in SITES:
            fail(f"unknown site {r['site']!r}")
        state, dists = SITES[r["site"]][0], SITES[r["site"]][1]
        r["state"] = state
        r["district"] = "; ".join(dists)
        r["polygon_name"] = "; ".join(dict.fromkeys(pulse[(state, x)] for x in dists))
        dt.date.fromisoformat(r["period_start"]); dt.date.fromisoformat(r["period_end"])
        if r["period_start"] > r["period_end"]:
            fail(f"period runs backwards: {r}")
        if not r["source_url"].startswith("http"):
            fail(f"row without an address: {r}")
    counts = pd.DataFrame(rows)[COUNT_COLS]
    # keep what touches the window asked for (2018 to November 2026)
    inside = (counts.period_end >= FIRST.isoformat()) & (counts.period_start <= LAST.isoformat())
    outside = counts[~inside]
    counts = counts[inside].copy()
    order = {s: i for i, s in enumerate(SITES)}
    counts["_o"] = counts.site.map(order)
    counts = counts.sort_values(["_o", "period_start", "period_end", "basis", "visitors"], kind="stable").drop(columns="_o")
    counts.to_csv(OUT / "counts.csv", index=False, quoting=csv.QUOTE_MINIMAL)

    # ---- Tirumala daily
    if not daily.empty:
        dd = daily[(daily.date >= dt.date(2017, 12, 1))].copy()
        dd["source_url"] = dd.url
        dd[["date", "pilgrims", "flags", "other_figures_same_day", "title", "source_url"]].to_csv(
            OUT / "tirumala_daily.csv", index=False)

    # ---- one row per site and calendar month
    cm = counts[(counts.period_kind == "month") & (counts.visitor_type == "total")]
    out_m = []
    for (site, ps, pe), g in cm.groupby(["site", "period_start", "period_end"], sort=False):
        c = choose(g)
        y, m = int(ps[:4]), int(ps[5:7])
        rec = {"site": site, "state": c.state, "district": c.district, "polygon_name": c.polygon_name, "year": y, "month": m,
               "visitors": int(c.visitors), "basis": c.basis, "seen": c.seen, "publisher": c.publisher, "source_url": c.source_url,
               "figures_found": len(g), "lowest": int(g.visitors.min()), "highest": int(g.visitors.max()),
               "days_covered": "", "days_in_month": calendar.monthrange(y, m)[1],
               "visitors_filled": int(c.visitors), "how_filled": "as stated"}
        if site == "Tirumala (TTD)" and not t_months.empty:
            tm = t_months[(t_months.year == y) & (t_months.month == m) & t_months.whole]
            if len(tm):
                v, k, n = int(tm.visitors.iloc[0]), int(tm.days_covered.iloc[0]), rec["days_in_month"]
                rec.update(visitors=v, basis=OFFICIAL, days_covered=k, seen=SEEN_TTD,
                           publisher="Tirumala Tirupati Devasthanams, TTD News daily darshan bulletins",
                           source_url="https://news.tirumala.org/category/darshan/",
                           visitors_filled=v if k == n else int(round(v * n / k)),
                           how_filled="sum of the daily bulletins" if k == n else
                           f"sum of {k} daily bulletins scaled up to {n} days (an estimate for the {n - k} missing days)")
            else:
                rec.update(how_filled="monthly figure stated by TTD's executive officer; the daily bulletins cover too few days")
        out_m.append(rec)
    site_month = pd.DataFrame(out_m)
    if len(site_month):
        site_month["_o"] = site_month.site.map(order)
        site_month = site_month.sort_values(["_o", "year", "month"]).drop(columns="_o")
    site_month.to_csv(OUT / "site_month.csv", index=False)

    # ---- one row per site and year / season / financial year
    cy = counts[counts.period_kind.isin(["year", "season", "financial_year"])].copy()
    cy["label"] = [period_label(k, s, e) for k, s, e in zip(cy.period_kind, cy.period_start, cy.period_end)]
    out_p = []
    # a calendar-year figure and a season figure for the same place and year are figures for the same thing
    cy["kind2"] = cy.period_kind.where(cy.period_kind == "financial_year", "year_or_season")
    for (site, kind, label, vt), g in cy.groupby(["site", "kind2", "label", "visitor_type"], sort=False):
        c = choose(g)
        kind = "financial_year" if kind == "financial_year" else c.period_kind
        out_p.append({"site": site, "state": c.state, "district": c.district, "polygon_name": c.polygon_name,
                      "period_kind": kind, "period": label, "visitor_type": vt, "period_start": c.period_start,
                      "period_end": c.period_end, "visitors": int(c.visitors), "basis": c.basis, "seen": c.seen,
                      "publisher": c.publisher,
                      "source_url": c.source_url, "figures_found": len(g), "lowest": int(g.visitors.min()),
                      "highest": int(g.visitors.max()), "derived": ""})
    sp = pd.DataFrame(out_p)
    # domestic + foreign from one page, where no total was found
    add = []
    for (site, kind, label), g in sp.groupby(["site", "period_kind", "period"]):
        if "total" in set(g.visitor_type) or not {"domestic", "foreign"} <= set(g.visitor_type):
            continue
        a, b = g[g.visitor_type == "domestic"].iloc[0], g[g.visitor_type == "foreign"].iloc[0]
        if a.source_url != b.source_url:
            continue
        rec = a.to_dict()
        rec.update(visitor_type="total", visitors=int(a.visitors + b.visitors), figures_found=0,
                   lowest=int(a.visitors + b.visitors), highest=int(a.visitors + b.visitors),
                   derived="domestic + foreign from the same page")
        add.append(rec)
    # twelve months add up to a year where no year figure was found (Mata Vaishno Devi 2026 excluded: incomplete)
    sp = pd.concat([sp, pd.DataFrame(add)], ignore_index=True) if add else sp
    sp["_o"] = sp.site.map(order)
    sp = sp.sort_values(["_o", "period_kind", "period", "visitor_type"]).drop(columns="_o")
    sp.to_csv(OUT / "site_period.csv", index=False)

    # ---- season dates
    sd = pd.read_csv(RAW / "char_dham_season_dates.csv", dtype=str, keep_default_na=False)
    sd_rows = []
    for r in sd.to_dict("records"):
        state, dists = SITES[r["site"]][0], SITES[r["site"]][1]
        sd_rows.append({"site": r["site"], "state": state, "district": "; ".join(dists),
                        "polygon_name": "; ".join(dict.fromkeys(pulse[(state, x)] for x in dists)), "year": r["year"],
                        "opening_date": r["opening_date"], "closing_date": r["closing_date"],
                        "source_url": r["source_url"], "note": r["note"]})
    seas = counts[(counts.period_kind == "season") & counts.site.isin(["Amarnath Yatra", "Sabarimala"])
                  & ~counts.note.str.contains("not sourced")]
    for (site, ps), g in seas.groupby(["site", "period_start"], sort=False):
        c = g.sort_values("period_end").iloc[-1]
        if c.visitors == 0:
            continue
        sd_rows.append({"site": site, "state": c.state, "district": c.district, "polygon_name": c.polygon_name,
                        "year": ps[:4], "opening_date": ps, "closing_date": c.period_end, "source_url": c.source_url,
                        "note": "period of the season-total row in counts.csv (for Sabarimala the closing date is the cut-off of the count)"})
    pd.DataFrame(sd_rows).to_csv(OUT / "season_dates.csv", index=False)

    # ---- checks
    checks = []

    def add_check(site, what, period, parts, stated, src, remark=""):
        diff = parts - stated
        checks.append({"site": site, "check": what, "period": period, "figure_here": int(parts), "compared_with": int(stated),
                       "difference": int(diff), "difference_pct": round(100 * diff / stated, 2) if stated else "",
                       "compared_with_source": src, "remark": remark})

    tot = counts[counts.visitor_type == "total"]
    # (1) months against each stated year total and each stated year-to-date figure
    for site, g in site_month.groupby("site") if len(site_month) else []:
        mv = {(r.year, r.month): r.visitors for r in g.itertuples()}
        cov = {(r.year, r.month): r.days_covered for r in g.itertuples()}
        st = tot[(tot.site == site) & tot.period_kind.isin(["year", "cumulative_to_date", "other"])]
        for r in st.itertuples():
            if r.publisher.startswith("Tirumala Tirupati Devasthanams, TTD News"):
                continue  # our own sums
            s, e = dt.date.fromisoformat(r.period_start), dt.date.fromisoformat(r.period_end)
            if s.day != 1 or s.year != e.year:
                continue
            whole = e.day == calendar.monthrange(e.year, e.month)[1]
            if site == "Tirumala (TTD)" and not daily.empty:
                dsel = daily[(daily.date >= s) & (daily.date <= e)]
                n_days = (e - s).days + 1
                add_check(site, "daily bulletins summed against a stated total", f"{s} to {e}", dsel.pilgrims.sum(), r.visitors,
                          r.source_url, f"{len(dsel)} of {n_days} days have a bulletin" + ("; stated total is rounded" if r.visitors % 1000 == 0 else ""))
                continue
            if not whole:
                continue
            keys = [(s.year, m) for m in range(s.month, e.month + 1)]
            if not all(k in mv for k in keys):
                continue
            add_check(site, "months summed against a stated total", f"{s} to {e}", sum(mv[k] for k in keys), r.visitors, r.source_url,
                      "stated total is rounded" if r.visitors % 1000 == 0 else "")
    # (2) Tirumala: daily sums against each monthly figure quoted from the executive officer
    if not daily.empty:
        st = tot[(tot.site == "Tirumala (TTD)") & (tot.period_kind == "month")
                 & ~tot.publisher.str.startswith("Tirumala Tirupati Devasthanams, TTD News")]
        for r in st.itertuples():
            s, e = dt.date.fromisoformat(r.period_start), dt.date.fromisoformat(r.period_end)
            dsel = daily[(daily.date >= s) & (daily.date <= e)]
            add_check("Tirumala (TTD)", "daily bulletins summed against a stated month", r.period_start[:7], dsel.pilgrims.sum(),
                      r.visitors, r.source_url, f"{len(dsel)} of {(e - s).days + 1} days have a bulletin; stated figure is rounded")
    # (3) Char Dham: shrine season figures against a stated combined total from the same page
    cd = tot[tot.site.isin(["Kedarnath", "Badrinath", "Gangotri", "Yamunotri", "Hemkund Sahib", "Char Dham total"])
             & (tot.period_kind == "season")]
    for url, g in cd.groupby("source_url"):
        if "Char Dham total" not in set(g.site):
            continue
        for yr, gy in g.groupby(g.period_end.str[:4]):
            t = gy[gy.site == "Char Dham total"]
            parts = gy[gy.site != "Char Dham total"].drop_duplicates("site")
            if len(t) != 1 or not {"Kedarnath", "Badrinath", "Gangotri", "Yamunotri"} <= set(parts.site):
                continue
            four = parts[parts.site != "Hemkund Sahib"].visitors.sum()
            five = parts.visitors.sum()
            use, lab = (five, "five shrines") if len(parts) == 5 and abs(five - t.visitors.iloc[0]) <= abs(four - t.visitors.iloc[0]) else (four, "four shrines")
            add_check("Char Dham total", f"shrine season totals ({lab}) against the combined total on the same page", yr, use,
                      t.visitors.iloc[0], url)
    # (3b) a month taken from an official page against the same month quoted in the press
    mon = tot[(tot.period_kind == "month") & (tot.site != "Tirumala (TTD)")]
    for (site, ps), g in mon.groupby(["site", "period_start"], sort=False):
        off = g[g.basis == OFFICIAL]
        if len(off) != 1:
            continue
        for r in g[g.basis != OFFICIAL].itertuples():
            add_check(site, "month on the official page against the same month quoted elsewhere", ps[:7], off.visitors.iloc[0],
                      r.visitors, r.source_url, ("the other figure is rounded; " if r.visitors % 1000 == 0 else "") + r.basis)
    # (4) the earlier table in data/mass_gatherings
    old_path = ROOT / "data" / "mass_gatherings" / "pilgrim_counts.csv"
    if old_path.exists():
        old = pd.read_csv(old_path)
        alias = {"Tirumala (TTD)": "Tirumala (TTD)", "Mata Vaishno Devi": "Mata Vaishno Devi", "Amarnath Yatra": "Amarnath Yatra",
                 "Statue of Unity": "Statue of Unity"}
        for s in ("Kedarnath", "Badrinath", "Gangotri", "Yamunotri", "Hemkund Sahib"):
            alias[s] = s
        best = sp[(sp.visitor_type == "total") & sp.period_kind.isin(["year", "season"])]
        for r in old[old.month.isna() & old.visitors.notna() & old.site.isin(alias)].itertuples():
            b = best[(best.site == alias[r.site]) & (best.period == str(int(r.year)))]
            if len(b):
                add_check(alias[r.site], "figure chosen here against the earlier table (data/mass_gatherings)", str(int(r.year)),
                          b.visitors.iloc[0], r.visitors, r.source_url, f"here: {b.basis.iloc[0]}; earlier table: {r.basis}")
    checks = pd.DataFrame(checks)
    checks.to_csv(OUT / "checks.csv", index=False)

    # ---- sites
    poly = polygon_check(pulse)
    poly_map = {s: v for s, _, _, v in poly}
    s_rows = []
    for site, (state, dists, pos, season, judgement) in SITES.items():
        c = counts[counts.site == site]
        if c.empty:
            continue
        isc = c.basis.isin([OFFICIAL, PRESS, THIRD])
        full = c[isc & c.period_kind.isin(["year", "season", "financial_year"]) & (c.visitor_type.isin(["total", "vehicles", "domestic"]))]
        yrs = sorted({int(x[:4]) for x in full.period_start})
        sm = site_month[site_month.site == site] if len(site_month) else site_month
        if len(sm):
            per_year = sm.groupby("year").month.nunique()
            yrs = sorted(set(yrs) | {int(y) for y, n in per_year.items() if n == 12})
        kinds = c.period_kind.value_counts()
        finest = ("day" if site == "Tirumala (TTD)" else "month" if len(sm) >= 12 else
                  "season or year, with dated running totals inside some seasons" if kinds.get("cumulative_to_date", 0) >= 5 and kinds.get("season", 0)
                  else "month (a few months only)" if len(sm) else "season" if kinds.get("season", 0) else
                  "financial year" if kinds.get("financial_year", 0) else "year" if kinds.get("year", 0) else "scattered figures")
        s_rows.append({
            "site": site, "state": state, "district": "; ".join(dists),
            "polygon_name": "; ".join(dict.fromkeys(pulse[(state, x)] for x in dists)),
            "season_months": season, "finest_period": finest,
            "months_with_a_figure": len(sm), "first_full_year": yrs[0] if yrs else "", "last_full_year": yrs[-1] if yrs else "",
            "full_years_or_seasons": len(yrs), "rows_in_counts": len(c),
            "rows_that_are_counts": int(isc.sum()), "rows_that_are_estimates": int((~isc).sum()),
            "position_check": poly_map.get(site, ""), "reliability": judgement})
    sites = pd.DataFrame(s_rows)
    sites.to_csv(OUT / "sites.csv", index=False)

    # ---- report to the screen
    print(f"counts.csv: {len(counts)} rows, {counts.site.nunique()} sites ({len(outside)} rows wholly outside 2018 to Nov 2026 left out)")
    print(f"  by basis: {counts.basis.value_counts().to_dict()}")
    print(f"  by period: {counts.period_kind.value_counts().to_dict()}")
    print(f"  by how seen: {counts.seen.value_counts().to_dict()}")
    print(f"  rows without an address: {(counts.source_url == '').sum()}; districts not matched to a Pulse label: 0 (checked on every row)")
    print(f"Uttarakhand tables: {uk_checked} printed rows checked, Indian + Foreign = Total in all; {len(uk_rows)} kept from 2018")
    if not daily.empty:
        w = daily[(daily.date >= FIRST) & (daily.date <= LAST)]
        days = (LAST - FIRST).days + 1
        print(f"Tirumala: {len(bulletins)} listed posts, {len(w)} of {days} days from {FIRST} to {LAST} have a full-day figure; "
              f"{int((w['flags'] != '').sum())} flagged; part-day posts {int((bulletins.kind == 'part_day').sum())}; "
              f"posts not read as a count {int((bulletins.kind == 'other').sum())}")
    print(f"site_month.csv: {len(site_month)} rows; site_period.csv: {len(sp)} rows; checks.csv: {len(checks)} rows")
    bad = [p for p in poly if p[3].startswith("OUTSIDE")]
    print(f"position check: {sum(1 for p in poly if p[3] == 'inside')} sites inside their polygon, {len(bad)} outside: {bad}")
    if bad:
        fail("a site lies outside the polygon of its district")


if __name__ == "__main__":
    main()
