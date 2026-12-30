"""
The university where each author works, from the affiliations of their publications
(dc.description.fil), where CONICET writes it as one more part of the text:
"CONICET. CCT La Plata. Instituto X. Universidad Nacional de La Plata. Facultad Y".

The current one is the most frequent in the last RECENT years the author published with a
university, not over the whole career: people move. An author whose affiliations only name
CONICET, CNEA, INTA, a museum... has none. It is what the publications say, not a payroll.
"""
import collections
import functools
import re

from people import group_key

RECENT = 5
# "Universidad X", also after "Nodo Posadas | " or "Instituto Z - "
SPANISH = re.compile(r"(?:^|\||\s-|^-)\s*((?:pon\w+\s+)?universidad\s[^|]*?)(?=\s+-\s|\s*\||$)", re.I)
INSTITUTE = re.compile(r"(?:^|\s-|^-)\s*(instituto (?:universitario|tecnol[oó]gico de buenos aires|universidad escuela)\b.*)", re.I)
FOREIGN = re.compile(r"\buniversi(?:dade|ty|ta|tat|te|teit|tet)\b")
NOT_ONE = re.compile(r"\b(?:road|street|hospitals?|medical cent(?:er|re)|press|library)\b")
# "Universidad X, Facultad Y": the comma ends the name only before one of these.
WITHIN = re.compile(r",\s*(?=(?:facultad|fac|instituto|departamento|dpto|centro|escuela|museo|laboratorio|c[aá]tedra|sede|unidad)\b)", re.I)
GENERIC = {"universidad nacional", "universidad catolica", "pontificia universidad catolica", "instituto universitario",
           "state university", "the university", "national university"}
SAN_JUAN_BOSCO = "universidad nacional de la patagonia san juan bosco"
UCA = "pontificia universidad catolica argentina santa maria de los buenos aires"
UNICEN = "universidad nacional del centro de la provincia de buenos aires"
UNNOBA = "universidad nacional del noroeste de la provincia de buenos aires"
ITALIANO = "instituto universitario hospital italiano de buenos aires"
FUEGO = "universidad nacional de tierra del fuego antartida e islas del atlantico sur"
ALIASES = {
    "universidad nacional de la patagonia": SAN_JUAN_BOSCO,
    "universidad catolica argentina": UCA,
    "universidad nacional de tierra del fuego": FUEGO,
    "universidad nacional de jose c": "universidad nacional de jose clemente paz",
    "universidad nacional la rioja": "universidad nacional de la rioja",
    "instituto universidad escuela de medicina del hospital italiano": ITALIANO,
    "instituto universitario hospital italiano": ITALIANO,
    "instituto universitario del hospital italiano de buenos aires": ITALIANO,
}
# Spellings cut short or abbreviated in many ways: "del Centro de la Pcia.de Bs.as."
PREFIXES = (("universidad nacional del centro de la p", UNICEN), ("universidad nacional del noroeste de la p", UNNOBA),
            ("pontificia universidad catolica argentina", UCA), ("ponitifica universidad catolica argentina", UCA),
            ("universidad catolica argentina santa maria", UCA))


def canonical(key):
    return ALIASES.get(key) or next((full for start, full in PREFIXES if key.startswith(start)), key)


@functools.lru_cache(maxsize=1 << 17)
def universities_in(affiliation):
    """((key, name as written), ...) of the universities an affiliation names."""
    found = {}
    text = affiliation.replace("in St. Louis", "in St Louis")
    for part in re.split(r"\. |;", text):
        match = SPANISH.search(part) or INSTITUTE.search(part)
        if match:
            name = WITHIN.split(match.group(1))[0]
        else:
            # Abroad the name may end the text: "Institut Y, Universität X, Stadt"
            name = next((p for p in part.split(", ") if FOREIGN.search(group_key(p))
                         and not NOT_ONE.search(group_key(p))), "")
        name = name.strip(" .,-")
        key = group_key(name)
        if len(key.split()) > 1 and key not in GENERIC:
            found.setdefault(canonical(key), name)
    return tuple(found.items())


def best_spelling(key, counts):
    """The most used one, but with its accents when a fair share writes them ("Tucumán")."""
    own = {n: c for n, c in counts.items() if group_key(n) == key} or counts
    floor = 0.05 * sum(own.values())
    return max(own, key=lambda n: (sum(ch > "\x7f" for ch in n) if own[n] >= floor else -1, own[n]))


class Universities:
    """Built once per data version from the people index."""

    def __init__(self, people):
        self.people = people
        self.by_group = {}
        spellings = collections.defaultdict(collections.Counter)
        for group, written in people.group_spellings.items():
            keys = {}
            for affiliation, n in written.items():
                for key, name in universities_in(affiliation):
                    keys[key] = None
                    spellings[key][name] += n
            if keys:
                self.by_group[group] = tuple(keys)
        self.names = {key: best_spelling(key, counts) for key, counts in spellings.items()}

    def of(self, author, year_of):
        """[{"name", "items", "first", "last"}], the current one first; year_of: uuid -> year or None."""
        years = collections.defaultdict(list)
        for uuid in self.people.author_items.get(author, ()):
            for key, _, groups in self.people.by_item.get(uuid, ()):
                if key == author:
                    for university in {u for g in groups for u in self.by_group.get(g, ())}:
                        years[university].append(year_of(uuid) or 0)
        latest = max((y for ys in years.values() for y in ys), default=0)
        order = sorted(years, key=lambda u: (-sum(y > latest - RECENT for y in years[u]),
                                             -len(years[u]), self.names[u]))
        return [{"name": self.names[u], "items": len(years[u]),
                 "first": min((y for y in years[u] if y), default=None),
                 "last": max(years[u]) or None} for u in order]
