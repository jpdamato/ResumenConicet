import argparse
import csv
import json
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone

import requests
from tqdm import tqdm

BASE_URL = "https://ri.conicet.gov.ar/server/api"
SITE_URL = "https://ri.conicet.gov.ar"
USER_AGENT = "conicet-metadata-downloader/1.0 (python-requests)"
PAGE_SIZE = 100          # DSpace's usual maximum
OVERLAP_PAGES = 5        # pages re-read when updating, in case items were removed
RETRY_STATUS = {429, 500, 502, 503, 504}

# Oldest first: new items are added at the end, so pages do not shift mid-download.
SORT_FIELD = "dc.date.accessioned"

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    uuid TEXT PRIMARY KEY,
    handle TEXT, url TEXT, title TEXT, authors TEXT, affiliations TEXT,
    date_issued TEXT, year INTEGER, type TEXT, journal TEXT, publisher TEXT,
    doi TEXT, language TEXT, subjects TEXT, abstract TEXT, last_modified TEXT,
    metadata TEXT NOT NULL,          -- every field, as JSON
    fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS items_year ON items(year);
CREATE TABLE IF NOT EXISTS seen (    -- which items each download has covered
    scope TEXT, uuid TEXT, PRIMARY KEY (scope, uuid)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS progress (
    scope TEXT PRIMARY KEY, next_page INTEGER, page_size INTEGER,
    total INTEGER, finished_at TEXT
);
CREATE TABLE IF NOT EXISTS failures ( -- positions the server could not return
    scope TEXT, position INTEGER, error TEXT, PRIMARY KEY (scope, position)
);
"""

COLUMNS = ["uuid", "handle", "url", "title", "authors", "affiliations", "date_issued",
           "year", "type", "journal", "publisher", "doi", "language", "subjects",
           "abstract", "last_modified"]

class ApiError(Exception):
    """The server answered, but not with something we can use."""

class ServerTrouble(ApiError):
    """Temporary-looking failure that survived all the retries."""

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

# ---------------------------------------------------------------- API client

class Client:
    def __init__(self, base_url, delay):
        self.base_url = base_url.rstrip("/")
        self.delay = delay
        self.last_request = 0.0
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})

    def get(self, path, params=None, attempts=6):
        url = self.base_url + path
        error = ""
        for attempt in range(1, attempts + 1):
            time.sleep(max(0, self.last_request + self.delay - time.monotonic()))
            wait = min(5 * 2 ** (attempt - 1), 120)
            try:
                response = self.session.get(url, params=params, timeout=(15, 120))
            except requests.exceptions.SSLError as exc:
                raise ApiError(f"TLS certificate problem: {exc}") from exc
            except requests.RequestException as exc:
                error = f"{type(exc).__name__}: {exc}"
            else:
                if response.ok:
                    try:
                        return response.json()
                    except ValueError:
                        raise ApiError(f"{response.url} returned "
                                       f"{response.headers.get('Content-Type')}, not JSON. "
                                       "The API may have moved (see --base).") from None
                error = f"HTTP {response.status_code}"
                if response.status_code not in RETRY_STATUS:
                    raise ApiError(f"{error} from {response.url}\n{response.text[:300]}")
                retry_after = response.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    wait = int(retry_after)
            finally:
                self.last_request = time.monotonic()
            if attempt < attempts:
                tqdm.write(f"  {error[:120]} - retrying in {wait}s", file=sys.stderr)
                time.sleep(wait)
        raise ServerTrouble(f"{error} (gave up after {attempts} attempts)")

    def search(self, page, size, year=None, attempts=6):
        """Return (items, page_info) for one page of search results."""
        params = {"dsoType": "ITEM", "page": page, "size": size, "sort": f"{SORT_FIELD},ASC"}
        if year:
            params["f.dateIssued"] = f"[{year} TO {year}],equals"
        data = self.get("/discover/search/objects", params, attempts)
        try:
            result = data["_embedded"]["searchResult"]
            info = result["page"]
            info["totalElements"], info["totalPages"], info["size"]
            objects = result.get("_embedded", {}).get("objects", [])
            items = [o["_embedded"]["indexableObject"] for o in objects]
        except (KeyError, TypeError) as exc:
            raise ApiError(f"Unexpected response structure, missing {exc}: "
                           f"{json.dumps(data)[:300]}") from exc
        return items, info

# ------------------------------------------------------------------- parsing

def to_row(item):
    """Flatten the commonly used fields. The complete metadata is kept as JSON."""
    metadata = item.get("metadata") or {}

    def values(*fields):
        """Values of the first of these fields that has any."""
        for field in fields:
            found = [v["value"] for v in metadata.get(field, []) if v.get("value")]
            if found:
                return found
        return []

    def first(*fields):
        return next(iter(values(*fields)), None)

    date_issued = first("dc.date.issued", "dc.date.available")
    year = re.match(r"\d{4}", date_issued or "")

    doi = None
    for field, entries in metadata.items():
        if field.startswith(("dc.identifier", "dc.relation")) and field != "dc.identifier.citation":
            for entry in entries:
                match = re.search(r"\b10\.\d{4,9}/\S+", entry.get("value") or "")
                if match and not doi:
                    doi = match.group().rstrip(".,;")

    handle = item.get("handle")
    return {
        "uuid": item.get("uuid") or item["id"],
        "handle": handle,
        "url": f"{SITE_URL}/handle/{handle}" if handle else None,
        "title": first("dc.title") or item.get("name"),
        "authors": "; ".join(values("dc.contributor.author", "dc.creator")),
        "affiliations": " | ".join(values("dc.description.fil")),
        "date_issued": date_issued,
        "year": int(year.group()) if year else None,
        "type": first("dc.type"),
        "journal": first("dc.journal.title", "dc.relation.ispartof", "dc.source"),
        "publisher": first("dc.publisher"),
        "doi": doi,
        "language": first("dc.language.iso", "dc.language"),
        "subjects": "; ".join(values("dc.subject")),
        "abstract": first("dc.description.abstract"),
        "last_modified": item.get("lastModified"),
        "metadata": json.dumps(metadata, ensure_ascii=False, separators=(",", ":")),
        "fetched_at": now(),
    }

# ------------------------------------------------------------------ download

def open_db(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    return db

def fetch_page(client, page, size, year):
    """
    Fetch one page. If it keeps failing, one broken item may be the cause, so split
    it into smaller pages to rescue the rest. Returns (items, info, failures).
    """
    try:
        items, info = client.search(page, size, year, attempts=6 if size > 10 else 2)
        return items, info, []
    except ServerTrouble as exc:
        if size == 1:
            return [], None, [(page, str(exc))]
        smaller = 10 if size > 10 and size % 10 == 0 else 1
        tqdm.write(f"  page {page + 1} keeps failing, trying it in blocks of {smaller}",
                   file=sys.stderr)
        items, info, failures = [], None, []
        per_page = size // smaller
        for sub_page in range(page * per_page, (page + 1) * per_page):
            sub_items, sub_info, sub_failures = fetch_page(client, sub_page, smaller, year)
            items += sub_items
            info = sub_info or info
            failures += sub_failures
        if info is None:    # nothing worked: the server is down, not one bad item
            raise ServerTrouble(str(exc)) from exc
        return items, {**info, "size": size}, failures

def save_page(db, scope, items, failures, next_page, size, total):
    """Store items and progress together, so a crash can never separate them."""
    rows = [to_row(item) for item in items]
    with db:
        if rows:
            names = list(rows[0])
            db.executemany(
                f"INSERT OR REPLACE INTO items ({','.join(names)}) "
                f"VALUES ({','.join(':' + n for n in names)})", rows)
            db.executemany("INSERT OR IGNORE INTO seen VALUES (?, ?)",
                           [(scope, row["uuid"]) for row in rows])
        db.executemany("INSERT OR REPLACE INTO failures VALUES (?, ?, ?)",
                       [(scope, position, error) for position, error in failures])
        db.execute("INSERT OR REPLACE INTO progress VALUES (?, ?, ?, ?, NULL)",
                   (scope, next_page, size, total))

def download(client, db, year=None, full=False):
    scope = str(year) if year else "all"
    if full:
        with db:
            for table in ("progress", "seen", "failures"):
                db.execute(f"DELETE FROM {table} WHERE scope = ?", (scope,))

    page, size = 0, PAGE_SIZE
    state = db.execute("SELECT * FROM progress WHERE scope = ?", (scope,)).fetchone()
    if state:
        page, size = state["next_page"], state["page_size"]
        print(f"{'Checking for new items' if state['finished_at'] else 'Continuing'} "
              f"from page {page + 1}.")

    first_page = True
    with tqdm(unit=" items", desc=f"CONICET {scope}", dynamic_ncols=True) as bar:
        while True:
            items, info, failures = fetch_page(client, page, size, year)

            if info["size"] != size:
                tqdm.write(f"The server limits pages to {info['size']} items; using that.")
                size, page = info["size"], 0
                continue

            total = info["totalElements"]
            total_pages = -(-total // size)
            if page >= total_pages:
                break
            if not items and not failures:
                raise ApiError(f"Page {page + 1} of {total_pages} came back empty.")
            if year and first_page:
                dates = [v.get("value") or "" for i in items
                         for v in (i.get("metadata") or {}).get("dc.date.issued", [])]
                if sum(d.startswith(str(year)) for d in dates) < len(dates) / 2:
                    raise ApiError("The server ignored the year filter. Download everything "
                                   "and filter by year when exporting.")

            if first_page:
                # Start from what earlier runs covered, without counting it as speed.
                bar.total = total
                bar.n = bar.initial = bar.last_print_n = min(page * size, total)
                first_page = False

            page += 1
            save_page(db, scope, items, failures, page, size, total)
            bar.total = total
            bar.update(len(items) + len(failures))
            if page >= total_pages:
                break

    with db:
        db.execute("INSERT OR REPLACE INTO progress VALUES (?, ?, ?, ?, ?)",
                   (scope, max(0, total_pages - OVERLAP_PAGES), size, total, now()))
    return report(db, scope, total)

def report(db, scope, total):
    stored = db.execute("SELECT COUNT(*) FROM seen WHERE scope = ?", (scope,)).fetchone()[0]
    failed = db.execute("SELECT COUNT(*) FROM failures WHERE scope = ?", (scope,)).fetchone()[0]
    print(f"\nDone: {stored:,} items stored, the server reports {total:,}.")
    if failed:
        print(f"The server failed on {failed} item(s); see the 'failures' table.")
    if stored < total:
        print(f"INCOMPLETE: {total - stored:,} missing. Run again with --full to re-read "
              "every page (nothing already stored is deleted).")
    elif stored > total:
        print(f"{stored - total:,} stored item(s) are no longer listed by the server.")
    return stored >= total

# ------------------------------------------------------------ other commands

def check(client):
    root = client.get("", attempts=2)
    print(f"API:         {client.base_url}\nName:        {root.get('dspaceName')}\n"
          f"Version:     {root.get('dspaceVersion')}")
    items, info = client.search(0, PAGE_SIZE, attempts=2)
    print(f"Items:       {info['totalElements']:,}\n"
          f"Page size:   {info['size']} ({info['totalPages']:,} pages)")
    year = datetime.now().year
    _, year_info = client.search(0, 1, year, attempts=2)
    print(f"Items {year}:  {year_info['totalElements']:,}")
    if items:
        print("\nFirst item, as it would be stored:")
        for key, value in to_row(items[0]).items():
            if value and key != "metadata":
                print(f"  {key:14}{str(value)[:90]}")
        print("\nIts metadata fields:\n  " + ", ".join(sorted(items[0].get("metadata") or {})))

def show_fields(db):
    print(f"{'items':>9}  field")
    for row in db.execute("SELECT j.key AS field, COUNT(*) AS n FROM items, "
                          "json_each(items.metadata) AS j GROUP BY j.key ORDER BY n DESC, j.key"):
        print(f"{row['n']:>9,}  {row['field']}")

def export(db, fmt, year, out):
    out = out or f"conicet_{year or 'all'}.{fmt}"
    where, args = ("WHERE year = ?", (year,)) if year else ("", ())
    rows = db.execute(f"SELECT * FROM items {where} ORDER BY date_issued, uuid", args)
    count = 0
    # utf-8-sig so Excel shows accents correctly
    with open(out, "w", encoding="utf-8-sig" if fmt == "csv" else "utf-8", newline="") as file:
        if fmt == "csv":
            writer = csv.writer(file)
            writer.writerow(COLUMNS)
        for row in rows:
            if fmt == "csv":
                writer.writerow([row[column] for column in COLUMNS])
            else:
                record = {column: row[column] for column in COLUMNS}
                record["metadata"] = json.loads(row["metadata"])
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    print(f"{count:,} items written to {out}")

def year_range(text):
    """'2024' -> [2024]; '2005-2021' -> [2005, ..., 2021]."""
    first, _, last = text.partition("-")
    try:
        first, last = int(first), int(last or first)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a year or a range like 2005-2021")
    if first > last:
        first, last = last, first
    return list(range(first, last + 1))

def download_years(client, db, years, full):
    """
    Download several years one after the other. A year an earlier run finished is
    skipped: download it on its own (--year 2010) to check it for new items.
    """
    incomplete = []
    for number, year in enumerate(years, 1):
        state = db.execute("SELECT finished_at FROM progress WHERE scope = ?",
                           (str(year),)).fetchone()
        if state and state["finished_at"] and not full:
            print(f"\n=== {year} ({number} of {len(years)}): already finished, skipped ===")
            continue
        print(f"\n=== {year} ({number} of {len(years)}) ===")
        if not download(client, db, year, full):
            incomplete.append(year)
    print(f"\nYears {years[0]}-{years[-1]} done."
          + (f" Incomplete: {', '.join(map(str, incomplete))}." if incomplete else ""))
    return not incomplete

def main():
    parser = argparse.ArgumentParser(
        description="Download the public metadata of RI CONICET Digital into SQLite.")
    parser.add_argument("--db", default="conicet.db", help="database file (default: %(default)s)")
    parser.add_argument("--base", default=BASE_URL, help="API address (default: %(default)s)")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="seconds between requests (default: %(default)s)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="test the API without saving anything")
    p = commands.add_parser("download", help="download, continue or update")
    p.add_argument("--year", type=year_range,
                   help="only items issued in this year, or in a range such as 2005-2021")
    p.add_argument("--full", action="store_true", help="re-read every page from the start")
    commands.add_parser("fields", help="list the metadata fields in the database")
    p = commands.add_parser("export", help="write CSV or JSON Lines")
    p.add_argument("--format", choices=["csv", "jsonl"], default="csv")
    p.add_argument("--year", type=int)
    p.add_argument("--out", help="output file")
    args = parser.parse_args()

    client = Client(args.base, args.delay)
    try:
        if args.command == "check":
            check(client)
            return 0
        db = open_db(args.db)
        if args.command == "download":
            if args.year and len(args.year) > 1:
                return 0 if download_years(client, db, args.year, args.full) else 1
            year = args.year[0] if args.year else None
            return 0 if download(client, db, year, args.full) else 1
        if args.command == "fields":
            show_fields(db)
        else:
            export(db, args.format, args.year, args.out)
        return 0
    except ApiError as exc:
        print(f"\nStopped: {exc}", file=sys.stderr)
        if args.command == "download":
            print("Everything fetched so far is saved. Run the same command to continue.",
                  file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Run the same command to continue.", file=sys.stderr)
        return 130

if __name__ == "__main__":
    sys.exit(main())