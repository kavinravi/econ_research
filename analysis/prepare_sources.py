"""Build public companion tables from the source snapshots. Requires Poppler pdftotext."""

import json
import os
import re
import subprocess

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from prepare_pulse import DATA, normalize


def state(name):
    s = normalize(name)
    aliases = {
        "a and n islands": "andaman and nicobar islands",
        "andaman and nicobar": "andaman and nicobar islands",
        "andaman and": "andaman and nicobar islands",
        "andaman and nicobar island": "andaman and nicobar islands",
        "jammu and kashmir ut": "jammu and kashmir",
        "jammu kashmir": "jammu and kashmir",
        "ladakh ut": "ladakh",
        "chattisgarh": "chhattisgarh",
        "lakshwadeep": "lakshadweep",
        "delhi nct": "delhi",
        "nct of delhi": "delhi",
        "arunanchal pradesh": "arunachal pradesh",
        "dadra and nagar": "dadra and nagar haveli and daman and diu",
        "dadra and nagar haveli and": "dadra and nagar haveli and daman and diu",
    }
    return aliases.get(s, s)


def pdf(source, file):
    return subprocess.check_output(
        [
            os.environ.get("PDFTOTEXT", "pdftotext"),
            "-layout",
            DATA / source / "raw" / file,
            "-",
        ],
        text=True,
    )


def save(source, name, frame, keys):
    assert not frame.duplicated(keys).any(), (name, frame[frame.duplicated(keys)])
    frame.sort_values(keys).to_csv(DATA / source / name, index=False)


def population_income():
    folder = "population"
    pop = pd.read_csv(DATA / folder / "raw/uidai_2024_population_extract.csv")
    pop["state"] = pop.source_state.map(state)
    assert len(pop) == 36 and pop.projected_population_2024.sum() == 1399754750
    save(folder, "population_2024.csv", pop, ["state"])
    old = []
    for line in pdf(folder, "census_table.pdf").split("ANNEXURE")[-1].splitlines():
        m = re.match(r"^\s*([A-Za-z& ]+?)\s{2,}(\d+)\s+\d+", line)
        if m:
            old.append((state(m[1]), int(m[2])))
    census = pd.DataFrame(old, columns=["source_geography", "population_2011"])
    assert census.population_2011.iloc[:-1].sum() == census.population_2011.iloc[-1]
    save(folder, "census_2011_as_published.csv", census, ["source_geography"])
    income = []
    for line in pdf("mospi_income", "per_capita_nsdp.pdf").splitlines():
        m = re.match(
            r"^\s*([A-Za-z& *-]+?)\s{2,}((?:\d+|NA)(?:\s+(?:\d+|NA))+)$", line.rstrip()
        )
        if not m:
            continue
        name = state(m[1])
        v = m[2].split()
        if name == "ladakh":
            v = ["NA"] * 6 + v
        assert len(v) == 9, (name, v)
        for y, k in enumerate(v, 2016):
            income.append((name, y, float(k.replace("NA", "nan"))))
    df = pd.DataFrame(income, columns=["state", "fy_start", "per_capita_nsdp_inr"])
    assert len(df) == 34 * 9
    save("mospi_income", "state_fy.csv", df, ["state", "fy_start"])


def registrations():
    source = "mca_registrations"
    doc = pdf(source, "companies_llps.pdf")
    tables = doc.split("Annexure-2(i)")[-1].split("Annexure-2(ii)")
    # Both annexes are in alphabetical order. Sikkim has no row in the company table.
    names = sorted(pd.read_csv(DATA / "population/population_2024.csv").state)
    for table, field in zip(tables, ["companies", "llps"], strict=True):
        states = [s for s in names if field == "llps" or s != "sikkim"]
        records = []
        check = None
        for line in table.splitlines():
            if field == "llps" and "Mizoram" in line:
                line = re.sub(r"(Mizoram\s+1\s+1)\s+(3\s+2\s+3)", r"\1 - \2", line)
            items = re.findall(r"(?<!\S)(?:\d+|-)(?!\S)", line)
            if len(items) < 11:
                continue
            values = [np.nan if x == "-" else int(x) for x in items[-11:]]
            if "Grand Total" in line:
                check = values[:10]
                break
            assert np.nansum(values[:10]) == values[10], line
            records.append(values[:10])
        assert len(records) == len(states) and np.allclose(
            np.nansum(records, axis=0), check
        )
        df = pd.DataFrame(records, columns=list(range(2016, 2026))).assign(state=states)
        df = df.melt(id_vars="state", var_name="fy_start", value_name=field)
        save(source, field + "_state_fy.csv", df, ["state", "fy_start"])


def exports():
    source = "dgcis_exports"
    pages = pdf(source, "merchandise.pdf").split("\f")
    rows = []
    for page, start, size in [(pages[2], 2014, 5), (pages[3], 2019, 6)]:
        # Gujarat/Maharashtra wrap around the final column heading on page 4.
        page = re.sub(r"\(Apr\s+-\s*\n\s*(\d+\.\d+)", r" \1", page)
        page = re.sub(r"May\)\s*\n\s*(\d+\.\d+)", r" \1", page)
        for line in page.splitlines():
            m = re.match(
                r"^\s*([A-Za-z &]+?)\s{2,}((?:\d+\.\d+|-)(?:\s+(?:\d+\.\d+|-))+)$",
                line.rstrip(),
            )
            if not m:
                continue
            name = state(m[1])
            values = m[2].split()
            assert len(values) == size, (name, values)
            for y, v in enumerate(values, start):
                rows.append(
                    (name, y, 2 if y == 2024 else 12, float(v) if v != "-" else np.nan)
                )
    df = pd.DataFrame(
        rows,
        columns=[
            "state",
            "fy_start",
            "months_reported",
            "merchandise_exports_usd_million",
        ],
    )
    checks = df.pivot(
        index="state", columns="fy_start", values="merchandise_exports_usd_million"
    )
    assert checks.shape == (37, 11) and np.allclose(
        checks.drop("total").sum(), checks.loc["total"], atol=0.10, rtol=0
    )
    save(source, "state_fy.csv", df, ["state", "fy_start"])


def remittances():
    source = "rbi_remittances"
    tables = pd.read_html(DATA / source / "raw/survey.html")
    for table, label, name in [
        (tables[3], "sending_country", "source_country_fy.csv"),
        (tables[4], "state", "destination_state_fy.csv"),
    ]:
        df = table.iloc[2:-1].copy()
        df.columns = [label, 2016, 2020, 2023]
        df = df.melt(id_vars=label, var_name="fy_start", value_name="share_pct")
        df.share_pct = pd.to_numeric(df.share_pct.replace({"–": None, "-": None}))
        if label == "state":
            df[label] = df[label].map(state)
        save(source, name, df, [label, "fy_start"])
    source = "wdi_remittances"
    a = json.loads((DATA / source / "raw/india_inflows.json").read_text())
    df = pd.DataFrame(
        [(int(x["date"]), x["value"]) for x in a[1]],
        columns=["year", "personal_remittances_received_current_usd"],
    )
    save(source, "india_year.csv", df, ["year"])
    source = "mea_emigration"
    page = pdf(source, "emigration.pdf").split("\f")[5]
    rows = []
    for line in page.splitlines():
        m = re.match(r"^\s*([A-Za-z ]+?)\s+([\d,]+(?:\s+[\d,]+){5})\s*$", line)
        if m:
            for y, v in enumerate(m[2].replace(",", "").split(), 2019):
                rows.append(
                    (
                        {"KSA": "Saudi Arabia", "UAE": "United Arab Emirates"}.get(
                            m[1], m[1]
                        ),
                        y,
                        "2024-07-25" if y == 2024 else f"{y}-12-31",
                        int(v),
                    )
                )
    df = pd.DataFrame(
        rows, columns=["destination_country", "year", "through_date", "clearances"]
    )
    t = df.pivot(index="destination_country", columns="year", values="clearances")
    assert len(t) == 19
    difference = t.drop("Total").sum() - t.loc["Total"]
    assert difference.to_dict() == {
        2019: -3941,
        2020: 0,
        2021: 0,
        2022: 10,
        2023: 0,
        2024: 0,
    }
    difference.rename("sum_of_destinations_minus_published_total").to_csv(
        DATA / source / "reconciliation.csv"
    )
    save(source, "india_to_destination_year.csv", df, ["destination_country", "year"])


def emigration_history():
    source = "mea_emigration"
    root = DATA / source / "raw"
    # The later report supplies complete 2023–25 observations and revises 2023 by one clearance.
    vintages = []
    for filename, end in [
        ("countries_2014_24_extract.csv", 2022),
        ("countries_2023_25_extract.csv", 2025),
    ]:
        wide = pd.read_csv(root / filename, na_values=["-"])
        years = [col for col in wide if col.isdigit() and int(col) <= end]
        long = wide.melt(
            id_vars="destination_country",
            value_vars=years,
            var_name="year",
            value_name="clearances",
        )
        long.destination_country = long.destination_country.str.title().replace(
            {"Grand Total": "Total"}
        )
        long["source_extract"] = filename
        vintages.append(long)
    countries = pd.concat(vintages, ignore_index=True)
    sums = countries.pivot(
        index="destination_country", columns="year", values="clearances"
    )
    assert (sums.drop("Total").sum() == sums.loc["Total"]).all()
    save(
        source,
        "destination_country_calendar_year.csv",
        countries,
        ["destination_country", "year"],
    )
    by_state = pd.read_csv(root / "state_2016_25_extract.csv").melt(
        id_vars="origin_state", var_name="year", value_name="clearances"
    )
    by_state["state"] = by_state.origin_state.map(state).replace(
        {
            "daman and diu": "dadra and nagar haveli and daman and diu",
            "dadra and nagar haveli": "dadra and nagar haveli and daman and diu",
        }
    )
    by_state = (
        by_state.groupby(["state", "year"]).clearances.sum(min_count=1).reset_index()
    )
    save(source, "origin_state_calendar_year.csv", by_state, ["state", "year"])


def weather():
    root = DATA / "imd_rainfall/raw"
    index = BeautifulSoup((root / "subdivisonrainfall.html").read_bytes(), "lxml")
    rows = []
    for option in index.select("option"):
        name = option.get_text(strip=True)
        page = BeautifulSoup((root / option["value"]).read_bytes(), "lxml")
        normal = None
        for tr in page.find_all("tr"):
            cells = [c.get_text(strip=True) for c in tr.find_all("td", recursive=False)]
            if len(cells) < 14:
                continue
            if cells[1] == "NORM":
                normal = pd.to_numeric(cells[2:14], errors="coerce")
                base = cells[0]
                continue
            if cells[1] != "ACTL" or not cells[0].isdigit() or int(cells[0]) < 2018:
                continue
            assert normal is not None
            for month, (value, typical) in enumerate(zip(cells[2:14], normal), 1):
                if not value.strip() or value in ["-", "NA"]:
                    continue
                rows.append((name, int(cells[0]), month, float(value), typical, base))
    df = pd.DataFrame(
        rows,
        columns=[
            "subdivision",
            "year",
            "month",
            "rain_mm",
            "normal_mm",
            "normal_period",
        ],
    )
    assert df.subdivision.nunique() == 36 and df.rain_mm.min() >= 0
    save(
        "imd_rainfall",
        "subdivision_month.csv",
        df.drop_duplicates(),
        ["subdivision", "year", "month"],
    )


if __name__ == "__main__":
    population_income()
    registrations()
    exports()
    remittances()
    emigration_history()
    weather()
