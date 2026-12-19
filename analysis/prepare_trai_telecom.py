"""Build telecom service-area tables from TRAI's quarterly Performance Indicators reports.

Reads the text layer of each `raw/qpir_<year>q<quarter>.pdf` (no network). Every table is checked
against its printed All India row, and the service-area to state mapping is checked against the
State/UT table printed in the same report.
"""

import re
from pathlib import Path

import pandas as pd
import pymupdf

from predictors import state_key

FOLDER = Path(__file__).resolve().parents[1] / "data" / "trai_telecom"
NUMBER = re.compile(r"^-?[\d,]*\.?\d+%?$")
DASH = {"-", "--", "–", "—"}
INDIA = "All India"

# Labels the reports use for each service area, and for the pairs they merge in per-population tables.
AREAS = {
    "Andhra Pradesh": ["andhra pradesh", "a.p."],
    "Assam": ["assam"],
    "Bihar": ["bihar"],
    "Delhi": ["delhi"],
    "Gujarat": ["gujarat"],
    "Haryana": ["haryana"],
    "Himachal Pradesh": ["himachal pradesh", "h.p."],
    "Jammu & Kashmir": ["jammu & kashmir", "j&k"],
    "Karnataka": ["karnataka"],
    "Kerala": ["kerala"],
    "Kolkata": ["kolkata"],
    "Madhya Pradesh": ["madhya pradesh", "m.p."],
    "Maharashtra": ["maharashtra"],
    "Mumbai": ["mumbai"],
    "North East": ["north east"],
    "Orissa": ["orissa", "odisha"],
    "Punjab": ["punjab"],
    "Rajasthan": ["rajasthan"],
    "Tamil Nadu": ["tamil nadu", "tamil nadu (incl. chennai)", "t.n. (incl. chennai)"],
    "UP (East)": ["up (east)", "u.p.(e)", "uttar pradesh (east)"],
    "UP (West)": ["up (west)", "u.p.(w)", "uttar pradesh (west)"],
    "West Bengal": ["west bengal"],
    "Maharashtra + Mumbai": ["maharashtra (incl. mumbai)"],
    "UP (East) + UP (West)": ["uttar pradesh (incl. upe & upw)"],
    "West Bengal + Kolkata": ["west bengal (incl. kolkata)"],
    INDIA: ["all india", "total", "grand total"],
}
PAIRS = {
    "Maharashtra": "Maharashtra + Mumbai",
    "Mumbai": "Maharashtra + Mumbai",
    "UP (East)": "UP (East) + UP (West)",
    "UP (West)": "UP (East) + UP (West)",
    "Kolkata": "West Bengal + Kolkata",
    "West Bengal": "West Bengal + Kolkata",
}
SINGLE = [a for a in AREAS if "+" not in a and a != INDIA]
GROUPS = sorted({PAIRS.get(a, a) for a in SINGLE})
# Pulse states inside each group of service areas. Delhi, Haryana, Punjab and Uttar Pradesh leak into
# one another (see README), so the State/UT check treats those four groups as one block.
COVERS = {
    "Andhra Pradesh": ["andhra pradesh", "telangana"],
    "Assam": ["assam"],
    "Bihar": ["bihar", "jharkhand"],
    "Delhi": ["delhi"],
    "Gujarat": ["gujarat", "dadra and nagar haveli and daman and diu"],
    "Haryana": ["haryana"],
    "Himachal Pradesh": ["himachal pradesh"],
    "Jammu & Kashmir": ["jammu and kashmir", "ladakh"],
    "Karnataka": ["karnataka"],
    "Kerala": ["kerala", "lakshadweep"],
    "Madhya Pradesh": ["madhya pradesh", "chhattisgarh"],
    "Maharashtra + Mumbai": ["maharashtra", "goa"],
    "North East": ["arunachal pradesh", "manipur", "meghalaya", "mizoram", "nagaland", "tripura"],
    "Orissa": ["odisha"],
    "Punjab": ["punjab", "chandigarh"],
    "Rajasthan": ["rajasthan"],
    "Tamil Nadu": ["tamil nadu", "puducherry"],
    "UP (East) + UP (West)": ["uttar pradesh", "uttarakhand"],
    "West Bengal + Kolkata": ["west bengal", "sikkim", "andaman and nicobar islands"],
}
LEAKY = ["Delhi", "Haryana", "Punjab", "UP (East) + UP (West)"]
NOTES = {
    "delhi": "Delhi service area also serves Ghaziabad and Noida (Uttar Pradesh) and Gurgaon and Faridabad (Haryana)",
    "haryana": "Gurgaon and Faridabad are served from the Delhi service area",
    "uttar pradesh": "Ghaziabad and Noida are served from the Delhi service area",
}
# Reports whose State/UT table adds up to All India but allots states differently from the service areas
# (September 2018 prints Daman & Diu at 2.47 million; December 2019 is off by up to 0.32 million a group).
STATE_TABLE_OFF = {(2018, 3), (2019, 4)}
STATE_LABELS = {
    "dadar & nagar haweli": "dadra and nagar haveli and daman and diu",
    "dadra & nagar haveli": "dadra and nagar haveli and daman and diu",
    "daman & diu": "dadra and nagar haveli and daman and diu",
    "lakshdweep": "lakshadweep",
    "puduchery": "puducherry",
    "chhatisgarh": "chhattisgarh",
    "chattisgarh": "chhattisgarh",
    "orissa": "odisha",
    "telengana": "telangana",
    "total": INDIA,
}


def squeeze(text):
    return re.sub(r"[^a-z0-9]", "", text.lower().replace("&", "and"))


AREA_KEYS = {squeeze(label): area for area, labels in AREAS.items() for label in labels}
# In the per-population tables a bare state name stands for the merged pair.
PAIR_KEYS = AREA_KEYS | {"maharashtra": "Maharashtra + Mumbai", "uttarpradesh": "UP (East) + UP (West)", "westbengal": "West Bengal + Kolkata"}
STATE_KEYS = {squeeze(s): s for states in COVERS.values() for s in states}
STATE_KEYS |= {squeeze(label): s for label, s in STATE_LABELS.items()}


def words(doc, title, pages=3):
    """Words that follow a table title, running on over the next pages. Skips the list of tables."""
    for n, page in enumerate(doc):
        text = page.get_text()
        for hit in re.finditer(r"Table\s*[\d.]+\s*:\s*" + title, text, re.I):
            if not re.search(r"[.…]{5,}", text[hit.end() : hit.end() + 150]):
                later = range(n + 1, min(n + pages, len(doc)))
                return (text[hit.end() :] + "".join(doc[k].get_text() for k in later)).split()
    return []


def rows(tokens, keys, width):
    """First `width` numbers after each known place label, up to and including the total row.

    A label normally precedes its numbers. One report prints the second line of a two-line label
    after them ("Uttar Pradesh 3.61 ... (East)"), so a label with no match borrows the next words.
    """
    runs, label, numbers = [], [], []
    for token in tokens + ["end"]:
        if NUMBER.match(token) or token in DASH:
            numbers.append(float("nan") if token in DASH else float(re.sub(r"[,%]", "", token)))
            continue
        if numbers:
            runs.append((label, numbers))
            label, numbers = [], []
        label.append(token)
    out = {}
    for (label, numbers), (after, _) in zip(runs, runs[1:] + [([], [])]):
        text = squeeze("".join(label))
        hits = [k for k in keys if text.endswith(k)]
        for more in range(1, 5):
            tail = squeeze("".join(after[:more]))
            hits = hits or [k for k in keys if (text + tail).endswith(k) and len(k) > len(tail) > 0]
        if hits and len(numbers) >= width:
            name = keys[max(hits, key=len)]
            # Dadra & Nagar Haveli and Daman & Diu were separate rows before their 2020 merger.
            out[name] = [a + b for a, b in zip(out.get(name, [0] * width), numbers[:width])]
            if name == INDIA:
                break
    return pd.DataFrame(out).T


def reconciled(table, columns, slack):
    """Check the place rows add up to the printed total, then drop the total row."""
    places = table.drop(index=INDIA)
    gap = (places[columns].sum() - table.loc[INDIA, columns]).abs().max()
    assert gap <= slack, (gap, table)
    return places


def subscribers(doc, kind, qualifier=""):
    """Total, rural and urban subscribers by service area; None when the report has no such table."""
    title = r"Service\s+Area\s*-?\s*wise\s+Wireless\s*%s\s*Rural\s*-\s*Urban\s+Subscriber" % qualifier
    table = rows(words(doc, title), AREA_KEYS, 3)
    if table.empty:
        return None
    table.columns = [f"{kind}_subscribers_million", f"{kind}_rural_subscribers_million", f"{kind}_urban_subscribers_million"]
    assert sorted(table.index) == sorted(SINGLE + [INDIA]), sorted(table.index)
    assert (table.iloc[:, 0] - table.iloc[:, 1] - table.iloc[:, 2]).abs().max() <= 0.021
    return reconciled(table, list(table.columns), 0.13)


def teledensity(doc):
    """Wireless connections per 100 people on the report date (the last three of six columns)."""
    table = rows(words(doc, r"Service\s+Area\s*-?\s*wise\s+Wireless\s+Tele-?\s*density"), PAIR_KEYS, 6)
    table = table.drop(index=INDIA, errors="ignore").iloc[:, 3:]
    table.columns = ["wireless_rural_teledensity_pct", "wireless_urban_teledensity_pct", "wireless_teledensity_pct"]
    assert sorted(table.index) == GROUPS, sorted(table.index)
    return table


def internet(doc):
    title = r"(Service\s+Area\s*-?\s*wise\s+)?Break\s*-?\s*up\s+of\s+Rural\s*-\s*Urban\s+internet\s+subscriber"
    table = rows(words(doc, title), AREA_KEYS, 6)
    table.columns = ["nr", "nu", "br", "bu", "ir", "iu"]
    assert sorted(table.index) == sorted(SINGLE + [INDIA]), sorted(table.index)
    assert (table.nr + table.br - table.ir).abs().max() <= 0.021 and (table.nu + table.bu - table.iu).abs().max() <= 0.021
    table = reconciled(table, list(table.columns), 0.13)
    return pd.DataFrame(
        {
            "internet_subscribers_million": table.ir + table.iu,
            "internet_rural_subscribers_million": table.ir,
            "internet_urban_subscribers_million": table.iu,
            "broadband_subscribers_million": table.br + table.bu,
            "broadband_rural_subscribers_million": table.br,
            "broadband_urban_subscribers_million": table.bu,
            "narrowband_subscribers_million": table.nr + table.nu,
        }
    ).round(2)


def mapping_check(doc, wireless, year, quarter):
    """Compare each group of service areas with the sum of its states in the State/UT table."""
    states = rows(words(doc, r"State\s*/\s*UT\s*-?\s*wise\s+Wireless\s+Subscriber"), STATE_KEYS, 3)
    # Ladakh has its own row only after it became a union territory.
    assert set(sum(COVERS.values(), []) + [INDIA]) - set(states.index) <= {"ladakh"}, sorted(states.index)
    areas = wireless.groupby(lambda a: PAIRS.get(a, a)).wireless_subscribers_million.sum()
    out = [
        {
            "year": year,
            "quarter": quarter,
            "area_group": group,
            "service_area_wireless_million": round(areas[group], 2),
            "member_states_wireless_million": round(states[0].reindex(COVERS[group]).sum(), 2),
        }
        for group in GROUPS
    ]
    gaps = pd.Series({r["area_group"]: r["service_area_wireless_million"] - r["member_states_wireless_million"] for r in out})
    if (year, quarter) not in STATE_TABLE_OFF:
        assert gaps.drop(LEAKY).abs().max() <= 0.05 and abs(gaps[LEAKY].sum()) <= 0.05, (year, quarter, gaps)
    return out


def main():
    panel, checks = [], []
    for path in sorted((FOLDER / "raw").glob("qpir_20??q?.pdf")):
        year, quarter = int(path.stem[5:9]), int(path.stem[-1])
        doc = pymupdf.open(path)
        wireless = subscribers(doc, "wireless")
        mobile = subscribers(doc, "mobile", r"\(Mobile\)")  # printed from the March 2025 quarter
        frame = wireless.join(internet(doc)).join(mobile if mobile is not None else pd.DataFrame())
        frame.insert(0, "area_group", frame.index.map(lambda a: PAIRS.get(a, a)))
        frame = frame.join(teledensity(doc), on="area_group")
        panel.append(frame.rename_axis("service_area").reset_index().assign(year=year, quarter=quarter))
        checks += mapping_check(doc, wireless, year, quarter)
    panel = pd.concat(panel, ignore_index=True)
    keys = ["service_area", "area_group", "year", "quarter"]
    panel = panel[keys + [c for c in panel.columns if c not in keys]].sort_values(keys)
    assert not panel.duplicated(["service_area", "year", "quarter"]).any()
    assert panel.groupby(["year", "quarter"]).size().eq(22).all() and len(panel) == 22 * 36
    panel.to_csv(FOLDER / "service_area_quarter.csv", index=False)

    members = pd.DataFrame(
        [
            {
                "state": state_key(state),
                "area_group": group,
                "service_areas": "; ".join(a for a in SINGLE if PAIRS.get(a, a) == group),
                "note": NOTES.get(state, ""),
            }
            for group, states in COVERS.items()
            for state in states
        ]
    )
    assert len(members) == members.state.nunique() == 36
    members.sort_values("state").to_csv(FOLDER / "service_area_states.csv", index=False)
    pd.DataFrame(checks).to_csv(FOLDER / "state_table_check.csv", index=False)
    print(len(panel), "rows,", panel[["year", "quarter"]].drop_duplicates().shape[0], "quarters,", len(checks) // len(GROUPS), "reports with a State/UT check")


if __name__ == "__main__":
    main()
