"""
Classifies every article by its abstract with the model of train_xlmr.py, into catalogo.db
(table articulos_clasificacion).

In the environment with CUDA (see README_CLASIFICACION.md):

    python classify.py entrenar --tarea aplicabilidad     # the final model, with every label
    python classify.py procesar --tarea aplicabilidad     # the whole base; stop it and run it again: it goes on

In any environment (these need neither torch nor a graphics card):

    python classify.py estado
    python classify.py exportar aplicabilidad.json.gz --tarea aplicabilidad
    python classify.py importar aplicabilidad.json.gz     # on the server: adds it, touching nothing else

Articles with a short abstract or none are left out: no row, which is not the same as level 1.
How well the model does is measured by train_xlmr.py, on articles it did not see.
"""
import argparse
import gzip
import json
import os
import sqlite3
import sys
import time

from journals import Catalog

MIN_ABSTRACT = 200        # characters
BLOCK = 1024              # articles saved at a time
MODELS = os.environ.get("MODELOS", r"E:\modelos-conicet")


def train(args):
    import train_xlmr as t
    used, names, y = t.labelled(args)
    print(f"{args.tarea}: {len(used)} artículos", dict(zip(names, t.np.bincount(y).tolist())), flush=True)
    tokenizer = t.AutoTokenizer.from_pretrained(args.modelo)
    model = t.fit(args, tokenizer, [r[2] for r in used], y, len(names), args.semilla)
    model.config.id2label = dict(enumerate(names))
    model.config.label2id = {n: i for i, n in enumerate(names)}
    target = os.path.join(args.modelos, args.nombre or f"xlmr-{args.tarea}-1")
    model.save_pretrained(target)
    tokenizer.save_pretrained(target)
    print("Modelo guardado en", target)


def pending(texts_path, done):
    """[(uuid, text)] still to classify, with the text as in training."""
    db = sqlite3.connect("file:" + texts_path.replace("\\", "/") + "?mode=ro", uri=True)
    rows = db.execute("SELECT uuid, titulo, palabras, resumen FROM textos WHERE length(resumen) > ? ORDER BY id",
                      (MIN_ABSTRACT,))
    todo = [(uuid, "\n".join(x for x in parts if x)) for uuid, *parts in rows if uuid not in done]
    db.close()
    return todo


def process(args, catalog):
    import train_xlmr as t
    name = args.nombre or f"xlmr-{args.tarea}-1"
    folder = os.path.join(args.modelos, name)
    tokenizer = t.AutoTokenizer.from_pretrained(folder)
    model = t.AutoModelForSequenceClassification.from_pretrained(folder).cuda().eval()
    names = [model.config.id2label[i] for i in range(model.config.num_labels)]
    todo = pending(args.textos, {row[0] for row in catalog.classified(args.tarea) if row[3] == name})
    if args.limite:
        todo = todo[:args.limite]
    print(f"{len(todo):,} artículos por clasificar con {name}", flush=True)
    start = shown = time.time()
    for i in range(0, len(todo), BLOCK):
        block = sorted(todo[i:i + BLOCK], key=lambda row: len(row[1]))      # similar lengths together: less padding
        probs = t.predict(model, tokenizer, [text for _, text in block], args.tanda)
        best = probs.argmax(1)
        catalog.save_classified(args.tarea, [(uuid, names[b], round(float(p[b]), 4), name)
                                             for (uuid, _), b, p in zip(block, best, probs)])
        done = i + len(block)
        if time.time() - shown > 60 or done == len(todo):
            shown = time.time()
            rate = done / (shown - start)
            print(f"{done:,} de {len(todo):,}; {rate:.0f} por segundo; faltan {(len(todo) - done) / rate / 60:.0f} min",
                  flush=True)


def status(catalog):
    with catalog.transaction() as db:
        for row in db.execute("SELECT tarea, modelo, clase, COUNT(*), AVG(probabilidad) FROM articulos_clasificacion "
                              "GROUP BY 1, 2, 3 ORDER BY 1, 2, 4 DESC"):
            print("{:<14}{:<22}{:<11}{:>9,}  probabilidad media {:.2f}".format(*row))


def main():
    parser = argparse.ArgumentParser(description="Clasifica los artículos por su resumen.")
    parser.add_argument("--catalog", default="catalogo.db")
    commands = parser.add_subparsers(dest="command", required=True)
    p_train = commands.add_parser("entrenar", help="train the final model")
    p_run = commands.add_parser("procesar", help="classify the articles not classified yet")
    p_run.add_argument("--tarea", default="aplicabilidad")
    p_run.add_argument("--textos", default="textos.db")
    p_run.add_argument("--limite", type=int, help="only that many")
    p_run.add_argument("--tanda", type=int, default=32, help="articles at a time on the graphics card")
    for p in (p_train, p_run):
        p.add_argument("--modelos", default=MODELS, help="folder of the trained models")
        p.add_argument("--nombre", help="the model's name (default: xlmr-<tarea>-1)")
    commands.add_parser("estado", help="how many of each class")
    p = commands.add_parser("exportar", help="write the classification to a .json.gz")
    p.add_argument("archivo")
    p.add_argument("--tarea", default="aplicabilidad")
    p = commands.add_parser("importar", help="add the classification of a .json.gz to this catalogue")
    p.add_argument("archivo")
    if "entrenar" in sys.argv:
        from train_xlmr import add_arguments
        add_arguments(p_train)
    args = parser.parse_args()
    if args.command == "entrenar":
        return train(args)
    catalog = Catalog(args.catalog)
    if args.command == "procesar":
        try:
            process(args, catalog)
        except KeyboardInterrupt:
            print("\nCortado: lo clasificado quedó guardado.", file=sys.stderr)
        catalog.announce()
    elif args.command == "exportar":
        rows = catalog.classified(args.tarea)
        with gzip.open(args.archivo, "wt", encoding="utf-8") as out:
            json.dump({"tarea": args.tarea, "filas": rows}, out)
        print(f"{len(rows):,} artículos -> {args.archivo}")
    elif args.command == "importar":
        with gzip.open(args.archivo, "rt", encoding="utf-8") as source:
            data = json.load(source)
        catalog.save_classified(data["tarea"], data["filas"])
        catalog.announce()
        print(f"{len(data['filas']):,} artículos agregados o actualizados")
    status(catalog)


if __name__ == "__main__":
    main()
