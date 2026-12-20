"""Build the state tables in data/retail_investing from raw/ (python -I analysis/prepare_retail_investing.py).

amfi_state_month.csv       mutual-fund average assets under management (AAUM, Rs crore) by state,
                           month and scheme category, from the AMFI state-wise tables
investors_state_month.csv  unique demat account holders by state, from the Lok Sabha answer
state_quarter.csv          AAUM averaged over the months of each calendar quarter, Pulse states only
checks.csv                 state sums against the totals printed in each source

State names are put into the Pulse spelling with `state_key`; names it cannot place are printed.
The raw files are untrusted downloads: they are only parsed, never executed.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves the script folder off the path

import pandas as pd
import pymupdf
from predictors import state_key

FOLDER = Path(__file__).resolve().parents[1] / "data" / "retail_investing"
PULSE = FOLDER.parent / "phonepe_pulse" / "state_quarter.csv.gz"

# AMFI column -> column here. Tables to July 2026 have eight categories, tables from August 2026 twelve;
# a name kept across the change (equity, hybrid, other debt, other ETF) does not keep its meaning.
CATEGORIES = {
    "LiquidSchemes": "aaum_liquid",
    "OtherDebtOrientedSchemes": "aaum_other_debt",
    "OtherDebtSchemes": "aaum_other_debt",
    "GrowthEquityOrientedSchemes": "aaum_equity",
    "EquitySchemes": "aaum_equity",
    "BalancedSchemes": "aaum_hybrid",
    "HybridFunds": "aaum_hybrid",
    "LifeCycleFunds": "aaum_life_cycle",
    "SolutionOrientedFunds": "aaum_solution_oriented",
    "IndexFunds": "aaum_index_funds",
    "GoldExchangeTradedFund": "aaum_gold_etf",
    "SilverExchangeTradedFund": "aaum_silver_etf",
    "OtherExchangeTradedFund": "aaum_other_etf",
    "FOFInvestionOverseas": "aaum_fof_overseas",
    "FOFInvestingDomestic": "aaum_fof_domestic",  # not part of the total: these funds hold other funds
    "Total": "aaum_total",
}
AAUM = list(dict.fromkeys(CATEGORIES.values()))
IN_TOTAL = [c for c in AAUM if c not in ("aaum_total", "aaum_fof_domestic")]
# Names `state_key` cannot place. The first is one territory under an unusual label; the others are not states.
LOCAL_ALIASES = {"dadra nagar haveli daman diu": "dadra and nagar haveli and daman and diu"}
NOT_STATES = {"others", "army postal services"}


def place(names, pulse_states):
    """Pulse spelling for each source name; reports what `state_key` alone could not place."""
    placed, unplaced = {}, []
    for name in sorted(set(names)):
        key = state_key(name)
        if key not in pulse_states:
            unplaced.append(name)
            key = LOCAL_ALIASES.get(key, key)
            assert key in pulse_states or key in NOT_STATES, name
        placed[name] = key
    return placed, unplaced


def amfi(pulse_states):
    rows, checks = [], []
    for path in sorted((FOLDER / "raw").glob("amfi_statewise_*.json")):
        year, month = map(int, re.search(r"(\d{4})-(\d{2})", path.name).groups())
        table = pd.DataFrame(json.loads(path.read_text())["data"])
        unknown = set(table.columns) - set(CATEGORIES) - {"MnthYr", "State", "srno"}
        assert not unknown, (path.name, unknown)
        published = [c for c in table.columns if c in CATEGORIES]
        table = table.rename(columns=CATEGORIES)
        value = [CATEGORIES[c] for c in published]
        table[value] = table[value].apply(pd.to_numeric)
        total = table[table.State == "Grand Total"]
        body = table[table.State != "Grand Total"]
        assert len(total) == 1 and body.State.is_unique, path.name
        gap = (body[value].sum() - total[value].iloc[0]).abs().max()
        parts = [c for c in value if c in IN_TOTAL]
        row_gap = (body[parts].sum(axis=1) - body.aaum_total).abs().max()
        assert gap < 0.05, (path.name, gap)
        checks.append({"source_file": f"retail_investing/raw/{path.name}", "series": "amfi_aaum",
                       "period": f"{year}-{month:02d}", "source_rows": len(body),
                       "printed_total": float(total.aaum_total.iloc[0]), "sum_of_rows": round(body.aaum_total.sum(), 2),
                       "largest_gap_any_column": round(gap, 4),
                       "largest_gap_row_total_vs_categories": round(row_gap, 2)})
        body = body.assign(year=year, month=month, categories_published=len(parts),
                           source_file=f"retail_investing/raw/{path.name}")
        rows.append(body.drop(columns=["MnthYr", "srno"]))
    table = pd.concat(rows, ignore_index=True)
    placed, unplaced = place(table.State, pulse_states)
    table["state"] = table.State.map(placed)
    keep = ["state", "year", "month"]
    # Dadra and Nagar Haveli and Daman and Diu are two source rows for one Pulse territory: add them.
    out = table.groupby(keep, as_index=False).agg(
        {**{c: (lambda s: s.sum(min_count=1)) for c in AAUM}, "categories_published": "first", "source_file": "first"})
    return out.sort_values(["year", "month", "state"], ignore_index=True), checks, unplaced


def demat(pulse_states):
    """Annexure A of the Lok Sabha answer: one row per state, one column per year."""
    name = "loksabha_AU1026_2024-12-02.pdf"
    text = "\n".join(page.get_text() for page in pymupdf.open(FOLDER / "raw" / name))
    text = text[text.index("ANNEXURE -A"):text.index("Unique investors in Nellore")]
    lines = []
    for s in text.splitlines():  # one table cell per line, except where two figures share a line
        s = s.strip()
        if s and not re.match(r"Page \d+ of \d+", s):
            lines += s.split() if re.fullmatch(r"[\d,]+(\s+[\d,]+)*", s) else [s]
    start = lines.index("(up to Oct)") + 1
    assert lines[start - 6:start] == ["2020", "2021", "2022", "2023", "2024", "(up to Oct)"], lines[:start]
    periods = [(2020, None, "2020"), (2021, None, "2021"), (2022, None, "2022"), (2023, None, "2023"),
               (2024, 10, "2024 (up to Oct)")]
    number = re.compile(r"^[\d,]+$")
    records, i = {}, start
    while i < len(lines):
        if lines[i] != "Total":
            assert lines[i] == str(len(records) + 1), lines[i:i + 8]  # serial number
            i += 1
        label = []
        while not number.match(lines[i]):
            label.append(lines[i])
            i += 1
        figures = [int(s.replace(",", "")) for s in lines[i:i + 5]]
        assert len(figures) == 5 and all(number.match(s) for s in lines[i:i + 5]), lines[i:i + 6]
        records[" ".join(label)] = figures
        i += 5
    printed = records.pop("Total")
    assert len(records) == 37, len(records)
    placed, unplaced = place(records, pulse_states)
    rows, checks = [], []
    for k, (year, month, label) in enumerate(periods):
        total = sum(v[k] for v in records.values())
        assert total == printed[k], (label, total, printed[k])
        checks.append({"source_file": f"retail_investing/raw/{name}", "series": "unique_demat_account_holders",
                       "period": label, "source_rows": len(records), "printed_total": printed[k],
                       "sum_of_rows": total, "largest_gap_any_column": 0,
                       "largest_gap_row_total_vs_categories": None})
        for source, figures in records.items():
            rows.append({"state": placed[source], "year": year, "month": month, "period_label": label,
                         "registered_investors": figures[k], "new_registrations": None,
                         "exchange": "NSDL and CDSL depositories (unique demat account holders; not an exchange count)",
                         "source_file": f"retail_investing/raw/{name}"})
    out = pd.DataFrame(rows).astype({"month": "Int64"})
    return out.sort_values(["year", "state"], ignore_index=True), checks, unplaced


def quarters(month_table, pulse_states):
    """Quarter average of each AAUM column over the months present (`months` says how many)."""
    t = month_table[month_table.state.isin(pulse_states)].assign(quarter=(month_table.month - 1) // 3 + 1)
    groups = t.groupby(["state", "year", "quarter"])
    out = groups.agg(months=("month", "count"),
                     categories_published=("categories_published", lambda s: "/".join(map(str, sorted(set(s))))))
    for c in AAUM:
        out[c + "_avg"] = groups[c].agg(lambda s: s.mean() if s.notna().all() else float("nan")).round(2)
    # A quarter whose months use two category lists gets the total only: its categories are not one definition.
    mixed = out.categories_published.str.contains("/")
    out.loc[mixed, [c + "_avg" for c in AAUM if c != "aaum_total"]] = float("nan")
    return out.reset_index().sort_values(["year", "quarter", "state"], ignore_index=True)


def main():
    pulse_states = set(pd.read_csv(PULSE, usecols=["state"]).state)
    month_table, checks_a, unplaced_a = amfi(pulse_states)
    investors, checks_d, unplaced_d = demat(pulse_states)
    quarter_table = quarters(month_table, pulse_states)
    month_table[AAUM] = month_table[AAUM].round(2)
    month_table.to_csv(FOLDER / "amfi_state_month.csv", index=False)
    investors.to_csv(FOLDER / "investors_state_month.csv", index=False)
    quarter_table.to_csv(FOLDER / "state_quarter.csv", index=False)
    pd.DataFrame(checks_a + checks_d).to_csv(FOLDER / "checks.csv", index=False)
    print("AMFI months:", month_table[["year", "month"]].drop_duplicates().shape[0],
          "| names state_key could not place:", unplaced_a)
    print("Lok Sabha periods:", investors.period_label.nunique(), "| names state_key could not place:", unplaced_d)
    for label, table in (("AMFI", month_table), ("Lok Sabha", investors)):
        print(label, "Pulse states never present:", sorted(pulse_states - set(table.state)))
    print("state_quarter.csv:", quarter_table.shape, "states", quarter_table.state.nunique())


if __name__ == "__main__":
    main()
