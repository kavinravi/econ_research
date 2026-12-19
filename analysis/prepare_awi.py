"""District farm wages for every state in Agricultural Wages in India, 2014-15 to 2023-24.

The full annual volumes are fetched from the Wayback Machine captures listed in
data/sources.csv (the same captures the Bihar extracts were cut from) and parsed with a
generalised copy of prepare_bihar.awi_rows. Nothing here changes the Bihar outputs."""

import csv
import datetime
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

import numpy as np
import pandas as pd
import pymupdf
from prepare_bihar import ALIASES, AWI_DISTRICTS, AWI_FIELD, AWI_MONTHS, AWI_OCCUPATIONS
from prepare_pulse import DATA, normalize

RAW_FULL = DATA / "awi_wages" / "raw_full"
USER_AGENT = "research-data-fetch/1.0"
ORIGINAL = re.compile(r"pages (\d+), (\d+) and (\d+)-(\d+) of the original PDF \((\d+) bytes, sha256 ([0-9a-f]{64})\)")

# Later volumes print thousands separators ("1,000.00"); the Bihar pages never reach them.
NUMBER = re.compile(r"^\d{1,3}(,\d{3})+(\.\d+)?$|^\d+(\.\d+)?$")
# Andhra Pradesh, Jharkhand, Karnataka, Maharashtra and Telangana report one "FIELD LABOUR"
# rate in place of the four operations (explanatory note 5 of the volumes).
FIELD = AWI_FIELD + ["field_labour"]
STATES = {"orissa": "odisha", "uttrakhand": "uttarakhand", "uttarpradesh": "uttar pradesh",
          "himachal": "himachal pradesh"}  # the 2022-23 women's table cuts the name short

# AWI district spellings and the district of the payments data (2026 boundaries) each one
# names. Only spelling variants and renamings of a single present-day district are listed.
# Left out on purpose: BANGALORE (Karnataka, urban or rural not stated), BURDWAN (West Bengal,
# since split in two) and AGARTALA (Tripura, a city given as a district).
# Bihar repeats the aliases of prepare_bihar, with the two wrapped names read in full.
PULSE_ALIASES = {
    "andhra pradesh": {
        "anantapur": "ananthapuramu", "chittor": "chittoor", "cuddapha": "ysr kadapa", "kadapa": "ysr kadapa",
        "y s r": "ysr kadapa", "konaseema": "dr br ambedkar konaseema", "nellore": "sri potti sriramulu nellore",
        "s p s r nellor": "sri potti sriramulu nellore", "spsr nellore": "sri potti sriramulu nellore",
        "sri sathya sai": "sri sathyasai", "visakhapatanam": "visakhapatnam"},
    "assam": {
        "barpetta": "barpeta", "dibbrugarh": "dibrugarh", "hailkandi": "hailakandi",
        "kamrup metro": "kamrup metropolitan", "karimganj": "sribhumi", "kokrajhat": "kokrajhar",
        "marigaon": "morigaon", "north lakhimpur": "lakhimpur", "nowgaon": "nagaon", "sibbsagar": "sivasagar",
        "sivsagar": "sivasagar", "south salmara mancachar": "south salmara mankachar", "tinsukiya": "tinsukia"},
    "bihar": {**AWI_DISTRICTS, **ALIASES, "east champaran": AWI_DISTRICTS["east"],
              "west champaran": AWI_DISTRICTS["west"]},
    "chhattisgarh": {
        "baloda bazar": "balodabazar bhatapara", "balrampur": "balrampur ramanujganj", "dantewara": "dantewada",
        "gariyaband": "gariaband", "gaurella pendra marwahi": "gaurela pendra marwahi",
        "jajgir champa": "janjgir champa", "janjgirchaupa": "janjgir champa", "kanker": "north bastar kanker",
        "kawardha": "kabirdham", "khairgarh chhuikhadan gandai": "khairagarh chhuikhadan gandai",
        "koriya": "korea", "sarguja": "surguja"},
    "gujarat": {
        "ahmadabad": "ahmedabad", "amredi": "amreli", "arvalli": "aravalli", "banas kantha": "banaskantha",
        "chhota udepur": "chhotaudepur", "dang": "dangs", "dohad": "dahod", "mehsana": "mahesana",
        "panch mahals": "panchmahals", "panchmahal": "panchmahals", "parbudar": "porbandar",
        "sabar kantha": "sabarkantha", "surendranananagar": "surendranagar"},
    "haryana": {
        "charki dadri": "charkhi dadri", "gurgaon": "gurugram", "hissar": "hisar", "kurkshetra": "kurukshetra",
        "mahendargarh": "mahendragarh", "mewat": "nuh", "sonepat": "sonipat"},
    "himachal pradesh": {
        "kulu": "kullu", "lahaul spiti": "lahaul and spiti", "lahul and spiti": "lahaul and spiti",
        "sirmour": "sirmaur"},
    "jharkhand": {
        "east singhbum": "east singhbhum", "hazaribagh": "hazaribag", "sahebganj": "sahibganj",
        "saraikela kharsanwa": "seraikela kharsawan", "saraikela kharsawan": "seraikela kharsawan",
        "w singhbhum": "west singhbhum"},
    "karnataka": {
        "bagalkot": "bagalkote", "bangalore rural": "bengaluru rural", "belgaum": "belagavi", "bellary": "ballari",
        "bijapur": "vijayapura", "chickmagalur": "chikkamagaluru", "chikmagalur": "chikkamagaluru",
        "chikballapur": "chikkaballapur", "dakshin kannad": "dakshina kannada", "davangere": "davanagere",
        "gulbarga": "kalaburagi", "mysore": "mysuru", "ramanagara": "bengaluru south", "shimoga": "shivamogga",
        "tumkur": "tumakuru", "uttar kannad": "uttara kannada", "vijayanagar": "vijayanagara", "yadgir": "yadgiri"},
    "kerala": {"kasaragod": "kasargod", "pathanmthit": "pathanamthitta", "trivandrum": "thiruvananthapuram"},
    "madhya pradesh": {
        "agar": "agar malwa", "annuppur": "anuppur", "ashok nagar": "ashoknagar", "badvani": "barwani",
        "chattarpur": "chhatarpur", "chindwada": "chhindwara", "chinndwada": "chhindwara", "datiya": "datia",
        "devas": "dewas", "dindhori": "dindori", "dumoh": "damoh", "hoshangabad": "narmadapuram",
        "khargoan": "khargone", "narsingpur": "narsinghpur", "neemach": "neemuch", "riva": "rewa",
        "sheopurkala": "sheopur", "syopurkala": "sheopur", "sihor": "sehore", "umariya": "umaria"},
    "maharashtra": {
        "ahmednagar": "ahilyanagar", "aurangabad": "chhatrapati sambhaji nagar", "buldana": "buldhana",
        "osmanabad": "dharashiv", "ratanagiri": "ratnagiri"},
    "odisha": {
        "anugul": "angul", "baleshwar": "balasore", "balesore": "balasore", "baragarh": "bargarh",
        "bolangir": "balangir", "jagatsinghapur": "jagatsinghpur", "jajapur": "jajpur", "keonjhar": "kendujhar",
        "khurda": "khordha", "nawapara": "nuapada", "nawarangpur": "nabarangpur", "phulbani": "kandhamal",
        "sonepur": "subarnapur"},
    "punjab": {
        "bhatinda": "bathinda", "fatehgarh": "fatehgarh sahib", "firozepur": "ferozepur", "firozpur": "ferozepur",
        "mansha": "mansa", "mogha": "moga", "muktasar": "sri muktsar sahib", "muktsar": "sri muktsar sahib",
        "srimutsarsahib": "sri muktsar sahib", "nawanshahr": "shaheed bhagat singh nagar",
        "nawanshehar": "shaheed bhagat singh nagar", "sbs nagar": "shaheed bhagat singh nagar",
        "roop nagar": "rupnagar", "s a s nagar": "sas nagar"},
    "rajasthan": {
        "baren": "baran", "ganga nagar": "sri ganganagar", "ganganagar": "sri ganganagar",
        "s madhopur": "sawai madhopur"},
    "tamil nadu": {
        "didugul": "dindigul", "kanchipuram": "kancheepuram", "kanyakumari": "kanniyakumari",
        "nanakkal": "namakkal", "nilgiris": "the nilgiris", "ramananthapuram": "ramanathapuram",
        "sivagangai": "sivaganga", "thenkasi": "tenkasi", "thiruuvallur": "tiruvallur",
        "thiruvallur": "tiruvallur", "thiruvannamalai": "tiruvannamalai", "thiruvarur": "tiruvarur",
        "tirpur": "tiruppur", "tiruchirapalli": "tiruchirappalli", "villupuram": "viluppuram",
        "virudhnagar": "virudhunagar"},
    "telangana": {
        "bhadradri": "bhadradri kothagudem", "gadwal jogulamba": "jogulamba gadwal", "jogulamba": "jogulamba gadwal",
        "jagital": "jagtial", "jagitial": "jagtial", "jangoan": "jangaon", "jayashankar": "jayashankar bhupalpally",
        "komaram bheem asifabad": "kumuram bheem asifabad", "komarambheem": "kumuram bheem asifabad",
        "mahaboobabad": "mahabubabad", "mahaboobnagar": "mahabubnagar", "mahbubnagar": "mahabubnagar",
        "medchal": "medchal malkajgiri", "narayanapet": "narayanpet", "peddapally": "peddapalli",
        "rajanna": "rajanna sircilla", "rangareddi": "rangareddy", "warangal rural": "warangal",
        "yadadri": "yadadri bhuvanagiri"},
    "uttar pradesh": {
        "ajamgarh": "azamgarh", "allahabad": "prayagraj", "aurraiya": "auraiya", "badaun": "budaun",
        "baghpat": "bagpat", "balram pur": "balrampur", "bulandshahar": "bulandshahr", "faizabad": "ayodhya",
        "farukhabad": "farrukhabad", "gautam buddha nagar": "gautambuddha nagar",
        "jyotiba phoole nagar": "amroha", "kashiram": "kasganj", "kheri": "lakhimpur kheri",
        "kushi nagar": "kushinagar", "maharaj ganj": "maharajganj", "muzaffar nagar": "muzaffarnagar",
        "rae bareli": "raebareli", "raebarreilly": "raebareli", "sant kabeer nagar": "sant kabir nagar",
        "sant ravidas nagar": "bhadohi", "shrawasti": "shravasti", "siddhart nagar": "siddharthnagar",
        "siddharth nagar": "siddharthnagar"},
    "uttarakhand": {
        "pithauragarh": "pithoragarh", "rudra prayag": "rudraprayag", "udam singh nagar": "udham singh nagar",
        "uttar kashi": "uttarkashi"},
    "west bengal": {
        "24 paraganas north": "north twenty four parganas", "24 parganas n": "north twenty four parganas",
        "24 paraganas south": "south twenty four parganas", "24 parganas s": "south twenty four parganas",
        "coochbehar": "cooch behar", "dakhin dinajpur": "dakshin dinajpur", "dinajpur dakshin": "dakshin dinajpur",
        "dinajpur uttar": "uttar dinajpur", "darzeeling": "darjeeling", "maldah": "malda",
        "medinipur east": "purba medinipur", "midnapur east": "purba medinipur", "purab medinipur": "purba medinipur",
        "medinipur west": "paschim medinipur", "paschim midnapur": "paschim medinipur",
        "paschim bardhman": "paschim bardhaman", "purab bardhman": "purba bardhaman"},
}


def state_key(name):
    key = normalize(name.replace("*", ""))
    return STATES.get(key, key)


def volumes():
    """The ten volumes recorded in data/sources.csv: the Wayback capture of the full PDF, its
    byte size and sha256, and the 1-based pages that were cut out for the Bihar extract
    (men's state table, women's state table, first and last page of the Bihar section)."""
    out = {}
    with open(DATA / "sources.csv", newline="") as f:
        for row in csv.DictReader(f):
            if row["source_file"].startswith("awi_wages/raw/"):
                men, women, first, last, size, sha = ORIGINAL.search(row["snapshot_form"]).groups()
                year = re.search(r"awi_(\d{4}-\d{2})_", row["source_file"]).group(1)
                out[year] = {"url": row["source_url"], "bytes": int(size), "sha256": sha,
                             "men_table": int(men), "women_table": int(women),
                             "bihar_pages": (int(first), int(last))}
    assert len(out) == 10, sorted(out)
    return out


def _get(url, timeout=300, tries=5):
    """One polite GET with exponential backoff."""
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as error:
            wait = 15 * 2 ** attempt
            print(f"  {type(error).__name__}: {error}; retry in {wait}s", file=sys.stderr)
            time.sleep(wait)
    return None


def _captures(url):
    """Other Wayback captures of the same original URL, newest first."""
    original = url.split("id_/", 1)[1]
    query = urllib.parse.urlencode({"url": original, "output": "json", "filter": "statuscode:200",
                                    "fl": "timestamp,length", "limit": "50"})
    body = _get("https://web.archive.org/cdx/search/cdx?" + query, timeout=120, tries=3)
    stamps = [row[0] for row in json.loads(body)[1:]] if body else []
    return [f"https://web.archive.org/web/{t}id_/{original}" for t in sorted(stamps, reverse=True)]


def fetch(pause=6):
    """Download the ten full volumes into raw_full/ and verify each against the size and
    sha256 recorded in data/sources.csv. A file already present with the right hash is kept.
    Returns one record per volume in the column layout of data/sources.csv."""
    RAW_FULL.mkdir(parents=True, exist_ok=True)
    records = []
    for year, want in volumes().items():
        path = RAW_FULL / f"awi_{year}.pdf"
        used = want["url"]
        ok = path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == want["sha256"]
        if not ok:
            candidates = [want["url"]]
            while candidates and not ok:
                used = candidates.pop(0)
                print(f"{year}: GET {used}", file=sys.stderr)
                body = _get(used)
                time.sleep(pause)
                ok = body is not None and len(body) == want["bytes"] \
                    and hashlib.sha256(body).hexdigest() == want["sha256"]
                if ok:
                    path.write_bytes(body)
                elif used == want["url"]:
                    # A failed or altered capture: try the other captures of the same URL.
                    candidates = [u for u in _captures(used) if u != used]
                    time.sleep(pause)
        if not ok:
            raise RuntimeError(f"{year}: no capture matches sha256 {want['sha256']}")
        assert path.stat().st_size == want["bytes"], path.name
        original = used.split("id_/", 1)[1]
        records.append({
            "source_file": f"awi_wages/raw_full/{path.name}",
            "retrieved": datetime.date.fromtimestamp(path.stat().st_mtime).isoformat(),
            "source_url": used,
            "snapshot_form": f"original PDF, complete volume, from the Wayback Machine capture of {original}",
            "bytes": want["bytes"],
            "sha256": want["sha256"],
        })
    return pd.DataFrame(records)


def awi_rows_india(path):
    """Wage rows of every state in one full volume, and the number of reporting centres
    under each state and district heading. A copy of prepare_bihar.awi_rows that keeps the
    state, reads comma thousands, joins headings wrapped over two lines, knows the combined
    "FIELD LABOUR" type, and lets a woman's row that carries its own occupation name keep it.

    The district section is found from the page content: it starts at the first page with
    a "State" heading beside wage rows and ends at the last page with wage rows."""
    doc = pymupdf.open(path)
    state = district = centre = columns = pending = None
    rows, centres = [], Counter()
    for page in doc:
        words = [(x0, (y0 + y1) / 2, x1, w) for x0, y0, x1, y1, w, *_ in page.get_text("words")]
        marks = [(x, y, w) for x, y, _, w in words if w in ("M", "W", "F")]
        if not marks:
            continue
        sex_x = Counter(round(x) for x, _, _ in marks).most_common(1)[0][0]
        marks = [m for m in marks if abs(m[0] - sex_x) <= 6]
        events = []
        for x0, y, x1, w in words:
            if x0 < 60 and re.fullmatch(r"(State|District)\s*:?", w, re.I):
                name = [t for tx, ty, _, t in sorted(words)
                        if abs(ty - y) <= 2.5 and x1 - 1 < tx < 180 and t != ":"]
                # The older layout wraps a long name ("HIMACHAL / PRADESH", "EAST / CHAMPARAN")
                # onto a second line ten points lower at the left margin.
                wrapped = sorted((tx, t) for tx, ty, _, t in words if tx < 140 and 8 < ty - y < 12)
                if wrapped and not any(re.fullmatch(r"(State|District|Cent(er|re)|Table)\s*:?", t, re.I)
                                       for _, t in wrapped):
                    name += [t for _, t in wrapped]
                events.append((y, w.rstrip(":").lower(), " ".join(name).strip(": ")))
            elif x0 < 60 and re.fullmatch(r"Cent(er|re)\s*:?", w, re.I):
                events.append((y, "centre", " ".join(t for tx, ty, _, t in sorted(words)
                                                     if abs(ty - y) <= 2.5 and x1 - 1 < tx < 136 and t != ":")))
        if state is None and not any(kind == "state" for _, kind, _ in events):
            continue  # charts in the front matter, before the first state heading
        # Wage cells sit right of the sex column. Cells within 3 points vertically form a row.
        lines = []
        for y, x, w in sorted((y, (x0 + x1) / 2, w) for x0, y, x1, w in words
                              if x0 > sex_x + 8 and (NUMBER.match(w) or w == "-")):
            if lines and y - lines[-1][0][-1] <= 3:
                lines[-1][0].append(y)
                lines[-1][1].append((x, w))
            else:
                lines.append(([y], [(x, w)]))
        lines = [(float(np.mean(ys)), cells) for ys, cells in lines if len(cells) >= 12]
        if not lines:
            assert len(marks) <= 2, (path.name, page.number)  # "M - Man, W - Woman" in the notes
            continue
        assert all(len(cells) == 13 for _, cells in lines), (path.name, page.number)
        columns = np.median([sorted(x for x, _ in cells) for _, cells in lines], axis=0)
        # Occupation names sit in the column left of the sex marker.
        types = [(y, w) for x0, y, _, w in words if 185 <= x0 < sex_x - 4]
        labels = []
        for y, w in types:
            if w == "FIELD" or (w == "LABOUR" and any(t == "FIELD" and abs(ty - y) <= 2.5 for ty, t in types)):
                labels.append((y, "field_labour"))
            elif w in AWI_OCCUPATIONS:
                labels.append((y, AWI_OCCUPATIONS[w]))
            else:
                assert y < lines[0][0] - 10, (path.name, page.number, w)  # column header only
        spacing = float(np.median(np.diff([y for y, _ in lines]))) if len(lines) > 1 else 15.0
        used, first = set(), True
        for y, cells in lines:
            k = min(range(len(marks)), key=lambda i: abs(marks[i][1] - y))
            assert abs(marks[k][1] - y) <= 7 and k not in used, (path.name, page.number)
            used.add(k)
            sex = "men" if marks[k][2] == "M" else "women"
            occupation = min(labels, key=lambda t: abs(t[0] - y))[1]
            # A women's row sits directly under the men's row of the same occupation, and
            # the older layout prints the occupation name beside the men's row only. The
            # newer layout drops empty rows, so a women's row can stand alone under a men's
            # row of another occupation: then its own name is on its line, or on two lines
            # centred on it.
            near = [t[1] for t in labels if abs(t[0] - y) <= 1.5]
            above = {t[1] for t in labels if 1.5 < y - t[0] <= 5}
            below = {t[1] for t in labels if 1.5 < t[0] - y <= 5}
            own = near[0] if near else next(iter(above & below), None)
            if sex == "women" and pending is not None and (first or y - pending[0] < 1.6 * spacing):
                occupation = own or pending[1]
            pending = (y, occupation) if sex == "men" else None
            first = False
            wage = [np.nan] * 13
            for x, w in cells:
                wage[int(np.argmin(np.abs(columns - x)))] = np.nan if w == "-" else float(w.replace(",", ""))
            events.append((y, "row", (sex, occupation, wage[:12])))
        assert len(used) == len(marks), (path.name, page.number)
        for _, kind, payload in sorted(events, key=lambda e: e[0]):
            if kind == "state":
                state, district = payload, None
            elif kind == "district":
                district = payload
            elif kind == "centre":
                # The older layout repeats the centre name where its block runs onto a new page.
                centres[state, district] += (state, district, payload) != centre
                centre = (state, district, payload)
            else:
                assert state and district, (path.name, page.number)
                sex, occupation, wage = payload
                rows.append({"page": page.number + 1, "state": state, "district": district, "sex": sex,
                             "occupation": occupation, **dict(zip(AWI_MONTHS, wage))})
    return pd.DataFrame(rows), centres


def awi_state_table(path, sex="Male"):
    """The publisher's state table of monthly field-labour wages: its 1-based page and the
    twelve printed values per state. Found by its title ("... Average Daily Wages of Field
    Labour (Male)", from 2021-22 "... of Male Field (Agricultural) Labour") on a page where at
    least fifteen upper-case state names are each followed by twelve or more numbers; the
    year-wise tables and the charts with the same words in their titles fail that test."""
    found = []
    for page in pymupdf.open(path):
        text = page.get_text()
        if not re.search(rf"Average Daily Wages of\s*(Field Labour \({sex}\)|{sex} Field)", " ".join(text.split())):
            continue
        tokens, table, i = text.split(), {}, 0
        while i < len(tokens):
            j = i
            while j < len(tokens) and re.fullmatch(r"[A-Z&.*]+", tokens[j]):
                j += 1
            k = j
            while k < len(tokens) and (NUMBER.match(tokens[k]) or tokens[k] == "-"):
                k += 1
            if j > i and k - j >= 12 and "INDIA" not in tokens[i:j]:
                table[state_key(" ".join(tokens[i:j]))] = [
                    np.nan if v == "-" else float(v.replace(",", "")) for v in tokens[j:j + 12]]
            i = max(k, i + 1)
        if len(table) >= 15:
            found.append((page.number + 1, table))
    (found,) = found
    return found


def wages_india():
    """District-month daily wage by state, occupation and sex, averaged over reporting
    centres; the check of field labour against the printed state tables for men and for
    women; and one line per volume and state on where it was read and how much was found."""
    pulse_states = set(pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz", usecols=["state"]).state)
    frames, checks, coverage = [], [], []
    for year, recorded in volumes().items():
        path = RAW_FULL / f"awi_{year}.pdf"
        start = int(year[:4])  # agricultural year 2018-19 runs July 2018 to June 2019
        rows, centres = awi_rows_india(path)
        rows["state"] = rows.state.map(state_key)
        rows["district"] = rows.district.map(normalize)
        assert set(rows.state) <= pulse_states and rows.district.str.len().min() > 0, year
        tables = {"men": awi_state_table(path, "Male"), "women": awi_state_table(path, "Female")}
        # The page numbers noted when the Bihar extract was cut agree with what is found here.
        # (A state heading can be the last line of the page before its first wage rows.)
        bihar = rows.loc[rows.state.eq("bihar"), "page"]
        first, last = recorded["bihar_pages"]
        assert tables["men"][0] == recorded["men_table"] and tables["women"][0] == recorded["women_table"], year
        assert bihar.min() in (first, first + 1) and bihar.max() == last, year
        # The publisher's state table is the mean over centre rows of the field operations.
        for sex, (_, printed) in tables.items():
            assert set(printed) <= pulse_states, (year, sorted(printed))
            mean = rows[rows.sex.eq(sex) & rows.occupation.isin(FIELD)].groupby("state")[AWI_MONTHS].mean()
            for state in sorted(set(mean.index) | set(printed)):
                checks.append(pd.DataFrame({
                    "sex": sex, "state": state, "agri_year_start": start, "month": AWI_MONTHS,
                    "parsed": mean.loc[state].to_numpy() if state in mean.index else np.nan,
                    "printed": printed.get(state, [np.nan] * 12)}))
        count = Counter()
        for (state, _), n in centres.items():
            count[state_key(state)] += n
        for state, g in rows.groupby("state"):
            coverage.append({"state": state, "agri_year_start": start, "first_page": g.page.min(),
                             "last_page": g.page.max(), "state_table_page": tables["men"][0],
                             "districts": g.district.nunique(), "centres": count[state], "centre_rows": len(g)})
        long = rows.melt(["state", "district", "sex", "occupation"], AWI_MONTHS, "month", "wage").dropna()
        long = long.groupby(["state", "district", "sex", "occupation", "month"]).wage.agg(["mean", "size"])
        long = long.rename(columns={"mean": "wage_inr_per_day", "size": "centre_rows"}).reset_index()
        long.insert(2, "agri_year_start", start)
        long.insert(3, "year", start + (long.month < 7))
        frames.append(long)
    out = pd.concat(frames).sort_values(
        ["agri_year_start", "state", "district", "sex", "occupation", "year", "month"])
    assert not out.duplicated(["agri_year_start", "state", "district", "sex", "occupation", "month"]).any()
    check = pd.concat(checks).dropna(subset=["parsed", "printed"], how="all")
    return out, check, pd.DataFrame(coverage)


def pulse_match(wage):
    """Each state and district name in the wage table against the districts of the
    payments data: the same name, a listed alias, or unmatched."""
    pulse = pd.read_csv(DATA / "phonepe_pulse" / "district_quarter.csv.gz", usecols=["state", "district"])
    pulse = pulse.drop_duplicates()
    assert pulse.district.str.endswith(" district").all()
    known = {(s, normalize(d).removesuffix(" district")): d for s, d in zip(pulse.state, pulse.district)}
    assert len(known) == len(pulse)
    for state, aliases in PULSE_ALIASES.items():
        assert all((state, target) in known for target in aliases.values()), state
    rows = []
    for state, district in wage[["state", "district"]].drop_duplicates().sort_values(["state", "district"]).values:
        alias = PULSE_ALIASES.get(state, {}).get(district)
        how = "exact" if (state, district) in known else "alias" if alias else "unmatched"
        target = known.get((state, alias if how == "alias" else district))
        rows.append({"state": state, "district": district, "pulse_state": state if target else None,
                     "pulse_district": target, "how": how})
    return pd.DataFrame(rows), len(known)


def bihar_regression(wage, match):
    """The Bihar rows, renamed through the alias table and re-averaged over centre rows,
    against the published Bihar table. Returns rows compared and the rows that differ."""
    keys = ["district_key", "agri_year_start", "year", "sex", "occupation", "month"]
    old = pd.read_csv(DATA / "awi_wages" / "district_month.csv")
    new = wage[wage.state.eq("bihar")].merge(match, on=["state", "district"], validate="m:1")
    assert new.how.ne("unmatched").all()
    new["district_key"] = new.pulse_district.str.removesuffix(" district")
    new["total"] = new.wage_inr_per_day * new.centre_rows
    new = new.groupby(keys)[["total", "centre_rows"]].sum().reset_index()
    new["wage_inr_per_day"] = (new.total / new.centre_rows).round(2)
    both = old.merge(new.drop(columns="total"), on=keys, how="outer", suffixes=("_old", "_new"), indicator=True)
    differ = both[both._merge.ne("both") | both.centre_rows_old.ne(both.centre_rows_new)
                  | (both.wage_inr_per_day_old - both.wage_inr_per_day_new).abs().gt(0.005)]
    return len(old), len(new), differ.drop(columns="_merge")


if __name__ == "__main__":
    pd.set_option("display.width", 250, "display.max_rows", 500, "display.max_columns", 30)
    addendum = fetch()
    wage, check, coverage = wages_india()
    match, pulse_total = pulse_match(wage)
    folder = DATA / "awi_wages"
    wage.round({"wage_inr_per_day": 2}).to_csv(folder / "district_month_india.csv", index=False)
    men = check[check.sex.eq("men")].drop(columns="sex")
    men.round(2).to_csv(folder / "state_table_check_india.csv", index=False)
    match.to_csv(folder / "pulse_district_match_india.csv", index=False)
    addendum.to_csv(folder / "sources_addendum_india.csv", index=False)

    for sex, group in check.groupby("sex"):
        both = group.dropna()
        both = both.assign(ok=(both.parsed - both.printed).abs() <= 1, gap=(both.parsed - both.printed).abs())
        cell = both.groupby(["state", "agri_year_start"])
        print(f"\n{sex}: share of months with the parsed field-labour mean within 1 rupee of the state table")
        print(cell.ok.mean().unstack().round(2).to_string())
        print(f"\n{sex}: largest gap in rupees"); print(cell.gap.max().unstack().round(1).to_string())
        print(f"\n{sex}: months compared"); print(cell.ok.size().unstack().to_string())
        print(f"\n{sex}: {both.ok.sum()} of {len(both)} months within 1 rupee;",
              f"{(cell.ok.mean() == 1).sum()} of {cell.ngroups} state-volumes in every month")
        one = group[group.parsed.isna() != group.printed.isna()]
        print(f"{sex}: months on one side only:", one.groupby(["state", "agri_year_start"]).size().to_dict())
    for column in ("districts", "centres", "first_page"):
        print(f"\n{column} by state and volume")
        print(coverage.pivot(index="state", columns="agri_year_start", values=column).to_string())
    print("\nDistrict names by how they match the payments districts")
    print(match.groupby(["state", "how"]).size().unstack(fill_value=0).to_string())
    pair = ["pulse_state", "pulse_district"]
    print(match.how.value_counts().to_dict(), "| payments districts matched:",
          len(match.dropna(subset=pair).drop_duplicates(pair)), "of", pulse_total)
    volume = wage[["agri_year_start", "state", "district"]].drop_duplicates().merge(match, on=["state", "district"])
    volume = volume.dropna(subset=pair)
    print("Payments districts matched in each volume:",
          volume.drop_duplicates(["agri_year_start", *pair]).groupby("agri_year_start").size().to_dict())
    twice = volume.groupby(["agri_year_start", *pair]).district.agg(list)
    print("Two AWI names for one payments district in one volume:", twice[twice.str.len() > 1].to_dict())
    print("Unmatched:", match.loc[match.how.eq("unmatched"), ["state", "district"]].values.tolist())
    n_old, n_new, differ = bihar_regression(wage, match)
    print(f"\nBihar regression: {n_old} published rows, {n_new} rows here, {len(differ)} differ")
    print(differ.to_string())
