"""FASTag toll transactions per plaza, district, month and quarter, from the files `fetch_fastag_tolls.py` saves.

Reading the reports. Each monthly report of the Indian Highways Management Company is a table printed to PDF
(Excel workbooks as well from April 2026): one row per toll plaza with its name, the highway authority's
project unit (PIU) and regional office (RO), and the number and rupee amount of FASTag transactions for six
vehicle classes and in total. A zero is printed as a dash. The workbook is used where there is one, and the PDF
of the same month is read as a check. The reports print no grand total, so a month is checked three ways: every
row's classes must add up to its total, PDF and workbook must agree, and financial-year sums are set beside
the all-India figures on the page that lists the reports (`checks_month.csv`, `checks_financial_year.csv`).

Which rows are one plaza. The reports carry no plaza code. A plaza is a name (case and spacing ignored) and,
where one month lists the same name more than once, the rows that share a project unit or a regional office
(one plaza is listed twice in the month its office changes; two plazas with the same name sit under different
offices altogether). `plaza_id` is that name plus a number when the name stands for more than one plaza.

Where a plaza is. Coordinates come from open lists, matched on the plaza's name, in this order: the highway
authority's own toll information system as it stood on 1 March 2022 (a public mirror); toll booths that
OpenStreetMap names; and, a plaza being usually called after the village beside it, OpenStreetMap settlements
within 5 km of a mapped toll booth (the booth's position is used). Same name first, then a close spelling,
and last of all one word of the plaza's name. A match is kept only if the point lies within `FAR_KM` of
another located plaza of the same project unit (or, for a same-name match, of the same regional office), and
a settlement name found beside two different plazas is not used. `plazas.csv` says for each plaza which list
and which kind of match placed it. The point is then put in a district polygon exactly as
`prepare_osm_lodging.py` does. Plazas not found keep an empty district.

Run as `python -I prepare_fastag_tolls.py` from `analysis/`: the script adds its own folder to the import
path, so nothing is loaded from beside the downloaded files.
"""

import difflib
import io
import json
import pathlib
import re
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import numpy as np
import openpyxl
import pandas as pd
import pymupdf
import shapely
from bs4 import BeautifulSoup
from prepare_district_crosswalk import FOLDER as BOUNDARIES
from prepare_district_crosswalk import load
from prepare_ookla_speedtest import holder
from prepare_pulse import DATA

FOLDER = DATA / "fastag_tolls"
CLASSES = ["car_jeep", "lcv", "bus_truck", "axle_3", "axle_4_6", "osv", "total"]
NUMBERS = [f"{c}_{k}" for c in CLASSES for k in ("cnt", "amt")]
MONTHS = {name: i + 1 for i, name in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
NUMBER = re.compile(r"^(-|-?[\d,]+(\.\d+)?)$")
FAR_KM = 150          # a matched point further than this from its office's other plazas is not believed
COMMON = {"road", "village", "main", "bypass", "phase", "entry", "exit", "expressway", "bridge", "elevated", "north", "south", "section",
          "border", "nagar", "junction", "highway", "check", "barrier", "state", "national", "tollway", "tollways", "project", "infra", "infrastructure"}
SHARP = 0.03          # a month is flagged when more than this share of plazas is new or gone against the month before


def number(text):
    text = str(text).replace(",", "").strip()
    return 0.0 if text in ("-", "", "None") else float(text)


def pdf_table(data):
    """Rows of one PDF report, the rows that could not be read, and the month its title names."""
    document = pymupdf.open(stream=data, filetype="pdf")
    rows, unread, title, centres = [], [], None, None
    for page in document:
        words = sorted(page.get_text("words"), key=lambda w: ((w[1] + w[3]) / 2, w[0]))
        lines, top = [], None
        for w in words:          # words of one printed row share a height
            y = (w[1] + w[3]) / 2
            if top is None or y - top > 2.0:
                lines.append([])
                top = y
            lines[-1].append(w)
        for line in lines:
            line.sort(key=lambda w: w[0])
            text = " ".join(w[4] for w in line)
            if "PLAZA_NAME" in text:
                at = {w[4]: (w[0] + w[2]) / 2 for w in line}
                centres = [at["PLAZA_NAME"], at["PIU"], at["RO"]]
                continue
            if text.startswith("VC Wise"):
                title = text
                continue
            tail, head = line[-14:], line[:-14]
            if len(tail) < 14 or not all(NUMBER.match(w[4]) for w in tail) or not head or centres is None:
                unread.append(text)
                continue
            cells = [[head[0]]]          # a cell is its own run of text; two cells never sit closer than a space
            for a, b in zip(head, head[1:]):
                if (a[5], a[6]) != (b[5], b[6]) or b[0] - a[2] > 2.5:
                    cells.append([])
                cells[-1].append(b)
            texts = ["", "", ""]
            for cell in cells:          # name, project unit and regional office are centred under their headings
                middle = (cell[0][0] + cell[-1][2]) / 2
                column = int(np.argmin([abs(middle - c) for c in centres]))
                texts[column] = (texts[column] + " " + " ".join(w[4] for w in cell)).strip()
            rows.append(texts + [number(w[4]) for w in tail])
    return pd.DataFrame(rows, columns=["plaza_name", "piu", "ro"] + NUMBERS), unread, title


def workbook_table(path):
    sheet = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = [r for r in sheet.iter_rows(values_only=True)]
    start = next(i for i, r in enumerate(rows) if "PLAZA_NAME" in [str(c).strip().upper() for c in r])
    names = []
    for cell in rows[start]:
        label = str(cell).strip().upper().replace("-", "_")
        kind = "cnt" if label.endswith("CNT") else "amt" if label.endswith("AMT") else None
        group = ("car_jeep" if "CAR" in label else "lcv" if "LCV" in label else "bus_truck" if "BUS" in label else
                 "axle_3" if "AXLE" in label and "3" in label and "4" not in label else "axle_4_6" if "AXLE" in label else
                 "osv" if "OSV" in label else "total" if "TOTAL" in label else None)
        names.append(f"{group}_{kind}" if group and kind else {"PLAZA_NAME": "plaza_name", "PIU": "piu", "RO": "ro"}.get(label, label))
    frame = pd.DataFrame(rows[start + 1:], columns=names)
    frame = frame[frame.plaza_name.notna()]
    for column in NUMBERS:
        if column in frame:
            frame[column] = frame[column].map(number)
    for kind in ("cnt", "amt"):          # a workbook without the total columns gets the sum of its classes
        if f"total_{kind}" not in frame:
            frame[f"total_{kind}"] = frame[[f"{c}_{kind}" for c in CLASSES[:-1]]].sum(axis=1)
    for column in ("piu", "ro"):
        frame[column] = frame[column].map(lambda v: "" if v is None or str(v).strip() in ("0", "None") else str(v).strip())
    frame["plaza_name"] = frame.plaza_name.astype(str).str.strip()
    return frame[["plaza_name", "piu", "ro"] + NUMBERS], str(rows[0][0])


def month_named(text):
    found = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s_-]+(20\d\d)\b", str(text).lower())
    return (int(found.group(2)), MONTHS[found.group(1)]) if found else None


def read_reports():
    """Every plaza row of every month, and one line of checks per month."""
    listing = pd.read_csv(FOLDER / "report_files.csv")
    listing = listing[listing.series.eq("plaza")]
    tables = {}          # (year, month, format) -> (frame, unread rows, source file)
    for f in listing.itertuples():
        path = FOLDER / f.file
        if f.format == "zip":
            archive = zipfile.ZipFile(path)
            for member in sorted(archive.namelist()):
                when = month_named(member)
                assert when and when[0] == f.year, member
                frame, unread, title = pdf_table(archive.read(member))
                assert title is None or month_named(title) in (None, when), (member, title)
                tables[when + ("pdf",)] = (frame, unread, f"fastag_tolls/{f.file}:{member}")
        elif f.format == "pdf":
            frame, unread, title = pdf_table(path.read_bytes())
            assert month_named(title) in (None, (f.year, int(f.month))), (f.file, title)
            tables[(f.year, int(f.month), "pdf")] = (frame, unread, f"fastag_tolls/{f.file}")
        else:
            frame, title = workbook_table(path)
            assert month_named(title) in (None, (f.year, int(f.month))), (f.file, title)
            tables[(f.year, int(f.month), "xlsx")] = (frame, [], f"fastag_tolls/{f.file}")
    months, checks = [], []
    for year, month in sorted({key[:2] for key in tables}):
        pdf, book = tables.get((year, month, "pdf")), tables.get((year, month, "xlsx"))
        frame, unread, source = book or pdf
        counts = frame[[f"{c}_cnt" for c in CLASSES[:-1]]].sum(axis=1)
        amounts = frame[[f"{c}_amt" for c in CLASSES[:-1]]].sum(axis=1)
        check = {"year": year, "month": month, "source_file": source, "rows": len(frame), "rows_unread": len(unread),
                 "transactions": int(frame.total_cnt.sum()), "amount": round(frame.total_amt.sum(), 2),
                 "rows_classes_not_adding_to_total_count": int((counts != frame.total_cnt).sum()),
                 "rows_classes_not_adding_to_total_amount": int(((amounts - frame.total_amt).abs() > 5).sum()),
                 "total_printed_in_report": "none printed"}
        if book and pdf:          # the PDF is the same table printed earlier: say how far the two are apart
            check.update(other_file=pdf[2], other_rows=len(pdf[0]), other_rows_unread=len(pdf[1]),
                         other_transactions=int(pdf[0].total_cnt.sum()))
        checks.append(check)
        months.append(frame.assign(year=year, month=month, source_file=source))
    return pd.concat(months, ignore_index=True), pd.DataFrame(checks)


def tidy(text):
    return re.sub(r"\s+", " ", str(text)).strip().lower()


def core(name):
    """A plaza name without the words every plaza name has, for comparing spellings."""
    name = re.sub(r"[^a-z0-9() ]", " ", tidy(name))
    name = re.sub(r"^ *(l t|gmr|jatl|idtl|ivrcl|irb)\b", " ", name)          # the operating company in front of the place
    name = re.sub(r"\b(tollplaza|tollways?|toll|fee|plaza|paza|plz|pl|tp|mlff|limited|ltd|nh ?\d+[a-z]?|km ?\d+|ch ?\d+ \d+)\b", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def forms(name):
    """Spellings to look a name up by: all of it, the part outside brackets, the part inside; spaces dropped."""
    whole = core(name)
    parts = [re.sub(r"[()]", " ", whole), re.sub(r"\([^)]*\)?", " ", whole), " ".join(re.findall(r"\(([^)]*)", whole))]
    return list(dict.fromkeys(f.replace(" ", "") for f in parts if len(f.replace(" ", "")) >= 4))


def identify(rows):
    """Give every printed row a `plaza_id`: its name, kept apart from a namesake elsewhere and joined to its respellings."""
    rows = rows.copy()
    for column in ("piu", "ro"):
        rows[column] = rows[column].fillna("").astype(str).str.strip().replace({"-": "", "nan": "", "0": ""})
    rows["ym"] = rows.year * 12 + rows.month - 1
    rows["key"] = rows.plaza_name.map(tidy)

    # two plazas with one name: listed together under offices that have nothing in common, in three months or more
    together = {}
    for (key, ym), group in rows[rows.duplicated(["key", "ym"], keep=False)].groupby(["key", "ym"]):
        offices = sorted(set(zip(group.piu, group.ro)))
        for i, a in enumerate(offices):
            for b in offices[i + 1:]:
                if a[0] and b[0] and a[1] and b[1] and a[0] != b[0] and a[1] != b[1]:
                    together.setdefault(key, set()).add(ym)
    for key in [k for k, months in together.items() if len(months) >= 3]:
        mine = rows[rows.key.eq(key)]
        groups = []          # sets of offices that share a project unit or a regional office
        for piu, ro in sorted(set(zip(mine.piu, mine.ro)) - {("", "")}, key=lambda o: -len(mine[mine.piu.eq(o[0]) & mine.ro.eq(o[1])])):
            hit = [g for g in groups if any((piu and piu == p) or (ro and ro == r) for p, r in g)]
            merged = set().union({(piu, ro)}, *hit)
            groups = [g for g in groups if g not in hit] + [merged]
        for index, row in mine.iterrows():
            at = [i for i, g in enumerate(groups) if (row.piu, row.ro) in g]
            if not at:          # no office printed: the namesake that has no other row this month
                there = set(zip(mine[mine.ym.eq(row.ym)].piu, mine[mine.ym.eq(row.ym)].ro))
                at = [i for i, g in enumerate(groups) if not g & there] or [0]
            if at[0]:
                rows.loc[index, "key"] = f"{key} #{at[0] + 1}"

    # one plaza respelt: a name stops, a like name under the same office starts then (or was already taking over)
    first, last = rows.groupby("key").ym.min(), rows.groupby("key").ym.max()
    ordered = rows.sort_values("ym").groupby("key")
    begin, end = ordered.first(), ordered.last()
    final = rows.ym.max()
    links = []
    for a in last.index[last.lt(final)]:
        for b in first.index[first.between(last[a], last[a] + 2)]:
            if a == b or last[b] <= last[a]:
                continue
            same_office = (end.piu[a] and end.piu[a] == begin.piu[b]) or (end.ro[a] and end.ro[a] == begin.ro[b])
            if first[b] == last[a] and end.total_cnt[a] > 0.05 * begin.total_cnt[b]:
                continue          # both busy in the same month: two plazas
            ca, cb = core(a), core(b)
            score = difflib.SequenceMatcher(None, ca, cb).ratio()
            if same_office and (score >= 0.75 or (len(cb) >= 12 and ca.startswith(cb))):
                links.append((score, a, b))
    parent = {}
    find = lambda k: k if parent.get(k, k) == k else find(parent[k])
    used_a, used_b = set(), set()
    for score, a, b in sorted(links, reverse=True):
        if a not in used_a and b not in used_b:
            used_a.add(a)
            used_b.add(b)
            parent[find(a)] = find(b)
    rows["chain"] = rows.key.map(find)
    longest = rows.groupby(["chain", "key"]).ym.nunique().reset_index().sort_values(["chain", "ym", "key"], ascending=[True, False, True])
    label = longest.drop_duplicates("chain").set_index("chain").key
    rows["plaza_id"] = rows.chain.map(label)
    return rows.drop(columns=["key", "chain"]), len(used_a)


def kilometres(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(h))


def mapped_points():
    """Named points with coordinates: the highway authority's list, toll booths OpenStreetMap names, settlements beside a booth."""
    official = pd.read_csv(FOLDER / "raw" / "nhai_tis_mirror" / "tolls-with-metadata_2022-03-01.csv")
    swapped = official.lat.gt(40) & official.lon.lt(40)          # a few rows carry longitude under latitude
    official.loc[swapped, ["lat", "lon"]] = official.loc[swapped, ["lon", "lat"]].to_numpy()
    points = [("nhai_tis_2022", str(name), lat, lon) for name, lat, lon in zip(official.name, official.lat, official.lon)]
    read = lambda name: json.loads((FOLDER / "raw" / "osm" / name).read_text())["elements"]
    called = lambda tags: list(dict.fromkeys(tags.get(k) for k in ("name", "name:en", "alt_name", "official_name", "int_name") if tags.get(k)))
    booths = []
    for e in read("india_toll_booths_overpass.json"):
        where = e if e["type"] == "node" else e.get("center")
        if where and "lat" in where:
            booths.append((where["lat"], where["lon"]))
            points += [("osm_toll_booth", name, where["lat"], where["lon"]) for name in called(e.get("tags", {}))]
    booths = np.array(booths)
    places = [(name, e["lat"], e["lon"]) for e in read("india_places_near_toll_booths_overpass.json") for name in called(e["tags"])]
    nearest = shapely.STRtree(shapely.points(booths[:, 1], booths[:, 0])).nearest(shapely.points([p[2] for p in places], [p[1] for p in places]))
    points += [("osm_place_near_booth", name, *booths[b]) for (name, lat, lon), b in zip(places, nearest)          # the booth's position, not the settlement's
               if kilometres(lat, lon, *booths[b]) <= 5.5]
    return pd.DataFrame(points, columns=["source", "name", "lat", "lon"])


def locate(plazas, points):
    """For each plaza the first believable named point: latitude, longitude, location_source, match_kind, matched_name, match_score."""
    index, initial = {}, {}
    for i, name in enumerate(points.name):
        for form in forms(name):
            index.setdefault(form, []).append(i)
    for form in index:
        initial.setdefault(form[0], []).append(form)
    rank = {"nhai_tis_2022": 0, "osm_toll_booth": 1, "osm_place_near_booth": 4}
    place = points.source.eq("osm_place_near_booth").to_numpy()
    lats, lons = points.lat.to_numpy(), points.lon.to_numpy()
    candidates = {}          # per plaza (tier, score, point): tiers 0-1 same name, 2-3 close spelling, 4-6 settlement beside a booth
    for plaza in plazas.itertuples():
        mine = list(dict.fromkeys(f for name in plaza.names for f in forms(name)))
        found = [(rank[points.source[i]], 1.0, i) for f in mine for i in index.get(f, [])]
        for f in mine:
            if len(f) >= 5:
                for close in difflib.get_close_matches(f, initial.get(f[0], []), n=4, cutoff=0.88):
                    score = round(difflib.SequenceMatcher(None, f, close).ratio(), 3)
                    found += [(5 if place[i] else 2 + rank[points.source[i]], score, i) for i in index[close]
                              if score < 1 and (not place[i] or (score >= 0.9 and len(f) >= 6))]
        words = {w for name in plaza.names for w in re.sub(r"[()]", " ", core(name)).split() if len(w) >= 5 and w not in COMMON} - set(mine)
        found += [(6, 1.0, i) for w in sorted(words) for i in index.get(w, []) if place[i]]
        candidates[plaza.plaza_id] = sorted(set(found), key=lambda c: (c[0], -c[1], c[2]))

    def choose(plaza, anchors):
        found = candidates[plaza.plaza_id]
        if not found:
            return None
        others = anchors[anchors.plaza_id.ne(plaza.plaza_id)]
        at = np.array([c[2] for c in found])

        def nearest(frame):
            if not len(frame):
                return None
            return kilometres(lats[at][:, None], lons[at][:, None], frame.lat.to_numpy()[None, :], frame.lon.to_numpy()[None, :]).min(axis=1)

        by_piu, by_ro = nearest(others[others.piu.isin(plaza.pius)]), nearest(others[others.ro.isin(plaza.ros)])
        official = sum(c[0] == 0 for c in found)
        passing = {}
        for n, (tier, score, i) in enumerate(found):
            if by_piu is not None and by_piu[n] <= FAR_KM:
                good = True
            elif by_piu is not None and tier >= 2:          # anything but the same name must sit among its own project unit's plazas
                good = False
            elif by_ro is not None:
                good = by_ro[n] <= FAR_KM
            else:          # nothing to compare with
                good = tier == 0 and official == 1
            if good:
                passing.setdefault(tier, []).append((tier, score, i))
        if not passing:
            return None
        best = passing[min(passing)]
        if best[0][0] >= 4:          # a settlement name found beside two different plazas decides nothing
            la, lo = lats[[c[2] for c in best]], lons[[c[2] for c in best]]
            if kilometres(la[:, None], lo[:, None], la[None, :], lo[None, :]).max() > 10:
                return None
        return max(best, key=lambda c: (c[1], -c[2]))

    def anchors_from(chosen):
        return pd.DataFrame([{"plaza_id": plaza.plaza_id, "piu": piu, "ro": ro, "lat": lats[chosen[plaza.plaza_id][2]], "lon": lons[chosen[plaza.plaza_id][2]]}
                             for plaza in plazas.itertuples() if plaza.plaza_id in chosen for piu, ro in plaza.offices],
                            columns=["plaza_id", "piu", "ro", "lat", "lon"])

    chosen = {k: c[0] for k, c in candidates.items() if sum(x[0] == 0 for x in c) == 1}          # start from single same-name official matches
    for _ in range(2):
        anchors = anchors_from({k: c for k, c in chosen.items() if c[0] <= 3})
        picks = {plaza.plaza_id: choose(plaza, anchors) for plaza in plazas.itertuples()}
        chosen = {k: c for k, c in picks.items() if c}
    kinds = {0: "same_name", 1: "same_name", 2: "close_spelling", 3: "close_spelling", 4: "same_name", 5: "close_spelling", 6: "one_word_of_name"}
    out = pd.DataFrame([{"plaza_id": k, "latitude": lats[i], "longitude": lons[i], "location_source": points.source[i], "match_kind": kinds[tier],
                         "matched_name": points.name[i], "match_score": score} for k, (tier, score, i) in chosen.items()],
                       columns=["plaza_id", "latitude", "longitude", "location_source", "match_kind", "matched_name", "match_score"])
    return plazas.merge(out, on="plaza_id", how="left")


def page_totals():
    """All-India transactions and collection by financial year, as the page that lists the reports gives them."""
    text = BeautifulSoup((FOLDER / "raw" / "etc_transaction_reports.html").read_text(errors="replace"), "lxml").get_text(" ", strip=True)
    found = re.findall(r"FY-(\d\d)-(\d\d)(?:\s*\(([^)]*)\))?\s+([\d,]+)\s+([\d,]+)", text)
    return pd.DataFrame([{"financial_year": f"20{a}-{b}", "page_note": note, "page_transactions": number(lakh) * 1e5, "page_amount": number(crore) * 1e7}
                         for a, b, note, lakh, crore in found])


def main():
    rows, checks = read_reports()
    rows, respelt = identify(rows)
    rows["transactions"] = rows.total_cnt.astype("int64")
    rows["amount"] = rows.total_amt
    print(len(rows), "printed rows,", rows.plaza_id.nunique(), "plazas after joining", respelt, "respellings;", rows.ym.nunique(), "months")

    # one line per plaza, and where it is
    by = rows.sort_values("ym").groupby("plaza_id")
    plazas = by.agg(first_month=("ym", "min"), last_month=("ym", "max"), months_reported=("ym", "nunique"), transactions_total=("transactions", "sum")).reset_index()
    plazas["names"] = plazas.plaza_id.map(by.plaza_name.agg(lambda s: list(dict.fromkeys(s))))
    plazas["offices"] = plazas.plaza_id.map(by.apply(lambda g: list(dict.fromkeys(zip(g.piu, g.ro)))[::-1]))          # latest first
    plazas["pius"] = plazas.offices.map(lambda o: list(dict.fromkeys(p for p, r in o if p)))
    plazas["ros"] = plazas.offices.map(lambda o: list(dict.fromkeys(r for p, r in o if r)))
    points = mapped_points()
    polygons = load()[0].sort_values(["state", "district"], ignore_index=True)
    points["polygon"] = holder(shapely.STRtree(shapely.points(points.lon.to_numpy(), points.lat.to_numpy())), polygons.geometry)[0]
    points = points[points.polygon.ge(0)].reset_index(drop=True)          # drops zero coordinates and booths outside India
    print(points.source.value_counts().to_string())
    plazas = locate(plazas, points)
    spot = plazas.latitude.notna()
    plazas.loc[spot, "polygon"] = holder(shapely.STRtree(shapely.points(plazas.longitude[spot].to_numpy(), plazas.latitude[spot].to_numpy())), polygons.geometry)[0]
    assert plazas.polygon[spot].ge(0).all()

    pulse = pd.read_csv(BOUNDARIES / "pulse_district_centroids.csv")
    pulse = pulse[pulse.polygon_source.ne("none")]
    order = {key: i for i, key in enumerate(zip(polygons.state, polygons.district))}
    pulse = pulse.assign(polygon=[order[key] for key in zip(pulse.state, pulse.polygon_name)])
    labels = pulse.groupby("polygon").district.agg("|".join)
    plazas["state"] = plazas.polygon.map(polygons.state)
    plazas["polygon_name"] = plazas.polygon.map(polygons.district)
    plazas["district"] = plazas.polygon.map(labels)
    months = lambda ym: (ym // 12).astype(str) + "-" + (ym % 12 + 1).astype(str).str.zfill(2)
    listing = plazas.assign(first_month=months(plazas.first_month), last_month=months(plazas.last_month),
                            names_printed=plazas.names.map(" ; ".join), piu=plazas.pius.map(" ; ".join), ro=plazas.ros.map(" ; ".join))
    listing[["plaza_id", "names_printed", "piu", "ro", "first_month", "last_month", "months_reported", "transactions_total", "latitude", "longitude",
             "location_source", "match_kind", "matched_name", "match_score", "state", "district", "polygon_name"]].to_csv(FOLDER / "plazas.csv", index=False)

    rows = rows.merge(plazas[["plaza_id", "state", "district", "polygon"]], on="plaza_id", how="left")
    counts = {f"{c}_cnt": f"{c}_transactions" for c in CLASSES[:-1]}
    rows[list(counts)] = rows[list(counts)].round().astype("int64")
    rows.rename(columns=counts)[["plaza_id", "plaza_name", "piu", "ro", "state", "district", "year", "month", "transactions", "amount",
                                 *counts.values(), "source_file"]].to_csv(FOLDER / "plaza_month.csv", index=False)

    # checks: plazas new and gone each month, and financial years beside the all-India figures on the page
    seen = rows.groupby("ym").plaza_id.agg(set)
    checks["plazas"] = [len(s) for s in seen]
    checks["plazas_new"] = [np.nan] + [len(b - a) for a, b in zip(seen, seen[1:])]
    checks["plazas_gone"] = [np.nan] + [len(a - b) for a, b in zip(seen, seen[1:])]
    checks["plaza_list_changes_sharply"] = (checks.plazas_new + checks.plazas_gone) > SHARP * checks.plazas.shift()
    located = rows[rows.polygon.notna()].groupby("ym").transactions.sum()
    checks["share_of_transactions_located"] = (located / rows.groupby("ym").transactions.sum()).round(4).to_numpy()
    checks.to_csv(FOLDER / "checks_month.csv", index=False)
    fy = rows.assign(financial_year=[f"{y - (m < 4)}-{(y - (m < 4) + 1) % 100:02d}" for y, m in zip(rows.year, rows.month)])
    fy = fy.groupby("financial_year").agg(months=("ym", "nunique"), plaza_transactions=("transactions", "sum"), plaza_amount=("amount", "sum")).reset_index()
    fy = fy.merge(page_totals(), on="financial_year", how="left")
    fy["plaza_share_of_page_transactions"] = (fy.plaza_transactions / fy.page_transactions).round(4)
    fy["plaza_share_of_page_amount"] = (fy.plaza_amount / fy.page_amount).round(4)
    fy.to_csv(FOLDER / "checks_financial_year.csv", index=False)

    # one line per plaza and month (a plaza printed twice in a month is added up), then districts
    pm = rows.groupby(["plaza_id", "ym"], as_index=False).agg(transactions=("transactions", "sum"), amount=("amount", "sum"), car_jeep_transactions=("car_jeep_cnt", "sum"))
    fixed_sizes = {}
    pm = pm[pm.transactions.gt(0)].merge(plazas[["plaza_id", "polygon"]], on="plaza_id")
    pm["year"], pm["month"] = pm.ym // 12, pm.ym % 12 + 1
    all_months = np.sort(rows.ym.unique())
    measures = ["transactions", "amount", "car_jeep_transactions"]
    fixed = []          # plazas that report in every month on file of a year and of the year before, with both years' figures
    for year in sorted(pm.year.unique()):
        needed = [ym for ym in all_months if ym // 12 in (year, year - 1)]
        if not any(ym // 12 == year - 1 for ym in needed):
            continue
        have = pm[pm.ym.isin(needed)].groupby("plaza_id").ym.nunique()
        keep = pm[pm.plaza_id.isin(have.index[have.eq(len(needed))])]
        fixed_sizes[int(year)] = (keep.plaza_id.nunique(), keep[keep.polygon.notna()].plaza_id.nunique(), len(needed))
        now = keep[keep.year.eq(year)]
        before = keep[keep.year.eq(year - 1)].assign(ym=lambda d: d.ym + 12)
        both = now.merge(before[["plaza_id", "ym"] + measures], on=["plaza_id", "ym"], suffixes=("_fixed", "_fixed_year_before"))
        fixed.append(both)
    fixed = pd.concat(fixed, ignore_index=True)
    fixed_columns = [f"{m}_fixed" for m in measures] + [f"{m}_fixed_year_before" for m in measures]

    place = pm[pm.polygon.notna()]
    polygons_with = np.sort(place.polygon.unique())
    grid = pd.MultiIndex.from_product([polygons_with, all_months], names=["polygon", "ym"])
    month = place.groupby(["polygon", "ym"]).agg(plazas_reporting=("plaza_id", "nunique"), **{m: (m, "sum") for m in measures}).reindex(grid, fill_value=0)
    held = fixed[fixed.polygon.notna()].groupby(["polygon", "ym"]).agg(plazas_fixed=("plaza_id", "nunique"), **{c: (c, "sum") for c in fixed_columns})
    covered = grid[grid.get_level_values("ym").isin(fixed.ym.unique())]
    month = month.join(held.reindex(covered, fill_value=0)).reset_index()
    month["year"], month["month"] = month.ym // 12, month.ym % 12 + 1
    month["quarter"] = (month.month + 2) // 3
    names = pulse[["state", "district", "polygon_name", "districts_sharing_polygon", "polygon"]].astype({"districts_sharing_polygon": int})
    values = ["plazas_reporting", *measures, "plazas_fixed", *fixed_columns]

    def written(frame):          # whole numbers as whole numbers, empty where there is no year before
        frame = frame.copy()
        for column in values:
            frame[column] = frame[column].round(2) if "amount" in column else frame[column].round().astype("Int64")
        return frame

    out = names.merge(month, on="polygon").sort_values(["state", "district", "ym"])
    written(out)[["state", "district", "polygon_name", "districts_sharing_polygon", "year", "month", *values]].to_csv(FOLDER / "district_month.csv", index=False)

    spans = place.assign(quarter=(place.month + 2) // 3).groupby(["polygon", "year", "quarter"]).plaza_id.nunique().rename("plazas_reporting")
    spans_fixed = fixed[fixed.polygon.notna()].assign(quarter=lambda d: (d.month + 2) // 3).groupby(["polygon", "year", "quarter"]).plaza_id.nunique().rename("plazas_fixed")
    quarter = month.groupby(["polygon", "year", "quarter"]).agg(months_on_file=("ym", "nunique"), **{v: (v, lambda s: s.sum(min_count=1)) for v in values if not v.startswith("plazas")})
    quarter = quarter.join(spans).join(spans_fixed).reset_index()
    quarter["plazas_reporting"] = quarter.plazas_reporting.fillna(0).astype(int)
    quarter.loc[quarter.transactions_fixed.notna(), "plazas_fixed"] = quarter.plazas_fixed.fillna(0)
    out = names.merge(quarter, on="polygon").sort_values(["state", "district", "year", "quarter"])
    written(out)[["state", "district", "polygon_name", "districts_sharing_polygon", "year", "quarter", "months_on_file", *values]].to_csv(FOLDER / "district_quarter.csv", index=False)

    total = plazas.transactions_total.sum()
    print(f"{len(plazas)} plazas; {int(spot.sum())} placed in a district polygon ({plazas.transactions_total[spot].sum() / total:.1%} of all transactions), "
          f"{int((~spot).sum())} not ({plazas.transactions_total[~spot].sum():,} transactions, {plazas.transactions_total[~spot].sum() / total:.1%})")
    print(plazas[spot].groupby(["location_source", "match_kind"]).agg(plazas=("plaza_id", "size"), transactions=("transactions_total", "sum")).to_string())
    print("district polygons with a plaza:", len(polygons_with), "; Pulse districts on them:", int(pulse.polygon.isin(polygons_with).sum()),
          "; polygons with a plaza but no Pulse district:", int((~pd.Series(polygons_with).isin(pulse.polygon)).sum()))
    yearly = rows.groupby("year").apply(lambda g: pd.Series({"plazas": g.plaza_id.nunique(), "transactions": g.transactions.sum(),
                                                              "share_located": g.transactions[g.polygon.notna()].sum() / g.transactions.sum()}), include_groups=False)
    print(yearly.to_string())
    print("plazas reporting in every month of the year and the year before (all, placed in a district, months required):", fixed_sizes)
    print("months flagged for a sharp change in the plaza list:")
    print(checks[["year", "month", "rows", "plazas", "plazas_new", "plazas_gone"]][checks.plaza_list_changes_sharply].to_string(index=False))
    print("rows unread:", int(checks.rows_unread.sum()), "; rows whose classes do not add to the total:", int(checks.rows_classes_not_adding_to_total_count.sum()),
          "(count)", int(checks.rows_classes_not_adding_to_total_amount.sum()), "(amount); months where PDF and workbook differ:",
          int((checks.other_transactions.notna() & checks.other_rows_unread.eq(0) & checks.other_transactions.ne(checks.transactions)).sum()),
          "of", int((checks.other_transactions.notna() & checks.other_rows_unread.eq(0)).sum()), "compared")
    print(fy.to_string(index=False))


if __name__ == "__main__":
    main()
