"""
Research profile of each CONICET author: 1 to 5 stars against the others of their discipline.

What counts (all from the repository, so an author who deposits little scores low):

  * Articles in foreign journals ("Internacional": the journal's country is not Argentina),
    published in the last WINDOW years, each weighted by the category of its journal
    (WEIGHTS: Alta 1, Media 0.6, Baja 0.3, Nula 0; a journal not checked yet 0.3).
  * Divided by the years the author has been active in that window (at least MIN_YEARS,
    so that one paper in a first year does not look like a career).
  * Compared with the authors of the same discipline (the one most of their items are in);
    with fewer than MIN_PEERS of them, with those of the same major area, then with everybody.
  * Stars by percentile in that group: up to 20 one star, 20-40 two, ..., over 80 five.
    Nothing counted is always one star.

Who is rated: authors with at least one item whose affiliation names CONICET, and with at
least one item in the window. Co-authors from elsewhere are not rated.
"""
import bisect
import collections

WINDOW = 10
MIN_YEARS = 3
MIN_PEERS = 30
WEIGHTS = {"Alta": 1.0, "Media": 0.6, "Baja": 0.3, "Nula": 0.0, "Sin verificar": 0.3}
BANDS = (20, 40, 60, 80)          # percentile limits between 1..5 stars
CONICET = ("consejo nacional de investigaciones cientificas y tecnicas", "conicet")


def is_conicet(group, cache={}):
    if group not in cache:
        cache[group] = CONICET[0] in group or CONICET[1] in group.split()
    return cache[group]


def stars_for(percentile, score):
    if score <= 0:
        return 1
    return 1 + bisect.bisect_right(BANDS, percentile)


class ResearchProfiles:
    """Built once per data version: author key -> profile dict (see profile())."""

    def __init__(self, items, by_item, categories, discipline_of, last_year):
        """items: uuid -> (year, area, others, type, scope, collab); by_item: uuid -> people;
        categories: article uuid -> journal category; discipline_of(others) -> discipline."""
        self.end = last_year
        self.start = last_year - WINDOW + 1
        first = {}
        conicet = set()
        in_window = collections.Counter()
        score = collections.Counter()
        counts = collections.defaultdict(collections.Counter)
        disciplines = collections.defaultdict(collections.Counter)
        areas = collections.defaultdict(collections.Counter)
        for uuid, people in by_item.items():
            year, area, others, kind, scope, _ = items[uuid]
            discipline = discipline_of(others)
            recent = year is not None and self.start <= year <= self.end
            international = recent and kind == "Artículo" and scope == "Internacional"
            category = categories.get(uuid) if international else None
            weight = WEIGHTS.get(category, 0.0) if international else 0.0
            for key, _, groups in people:
                if year and (key not in first or year < first[key]):
                    first[key] = year
                if key not in conicet and any(is_conicet(g) for g in groups):
                    conicet.add(key)
                disciplines[key][discipline] += 1
                areas[key][area] += 1
                if recent:
                    in_window[key] += 1
                if international:
                    score[key] += weight
                    counts[key][category or "Sin revista"] += 1

        self.rows = {}
        for key in conicet:
            if not in_window[key]:
                continue
            years = self.end - max(first.get(key, self.end), self.start) + 1
            rate = score[key] / max(years, MIN_YEARS)
            self.rows[key] = {
                "score": round(score[key], 2), "rate": rate, "years": years,
                "international": sum(counts[key].values()), "by_category": dict(counts[key]),
                "discipline": disciplines[key].most_common(1)[0][0],
                "area": areas[key].most_common(1)[0][0],
            }

        # Peer groups: discipline, else major area, else all.
        by_discipline = collections.defaultdict(list)
        by_area = collections.defaultdict(list)
        for row in self.rows.values():
            by_discipline[row["discipline"]].append(row["rate"])
            by_area[row["area"]].append(row["rate"])
        everyone = sorted(r["rate"] for r in self.rows.values())
        for rates in (*by_discipline.values(), *by_area.values()):
            rates.sort()
        for row in self.rows.values():
            if len(by_discipline[row["discipline"]]) >= MIN_PEERS:
                group, peers = ("disciplina", row["discipline"]), by_discipline[row["discipline"]]
            elif len(by_area[row["area"]]) >= MIN_PEERS:
                group, peers = ("área", row["area"]), by_area[row["area"]]
            else:
                group, peers = ("todos", "Todos los autores CONICET"), everyone
            below = bisect.bisect_left(peers, row["rate"])
            equal = bisect.bisect_right(peers, row["rate"]) - below
            percentile = 100 * (below + equal / 2) / len(peers)
            row.update(percentile=round(percentile), stars=stars_for(percentile, row["score"]),
                       peer_kind=group[0], peer_name=group[1], peers=len(peers),
                       peer_median=round(peers[len(peers) // 2], 2), rate=round(row["rate"], 2))

    def profile(self, key):
        return self.rows.get(key)

    def stars(self, key):
        row = self.rows.get(key)
        return row["stars"] if row else None

    def method(self):
        return {"window": [self.start, self.end], "weights": WEIGHTS, "min_years": MIN_YEARS,
                "min_peers": MIN_PEERS, "bands": BANDS, "rated": len(self.rows)}
