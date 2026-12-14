"""Tidy the Bihar district snapshots: crops, rainfall, farm wages and public works."""

import json
import re
from collections import Counter

import numpy as np
import pandas as pd
import pymupdf
import shapely
from prepare_pulse import DATA, normalize
from scipy.io import netcdf_file
from shapely.geometry import shape

# Every source is mapped onto the 38 district labels used by the restated Pulse release.
ALIASES = {
    "gayaji": "gaya",
    "kaimur bhabua": "kaimur",
    "purba champaran": "purbi champaran",
    "purnia": "purnea",
}
CROPS = {
    "A01": ("rice", "aghani"),
    "B01": ("rice", "bhadai"),
    "G03": ("rice", "garma"),
    "R04": ("wheat", "rabi"),
    "B02": ("maize", "bhadai"),
    "G02": ("maize", "garma"),
    "R01": ("maize", "rabi"),
}


def district_key(name):
    key = normalize(name).removesuffix(" district")
    return ALIASES.get(key, key)


def pulse_districts():
    d = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz")
    return sorted(d.loc[d.state.eq("bihar"), "district"].map(district_key).unique())


def crops():
    rows = []
    for path in sorted((DATA / "bihar_des_crops" / "raw").glob("agri_*.json")):
        _, agri_year, code = path.stem.split("_")
        crop, season = CROPS[code]
        for r in json.loads(path.read_text())["d"]:
            assert r["Agri_Year"] == agri_year, path.name
            rows.append(
                {
                    "district_key": district_key(r["District_Name"]),
                    # Agricultural year 2018-2019 runs July 2018 to June 2019.
                    "agri_year_start": int(agri_year[:4]),
                    "crop": crop,
                    "season": season,
                    "crop_code": code,
                    "area_ha": r["Area_Hec"],
                    "production_mt": r["Production_MT"],
                    "yield_kg_ha": r["YieldRate_KG_Hec"],
                }
            )
    out = pd.DataFrame(rows).sort_values(["crop_code", "agri_year_start", "district_key"])
    assert not out.duplicated(["district_key", "agri_year_start", "crop_code"]).any()
    assert set(out.district_key) == set(pulse_districts())
    return out


def rainfall():
    """Area-weighted district means of the 0.05 degree CHIRPS monthly grids."""
    polygons = json.loads(
        (DATA / "boundaries" / "bihar_districts_geoboundaries.geojson").read_text()
    )
    frames = []
    for path in sorted((DATA / "chirps_rainfall" / "raw").glob("chirps_*.nc")):
        product = path.name.split("_")[1]  # v2p0 or v3p0
        with netcdf_file(path, "r", mmap=False) as f:
            # The IRI subset labels longitude by the western cell edge. CHIRPS cell
            # centres sit at .025 and .075 degrees, as its latitudes already do.
            lon = f.variables["X"].data.astype(float) + 0.025
            lat = f.variables["Y"].data.astype(float)
            months = np.floor(f.variables["T"].data).astype(int)  # since Jan 1960
            rain = f.variables["precipitation"].data.astype(float)
            assert f.variables["precipitation"].units == b"mm/month"
            assert (rain != f.variables["precipitation"].missing_value).all()
        xx, yy = np.meshgrid(lon, lat)
        weight = np.cos(np.radians(yy))
        for feature in polygons["features"]:
            inside = shapely.contains_xy(shape(feature["geometry"]).buffer(0), xx, yy)
            w = weight[inside]
            frames.append(
                pd.DataFrame(
                    {
                        "product": product,
                        "district_key": district_key(feature["properties"]["shapeName"]),
                        "year": 1960 + months // 12,
                        "month": months % 12 + 1,
                        "rain_mm": (rain[:, inside] * w).sum(axis=1) / w.sum(),
                        "grid_cells": int(inside.sum()),
                    }
                )
            )
    out = pd.concat(frames).sort_values(["product", "district_key", "year", "month"])
    assert set(out.district_key) == set(pulse_districts())
    assert out.grid_cells.min() >= 10
    return out


def centroids():
    polygons = json.loads(
        (DATA / "boundaries" / "bihar_districts_geoboundaries.geojson").read_text()
    )
    rows = []
    for feature in polygons["features"]:
        point = shape(feature["geometry"]).buffer(0).centroid
        rows.append(
            {
                "district_key": district_key(feature["properties"]["shapeName"]),
                "lon": point.x,
                "lat": point.y,
            }
        )
    return pd.DataFrame(rows).sort_values("district_key")


# Agricultural Wages in India prints one block per reporting centre: a row for each
# occupation and sex with twelve monthly daily wages (July to June) and their average.
AWI_MONTHS = [7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6]
AWI_NUMBER = re.compile(r"^\d+(\.\d+)?$")
AWI_OCCUPATIONS = {
    "PLOUGHMAN": "ploughman", "SOWER": "sower", "WEEDER": "weeder",
    "REAPER": "reaper_harvester", "&": "reaper_harvester", "HARVESTER": "reaper_harvester",
    "OTHER": "other_agricultural_labour", "AGRICULTURAL": "other_agricultural_labour",
    "LABOUR": "other_agricultural_labour", "HERDSMEN": "herdsman", "HERDSMAN": "herdsman",
    "CARPENTER": "carpenter", "BLACKSMITH": "blacksmith", "COBBLER": "cobbler", "MASON": "mason",
    "TRACTOR": "tractor_driver", "DRIVER": "tractor_driver",
}
AWI_FIELD = ["ploughman", "sower", "weeder", "reaper_harvester"]
# Older volumes wrap "EAST CHAMPARAN" over two lines and use older spellings.
AWI_DISTRICTS = {
    "east": "purbi champaran", "west": "pashchim champaran", "purena": "purnea",
    "monghyr": "munger", "gopal ganj": "gopalganj", "bhabhua": "kaimur", "shekhpura": "sheikhpura",
}


def awi_rows(path):
    """Bihar wage rows of one volume. The saved file holds the men's and women's state
    summary tables on its first two pages and the Bihar section after them."""
    doc = pymupdf.open(path)
    state = district = columns = pending = None
    rows = []
    for page in list(doc)[2:]:
        words = [(x0, (y0 + y1) / 2, x1, w) for x0, y0, x1, y1, w, *_ in page.get_text("words")]
        marks = [(x, y, w) for x, y, _, w in words if w in ("M", "W", "F")]
        if not marks:
            continue
        sex_x = Counter(round(x) for x, _, _ in marks).most_common(1)[0][0]
        marks = [m for m in marks if abs(m[0] - sex_x) <= 6]
        # Wage cells sit right of the sex column. Cells within 3 points vertically form a row.
        lines = []
        for y, x, w in sorted((y, (x0 + x1) / 2, w) for x0, y, x1, w in words
                              if x0 > sex_x + 8 and (AWI_NUMBER.match(w) or w == "-")):
            if lines and y - lines[-1][0][-1] <= 3:
                lines[-1][0].append(y)
                lines[-1][1].append((x, w))
            else:
                lines.append(([y], [(x, w)]))
        lines = [(float(np.mean(ys)), cells) for ys, cells in lines if len(cells) >= 12]
        assert all(len(cells) == 13 for _, cells in lines), path.name
        if lines:
            columns = np.median([sorted(x for x, _ in cells) for _, cells in lines], axis=0)
        # Occupation names sit in the column left of the sex marker.
        labels = [(y, AWI_OCCUPATIONS[w]) for x0, y, _, w in words
                  if 185 <= x0 < sex_x - 4 and w in AWI_OCCUPATIONS]
        events = []
        for x0, y, x1, w in words:
            if x0 < 60 and re.fullmatch(r"(State|District)\s*:?", w, re.I):
                name = " ".join(t for tx, ty, _, t in sorted(words)
                                if abs(ty - y) <= 2.5 and x1 - 1 < tx < 180 and t != ":")
                events.append((y, w.rstrip(":").lower(), name.strip(": ")))
        spacing = float(np.median(np.diff([y for y, _ in lines]))) if len(lines) > 1 else 15.0
        used, first = set(), True
        for y, cells in lines:
            k = min(range(len(marks)), key=lambda i: abs(marks[i][1] - y))
            assert abs(marks[k][1] - y) <= 7 and k not in used, (path.name, page.number)
            used.add(k)
            sex = "men" if marks[k][2] == "M" else "women"
            occupation = min(labels, key=lambda t: abs(t[0] - y))[1]
            # A women's row sits directly under the men's row of the same occupation, and
            # the older layout prints the occupation name beside the men's row only.
            if sex == "women" and pending is not None and (first or y - pending[0] < 1.6 * spacing):
                occupation = pending[1]
            pending = (y, occupation) if sex == "men" else None
            first = False
            wage = [np.nan] * 13
            for x, w in cells:
                wage[int(np.argmin(np.abs(columns - x)))] = np.nan if w == "-" else float(w)
            events.append((y, "row", (sex, occupation, wage[:12])))
        assert len(used) == len(marks), (path.name, page.number)
        for _, kind, payload in sorted(events, key=lambda e: e[0]):
            if kind == "state":
                state, district = payload.upper(), None
            elif kind == "district":
                district = payload
            elif state == "BIHAR":
                sex, occupation, wage = payload
                rows.append({"district": district, "sex": sex, "occupation": occupation,
                             **dict(zip(AWI_MONTHS, wage))})
    return pd.DataFrame(rows)


def awi_state_row(path, page):
    """Bihar's twelve monthly averages as printed in a state summary table."""
    tokens = pymupdf.open(path)[page].get_text().split()
    start = next(i for i, token in enumerate(tokens) if token.upper() == "BIHAR") + 1
    values = tokens[start:start + 12]
    assert all(v == "-" or AWI_NUMBER.match(v) for v in values), (path.name, values)
    return [np.nan if v == "-" else float(v) for v in values]


def wages():
    """District-month daily wage by occupation and sex, averaged over reporting centres."""
    frames, checks = [], []
    for path in sorted((DATA / "awi_wages" / "raw").glob("awi_*_bihar.pdf")):
        start = int(path.name[4:8])  # agricultural year 2018-19 runs July 2018 to June 2019
        rows = awi_rows(path)
        key = rows.district.map(normalize)
        rows["district_key"] = key.map(AWI_DISTRICTS).fillna(key).map(district_key)
        # The publisher's state table is the mean over centre rows of the four field operations.
        men = rows[rows.sex.eq("men") & rows.occupation.isin(AWI_FIELD)][AWI_MONTHS].mean()
        checks.append(pd.DataFrame({"agri_year_start": start, "month": AWI_MONTHS, "parsed": men.to_numpy(),
                                    "printed": awi_state_row(path, 0)}))
        long = rows.melt(["district_key", "sex", "occupation"], AWI_MONTHS, "month", "wage").dropna()
        long = long.groupby(["district_key", "sex", "occupation", "month"]).wage.agg(["mean", "size"])
        long = long.rename(columns={"mean": "wage_inr_per_day", "size": "centre_rows"}).reset_index()
        long.insert(1, "agri_year_start", start)
        long.insert(2, "year", start + (long.month < 7))
        frames.append(long)
    out = pd.concat(frames).sort_values(["agri_year_start", "district_key", "sex", "occupation", "year", "month"])
    assert set(out.district_key) <= set(pulse_districts())
    check = pd.concat(checks).dropna()
    # The parse reproduces the printed Bihar averages for men's field labour.
    assert ((check.parsed - check.printed).abs() <= 1).mean() > 0.95, check
    return out, check


def public_works():
    """MGNREGA employment by district and financial year, summed over gram panchayats."""
    d = pd.read_csv(DATA / "mgnrega_employment" / "raw" / "employment_generated_gp_year_bihar.csv",
                    low_memory=False)
    assert d.state_name.eq("Bihar").all() and not d.drop(columns="id").duplicated().any()
    d["district_key"] = d.district_name.map(district_key)
    d["fy_start"] = d.year.str[:4].astype(int)  # financial year 2018-2019 runs April 2018 to March 2019
    d["persondays"] = d.emp_avail_central_persondays + d.emp_avail_states_persondays
    out = d.groupby(["district_key", "fy_start"]).agg(
        gram_panchayats=("gp_name", "size"),
        households_demanding_work=("emp_demand_hh", "sum"),
        households_worked=("emp_avail_hh", "sum"),
        persons_worked=("emp_avail_pers", "sum"),
        persondays=("persondays", "sum"),
        households_100_days=("fam_completed_100_days", "sum"),
    ).reset_index()
    assert set(out.district_key) == set(pulse_districts()) and not out.duplicated(["district_key", "fy_start"]).any()
    return out


if __name__ == "__main__":
    crops().to_csv(DATA / "bihar_des_crops" / "district_crop_year.csv", index=False)
    wage, wage_check = wages()
    wage.round({"wage_inr_per_day": 2}).to_csv(DATA / "awi_wages" / "district_month.csv", index=False)
    wage_check.round(2).to_csv(DATA / "awi_wages" / "state_table_check.csv", index=False)
    public_works().to_csv(DATA / "mgnrega_employment" / "district_fy.csv", index=False)
    rainfall().round({"rain_mm": 3}).to_csv(
        DATA / "chirps_rainfall" / "district_month.csv", index=False
    )
    centroids().round(4).to_csv(DATA / "boundaries" / "bihar_district_centroids.csv", index=False)
