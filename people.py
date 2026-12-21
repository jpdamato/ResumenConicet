"""
Authors and research groups (affiliations) of the CONICET items.

The repository has no author identifiers, so an author is recognised by name:
surname without accents, apostrophes or case, plus the initials of the given
names. "Poiré, Daniel G." and "Poire, Daniel Gustavo" are one author; two
different people with the same surname and initials are, unavoidably, one too.

A research group is one affiliation as CONICET writes it in dc.description.fil:
"Fil: Surname, Name. Institution. Faculty. Institute; Country. Other; Country".
"""
import collections
import functools
import re
import unicodedata

NO_AFFILIATION = {"no especifica", "no especifíca", ""}
# Last parts that name an administrative office, not a research unit.
ADMINISTRATIVE = ("Centro Científico Tecnológico", "Oficina de Coordinación Administrativa")
AFFILIATION = re.compile(r"\s*(.+?);\s*([^;]*?)(?:\.\s+(?=\S)|\.?\s*$)")


@functools.lru_cache(maxsize=1 << 20)
def normalize(text):
    """Lower case ASCII words: 'D'Amato, Juan Pablo' -> "damato, juan pablo"."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9, ]+", "", text.replace("-", " "))


@functools.lru_cache(maxsize=1 << 20)
def author_key(name):
    surname, _, given = name.partition(",")
    surname = " ".join(normalize(surname).replace(",", " ").split())
    initials = "".join(word[0] for word in normalize(given).replace(",", " ").split())
    return f"{surname}|{initials}"


@functools.lru_cache(maxsize=1 << 18)
def group_key(affiliation):
    """Affiliations that differ only in accents, case or punctuation are one group."""
    return " ".join(normalize(affiliation).replace(",", " ").split())


@functools.lru_cache(maxsize=1 << 20)
def search_tokens(text):
    return frozenset(normalize(text).replace(",", " ").split())


@functools.lru_cache(maxsize=1 << 18)
def parse_affiliations(text):
    """'Inst. Faculty; Argentina. Other; Chile' -> ['Inst. Faculty', 'Other']"""
    found = []
    for organization, _country in AFFILIATION.findall(text):
        organization = " ".join(organization.split()).rstrip(".")
        if normalize(organization) not in NO_AFFILIATION and organization not in found:
            found.append(organization)
    return tuple(found)


def is_unit(affiliation):
    """
    A research unit names more than the institution ("UBA. Facultad de Ciencias Sociales.
    Instituto Gino Germani", not just "Universidad de Buenos Aires") and does not end in
    an administrative office such as a CONICET regional centre (CCT).
    """
    parts = affiliation.split(". ")
    return len(parts) > 1 and not parts[-1].startswith(ADMINISTRATIVE)


def item_people(metadata):
    """((key, name as written, (affiliation, ...)), ...) for one item, one entry per author."""
    # Whitespace evened out once per line, not once per author and line: items from large
    # collaborations have over a hundred authors, each with its line.
    fils = [" ".join((v.get("value") or "").split()) for v in metadata.get("dc.description.fil", [])]
    people, seen = [], set()
    for entry in metadata.get("dc.contributor.author", []):
        name = " ".join((entry.get("value") or "").split())
        key = author_key(name)
        if not name or key in seen:
            continue
        seen.add(key)
        prefix = f"Fil: {name}."
        affiliations = ()
        for fil in fils:
            if fil.startswith(prefix):
                affiliations += parse_affiliations(fil[len(prefix):])
        people.append((key, name, tuple(dict.fromkeys(affiliations))))
    return tuple(people)


class PeopleIndex:
    """
    Which items each author and each group appears in, kept up to date item by item.
    Groups are known by group_key(); group_name() gives the spelling most used.
    """

    def __init__(self):
        self.by_item = {}                                   # uuid -> ((author key, name, group keys), ...)
        self.author_items = collections.defaultdict(set)    # author key -> uuids
        self.group_items = collections.defaultdict(set)     # group key -> uuids
        self.author_tokens = collections.defaultdict(set)   # author key -> name words seen
        self.group_spellings = collections.defaultdict(collections.Counter)
        self.group_tokens = {}                              # group key -> its words

    def set(self, uuid, people):
        self.remove(uuid)
        stored = []
        for key, name, affiliations in people:
            groups = tuple(dict.fromkeys(group_key(a) for a in affiliations))
            stored.append((key, name, groups))
            self.author_items[key].add(uuid)
            self.author_tokens[key] |= search_tokens(name)
            for affiliation in affiliations:
                self.group_spellings[group_key(affiliation)][affiliation] += 1
            for group in groups:
                self.group_items[group].add(uuid)
                if group not in self.group_tokens:
                    self.group_tokens[group] = set(group.split())
        self.by_item[uuid] = tuple(stored)

    def group_name(self, group):
        spellings = self.group_spellings.get(group)
        return spellings.most_common(1)[0][0] if spellings else group

    def remove(self, uuid):
        for key, _name, affiliations in self.by_item.pop(uuid, ()):
            self._discard(self.author_items, key, uuid)
            for affiliation in affiliations:
                self._discard(self.group_items, affiliation, uuid)

    @staticmethod
    def _discard(index, key, uuid):
        uuids = index.get(key)
        if uuids is not None:
            uuids.discard(uuid)
            if not uuids:
                del index[key]

    # -- searching

    @staticmethod
    def matches(query_tokens, tokens):
        """Every word of the query starts some word of the name: 'juan p damato'."""
        return all(any(t.startswith(q) for t in tokens) for q in query_tokens)

    def find_authors(self, query):
        words = search_tokens(query)
        if not words:
            return list(self.author_items)
        return [k for k in self.author_items if self.matches(words, self.author_tokens[k])]

    def find_groups(self, query):
        words = search_tokens(query)
        if not words:
            return list(self.group_items)
        return [g for g in self.group_items if self.matches(words, self.group_tokens[g])]

    # -- per author / group facts

    def names(self, key, uuids):
        """Spellings of an author in these items, most used first."""
        counts = collections.Counter(
            name for u in uuids for k, name, _ in self.by_item.get(u, ()) if k == key)
        return [name for name, _ in counts.most_common()]

    def affiliations(self, key, uuids):
        return collections.Counter(
            a for u in uuids for k, _, affs in self.by_item.get(u, ()) if k == key for a in affs)

    def coauthors(self, key, uuids):
        return collections.Counter(
            k for u in uuids for k, _, _ in self.by_item.get(u, ()) if k != key)

    def group_authors(self, group, uuids):
        return collections.Counter(
            k for u in uuids for k, _, affs in self.by_item.get(u, ()) if group in affs)

    def display_name(self, key):
        """Most used spelling over all of the author's items."""
        names = self.names(key, self.author_items.get(key, ()))
        return names[0] if names else key
