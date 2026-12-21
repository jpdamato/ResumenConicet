"""
Public journal lists, to tell automatically which journals are in which index.

Some lists download on their own (DOAJ, NLM/MEDLINE, SciELO). Others refuse automated
downloads or need an account (Scimago, ERIH PLUS, Scopus, Web of Science): download
them in the browser and load the file, here or on the /revistas page. Latindex,
Redalyc and the Núcleo Básico publish no list; check those by hand.

    python index_lists.py descargar                    # DOAJ, MEDLINE and SciELO
    python index_lists.py importar scimagojr.csv --indice "Scimago Journal Rank (SJR)"
    python index_lists.py importar scopus.xlsx --indice Scopus
    python index_lists.py web                          # journals' web pages, from OpenAlex

DOAJ and SciELO also give each journal's web page; OpenAlex fills in the rest
(about 330 requests for the whole base; set OPENALEX_API_KEY to use your own key).

What a list says is kept apart from what you checked by hand: a journal you verified
uses only your check; the others take their indexes from the lists. A journal in no
list stays "Sin verificar", as the lists do not cover every index.
"""
import csv
import io
import re
import time

from journals import Catalog, CatalogError, normalize_issn

USER_AGENT = "conicet-metadata-downloader/1.0 (python-requests)"
ISSN_TEXT = re.compile(r"\b\d{4}-?\d{3}[\dXx]\b")

# key -> how to get the list. "indice" is the name of the index it fills in (indices table).
SOURCES = {
    "doaj": {
        "indice": "DOAJ", "nombre": "DOAJ: lista completa de revistas (CSV)",
        "url": "https://doaj.org/csv", "descarga": True,
    },
    "medline": {
        "indice": "MEDLINE / PubMed",
        "nombre": "NLM Catalog: revistas indexadas actualmente en MEDLINE (currentlyindexed)",
        "url": "https://www.ncbi.nlm.nih.gov/nlmcatalog/?term=currentlyindexed%5BAll%5D", "descarga": True,
    },
    "scielo": {
        "indice": "SciELO", "nombre": "SciELO: listado alfabético de revistas de todas las colecciones",
        "url": "https://www.scielo.org/es/revistas/listar-por-orden-alfabetico/", "descarga": True,
    },
    "wikidata_wos": {
        "indice": "Web of Science (SCIE / SSCI / A&HCI)",
        "nombre": "Wikidata: revistas en SCIE, SSCI, AHCI o ESCI (parcial; la lista oficial de Clarivate pide usuario)",
        "url": "https://www.wikidata.org/wiki/Property:P8875", "descarga": True,
    },
    "wikidata_scopus": {
        "indice": "Scopus",
        "nombre": "Wikidata: revistas indexadas en Scopus (parcial; la lista oficial pide usuario)",
        "url": "https://www.wikidata.org/wiki/Property:P8875", "descarga": True,
    },
    "wikidata_latindex": {
        "indice": "Latindex Directorio",
        "nombre": "Wikidata: revistas con ficha en Latindex (muy parcial; Latindex no publica su listado)",
        "url": "https://www.wikidata.org/wiki/Property:P3127", "descarga": True,
    },
    "scimago": {
        "indice": "Scimago Journal Rank (SJR)",
        "nombre": "Scimago: en scimagojr.com, «Journal Rankings» → «Download data» (CSV). Guarda el cuartil.",
        "url": "https://www.scimagojr.com/journalrank.php", "descarga": False,
    },
    "erihplus": {
        "indice": "ERIH PLUS", "nombre": "ERIH PLUS: «Download current list» → Approved Journals (CSV)",
        "url": "https://kanalregister.hkdir.no/publiseringskanaler/erihplus/periodical/listApproved",
        "descarga": False,
    },
    "scopus": {
        "indice": "Scopus", "nombre": "Scopus: «Sources» → «Download Scopus Source List» (Excel; requiere usuario)",
        "url": "https://www.scopus.com/sources", "descarga": False,
    },
    "wos": {
        "indice": "Web of Science (SCIE / SSCI / A&HCI)",
        "nombre": "Web of Science: Master Journal List → descarga de colecciones (requiere usuario)",
        "url": "https://mjl.clarivate.com/collection-list-downloads", "descarga": False,
    },
}


# ------------------------------------------------------------------ parsers
# Each returns {ISSN: detail or None}.

def parse_doaj(data):
    found = {}
    for row in csv.DictReader(io.StringIO(data.decode("utf-8-sig"))):
        for field in ("Journal ISSN (print version)", "Journal EISSN (online version)"):
            issn = normalize_issn(row.get(field))
            if issn:
                found[issn] = None
    return found


def parse_medline(data):
    """JSON from download_medline(): NLM Catalog summaries of currently indexed journals."""
    import json
    found = {}
    for record in json.loads(data):
        for entry in record.get("issnlist", []):
            issn = normalize_issn(entry.get("issn"))
            if issn:
                found[issn] = None
    return found


def parse_scielo(data):
    """The journal list page links each journal as ...script=sci_serial&pid=<ISSN>."""
    text = data.decode("utf-8", "replace")
    found = {}
    for pid, country in re.findall(r"sci_serial&(?:amp;)?pid=([0-9]{4}-[0-9]{3}[0-9Xx])[^>]*>[^<]*</a>"
                                   r"(?:<span[^>]*>([^<]*)</span>)?", text):
        found[normalize_issn(pid)] = (country or "").strip() or None
    return found


def parse_scimago(data):
    """Scimago's CSV: ';' separated, ISSNs as '15424863, 00079235', best quartile."""
    text = data.decode("utf-8-sig", "replace")
    found = {}
    for row in csv.DictReader(io.StringIO(text), delimiter=";"):
        quartile = (row.get("SJR Best Quartile") or "").strip()
        detail = f"Mejor cuartil {quartile}" if quartile and quartile != "-" else None
        for raw in re.split(r"[,\s]+", row.get("Issn") or ""):
            issn = normalize_issn(raw)
            if issn:
                found[issn] = detail
    if not found:
        raise CatalogError("No parece el CSV de Scimago: no tiene la columna «Issn».")
    return found


def parse_any(data, filename):
    """Any CSV, TSV or Excel list: the ISSNs in every column whose name says ISSN."""
    if filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        rows = [list(row) for sheet in book.worksheets for row in sheet.iter_rows(values_only=True)]
    else:
        text = data.decode("utf-8-sig", "replace")
        try:
            dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(io.StringIO(text), dialect))
    found = {}
    columns = None
    for row in rows:
        cells = ["" if c is None else str(c) for c in row]
        if columns is None:
            named = [i for i, c in enumerate(cells) if "issn" in c.lower()]
            if named:
                columns = named           # the header row
            continue
        for i in columns:
            if i < len(cells):
                value = cells[i].strip()
                if value.isdigit() and len(value) < 8:    # Excel drops leading zeros
                    value = value.zfill(8)
                for raw in ISSN_TEXT.findall(value):
                    issn = normalize_issn(raw)
                    if issn:
                        found[issn] = None
    if columns is None:
        raise CatalogError("No encontré ninguna columna con «ISSN» en el encabezado.")
    if not found:
        raise CatalogError("Las columnas ISSN del archivo están vacías.")
    return found


def web_doaj(data):
    """{ISSN: the journal's home page}, from the same DOAJ CSV."""
    found = {}
    for row in csv.DictReader(io.StringIO(data.decode("utf-8-sig"))):
        url = (row.get("Journal URL") or "").strip()
        for field in ("Journal ISSN (print version)", "Journal EISSN (online version)"):
            issn = normalize_issn(row.get(field))
            if issn and url:
                found[issn] = url
    return found


def web_scielo(data):
    """{ISSN: the journal's page in its SciELO collection}."""
    import html
    found = {}
    for url, pid in re.findall(r'href="(https?://[^"]*sci_serial&(?:amp;)?pid=([0-9]{4}-[0-9]{3}[0-9Xx])[^"]*)"',
                               data.decode("utf-8", "replace")):
        found[normalize_issn(pid)] = html.unescape(url)
    return found


WEB_PARSERS = {"doaj": web_doaj, "scielo": web_scielo}


def download_openalex_webs(issns, api_key=None, progress=None):
    """{ISSN: home page} from OpenAlex sources, asked 100 ISSNs at a time."""
    import os
    import requests
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    api_key = api_key or os.environ.get("OPENALEX_API_KEY")
    wanted, found = sorted(set(issns)), {}
    for start in range(0, len(wanted), 100):
        batch = wanted[start:start + 100]
        params = {"filter": "issn:" + "|".join(batch), "select": "issn,homepage_url", "per-page": 200}
        if api_key:
            params["api_key"] = api_key
        for attempt in range(3):
            response = session.get("https://api.openalex.org/sources", params=params, timeout=60)
            if response.status_code != 429:
                break
            time.sleep(5 * (attempt + 1))
        if response.status_code == 429:
            raise CatalogError("OpenAlex no responde más por hoy (límite diario de consultas gratuitas). "
                               "Probá mañana o con una clave propia (OPENALEX_API_KEY).")
        response.raise_for_status()
        for source in response.json().get("results", []):
            url = source.get("homepage_url")
            for issn in source.get("issn") or []:
                issn = normalize_issn(issn)
                if url and issn in batch:
                    found[issn] = url
        if progress:
            progress(min(start + 100, len(wanted)), len(wanted))
        time.sleep(0.2)
    return found


def journal_issns(catalog):
    """Every ISSN of the base's journals (revistas_alias, written by the server)."""
    with catalog.transaction() as db:
        issns = [row[0] for row in db.execute("SELECT alias FROM revistas_alias")]
    issns = [i for i in issns if normalize_issn(i) == i]
    if not issns:
        raise CatalogError("Todavía no hay lista de revistas: levantá el servidor una vez (python server.py).")
    return issns


# Wikidata items of the indexes ("indexed in bibliographic review", P8875) -> detail kept.
WIKIDATA_INDEXES = {
    "wikidata_wos": {"Q104047209": "SCIE", "Q1090953": "SSCI", "Q713927": "AHCI",
                     "Q22908122": "ESCI", "Q1201886": "Web of Science"},
    "wikidata_scopus": {"Q371467": None},
    "wikidata_latindex": {"Q6496562": None},
}
# Sources that also count a journal with one of these identifiers (Latindex ID, Latindex 2022 ID).
WIKIDATA_IDS = {"wikidata_latindex": ["P3127", "P12376"]}


def download_wikidata(source, session):
    import json
    values = " ".join(f"wd:{q}" for q in WIKIDATA_INDEXES[source])
    ids = "".join(f" UNION {{ ?journal wdt:{p} ?id . BIND(wd:{next(iter(WIKIDATA_INDEXES[source]))} AS ?idx) }}"
                  for p in WIKIDATA_IDS.get(source, []))
    query = ("SELECT DISTINCT ?issn ?idx WHERE { { VALUES ?idx { " + values + " } ?journal wdt:P8875 ?idx . }"
             + ids + " ?journal wdt:P236 ?issn . }")
    response = session.get("https://query.wikidata.org/sparql", params={"query": query}, timeout=(15, 300),
                           headers={"Accept": "application/sparql-results+json"})
    response.raise_for_status()
    rows = [(b["issn"]["value"], b["idx"]["value"].rsplit("/", 1)[-1])
            for b in response.json()["results"]["bindings"]]
    return json.dumps({"source": source, "rows": rows}).encode()


def parse_wikidata(data):
    import json
    loaded = json.loads(data)
    labels = WIKIDATA_INDEXES[loaded["source"]]
    found = {}
    for raw, item in loaded["rows"]:
        issn = normalize_issn(raw)
        if issn:
            found.setdefault(issn, set()).add(labels.get(item))
    order = list(labels.values())
    return {issn: ", ".join(sorted((d for d in details if d), key=order.index)) or None
            for issn, details in found.items()}


PARSERS = {"doaj": parse_doaj, "medline": parse_medline, "scielo": parse_scielo,
           "scimago": parse_scimago, "wikidata_wos": parse_wikidata, "wikidata_scopus": parse_wikidata,
           "wikidata_latindex": parse_wikidata}


def parse(source, data, filename=""):
    if source in PARSERS:
        return PARSERS[source](data)
    return parse_any(data, filename)


def guess_source(filename, data):
    """Which source a loaded file is, from its name or first line."""
    head = data[:3000].decode("utf-8-sig", "replace").lower()
    name = filename.lower()
    if "scimago" in name or ("sjr best quartile" in head and "issn" in head):
        return "scimago"
    if "journal eissn (online version)" in head:
        return "doaj"
    return None


# ------------------------------------------------------------------ loading

def download_medline(session):
    """
    The journals MEDLINE indexes today, from NCBI E-utilities. (The J_Medline.txt file
    lists every journal PubMed cites, many of them not indexed in MEDLINE.)
    """
    import json
    eutils = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    search = session.get(eutils + "esearch.fcgi", timeout=60, params={
        "db": "nlmcatalog", "term": "currentlyindexed[All]", "retmax": 0,
        "usehistory": "y", "retmode": "json"}).json()["esearchresult"]
    total, records = int(search["count"]), []
    for start in range(0, total, 500):
        time.sleep(0.5)                         # NCBI asks for at most 3 requests a second
        result = session.get(eutils + "esummary.fcgi", timeout=120, params={
            "db": "nlmcatalog", "query_key": search["querykey"], "WebEnv": search["webenv"],
            "retstart": start, "retmax": 500, "retmode": "json"}).json()["result"]
        records += [result[uid] for uid in result["uids"]]
    if len(records) < total:
        raise CatalogError(f"NLM devolvió {len(records)} de {total} revistas; probá de nuevo.")
    return json.dumps(records).encode()


def download(source):
    import requests
    spec = SOURCES[source]
    if source == "medline" or source in WIKIDATA_INDEXES:
        session = requests.Session()
        session.headers["User-Agent"] = USER_AGENT
        return download_medline(session) if source == "medline" else download_wikidata(source, session)
    response = requests.get(spec["url"], headers={"User-Agent": USER_AGENT}, timeout=(15, 300))
    if response.status_code in (401, 403):
        raise CatalogError(f"{spec['url']} no permite la descarga automática (HTTP "
                           f"{response.status_code}); bajá el archivo en el navegador y cargalo.")
    response.raise_for_status()
    return response.content


def load(catalog, source, data, filename, index_name=None):
    """Read a list and replace what catalogo.db held for its index. Returns a summary."""
    spec = SOURCES.get(source, {})
    index_name = index_name or spec.get("indice")
    if not index_name:
        raise CatalogError("Indicá a qué índice corresponde la lista.")
    index_id = catalog.index_id(index_name)
    entries = parse(source, data, filename)
    catalog.replace_list(index_id, entries, spec.get("nombre") or filename, filename)
    result = {"indice": index_name, "issns": len(entries)}
    if source in WEB_PARSERS:
        result["webs"] = catalog.replace_web(source, WEB_PARSERS[source](data))
    return result


def main():
    import argparse
    import os
    import sys
    parser = argparse.ArgumentParser(description="Load public journal lists into catalogo.db.")
    parser.add_argument("--catalog", default="catalogo.db")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("descargar", help="download the lists that allow it")
    p.add_argument("fuentes", nargs="*", default=[k for k, s in SOURCES.items() if s["descarga"]],
                   help="default: " + ", ".join(k for k, s in SOURCES.items() if s["descarga"]))
    p = commands.add_parser("importar", help="load a list you downloaded")
    p.add_argument("archivo")
    p.add_argument("--indice", help="index it fills in, by name (default: guessed for Scimago)")
    commands.add_parser("fuentes", help="list the sources and how to get each")
    commands.add_parser("web", help="journals' web pages from OpenAlex")
    args = parser.parse_args()
    catalog = Catalog(args.catalog)
    try:
        if args.command == "fuentes":
            for key, spec in SOURCES.items():
                print(f"{key:9} {'auto  ' if spec['descarga'] else 'manual'} {spec['indice']}\n"
                      f"          {spec['nombre']}\n          {spec['url']}")
        elif args.command == "web":
            issns = journal_issns(catalog)
            print(f"Asking OpenAlex about {len(issns):,} ISSNs…", flush=True)
            found = download_openalex_webs(issns, progress=lambda done, total: print(
                f"  {done:,}/{total:,}", end="\r", flush=True))
            print(f"\n{catalog.replace_web('openalex', found):,} web pages from OpenAlex")
        elif args.command == "descargar":
            for source in args.fuentes:
                started = time.monotonic()
                print(f"{source}: downloading…", flush=True)
                result = load(catalog, source, download(source), SOURCES[source]["url"])
                print(f"{source}: {result['issns']:,} ISSN for «{result['indice']}» "
                      f"({time.monotonic() - started:.0f}s)")
        else:
            with open(args.archivo, "rb") as file:
                data = file.read()
            name = os.path.basename(args.archivo)
            source = guess_source(name, data) or "archivo"
            result = load(catalog, source, data, name, args.indice)
            print(f"{result['issns']:,} ISSN for «{result['indice']}» from {name}")
    except CatalogError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
