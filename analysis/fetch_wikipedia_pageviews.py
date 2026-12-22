"""Download what `prepare_wikipedia_pageviews.py` reads: Wikipedia table dumps, Wikidata records and monthly page views.

Run from `analysis/` as `python fetch_wikipedia_pageviews.py <step>`, the steps alternating with those of the
prepare script (see data/wikipedia_pageviews/README.md for the order):

  dumps     seven table dumps of 1 December 2026 from dumps.wikimedia.org (1.6 GB), one at a time:
            English Wikipedia's page index, redirects, coordinates, page properties and language links,
            and Hindi Wikipedia's page index and redirects.
  entities  the Wikidata record of every article in `candidates.csv`, of each district's "capital" and of
            every class those items are an instance of, from www.wikidata.org/wiki/Special:EntityData,
            district articles first and then places by rank. Half a second between requests.
  views     monthly page views by people (`agent=user`, spiders and automated traffic left out) of every
            title in `fetch_list.csv`, in its order, from July 2015 to the last full month, from the
            Wikimedia Analytics API. The list is read again before every request, so a longer list
            written meanwhile is picked up. One request every 6.5 seconds: see below. `views 3.5` stops
            after the tiers up to 3.5 of the list (headquarters, first destinations, district articles
            and the older titles of those): the run recorded in the README.
  check     daily views of the last full month for five titles, to set beside the monthly figures, and
            the days of the running month already published for one of them.
  sources   writes `sources_rows.csv` (address, date, size and SHA-256 of every file under `raw/`).

Rules kept. Each site's robots.txt is read first and saved under `raw/robots/`. wikimedia.org (the page-view
API) and dumps.wikimedia.org serve none; www.wikidata.org disallows `/wiki/Special:` and then allows
`/wiki/Special:EntityData/*.`, the only path used there. query.wikidata.org (the SPARQL service) disallows
`/sparql` to every client and en.wikipedia.org disallows `/w/` and `/api/`, so neither the query service nor
Wikipedia's own API is used: that is why the article list is built from the dumps. Every request names the
client as `research-data-fetch/1.0 (district page views; no contact)` and nothing else. Wikimedia asks for a
contact address in that name and allows a client without one ten API requests a minute (200 with one); the
script keeps under ten, obeys `Retry-After` on a 429 and stops on a 403. A file already under `raw/` is not
asked for again (delete it to refresh).
"""

import csv
import datetime
import gzip
import hashlib
import json
import sys
import time
import urllib.parse

import pandas as pd
import requests
from prepare_wikipedia_pageviews import DUMP, DUMPS, FOLDER, RAW, capitals, entity, entity_file, view_file

AGENT = "research-data-fetch/1.0 (district page views; no contact)"
DUMP_FILES = [f"enwiki-{DUMP}-geo_tags.sql.gz", f"enwiki-{DUMP}-redirect.sql.gz", f"enwiki-{DUMP}-pages-articles-multistream-index.txt.bz2", f"enwiki-{DUMP}-page_props.sql.gz",
              f"enwiki-{DUMP}-langlinks.sql.gz", f"hiwiki-{DUMP}-redirect.sql.gz", f"hiwiki-{DUMP}-pages-articles-multistream-index.txt.bz2"]
ENTITY = "https://www.wikidata.org/wiki/Special:EntityData/{}.json"
VIEWS = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/{project}/all-access/user/{title}/monthly/2015070100/{end}"
ROBOTS = {"wikimedia.org": "https://wikimedia.org/robots.txt", "dumps.wikimedia.org": "https://dumps.wikimedia.org/robots.txt", "www.wikidata.org": "https://www.wikidata.org/robots.txt"}
ENTITY_PAUSE, VIEW_PAUSE = 0.5, 6.5
CHECK_TITLES = ["Agra", "Shimla", "Varanasi", "Madurai", "Guwahati"]   # five headquarters towns, picked before any figure was seen
LOG = RAW / "downloads.csv"       # one line per file fetched: path under raw/, date, address, what it is


class Refused(Exception):
    """The site said no (403, a robots.txt rule, repeated 429). The run stops; nothing is tried another way."""


session = requests.Session()
session.headers.update({"User-Agent": AGENT, "Accept-Encoding": "gzip"})


def get(url, stream=False):
    """One polite request. Waits as told on a 429, a quarter of an hour on a server error, and gives up on a refusal."""
    for attempt in range(6):
        reply = session.get(url, timeout=120, stream=stream)
        if reply.status_code == 429:
            wait = int(reply.headers.get("Retry-After", "60")) + 2
            print(f"  429 from {urllib.parse.urlsplit(url).netloc}: waiting {wait} s", flush=True)
            time.sleep(wait)
        elif reply.status_code >= 500:
            print(f"  {reply.status_code} from {urllib.parse.urlsplit(url).netloc}: waiting 15 minutes", flush=True)
            time.sleep(900)
        elif reply.status_code in (401, 403):
            raise Refused(f"{reply.status_code} for {url}")
        else:
            return reply
    raise Refused(f"still refused after {attempt + 1} tries: {url}")


def log(path, url, form, day=None):
    new = not LOG.exists()
    with open(LOG, "a", newline="") as out:
        if new:
            csv.writer(out).writerow(["file", "retrieved", "source_url", "snapshot_form"])
        csv.writer(out).writerow([path.relative_to(RAW).as_posix(), day or datetime.date.today().isoformat(), url, form])


def robots():
    """Save each site's robots.txt and stop if it bars a path used here."""
    (RAW / "robots").mkdir(parents=True, exist_ok=True)
    for host, url in ROBOTS.items():
        path = RAW / "robots" / f"{host}.txt"
        if not path.exists():
            reply = get(url)
            path.write_bytes(f"HTTP {reply.status_code}\n".encode() + reply.content)
            log(path, url, "HTTP status line followed by the reply")
            time.sleep(1)
        status, _, body = path.read_text(encoding="utf-8", errors="replace").partition("\n")
        if status == "HTTP 404":
            continue  # no robots.txt: no rule is stated
        if host == "www.wikidata.org" and "\nAllow: /wiki/Special:EntityData/*." in body:
            continue
        raise Refused(f"{host}: robots.txt answered {status} and does not clearly allow the path used")


def dumps():
    DUMPS.mkdir(parents=True, exist_ok=True)
    logged = set(pd.read_csv(LOG).file) if LOG.exists() else set()
    for name in DUMP_FILES:
        path = DUMPS / name
        url = f"https://dumps.wikimedia.org/{name.split('-')[0]}/{DUMP}/{name}"
        if path.exists():
            if f"dumps/{name}" not in logged:  # fetched before the log was kept: the file's own date is its download date
                log(path, url, "original table dump", datetime.date.fromtimestamp(path.stat().st_mtime).isoformat())
            continue
        part = path.with_name(name + ".part")
        with get(url, stream=True) as reply, open(part, "wb") as out:
            if reply.status_code != 200:
                raise Refused(f"{reply.status_code} for {url}")
            for block in reply.raw.stream(1 << 20, decode_content=False):
                out.write(block)
        part.rename(path)
        log(path, url, "original table dump")
        print(name, path.stat().st_size, flush=True)
        time.sleep(2)


def wanted_entities():
    """Wikidata ids still to fetch, most useful first: districts, listed headquarters, places by rank; then capitals and classes."""
    c = pd.read_csv(FOLDER / "candidates.csv").dropna(subset=["wikidata_id"])
    order = pd.concat([c[c.role.eq("district")], c[c.role.eq("headquarters (listed)")], c[c.role.eq("place") & c.candidate_rank.le(3)],
                       c[c.role.eq("place") & c.candidate_rank.gt(3)].sort_values("candidate_rank", kind="stable"), c[c.role.eq("headquarters (same name)")]])
    first = list(dict.fromkeys(order.wikidata_id))
    return first, set(c[c.role.eq("district")].wikidata_id), set(c[c.role.ne("district")].wikidata_id)


def fetch_entity(item):
    path = entity_file(item)
    if path.exists():
        return False
    url = ENTITY.format(item)
    reply = get(url)
    if reply.status_code != 200:
        body = json.dumps({"entities": {}, "status": reply.status_code}).encode()
    else:
        body = reply.content
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(body, mtime=0))
    log(path, url, "Wikidata record as JSON, gzipped here" if reply.status_code == 200 else f"HTTP {reply.status_code}: no record")
    time.sleep(ENTITY_PAUSE)
    return True


def entities():
    """Records of the candidates in order; after every 200, the capitals and classes that the records so far name."""
    first, districts, others = wanted_entities()
    done = 0

    def follow_up():
        """Capitals that the district records so far name, and the classes that places, headquarters and capitals belong to."""
        extra = []
        for item in first:
            record = entity(item)
            if record is None:
                continue
            if item in districts:
                for capital in capitals(record):
                    extra.append(capital)
                    extra += (entity(capital) or {}).get("classes", [])
            if item in others:
                extra += record["classes"]
        return [item for item in dict.fromkeys(extra) if not entity_file(item).exists()]

    todo = [item for item in first if not entity_file(item).exists()]
    print(f"{len(first)} candidate records, {len(todo)} to fetch", flush=True)
    while todo:
        for item in todo[:200]:
            done += fetch_entity(item)
        todo = todo[200:]
        for item in follow_up():
            done += fetch_entity(item)
        print(f"  {done} fetched, {len(todo)} candidates left", flush=True)
    for _ in range(3):  # capitals name classes of their own
        for item in follow_up():
            done += fetch_entity(item)
    print(f"{done} records fetched this run", flush=True)


def views(last_tier=None):
    """Monthly views of the next title in `fetch_list.csv` that has none yet, until the list (or its tiers up to `last_tier`) is done."""
    today = datetime.date.today()
    end = (today.replace(day=1) - datetime.timedelta(days=1)).strftime("%Y%m%d00")
    done = 0
    while True:
        todo = pd.read_csv(FOLDER / "fetch_list.csv", keep_default_na=False).sort_values("fetch_order", kind="stable")
        if last_tier is not None:
            todo = todo[todo.tier.astype(float) <= last_tier]
        row = next((r for r in todo.itertuples() if not view_file(r.project, r.title).exists()), None)
        if row is None:
            print(f"nothing left in fetch_list.csv{'' if last_tier is None else f' up to tier {last_tier:g}'} ({len(todo)} titles); {done} fetched this run", flush=True)
            return
        started = time.time()
        url = VIEWS.format(project=row.project, title=urllib.parse.quote(row.title.replace(" ", "_"), safe=""), end=end)
        reply = get(url)
        path = view_file(row.project, row.title)
        path.parent.mkdir(parents=True, exist_ok=True)
        if reply.status_code == 200:
            path.write_bytes(reply.content)
            log(path, url, "API reply as JSON")
        elif reply.status_code == 404:  # the API's answer when a title has no recorded views in the period
            path.write_text(json.dumps({"items": [], "status": 404, "title": row.title}))
            log(path, url, "HTTP 404 (no views recorded for this title): an empty list written here")
        else:
            raise Refused(f"{reply.status_code} for {url}")
        done += 1
        if done % 50 == 0:
            left = sum(not view_file(r.project, r.title).exists() for r in todo.itertuples())
            print(f"  {done} fetched this run, {left} left; last: {row.project} {row.title}", flush=True)
        time.sleep(max(0.0, VIEW_PAUSE - (time.time() - started)))


def check():
    """Daily views of the last full month for five titles, to set beside the monthly figure (`coverage.csv` reports the comparison)."""
    today = datetime.date.today()
    last = today.replace(day=1) - datetime.timedelta(days=1)
    asked = [(title, f"daily_{last:%Y%m}_{title.replace(' ', '_')}.json", f"{last:%Y%m}0100", f"{last:%Y%m%d}00") for title in CHECK_TITLES]
    # and the days of the running month that are already out, to see how soon a day is published
    asked.append((CHECK_TITLES[0], f"daily_to_{today:%Y%m%d}_{CHECK_TITLES[0]}.json", f"{today:%Y%m}0100", f"{today:%Y%m%d}00"))
    for title, name, start, end in asked:
        path = RAW / "checks" / name
        if path.exists():
            continue
        url = VIEWS.format(project="en.wikipedia", title=urllib.parse.quote(title.replace(" ", "_"), safe=""), end=end).replace("/monthly/2015070100/", f"/daily/{start}/")
        reply = get(url)
        if reply.status_code != 200:
            raise Refused(f"{reply.status_code} for {url}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(reply.content)
        log(path, url, "API reply as JSON, daily figures for a check")
        time.sleep(VIEW_PAUSE)


def sources():
    """`sources_rows.csv`: every file under raw/ with the address it came from."""
    seen = pd.read_csv(LOG).drop_duplicates("file", keep="last").set_index("file")
    rows = []
    for path in sorted(p for p in RAW.rglob("*") if p.is_file() and p != LOG and not p.name.endswith(".part")):
        name = path.relative_to(RAW).as_posix()
        if name not in seen.index:
            print("not in the download log, left out:", name)
            continue
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                digest.update(block)
        rows.append([f"wikipedia_pageviews/raw/{name}", seen.retrieved[name], seen.source_url[name], seen.snapshot_form[name], path.stat().st_size, digest.hexdigest()])
    with open(FOLDER / "sources_rows.csv", "w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"])
        writer.writerows(rows)
    print(len(rows), "files listed in sources_rows.csv")


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step not in ("dumps", "entities", "views", "check", "sources"):
        sys.exit(__doc__)
    if step != "sources":
        robots()
    if step == "views" and len(sys.argv) > 2:
        views(float(sys.argv[2]))
    else:
        {"dumps": dumps, "entities": entities, "views": views, "check": check, "sources": sources}[step]()
