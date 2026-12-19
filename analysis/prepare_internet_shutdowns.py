"""Build shutdown incident, district-day and quarter tables from the SFLC.in tracker and Access Now STOP.

A day counts for a district when any full shutdown is in force on that calendar day in either source.
Throttling (2G-only orders, slowed speeds) and platform blocks are kept apart. Incidents with no usable
end date count for one day and are flagged.
"""

import json
import re
import tarfile

import pandas as pd
from bs4 import BeautifulSoup

from predictors import district_key, match_districts, pulse_districts, state_key
from prepare_pulse import DATA, normalize

FOLDER = DATA / "internet_shutdowns"
RAW = FOLDER / "raw"
QUARTERS = pd.period_range("2018Q1", "2026Q3", freq="Q")
JK, LADAKH = "jammu and kashmir", "ladakh"
SOUTH = ["anantnag", "kulgam", "pulwama", "shopian"]
NORTH = ["bandipore", "baramulla", "kupwara"]
CENTRAL = ["budgam", "ganderbal", "srinagar"]
# Named areas that span several Pulse districts, or a pre-split district with no Pulse label of its own.
REGIONS = {
    (JK, "north central and south kashmir"): SOUTH + NORTH + CENTRAL,
    (JK, "kashmir valley"): SOUTH + NORTH + CENTRAL,
    (JK, "kashmir division"): SOUTH + NORTH + CENTRAL,
    (JK, "south kashmir"): SOUTH,
    (JK, "southern kashmir"): SOUTH,
    (JK, "southern kashmir division"): SOUTH,
    (JK, "south kashmir valley"): SOUTH,
    (JK, "north kashmir"): NORTH,
    (JK, "central kashmir"): CENTRAL,
    (JK, "valley"): SOUTH + NORTH + CENTRAL,
    (JK, "kashmir"): SOUTH + NORTH + CENTRAL,
    ("manipur", "imphal"): ["imphal east", "imphal west"],
    ("meghalaya", "garo hills"): ["east garo hills", "north garo hills", "south garo hills", "south west garo hills", "west garo hills"],
    ("meghalaya", "jaintia hills"): ["east jaintia hills", "west jaintia hills"],
    ("west bengal", "bardhaman"): ["paschim bardhaman", "purba bardhaman"],
}
# Older spellings, renamed districts and towns, each placed in one Pulse district of the named state.
ALIASES = {
    ("andhra pradesh", "godavari"): "dr br ambedkar konaseema",  # tracker entry 1179 is the Amalapuram unrest
    ("andhra pradesh", "konaseema"): "dr br ambedkar konaseema",
    ("arunachal pradesh", "itanagar"): "itanagar capital complex",
    ("assam", "anglong"): "karbi anglong", ("assam", "hasao"): "dima hasao", ("assam", "karimganj"): "sribhumi",
    ("assam", "mankachar"): "south salmara mankachar", ("assam", "guwahati"): "kamrup metropolitan",
    ("bihar", "east champaran"): "purbi champaran", ("bihar", "purba champaran"): "purbi champaran",
    ("bihar", "west champaran"): "pashchim champaran", ("bihar", "purnia"): "purnea", ("bihar", "saran chhapra"): "saran",
    ("delhi", "central delhi"): "central", ("delhi", "east delhi"): "east", ("delhi", "north delhi"): "north",
    ("delhi", "north east delhi"): "north east", ("delhi", "north west delhi"): "north west",
    ("delhi", "south delhi"): "south", ("delhi", "south west delhi"): "south west", ("delhi", "west delhi"): "west",
    ("delhi", "janpath kartavya path"): "new delhi", ("delhi", "jantar mandir"): "new delhi",
    ("delhi", "gazipur"): "east", ("delhi", "tikri"): "west",
    ("gujarat", "ahmadabad"): "ahmedabad", ("gujarat", "dohad"): "dahod", ("gujarat", "mehasana"): "mahesana",
    ("gujarat", "mehsana"): "mahesana", ("gujarat", "the dangs"): "dangs", ("gujarat", "lunawada"): "mahisagar",
    ("haryana", "fatehbad"): "fatehabad", ("haryana", "gurgaon"): "gurugram", ("haryana", "mewat"): "nuh",
    ("haryana", "jassia"): "rohtak", ("haryana", "rhotak"): "rohtak", ("haryana", "jajjar"): "jhajjar",
    ("haryana", "sonepat"): "sonipat", ("haryana", "mahendergarh"): "mahendragarh",
    (JK, "badgam"): "budgam", (JK, "bandipora"): "bandipore", (JK, "baramula"): "baramulla", (JK, "punch"): "poonch",
    (JK, "shupiyan"): "shopian", (JK, "sopian"): "shopian", (JK, "srinigar"): "srinagar", (JK, "anantanag"): "anantnag",
    (JK, "islamabad"): "anantnag", (JK, "udhmapur"): "udhampur", (JK, "sopore"): "baramulla", (JK, "tral"): "pulwama",
    (JK, "awantipora"): "pulwama", (JK, "handwara"): "kupwara",
    (LADAKH, "leh"): "leh ladakh",
    ("jharkhand", "chakradharpur"): "west singhbhum", ("jharkhand", "jamshedpur"): "east singhbhum",
    ("maharashtra", "aurangabad"): "chhatrapati sambhaji nagar", ("maharashtra", "navi mumbai"): "thane", ("maharashtra", "baramati"): "pune",
    ("manipur", "east imphal"): "imphal east", ("manipur", "west imphal"): "imphal west", ("manipur", "bisnupur"): "bishnupur",
    ("odisha", "bhadarak"): "bhadrak", ("odisha", "keonjhar"): "kendujhar",
    ("punjab", "firozpur"): "ferozepur", ("punjab", "muktsar"): "sri muktsar sahib", ("punjab", "sri mukta sahib"): "sri muktsar sahib",
    ("punjab", "sahibzada ajit singh nagar"): "sas nagar", ("punjab", "shahid bhagat singh nagar"): "shaheed bhagat singh nagar",
    ("punjab", "sahid bhagat singh nagar"): "shaheed bhagat singh nagar", ("punjab", "sbs nagar"): "shaheed bhagat singh nagar",
    ("rajasthan", "chittaurgarh"): "chittorgarh", ("rajasthan", "dhaulpur"): "dholpur", ("rajasthan", "ganganagar"): "sri ganganagar",
    ("rajasthan", "sriganganagar"): "sri ganganagar", ("rajasthan", "udiapur"): "udaipur", ("rajasthan", "capital"): "jaipur",
    ("telangana", "asifabad"): "kumuram bheem asifabad", ("telangana", "bhainsa"): "nirmal",
    ("tripura", "dhalal"): "dhalai", ("tripura", "agartala"): "west tripura", ("tripura", "dharmanagar"): "north tripura",
    ("uttar pradesh", "allahabad"): "prayagraj", ("uttar pradesh", "faizabad"): "ayodhya", ("uttar pradesh", "barelly"): "bareilly",
    ("uttar pradesh", "sahranpur"): "saharanpur", ("uttar pradesh", "bulandshahar"): "bulandshahr", ("uttar pradesh", "kanpur"): "kanpur nagar",
    ("uttarakhand", "haldwani"): "nainital",
    ("west bengal", "hugli"): "hooghly", ("west bengal", "hoogly"): "hooghly", ("west bengal", "koch bihar"): "cooch behar",
    ("west bengal", "pashchim medinipur"): "paschim medinipur", ("west bengal", "maldah"): "malda",
    ("west bengal", "asansol"): "paschim bardhaman", ("west bengal", "raniganj"): "paschim bardhaman",
    ("west bengal", "basirhat"): "north twenty four parganas", ("west bengal", "baduria"): "north twenty four parganas",
}
FILLER = set("state entire of ut the whole province in and nct territory national union all districts from".split())
SFLC_THROTTLE = r"2G only|throttl|slowed down|high.?speed|except (?:in )?(?:udhampur|ganderbal)"

PULSE = pulse_districts()
LABEL = {(s, k): d for s, k, d in zip(PULSE.state, PULSE.district_key, PULSE.district)}
KEYS = {s: set(g.district_key) for s, g in PULSE.groupby("state")}


def calendar_days(start, end):
    """Dates touched by [start, end); an end at midnight does not count its own date."""
    last = end.normalize() - pd.Timedelta(days=int(end == end.normalize() and end.normalize() > start.normalize()))
    return max((last - start.normalize()).days + 1, 1)


def read_sflc():
    """One row per tracker incident, with the published fields and the day span they imply."""
    rows = []
    with tarfile.open(RAW / "sflc_incident_pages.tar.gz") as tar:
        for member in tar:
            soup = BeautifulSoup(tar.extractfile(member).read(), "lxml")
            row = {"source_id": int(member.name.split("/")[-1][:4])}
            for tr in soup.find("h2", string="Shutdown Snapshot").find_next("table").find_all("tr"):
                row[tr.th.get_text(strip=True)] = " ".join(tr.td.get_text(" ", strip=True).split())
            rows.append(row)
    d = pd.DataFrame(rows).rename(columns={"District(s)": "area", "Description": "description"})
    published = pd.to_datetime(d["Published Date"], format="%d %b %Y")
    year = json.loads((RAW / "sflc_get_shutdowns_year.json").read_text())["msg"]
    assert published.dt.year.astype(str).value_counts().to_dict() == year and len(d) == sum(year.values()) == 936
    states = json.loads(json.loads((RAW / "sflc_getAllShutdowns.json").read_text())["msg"])
    assert d.State.value_counts().to_dict() == {r["fields"]["state"]: r["fields"]["totalNumber"] for r in states}
    with tarfile.open(RAW / "sflc_listing_pages.tar.gz") as tar:
        listed = {int(i) for m in tar for i in re.findall(r"/india-shutdowns/(\d+)/", tar.extractfile(m).read().decode())}
    assert listed == set(d.source_id)

    # Clock times: entries without a window are stored at 18:30 UTC, which is midnight in India on the next day.
    # Windows ending in :29 or :30 are UTC renderings of Indian round hours; the rest read as Indian clock time.
    recent = json.loads((RAW / "sflc_getStateWise_by_state.json").read_text())
    assert {r["fields"]["publishedDate"][11:16] for rows in recent.values() for r in rows if not r["fields"]["shutdown_start_date"]} == {"18:30"}
    window = d["Shutdown Window"].str.extract(r"^(\d\d \w{3} \d{4} \d\d:\d\d) - (\d\d \w{3} \d{4} \d\d:\d\d)?")
    window = window.apply(pd.to_datetime, format="%d %b %Y %H:%M")
    utc = window[0].dt.minute.isin([29, 30]) | window[1].dt.minute.isin([29, 30])
    window = window.where(~utc, window + pd.Timedelta(hours=5.5))
    start = window[0].fillna(published + pd.Timedelta(days=1))
    window_end = window[1]
    hours = pd.to_numeric(d["Duration (hours)"].str.extract(r"^(\d+)")[0]).where(lambda h: h > 0)
    window_hours = (window_end - start).dt.total_seconds() / 3600
    use_window = window_hours.gt(0) & ~(window_hours - hours).abs().gt(168)  # a window far from the stated hours is a typo
    end = window_end.where(use_window, start + pd.to_timedelta(hours, unit="h"))
    network = d["Network Affected"].str.lower().map(lambda n: {"both": "both", "broadband": "broadband", "na": "unknown"}.get(n, "mobile"))
    return pd.DataFrame({
        "source": "sflc",
        "source_id": d.source_id.astype(str),
        "source_url": "https://internetshutdowns.in/india-shutdowns/" + d.source_id.astype(str) + "/",
        "state": d.State.map(state_key),
        "area": d.area,
        "start_date": start.dt.normalize(),
        "days_counted": [calendar_days(s, e) if pd.notna(e) else 1 for s, e in zip(start, end)],
        "end_basis": use_window.map({True: "window"}).fillna(hours.notna().map({True: "stated hours", False: "unknown"})),
        "duration_days": (hours / 24).round(3),
        "networks": network,
        "reason": d.Nature.str.lower(),
        "kind": d.description.str.contains(SFLC_THROTTLE, case=False).map({True: "throttle", False: "full"}),
        "description": d.description,
    })


def read_accessnow():
    """One row per India record in the combined STOP sheet; records repeated under a later counting year are dropped."""
    book = pd.read_excel(RAW / "accessnow_keepiton_stop_2016_2025.xlsx", sheet_name=None)
    d = book["Combined (2016-2025)"]
    d = d[d.country.eq("India")].assign(source_id=lambda x: "combined_row_" + (x.index + 2).astype(str))
    for year, count in d.count_year.value_counts().items():
        assert count == book[str(year)].country.eq("India").sum(), year
    d = d.drop_duplicates(["start_date", "end_date", "area_name", "shutdown_type", "shutdown_extent"]).reset_index(drop=True)
    start, end = pd.to_datetime(d.start_date), pd.to_datetime(d.end_date)
    length = (end - start).dt.days + 1
    basis = pd.Series("published end date", index=d.index).mask(end.isna() | length.lt(1), "unknown").mask(length.gt(180), "over 180 days, not used")
    full = d.shutdown_extent.str.contains("Full network")
    kind = d.shutdown_type.map({"Shutdown": "full", "Shutdown, Throttle": "mixed", "Throttle": "throttle"}).where(full, "service")
    return pd.DataFrame({
        "source": "accessnow",
        "source_id": d.source_id,
        "source_url": d.info_source_link.str.split().str.join(" "),
        "state": "",
        "area": d.area_name.str.split().str.join(" "),
        "start_date": start,
        "days_counted": length.where(basis.eq("published end date"), 1).astype(int),
        "end_basis": basis,
        "duration_days": pd.to_numeric(d.duration),
        "networks": d.affected_network.map({"Mobile": "mobile", "Broadband, Mobile": "both", "Broadband": "broadband"}).fillna("unknown"),
        "reason": d.actual_cause.str.lower(),
        "kind": kind,
        "description": "",
        "end_date_published": end,
    })


def place_sflc(incidents):
    """Tracker district lists to Pulse districts. Returns incident-district rows and the name crosswalk."""
    names = []
    for row in incidents.itertuples():
        listed = re.findall(r"'+([^',\[\]]+)'", row.area) if "[" in row.area else row.area.split(",")
        for name in listed:
            key = district_key(name)
            state = LADAKH if row.state == JK and key in {"kargil", "leh ladakh"} else row.state
            names.append((row.source_id, state, name.strip(), key))
    names = pd.DataFrame(names, columns=["source_id", "state", "source_district", "key"])
    names = names[names.source_district.ne("-")]
    region = pd.Series(list(zip(names.state, names.key)), index=names.index).isin(set(REGIONS))
    cross = match_districts(names[~region].rename(columns={"source_district": "district"}), aliases=ALIASES)
    rows = names[~region].merge(cross, on=["state", "source_district"]).dropna(subset="pulse_district")
    rows = rows.rename(columns={"pulse_district": "district"})[["source_id", "state", "district", "source_district", "method"]]
    spans = [(r.source_id, r.state, LABEL[r.state, k], r.source_district, "region") for r in names[region].itertuples() for k in REGIONS[r.state, r.key]]
    rows = pd.concat([rows, pd.DataFrame(spans, columns=rows.columns)])
    ever = rows.groupby("state").district.agg(set)  # every Pulse district the tracker names in a state
    blank = incidents[incidents.area.eq("-")]
    valley = blank[blank.state.eq(JK) & ~blank.description.str.contains("Jammu")]  # "shutdown in Kashmir", no districts listed
    spans = [(i, JK, LABEL[JK, k], "-", "region") for i in valley.source_id for k in REGIONS[JK, "kashmir"]]
    rows = pd.concat([rows, pd.DataFrame(spans, columns=rows.columns)])
    blank = set(blank.source_id) - set(valley.source_id)
    whole = {i for (i, s), g in rows.groupby(["source_id", "state"]) if set(g.district) >= ever[s] and 2 * len(ever[s]) >= len(KEYS[s])}
    state_of = incidents.set_index("source_id").state
    extra = [(i, state_of[i], LABEL[state_of[i], k], "(statewide)", "statewide") for i in sorted(blank | whole) for k in sorted(KEYS[state_of[i]])]
    rows = pd.concat([rows, pd.DataFrame(extra, columns=rows.columns)]).drop_duplicates(["source_id", "state", "district"])
    regions = pd.DataFrame([(s, n, LABEL[s, k], "region", None) for (s, n), g in names[region].groupby(["state", "source_district"]) for k in REGIONS[s, g.key.iat[0]]], columns=cross.columns)
    return rows.assign(source="sflc"), pd.concat([cross, regions]).assign(source="sflc"), blank | whole


def scan(text, names):
    """Names found as whole phrases in text, longest first, and the text with them blanked out."""
    found = []
    for name in sorted(names, key=len, reverse=True):
        hit = re.search(rf"\b{re.escape(name)}\b", text)
        if hit:
            found.append(name)
            text = text[: hit.start()] + " " * len(name) + text[hit.end() :]
    return found, text


def place_accessnow(incidents):
    """Free-text areas to Pulse districts: state names, then district names, aliases and regions inside those states."""
    count = PULSE.district_key.value_counts()
    tokens = pd.Series([t for _, t in ALIASES]).value_counts()
    national = {k: (s, k) for s, k in zip(PULSE.state, PULSE.district_key) if count[k] == 1 and (s != "delhi" or "delhi" in k)}
    national |= {t: (s, k) for (s, t), k in ALIASES.items() if tokens[t] == 1 and t not in count and t != "capital"}
    wide = {"kashmir valley", "kashmir division", "valley", "kashmir"}
    rows, unplaced, statewide = [], [], set()
    for area, ids in incidents.groupby("area").source_id.agg(list).items():
        text = re.sub(r"\b24\b", "twenty four", normalize(area)).replace("leh ladakh", "leh")
        head, tail = (re.split(r"\b(?:but for|outside of|except)\b", text, maxsplit=1) + [""])[:2]
        states, _ = scan(head, list(KEYS))
        rest = re.sub(rf"\b{JK}\b", " ", head)  # other state names stay: several are part of a district name
        if "kashmir" in rest and JK not in states:
            states.append(JK)
        placed, vague = [], False
        for state in states:
            pool = [state, LADAKH] if state == JK else [state]
            names = {k: (s, k, "name in text") for s in pool for k in KEYS[s]}
            names |= {t: (s, k, "alias") for (s, t), k in ALIASES.items() if s in pool}
            spans, rest = scan(rest, [t for s, t in REGIONS if s == state])
            spans = [t for t in spans if t not in wide] or spans  # "south Kashmir, Kashmir valley" is south Kashmir
            found, rest = scan(rest, names)
            joined = spans and re.search(r"\band (all districts of |the rest of the )? *$", rest[: rest.find(" " * 5)])
            here = [(state, k, "region") for t in spans for k in REGIONS[state, t]] if not found or joined else []
            here += [names[n] for n in found]
            rest = scan(rest, [state])[1]
            if not here:
                left = set(rest.split()) - FILLER - set(" ".join(KEYS).split())
                other, rest = scan(rest, national) if left else ([], rest)
                if other:
                    here = [(*national[n], "name in text, other state") for n in other]
                elif left:
                    vague = True
                else:
                    here = [(state, k, "statewide") for k in sorted(KEYS[state])]
                    statewide |= set(ids)
            placed += here
        if not states:
            placed = [(*national[n], "name in text") for n in scan(rest, national)[0]]
        if tail and "neighborhood" not in tail and placed:
            dropped = {k for s in states for k in scan(tail, set(KEYS[s]) | {t for (a, t) in ALIASES if a == s})[0]}
            dropped |= {ALIASES[s, t] for s in states for t in dropped if (s, t) in ALIASES}
            placed = [p for p in placed if p[1] not in dropped]
        if not placed:
            reason = "no state or district named" if not states else "unspecified part of " + ", ".join(states) if vague else "not placed"
            unplaced.append((area, len(ids), reason))
        rows += [(i, s, LABEL[s, k], area, m) for i in ids for s, k, m in dict.fromkeys(placed)]
    rows = pd.DataFrame(rows, columns=["source_id", "state", "district", "source_district", "method"]).drop_duplicates(["source_id", "state", "district"])
    cross = rows.drop(columns="source_id").drop_duplicates().rename(columns={"district": "pulse_district"})
    whole = cross.method.eq("statewide")
    cross = pd.concat([cross[~whole], cross[whole].assign(pulse_district="(every district)").drop_duplicates()])
    unplaced = pd.DataFrame(unplaced, columns=["area", "incidents", "reason"]).assign(source="accessnow")
    return rows.assign(source="accessnow"), cross.assign(source="accessnow", score=None), statewide, unplaced


def main():
    sflc, accessnow = read_sflc(), read_accessnow()
    sflc_rows, sflc_cross, sflc_whole = place_sflc(sflc)
    an_rows, an_cross, an_whole, an_unplaced = place_accessnow(accessnow)
    sflc["end_date_published"] = pd.NaT
    incidents = pd.concat([sflc, accessnow], ignore_index=True)
    places = pd.concat([sflc_rows, an_rows], ignore_index=True)
    key = list(zip(incidents.source, incidents.source_id))
    states = places.groupby(["source", "source_id"]).state.agg(lambda s: "; ".join(sorted(set(s))))
    incidents["state"] = [states.get(k, s) for k, s in zip(key, incidents.state)]
    incidents["statewide"] = [k in {("sflc", i) for i in sflc_whole} | {("accessnow", i) for i in an_whole} for k in key]
    incidents["districts_placed"] = places.groupby(["source", "source_id"]).size().reindex(key).fillna(0).astype(int).to_numpy()
    incidents["end_unknown"] = ~incidents.end_basis.isin(["window", "stated hours", "published end date"])
    last = incidents.start_date + pd.to_timedelta(incidents.days_counted - 1, unit="D")
    incidents["end_date"] = last.where(~incidents.end_unknown, incidents.end_date_published)
    columns = ["source", "source_id", "source_url", "state", "area", "start_date", "end_date", "end_unknown", "end_basis", "days_counted",
               "duration_days", "networks", "reason", "kind", "statewide", "districts_placed", "description"]
    assert not incidents.duplicated(["source", "source_id"]).any()
    incidents.sort_values(["start_date", "source", "source_id"])[columns].to_csv(FOLDER / "incidents.csv", index=False, date_format="%Y-%m-%d")

    assert not places.duplicated(["source", "source_id", "state", "district"]).any()
    places = places[["source", "source_id", "state", "district", "source_district", "method"]].sort_values(["source", "source_id", "state", "district"])
    places.to_csv(FOLDER / "incident_districts.csv", index=False)
    cross = pd.concat([sflc_cross, an_cross])[["source", "state", "source_district", "pulse_district", "method", "score"]]
    cross.sort_values(["source", "state", "source_district", "pulse_district"]).to_csv(FOLDER / "district_crosswalk.csv", index=False)
    lost = sflc_cross[sflc_cross.pulse_district.isna()]
    names = sflc.assign(name=sflc.area.str.split(",")).explode("name").assign(name=lambda x: x.name.str.strip())
    sflc_unplaced = pd.DataFrame({"area": lost.state + ": " + lost.source_district, "incidents": [(names.name.eq(n) & names.state.eq(s)).sum() for s, n in zip(lost.state, lost.source_district)],
                                  "reason": "tracker district name not matched to a Pulse district", "source": "sflc"})
    pd.concat([sflc_unplaced, an_unplaced])[["source", "area", "incidents", "reason"]].sort_values(["source", "area"]).to_csv(FOLDER / "unplaced_areas.csv", index=False)

    # One row per incident, district and calendar day, then collapse to district-days.
    use = incidents[incidents.kind.ne("service")].merge(places, on=["source", "source_id"], suffixes=("_incident", ""))
    use = use.loc[use.index.repeat(use.days_counted)]
    use["date"] = use.start_date + pd.to_timedelta(use.groupby(level=0).cumcount(), unit="D")
    full = use.kind.eq("full")
    flags = pd.DataFrame({
        "state": use.state, "district": use.district, "date": use.date,
        "shutdown": full, "throttle": ~full,
        "sflc": full & use.source.eq("sflc"), "accessnow": full & use.source.eq("accessnow"),
        "wider_than_mobile": full & use.networks.ne("mobile"), "known_end": full & ~use.end_unknown,
        "named": full & use.method.ne("statewide"),
    })
    days = flags.groupby(["state", "district", "date"], as_index=False).max()
    days["mobile_only"] = days.shutdown & ~days.wider_than_mobile
    days["unknown_end_only"] = days.shutdown & ~days.known_end
    days["statewide_only"] = days.shutdown & ~days.named
    days["throttle_only"] = days.throttle & ~days.shutdown
    out = days[days.date.ge("2017-01-01")][["state", "district", "date", "shutdown", "sflc", "accessnow", "mobile_only", "unknown_end_only", "statewide_only", "throttle_only"]]
    out.astype({c: int for c in out.columns[3:]}).to_csv(FOLDER / "district_day.csv", index=False, date_format="%Y-%m-%d")

    grid = PULSE[["state", "district"]].merge(pd.DataFrame({"period": QUARTERS}), how="cross")
    days["period"] = days.date.dt.to_period("Q")
    sums = days.groupby(["state", "district", "period"])[["shutdown", "sflc", "accessnow", "mobile_only", "unknown_end_only", "statewide_only", "throttle_only"]].sum()
    sums.columns = ["shutdown_days", "shutdown_days_sflc", "shutdown_days_accessnow", "shutdown_days_mobile_only",
                    "shutdown_days_unknown_end", "shutdown_days_statewide_only", "throttle_days"]
    started = incidents[incidents.kind.eq("full")].merge(places, on=["source", "source_id"], suffixes=("_incident", ""))
    started["period"] = started.start_date.dt.to_period("Q")
    counts = started.groupby(["state", "district", "period", "source"]).size().unstack("source", fill_value=0).add_prefix("shutdown_incidents_")
    panel = grid.join(sums, on=["state", "district", "period"]).join(counts, on=["state", "district", "period"]).fillna(0)
    panel["shutdown_incidents"] = panel[["shutdown_incidents_sflc", "shutdown_incidents_accessnow"]].max(axis=1)
    panel.insert(2, "year", panel.period.dt.year)
    panel.insert(3, "quarter", panel.period.dt.quarter)
    panel["days_in_quarter"] = panel.period.dt.end_time.dt.dayofyear - panel.period.dt.start_time.dt.dayofyear + 1
    assert (panel.shutdown_days <= panel.days_in_quarter).all() and not panel.duplicated(["state", "district", "period"]).any()
    assert (panel.shutdown_days >= panel[["shutdown_days_sflc", "shutdown_days_accessnow"]].max(axis=1)).all()
    panel = panel.astype({c: int for c in panel.columns if c.startswith(("shutdown", "throttle"))})
    panel.drop(columns="period").to_csv(FOLDER / "district_quarter.csv", index=False)

    state = panel.groupby(["state", "year", "quarter"], as_index=False).agg(
        pulse_districts=("district", "size"), days_in_quarter=("days_in_quarter", "first"),
        shutdown_district_days=("shutdown_days", "sum"), shutdown_district_days_unknown_end=("shutdown_days_unknown_end", "sum"),
        throttle_district_days=("throttle_days", "sum"))
    state["shutdown_share"] = (state.shutdown_district_days / (state.pulse_districts * state.days_in_quarter)).round(6)
    began = started.drop_duplicates(["source", "source_id", "state"]).assign(year=lambda x: x.period.dt.year, quarter=lambda x: x.period.dt.quarter)
    began = began.groupby(["state", "year", "quarter", "source"]).size().unstack("source", fill_value=0).add_prefix("shutdown_incidents_")
    state = state.join(began, on=["state", "year", "quarter"]).fillna(0).astype({"shutdown_incidents_sflc": int, "shutdown_incidents_accessnow": int})
    state.to_csv(FOLDER / "state_quarter.csv", index=False)
    print(len(incidents), "incidents;", len(places), "incident-district rows;", int(panel.shutdown_days.gt(0).sum()), "district-quarters with a shutdown")


if __name__ == "__main__":
    main()
