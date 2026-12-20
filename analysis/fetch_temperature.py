"""Download India Meteorological Department (IMD) gridded daily maximum and minimum temperature.

Source: IMD Pune, Climate Monitoring and Prediction Group, "Gridded Data" (https://imdpune.gov.in/lrfindex.php).
Two public download forms are used, both for the same 1 x 1 degree grid (31 x 31 cells, first cell centred
on 7.5 N 67.5 E, float32, degrees Celsius, 99.9 = no data):

* the yearly archive, one file per variable and year with one 31 x 31 record per day
  (`raw/MaxT_2017.GRD`, `raw/MinT_2017.GRD`, ...), from 2017 to the last year IMD has published;
* the real-time daily files, one file per variable and day (`raw/realtime/max1_ddmmyyyy.grd`,
  `raw/realtime/min1_ddmmyyyy.grd`), from 1 January of the last archive year to yesterday. The last
  archive year is fetched in both forms so prepare_temperature.py can measure how far the two differ.

A date or year IMD has not published comes back as an empty reply and is not saved. Files already in
`data/temperature/raw/` are not requested again, so the script can be run again to top the folder up.
`data/temperature/sources_rows.csv` lists every raw file. Needs the network; about 2 requests a second.

Usage: `.venv/bin/python analysis/fetch_temperature.py`
"""

import hashlib
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

DATA = Path(__file__).resolve().parents[1] / "data"
FOLDER = DATA / "temperature"
RAW = FOLDER / "raw"
BASE = "https://imdpune.gov.in/cmpg/"
FIRST_YEAR = 2017
RECORD = 31 * 31 * 4  # bytes in one day's grid
PAUSE = 0.5  # seconds between requests
# variable: (yearly form, yearly field, yearly file, real-time form, real-time field, real-time file)
FORMS = {
    "tmax": ("Griddata/maxtemp.php", "maxtemp", "MaxT_{}.GRD", "Realtimedata/maxone/maxone.php", "maxone", "max1_{}.grd"),
    "tmin": ("Griddata/mintemp.php", "mintemp", "MinT_{}.GRD", "Realtimedata/minone/minone.php", "min", "min1_{}.grd"),
}


def post(session, url, field, value):
    """One form download. Retries when the server is busy; a refusal (401, 403) stops the script."""
    for attempt in range(5):
        try:
            reply = session.post(url, data={field: value}, timeout=120)
        except requests.RequestException as error:
            print("retry", url, value, str(error)[:80], flush=True)
            time.sleep(10 * (attempt + 1))
            continue
        if reply.status_code in (401, 403):
            raise SystemExit(f"{url} refused the request ({reply.status_code}); not retried")
        if reply.status_code == 429 or reply.status_code >= 500:
            time.sleep(10 * (attempt + 1))
            continue
        reply.raise_for_status()
        time.sleep(PAUSE)
        return reply.content
    raise SystemExit(f"{url} {field}={value}: no reply after 5 attempts")


def days_in(year):
    return (date(year + 1, 1, 1) - date(year, 1, 1)).days


def fetch_yearly(session, today):
    """Yearly archive files; returns the last year held for both variables."""
    for year in range(FIRST_YEAR, today.year + 1):
        for variable, (form, field, name, *_) in FORMS.items():
            path = RAW / name.format(year)
            if path.exists():
                continue
            body = post(session, BASE + form, field, year)
            if len(body) == days_in(year) * RECORD:
                path.write_bytes(body)
                print("saved", path.name, flush=True)
            else:
                print(f"{variable} {year}: not published as a yearly file ({len(body)} bytes)", flush=True)
    held = [y for y in range(FIRST_YEAR, today.year + 1) if all((RAW / f[2].format(y)).exists() for f in FORMS.values())]
    assert held == list(range(FIRST_YEAR, held[-1] + 1)), held
    return held[-1]


def fetch_realtime(session, first, last):
    """Real-time daily files from `first` to `last`; returns the dates with no file."""
    (RAW / "realtime").mkdir(parents=True, exist_ok=True)
    missing = []
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        stamp = day.strftime("%d%m%Y")
        for variable, (*_, form, field, name) in FORMS.items():
            path = RAW / "realtime" / name.format(stamp)
            if path.exists():
                continue
            body = post(session, BASE + form, field, stamp)
            if len(body) == RECORD:
                path.write_bytes(body)
            else:
                missing.append((variable, day.isoformat(), len(body)))
        if day.day == 1:
            print("real-time", day.isoformat(), flush=True)
    return missing


def list_sources():
    """Write sources_rows.csv in the column order of data/sources.csv, keeping known download dates."""
    known = {}
    for listing in [DATA / "sources.csv", FOLDER / "sources_rows.csv"]:
        if listing.exists():
            old = pd.read_csv(listing)
            known.update(zip(old.sha256, old.retrieved))
    rows = []
    by_date = lambda p: (p.stem[-4:], p.stem[-6:-4], p.stem[-8:-6], p.name)  # names end in ddmmyyyy
    for path in sorted(RAW.glob("*.GRD")) + sorted((RAW / "realtime").glob("*.grd"), key=by_date):
        variable = "tmax" if path.name.lower().startswith("max") else "tmin"
        yearly_form, yearly_field, _, daily_form, daily_field, _ = FORMS[variable]
        if path.suffix == ".GRD":
            url, field, value = BASE + yearly_form, yearly_field, path.stem[-4:]
            form = f"original binary GRD, yearly archive, one 31 x 31 float32 record per day (HTTP POST form field {field}={value})"
        else:
            url, field, value = BASE + daily_form, daily_field, path.stem[-8:]
            form = f"original binary GRD, real-time daily file, one 31 x 31 float32 record (HTTP POST form field {field}={value})"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        retrieved = known.get(digest, date.fromtimestamp(path.stat().st_mtime).isoformat())
        rows.append(
            {
                "source_file": path.relative_to(DATA).as_posix(),
                "retrieved": retrieved,
                "source_url": url,
                "snapshot_form": form,
                "bytes": path.stat().st_size,
                "sha256": digest,
            }
        )
    pd.DataFrame(rows).to_csv(FOLDER / "sources_rows.csv", index=False)
    return len(rows)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "python-requests"
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()  # IMD dates are Indian Standard Time
    last_archive_year = fetch_yearly(session, today)
    print("yearly archive held through", last_archive_year, flush=True)
    missing = fetch_realtime(session, date(last_archive_year, 1, 1), today)
    print(len(missing), "real-time files not published:", missing[:20], "..." if len(missing) > 20 else "")
    print(list_sources(), "raw files listed in sources_rows.csv")


if __name__ == "__main__":
    main()
