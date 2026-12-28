"""
A researcher's full production from their public BICyT profile (bicyt.conicet.gov.ar,
loaded from SIGEVA), to compare it with what is in the CONICET repository.

The profile page loads the production list with one request (POST /fichas/persona/cargarListado);
every work comes as a card with title, type, authors, publisher and year (no DOI), so the
comparison with the repository goes by title and year.

    python bicyt.py https://bicyt.conicet.gov.ar/fichas/p/nombre-apellido
"""
import html
import re

from people import normalize

BASE = "https://bicyt.conicet.gov.ar"
USER_AGENT = "conicet-metadata-downloader/1.0 (python-requests)"
PROFILE = re.compile(r"^(?:https?://bicyt\.conicet\.gov\.ar)?/?(?:fichas/)?p/(?:en/)?([a-z0-9-]+)/?$|^([a-z0-9-]+)$")
TYPES = {"Artículo": "Artículo", "Capítulo de Libro": "Capítulo de libro", "Libro": "Libro",
         "Trabajo en Evento de CyT Publicado": "Conferencia", "Trabajos en Eventos de CyT Publicados": "Conferencia",
         "Congreso": "Conferencia", "Tesis": "Tesis", "Informe Técnico": "Informe técnico"}


class BicytError(ValueError):
    pass


def profile_slug(text):
    """'https://bicyt.conicet.gov.ar/fichas/p/juan-perez' or 'juan-perez' -> 'juan-perez'."""
    match = PROFILE.match((text or "").strip().split("?")[0].split("#")[0].lower())
    if not match:
        raise BicytError("Pegá la dirección de la ficha, como https://bicyt.conicet.gov.ar/fichas/p/nombre-apellido")
    return match.group(1) or match.group(2)


def text_of(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def parse_production(page):
    """The cards of the production list: [{id, title, type, authors, publisher, year}]."""
    works = []
    for card in page.split('<div class="card mb-3 zoom"')[1:]:
        link = re.search(r'href="/fichas/produccion/(\d+)"[^>]*>(.*?)</a>', card, re.S)
        if not link:
            continue
        kind = re.search(r'class="text-production-type[^"]*">(.*?)</span>', card, re.S)
        authors = re.search(r'Autor(?:&iacute;|í)a</span>(.*?)</div>', card, re.S)
        publisher = re.search(r'Editorial</span>\s*<span[^>]*>(.*?)</span>', card, re.S)
        year = re.search(r'bottom-container-entidad">.*?<span>\s*(\d{4})', card, re.S)
        kind = text_of(kind.group(1)) if kind else ""
        works.append({
            "id": link.group(1), "title": text_of(link.group(2)),
            "type": TYPES.get(kind, kind or "Otro"),
            "authors": text_of(authors.group(1)) if authors else "",
            "publisher": text_of(publisher.group(1)) if publisher else None,
            "year": int(year.group(1)) if year else None,
            "url": f"{BASE}/fichas/produccion/{link.group(1)}",
        })
    return works


def parse_summary(page):
    """The "Resumen" the researcher wrote, or "" (a long one comes twice: cut and in full)."""
    match = (re.search(r'id="collapseFullTextId-person-summary"[^>]*>(.*?)</span>', page, re.S)
             or re.search(r'<span>Resumen</span>.*?bubble-type-large-info">\s*<span[^>]*>(.*?)</span>', page, re.S))
    return text_of(match.group(1)) if match else ""


def fetch_profile(text):
    """{"slug", "url", "name", "persona", "summary", "works"} of a BICyT profile."""
    import requests
    slug = profile_slug(text)
    url = f"{BASE}/fichas/p/{slug}"
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    try:
        page = session.get(url, timeout=30)
        if page.status_code == 404:
            raise BicytError("No existe esa ficha en BICyT.")
        page.raise_for_status()
        person = re.search(r'id="input-documento-tk" value="(\d+)"', page.text)
        if not person:
            raise BicytError("La página no parece una ficha de persona de BICyT.")
        name = re.search(r"<title>(.*?)</title>", page.text, re.S)
        listing = session.post(f"{BASE}/fichas/persona/cargarListado", timeout=60,
                               data={"id": person.group(1), "coleccion": "produccion"})
        listing.raise_for_status()
    except requests.RequestException as exc:
        raise BicytError(f"No se pudo consultar BICyT: {exc}") from None
    return {"slug": slug, "url": url, "persona": person.group(1),
            "name": text_of(name.group(1)).replace(" - CONICET", "") if name else slug,
            "summary": parse_summary(page.text), "works": parse_production(listing.text)}


# ------------------------------------------------------------------ comparison

def title_words(title):
    # "Real-time" and "REALTIME" are one word; BICyT sometimes has broken accents ("m\x13etodo").
    return set(w for w in normalize((title or "").replace("-", "")).replace(",", " ").split() if len(w) > 1)


def similarity(a, b):
    """Share of the shorter title's words found in the other one. BICyT titles papers in
    proceedings as "Proceedings name - Paper title", and sometimes joins two languages."""
    if min(len(a), len(b)) < 3:
        return 1.0 if a and a == b else 0.0
    return len(a & b) / min(len(a), len(b))


def compare(works, items, threshold=0.85):
    """
    works: BICyT production; items: [{"uuid", "title", "year", "type", "own"}] from the
    repository. Each work gets "match": a repository item with a similar title and a near
    year, or None. One item matches one work at most: best pairs first, then same type,
    then the author's own items. Returns the items no work matched.
    """
    words = [(item, title_words(item["title"])) for item in items]
    pairs = []
    for i, work in enumerate(works):
        mine = title_words(work["title"])
        for item, theirs in words:
            score = similarity(mine, theirs)
            if score < threshold:
                continue
            gap = abs(work["year"] - item["year"]) if work["year"] and item.get("year") else 0
            if gap > 3 or (gap == 3 and score < 0.95):
                continue
            pairs.append((-score, item.get("type") != work["type"], not item.get("own", True), gap, i, item["uuid"], item))
    pairs.sort(key=lambda p: p[:6])
    done, used = set(), set()
    for work in works:
        work["match"] = None
    for *_, i, uuid, item in pairs:
        if i in done or uuid in used:
            continue
        works[i]["match"] = item
        done.add(i)
        used.add(uuid)
    return [item for item in items if item["uuid"] not in used]


if __name__ == "__main__":
    import sys
    profile = fetch_profile(sys.argv[1])
    print(profile["name"], len(profile["works"]), "works")
    for work in profile["works"]:
        print(f"  {work['year']}  {work['type']:18} {work['title'][:90]}")
