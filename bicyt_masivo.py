"""
Loads the summaries of the BICyT profiles in bulk, for the transfer stars (transfer.py).

    python bicyt_masivo.py directorio            # list of people, matched with the authors
    python bicyt_masivo.py cargar --limite 200   # download that many profiles; run it again for more
    python bicyt_masivo.py estado
    python bicyt_masivo.py revisar dudosos.csv   # people whose author is not certain
    python bicyt_masivo.py exportar fichas.json.gz    # what was downloaded, to take it to the site
    python bicyt_masivo.py importar fichas.json.gz    # there: adds it, touching nothing else

`cargar` goes one profile at a time with a pause, authors with most items first. It can be
stopped (Ctrl+C) and run again: it goes on where it was.

BICyT has no identifier in common with the repository, so people are matched by name (see
match()). When in doubt nobody is matched: a wrong summary is worse than none. Of each person
only name, profile address and summary are kept; the e-mails the directory brings are not.
"""
import argparse
import collections
import csv
import gzip
import json
import re
import sqlite3
import sys
import time

import requests

from bicyt import BASE, USER_AGENT, parse_summary
from journals import Catalog
from people import author_key, group_key, item_people, normalize
from profiles import is_conicet

PAGE_SIZE = 500
MAX_FAILURES = 5          # in a row: stop, the site is down or refusing
MIN_AGREEMENT = 0.9       # share of the author's items whose spelling fits the person's name


class Client:
    def __init__(self, pause):
        self.pause = pause
        self.last = 0.0
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT

    def get(self, url, **kwargs):
        time.sleep(max(0, self.last + self.pause - time.monotonic()))
        try:
            return self.session.get(url, timeout=60, **kwargs)
        finally:
            self.last = time.monotonic()


# ------------------------------------------------------------------ directory

def directory(client):
    """[(slug, "Surname, Given names")] of everybody in BICyT."""
    people, page, total = {}, 0, None
    while total is None or page * PAGE_SIZE < total:
        response = client.get(f"{BASE}/bicyt/api/search/", params={
            "input": "*", "per_page": PAGE_SIZE, "page": page, "type": "*",
            "facets": "tipo_entidad:persona", "sorts": ""})
        response.raise_for_status()
        data = response.json()
        total = data["cantidadResultados"]
        for person in data["documentos"]:
            if person.get("bicyt_url") and person.get("apellido"):
                people[person["bicyt_url"]] = f"{person['apellido']}, {person.get('nombre') or ''}"
        page += 1
        print(f"\rDirectorio: {len(people):,} de {total:,}", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    if len(people) < 0.95 * total:
        raise SystemExit("El directorio llegó incompleto: no se guardó nada.")
    return sorted(people.items())


def repository_authors(path):
    """author key -> Counter of spellings, for the authors with a CONICET affiliation."""
    spellings, conicet = collections.defaultdict(collections.Counter), set()
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    for (metadata,) in db.execute("SELECT metadata FROM items"):
        for key, name, affiliations in item_people(json.loads(metadata)):
            spellings[key][name] += 1
            if key not in conicet and any(is_conicet(group_key(a)) for a in affiliations):
                conicet.add(key)
    db.close()
    return {key: spellings[key] for key in conicet}


def given_words(name):
    return normalize(name.partition(",")[2]).replace(",", " ").split()


def compatible(a, b):
    """Same names, where one may be just the initial: 'Juan P.' and 'Juan Pablo'."""
    return all(x == y or (min(len(x), len(y)) == 1 and x[0] == y[0]) for x, y in zip(a, b))


def match(people, authors):
    """
    [(slug, name, author key or None, items, reason)]. The key (surname and initials) must be
    the same, and besides:
      * the given names fit nearly all the author's items (else the author mixes namesakes);
      * some item has the first name in full, not just "J.";
      * nobody else in BICyT fits the same author.
    """
    fits, rows = collections.defaultdict(list), []
    for slug, name in people:
        key, words = author_key(name), given_words(name)
        spellings = authors.get(key)
        if not spellings or not words:
            rows.append((slug, name, None, 0, "sin autor"))
            continue
        items = sum(spellings.values())
        agree = [(given_words(s), n) for s, n in spellings.items() if compatible(words, given_words(s))]
        if not agree:
            rows.append((slug, name, None, items, "sin autor"))
        elif sum(n for _, n in agree) < MIN_AGREEMENT * items:
            rows.append((slug, name, None, items, "homónimos en el repositorio"))
        elif not any(w and w[0] == words[0] and len(w[0]) > 1 for w, _ in agree):
            rows.append((slug, name, None, items, "solo iniciales en el repositorio"))
        else:
            fits[key].append((slug, name, items))
    for key, found in fits.items():
        for slug, name, items in found:
            rows.append((slug, name, key, items, None) if len(found) == 1 else
                        (slug, name, None, items, "homónimos en BICyT"))
    return rows


# ------------------------------------------------------------------- profiles

def load(catalog, client, limit):
    todo = catalog.bicyt_pending(limit)
    done = empty = failures = 0
    for slug in todo:
        summary = error = None
        try:
            response = client.get(f"{BASE}/fichas/p/{slug}")
            if response.status_code == 404:
                error = "no existe"
            else:
                response.raise_for_status()
                if not re.search(r'id="input-documento-tk" value="\d+"', response.text):
                    error = "no parece una ficha"
                else:
                    summary = parse_summary(response.text)
        except requests.RequestException as exc:       # stays pending: the next run tries it again
            failures += 1
            print(f"\n{slug}: {type(exc).__name__}", file=sys.stderr)
            if failures >= MAX_FAILURES:
                print("Demasiados errores seguidos: corto acá. Probá más tarde.", file=sys.stderr)
                break
            client.last = time.monotonic() + 10 * failures
            continue
        failures = 0
        catalog.save_bicyt_summary(slug, summary, error)
        done += 1
        empty += not summary
        print(f"\r{done:,} de {len(todo):,} fichas ({empty} sin resumen)", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    if done >= 20 and empty > done / 2:
        print("Más de la mitad sin resumen: puede que BICyT haya cambiado su página.", file=sys.stderr)
    return failures < MAX_FAILURES


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--catalog", default="catalogo.db")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("directorio", help="download the list of people and match it")
    p.add_argument("--db", default="conicet.db")
    p.add_argument("--pausa", type=float, default=1.5)
    p = commands.add_parser("cargar", help="download profiles")
    p.add_argument("--limite", type=int, default=200)
    p.add_argument("--pausa", type=float, default=1.5, help="seconds between requests")
    commands.add_parser("estado", help="how many are loaded")
    p = commands.add_parser("revisar", help="people not matched because of doubts, as CSV")
    p.add_argument("salida")
    p = commands.add_parser("exportar", help="write the downloaded profiles to a .json.gz")
    p.add_argument("archivo")
    p = commands.add_parser("importar", help="add the profiles of a .json.gz to this catalogue")
    p.add_argument("archivo")
    args = parser.parse_args()
    catalog = Catalog(args.catalog)
    ok = True
    if args.command == "directorio":
        people = directory(Client(max(args.pausa, 0.5)))
        print("Leyendo los autores del repositorio…", file=sys.stderr, flush=True)
        catalog.save_bicyt_people(match(people, repository_authors(args.db)))
    elif args.command == "cargar":
        try:
            ok = load(catalog, Client(max(args.pausa, 0.5)), args.limite)
        except KeyboardInterrupt:
            print("\nCortado: lo descargado quedó guardado.", file=sys.stderr)
    elif args.command == "revisar":
        with open(args.salida, "w", encoding="utf-8-sig", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(["nombre", "ficha", "items", "motivo"])
            writer.writerows((name, f"{BASE}/fichas/p/{slug}", items, reason)
                             for slug, name, items, reason in catalog.bicyt_doubtful())
    elif args.command == "exportar":
        rows = catalog.bicyt_downloaded()
        with gzip.open(args.archivo, "wt", encoding="utf-8") as out:
            json.dump(rows, out, ensure_ascii=False)
        print(f"{len(rows):,} fichas -> {args.archivo}")
    elif args.command == "importar":
        with gzip.open(args.archivo, "rt", encoding="utf-8") as source:
            rows = json.load(source)
        catalog.import_bicyt_downloaded(rows)
        print(f"{len(rows):,} fichas agregadas o actualizadas")
    for label, count in catalog.bicyt_people_status():
        print(f"{count:>7,}  {label}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
