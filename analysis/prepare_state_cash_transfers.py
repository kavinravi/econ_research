"""Build tables on state cash-transfer schemes for women from the files saved in raw/ (no network).

`raw/compiled_facts.csv` is a hand-compiled list of dated facts (first payment, monthly amount,
number of women paid, changes), each with the sentence it was read from and the saved page or PDF
that contains it. `raw/prs_budget_extract.csv` does the same for the scheme tables in the PRS
"State of State Finances" reports of 2024-25 and 2025-26. This script checks every quote against
its file, parses the 2026-27 PRS table of allocations by state, and writes the tidy tables.

Reading the state-quarter panel:
- `scheme_active` is 1 from the quarter of the first payment, 0 in states for which PRS lists no
  allocation to women's cash transfers in 2026-27, and empty where a scheme is budgeted but its
  start was not compiled or the territory is outside the PRS table. `status` says which.
- Months are counted when the money was scheduled to reach accounts. Late or early credits enter
  only where a source documents them, so `months_paid_in_quarter` is the schedule, not an audit.
- `transfer_inr_crore_q` uses the general-category rate and the latest known count of women paid;
  it is empty whenever a paid month lacks either.
"""

import re
from pathlib import Path

import pandas as pd
import pymupdf
from bs4 import BeautifulSoup

from predictors import state_key

FOLDER = Path(__file__).resolve().parents[1] / "data" / "state_cash_transfers"
RAW = FOLDER / "raw"
PRS_2026 = "prs_state_of_state_finances_2026-27.pdf"
MONTHS = pd.period_range("2018-01", "2026-09", freq="M")
CHANGES = ["monthly_amount_inr", "monthly_amount_inr_scst", "monthly_amount_inr_asof", "amount_note", "one_off_payment",
           "instalment", "month_paid_early", "month_paid_late", "paused", "resumed", "ended", "irregular_payments"]
STATE_NAMES = {"keralam": "kerala"}


def squeeze(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def text_of(name, cache={}):
    if name not in cache:
        path = RAW / name
        if path.suffix == ".pdf":
            cache[name] = squeeze(" ".join(page.get_text() for page in pymupdf.open(path)))
        else:
            cache[name] = squeeze(BeautifulSoup(path.read_text(errors="replace"), "lxml").get_text(" "))
    return cache[name]


def checked(name):
    """A hand-compiled extract, after confirming that each quote is in the file it cites."""
    frame = pd.read_csv(RAW / name, dtype=str, keep_default_na=False)
    for row in frame.itertuples():
        assert len(row.quote) >= 15 and squeeze(row.quote) in text_of(row.raw_file), (name, row.state, row.quote)
    urls = pd.read_csv(FOLDER / "sources_rows.csv").set_index("source_file").source_url
    frame["source_file"] = "state_cash_transfers/raw/" + frame.raw_file
    frame["source_url"] = frame.source_file.map(urls)
    assert frame.source_url.str.startswith("http").all()
    frame["state"] = frame.state.map(state_key)
    return frame.drop(columns="raw_file")


def prs_allocations():
    """Table 14 of the 2026-27 report: 2026-27 allocation to cash transfers by state and group, Rs crore."""
    page = next(p for p in pymupdf.open(RAW / PRS_2026) if "Table 14: Allocation towards identified" in p.get_text())
    lines = [line.strip() for line in page.get_text().split("Table 14:")[1].splitlines() if line.strip()]
    rows, i = [], lines.index("Andhra Pradesh")
    while not lines[i].startswith("Note:"):
        women, farmers, youth, pensions, total = (float(x.replace(",", "")) for x in lines[i + 1 : i + 6])
        assert abs(women + farmers + youth + pensions - total) <= 1.5, lines[i]  # the printed parts sum to the printed total
        rows.append({"state": STATE_NAMES.get(state_key(lines[i]), state_key(lines[i])), "women_inr_crore": women})
        i += 8
    out = pd.DataFrame(rows)
    assert len(out) == 31 and out.women_inr_crore.sum() == 198117  # no printed column total; guards the parse
    return out


def budgets(extract, table):
    urls = pd.read_csv(FOLDER / "sources_rows.csv").set_index("source_file").source_url
    file = "state_cash_transfers/raw/" + PRS_2026
    late = pd.DataFrame({
        "state": table.state, "scheme": "all identified cash transfer schemes for women", "fy_start": 2026,
        "budget_estimate_inr_crore": table.women_inr_crore, "source_file": file, "source_url": urls[file],
    })
    early = extract.rename(columns={"amount_inr_crore": "budget_estimate_inr_crore"}).drop(columns=["estimate", "quote"])
    out = pd.concat([early.astype({"fy_start": int, "budget_estimate_inr_crore": float}), late], ignore_index=True)
    # The 2025-26 report prints the total of its scheme table: Rs 1,68,040 crore.
    assert out[out.fy_start.eq(2025)].budget_estimate_inr_crore.sum() == 168040
    out.insert(4, "revised_estimate_inr_crore", pd.NA)  # the PRS tables print budget estimates only
    out.insert(5, "actual_inr_crore", pd.NA)
    return out


def schemes(facts):
    rows = []
    for (state, scheme), g in facts.groupby(["state", "scheme"], sort=False):
        def first(fact, column="value"):
            match = g[g.fact.eq(fact)].sort_values("date")
            return match[column].iloc[0] if len(match) else pd.NA

        paid = g[g.fact.eq("first_payment_date")].iloc[0]
        counts = g[g.fact.eq("beneficiaries_lakh")].sort_values("date")
        rows.append({
            "state": state, "scheme": scheme, "announced_date": first("announced_date", "date"),
            "first_payment_date": paid.date, "first_payment_precision": paid.date_precision,
            "payment_frequency": first("payment_frequency") if g.fact.eq("payment_frequency").any() else "monthly",
            "monthly_amount_inr_at_launch": first("monthly_amount_inr"),
            "monthly_amount_inr_scst_at_launch": first("monthly_amount_inr_scst"),
            "eligible_group": first("eligible_group"),
            "beneficiaries_lakh_first_known": counts.value.iloc[0] if len(counts) else pd.NA,
            "beneficiaries_first_known_date": counts.date.iloc[0] if len(counts) else pd.NA,
            "beneficiaries_lakh_latest": counts.value.iloc[-1] if len(counts) else pd.NA,
            "beneficiaries_latest_date": counts.date.iloc[-1] if len(counts) else pd.NA,
            "ended_date": first("ended", "date"), "first_payment_note": paid.note,
            "source_file": paid.source_file, "source_url": paid.source_url,
        })
    return pd.DataFrame(rows)


def changes(facts):
    out = facts[facts.fact.isin(CHANGES)].rename(columns={"fact": "change", "value": "amount_or_month", "note": "detail"})
    return out[["state", "scheme", "date", "date_precision", "change", "amount_or_month", "women_lakh", "detail", "quote",
                "source_file", "source_url"]]


def monthly(facts, state):
    """Month-by-month schedule for one state: scheme in force, rate, women paid, cash sent (Rs crore)."""
    g = facts[facts.state.eq(state)]
    dated = g[g.date.ne("")].assign(month=lambda d: pd.PeriodIndex(d.date, freq="M"))
    start = dated[dated.fact.eq("first_payment_date")].set_index("scheme").month.sort_values()
    lumpy = set(g[g.fact.eq("payment_frequency")].scheme)
    rows = []
    for month in MONTHS:
        live = start[start <= month]
        if live.empty:
            rows.append({"month": month, "active": 0, "paid": 0, "rate": pd.NA, "women": pd.NA, "cash": 0.0, "regular": True})
            continue
        scheme = live.index[-1]  # a later scheme replaces the one before it
        s = dated[dated.scheme.eq(scheme) & (dated.month <= month)]
        rates = s[s.fact.isin(["monthly_amount_inr", "monthly_amount_inr_asof"])].sort_values("date")
        later = dated[dated.scheme.eq(scheme) & dated.fact.eq("monthly_amount_inr_asof") & (dated.month > month)]
        counts = s[s.fact.eq("beneficiaries_lakh")].sort_values("date")
        stops = s[s.fact.isin(["paused", "resumed"])].sort_values("date")
        rate = float(rates.value.iloc[-1]) if len(rates) and later.empty else pd.NA  # unknown until a rate of unknown start is seen
        women = float(counts.value.iloc[-1]) if len(counts) else pd.NA
        paid = int(scheme not in lumpy and not (len(stops) and stops.fact.iloc[-1] == "paused"))
        here = dated[dated.scheme.eq(scheme) & dated.month.eq(month)]
        shift = dated[dated.scheme.eq(scheme) & dated.fact.isin(["month_paid_early", "month_paid_late"])]
        paid += int((pd.PeriodIndex(shift.date, freq="M") == month).sum()) - int((shift.value == str(month)).sum())
        cash = paid * rate * women / 100 if paid else 0.0
        for extra in here[here.fact.isin(["one_off_payment", "instalment"])].itertuples():
            reach = float(extra.women_lakh) if extra.women_lakh else women
            cash = cash + float(extra.value) * reach / 100
        rows.append({"month": month, "active": 1, "paid": paid, "rate": rate, "women": women, "cash": cash,
                     "regular": scheme not in lumpy})
    return pd.DataFrame(rows)


def state_quarter(facts, table):
    pulse = pd.read_csv(FOLDER.parent / "phonepe_pulse" / "state_quarter.csv.gz", usecols=["state", "year", "quarter"])
    compiled = set(facts[facts.fact.eq("first_payment_date")].state)
    none = set(table[table.women_inr_crore.eq(0)].state) - compiled
    budgeted = set(table[table.women_inr_crore.gt(0)].state) - compiled
    assert compiled | none | budgeted <= set(pulse.state) and len(none) == 13
    frames = []
    for state in sorted(set(pulse.state)):
        if state in compiled:
            m = monthly(facts, state)
            q = m.groupby([m.month.dt.year.rename("year"), m.month.dt.quarter.rename("quarter")]).agg(
                scheme_active=("active", "max"), months_paid_in_quarter=("paid", "sum"), regular=("regular", "all"),
                monthly_amount_inr=("rate", "last"), beneficiaries_lakh=("women", "last"),
                transfer_inr_crore_q=("cash", lambda c: c.sum(skipna=False)),
            ).reset_index()
            q.loc[q.scheme_active.eq(0), ["monthly_amount_inr", "beneficiaries_lakh", "transfer_inr_crore_q"]] = pd.NA
            q.loc[~q.regular, ["months_paid_in_quarter", "monthly_amount_inr"]] = pd.NA  # instalment schemes have no monthly rate
            q.loc[~q.regular & q.transfer_inr_crore_q.eq(0), "transfer_inr_crore_q"] = pd.NA  # undocumented instalments
            q = q.drop(columns="regular").assign(status="compiled")
        else:
            q = pulse[pulse.state.eq(state)][["year", "quarter"]].drop_duplicates().assign(
                scheme_active=0 if state in none else pd.NA, months_paid_in_quarter=0 if state in none else pd.NA,
                monthly_amount_inr=pd.NA, beneficiaries_lakh=pd.NA, transfer_inr_crore_q=pd.NA,
                status="no allocation for women's cash transfers in 2026-27 (PRS)" if state in none
                else "scheme budgeted in 2026-27 (PRS), start not compiled" if state in budgeted
                else "not in the PRS table",
            )
        frames.append(q.assign(state=state))
    out = pd.concat(frames, ignore_index=True)
    out = out[["state", "year", "quarter", "scheme_active", "months_paid_in_quarter", "monthly_amount_inr",
               "beneficiaries_lakh", "transfer_inr_crore_q", "status"]].sort_values(["state", "year", "quarter"])
    assert len(out) == 36 * 35 and not out.duplicated(["state", "year", "quarter"]).any()
    return out


def main():
    facts = checked("compiled_facts.csv")
    table = prs_allocations()
    assert set(facts.state) <= set(table.state)
    outputs = {
        "schemes.csv": (schemes(facts), ["state", "scheme"]),
        "amount_changes.csv": (changes(facts), ["state", "scheme", "date", "change"]),
        "budget_fy.csv": (budgets(checked("prs_budget_extract.csv"), table), ["state", "scheme", "fy_start"]),
        "state_quarter.csv": (state_quarter(facts, table), ["state", "year", "quarter"]),
    }
    for name, (frame, keys) in outputs.items():
        assert not frame.duplicated(keys).any(), name
        frame.sort_values(keys).to_csv(FOLDER / name, index=False)
        print(name, len(frame))


if __name__ == "__main__":
    main()
