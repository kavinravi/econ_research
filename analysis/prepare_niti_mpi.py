"""District and state multidimensional poverty from NITI Aayog's 2023 progress review.

Each state chapter prints one "Overview of Districts" table: headcount ratio, intensity and
MPI for NFHS-4 (2015-16) and NFHS-5 (2019-21). Table 1 of the annex prints the same for states.
"""

import re
from pathlib import Path

import pandas as pd
import pymupdf

from predictors import state_key, strip_notes
from prepare_nfhs5_districts import ALIASES as NFHS_ALIASES, to_pulse

FOLDER = Path(__file__).resolve().parents[1] / "data" / "niti_mpi"
PDF = FOLDER / "raw" / "India-National-Multidimentional-Poverty-Index-2023.pdf"
MEASURES = [f"{m}_{y}" for y in (2016, 2021) for m in ("mpi_headcount_pct", "mpi_intensity_pct", "mpi_value")]
ALIASES = {
    **NFHS_ALIASES,
    ("andhra pradesh", "Anantapur"): "ananthapuramu",
    ("andhra pradesh", "SPSR Nellore"): "sri potti sriramulu nellore",
    ("assam", "Kamrup Metro"): "kamrup metropolitan",
    ("maharashtra", "Ahmednagar"): "ahilyanagar",
    ("odisha", "Sonepur"): "subarnapur",
}
PARENTS = {  # as in prepare_nfhs5_districts.py, in this report's spelling
    ("chhattisgarh", "gaurela pendra marwahi"): "Bilaspur",
    ("meghalaya", "eastern west khasi hills"): "West Khasi Hills",
    ("telangana", "mulugu"): "Jayashankar Bhupalapally",
    ("telangana", "narayanpet"): "Mahabubnagar",
}


def visible_tokens(page):
    """(x, y, text) for text that no later filled shape paints over.

    Some chapters still carry the previous chapter's table underneath the printed one.
    """
    covers = [(i, pymupdf.Rect(box)) for i, (kind, box) in enumerate(page.get_bboxlog()) if kind == "fill-path"]
    marks = []
    for span in page.get_texttrace():
        later = [rect for i, rect in covers if i > span["seqno"]]
        for code, _, (x, y), box in span["chars"]:
            centre = pymupdf.Point((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            if not any(rect.contains(centre) for rect in later):
                marks.append((y, x, box[2], chr(code)))
    marks.sort()
    rows = []  # characters on one baseline, whichever chunk of the content stream drew them
    for mark in marks:
        if not rows or mark[0] - rows[-1][-1][0] > 0.8:
            rows.append([])
        rows[-1].append(mark)
    tokens = []
    for row in rows:
        chars = sorted(mark[1:] for mark in row)
        start = 0
        for i in range(1, len(chars) + 1):
            if i == len(chars) or chars[i][0] - chars[i - 1][1] > 8:
                text = " ".join("".join(c for _, _, c in chars[start:i]).split())
                if text:
                    tokens.append((chars[start][0], row[0][0], text.replace("ﬀ", "ff").replace("ﬁ", "fi")))
                start = i
    return tokens


def number(text, percent):
    if text == "–":
        return None
    assert re.fullmatch(r"\d+\.\d+%" if percent else r"\d\.\d{3}", text), text
    return float(text.rstrip("%"))


def district_tables(doc):
    rows = []
    for page in doc:
        if "Overview of District" not in page.get_text():
            continue
        tokens = visible_tokens(page)
        (title,) = [t for _, _, t in tokens if "Overview of District" in t]
        top = max(y for _, y, t in tokens if t == "Intensity")
        body = [t for t in tokens if top + 5 < t[1] < 830 and not (t[0] < 180 and t[2].isdigit())]
        lines = {}
        for x, y, text in sorted((t for t in body if t[0] >= 180), key=lambda t: t[1]):
            near = [k for k in lines if abs(k - y) < 3.5]
            lines.setdefault(near[0] if near else y, []).append((x, text))
        names = {y: [] for y in lines}
        for x, y, text in sorted((t for t in body if t[0] < 180), key=lambda t: t[1]):
            names[min(names, key=lambda k: abs(k - y))].append(text)
        for y, cells in sorted(lines.items()):
            cells = [text for _, text in sorted(cells)]
            assert len(cells) == 6 and names[y], (title, names[y], cells)
            values = [number(c, i % 3 != 2) for i, c in enumerate(cells)]
            rows.append([state_key(title.split(":")[0]), " ".join(names[y]), page.number + 1, *values])
    return pd.DataFrame(rows, columns=["state", "source_district", "pdf_page", *MEASURES])


def state_table(doc):
    (page,) = [p for p in doc if p.get_text().startswith("Table 1 - State/UT-Wise: Headcount Ratio, Intensity, MPI\n")]
    lines = [line.strip() for line in page.get_text().splitlines()]
    rows = []
    for i, line in enumerate(lines):
        cells = lines[i + 1 : i + 10]
        if re.fullmatch(r"[A-Za-z&. ]+", line) and len(cells) == 9 and all(re.fullmatch(r"-?\d+\.\d+%?", c) for c in cells):
            h4, h5, _, a4, a5, _, m4, m5, _ = [float(c.rstrip("%")) for c in cells]
            rows.append([line, state_key(line), h4, a4, m4, h5, a5, m5])
    return pd.DataFrame(rows, columns=["source_state", "state", *MEASURES])


def main():
    doc = pymupdf.open(PDF)
    districts = district_tables(doc)
    states = state_table(doc)
    india = states[states.state.eq("india")].iloc[0]
    states = states[states.state.ne("india")]
    # Two districts split between the rounds are printed with 2015-16 values only; their successors have their own rows.
    old = districts.mpi_headcount_pct_2021.isna()
    assert sorted(districts.source_district[old]) == ["Barddhaman", "Warangal"]
    districts = districts[~old]
    assert len(states) == 36 and districts.state.nunique() == 36 and not districts.duplicated(["state", "source_district"]).any()
    assert (india.mpi_headcount_pct_2016, india.mpi_headcount_pct_2021) == (24.85, 14.96), india
    for year in (2016, 2021):
        h, a, m = (districts[f"{k}_{year}"] for k in ("mpi_headcount_pct", "mpi_intensity_pct", "mpi_value"))
        assert (h.isna() == m.isna()).all() and (a.isna() == (h.isna() | h.eq(0))).all()  # no intensity where nobody is poor
        # MPI is headcount times intensity; the print rounds each to two or three places.
        assert ((h * a / 10000 - m).abs().dropna() < 0.0011).all(), districts[(h * a / 10000 - m).abs() >= 0.0011]
        span = districts.groupby("state")[f"mpi_headcount_pct_{year}"].agg(["min", "max"]).join(states.set_index("state")[f"mpi_headcount_pct_{year}"])
        inside = span.iloc[:, 2].between(span["min"] - 0.005, span["max"] + 0.005)
        print(year, "states whose printed headcount lies outside their districts' range:", sorted(span.index[~inside]))
    states.sort_values("state").to_csv(FOLDER / "state.csv", index=False)
    to_pulse(districts.rename(columns={"source_district": "district"}), FOLDER, ALIASES, PARENTS, strip_notes).to_csv(FOLDER / "district.csv", index=False)


if __name__ == "__main__":
    main()
