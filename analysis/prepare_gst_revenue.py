"""Build state-by-month GST collection, IGST settlement and e-way bill tables from the GSTN workbooks.

Source: the yearly workbooks behind https://www.gst.gov.in/download/gststatistics, saved in
data/gst_revenue/raw. All amounts are rupees crore. Collections are domestic (IGST on imports is
only published for India). From April 2025 the source no longer prints compensation cess, so its
TOTAL is CGST + SGST + IGST from then on; `gst_gross_ex_cess_inr_crore` is comparable throughout.
"""

import datetime
import re
from pathlib import Path

import openpyxl
import pandas as pd
import pymupdf

from predictors import state_key

FOLDER = Path(__file__).resolve().parents[1] / "data" / "gst_revenue"
RAW = FOLDER / "raw"
NON_STATE = {97: "other territory", 99: "cbic oidar"}  # GST codes that are not a state or UT
SEPT_2026_REPORT = "final_gst_revenue_report_for_publishing_monthly_sep_2026.pdf"


def month_of(cell):
    if isinstance(cell, datetime.datetime):
        return cell.year, cell.month
    if isinstance(cell, str) and re.fullmatch(r"[A-Z][a-z]{2}-\d\d", cell.strip()):
        parsed = datetime.datetime.strptime(cell.strip(), "%b-%y")
        return parsed.year, parsed.month
    return None


def number(cell):
    return float(cell) if isinstance(cell, (int, float)) else None


def read(path, sheet=0):
    """Long table of a state-by-month sheet: one row per source row and period.

    `month` is 0 for the financial-year block that precedes the months. Rows without a
    numeric state code (national totals) keep their label and get code 0.
    """
    book = openpyxl.load_workbook(path, data_only=True)
    if isinstance(sheet, str) and sheet not in book.sheetnames:
        return None  # refunds are published from 2020-21
    rows = [list(r) for r in (book[sheet] if isinstance(sheet, str) else book.worksheets[sheet]).iter_rows(values_only=True)]
    head = next(i for i, r in enumerate(rows) if str(r[1]).strip().lower() == "state")
    dates = max(range(len(rows)), key=lambda i: sum(month_of(v) is not None for v in rows[i]))
    sub = head + 1 if dates == head else head  # collections: names under the dates; settlement: beside "State"
    names = [str(v).strip().lower() if v is not None else None for v in rows[sub]]
    starts = [(2, (int(path.stem[-7:-3]) if "collection" in path.stem else int(path.stem[-9:-5]), 0))]
    starts += [(j, month_of(v)) for j, v in enumerate(rows[dates]) if month_of(v)]
    out = []
    for r in rows[sub + 1 :]:
        code, label = r[0], r[1]
        if not str(code).strip().isdigit():
            code, label = 0, label if label is not None else code
        if label is None or str(label).strip().lower().startswith(("note", "the above")):
            continue
        for j, (year, month) in starts:
            width = names[j:].index("total") + 1
            values = {names[j + k]: number(r[j + k]) for k in range(width)}
            out.append({"code": int(code), "label": " ".join(str(label).split()), "year": year, "month": month, **values})
    return pd.DataFrame(out)


def stack(pattern, sheet=0):
    """All years of one sheet, after checking that the months add up to the printed year block."""
    frames = []
    for path in sorted(RAW.glob(pattern)):
        frame = read(path, sheet)
        if frame is None:
            continue
        months = frame[frame.month.gt(0)].groupby(["code", "label"]).total.sum()
        year = frame[frame.month.eq(0)].set_index(["code", "label"]).total.fillna(0)
        assert (months - year).abs().max() < 0.05, (path.name, (months - year).abs().max())
        frames.append(frame[frame.month.gt(0)])
    return pd.concat(frames, ignore_index=True)


def split(frame, parts, national):
    """State rows and the printed national row, after checking that states sum to it."""
    states = frame[frame.code.gt(0)]
    india = frame[frame.code.eq(0) & frame.label.str.lower().str.startswith(national)].set_index(["year", "month"])
    gap = states.groupby(["year", "month"])[parts].sum() - india[parts].fillna(0)
    assert len(india) == states[["year", "month"]].drop_duplicates().shape[0] and gap.abs().max().max() < 0.05, gap.abs().max()
    return states, india


def collections():
    parts = ["cgst", "sgst", "igst", "cess", "total"]
    raw = stack("statewise_GST_collection_*.xlsx", "Collections-Statewise")
    states, india = split(raw, parts, ("grand total", "domestic gst collection"))
    # The printed TOTAL is the sum of the printed components in every row, and cess stops after March 2025.
    assert (states[parts[:4]].sum(axis=1, min_count=1) - states.total).abs().max() < 0.05
    assert (states.year * 100 + states.month)[states.cess.notna()].max() == 202503
    refunds, _ = split(stack("statewise_GST_collection_*.xlsx", "Refund-Statewise"), ["total"], ("grand total", "domestic refund"))
    settled, _ = split(stack("Settlement-of-IGST-to-State-*.xlsx"), ["regular settlement", "adhoc settlement", "total"], ("all india", "grand total"))

    keys = ["code", "year", "month"]
    table = states.merge(refunds[keys + ["total"]].rename(columns={"total": "refund"}), on=keys, how="left", validate="1:1")
    table = table.merge(settled[keys + ["total"]].rename(columns={"total": "settled"}), on=keys, how="left", validate="1:1")
    table["state"] = [NON_STATE.get(c) or state_key(n) for c, n in zip(table.code, table.label)]
    table["row_type"] = table.code.map(lambda c: "non_state" if c in NON_STATE else "state")
    # Daman and Diu (code 25) and Dadra and Nagar Haveli (26) are one Pulse territory, so they are summed.
    numeric = parts + ["refund", "settled"]
    out = table.groupby(["state", "row_type", "year", "month"], as_index=False).agg(
        source_rows=("label", " + ".join), **{c: (c, lambda s: s.sum(min_count=1)) for c in numeric}
    )
    out = out[out.total.notna()]
    out["ex_cess"] = out[["cgst", "sgst", "igst"]].sum(axis=1)
    out["post"] = out.sgst + out.settled
    out["net"] = out.total - out.refund
    assert abs(out.total.sum() - india.total.sum()) < 1 and set(out[out.row_type.eq("state")].state) == set(PULSE_STATES)
    columns = {
        "total": "gst_gross_inr_crore", "ex_cess": "gst_gross_ex_cess_inr_crore", "cgst": "cgst_inr_crore",
        "sgst": "sgst_inr_crore", "igst": "igst_inr_crore", "cess": "cess_inr_crore",
        "settled": "igst_settled_to_state_inr_crore", "post": "sgst_post_settlement_inr_crore",
        "refund": "domestic_refund_inr_crore", "net": "gst_net_of_refund_inr_crore",
    }
    out = out.rename(columns=columns)[["state", "year", "month", "row_type", "source_rows", *columns.values()]]
    check_settlement(out)
    save("state_month.csv", out.round(4), ["state", "year", "month"])

    # National table: the printed domestic total, IGST (and cess) on imports, and their printed sum.
    imports = raw[raw.label.str.lower().str.startswith("igst")].set_index(["year", "month"]).total
    gross = raw[raw.label.eq("Gross Revenue")].set_index(["year", "month"]).total
    assert (india.total + imports - gross).abs().max() < 0.05
    national = india[parts].rename(columns=lambda c: f"domestic_{c}_inr_crore".replace("domestic_total", "gst_gross_domestic"))
    national = national.assign(gst_on_imports_inr_crore=imports, gst_gross_with_imports_inr_crore=gross)
    national["state_rows_sum_inr_crore"] = out.groupby(["year", "month"]).gst_gross_inr_crore.sum()
    save("india_month.csv", national.reset_index().round(4), ["year", "month"])


def check_settlement(table):
    """SGST plus IGST settled reproduces the post-settlement SGST printed in GSTN's September 2026 report."""
    lines = [s.strip() for s in pymupdf.open(RAW / SEPT_2026_REPORT)[1].get_text().splitlines() if s.strip()]
    lines = lines[lines.index("Jammu and Kashmir") : lines.index("Grand Total")]
    names = [i for i, s in enumerate(lines) if re.match(r"[A-Za-z]", s)]
    month = table[table.year.eq(2026) & table.month.eq(9)].set_index("state")
    assert len(names) == len(month) - 1  # every row but code 99, which receives no settlement
    for i in names:
        key = "dadra and nagar haveli and daman and diu" if lines[i].startswith("Dadra") else state_key(lines[i])
        printed_sgst, printed_post = (float(lines[i + k].replace(",", "")) for k in (2, 5))
        row = month.loc[key]
        assert abs(row.sgst_inr_crore - printed_sgst) < 1 and abs(row.sgst_post_settlement_inr_crore - printed_post) < 1, key


def eway_bills():
    flows = ["within_state", "outgoing", "incoming"]
    rows = []
    for path in sorted(RAW.glob("ewb-data-*.xlsx")):
        for r in openpyxl.load_workbook(path, data_only=True).worksheets[0].iter_rows(values_only=True):
            if not str(r[0]).strip().isdigit() or r[3] is None:
                continue
            row = {"code": int(r[0]), "label": str(r[1]).strip(), "year": int(r[2]), "month": int(r[3])}
            for k, flow in enumerate(flows):  # each flow has suppliers, bills and assessable value; suppliers are not kept
                row[f"eway_bills_{flow}"] = number(r[5 + 3 * k])
                row[f"eway_value_{flow}_inr_crore"] = number(r[6 + 3 * k])
            rows.append(row)
    table = pd.DataFrame(rows)
    table["state"] = [NON_STATE.get(c) or state_key(n) for c, n in zip(table.code, table.label)]
    table["row_type"] = table.code.map(lambda c: "non_state" if c in NON_STATE else "state")
    measures = [c for c in table if c.startswith("eway_")]
    out = table.groupby(["state", "row_type", "year", "month"], as_index=False).agg(
        source_rows=("label", " + ".join), **{c: (c, lambda s: s.sum(min_count=1)) for c in measures}
    )
    assert set(out[out.row_type.eq("state")].state) == set(PULSE_STATES)
    counts = [c for c in measures if c.startswith("eway_bills")]
    out[counts] = out[counts].astype("Int64")
    # Every bill that leaves one state arrives in another, so the two national counts should nearly agree.
    india = out.groupby(["year", "month"])[["eway_bills_outgoing", "eway_bills_incoming"]].sum()
    assert (india.eway_bills_outgoing / india.eway_bills_incoming - 1).abs().max() < 0.02
    out = out[["state", "year", "month", "row_type", "source_rows", *measures]]
    save("eway_state_month.csv", out.round(4), ["state", "year", "month"])


def save(name, frame, keys):
    assert not frame.duplicated(keys).any(), name
    frame.sort_values(keys).to_csv(FOLDER / name, index=False)


PULSE_STATES = pd.read_csv(FOLDER.parent / "phonepe_pulse" / "state_quarter.csv.gz", usecols=["state"]).state.unique()

if __name__ == "__main__":
    collections()
    eway_bills()
