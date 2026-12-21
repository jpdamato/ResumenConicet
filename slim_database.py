"""
A smaller copy of conicet.db with only what server.py uses, to deploy it (for example on a
volume of a few GB). The metadata keeps the fields the dashboard reads; the columns that
repeat them are left empty. dump_database.py keeps working on the full database.

    python slim_database.py conicet.db conicet_slim.db
"""
import argparse
import json
import os
import sqlite3
import sys

# The metadata fields read by dashboard.py, people.py, journals.py and texts.py.
FIELDS = (
    "dc.type", "dc.subject.classification", "dc.journal.pais", "dc.conicet.paisOrganizacion",
    "dc.contributor.author", "dc.description.fil", "dc.journal.title", "dc.identifier.issn",
    "dc.identifier.eissn", "dc.publisher", "dc.description.abstract", "dc.subject",
)


def slim(source, target, batch=5000):
    if os.path.exists(target):
        raise SystemExit(f"{target} already exists")
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    out = sqlite3.connect(target)
    schema = dict(src.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'").fetchall())
    for table in ("items", "progress"):
        out.execute(schema[table])
    out.execute("CREATE INDEX IF NOT EXISTS items_year ON items(year)")
    out.executemany("INSERT INTO progress VALUES (?, ?, ?, ?, ?)", src.execute("SELECT * FROM progress"))
    columns = [row[1] for row in src.execute("PRAGMA table_info(items)")]
    repeated = {"authors", "affiliations", "subjects", "abstract"}      # also in metadata
    total = src.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    done, rows = 0, []
    marks = ",".join("?" * (len(columns) + 1))
    # In rowid order: the server reads new items as those past the last rowid it saw.
    for row in src.execute(f"SELECT rowid, {', '.join(columns)} FROM items ORDER BY rowid"):
        values = dict(zip(columns, row[1:]))
        metadata = json.loads(values["metadata"])
        values["metadata"] = json.dumps({k: [{"value": v.get("value")} for v in metadata[k]]
                                         for k in FIELDS if k in metadata}, ensure_ascii=False,
                                        separators=(",", ":"))
        for column in repeated:
            values[column] = None
        rows.append((row[0], *(values[c] for c in columns)))
        if len(rows) >= batch:
            out.executemany(f"INSERT INTO items (rowid, {', '.join(columns)}) VALUES ({marks})", rows)
            out.commit()
            done += len(rows)
            rows = []
            print(f"\r{done:,} / {total:,}", end="", file=sys.stderr, flush=True)
    out.executemany(f"INSERT INTO items (rowid, {', '.join(columns)}) VALUES ({marks})", rows)
    out.commit()
    out.execute("VACUUM")
    out.close()
    print(f"\r{total:,} items: {os.path.getsize(source) / 2**30:.2f} GB -> "
          f"{os.path.getsize(target) / 2**30:.2f} GB", file=sys.stderr)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("source")
    parser.add_argument("target")
    args = parser.parse_args()
    slim(args.source, args.target)
