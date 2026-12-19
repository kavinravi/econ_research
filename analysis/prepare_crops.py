"""District crop area, production and yield for every state, from the Directorate of
Economics and Statistics (Ministry of Agriculture and Farmers Welfare) APY reports.

`python prepare_crops.py fetch` downloads one report per state and agricultural year into
data/des_crops_apy/raw/, with the copy of the Ministry's UPAg district table that carries
the two years after the reports end. `python prepare_crops.py` rebuilds the tidy tables
from them and `python prepare_crops.py check` prints the checks against other sources.
"""

import hashlib
import http.cookiejar
import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

import lxml.html
import numpy as np
import pandas as pd
from prepare_pulse import DATA, normalize

ROOT = DATA / "des_crops_apy"
RAW = ROOT / "raw"
AGENT = "research-data-fetch/1.0"
SITE = "https://data.desagri.gov.in"
FORM = SITE + "/website/crops-apy-report-web"
REPORT = SITE + "/report/crop/horizontal_crop_vertical_year"
LOOKUP = SITE + "/postReq"
# The site's certificate chains to Let's Encrypt "Root YR", which older trust stores lack.
# Let's Encrypt publishes that root cross-signed by ISRG Root X1, which they do hold.
CROSS_SIGN = "https://letsencrypt.org/certs/gen-y/root-yr-by-x1.pem"
CROSS_SIGN_FILE = "letsencrypt_root-yr-by-x1.pem"
# State codes of the report form. 25 and 26 are the two union territories merged into 38.
STATES = {
    35: "Andaman and Nicobar Islands", 28: "Andhra Pradesh", 12: "Arunachal Pradesh", 18: "Assam",
    10: "Bihar", 4: "Chandigarh", 22: "Chhattisgarh", 26: "Dadra and Nagar Haveli",
    25: "Daman and Diu", 7: "Delhi", 30: "Goa", 24: "Gujarat", 6: "Haryana", 2: "Himachal Pradesh",
    1: "Jammu and Kashmir", 20: "Jharkhand", 29: "Karnataka", 32: "Kerala", 37: "Ladakh",
    31: "Lakshadweep", 23: "Madhya Pradesh", 27: "Maharashtra", 14: "Manipur", 17: "Meghalaya",
    15: "Mizoram", 13: "Nagaland", 21: "Odisha", 34: "Puducherry", 3: "Punjab", 8: "Rajasthan",
    11: "Sikkim", 33: "Tamil Nadu", 36: "Telangana",
    38: "The Dadra & Nagar Haveli and Daman and Diu", 16: "Tripura", 9: "Uttar Pradesh",
    5: "Uttarakhand", 19: "West Bengal",
}
# Agricultural year 2018-19 (July 2018 to June 2019) is 2018 here. The form offers years
# to 2022-23. The two later years are requested as well, to record that they are empty.
YEARS = (*range(2017, 2025), *range(2013, 2017))
# The same DES district table as republished on the Ministry's UPAg portal ("DES District-wise
# Complete Dataset Report", upag.gov.in/dash-reports/desdistrictwisecompletedatasetreport),
# which runs to 2024-25. UPAg refuses scripted requests, so this is the copy India Data
# Portal (Indian School of Business) took from that report on 6 October 2026.
MIRROR = ("https://ckan.indiadataportal.com/dataset/5b8f4660-52d2-4edf-824b-1af41d290498/resource/"
          "9668b3f8-8e23-45a5-b290-4193cbacc670/download/cropwise-area-production-yield-upag.csv")
MIRROR_FILE = "idp_cropwise-area-production-yield-upag.csv"


def report_fields(code, year):
    """The form fields behind 'all districts, all crops, all seasons' for one state and year."""
    return {
        "reportformat": "horizontal_crop_vertical_year",
        "fltrstates[]": str(code),
        "fltrdistricts[]": "all",
        "fltrcrops[]": "",
        "fltrstartyear": str(year),
        "fltrendyear": str(year),
        "fltrrptformat": "scrview",
    }


def district_fields(code):
    """The form's own request for the districts of one state, with their district codes."""
    return {"type": "getsubBycode", "codetype": "fltrstates", "code": str(code), "page": "report"}


class _Portal:
    """A session of the report form: its cookies and the token every POST must carry."""

    def __init__(self):
        pem = RAW / CROSS_SIGN_FILE
        if not pem.exists():
            pem.write_bytes(_get(CROSS_SIGN))
            time.sleep(1)
        self.context = ssl.create_default_context()
        self.context.load_verify_locations(cafile=pem)
        self.renew()

    def renew(self):
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=self.context),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        )
        self.opener.addheaders = [("User-Agent", AGENT)]
        with self.opener.open(FORM, timeout=120) as response:
            page = response.read()
        self.token = re.search(rb'id="hdnrltoken" name="_token" value="([^"]+)"', page).group(1).decode()

    def post(self, url, fields, complete, label):
        """POST until `complete(body)` holds. A failed attempt backs off and renews the session."""
        for attempt in range(5):
            data = urllib.parse.urlencode(fields | {"_token": self.token}).encode()
            try:
                with self.opener.open(url, data, timeout=300) as response:
                    body = response.read()
                if complete(body):
                    return body
                problem = f"unexpected body of {len(body)} bytes"
            except urllib.error.HTTPError as error:
                problem = f"HTTP {error.code}"
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as error:
                problem = f"{type(error).__name__}: {error}"
            wait = 10 * 2 ** attempt
            print(f"  {label}: {problem}; retry in {wait}s", file=sys.stderr)
            time.sleep(wait)
            self.renew()
        raise RuntimeError(f"{label}: gave up after 5 attempts")


def _get(url):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=600) as response:
        return response.read()


def fetch(years=YEARS, pause=1.5):
    """Download whatever is not already in raw/: the mirror table, then from the report form
    the district list of every state and the report of every state and year. One request
    at a time, `pause` seconds apart."""
    RAW.mkdir(parents=True, exist_ok=True)
    if not (RAW / MIRROR_FILE).exists():
        (RAW / MIRROR_FILE).write_bytes(_get(MIRROR))
        time.sleep(pause)
    portal = _Portal()
    time.sleep(pause)
    jobs = [(RAW / f"districts_{code:02d}.json", LOOKUP, district_fields(code), lambda b: b.startswith(b'{"status":1,'))
            for code in sorted(STATES)]
    jobs += [(RAW / f"apy_{code:02d}_{year}.html", REPORT, report_fields(code, year),
              lambda b: b'id="apyreport"' in b and b.rstrip().endswith(b"</div>"))
             for year in years for code in sorted(STATES)]
    for path, url, fields, complete in jobs:
        if path.exists():
            continue
        body = portal.post(url, fields, complete, path.name)
        path.write_bytes(body)
        print(f"{path.name}: {len(body)} bytes", file=sys.stderr)
        time.sleep(pause)


LABEL = re.compile(r"^(Area|Production|Yield) \((.+)\)$")
NUMBERED = re.compile(r"^\d+\.\s*")


def spaced(name):
    return " ".join(name.split())


def parse_report(html):
    """Rows of one report. Its header gives crop, then season, then three columns whose
    labels carry the units. A body row is one district and year."""
    table = lxml.html.fromstring(html).get_element_by_id("apyreport")
    head = table.xpath("./thead/tr")

    def spans(row):
        return [(th.text_content().strip(), int(th.get("colspan", 1))) for th in row.xpath("./th")]

    crops = [name for name, n in spans(head[0])[3:] for _ in range(n)]
    seasons = [name for name, n in spans(head[1]) for _ in range(n)]
    labels = [LABEL.match(name).groups() for name, _ in spans(head[2])]
    assert len(crops) == len(seasons) == len(labels) and len(labels) % 3 == 0
    rows, state, district = [], None, None
    for tr in table.xpath("./tbody/tr"):
        cells = [td.text_content().strip() for td in tr.xpath("./td")]
        if cells == ["No Data Found"]:
            continue
        # The state cell spans all rows and the district cell all of its years.
        lead, values = cells[: len(cells) - len(labels)], cells[len(cells) - len(labels):]
        assert 1 <= len(lead) <= 3, cells[:4]
        if len(lead) == 3:
            state = NUMBERED.sub("", lead[0])
        if len(lead) >= 2:
            district = spaced(NUMBERED.sub("", lead[-2]))
        start, end = map(int, re.fullmatch(r"(\d{4}) - (\d{4})", lead[-1]).groups())
        assert end == start + 1
        for k in range(0, len(labels), 3):
            area, production, rate = (float(v.replace(",", "")) if v else None for v in values[k:k + 3])
            if area is None and production is None and rate is None:
                continue
            assert [labels[k + i][0] for i in range(3)] == ["Area", "Production", "Yield"]
            assert labels[k][1] == "Hectare"
            rows.append((state, district, start, seasons[k], crops[k], area, production,
                         labels[k + 1][1], rate, labels[k + 2][1]))
    return rows


COLUMNS = ["state", "district", "agri_year_start", "season", "crop", "area_ha", "production",
           "production_unit", "yield", "yield_unit"]


def district_list():
    """The form's district lists. The district codes are Local Government Directory codes."""
    listed = pd.DataFrame([d for path in sorted(RAW.glob("districts_*.json"))
                           for d in json.loads(path.read_text())["dtlist"]])
    listed["districtname"] = listed.districtname.map(spaced)  # a few names carry stray spaces
    return listed


def district_codes():
    """(state code, district name) to district code. Reports for the years before a state
    was divided list a district under its former state, which the list names as the parent."""
    listed = district_list()
    out = {(d.statecode, d.districtname): d.districtcode for d in listed.itertuples()}
    for d in listed.dropna(subset="parent_state").itertuples():
        out.setdefault((int(d.parent_state), d.districtname), d.districtcode)
    return out


def reports():
    """Every row of the downloaded reports, with the state and district codes of the form."""
    codes, rows = district_codes(), []
    for path in sorted(RAW.glob("apy_*.html")):
        state_code, year = map(int, path.stem.split("_")[1:])
        for row in parse_report(path.read_bytes().decode("utf-8")):
            assert row[0] == STATES[state_code] and row[2] == year, (path.name, row)
            rows.append((state_code, codes[state_code, row[1]], *row))
    return pd.DataFrame(rows, columns=["state_code", "district_code", *COLUMNS])


# The mirror's crop names for the report's crops. Its "Other Pulses" is a total that matches
# no single report crop.
MIRROR_CROPS = {
    "Rice": "Rice", "Wheat": "Wheat", "Maize": "Maize", "Bajra": "Bajra", "Jowar": "Jowar", "Ragi": "Ragi",
    "Barley": "Barley", "Small Millets": "Small millets", "Gram": "Gram", "Tur": "Arhar/Tur",
    "Moong": "Moong(Green Gram)", "Urad": "Urad", "Lentil": "Masoor", "Other Pulses": "Other pulses",
    "Groundnut": "Groundnut", "Rapeseed & Mustard": "Rapeseed &Mustard", "Soybean": "Soyabean",
    "Sesamum": "Sesamum", "Sunflower": "Sunflower", "Safflower": "Safflower", "Castorseed": "Castor seed",
    "Linseed": "Linseed", "Nigerseed": "Niger seed", "Cotton": "Cotton(lint)", "Jute": "Jute",
    "Mesta": "Mesta", "Sannhemp": "Sannhamp", "Sugarcane": "Sugarcane", "Tobacco": "Tobacco",
    "Guarseed": "Guar seed",
}
# The mirror gives every production in tonnes, with the report's bales turned into tonnes at
# these weights, and every yield in kg per hectare.
BALE_TONNES = {"Cotton(lint)": 0.17, "Jute": 0.18, "Mesta": 0.18}
# Through 2022-23 the mirror is the reports with their six seasons filed under three (Autumn
# as Kharif, Winter as Rabi, Whole Year as Rabi for these crops and Kharif for the rest) and
# with Moth added to Moong. `mirror_agreement` measures that.
RABI_WHOLE_YEAR = {"Gram", "Wheat", "Rapeseed &Mustard"}


def mirror():
    table = pd.read_csv(RAW / MIRROR_FILE)
    assert not table.duplicated(["year", "state_code", "district_name", "season", "crop_name"]).any()
    table["agri_year_start"] = table.year.str[:4].astype(int)
    assert (table.year == table.agri_year_start.astype(str) + "-" + (table.agri_year_start + 1).astype(str)).all()
    table["crop"] = table.crop_name.map(MIRROR_CROPS)
    assert table.crop.notna().all()
    return table


def mirror_rows(des, years):
    """The mirror's rows for `years` under the report's state, district and crop names and
    in the report's units. The season stays the mirror's own (Kharif, Rabi or Summer): from
    2023-24 it no longer follows the reports' seasons, and eastern states' Autumn and Winter
    rice are both under Kharif. From 2023-24 its Moong also falls to the reports' Moong alone
    in Rajasthan while its Other Pulses rise by about the Moth area, so Moth appears to have
    moved there."""
    t = mirror()
    t = t[t.agri_year_start.isin(years)].copy()
    t["state"] = t.state_code.map(STATES)
    assert (t.state.map(normalize) == t.state_name.map(normalize)).all()
    # The report's name for the same district code. Two Puducherry districts have no code
    # in the mirror and carry the report's names already.
    listed = district_list().sort_values("active_year", na_position="first")
    names = listed.drop_duplicates("districtcode", keep="last").set_index("districtcode").districtname
    seen = des.sort_values("agri_year_start").drop_duplicates("district_code", keep="last")
    names = seen.set_index("district_code").district.combine_first(names)
    t["district"] = t.district_code.map(names).fillna(t.district_name.where(t.district_code.isna()))
    by_name = district_codes()
    assert all((state, name) in by_name for state, name in
               t.loc[t.district_code.isna(), ["state_code", "district"]].itertuples(index=False))
    assert t.district.notna().all() and not t.district.str.endswith("Total").any()
    bale = t.crop.map(BALE_TONNES)
    t["area_ha"] = t.area
    t["production"] = (t.production / bale.fillna(1)).round(2)
    t["production_unit"] = bale.notna().map({True: "Bales", False: "Tonnes"})
    t["yield"] = (t["yield"] / 1000 / bale.fillna(1)).round(3)
    t["yield_unit"] = bale.notna().map({True: "Bales/Hectare", False: "Tonne/Hectare"})
    return t[COLUMNS]


def mirror_agreement(des):
    """By year, the share of mirror rows that the reports reproduce (area within half a
    hectare and production within 0.2 per cent) once filed the mirror's way."""
    d = des[des.crop.isin([*MIRROR_CROPS.values(), "Moth"])].copy()
    d["crop"] = d.crop.replace({"Moth": "Moong(Green Gram)"})
    whole = d.crop.isin(RABI_WHOLE_YEAR).map({True: "Rabi", False: "Kharif"})
    d["season"] = d.season.replace({"Autumn": "Kharif", "Winter": "Rabi"}).where(d.season.ne("Whole Year"), whole)
    d["tonnes"] = d.production * d.crop.map(BALE_TONNES).fillna(1)
    keys = ["agri_year_start", "district_code", "crop", "season"]
    d = d.groupby(keys)[["area_ha", "tonnes"]].sum(min_count=1).reset_index()
    m = mirror().merge(d, on=keys, how="inner")
    same = (np.isclose(m.area, m.area_ha, rtol=1e-4, atol=0.51) | (m.area.isna() & m.area_ha.isna())) & \
           (np.isclose(m.production, m.tonnes, rtol=2e-3, atol=0.51) | (m.production.isna() & m.tonnes.isna()))
    rows = mirror().query("crop != 'Other pulses'").groupby("agri_year_start").size()
    return pd.DataFrame({"mirror_rows": rows, "same_in_reports": same.groupby(m.agri_year_start).sum()}).dropna()


def crops_india():
    """One row per state, district, agricultural year, season and crop: the reports to
    their last year (2022-23), then the mirror (2023-24 and 2024-25). Names and units are
    the reports' own, lower-cased. Seasons are each source's own."""
    des = reports()
    # Delhi is reported as one state-wide row, which is not a district.
    assert set(des.loc[des.district.str.endswith("Total"), "state"]) <= {"Delhi"}
    des = des[~des.district.str.endswith("Total")]
    later = sorted(set(mirror().agri_year_start) - set(range(des.agri_year_start.max() + 1)))
    out = pd.concat([des[COLUMNS], mirror_rows(des, later)], ignore_index=True)
    for column in ("state", "district", "crop"):
        out[column] = out[column].map(normalize)
    for column in ("season", "production_unit", "yield_unit"):
        out[column] = out[column].str.lower()
    keys = ["state", "district", "agri_year_start", "season", "crop"]
    assert not out.duplicated(keys).any() and out[keys].notna().all().all()
    return out.sort_values(keys)


# The payments data file the three union territory districts under one merged territory
# and Kargil and Leh under Ladakh, whatever the year.
PULSE_STATES = {
    "dadra and nagar haveli": "dadra and nagar haveli and daman and diu",
    "daman and diu": "dadra and nagar haveli and daman and diu",
    "the dadra and nagar haveli and daman and diu": "dadra and nagar haveli and daman and diu",
}
PULSE_MOVED = {("jammu and kashmir", "kargil"): "ladakh", ("jammu and kashmir", "leh ladakh"): "ladakh"}
# Report name to payments name, both normalized, by payments state. Each pair is one
# district under two spellings or under its former and present official name.
PULSE_ALIASES = {
    "andaman and nicobar islands": {"nicobars": "nicobar", "south andamans": "south andaman"},
    "andhra pradesh": {
        "anantapur": "ananthapuramu", "kadapa": "ysr kadapa", "konaseema": "dr br ambedkar konaseema",
        "spsr nellore": "sri potti sriramulu nellore", "sri sathya sai": "sri sathyasai",
        "visakhapatanam": "visakhapatnam",
    },
    "arunachal pradesh": {"leparada": "lepa rada"},
    "assam": {
        "kamrup metro": "kamrup metropolitan", "karimganj": "sribhumi", "marigaon": "morigaon",
        "south salmara mancachar": "south salmara mankachar",
    },
    "bihar": {"kaimur bhabua": "kaimur", "purnia": "purnea"},
    "chhattisgarh": {
        "baloda bazar": "balodabazar bhatapara", "balrampur": "balrampur ramanujganj",
        "gariyaband": "gariaband", "gaurella pendra marwahi": "gaurela pendra marwahi",
        "kanker": "north bastar kanker", "khairgarh chhuikhadan gandai": "khairagarh chhuikhadan gandai",
        "manendragarh chirimiri bharatpur": "manendragarh chirmiri bharatpur",
    },
    "gujarat": {
        "ahmadabad": "ahmedabad", "banas kantha": "banaskantha", "dang": "dangs", "dohad": "dahod",
        "panch mahals": "panchmahals", "sabar kantha": "sabarkantha",
    },
    "haryana": {"charki dadri": "charkhi dadri", "gurgaon": "gurugram", "mewat": "nuh"},
    "himachal pradesh": {"lahul and spiti": "lahaul and spiti"},
    "jammu and kashmir": {"badgam": "budgam", "bandipora": "bandipore", "rajauri": "rajouri"},
    "jharkhand": {
        "east singhbum": "east singhbhum", "hazaribagh": "hazaribag", "sahebganj": "sahibganj",
        "saraikela kharsawan": "seraikela kharsawan",
    },
    "karnataka": {
        "bagalkot": "bagalkote", "bangalore rural": "bengaluru rural", "belgaum": "belagavi",
        "bellary": "ballari", "bijapur": "vijayapura", "chikballapur": "chikkaballapur",
        "chikmagalur": "chikkamagaluru", "dakshin kannad": "dakshina kannada", "davangere": "davanagere",
        "gulbarga": "kalaburagi", "mysore": "mysuru", "ramanagara": "bengaluru south",
        "shimoga": "shivamogga", "tumkur": "tumakuru", "uttar kannad": "uttara kannada",
        "vijayanagar": "vijayanagara", "yadgir": "yadgiri",
    },
    "kerala": {"kasaragod": "kasargod"},
    "madhya pradesh": {"hoshangabad": "narmadapuram", "pandhurma": "pandhurna"},
    "maharashtra": {"chhatrapati sambhajinagar": "chhatrapati sambhaji nagar"},
    "mizoram": {"saiha": "siaha"},
    "nagaland": {"nuiland": "niuland"},
    "odisha": {
        "anugul": "angul", "baleshwar": "balasore", "jagatsinghapur": "jagatsinghpur",
        "jajapur": "jajpur", "sonepur": "subarnapur",
    },
    "puducherry": {"pondicherry": "puducherry"},
    "punjab": {
        "firozepur": "ferozepur", "muktsar": "sri muktsar sahib",
        "nawanshahr": "shaheed bhagat singh nagar", "s a s nagar": "sas nagar",
    },
    "rajasthan": {
        "didwana kuchaman": "deedwana kuchaman", "ganganagar": "sri ganganagar",
        "khairtal tijara": "khairthal tijara", "salumbar": "salumber",
    },
    "sikkim": {"geyzing": "gyalshing"},
    "tamil nadu": {
        "kanchipuram": "kancheepuram", "thenkasi": "tenkasi", "thiruvallur": "tiruvallur",
        "thiruvarur": "tiruvarur", "villupuram": "viluppuram",
    },
    "telangana": {
        "bhadradri": "bhadradri kothagudem", "jagitial": "jagtial", "jangoan": "jangaon",
        "jayashankar": "jayashankar bhupalpally", "jogulamba": "jogulamba gadwal",
        "komaram bheem asifabad": "kumuram bheem asifabad", "mahbubnagar": "mahabubnagar",
        "medchal": "medchal malkajgiri", "narayanapet": "narayanpet", "rajanna": "rajanna sircilla",
        "rangareddi": "rangareddy", "yadadri": "yadadri bhuvanagiri",
    },
    "uttar pradesh": {
        "allahabad": "prayagraj", "baghpat": "bagpat", "faizabad": "ayodhya",
        "gautam buddha nagar": "gautambuddha nagar", "kheri": "lakhimpur kheri",
        "kushi nagar": "kushinagar", "rae bareli": "raebareli", "sant kabeer nagar": "sant kabir nagar",
        "sant ravidas nagar": "bhadohi", "siddharth nagar": "siddharthnagar",
    },
    "uttarakhand": {
        "rudra prayag": "rudraprayag", "udam singh nagar": "udham singh nagar",
        "uttar kashi": "uttarkashi",
    },
    "west bengal": {
        "24 paraganas north": "north twenty four parganas", "24 paraganas south": "south twenty four parganas",
        "coochbehar": "cooch behar", "dinajpur dakshin": "dakshin dinajpur", "dinajpur uttar": "uttar dinajpur",
        "maldah": "malda", "medinipur east": "purba medinipur", "medinipur west": "paschim medinipur",
    },
}


def pulse_match(crops):
    """Each (state, district) of the crop table against the payments districts, by name only.
    A district that was later divided keeps its name here, so a name match does not mean
    the same boundary in every year."""
    pulse = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz", usecols=["state", "district"])
    pulse = pulse.drop_duplicates()
    assert pulse.district.str.endswith(" district").all()
    labels = {(s, normalize(d).removesuffix(" district")): d for s, d in pulse.itertuples(index=False)}
    assert len(labels) == len(pulse)
    for state, aliases in PULSE_ALIASES.items():
        assert all((state, target) in labels for target in aliases.values()), state
    rows = []
    for state, district in crops[["state", "district"]].drop_duplicates().itertuples(index=False):
        there = PULSE_MOVED.get((state, district), PULSE_STATES.get(state, state))
        alias = PULSE_ALIASES.get(there, {}).get(district)
        if (there, district) in labels:
            how, label = ("exact" if there == state else "alias"), labels[there, district]
        elif alias:
            how, label = "alias", labels[there, alias]
        else:
            how, there, label = "unmatched", "", ""
        rows.append((state, district, there, label, how))
    out = pd.DataFrame(rows, columns=["state", "district", "pulse_state", "pulse_district", "how"])
    return out.sort_values(["state", "district"])


def sources_addendum():
    """One record per raw file, in the column layout of data/sources.csv."""
    rows = []
    for path in sorted(RAW.iterdir()):
        body, stem = path.read_bytes(), path.stem.split("_")
        if path.name == CROSS_SIGN_FILE:
            url = CROSS_SIGN
            form = ("original PEM certificate: Let's Encrypt Root YR cross-signed by ISRG Root X1, "
                    "added to the trust store to verify data.desagri.gov.in")
        elif path.name == MIRROR_FILE:
            url = MIRROR
            form = ("original CSV: India Data Portal copy, taken by it on 6 October 2026, of the UPAg "
                    "'DES District-wise Complete Dataset Report' "
                    "(https://upag.gov.in/dash-reports/desdistrictwisecompletedatasetreport), "
                    "with its production in tonnes and yield in kg per hectare")
        elif stem[0] == "districts":
            url, code = LOOKUP, int(stem[1])
            form = (f"JSON response to POST {json.dumps(district_fields(code))} (district list of "
                    f"{STATES[code]}) from the public APY report form {FORM}")
        else:
            url, code, year = REPORT, int(stem[1]), int(stem[2])
            empty = "; the response is the form's 'No Data Found' table" * (b"No Data Found" in body)
            form = (f"HTML response to POST {json.dumps(report_fields(code, year))} ({STATES[code]}, "
                    f"{year}-{year + 1}, all districts, crops and seasons) from the public APY report "
                    f"form {FORM}{empty}")
        rows.append({
            "source_file": path.relative_to(DATA).as_posix(),
            "retrieved": date.fromtimestamp(path.stat().st_mtime).isoformat(),
            "source_url": url,
            "snapshot_form": form,
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        })
    return pd.DataFrame(rows)


# All-India production in million tonnes from the Ministry's Final Estimates: 2022-23 as
# released 18 October 2023 (pib.gov.in/PressReleasePage.aspx?PRID=1968931) and 2023-24 as
# released 25 September 2024 (PRID=2058534).
OFFICIAL = {(2022, "rice"): 135.755, (2022, "wheat"): 110.554, (2023, "rice"): 137.825, (2023, "wheat"): 113.292}
# The Bihar directorate's season names for the report's, and for the mirror's from 2023-24.
BIHAR_SEASONS = {("rice", "aghani"): ("winter", "kharif"), ("rice", "bhadai"): ("autumn", "kharif"),
                 ("rice", "garma"): ("summer", "summer"), ("wheat", "rabi"): ("rabi", "rabi")}


def bihar_gaps(crops, match):
    """Bihar rice and wheat by district, year and season against the state directorate's
    own table (data/bihar_des_crops). Gaps are this table over the state's, minus one."""
    state = pd.read_csv(DATA / "bihar_des_crops" / "district_crop_year.csv")
    state = state[state.crop.isin(["rice", "wheat"])].copy()
    ours = state.agri_year_start.le(2022).map({True: 0, False: 1})
    state["season"] = [BIHAR_SEASONS[c, s][k] for c, s, k in zip(state.crop, state.season, ours)]
    keys = ["district_key", "agri_year_start", "crop", "season"]
    state = state.groupby(keys)[["area_ha", "production_mt"]].sum().reset_index()
    names = match[match.state.eq("bihar")].set_index("district").pulse_district.str.removesuffix(" district")
    mine = crops[crops.state.eq("bihar") & crops.crop.isin(["rice", "wheat"])].copy()
    mine["district_key"] = mine.district.map(names)
    both = mine.merge(state, on=keys, how="outer", suffixes=("", "_state"), indicator=True)
    both["area_gap"] = both.area_ha / both.area_ha_state - 1
    both["production_gap"] = both.production / both.production_mt - 1
    return both


def check():
    crops = pd.read_csv(ROOT / "district_crop_season_year.csv")
    match = pd.read_csv(ROOT / "pulse_district_match.csv")
    pd.set_option("display.width", 250, "display.max_rows", 500, "display.max_columns", 30)
    gaps = bihar_gaps(crops, match)
    gaps = gaps[gaps.agri_year_start.between(2014, 2024)]
    print("Bihar rows by presence (left_only: here only, right_only: state table only)")
    print(gaps.groupby(["crop", "season", "_merge"], observed=True).size().unstack(fill_value=0))
    paired = gaps[gaps._merge.eq("both") & gaps.production_mt.gt(0)]
    within = paired.assign(area_5=paired.area_gap.abs().le(0.05), production_5=paired.production_gap.abs().le(0.05))
    print(within.groupby(["crop", "season"])[["area_5", "production_5"]].agg(["size", "mean"]).round(3))
    print(within.groupby("agri_year_start")[["area_5", "production_5"]].agg(["size", "mean"]).round(3))
    print("all:", len(within), within[["area_5", "production_5"]].mean().round(4).to_dict())
    worst = paired.reindex(paired.production_gap.abs().sort_values(ascending=False).index).head(15)
    print(worst[["district_key", "agri_year_start", "crop", "season", "area_ha", "area_ha_state",
                 "production", "production_mt", "production_gap"]].round(3).to_string(index=False))
    totals = crops[crops.crop.isin(["rice", "wheat"])].groupby(["agri_year_start", "crop"]).production.sum() / 1e6
    print(pd.DataFrame({"district_sum_mt": totals.round(3), "official_mt": pd.Series(OFFICIAL)}).assign(
        ratio=lambda t: (t.district_sum_mt / t.official_mt).round(3)).to_string())
    districts = crops.drop_duplicates(["state", "district", "agri_year_start"])
    print(districts.groupby("agri_year_start").agg(states=("state", "nunique"), districts=("district", "size")))
    print(districts.groupby(["state", "agri_year_start"]).size().unstack(fill_value=0).to_string())
    print(match.how.value_counts().to_string())
    pulse = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz", usecols=["state", "district"]).drop_duplicates()
    found = set(zip(match.pulse_state, match.pulse_district))
    left = pulse[[key not in found for key in zip(pulse.state, pulse.district)]]
    print(len(pulse), "payments districts,", len(left), "without a crop district")
    print(left.groupby("state").district.agg(["size", ", ".join]).to_string())


if __name__ == "__main__":
    if sys.argv[1:] == ["fetch"]:
        fetch()
    elif sys.argv[1:] == ["check"]:
        check()
    else:
        crops = crops_india()
        crops.to_csv(ROOT / "district_crop_season_year.csv", index=False)
        pulse_match(crops).to_csv(ROOT / "pulse_district_match.csv", index=False)
        sources_addendum().to_csv(ROOT / "sources_addendum.csv", index=False)
