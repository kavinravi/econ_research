"""Build the election calendar from the saved Wikipedia pages (no network).

Polling and counting dates come from each election page's schedule table (infobox when there is
no table). The announcement date, which starts the Model Code of Conduct, comes from the schedule
table or the sentence that reports the announcement. `raw/manual_dates.csv` supplies the dates the
pages state only in a citation or caption; every such row quotes the saved file it was read from.
"""

import re
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

from predictors import state_key

FOLDER = Path(__file__).resolve().parents[1] / "data" / "elections"
RAW = FOLDER / "raw"
WIKI = "https://en.wikipedia.org/wiki/"
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
TOKEN = re.compile(
    rf"\b(\d{{2}})/(\d{{2}})/(\d{{4}})\b"  # 06/04/2021
    rf"|\b({MONTH})\.? (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? (\d{{4}})\b)?"  # April 11, 2019
    rf"|\b(\d{{1,2}})(?:st|nd|rd|th)?\b(?: ({MONTH})\b)?(?:,? (\d{{4}})\b)?"  # 9 [December] [2017]
)
LINK = re.compile(r"[\s,;&–-]*(?:and|to)?[\s,;&–-]*")  # what may separate '9' from '14 December'
POLL = re.compile(r"(date of poll(ing)?|polling)", re.I)
COUNT = re.compile(r"(date of )?counting( of votes)?", re.I)
ANNOUNCE = re.compile(r"date of announcement", re.I)
NATIONAL = {2019: "2019_Indian_general_election", 2024: "2024_Indian_general_election"}


def dates_in(text, year):
    """Dates in reading order from text such as '9 and 14 December 2017', 'Jan 4, 2017' or '13 November'."""
    found = []
    for m in TOKEN.finditer(text.lower()):
        d1, m1, y1, m2, d2, y2, d3, m3, y3 = m.groups()
        day, month, yr = (d1, int(m1), y1) if d1 else (d2, m2, y2) if d2 else (d3, m3, y3)
        found.append([int(day), month, yr and int(yr), m.start(), m.end()])
    out, carry = [], (None, None, None)
    for day, month, yr, start, end in reversed(found):
        if month is None:  # a bare day number borrows the month of the date it is listed with
            if carry[0] is None or not LINK.fullmatch(text[end : carry[2]]):
                continue
            month, yr = carry[0], yr or carry[1]
        elif yr is None and carry[1] and LINK.fullmatch(text[end : carry[2]]):
            yr = carry[1]
        carry = (month, yr, start)
        number = month if isinstance(month, int) else MONTHS.index(month[:3]) + 1
        out.append(pd.Timestamp(yr or year, number, day))
    return out[::-1]


def page(name):
    soup = BeautifulSoup((RAW / name).read_text(errors="replace"), "lxml")
    for tag in soup(["style"]):
        tag.decompose()
    return soup


def squeeze(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def labelled(soup, label, year):
    """Dates in the first table row whose label cell matches, e.g. 'Date of poll'."""
    for row in soup.find_all("tr"):
        cells = [" ".join(c.get_text(" ", strip=True).split()) for c in row.find_all(["th", "td"])]
        for i, cell in enumerate(cells):
            if label.fullmatch(cell) and (found := dates_in(" ; ".join(cells[i + 1 :]), year)):
                return found
    return []


def announced(soup, year, first_poll):
    """Date on which the page says the schedule or dates were announced, within 120 days before polling."""
    candidates = labelled(soup, ANNOUNCE, year)
    text = " ".join(soup.get_text(" ").split())
    date = rf"(?:\d{{1,2}} {MONTH}|{MONTH} \d{{1,2}})(?:,? \d{{4}})?"
    told = rf"(.{{0,60}}announc\w*[^.;\d]{{0,90}}? on )({date})|On ({date}),? (?:the )?Election Commission of India (announced[^.]{{0,60}})"
    for m in re.finditer(told, text, re.I):
        context = m[1] or m[4]
        other = r"candidate|list|manifesto|seat|by-?election|bypoll" + (r"|held|oath|result" if m[1] else "")
        if re.search(r"\b(schedule|dates|election)\b", context, re.I) and not re.search(other, context, re.I):
            candidates += dates_in(m[2] or m[3], year)
    for found in candidates:
        if 0 < (first_poll - found).days <= 120:
            return found
    return pd.NaT


def assembly():
    manual = pd.read_csv(RAW / "manual_dates.csv", parse_dates=["date"])
    for row in manual.itertuples():  # every hand-entered date quotes the saved file it was read from
        assert squeeze(row.quote) in squeeze(page(row.raw_file).get_text(" ")), (row.election, row.field)
    manual = manual.set_index(["election", "field"])
    rows = []
    for path in sorted(RAW.glob("wikipedia_20*_Legislative_Assembly_election.html")):
        title = path.stem.removeprefix("wikipedia_")
        key = title.removesuffix("_Legislative_Assembly_election")
        year, name = int(key[:4]), key[5:].replace("_", " ")
        soup = page(path.name)
        for tag in soup.find_all("ol", class_="references") + soup.find_all("sup"):
            tag.decompose()
        counting = min(labelled(soup, COUNT, year), default=pd.NaT)
        if (key, "counting") in manual.index:
            assert pd.isna(counting)
            counting = manual.date[key, "counting"]
        polls = labelled(soup, POLL, year)
        if not polls:  # no schedule table: the infobox prints the polling dates between the links to neighbours
            box = " ".join(soup.find("table", class_="infobox").get_text(" ", strip=True).split())
            polls = dates_in(re.sub(r"\(.*?\)", "", re.search(r"← \d{4} (.*?) \d{4} →", box)[1]), year)
        polls = [d for d in polls if pd.isna(counting) or d <= counting]  # drops deferred seats polled later
        assert polls and all(d.year == year for d in polls), key
        start = announced(soup, year, min(polls))
        if (key, "announced") in manual.index:
            assert pd.isna(start) or start == manual.date[key, "announced"], (key, start)
            start = manual.date[key, "announced"]
        source = manual.raw_file.get((key, "announced"), path.name)
        rows.append({
            "state": state_key(name), "year": year, "announced_date": start, "first_poll_date": min(polls),
            "last_poll_date": max(polls), "counting_date": counting, "polling_days": len(set(polls)),
            "announced_note": manual.note.get((key, "announced"), ""),
            "announced_source_file": "elections/raw/" + source, "source_url": WIKI + title,
        })
    out = pd.DataFrame(rows)
    assert not out.duplicated(["state", "year"]).any()
    assert (out.announced_date.isna() | (out.announced_date < out.first_poll_date)).all()
    assert (out.counting_date.isna() | (out.counting_date > out.last_poll_date)).all()
    return out.sort_values(["first_poll_date", "state"], ignore_index=True)


def lok_sabha():
    phases, windows = [], []
    for year, title in NATIONAL.items():
        soup = page(f"wikipedia_{title}.html")
        for tag in soup.find_all("sup"):
            tag.decompose()
        text = " ".join(soup.get_text(" ").split())
        start = dates_in(re.search(r"schedule[^.]*?announced[^.]*? on (\d+ \w+ \d{4})", text)[1], year)[0]
        count = dates_in(re.search(r"Votes were counted and the result was declared on (\d+ \w+)", text)[1], year)[0]
        windows.append({"year": year, "announced_date": start, "counting_date": count, "source_url": WIKI + title})
        table = next(t for t in soup.find_all("table") if "Election dates" in t.get_text() and "Phase 7" in t.get_text())
        grid = [[" ".join(c.get_text(" ", strip=True).split()) for c in tr.find_all(["th", "td"])] for tr in table.find_all("tr")]
        days = [dates_in(cell, year)[0] for cell in grid[2]]
        assert len(days) == 7 and grid[1][0] == "Phase 1"
        for name, total, *seats in grid[3:]:
            if name.lower().startswith(("total", "constituencies")):  # totals and the result date follow the last state
                break
            assert len(seats) == 7, name
            for phase, (day, n) in enumerate(zip(days, seats), 1):
                if n:
                    phases.append({"state": state_key(name), "source_state": name, "year": year, "phase": phase,
                                   "poll_date": day, "constituencies_as_printed": n, "source_url": WIKI + title})
    return pd.DataFrame(phases), pd.DataFrame(windows)


def quarter_of(date):
    return date.year, date.quarter


def state_quarter(elections, phases, windows):
    pulse = pd.read_csv(FOLDER.parent / "phonepe_pulse" / "state_quarter.csv.gz", usecols=["state", "year", "quarter"])
    assert set(elections.state) <= set(pulse.state) and set(phases.state) <= set(pulse.state)
    out = pulse.drop_duplicates().sort_values(["state", "year", "quarter"], ignore_index=True)
    index = pd.MultiIndex.from_frame(out)
    flags = pd.DataFrame(0, index=index, columns=["assembly_poll_quarter", "assembly_pre_quarter", "lok_sabha_poll_quarter"])
    code_days = {}  # state -> set of days under the Model Code of Conduct, by cause
    for e in elections.itertuples():
        polled = {quarter_of(d) for d in pd.date_range(e.first_poll_date, e.last_poll_date)}
        before = quarter_of(e.first_poll_date - pd.offsets.QuarterBegin(startingMonth=1) - pd.Timedelta(days=1))
        for column, quarters in [("assembly_poll_quarter", polled), ("assembly_pre_quarter", {before} - polled)]:
            for q in quarters:
                if (e.state, *q) in flags.index:
                    flags.loc[(e.state, *q), column] = 1
        if pd.notna(e.announced_date):
            end = e.counting_date if pd.notna(e.counting_date) else e.last_poll_date
            code_days.setdefault((e.state, "assembly"), set()).update(pd.date_range(e.announced_date, end))
    national = set()
    for w in windows.itertuples():
        national.update(pd.date_range(w.announced_date, w.counting_date))
    for p in phases.itertuples():
        flags.loc[(p.state, *quarter_of(p.poll_date)), "lok_sabha_poll_quarter"] = 1
    # Ladakh voted as a Jammu and Kashmir constituency in 2019; it has its own row from 2024.
    flags.loc[("ladakh", 2019, 2), "lok_sabha_poll_quarter"] = 1
    assert flags.groupby(level=[1, 2]).lok_sabha_poll_quarter.sum().isin([0, 36]).all()

    def days(group, state, year, quarter):
        return sum(d.year == year and d.quarter == quarter for d in group(state))

    out["assembly_poll_quarter"] = flags.assembly_poll_quarter.to_numpy()
    out["assembly_pre_quarter"] = flags.assembly_pre_quarter.to_numpy()
    out["lok_sabha_poll_quarter"] = flags.lok_sabha_poll_quarter.to_numpy()
    own = lambda s: code_days.get((s, "assembly"), set())
    out["mcc_assembly_days_in_quarter"] = [days(own, *k) for k in index]
    out["mcc_days_in_quarter"] = [days(lambda s: own(s) | national, *k) for k in index]
    assert out.mcc_days_in_quarter.between(0, 92).all() and len(out) == 36 * 35
    return out


def main():
    elections = assembly()
    phases, windows = lok_sabha()
    panel = state_quarter(elections, phases, windows)
    assert not phases.duplicated(["source_state", "year", "phase"]).any()
    elections.to_csv(FOLDER / "assembly_elections.csv", index=False)
    phases.sort_values(["year", "state", "source_state", "phase"]).to_csv(FOLDER / "lok_sabha_phases.csv", index=False)
    windows.to_csv(FOLDER / "lok_sabha_windows.csv", index=False)
    panel.to_csv(FOLDER / "state_quarter.csv", index=False)
    print(len(elections), "assembly elections;", elections.announced_date.isna().sum(), "without announcement date;",
          elections.counting_date.isna().sum(), "without counting date")
    print(len(phases), "Lok Sabha state-phase rows;", len(panel), "state-quarters;",
          int(panel.assembly_poll_quarter.sum()), "assembly polling quarters")


if __name__ == "__main__":
    main()
