"""Build state fuel-sales tables from the PPAC state-wise workbook and Ready Reckoner state tables.

PPAC publishes state figures by financial year only. The workbook gives petrol (MS), diesel (HSD)
and all products for 2008-09 onward. Each Ready Reckoner prints one period for every state:
the June edition a full year, the November edition April-September (provisional), and both add LPG.
October-March is the full year less April-September. All amounts are thousand tonnes sold by
public-sector and private oil companies together.
"""

import json
import re
from pathlib import Path

import pandas as pd
import pymupdf
from predictors import state_key, strip_notes
from prepare_sources import save

FOLDER = Path(__file__).resolve().parents[1] / "data" / "ppac_fuel"
RAW = FOLDER / "raw"
SHEETS = {"PT_Cons_Statewise": "total_products", "PT_Cons_Statewise MS": "petrol", "PT_Cons_Statewise HSD": "diesel"}
PRODUCTS = ["petrol", "diesel", "lpg", "total_products"]
NUMBER = r"-?\d[\d,]*\.?\d*|-"
# Column of each product's sales among a row's numbers (sales and per-capita sales alternate).
NARROW = {"lpg": 0, "petrol": 2, "diesel": 6, "total_products": 8}  # LPG, MS, SKO, HSD, total
WIDE = {"lpg": 0, "petrol": 4, "diesel": 8}  # LPG, naphtha, MS, SKO, HSD, ATF; total is on another page
MONTHS = ["april", "may", "june", "july", "august", "september", "october", "november", "december",
          "january", "february", "march"]
MONTHLY_TITLES = {"LPG": "lpg", "MS": "petrol", "HSD": "diesel", "TOTAL": "total_products"}
# The June 2018 edition misprints the southern and all-India petrol totals; its state rows match the workbook.
MISPRINTS = {("fy_2017", "petrol")}
TOLERANCE = 1.5


def unit(frame):
    return frame.rename(columns={p: f"{p}_thousand_tonnes" for p in PRODUCTS})


def workbook(name="statewise_sales_2008_2026.xlsx"):
    """Long table of state sales by financial year, and the printed all-India row."""
    states, india = [], []
    for sheet, product in SHEETS.items():
        d = pd.read_excel(RAW / name, sheet_name=sheet, header=None)
        top = d.index[d[0].eq("STATE/UT")][0]
        years = [int(str(y)[:4]) for y in d.loc[top, 1:].dropna()]
        assert years == list(range(2008, 2008 + len(years)))
        region = pd.Series(0.0, index=years)
        for label, *cells in d.loc[top + 1:].itertuples(index=False):
            label = str(label).strip()
            values = pd.to_numeric(pd.Series(cells[:len(years)], index=years), errors="coerce")
            if label == "Region Total":
                assert (region - values).abs().max() < 0.06, (sheet, region - values)
                region[:] = 0.0
            elif label.startswith("ALL INDIA"):
                india += [(product, y, v) for y, v in values.items()]
                break
            elif not label.startswith("REGION"):
                region += values.fillna(0)
                if label == "TELANGANA":  # formed June 2014; earlier years are printed as zero
                    values[values.index < 2014] = None
                states += [(state_key(label), product, y, v) for y, v in values.items()]
    states = pd.DataFrame(states, columns=["state", "product", "fy_start", "value"])
    india = pd.DataFrame(india, columns=["product", "fy_start", "printed_all_india_thousand_tonnes"])
    return states.pivot(index=["state", "fy_start"], columns="product", values="value").reset_index(), india


def reckoner(label):
    """State sales printed in one Ready Reckoner, checked against its regional and all-India rows."""
    text = " ".join(" ".join(page.get_text().split()) for page in pymupdf.open(RAW / f"ready_reckoner_{label}_state_sales.pdf"))
    text = text[text.find("Chandigarh"):]
    width = len(re.findall(NUMBER, text[:text.find("Delhi")]))
    columns = {10: NARROW, 12: WIDE}[width]
    cells = rf"((?:\s+(?:{NUMBER})){{{width}}})"
    # The merged union territory's name wraps around its row. The April-September 2021 table leaves
    # per-capita cells blank for Goa (LPG, petrol), Ladakh (kerosene, total) and the Andaman and
    # Nicobar Islands (diesel); the regional
    # subtotals checked below confirm which cells remain.
    text = re.sub(rf"(Dadra & Nagar Haveli and){cells} Daman & Diu(?= Goa)", r"\1 Daman & Diu\2", text)
    if label == "h1_2021":
        text = re.sub(r"Goa (\S+) (\S+) (\S+ \S+ \S+ \S+ \S+ \S+)(?= Gujarat)", r"Goa \1 - \2 - \3", text)
        text = re.sub(r"Ladakh (\S+ \S+ \S+ \S+ \S+) (\S+ \S+ \S+)(?= Punjab)", r"Ladakh \1 - \2 -", text)
        text = re.sub(r"(Nicobar Islands \S+ \S+ \S+ \S+ \S+ \S+ \S+) (\S+ \S+)(?= Bihar)", r"\1 - \2", text)
    rows, region, checked = [], {p: 0.0 for p in columns}, 0
    for name, numbers in re.findall(rf"([A-Za-z][A-Za-z&.' -]*?)\s*[*#]*{cells}(?=\s|$)", text):
        numbers = [0.0 if n == "-" else float(n.replace(",", "")) for n in numbers.split()]
        sales = {p: numbers[i] for p, i in columns.items()}
        if name.startswith("SUB TOTAL"):
            for p in columns:
                assert abs(region[p] - sales[p]) < TOLERANCE or (label, p) in MISPRINTS, (label, name, p, region[p], sales[p])
            region, checked = {p: 0.0 for p in columns}, checked + 1
        elif name.startswith("All India"):
            india = sales
            break
        else:
            rows.append({"state": state_key(strip_notes(name)), **sales})
            region = {p: region[p] + sales[p] for p in columns}
    assert checked == 5, (label, checked)
    out = pd.DataFrame(rows).groupby("state", as_index=False).sum()  # Dadra & Nagar Haveli plus Daman & Diu
    assert len(out) in (35, 36), (label, len(out))
    gaps = {p: round(india[p] - out[p].sum(), 1) for p in columns}
    for p, gap in gaps.items():  # only LPG and diesel carry sales that PPAC does not split by state
        assert abs(gap) < TOLERANCE or (label, p) in MISPRINTS or (p in ("lpg", "diesel") and 0 < gap < 300), (label, p, gap)
    return out, {p: india[p] for p in columns}


def national_months():
    """All-India monthly consumption for the years the public product-wise table offers."""
    rows = []
    for path in sorted(RAW.glob("india_products_month_*.json")):
        start = int(path.stem[-9:-5])
        for item in json.loads(path.read_text())["result"].values():
            product = MONTHLY_TITLES.get(re.sub(r"<[^>]+>", "", str(item.get("title"))).strip())
            for k, month in enumerate(MONTHS):
                if product and item.get(month) not in (None, ""):
                    calendar = (k + 3) % 12 + 1
                    rows.append((start + (calendar < 4), calendar, product, float(item[month])))
    d = pd.DataFrame(rows, columns=["year", "month", "product", "value"])
    return d.pivot(index=["year", "month"], columns="product", values="value").reset_index()


def main():
    annual, printed = workbook()
    labels = sorted(p.stem.split("_")[2] + "_" + p.stem.split("_")[3] for p in RAW.glob("ready_reckoner_*_state_sales.pdf"))
    books = {label: reckoner(label) for label in labels}
    pulse = set(pd.read_csv(FOLDER.parent / "phonepe_pulse" / "state_quarter.csv.gz", usecols=["state"]).state)
    assert set(annual.state) == pulse
    earlier, _ = workbook("statewise_sales_2008_2023_earlier_release.xlsx")  # the 2023 release has the same state rows
    same = annual.merge(earlier, on=["state", "fy_start"], suffixes=("", "_earlier"))
    assert all((same[p] - same[p + "_earlier"]).abs().max() < 0.06 for p in SHEETS.values())

    # Financial years: workbook for petrol, diesel and all products; June Ready Reckoners for LPG.
    lpg = pd.concat([books[k][0][["state", "lpg"]].assign(fy_start=int(k[3:])) for k in labels if k.startswith("fy")])
    fy = annual.merge(lpg, how="left", on=["state", "fy_start"], validate="one_to_one")
    fy = fy.dropna(subset=["petrol", "diesel", "total_products"], how="all")
    for k in labels:  # the workbook restates little: Ready Reckoner state rows agree with it to 3 percent
        if k.startswith("fy"):
            both = books[k][0].merge(annual[annual.fy_start.eq(int(k[3:]))], on="state", suffixes=("_rr", ""))
            for p in ("petrol", "diesel"):
                assert (both[p + "_rr"] - both[p]).abs().sum() < 0.03 * both[p].sum(), (k, p)
    fy["coverage"] = "public-sector and private oil companies"
    save("ppac_fuel", "state_fy.csv",
         unit(fy)[["state", "fy_start", *[p + "_thousand_tonnes" for p in PRODUCTS], "coverage"]].round(3), ["state", "fy_start"])

    # Half years: April-September as printed (provisional), October-March as the year less that.
    halves = []
    for k in labels:
        if not k.startswith("h1"):
            continue
        year = int(k[3:])
        first = books[k][0].assign(fy_start=year, half=1, basis="printed April-September, provisional")
        full = fy.loc[fy.fy_start.eq(year), ["state", *PRODUCTS]].set_index("state")
        second = first.set_index("state")[PRODUCTS].rsub(full).reset_index()
        second = second.assign(fy_start=year, half=2, basis="financial year less printed April-September")
        share = (first.set_index("state")[["petrol", "diesel"]] / full[["petrol", "diesel"]].where(lambda x: x > 20)).stack().dropna()
        assert share.between(0.25, 0.8).all(), (k, share[~share.between(0.25, 0.8)])
        halves += [first, second]
    half = pd.concat(halves, ignore_index=True)
    save("ppac_fuel", "state_half_year.csv",
         unit(half)[["state", "fy_start", "half", *[p + "_thousand_tonnes" for p in PRODUCTS], "basis"]].round(1),
         ["state", "fy_start", "half"])

    # All-India rows: what each source prints against the sum of its states.
    checks = printed.merge(annual.melt(["state", "fy_start"], var_name="product").groupby(["product", "fy_start"], as_index=False)
                           .value.sum().rename(columns={"value": "state_sum_thousand_tonnes"}), on=["product", "fy_start"])
    checks = checks.assign(period="financial year", source="statewise_sales_2008_2026.xlsx")
    for k in labels:
        table, india = books[k]
        checks = pd.concat([checks, pd.DataFrame({
            "product": list(india), "fy_start": int(k[3:]), "printed_all_india_thousand_tonnes": list(india.values()),
            "state_sum_thousand_tonnes": [table[p].sum() for p in india],
            "period": "financial year" if k.startswith("fy") else "April-September",
            "source": f"ready_reckoner_{k}_state_sales.pdf"})], ignore_index=True)
    checks["not_split_by_state_thousand_tonnes"] = checks.printed_all_india_thousand_tonnes - checks.state_sum_thousand_tonnes
    save("ppac_fuel", "india_reconciliation.csv",
         checks[["source", "period", "fy_start", "product", "printed_all_india_thousand_tonnes", "state_sum_thousand_tonnes",
                 "not_split_by_state_thousand_tonnes"]].round(1), ["source", "product", "fy_start"])

    months = national_months()
    if len(months):
        year = months.assign(fy_start=months.year - months.month.lt(4)).groupby("fy_start")
        whole = year.petrol.sum()[year.month.count().eq(12)]
        book = printed[printed["product"].eq("petrol")].set_index("fy_start").printed_all_india_thousand_tonnes
        assert ((whole - book.reindex(whole.index)).abs() < 0.005 * whole).all(), (whole, book)
        save("ppac_fuel", "india_month.csv", unit(months)[["year", "month", *[p + "_thousand_tonnes" for p in PRODUCTS]]],
             ["year", "month"])
    print(len(fy), "state-years,", fy.lpg.notna().sum(), "with LPG;", len(half), "state half-years;", len(months), "all-India months")


if __name__ == "__main__":
    main()
