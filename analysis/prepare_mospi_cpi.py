"""Build state-by-month consumer price indices on the 2012 and 2024 bases from the API snapshots.

The two bases use different baskets and classifications, so they stay in separate columns and are
never spliced here. Calendar 2025 is published on both.
"""

import calendar
import gzip
import json

import pandas as pd

from predictors import state_key
from prepare_pulse import DATA
from prepare_sources import save

FOLDER = "mospi_cpi"
RAW = DATA / FOLDER / "raw"
MONTHS = {name: number for number, name in enumerate(calendar.month_name) if name}
KEYS = ["state", "year", "month", "sector"]
LONG_KEYS = ["source_state", "year", "month", "sector", "base_year", "series", "group"]
HEADLINE = {(2012, "General"): "general", (2012, "Food and Beverages"): "food",
            (2024, "CPI (General)"): "general", (2024, "Food and beverages"): "food"}
# Separate union territories until 2020; the 2012-base series kept reporting them separately.
FORMER = ["Dadra & Nagar Haveli", "Daman & Diu"]


def records(pattern):
    rows = []
    for path in sorted(RAW.glob(pattern)):
        with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as handle:
            rows += [record for line in handle for record in json.loads(line)["data"]]
    frame = pd.DataFrame(rows).rename(columns={"state": "source_state", "index": "cpi_index", "inflation": "inflation_yoy_pct"})
    frame["year"], frame["month"], frame["sector"] = frame.year.astype(int), frame.month.map(MONTHS), frame.sector.str.lower()
    for col in ("cpi_index", "inflation_yoy_pct"):
        frame[col] = pd.to_numeric(frame[col])
    return frame


def check(long):
    """Reconcile the published year-on-year inflation and the rural-urban bounds of the combined index."""
    by = ["source_state", "sector", "base_year", "series", "group", "month"]
    lag = long.assign(year=long.year + 1)[by + ["year", "cpi_index"]]
    both = long.merge(lag, on=by + ["year"], suffixes=("", "_lag")).dropna(subset=["inflation_yoy_pct"])
    gap = ((both.cpi_index / both.cpi_index_lag - 1) * 100 - both.inflation_yoy_pct).abs()
    # Largest gap that rounding alone can open: indices are printed to two decimals in the current
    # 2024-base series and to one decimal elsewhere, inflation to two.
    half = (both.base_year.eq(2024) & both.series.eq("Current")).map({True: 0.005, False: 0.05})
    bound = 100 * half * (1 + both.cpi_index / both.cpi_index_lag) / both.cpi_index_lag + 0.006
    off = both[gap > bound]
    print(len(both), "published inflation rates reconciled,", len(off), "outside rounding")
    assert len(both) > 60_000 and len(off) <= 2 and not off.set_index(["base_year", "group"]).index.isin(HEADLINE).any(), off
    wide = long.pivot(index=[k for k in LONG_KEYS if k != "sector"], columns="sector", values="cpi_index").dropna()
    low, high = wide[["rural", "urban"]].min(axis=1), wide[["rural", "urban"]].max(axis=1)
    assert wide.combined.between(low - 0.11, high + 0.11).all()


def main():
    old = records("cpi_base2012_*.jsonl.gz")
    assert old.baseyear.eq("2012").all()
    old = old.assign(base_year=2012, series="Current", group=old.subgroup.str.removesuffix("-Overall"))
    new = pd.concat([records("cpi_base2024_2*.jsonl.gz"), records("cpi_base2024_back_all_india.jsonl")])
    assert new.base_year.eq("2024").all()
    new = new[new.group.isna()].assign(base_year=2024, group=lambda d: d.division)
    long = pd.concat([old, new]).dropna(subset=["cpi_index"])
    long["state"] = long.source_state.map(state_key)
    check(long)
    long = long[["state"] + LONG_KEYS + ["cpi_index", "inflation_yoy_pct"]]
    assert not long.duplicated(LONG_KEYS).any()
    long.sort_values(LONG_KEYS).to_csv(
        DATA / FOLDER / "all_groups_month.csv.gz", index=False, compression={"method": "gzip", "mtime": 0}
    )

    states = long[long.series.eq("Current") & ~long.source_state.isin(FORMER + ["All India"])]
    pulse = pd.read_csv(DATA / "phonepe_pulse" / "state_quarter.csv.gz", usecols=["state"]).state.unique()
    assert set(states.state) == set(pulse)
    parts = []
    for (base, group), short in HEADLINE.items():
        part = states[states.base_year.eq(base) & states.group.eq(group)].set_index(KEYS)
        parts.append(part.cpi_index.rename(f"cpi_{short}_index_base{base}"))
        parts.append(part.inflation_yoy_pct.rename(f"cpi_{short}_inflation_pct_base{base}"))
    month = pd.concat(parts, axis=1).reset_index()
    month = month[KEYS + sorted(c for c in month if "_index_" in c) + sorted(c for c in month if "_inflation_" in c)]
    save(FOLDER, "state_month.csv", month, KEYS)

    # Quarterly mean of the monthly index, left empty unless all three months are published.
    indices = [c for c in month if "_index_" in c]
    by = ["state", "year", month.month.add(2).floordiv(3).rename("quarter"), "sector"]
    quarter = month.groupby(by)[indices].agg(lambda s: s.mean() if s.notna().sum() == 3 else None).round(3)
    quarter = quarter.dropna(how="all").reset_index()
    save(FOLDER, "state_quarter.csv", quarter, ["state", "year", "quarter", "sector"])


if __name__ == "__main__":
    main()
