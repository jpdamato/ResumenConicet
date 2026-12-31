"""
Fine-tunes XLM-RoBERTa on the labels of etiquetas.db and says how well it does (cross-validation).

It runs in its own environment, with CUDA (see README_CLASIFICACION.md):

    E:\\modelos-conicet\\venv\\Scripts\\python train_xlmr.py --tarea uso
    E:\\modelos-conicet\\venv\\Scripts\\python train_xlmr.py --tarea categorias

    uso          does it name, develop or test a concrete use? potencial and aplicable against the rest
    categorias   the four categories
    aplicabilidad  1 to 5, from theoretical to tried in real conditions or in use (its own table)

--etiquetas claude (default) learns from Claude's labels; persona, from the hand labels. Every article
is predicted by a model that did not see it, and the figures are compared with two that cost nothing:
always answering the most common label, and logistic regression over words. The number of epochs is
fixed beforehand: choosing it by looking at these same results would flatter them.
"""
import argparse
import csv
import os
import random
import sqlite3
import time

import numpy as np
import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, cohen_kappa_score, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

HERE = os.path.dirname(os.path.abspath(__file__))
FOUR = ("teorico", "basico", "potencial", "aplicable")
TASKS = {"categorias": {c: c for c in FOUR},
         "aplicabilidad": {str(n): str(n) for n in range(1, 6)},
         "uso": {"teorico": "sin uso", "basico": "sin uso", "potencial": "con uso", "aplicable": "con uso"}}


def read(path, task):
    """[(uuid, origin, text, Claude's label, the person's)]; None where there is no usable label."""
    db = sqlite3.connect("file:" + path.replace("\\", "/") + "?mode=ro", uri=True)
    if task == "aplicabilidad":
        rows = db.execute("SELECT uuid, origen, titulo, resumen, palabras, nivel FROM aplicabilidad ORDER BY uuid").fetchall()
        db.close()
        return [(u, o, "\n".join(x for x in (title, words, abstract) if x), str(level), None)
                for u, o, title, abstract, words, level in rows]
    rows = db.execute("SELECT m.uuid, origen, titulo, resumen, palabras, c.categoria, e.categoria FROM muestra m "
                      "LEFT JOIN asistente c ON c.uuid = m.uuid "
                      "LEFT JOIN etiquetas e ON e.uuid = m.uuid AND e.vuelta = 1 ORDER BY orden").fetchall()
    db.close()
    names = TASKS[task]
    return [(u, o, "\n".join(x for x in (title, words, abstract) if x), names.get(c), names.get(p))
            for u, o, title, abstract, words, c, p in rows]


def labelled(args):
    """(rows with a label, class names, class number of each row)."""
    which = 3 if args.etiquetas == "claude" else 4
    used = [r for r in read(args.db, args.tarea) if r[which]]
    names = [n for n in dict.fromkeys(TASKS[args.tarea].values()) if any(r[which] == n for r in used)]
    return used, names, np.array([names.index(r[which]) for r in used])


def seed_all(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def encode(tokenizer, items):
    return tokenizer(items, truncation=True, max_length=512, padding=True, return_tensors="pt").to("cuda")


def fit(args, tokenizer, texts, y, classes, seed):
    """A model trained on texts."""
    seed_all(seed)
    model = AutoModelForSequenceClassification.from_pretrained(args.modelo, num_labels=classes, dtype=torch.float32).cuda()
    counts = np.bincount(y, minlength=classes)
    loss_of = torch.nn.CrossEntropyLoss(weight=torch.tensor(len(y) / (classes * counts), dtype=torch.float32).cuda())
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    steps = args.epocas * -(-len(texts) // args.lote)
    schedule = get_linear_schedule_with_warmup(optimizer, steps // 10, steps)
    model.train()
    for _ in range(args.epocas):
        order = np.random.permutation(len(texts))
        for i in range(0, len(order), args.lote):
            part = order[i:i + args.lote]
            with torch.autocast("cuda", dtype=torch.bfloat16):
                logits = model(**encode(tokenizer, [texts[j] for j in part])).logits
            loss = loss_of(logits.float(), torch.tensor(y[part]).cuda())
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            schedule.step()
            optimizer.zero_grad()
    print(f"    error de entrenamiento final {loss.item():.3f}", flush=True)
    return model.eval()


def predict(model, tokenizer, texts, batch=32):
    """Probabilities, one row per text."""
    out = []
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
        for i in range(0, len(texts), batch):
            out.append(model(**encode(tokenizer, texts[i:i + batch])).logits.float().softmax(-1).cpu().numpy())
    return np.concatenate(out)


def interval(truth, guess, score, n=2000):
    """95 % bootstrap interval over the articles."""
    rng = np.random.default_rng(0)
    picks = rng.integers(0, len(truth), (n, len(truth)))
    return np.percentile([score(truth[p], guess[p]) for p in picks], (2.5, 97.5))


def add_arguments(parser):
    """What decides the trained model (also used by classify.py)."""
    parser.add_argument("--tarea", choices=TASKS, default="uso")
    parser.add_argument("--etiquetas", choices=("claude", "persona"), default="claude")
    parser.add_argument("--db", default=os.path.join(HERE, "etiquetas.db"))
    parser.add_argument("--modelo", default="FacebookAI/xlm-roberta-base")
    parser.add_argument("--epocas", type=int, default=12)
    parser.add_argument("--lote", type=int, default=8)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument("--semilla", type=int, default=1)


def main():
    parser = argparse.ArgumentParser(description="Entrena y evalúa XLM-RoBERTa.")
    add_arguments(parser)
    parser.add_argument("--partes", type=int, default=5)
    parser.add_argument("--solo-palabras", action="store_true", help="sin XLM-RoBERTa: tarda segundos")
    parser.add_argument("--salida", help="CSV con la predicción de cada artículo")
    args = parser.parse_args()

    used, names, y = labelled(args)
    texts = [r[2] for r in used]
    print(f"{args.tarea}, etiquetas de {args.etiquetas}: {len(used)} artículos",
          dict(zip(names, np.bincount(y).tolist())), flush=True)

    tokenizer = AutoTokenizer.from_pretrained(args.modelo)
    probs = np.zeros((len(y), len(names)))
    words, common = np.zeros(len(y), int), np.zeros(len(y), int)
    for fold, (train, test) in enumerate(StratifiedKFold(args.partes, shuffle=True, random_state=args.semilla).split(texts, y), 1):
        start = time.time()
        train_texts, test_texts = [texts[i] for i in train], [texts[i] for i in test]
        common[test] = np.bincount(y[train]).argmax()
        words[test] = make_pipeline(TfidfVectorizer(sublinear_tf=True, min_df=2, ngram_range=(1, 2), strip_accents="unicode"),
                                    LogisticRegression(C=10, class_weight="balanced", max_iter=2000)
                                    ).fit(train_texts, y[train]).predict(test_texts)
        if args.solo_palabras:
            probs[test, words[test]] = 1
            continue
        model = fit(args, tokenizer, train_texts, y[train], len(names), args.semilla * 100 + fold)
        probs[test] = predict(model, tokenizer, test_texts)
        print(f"  parte {fold}: acierto {accuracy_score(y[test], probs[test].argmax(1)):.2f} ({time.time() - start:.0f} s)", flush=True)
    guess = probs.argmax(1)

    def macro(a, b):
        return f1_score(a, b, average="macro", labels=range(len(names)), zero_division=0)
    print(f"\n{'':22}acierto            F1 macro")
    for name, g in (("siempre la más común", common), ("palabras (logística)", words), ("XLM-RoBERTa", guess)):
        a, f = interval(y, g, accuracy_score), interval(y, g, macro)
        print(f"{name:22}{accuracy_score(y, g):.2f} [{a[0]:.2f}-{a[1]:.2f}]   {macro(y, g):.2f} [{f[0]:.2f}-{f[1]:.2f}]")
    if args.tarea == "aplicabilidad":
        for name, g in (("siempre la más común", common), ("palabras (logística)", words), ("XLM-RoBERTa", guess)):
            off = np.abs(g - y)
            print(f"{name:22}a un nivel o menos {(off <= 1).mean():.2f}, distancia media {off.mean():.2f}, "
                  f"kappa cuadrático {cohen_kappa_score(y, g, weights='quadratic'):.2f}, "
                  f"tramo 1-2 / 3-5 {((g >= 2) == (y >= 2)).mean():.2f}")
    chance = np.array([r[1] == "azar" for r in used])
    print(f"Solo los {chance.sum()} elegidos al azar: XLM-RoBERTa {accuracy_score(y[chance], guess[chance]):.2f}, "
          f"palabras {accuracy_score(y[chance], words[chance]):.2f}, la más común {accuracy_score(y[chance], common[chance]):.2f}")
    print("Filas: etiqueta; columnas: XLM-RoBERTa", names)
    print(confusion_matrix(y, guess, labels=range(len(names))))
    if args.etiquetas == "claude":
        both = [i for i, r in enumerate(used) if r[4]]
        if both:
            person = np.array([used[i][4] for i in both])
            for name, g in (("Claude", y), ("XLM-RoBERTa", guess), ("palabras", words)):
                g = np.array([names[g[i]] for i in both])
                print(f"Contra las {len(both)} etiquetas a mano, {name}: acierto {(g == person).mean():.2f}, "
                      f"kappa {cohen_kappa_score(person, g):.2f}")
    if args.salida:
        with open(args.salida, "w", newline="", encoding="utf-8-sig") as out:
            writer = csv.writer(out)
            writer.writerow(["uuid", "origen", "claude", "persona", "prediccion", *names])
            for r, g, p in zip(used, guess, probs):
                writer.writerow([r[0], r[1], r[3], r[4], names[g], *(f"{x:.3f}" for x in p)])


if __name__ == "__main__":
    main()
