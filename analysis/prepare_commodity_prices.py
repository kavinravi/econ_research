"""Tidy the World Bank's monthly commodity prices into one row per commodity and month.

Reads the workbook saved by `fetch_commodity_prices.py`. Prices are nominal US dollars in the
unit the World Bank prints (per tonne, per kilogram or per barrel); only changes over time are
used, so the unit does not matter. Series the World Bank has stopped publishing are kept, with
their gaps.
"""
from pathlib import Path

import pandas as pd

FOLDER = Path(__file__).resolve().parents[1] / "data" / "commodity_prices"


def main():
    raw = pd.read_excel(FOLDER / "raw" / "CMO-Historical-Data-Monthly.xlsx", sheet_name="Monthly Prices", header=None)
    names = ["month"] + [str(v).replace("*", "").strip() for v in raw.iloc[4].tolist()[1:]]
    units = dict(zip(names[1:], [str(v).strip("()") for v in raw.iloc[5].tolist()[1:]]))
    body = raw.iloc[6:].set_axis(names, axis=1)
    body = body[body.month.astype(str).str.fullmatch(r"\d{4}M\d{2}")]
    tidy = body.melt("month", var_name="commodity", value_name="price_usd")
    tidy["price_usd"] = pd.to_numeric(tidy.price_usd, errors="coerce")
    tidy["year"], tidy["month"] = tidy.month.str[:4].astype(int), tidy.month.str[5:].astype(int)
    tidy["unit"] = tidy.commodity.map(units)
    tidy = tidy[tidy.year >= 2010].dropna(subset=["price_usd"])[["commodity", "unit", "year", "month", "price_usd"]]
    tidy.sort_values(["commodity", "year", "month"]).to_csv(FOLDER / "world_month.csv", index=False)
    print(len(tidy), tidy.commodity.nunique(), "commodities;", f"{tidy.year.min()}-{tidy.month.min():02d} to", tidy.sort_values(["year", "month"]).iloc[-1][["year", "month"]].tolist())


if __name__ == "__main__":
    main()
