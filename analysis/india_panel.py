"""Assemble the national district panel: payments, rainfall measures and district traits."""

import re

import numpy as np
import pandas as pd
from prepare_pulse import DATA, normalize

BASE = (1991, 2020)  # years that define normal rainfall for the district measures
KEY = ["state", "district"]

# India Meteorological Department subdivisions. States that lie wholly in one subdivision:
WHOLE = {
    "andaman and nicobar islands": "Andaman & Nicobar Islands", "arunachal pradesh": "Arunachal Pradesh",
    "assam": "Assam and Meghalaya", "meghalaya": "Assam and Meghalaya",
    "nagaland": "Nagaland, Manipur, Mizoram and Tripura", "manipur": "Nagaland, Manipur, Mizoram and Tripura",
    "mizoram": "Nagaland, Manipur, Mizoram and Tripura", "tripura": "Nagaland, Manipur, Mizoram and Tripura",
    "sikkim": "Sub Himalayan West Bengal & Sikkim", "bihar": "Bihar", "jharkhand": "Jharkhand",
    "odisha": "Odisha", "chandigarh": "Haryana, Chandigarh and Delhi",
    "delhi": "Haryana, Chandigarh and Delhi", "haryana": "Haryana, Chandigarh and Delhi",
    "punjab": "Punjab", "himachal pradesh": "Himachal Pradesh", "uttarakhand": "Uttarakhand",
    "jammu and kashmir": "Jammu & Kashmir", "ladakh": "Jammu & Kashmir", "chhattisgarh": "Chhattisgarh",
    "goa": "Konkan and Goa", "kerala": "Kerala and Mahe", "lakshadweep": "Lakshadweep",
    "tamil nadu": "Tamil Nadu Puducherry and Karaikal", "telangana": "Telangana",
}
# States split between subdivisions: the default subdivision, then the districts of the others.
# Typed from the department's subdivision definitions; a district created since then follows
# the district it was carved from.
SPLIT = {
    "uttar pradesh": ("East Uttar Pradesh", {"West Uttar Pradesh": """agra, aligarh, amroha, auraiya,
        bagpat, bareilly, bijnor, budaun, bulandshahr, etah, etawah, firozabad, gautambuddha nagar,
        ghaziabad, hamirpur, hapur, hathras, jalaun, jhansi, kasganj, lalitpur, mahoba, mainpuri,
        mathura, meerut, moradabad, muzaffarnagar, pilibhit, rampur, saharanpur, sambhal,
        shahjahanpur, shamli"""}),
    "madhya pradesh": ("West Madhya Pradesh", {"East Madhya Pradesh": """anuppur, balaghat, chhatarpur,
        chhindwara, damoh, dindori, jabalpur, katni, maihar, mandla, mauganj, narsinghpur, niwari,
        pandhurna, panna, rewa, sagar, satna, seoni, shahdol, sidhi, singrauli, tikamgarh, umaria"""}),
    "rajasthan": ("East Rajasthan", {"West Rajasthan": """barmer, balotra, bikaner, churu, hanumangarh,
        jaisalmer, jalore, jodhpur, phalodi, nagaur, deedwana kuchaman, pali, sri ganganagar"""}),
    "maharashtra": ("Vidarbha", {
        "Konkan and Goa": "mumbai, mumbai suburban, thane, palghar, raigad, ratnagiri, sindhudurg",
        "Madhya Maharashtra": """ahilyanagar, dhule, jalgaon, kolhapur, nandurbar, nashik, pune, sangli,
            satara, solapur""",
        "Marathawada": """chhatrapati sambhaji nagar, beed, hingoli, jalna, latur, nanded, dharashiv,
            parbhani"""}),
    "karnataka": ("South Interior Karnataka", {
        "Coastal Karnataka": "dakshina kannada, udupi, uttara kannada",
        "North Interior Karnataka": """bagalkote, belagavi, bidar, vijayapura, dharwad, gadag,
            kalaburagi, haveri, koppal, raichur, yadgiri"""}),
    "andhra pradesh": ("Coastal Andhra Pradesh and Yanam", {"Rayalaseema": """ananthapuramu, annamayya,
        chittoor, kurnool, nandyal, sri sathyasai, tirupati, ysr kadapa"""}),
    "gujarat": ("Gujarat Region", {"Saurashtra and Kutch": """amreli, bhavnagar, botad, devbhumi dwarka,
        gir somnath, jamnagar, junagadh, kachchh, morbi, porbandar, rajkot, surendranagar"""}),
    "west bengal": ("Gangetic West Bengal", {"Sub Himalayan West Bengal & Sikkim": """alipurduar,
        cooch behar, dakshin dinajpur, darjeeling, jalpaiguri, kalimpong, malda, uttar dinajpur"""}),
    "puducherry": ("Tamil Nadu Puducherry and Karaikal", {
        "Kerala and Mahe": "mahe", "Coastal Andhra Pradesh and Yanam": "yanam"}),
    "dadra and nagar haveli and daman and diu": ("Gujarat Region", {"Saurashtra and Kutch": "diu"}),
}


def subdivision_of(state, district):
    key = normalize(district.removesuffix(" district"))
    if state in WHOLE:
        return WHOLE[state]
    default, others = SPLIT[state]
    for subdivision, text in others.items():
        if key in [" ".join(name.split()) for name in text.split(",")]:
            return subdivision
    return default


def payments():
    """District-quarter PhonePe counts and values for the districts that have a polygon."""
    p = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz")
    keep = pd.read_csv(DATA / "boundaries" / "india_district_match.csv")[KEY]
    p = p.merge(keep, on=KEY)
    p = p[p.transaction_count > 0].copy()
    p["log_count"] = np.log(p.transaction_count)
    p["log_value"] = np.log(p.transaction_value_inr)
    p["log_per_user"] = np.log(p.transaction_count / p.registered_users.where(p.registered_users > 0))
    return p[KEY + ["year", "quarter", "transaction_count", "log_count", "log_value", "log_per_user"]]


def rain_month(product="v3p0"):
    return pd.read_csv(DATA / "chirps_rainfall" / f"india_district_month_{product}.csv.gz")


def standardize(totals, by):
    """Anomaly in standard deviations and in percent of the 1991-2020 normal."""
    base = totals[totals.year.between(*BASE)].groupby(by).rain_mm.agg(["mean", "std"])
    out = totals.join(base, on=by)
    out["z"] = (out.rain_mm - out["mean"]) / out["std"]
    out["pct"] = 100 * (out.rain_mm / out["mean"] - 1)
    return out.drop(columns=["mean", "std"])


def monsoon(rain):
    """June to September total by district and year. A year counts only with all four months."""
    r = rain[rain.month.between(6, 9)]
    totals = r.groupby(KEY + ["year"]).rain_mm.agg(["sum", "size"]).reset_index()
    totals = totals[totals["size"].eq(4)].rename(columns={"sum": "rain_mm"}).drop(columns="size")
    return standardize(totals, KEY)


def quarterly(rain):
    """Calendar-quarter total by district. A quarter counts only with all three months."""
    r = rain.assign(quarter=(rain.month - 1) // 3 + 1)
    totals = r.groupby(KEY + ["year", "quarter"]).rain_mm.agg(["sum", "size"]).reset_index()
    totals = totals[totals["size"].eq(3)].rename(columns={"sum": "rain_mm"}).drop(columns="size")
    return standardize(totals, KEY + ["quarter"])


def traits():
    """Centroid, 2011 rural share and weather subdivision of each district."""
    t = pd.read_csv(DATA / "boundaries" / "india_district_centroids.csv").merge(
        pd.read_csv(DATA / "population" / "india_district_census_2011.csv"), on=KEY)
    t["subdivision"] = [subdivision_of(s, d) for s, d in zip(t.state, t.district)]
    return t


def imd_month():
    """Monthly rainfall of the 36 weather subdivisions from 1901, read from the saved pages
    and named by matching each page to the tidy table's 2019 values."""
    tidy = pd.read_csv(DATA / "imd_rainfall" / "subdivision_month.csv")
    key = tidy[tidy.year.eq(2019)].pivot(index="subdivision", columns="month", values="rain_mm")
    frames = []
    for path in sorted((DATA / "imd_rainfall" / "raw").glob("*.html")):
        html = path.read_text(encoding="utf-8", errors="replace")
        rows, normal = [], None
        for tr in re.findall(r"<tr.*?</tr>", html, flags=re.S):
            cells = [c.strip() for c in re.sub(r"<[^>]+>", "\t", tr).split("\t") if c.strip()]
            if len(cells) < 3:
                continue
            if cells[1] == "NORM":
                normal = pd.to_numeric(pd.Series(cells[2:14]), errors="coerce").to_numpy()
            elif cells[1] == "ACTL" and cells[0].isdigit():
                values = pd.to_numeric(pd.Series(cells[2:14]), errors="coerce").to_numpy()
                rows.append([int(cells[0]), *values, *[np.nan] * (12 - len(values))])
        if normal is None or not rows:
            continue
        table = pd.DataFrame(rows, columns=["year", *range(1, 13)]).set_index("year")
        if 2019 not in table.index:
            continue
        gap = (key - table.loc[2019].to_numpy()).abs().sum(axis=1)
        if gap.min() > 0.5:
            continue  # regional pages that are not one of the 36 subdivisions
        long = table.stack().rename("rain_mm").reset_index().rename(columns={"level_1": "month"})
        long["subdivision"] = gap.idxmin()
        long["normal_mm"] = long.month.map(dict(zip(range(1, 13), normal)))
        frames.append(long)
    out = pd.concat(frames, ignore_index=True)
    # One page repeats a year (Gangetic West Bengal, 2025), with identical values.
    out = out.drop_duplicates(["subdivision", "year", "month"]).reset_index(drop=True)
    assert out.subdivision.nunique() == 36
    return out
