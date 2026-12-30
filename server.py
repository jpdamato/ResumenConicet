"""
Live dashboard of the CONICET database.

Serves the dashboard page and the data behind it, read from conicet.db while
dump_database.py keeps adding to it. Only the standard library is needed.

    python server.py                          # http://127.0.0.1:8000
    python server.py --port 8080 --db otra.db
    python server.py --host 0.0.0.0           # reachable from other machines on the network

Editing (and, with SITIO_PRIVADO=1, reading) needs a user from usuarios.db (see auth.py):
    python auth.py superadmin juan            # once: the first superadmin
With no users, anyone may edit only when the server listens on this machine alone
(127.0.0.1); reachable from elsewhere, it is read-only.
    /login, /logout      sign in (the first time, choosing one's own password) or out
    /usuarios            one's own password; users, for the superadmin
    /api/session         {user, rol, can_edit, mode}
    POST /api/login {usuario, clave[, nueva]}, /api/cuenta/clave {actual, nueva},
         /api/usuarios/<lista|crear|restablecer|activo|borrar> {usuario[, activo]}

Endpoints (the list ones take the page's filters: from, to, types, area):
    /                    the dashboard
    /api/cube            counts by year, area, discipline, type, scope and collaboration
    /api/authors         authors, most items first: q (name), multi=1 (more than one area),
                         offset, limit
    /api/author          one author: key
    /api/author/bicyt    key: the author's BICyT production (once loaded) against the repository
    /api/groups          research groups (affiliations): q, units=0 (also bare institutions
                         and CONICET regional offices), offset, limit
    /api/group           one group: key (as /api/groups gives it)

For authors and groups, area only decides who is listed; their numbers cover all
their areas (within the years and types chosen).
    /api/authors.csv     every author that matches, for spreadsheets
    /api/groups.csv      every group that matches
    /api/health          items loaded, last update, download progress

    /revistas            articles by the category of their journal, journals to check, indexes
    /api/catalog/summary            articles per journal category
    /api/catalog/articles           category (Alta, Media, Baja, Nula, Sin verificar, Vacía), q,
                                    use (con uso, sin uso, sin clasificar: see README_CLASIFICACION.md)
    /api/catalog/journals           category, q (title or ISSN)
    /api/catalog/journal            key
    /api/catalog/indexes
    /api/catalog/articles.csv, /api/catalog/journals.csv

Changes to catalogo.db are POSTed as JSON to /api/catalog/<action> and all go through
Store.catalog_write (the place to check who may make them):
    index           {id?, nombre, categoria, url, notas}    add or change an index
    index/delete    {id}
    journal         {key, indices: [ids], notas, sin_revision}  journal checked: in these indexes;
                                                            sin_revision: no peer review, so Nula
    journal/clear   {key}                                   back to "Sin verificar"
    article         {uuid, issn, notas}                     ISSN typed by hand ("" = no journal)
    article/clear   {uuid}
    lists/download  {fuente}                                download a public list (index_lists.py)
    lists/upload    {fuente? , indice?, archivo, contenido}  a list file you downloaded, in base64
    lists/remove    {indice}                                forget an index's list
    journal/web     {key, url}                              the journal's web page ("" removes it)
    web/download    {}                                      web pages of every journal, from OpenAlex
    term            {id?, termino, categoria, activo, notas}  add or change a term
    term/delete     {id}
    review          {uuid, estado, notas}                   Justificado or Inapropiado
    review/clear    {uuid}
    bicyt           {key, url}                              load an author's BICyT profile ("" forgets it)

    /api/catalog/lists              the public lists: sources, last import, journals matched
    /api/catalog/webs               how many journals have a web page, by source
    /api/catalog/article            uuid: title, abstract and keywords
    /api/catalog/terms              terms that do not belong in a scientific text, articles with each
    /api/catalog/flagged            articles with such terms: group, term (id), state (pendiente,
                                    Justificado, Inapropiado), q
    /api/catalog/flagged.csv

A journal nobody checked takes its category from the public lists that include it
(origin "listas"); once checked by hand, only that check counts (origin "manual").
"""
import base64
import argparse
import collections
import csv
import gc
import gzip
import io
import json
import os
import sqlite3
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

from dashboard import MAJOR_AREAS, aggregate, discipline, discipline_rank, parse_item, render_page
from catalog_page import CATALOG_PAGE
import index_lists
try:                       # optional: pip install orjson reads the metadata 3-5 times faster
    from orjson import loads as parse_json
except ImportError:
    parse_json = json.loads
from journals import (CATEGORIES, UNVERIFIED, WEB_SOURCES, Catalog, CatalogError, Journals, category,
                      item_journal, normalize_issn, title_key_words)
import bicyt
from auth import COOKIE, SESSION_HOURS, Auth, AuthError
from users_page import LOGIN_PAGE, USERS_PAGE
from texts import Texts, item_texts, term_query
from people import PeopleIndex, is_unit, item_people, search_tokens
from profiles import ResearchProfiles
import transfer
from universities import Universities

JOURNAL_CATEGORIES = (*CATEGORIES, UNVERIFIED)
EMPTY = "Vacía"                                  # article with no journal identified
ARTICLE_CATEGORIES = (*JOURNAL_CATEGORIES, EMPTY)
WRITE_JOURNALS_SECONDS = 300   # catalogo.db's journal list is rewritten at most this often

MAX_UPLOAD = 96 * 1024 * 1024   # a list file in base64 (Scopus' Excel is ~30 MB)
UNCLASSIFIED = "sin clasificar"
USES = ("con uso", "sin uso", UNCLASSIFIED)
MIN_REFRESH_SECONDS = 15   # requests closer together than this reuse the last read
SCOPES = ("Internacional", "Nacional", "Sin dato")
AREAS = (*MAJOR_AREAS.values(), "Multidisciplinaria", "Sin área")
REAL_AREAS = set(MAJOR_AREAS.values())


class BadRequest(Exception):
    pass


class Filters(collections.namedtuple("Filters", "year_from year_to types area")):
    """The page's filters, as the list endpoints receive them."""

    @classmethod
    def parse(cls, params):
        def year(name):
            value = params.get(name, [""])[0]
            if value and not value.isdigit():
                raise BadRequest(f"{name} must be a year")
            return int(value) if value else None
        types = params.get("types", [""])[0]
        return cls(year("from"), year("to"),
                   frozenset(t for t in types.split(",") if t) or None,
                   params.get("area", [""])[0] or None)

    def accepts(self, record):
        year, area, _, kind, _, _ = record
        return ((self.year_from is None or (year or 0) >= self.year_from)
                and (self.year_to is None or (year or 0) <= self.year_to)
                and (self.types is None or kind in self.types)
                and (self.area is None or area == self.area))


class Store:
    """
    Items classified in memory. A refresh reads only rows added since the last one:
    dump_database.py writes with INSERT OR REPLACE, which gives a new or replaced
    row a rowid at the end of the table, so new data is always at rowid >= the last seen.
    """

    def __init__(self, path, catalog, texts=None):
        self.path = path
        self.catalog = catalog
        self.texts = texts         # textos.db: abstracts and their full-text index
        self.lock = threading.RLock()
        self.items = {}            # uuid -> (year, area, others, type, scope, collab)
        self.people = PeopleIndex()
        self.journal_raw = {}      # article uuid -> item_journal(...)
        self.article_meta = {}     # article uuid -> (title, doi, url)
        self.written = (None, float("-inf"))   # (version, time) of the last journal list written
        self.write_lock = threading.Lock()
        self.rank = collections.Counter()
        self.last_rowid = 0
        self.version = 0           # goes up whenever items change; keys the caches
        self.checked = float("-inf")
        self.payload = None        # (json bytes, gzipped bytes) of the last cube
        self.updated = None
        self.progress = []
        self.cache = {}

    def connect(self):
        if not os.path.exists(self.path):
            raise FileNotFoundError(f"{self.path} does not exist yet")
        return sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, timeout=30)

    # -- loading

    def refresh(self, force=False):
        with self.lock:
            if not force and time.monotonic() - self.checked < MIN_REFRESH_SECONDS:
                return
            self.catalog.sync()      # lists loaded by index_lists.py from the terminal
            db = self.connect()
            # Python's garbage collector would walk the millions of objects being built over
            # and over (it doubled the start-up time); nothing here forms reference cycles.
            collecting = gc.isenabled()
            gc.disable()
            try:
                max_rowid = db.execute("SELECT COALESCE(MAX(rowid), 0) FROM items").fetchone()[0]
                if max_rowid < self.last_rowid:      # the database was replaced: start over
                    self.items, self.people, self.last_rowid = {}, PeopleIndex(), 0
                    self.journal_raw, self.article_meta = {}, {}
                    if self.texts:
                        self.texts.reset()
                texts = self.texts if self.texts and max_rowid >= self.texts.last_rowid else None
                if self.texts and not texts:
                    self.texts.reset()
                    texts = self.texts
                pending, removed = [], []
                # >= rather than >: a replaced last row can take back the same rowid.
                start, changed = self.last_rowid, 0
                for rowid, uuid, year, title, doi, link, metadata in db.execute(
                        "SELECT rowid, uuid, year, title, doi, url, metadata FROM items "
                        "WHERE rowid >= ? ORDER BY rowid", (start,)):
                    metadata = parse_json(metadata)
                    self.items[uuid] = (year, *parse_item(metadata))
                    self.people.set(uuid, item_people(metadata))
                    article = self.items[uuid][3] == "Artículo"
                    if article:
                        self.journal_raw[uuid] = item_journal(metadata) or ("", (), None, None)
                        self.article_meta[uuid] = (title, doi, link)
                    else:
                        self.journal_raw.pop(uuid, None)
                        self.article_meta.pop(uuid, None)
                    if texts and rowid >= texts.last_rowid:
                        if article:
                            pending.append((uuid, title, *item_texts(metadata)))
                        else:
                            removed.append(uuid)
                        if len(pending) + len(removed) >= 5000:
                            texts.write(pending, removed, rowid)
                            pending, removed = [], []
                    self.last_rowid = rowid
                    changed += rowid > start
                if texts and (pending or removed):
                    texts.write(pending, removed, self.last_rowid)
                self.progress = [
                    {"scope": scope, "done": (next_page or 0) * (page_size or 0),
                     "total": total or 0, "finished": finished is not None}
                    for scope, next_page, page_size, total, finished in db.execute(
                        "SELECT scope, next_page, page_size, total, finished_at FROM progress "
                        "ORDER BY scope")]
            finally:
                db.close()
                if collecting:
                    gc.enable()
            self.checked = time.monotonic()
            if self.payload is None or changed:
                self.version += 1
                self.cache.clear()
                self.updated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self.rank = discipline_rank(self.items.values())
                self.cube = aggregate(self.items.values(), self.rank)
            body = json.dumps({"rows": self.cube, "generated": self.updated,
                               "source": os.path.basename(self.path),
                               "progress": self.progress, "items": len(self.items)},
                              ensure_ascii=False, separators=(",", ":")).encode()
            self.payload = (body, gzip.compress(body, 6))

    def health(self):
        return {"items": len(self.items), "authors": len(self.people.author_items),
                "groups": len(self.people.group_items), "updated": self.updated,
                "progress": self.progress}

    # -- shared pieces

    def cached(self, key, compute):
        key = (self.version, *key)
        if key not in self.cache:
            if len(self.cache) > 64:
                self.cache.clear()
            self.cache[key] = compute()
        return self.cache[key]

    def accepted(self, filters):
        """The uuids of the items the filters let through."""
        return self.cached(("accepted", filters), lambda: frozenset(
            uuid for uuid, record in self.items.items() if filters.accepts(record)))

    def scopes_for_people(self, filters):
        """
        (members, counted): for authors and groups the area only decides who is listed
        (anyone with an item in it), while their numbers cover all their areas, so that
        what else an area's authors publish in can be seen.
        """
        counted = self.accepted(filters._replace(area=None))
        return (self.accepted(filters) if filters.area else counted), counted

    def by_scope(self, uuids, label):
        """Counts per label(record) split by scope, in the shape the page's bar charts use."""
        groups = {}
        for uuid in uuids:
            record = self.items[uuid]
            name = label(record)
            group = groups.setdefault(name, {"key": name, "total": 0, **dict.fromkeys(SCOPES, 0)})
            group["total"] += 1
            group[record[4]] += 1
        return sorted(groups.values(), key=lambda g: (-g["total"], str(g["key"])))

    def summary(self, uuids):
        records = [self.items[u] for u in uuids]
        years = [r[0] for r in records if r[0]]
        areas = collections.Counter(r[1] for r in records)
        scopes = collections.Counter(r[4] for r in records)
        collab = collections.Counter(r[5] for r in records)
        return {
            "items": len(records),
            "areas": [[a, n] for a, n in sorted(areas.items(), key=lambda kv: (-kv[1], kv[0]))],
            "real_areas": len(REAL_AREAS & set(areas)),
            "international": scopes["Internacional"],
            "national": scopes["Nacional"],
            "intl_collab": collab["Internacional"],
            "collab_known": len(records) - collab["Sin dato"],
            "types": collections.Counter(r[3] for r in records).most_common(),
            "first_year": min(years, default=None),
            "last_year": max(years, default=None),
        }

    def publications(self, uuids, limit=500, with_uuid=False):
        """Title, journal and link of these items, newest first, read from the database."""
        uuids = sorted(uuids, key=lambda u: (self.items[u][0] or 0, u), reverse=True)[:limit]
        db = self.connect()
        try:
            found = {}
            for start in range(0, len(uuids), 500):
                chunk = uuids[start:start + 500]
                found.update((row[0], row) for row in db.execute(
                    "SELECT uuid, title, journal, url, doi, date_issued FROM items "
                    f"WHERE uuid IN ({','.join('?' * len(chunk))})", chunk))
        finally:
            db.close()
        result = []
        with self.lock:
            by_article = self.categories()[1]
        for uuid in uuids:
            if uuid not in found:
                continue
            _, title, journal, url, doi, date = found[uuid]
            year, area, others, kind, scope, _ = self.items[uuid]
            result.append({**({"uuid": uuid} if with_uuid else {}), "title": title, "journal": journal, "url": url, "doi": doi,
                           "date": date, "year": year, "type": kind, "area": area,
                           "discipline": discipline(others, self.rank), "scope": scope,
                           "category": by_article.get(uuid)})
        return result

    def detail_charts(self, uuids):
        return {"by_area": self.by_scope(uuids, lambda r: r[1]),
                "by_discipline": self.by_scope(uuids, lambda r: discipline(r[2], self.rank))[:15],
                "by_year": self.by_scope(uuids, lambda r: r[0] or 0)}

    # -- authors

    def author_ranking(self, filters, query, multi):
        def compute():
            members, counted = self.scopes_for_people(filters)
            ranking = []
            for key in self.people.find_authors(query):
                every = self.people.author_items[key]
                if members is not counted and not every & members:
                    continue
                uuids = every & counted
                if not uuids:
                    continue
                if multi and len(REAL_AREAS & {self.items[u][1] for u in uuids}) < 2:
                    continue
                ranking.append((-len(uuids), key))
            ranking.sort()
            return [key for _, key in ranking]
        return self.cached(("authors", filters, query, multi), compute)

    def universities(self, key):
        """Where the author works, over all their items whatever the filters (universities.py)."""
        index = self.cached(("universities",), lambda: Universities(self.people))
        return index.of(key, lambda uuid: self.items[uuid][0])

    def author_row(self, key, counted, stars=False):
        uuids = self.people.author_items[key] & counted
        # The research unit used most, rather than a bare "CONICET" or regional office.
        names = [self.people.group_name(g)
                 for g, _ in self.people.affiliations(key, uuids).most_common()]
        main = next((n for n in names if is_unit(n)), names[0] if names else None)
        row = {"key": key, "name": self.people.display_name(key), "affiliation": main,
               "university": next((u["name"] for u in self.universities(key)), None),
               **self.summary(uuids)}
        if stars:
            row["stars"] = self.research().stars(key)
        return row

    def authors(self, filters, query, multi, offset, limit, stars=False):
        with self.lock:
            ranking = self.author_ranking(filters, query, multi)
            _, counted = self.scopes_for_people(filters)
            keys = ranking[offset:offset + limit]
            rows = [self.author_row(k, counted, stars) for k in keys]
            if stars:
                summaries = self.catalog.bicyt_summaries(keys)
                for row in rows:
                    profile = transfer.transfer_profile(summaries.get(row["key"]))
                    row["transfer"] = profile["stars"] if profile else None
            return {"total": len(ranking), "offset": offset, "rows": rows}

    def transfer(self, key):
        """Transfer stars, from the summary in the author's BICyT profile (transfer.py)."""
        summaries = self.catalog.bicyt_summaries([key])
        # Why there is no rating: no profile loaded, loaded before summaries were kept, or empty.
        missing = ("ficha" if key not in summaries else "actualizar" if summaries[key] is None
                   else None if summaries[key].strip() else "vacio")
        return {"profile": transfer.transfer_profile(summaries.get(key)), "missing": missing,
                "method": transfer.method()}

    def author(self, key, filters, stars=False):
        with self.lock:
            every = self.people.author_items.get(key)
            if not every:
                return None
            uuids = every & self.scopes_for_people(filters)[1]
            coauthors = self.people.coauthors(key, uuids).most_common(20)
            result = {
                "key": key, "name": self.people.display_name(key),
                "spellings": self.people.names(key, every), "all_items": len(every),
                **self.summary(uuids), **self.detail_charts(uuids),
                "universities": self.universities(key),
                "affiliations": [[g, self.people.group_name(g), n] for g, n in
                                 self.people.affiliations(key, uuids).most_common()],
                "coauthors": [[k, self.people.display_name(k), n] for k, n in coauthors],
            }
            if stars:
                research = self.research()
                result["research"] = {"profile": research.profile(key), "method": research.method()}
                result["transfer"] = self.transfer(key)
        result["publications"] = self.publications(uuids)
        return result

    def author_bicyt(self, key):
        """The author's BICyT production, each work found in the repository or not."""
        profile = self.catalog.bicyt(key)
        if not profile or key not in self.people.author_items:
            return {"key": key, "profile": None}
        with self.lock:
            # Every spelling of the surname: "D'Amato, J. P.", "Damato, Juan", "D Amato, Juan Pablo"...
            surname = key.split("|")[0].replace(" ", "")
            uuids = set()
            for other, items in self.people.author_items.items():
                if other.split("|")[0].replace(" ", "") == surname:
                    uuids |= items
        found = {p["uuid"]: p for p in self.publications(uuids, limit=10 ** 6, with_uuid=True)}
        own = self.people.author_items[key]
        items = [{**p, "own": p["uuid"] in own} for p in found.values()]
        works = [dict(w) for w in profile["works"]]
        # This author's own items first: with equal titles, they win.
        unmatched = bicyt.compare(works, sorted(items, key=lambda p: not p["own"]))
        by_type = collections.defaultdict(lambda: {"bicyt": 0, "repository": 0})
        for work in works:
            by_type[work["type"]]["bicyt"] += 1
            by_type[work["type"]]["repository"] += work["match"] is not None
        return {"key": key, "profile": {k: v for k, v in profile.items() if k != "works"},
                "works": works, "by_type": sorted(([k, v["bicyt"], v["repository"]] for k, v in by_type.items()),
                                                  key=lambda r: -r[1]),
                "only_repository": [p for p in unmatched if p["own"]]}

    def bicyt_write(self, data):
        key = data.get("key")
        if key not in self.people.author_items:
            raise CatalogError("Ese autor no existe.")
        if not (data.get("url") or "").strip():
            self.catalog.forget_bicyt(key)
            return {"ok": True, "transfer": self.transfer(key)}
        try:
            profile = bicyt.fetch_profile(data["url"])      # outside the lock: it takes seconds
        except bicyt.BicytError as exc:
            raise CatalogError(str(exc)) from None
        if not profile["works"]:
            raise CatalogError("La ficha no tiene producción cargada (o BICyT cambió su página).")
        self.catalog.save_bicyt(key, profile)
        return {"ok": True, "works": len(profile["works"]), "transfer": self.transfer(key)}

    # -- groups

    def group_ranking(self, filters, query, units):
        def compute():
            members, counted = self.scopes_for_people(filters)
            ranking = []
            for group in self.people.find_groups(query):
                if units and not is_unit(self.people.group_name(group)):
                    continue
                every = self.people.group_items[group]
                if members is not counted and not every & members:
                    continue
                n = len(every & counted)
                if n:
                    ranking.append((-n, group))
            ranking.sort()
            return [group for _, group in ranking]
        return self.cached(("groups", filters, query, units), compute)

    def group_row(self, group, counted):
        uuids = self.people.group_items[group] & counted
        return {"key": group, "name": self.people.group_name(group),
                "authors": len(self.people.group_authors(group, uuids)), **self.summary(uuids)}

    def groups(self, filters, query, units, offset, limit):
        with self.lock:
            ranking = self.group_ranking(filters, query, units)
            _, counted = self.scopes_for_people(filters)
            return {"total": len(ranking), "offset": offset,
                    "rows": [self.group_row(g, counted) for g in ranking[offset:offset + limit]]}

    def group(self, key, filters):
        with self.lock:
            every = self.people.group_items.get(key)
            if not every:
                return None
            uuids = every & self.scopes_for_people(filters)[1]
            members = self.people.group_authors(key, uuids)
            spellings = self.people.group_spellings[key]
            result = {
                "key": key, "name": self.people.group_name(key),
                "spellings": [s for s, _ in spellings.most_common()],
                "all_items": len(every), **self.summary(uuids),
                **self.detail_charts(uuids),
                "members": [[k, self.people.display_name(k), n] for k, n in members.most_common(200)],
                "member_count": len(members),
            }
        result["publications"] = self.publications(uuids, limit=200)
        return result

    # -- journals and their indexing

    def journal_records(self):
        """Article -> (title, ISSNs, publisher, country), with the ISSNs typed by hand
        (catalogo.db) first, then those of the metadata, then the one found from the DOI."""
        manual = self.catalog.manual_issns()
        from_doi = self.catalog.doi_issns()
        records = {}
        for uuid, (title, issns, publisher, country) in self.journal_raw.items():
            if uuid in manual:
                issns = (manual[uuid]["issn"],) if manual[uuid]["issn"] else ()
            elif not issns:
                doi = (self.article_meta[uuid][1] or "").lower()
                issns = (from_doi[doi],) if from_doi.get(doi) else ()
            records[uuid] = (title, issns, publisher, country)
        return records

    def journals(self):
        # Kept apart from self.cache, which is emptied when it grows: rebuilding takes seconds.
        state = (self.version, self.catalog.sources_version)
        if getattr(self, "_journals", (None,))[0] != state:
            self._journals = (state, Journals(self.journal_records()))
            try:
                self.catalog.apply_publisher_rules(self._journals[1])     # e.g. Elsevier -> Alta
            except sqlite3.Error as exc:
                sys.stderr.write(f"Could not apply the publisher rules: {exc}\n")
        journals = self._journals[1]
        version, when = self.written
        # Keep catalogo.db's copy for SQL in step: at once after a hand edit, and at most
        # every few minutes while a download is adding items.
        if state != version and (version is None or state[1] != version[1]
                                 or time.monotonic() - when > WRITE_JOURNALS_SECONDS):
            self.written = (state, time.monotonic())
            years = {u: self.items[u][0] for u in journals.journal_of}
            # In the background: rewriting ~235,000 rows takes seconds the page need not wait for.
            threading.Thread(target=self.write_journals, args=(journals, years), daemon=True).start()
        return journals

    def write_journals(self, journals, years):
        with self.write_lock:           # one rewrite at a time
            if self._journals[1] is not journals:
                return                  # superseded: a newer grouping has its own rewrite coming
            try:
                self.catalog.write_journals(journals, years)
            except sqlite3.Error as exc:
                self.written = (None, float("-inf"))      # try again on the next request
                sys.stderr.write(f"Could not update the journal tables of the catalogue: {exc}\n")

    def curation(self):
        """(journal key -> its verification, index id -> category, index id -> name)."""
        journals = self.journals()

        def compute():
            indexes = self.catalog.indexes()
            return (self.catalog.curation(journals.alias),
                    {i["id"]: i["categoria"] for i in indexes},
                    {i["id"]: i["nombre"] for i in indexes})
        return self.cached(("curation", self.catalog.version), compute)

    def journal_category(self, key):
        curation, levels, _ = self.curation()
        entry = curation.get(key)
        return (category(entry["indices"], entry["verified"], levels, entry["listed"], entry["no_review"])
                if entry else UNVERIFIED)

    # -- abstracts, and terms that do not belong in a scientific text

    def catalog_article(self, uuid):
        if uuid not in self.journal_raw or not self.texts:
            return None
        return self.texts.text(uuid) or {"title": self.article_meta[uuid][0], "abstract": None, "keywords": None}

    def term_hits(self):
        """(article uuid -> [term ids], term id -> term with its FTS query)."""
        def compute():
            terms, hits = {}, collections.defaultdict(list)
            for term in self.catalog.terms():
                try:
                    term["query"] = term_query(term["termino"])
                except ValueError:
                    continue
                terms[term["id"]] = term
                if term["activo"] and self.texts:
                    for uuid in self.texts.search(term["query"]):
                        if uuid in self.journal_raw:
                            hits[uuid].append(term["id"])
            return dict(hits), terms
        return self.cached(("terms", self.catalog.version, self.texts.version if self.texts else 0), compute)

    def catalog_terms(self, filters):
        with self.lock:
            hits, terms = self.term_hits()
            uuids = [u for u in self.articles(filters) if u in hits]
            per_term = collections.Counter(t for u in uuids for t in hits[u])
            per_group = collections.Counter(g for u in uuids for g in {terms[t]["categoria"] for t in hits[u]})
            reviews = self.catalog_reviews()
            states = collections.Counter(reviews[u]["state"] if u in reviews else "pendiente" for u in uuids)
            return {"articles": len(uuids), "by_group": sorted(per_group.items()), "by_state": dict(states),
                    "terms": [{k: v for k, v in t.items() if k != "query"} | {"articles": per_term[i]}
                              for i, t in terms.items()]}

    def catalog_reviews(self):
        return self.cached(("reviews", self.catalog.version), self.catalog.reviews)

    def catalog_flagged(self, filters, group, term_id, state, query, offset, limit):
        with self.lock:
            hits, terms = self.term_hits()
            reviews = self.catalog_reviews()
            uuids = [u for u in self.articles(filters) if u in hits
                     and (not group or any(terms[t]["categoria"] == group for t in hits[u]))
                     and (not term_id or term_id in hits[u])
                     and (not state or (reviews[u]["state"] if u in reviews else "pendiente") == state)]
            words = [" " + w for w in title_key_words(query.replace("-", ""))]
            if words:
                text = self.article_text()
                uuids = [u for u in uuids if all(w in text[u] for w in words)]
            uuids.sort(key=lambda u: (-(self.items[u][0] or 0), self.article_meta[u][0] or ""))
            rows = []
            for uuid in uuids[offset:offset + limit]:
                found = [terms[t] for t in hits[uuid]]
                rows.append({**self.article_row(uuid),
                             "terms": [[t["termino"], t["categoria"]] for t in found],
                             "snippets": self.texts.snippets(uuid, " OR ".join(t["query"] for t in found)),
                             "review": reviews.get(uuid)})
            return {"total": len(uuids), "offset": offset, "rows": rows}

    def webs(self):
        return self.cached(("webs", self.catalog.version), lambda: self.catalog.webs(self.journals().alias))

    def catalog_webs(self):
        with self.lock:
            webs, journals = self.webs(), self.journals()
            counts = collections.Counter(next(iter(urls)) for key, urls in webs.items() if key in journals.info)
            sources = self.catalog.web_sources()
            return {"journals": len(journals.info), "with_web": sum(counts.values()),
                    "sources": [{"fuente": k, "nombre": label, "journals": counts[k],
                                 "loaded": (sources.get(k) or (0, None))[1]} for k, label in WEB_SOURCES.items()]}

    def index_labels(self, key):
        """The indexes shown for a journal: checked by hand, and those of the public lists."""
        curation, _, names = self.curation()
        entry = curation.get(key) if key else None
        if not entry:
            return {"indexes": [], "listed": [], "origin": None}
        listed = sorted([names[i], detail] for i, detail in entry["listed"].items() if i in names)
        origin = "manual" if entry["verified"] else ("listas" if listed else None)
        return {"indexes": sorted(names[i] for i in entry["indices"] if i in names),
                "listed": listed, "origin": origin}

    def categories(self):
        """(journal key -> category, article uuid -> category, "Vacía" when it has no journal)."""
        def compute():
            journals = self.journals()
            by_journal = {key: self.journal_category(key) for key in journals.info}
            by_article = {u: by_journal[journals.journal_of[u]] if u in journals.journal_of
                          else EMPTY for u in self.journal_raw}
            return by_journal, by_article
        return self.cached(("categories", self.catalog.version), compute)

    def articles(self, filters):
        return self.accepted(filters._replace(types=frozenset({"Artículo"})))

    def research(self):
        """Research stars of every CONICET author (profiles.py). Kept apart from self.cache,
        which is emptied when it grows: building it takes seconds."""
        state = (self.version, self.catalog.version, self.catalog.sources_version)
        if getattr(self, "_research", (None,))[0] != state:
            _, by_article = self.categories()
            last = max((r[0] for r in self.items.values() if r[0]), default=0)
            self._research = (state, ResearchProfiles(
                self.items, self.people.by_item, by_article,
                lambda others: discipline(others, self.rank), last))
        return self._research[1]

    def catalog_summary(self, filters):
        with self.lock:
            uuids = self.articles(filters)
            by_journal, by_article = self.categories()
            groups = {c: {"key": c, "total": 0, **dict.fromkeys(SCOPES, 0)} for c in ARTICLE_CATEGORIES}
            for uuid in uuids:
                group = groups[by_article[uuid]]
                group["total"] += 1
                group[self.items[uuid][4]] += 1
            journals = self.journals()
            used = {journals.journal_of[u] for u in uuids if u in journals.journal_of}
            per_category = collections.Counter(by_journal[k] for k in used)
            return {"articles": len(uuids), "by_category": list(groups.values()),
                    "journals": len(used),
                    "journals_by_category": [[c, per_category[c]] for c in JOURNAL_CATEGORIES]}

    def article_text(self):
        """uuid -> " word word ...": title, journal, ISSN, DOI and authors, for searching."""
        def compute():
            journals = self.journals()
            journal_words = {key: info["tokens"] | {i.replace("-", "").lower() for i in info["issns"]}
                             for key, info in journals.info.items()}
            text = {}
            for uuid, (title, doi, _) in self.article_meta.items():
                words = set(title_key_words(f"{title or ''} {doi or ''}"))
                for _, name, _ in self.people.by_item.get(uuid, ()):
                    words |= search_tokens(name)
                key = journals.journal_of.get(uuid)
                if key:
                    words |= journal_words[key]
                text[uuid] = " " + " ".join(words)
            return text
        if getattr(self, "_article_text", (None,))[0] != (self.version, self.catalog.sources_version):
            self._article_text = ((self.version, self.catalog.sources_version), compute())
        return self._article_text[1]

    def uses(self):
        """uuid -> (con uso / sin uso, the model's probability), for the classified articles."""
        return self.cached(("uses", self.catalog.version), lambda: {
            uuid: (sys.intern(label), probability)
            for uuid, label, probability, _ in self.catalog.classified("uso")})

    def catalog_articles(self, filters, wanted, query, offset, limit, use=None):
        with self.lock:
            _, by_article = self.categories()
            uses = self.uses()
            uuids = [u for u in self.articles(filters) if not wanted or by_article[u] == wanted]
            if use:
                uuids = [u for u in uuids if uses.get(u, (UNCLASSIFIED,))[0] == use]
            # A word of the query must start a word of the article: " damato" in " ... damato ...".
            words = [" " + w for w in title_key_words(query.replace("-", ""))]
            if words:
                text = self.article_text()
                uuids = [u for u in uuids if all(w in text[u] for w in words)]
            uuids.sort(key=lambda u: (-(self.items[u][0] or 0), self.article_meta[u][0] or ""))
            return {"total": len(uuids), "offset": offset,
                    "classified": sum(u in self.article_meta for u in uses), "all_articles": len(self.article_meta),
                    "rows": [self.article_row(u) for u in uuids[offset:offset + limit]]}

    def article_row(self, uuid):
        journals = self.journals()
        _, by_article = self.categories()
        title, doi, link = self.article_meta[uuid]
        key = journals.journal_of.get(uuid)
        info = journals.info.get(key) if key else None
        authors = [name for _, name, _ in self.people.by_item.get(uuid, ())]
        manual = self.catalog_manual().get(uuid)
        year, area, _, _, scope, _ = self.items[uuid]
        return {
            "uuid": uuid, "year": year, "title": title, "url": link, "doi": doi,
            "issn_metadata": list(self.journal_raw[uuid][1]),
            "journal": {"key": key, "title": info["title"], "issns": info["issns"]} if info else None,
            "journal_as_written": self.journal_raw[uuid][0] or None,
            "category": by_article[uuid], "use": self.uses().get(uuid),
            **self.index_labels(key),
            "authors": authors[:3], "author_count": len(authors),
            "area": area, "scope": scope, "manual": manual,
        }

    def catalog_manual(self):
        return self.cached(("manual", self.catalog.version), self.catalog.manual_issns)

    def journal_counts(self, filters):
        def compute():
            journal_of = self.journals().journal_of
            return collections.Counter(journal_of[u] for u in self.articles(filters) if u in journal_of)
        return self.cached(("journal_counts", self.catalog.sources_version, filters), compute)

    def catalog_journals(self, filters, wanted, query, offset, limit):
        with self.lock:
            journals = self.journals()
            counts = self.journal_counts(filters)
            by_journal, _ = self.categories()
            keys = [k for k in (journals.find(query) if query else counts)
                    if counts.get(k) and (not wanted or by_journal[k] == wanted)]
            keys.sort(key=lambda k: (-counts[k], journals.info[k]["title"]))
            return {"total": len(keys), "offset": offset,
                    "rows": [self.journal_row(k, counts[k]) for k in keys[offset:offset + limit]]}

    def journal_row(self, key, articles):
        info = self.journals().info[key]
        curation, _, _ = self.curation()
        entry = curation.get(key, {})
        return {"key": key, "title": info["title"], "issns": info["issns"],
                "publisher": info["publishers"].most_common(1)[0][0] if info["publishers"] else None,
                "country": info["countries"].most_common(1)[0][0] if info["countries"] else None,
                "articles": articles, "all_articles": len(info["uuids"]),
                "category": self.categories()[0][key],
                **self.index_labels(key),
                "web": next(iter(self.webs().get(key, {}).values()), None),
                "webs": [[WEB_SOURCES.get(k, k), url] for k, url in self.webs().get(key, {}).items()],
                "verified": entry.get("verified"), "notes": entry.get("notes"),
                "no_review": entry.get("no_review", False)}

    def catalog_journal(self, key, filters):
        with self.lock:
            journals = self.journals()
            info = journals.info.get(key)
            if not info:
                return None
            uuids = info["uuids"] & self.articles(filters)
            curation, _, _ = self.curation()
            entry = curation.get(key, {})
            authors = collections.Counter(k for u in uuids for k, _, _ in self.people.by_item.get(u, ()))
            result = {
                **self.journal_row(key, len(uuids)),
                "spellings": [t for t, _ in info["titles"].most_common()],
                "index_ids": sorted(entry.get("indices", ())),
                "listed_ids": {i: d for i, d in entry.get("listed", {}).items()},
                **self.detail_charts(uuids),
                "authors": [[k, self.people.display_name(k), n] for k, n in authors.most_common(20)],
            }
        result["publications"] = self.publications(uuids, limit=100)
        return result

    def catalog_indexes(self):
        with self.lock:
            curation, _, _ = self.curation()
            used = collections.Counter(i for entry in curation.values() for i in entry["indices"])
            listed = collections.Counter(i for entry in curation.values() for i in entry["listed"])
            imports = self.catalog.imports()
            return [{**index, "journals": used[index["id"]], "listed": listed[index["id"]],
                     "list": imports.get(index["id"])} for index in self.catalog.indexes()]

    def catalog_lists(self):
        with self.lock:
            indexes = {i["nombre"].lower(): i for i in self.catalog_indexes()}
        return [{"fuente": key, **spec, "index": indexes.get(spec["indice"].lower())}
                for key, spec in index_lists.SOURCES.items()]

    def lists_write(self, action, data):
        """Load a public list. Downloading takes a while: the store stays usable meanwhile."""
        source = data.get("fuente") or None
        if source and source not in index_lists.SOURCES:
            raise CatalogError(f"No conozco la fuente «{source}».")
        index_name = None
        if data.get("indice"):
            names = {i["id"]: i["nombre"] for i in self.catalog.indexes()}
            try:
                index_name = names[int(data["indice"])]
            except (KeyError, TypeError, ValueError):
                raise CatalogError("Ese índice ya no existe.") from None
        if action == "web/download":
            with self.lock:
                issns = [a for a in self.journals().alias if normalize_issn(a) == a]
            try:
                found = index_lists.download_openalex_webs(issns)
            except CatalogError:
                raise
            except Exception as exc:
                raise CatalogError(f"No se pudo consultar OpenAlex: {exc}") from None
            with self.lock:
                return {"ok": True, "webs": self.catalog.replace_web("openalex", found)}
        if action == "lists/remove":
            if not index_name:
                raise CatalogError("Indicá el índice.")
            with self.lock:
                self.catalog.remove_list(self.catalog.index_id(index_name))
            return {"ok": True}
        if action == "lists/download":
            if not source or not index_lists.SOURCES[source]["descarga"]:
                raise CatalogError("Esa fuente no se puede descargar automáticamente; cargá el archivo.")
            try:
                content = index_lists.download(source)
            except CatalogError:
                raise
            except Exception as exc:        # network trouble, a changed page...
                raise CatalogError(f"No se pudo descargar {index_lists.SOURCES[source]['url']}: {exc}") from None
            filename = index_lists.SOURCES[source]["url"]
        else:
            filename = os.path.basename(str(data.get("archivo") or "lista"))
            try:
                content = base64.b64decode(data.get("contenido") or "", validate=True)
            except ValueError:
                raise CatalogError("El archivo no llegó bien; probá de nuevo.") from None
            if not content:
                raise CatalogError("El archivo está vacío.")
            source = source or index_lists.guess_source(filename, content) or "archivo"
        try:
            with self.lock:
                result = index_lists.load(self.catalog, source, content, filename, index_name)
        except CatalogError:
            raise
        except Exception as exc:            # a file that is not the list it claims to be
            raise CatalogError(f"No se pudo leer la lista: {exc}") from None
        if not result["issns"]:
            raise CatalogError("No encontré ningún ISSN en el archivo (la lista del índice quedó vacía).")
        return {"ok": True, **result}

    def catalog_write(self, action, data):
        """Every change to catalogo.db comes through here (one place to add authorisation)."""
        if action == "bicyt":
            return self.bicyt_write(data)
        if action.startswith(("lists/", "web/")):
            return self.lists_write(action, data)
        with self.lock:
            if action == "index":
                self.catalog.save_index(data)
            elif action == "index/delete":
                self.catalog.delete_index(data.get("id"))
            elif action == "term":
                self.catalog.save_term(data, term_query)
            elif action == "term/delete":
                self.catalog.delete_term(data.get("id"))
            elif action in ("review", "review/clear"):
                uuid = data.get("uuid")
                if uuid not in self.journal_raw:
                    raise CatalogError("Ese artículo no existe.")
                if action == "review":
                    self.catalog.set_review(uuid, data.get("estado"), data.get("notas"))
                else:
                    self.catalog.clear_review(uuid)
            elif action == "journal/web":
                journals = self.journals()
                key = data.get("key")
                if key not in journals.info:
                    raise CatalogError("Esa revista ya no existe; recargá la página.")
                self.catalog.set_web(key, journals.aliases(key), str(data.get("url") or ""))
            elif action in ("journal", "journal/clear"):
                journals = self.journals()
                key = data.get("key")
                if key not in journals.info:
                    raise CatalogError("Esa revista ya no existe; recargá la página.")
                if action == "journal":
                    ids = data.get("indices") or []
                    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
                        raise CatalogError("indices debe ser una lista de números.")
                    self.catalog.set_journal(key, journals.aliases(key), ids, data.get("notas"),
                                             bool(data.get("sin_revision")))
                else:
                    self.catalog.clear_journal(journals.aliases(key))
            elif action in ("article", "article/clear"):
                uuid = data.get("uuid")
                if uuid not in self.journal_raw:
                    raise CatalogError("Ese artículo no existe.")
                if action == "article":
                    self.catalog.set_article(uuid, (data.get("issn") or "").strip(), data.get("notas"))
                else:
                    self.catalog.clear_article(uuid)
            else:
                raise BadRequest(f"unknown action {action}")
            return {"ok": True}       # cached results are keyed by the catalog's versions

    def catalog_csv(self, kind, filters, wanted, query, use=None):
        out = io.StringIO()
        writer = csv.writer(out)
        with self.lock:
            if kind == "flagged":
                writer.writerow(["uuid", "anio", "titulo", "url", "doi", "revista", "terminos",
                                 "categorias", "revision", "notas_revision", "area", "autores"])
                group, term_id, state = wanted
                for row in self.catalog_flagged(filters, group, term_id, state, query, 0, 10 ** 9)["rows"]:
                    review = row["review"] or {}
                    writer.writerow([row["uuid"], row["year"], row["title"], row["url"], row["doi"],
                                     (row["journal"] or {}).get("title"), "; ".join(t for t, _ in row["terms"]),
                                     "; ".join(sorted({g for _, g in row["terms"]})),
                                     review.get("state", "pendiente"), review.get("notes"), row["area"],
                                     "; ".join(n for _, n, _ in self.people.by_item.get(row["uuid"], ()))])
            elif kind == "articles":
                writer.writerow(["uuid", "anio", "titulo", "url", "doi", "issn_revista", "revista",
                                 "categoria", "origen", "indices_verificados", "indices_listas",
                                 "area", "alcance", "autores", "uso", "uso_probabilidad"])
                result = self.catalog_articles(filters, wanted, query, 0, 10 ** 9, use)
                for row in result["rows"]:
                    journal = row["journal"] or {}
                    writer.writerow([row["uuid"], row["year"], row["title"], row["url"], row["doi"],
                                     ", ".join(journal.get("issns", [])), journal.get("title"),
                                     row["category"], row["origin"], "; ".join(row["indexes"]),
                                     self.listed_text(row), row["area"],
                                     row["scope"], "; ".join(n for _, n, _ in
                                                              self.people.by_item.get(row["uuid"], ())),
                                     *(row["use"] or (UNCLASSIFIED, ""))])
            else:
                writer.writerow(["clave", "revista", "issn", "editorial", "pais", "articulos",
                                 "categoria", "origen", "indices_verificados", "indices_listas",
                                 "verificada_en", "notas", "web", "sin_revision_por_pares"])
                for row in self.catalog_journals(filters, wanted, query, 0, 10 ** 9)["rows"]:
                    writer.writerow([row["key"], row["title"], ", ".join(row["issns"]), row["publisher"],
                                     row["country"], row["articles"], row["category"], row["origin"],
                                     "; ".join(row["indexes"]), self.listed_text(row),
                                     row["verified"], row["notes"], row["web"],
                                     "sí" if row["no_review"] else ""])
        return out.getvalue().encode("utf-8-sig")

    @staticmethod
    def listed_text(row):
        return "; ".join(f"{name} ({detail})" if detail else name for name, detail in row["listed"])

    # -- CSV exports

    def csv(self, kind, filters, query, multi, units):
        out = io.StringIO()
        writer = csv.writer(out)
        with self.lock:
            _, counted = self.scopes_for_people(filters)
            if kind == "authors":
                writer.writerow(["autor", "clave", "universidad", "afiliacion_principal", "items", *AREAS,
                                 "areas_distintas", "internacional", "nacional",
                                 "coautoria_internacional", "primer_anio", "ultimo_anio"])
                for key in self.author_ranking(filters, query, multi):
                    row = self.author_row(key, counted)
                    writer.writerow([row["name"], key, row["university"], row["affiliation"], *self.csv_counts(row)])
            else:
                writer.writerow(["grupo", "autores", "items", *AREAS, "areas_distintas",
                                 "internacional", "nacional", "coautoria_internacional",
                                 "primer_anio", "ultimo_anio"])
                for group in self.group_ranking(filters, query, units):
                    row = self.group_row(group, counted)
                    writer.writerow([row["name"], row["authors"], *self.csv_counts(row)])
        return out.getvalue().encode("utf-8-sig")     # BOM: Excel then shows accents right

    @staticmethod
    def csv_counts(row):
        areas = dict(row["areas"])
        return [row["items"], *(areas.get(a, 0) for a in AREAS), row["real_areas"],
                row["international"], row["national"], row["intl_collab"],
                row["first_year"], row["last_year"]]


def make_handler(store, page, catalog_page, auth=None):
    auth = auth or Auth(open_editing=True)
    login_page, users_page = LOGIN_PAGE.encode(), USERS_PAGE.encode()

    class Handler(BaseHTTPRequestHandler):
        server_version = "conicet-dashboard/1.0"

        def current_user(self):
            return auth.user(self.headers.get("Cookie"))

        def redirect(self, location, cookie=None):
            self.send_response(303)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()

        def cookie(self, value, max_age):
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").lower() == "https" else ""
            return f"{COOKIE}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}{secure}"

        def address(self):
            forwarded = self.headers.get("X-Forwarded-For", "")
            return forwarded.split(",")[0].strip() or self.client_address[0]

        def read_json(self, limit=1_000_000):
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                raise BadRequest("send JSON")
            length = int(self.headers.get("Content-Length") or 0)
            if length > limit:
                raise BadRequest("too large")
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                raise BadRequest("invalid JSON") from None
            if not isinstance(data, dict):
                raise BadRequest("send a JSON object")
            return data

        def account(self, path):
            """Signing in, one's own password and (superadmin) the users."""
            data = self.read_json()
            if path == "/api/login":
                token = auth.login(data.get("usuario"), data.get("clave"), data.get("nueva"), self.address())
                name = auth.sessions[token][0]
                sys.stderr.write(f"{self.log_date_time_string()}  login {name}\n")
                return self.send_json({"usuario": name}, cookie=self.cookie(token, SESSION_HOURS * 3600))
            user = self.current_user()
            if not user:
                raise AuthError("Ingresá con tu usuario.", 401)
            if path == "/api/cuenta/clave":
                token = auth.change_password(user, data.get("actual"), data.get("nueva"))
                sys.stderr.write(f"{self.log_date_time_string()}  {user['usuario']}: cambió su contraseña\n")
                return self.send_json({"ok": True}, cookie=self.cookie(token, SESSION_HOURS * 3600))
            action = path[len("/api/usuarios/"):]
            result = auth.admin(user, action, data)
            if action != "lista":
                sys.stderr.write(f"{self.log_date_time_string()}  {user['usuario']}: usuarios/{action} "
                                 f"{result.get('usuario', '')}\n")
            self.send_json(result)

        def do_GET(self):
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            text = lambda name: params.get(name, [""])[0].strip()
            if url.path == "/login":
                return self.send(login_page, "text/html; charset=utf-8")
            if url.path == "/logout":
                auth.end(auth.token(self.headers.get("Cookie")))
                return self.redirect("/", self.cookie("", 0))
            if url.path == "/api/health":          # also for the host's health check
                return self.send_json(store.health())
            user = self.current_user()
            if url.path == "/api/session":
                return self.send_json({"user": user and user["usuario"], "rol": user and user["rol"],
                                       "can_edit": auth.can_edit(user), "mode": auth.mode,
                                       "login": auth.has_users, "private": auth.private})
            if auth.private and not user:
                if url.path.startswith("/api/"):
                    return self.send_json({"error": "Ingresá con tu usuario."}, status=401)
                return self.redirect("/login?next=" + quote(self.path, safe=""))
            try:
                if url.path == "/":
                    return self.send(page, "text/html; charset=utf-8")
                if url.path == "/revistas":
                    return self.send(catalog_page, "text/html; charset=utf-8")
                if url.path == "/usuarios":
                    if not user:
                        return self.redirect("/login?next=%2Fusuarios")
                    return self.send(users_page, "text/html; charset=utf-8")
                if url.path == "/api/health":
                    return self.send_json(store.health())
                store.refresh()
                if url.path == "/api/cube":
                    body, zipped = store.payload
                    return self.send(body, "application/json", zipped=zipped)
                filters = Filters.parse(params)
                offset = self.number(params, "offset", 0, 10 ** 9)
                limit = self.number(params, "limit", 50, 500)
                # Stars are only for signed-in users while they are being calibrated.
                stars = auth.can_edit(user)
                if url.path == "/api/authors":
                    self.send_json(store.authors(filters, text("q"), text("multi") == "1",
                                                 offset, limit, stars))
                elif url.path == "/api/author/bicyt":
                    self.send_json(store.author_bicyt(text("key")))
                elif url.path == "/api/author":
                    self.send_json(store.author(text("key"), filters, stars), missing="author")
                elif url.path == "/api/groups":
                    self.send_json(store.groups(filters, text("q"), text("units") != "0",
                                                offset, limit))
                elif url.path == "/api/group":
                    self.send_json(store.group(text("key"), filters), missing="group")
                elif url.path in ("/api/authors.csv", "/api/groups.csv"):
                    kind = url.path[5:-4]
                    body = store.csv(kind, filters, text("q"), text("multi") == "1",
                                     text("units") != "0")
                    self.send(body, "text/csv; charset=utf-8",
                              filename=f"conicet_{'autores' if kind == 'authors' else 'grupos'}.csv")
                elif url.path == "/api/catalog/summary":
                    self.send_json(store.catalog_summary(filters))
                elif url.path == "/api/catalog/articles":
                    self.send_json(store.catalog_articles(filters, self.category(params, True),
                                                          text("q"), offset, limit, self.use(params)))
                elif url.path == "/api/catalog/journals":
                    self.send_json(store.catalog_journals(filters, self.category(params, False),
                                                          text("q"), offset, limit))
                elif url.path == "/api/catalog/journal":
                    self.send_json(store.catalog_journal(text("key"), filters), missing="journal")
                elif url.path == "/api/catalog/indexes":
                    self.send_json(store.catalog_indexes())
                elif url.path == "/api/catalog/lists":
                    self.send_json(store.catalog_lists())
                elif url.path == "/api/catalog/webs":
                    self.send_json(store.catalog_webs())
                elif url.path == "/api/catalog/article":
                    self.send_json(store.catalog_article(text("uuid")), missing="article")
                elif url.path == "/api/catalog/terms":
                    self.send_json(store.catalog_terms(filters))
                elif url.path in ("/api/catalog/flagged", "/api/catalog/flagged.csv"):
                    state = text("state")
                    if state and state not in ("pendiente", "Justificado", "Inapropiado"):
                        raise BadRequest("state must be pendiente, Justificado or Inapropiado")
                    term_id = self.number(params, "term", 0, 10 ** 9) or None
                    if url.path.endswith(".csv"):
                        body = store.catalog_csv("flagged", filters, (text("group"), term_id, state), text("q"))
                        self.send(body, "text/csv; charset=utf-8", filename="conicet_terminos.csv")
                    else:
                        self.send_json(store.catalog_flagged(filters, text("group"), term_id, state,
                                                             text("q"), offset, limit))
                elif url.path in ("/api/catalog/articles.csv", "/api/catalog/journals.csv"):
                    kind = url.path.split("/")[-1][:-4]
                    body = store.catalog_csv(kind, filters,
                                             self.category(params, kind == "articles"), text("q"),
                                             self.use(params))
                    self.send(body, "text/csv; charset=utf-8",
                              filename=f"conicet_{'articulos' if kind == 'articles' else 'revistas'}.csv")
                else:
                    self.send(b"Not found", "text/plain", status=404)
            except BadRequest as exc:
                self.send_json({"error": str(exc)}, status=400)
            except (sqlite3.Error, FileNotFoundError) as exc:
                self.send_json({"error": str(exc)}, status=503)

        def do_POST(self):
            """Changes to catalogo.db. JSON only: a page on another site cannot send that
            to this server without the browser asking first, and this server never says yes."""
            url = urlsplit(self.path)
            try:
                if url.path in ("/api/login", "/api/cuenta/clave") or url.path.startswith("/api/usuarios/"):
                    return self.account(url.path)
                if not url.path.startswith("/api/catalog/"):
                    return self.send(b"Not found", "text/plain", status=404)
                user = self.current_user()
                if not auth.can_edit(user):
                    message = ("Ingresá con tu usuario para editar («Ingresar», arriba a la derecha)."
                               if auth.has_users else "Este sitio es de solo lectura.")
                    return self.send_json({"error": message}, status=401 if auth.has_users else 403)
                upload = url.path == "/api/catalog/lists/upload"
                data = self.read_json(MAX_UPLOAD if upload else 1_000_000)
                store.refresh()
                action = url.path[len("/api/catalog/"):]
                result = store.catalog_write(action, data)
                if user:
                    sys.stderr.write(f"{self.log_date_time_string()}  {user['usuario']}: {action} "
                                     f"{data.get('key') or data.get('uuid') or data.get('id') or ''}\n")
                self.send_json(result)
            except AuthError as exc:
                self.send_json({"error": str(exc)}, status=exc.status)
            except (BadRequest, CatalogError) as exc:
                self.send_json({"error": str(exc)}, status=400)
            except (sqlite3.Error, FileNotFoundError) as exc:
                self.send_json({"error": str(exc)}, status=503)

        @staticmethod
        def category(params, articles):
            value = params.get("category", [""])[0]
            allowed = ARTICLE_CATEGORIES if articles else JOURNAL_CATEGORIES
            if value and value not in allowed:
                raise BadRequest(f"category must be one of: {', '.join(allowed)}")
            return value or None

        @staticmethod
        def use(params):
            value = params.get("use", [""])[0]
            if value and value not in USES:
                raise BadRequest(f"use must be one of: {', '.join(USES)}")
            return value or None

        @staticmethod
        def number(params, name, default, maximum):
            value = params.get(name, [""])[0]
            if not value:
                return default
            if not value.isdigit():
                raise BadRequest(f"{name} must be a number")
            return min(int(value), maximum)

        def send_json(self, data, status=200, missing=None, cookie=None):
            if data is None:
                data, status = {"error": f"{missing} not found"}, 404
            body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
            self.send(body, "application/json", status=status, cookie=cookie)

        def send(self, body, content_type, status=200, zipped=None, filename=None, cookie=None):
            if "gzip" in self.headers.get("Accept-Encoding", "") and len(body) > 2048:
                body, encoded = zipped or gzip.compress(body, 6), True
            else:
                encoded = False
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if encoded:
                self.send_header("Content-Encoding", "gzip")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            if not self.path.startswith("/api/"):     # keep the log to page visits
                sys.stderr.write(f"{self.log_date_time_string()}  {fmt % args}\n")

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Live dashboard of the CONICET database.")
    parser.add_argument("--db", default="conicet.db")
    parser.add_argument("--catalog", default="catalogo.db",
                        help="your indexes and journal checks (default: %(default)s)")
    parser.add_argument("--texts", default="textos.db",
                        help="abstracts and their full-text index, rebuilt from --db (default: %(default)s)")
    parser.add_argument("--users", default="usuarios.db",
                        help="who may sign in, with their password hashes (default: %(default)s)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="0.0.0.0 to accept connections from other machines")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    print(f"Reading {args.db}…", flush=True)
    started = time.monotonic()
    try:
        store = Store(args.db, Catalog(args.catalog), Texts(args.texts))
        store.refresh(force=True)
        with store.lock:
            journals = len(store.journals().info)
            store.article_text()
            store.research()
        gc.freeze()       # what is loaded stays: keep it out of every later collection
    except (sqlite3.Error, FileNotFoundError) as exc:
        print(f"Cannot read {args.db}: {exc}", file=sys.stderr)
        return 1
    print(f"{len(store.items):,} items, {len(store.people.author_items):,} authors, "
          f"{len(store.people.group_items):,} groups and {journals:,} journals loaded in "
          f"{time.monotonic() - started:.1f}s.", flush=True)

    page = render_page().encode()
    local = args.host in ("127.0.0.1", "localhost", "::1")
    auth = Auth.from_environment(args.users, local)
    names = [u["usuario"] for u in auth.users.list() if u["activo"]]
    print(f"Editing: {auth.mode}" + (f" ({len(names)} users)" if names else "")
          + ("; the whole site needs a user" if auth.private else ""), flush=True)
    server = ThreadingHTTPServer((args.host, args.port),
                                 make_handler(store, page, CATALOG_PAGE.encode(), auth))
    shown = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    print(f"Dashboard at http://{shown}:{args.port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
