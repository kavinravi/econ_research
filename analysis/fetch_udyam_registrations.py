"""Download what is openly published on Udyam (MSME) registrations by district.

No open source gives registrations by district and month (see `data/udyam_registrations/README.md`).
This script collects the three things that are open, into `data/udyam_registrations/raw/`:

1. `docs/RSQ_2479_10082026.pdf` - the Ministry of MSME's annex to Lok Sabha Unstarred Question 2479
   (10 August 2026): registrations by district and financial year, 2021-22 to 2025-26, split by size
   and by manufacturing / services / trading. Posted on udyamregistration.gov.in.
   `docs/AU1883_goP9ZQ.pdf` - the reply to Question 1883 (11 December 2025): registrations by state
   and financial year from 2020-21, Udyam and the Udyam Assist Platform together.
2. `wayback/` - Internet Archive captures of the MSME dashboard's district page
   (`udyam_dist_wise.aspx?stid=<state>`, cumulative registrations by district on the capture date)
   and state page (`Udyam_Statewise.aspx`). The live district page no longer returns rows.
3. `live/` - today's state page (cumulative, with the Udyam Assist Platform shown apart) and one
   district page, kept as evidence that it is empty.

Files already present are kept, so the script can be re-run to resume. About 950 requests, one
every 4 seconds, and it stops at the first refusal (HTTP 403 or 429). On 20 December 2026 the
Internet Archive answered 429 after three pages, so only a few state captures are in `raw/`.
`sources_rows.csv` lists every file with its size and SHA-256; `--list` rewrites it from the files
present without making any request.

The dashboard's server sends its certificate without the issuing (intermediate) certificate, so a
default client cannot verify it. `ca_bundle` fetches the intermediate named in the certificate,
checks that a root authority already trusted on this machine signed it, and verifies the site
against that. Certificate checking is never switched off.
"""
import csv
import datetime as dt
import gzip
import hashlib
import re
import ssl
import sys
import tempfile
import time
from pathlib import Path

import certifi
import requests
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID

FOLDER = Path(__file__).resolve().parents[1] / "data" / "udyam_registrations"
RAW = FOLDER / "raw"
AGENT = {"User-Agent": "Mozilla/5.0"}
PAUSE = 4  # seconds between requests

DASHBOARD = "https://dashboard.msme.gov.in/"
PORTAL = "https://udyamregistration.gov.in/"
SANSAD = "https://sansad.in/getFile/loksabhaquestions/annex/"
CDX = "https://web.archive.org/cdx/search/cdx"
ARCHIVE = "https://web.archive.org/web/{stamp}id_/{url}"
CDX_QUERIES = {  # raw index file -> the URL pattern asked of the Internet Archive
    "wayback/cdx_district.txt": "dashboard.msme.gov.in/udyam_dist_wise.aspx*",
    "wayback/cdx_state.txt": "dashboard.msme.gov.in/Udyam_Statewise.aspx",
}
CDX_FIELDS = "timestamp,original,statuscode,length,digest"


class Refused(Exception):
    """The site answered 403 or 429: stop asking."""


def ca_bundle(host):
    """Path of a CA file that can verify `host` when it omits its intermediate certificate."""
    roots = x509.load_pem_x509_certificates(Path(certifi.where()).read_bytes())
    leaf = x509.load_pem_x509_certificate(ssl.get_server_certificate((host, 443)).encode())
    access = leaf.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
    link = next(a.access_location.value for a in access if a.access_method == AuthorityInformationAccessOID.CA_ISSUERS)
    if not link.startswith(("http://", "https://")):
        raise ValueError(f"unexpected issuer link {link}")
    body = requests.get(link, headers=AGENT, timeout=60).content
    issuer = x509.load_pem_x509_certificate(body) if body.startswith(b"-----") else x509.load_der_x509_certificate(body)
    for root in roots:  # accept the intermediate only if a trusted root signed it
        if root.subject == issuer.issuer:
            issuer.verify_directly_issued_by(root)
            break
    else:
        raise ValueError(f"no trusted root signed {issuer.subject.rfc4514_string()}")
    bundle = Path(tempfile.mkdtemp()) / "bundle.pem"
    bundle.write_bytes(Path(certifi.where()).read_bytes() + b"\n" + issuer.public_bytes(Encoding.PEM))
    return str(bundle)


def get(session, url, verify=True, params=None, tries=3):
    """One polite GET. Raises Refused on 403/429; returns None after repeated server errors."""
    for attempt in range(tries):
        try:
            reply = session.get(url, params=params, timeout=(30, 180), verify=verify)
        except requests.exceptions.SSLError:
            raise
        except requests.RequestException as error:
            reply, problem = None, repr(error)
        else:
            problem = f"HTTP {reply.status_code}"
        time.sleep(PAUSE)
        if reply is not None and reply.status_code in (403, 429):
            raise Refused(f"{problem} for {url}")
        if reply is not None and reply.status_code == 200:
            return reply
        if reply is not None and reply.status_code == 404:
            return None
        print(f"  {problem} for {url} (attempt {attempt + 1})", flush=True)
        time.sleep(60)
    return None


def captures(index):
    """(timestamp, original URL) of each distinct capture listed in a saved CDX index file."""
    seen, rows = set(), []
    for line in (RAW / index).read_text().splitlines():
        stamp, url, status, _, digest = line.split(" ")
        if status == "200" and (url, digest) not in seen:
            seen.add((url, digest))
            rows.append((stamp, url))
    return rows


def plan(today):
    """Every file wanted: (path under raw/, URL, how it is stored)."""
    page = "original HTML, gzip-compressed"
    jobs = [
        ("docs/RSQ_2479_10082026.pdf", PORTAL + "docs/RSQ_2479_10082026.pdf", "original PDF"),
        ("docs/Udyam_Metadata.pdf", PORTAL + "docs/Udyam_Metadata.pdf", "original PDF"),
        ("docs/AU1883_goP9ZQ.pdf", SANSAD + "186/AU1883_goP9ZQ.pdf?source=pqals", "original PDF"),
        (f"live/Udyam_Statewise_{today}.html.gz", DASHBOARD + "Udyam_Statewise.aspx", page),
        (f"live/udyam_dist_wise_stid27_{today}.html.gz", DASHBOARD + "udyam_dist_wise.aspx?stid=27", page + " (no rows: the live district page is empty)"),
    ]
    archived = "Internet Archive capture of {stamp} (raw, as archived), gzip-compressed"
    for index, folder in [("wayback/cdx_state.txt", "state"), ("wayback/cdx_district.txt", "district")]:
        if (RAW / index).exists():
            for stamp, url in captures(index):
                state = re.search(r"stid=(\d+)", url)
                if folder == "district" and not state:
                    continue
                name = f"{stamp}_stid{state.group(1)}" if state else stamp
                jobs.append((f"wayback/{folder}/{name}.html.gz", ARCHIVE.format(stamp=stamp, url=url), archived.format(stamp=stamp)))
    return jobs


def store(path, reply):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.name.endswith(".gz"):
        with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as packed:
            packed.write(reply.content)
    else:
        path.write_bytes(reply.content)


def live_day():
    """Date in the name of the live pages: the day they were first fetched, else today."""
    days = [p.name[-18:-8] for p in (RAW / "live").glob("Udyam_Statewise_*.html.gz")]
    return max(days, default=dt.date.today().isoformat())


def manifest(jobs):
    """Write sources_rows.csv for the files that exist."""
    rows = []
    for index, pattern in CDX_QUERIES.items():
        jobs = jobs + [(index, f"{CDX}?url={pattern}&fl={CDX_FIELDS}&filter=statuscode:200", "Internet Archive capture index (CDX), plain text")]
    for name, url, form in sorted(jobs):
        path = RAW / name
        if path.exists():
            data = path.read_bytes()
            day = dt.date.fromtimestamp(path.stat().st_mtime).isoformat()
            rows.append([f"udyam_registrations/raw/{name}", day, url, form, len(data), hashlib.sha256(data).hexdigest()])
    with open(FOLDER / "sources_rows.csv", "w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["source_file", "retrieved", "source_url", "snapshot_form", "bytes", "sha256"])
        writer.writerows(rows)
    print(f"{len(rows)} files listed in sources_rows.csv")


def main():
    if "--list" in sys.argv:  # rewrite sources_rows.csv from the files present, without any request
        return manifest(plan(live_day()))
    today = live_day()
    session = requests.Session()
    session.headers.update(AGENT)
    bundle = None
    try:
        for index, pattern in CDX_QUERIES.items():
            if not (RAW / index).exists():
                reply = get(session, CDX, params={"url": pattern, "fl": CDX_FIELDS, "filter": "statuscode:200", "limit": 50000})
                if reply is None:
                    sys.exit(f"no capture index for {pattern}")
                (RAW / index).parent.mkdir(parents=True, exist_ok=True)
                (RAW / index).write_bytes(reply.content)
        jobs = plan(today)
        todo = [job for job in jobs if not (RAW / job[0]).exists()]
        print(f"{len(jobs)} files wanted, {len(todo)} to fetch", flush=True)
        for done, (name, url, _) in enumerate(todo, 1):
            official = url.startswith((DASHBOARD, PORTAL))
            if official and bundle is None:
                bundle = ca_bundle("dashboard.msme.gov.in")
            reply = get(session, url, verify=bundle if official else True)
            if reply is None:
                print(f"  skipped {name}", flush=True)
                continue
            if "wayback/" in name and f"/web/{name.split('/')[-1][:14]}" not in reply.url:
                print(f"  skipped {name}: archive answered with another capture, {reply.url}", flush=True)
                continue
            store(RAW / name, reply)
            if done % 25 == 0:
                print(f"  {done}/{len(todo)}", flush=True)
    except Refused as refusal:
        print(f"stopped: {refusal}", flush=True)
    manifest(plan(today))


if __name__ == "__main__":
    main()
