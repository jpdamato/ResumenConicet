"""
Technology transfer profile of an author: 1 to 5 stars from the summary they wrote in their
public BICyT profile ("Resumen", loaded from SIGEVA).

Why the summary: the repository only has publications, and in BICyT the services (STAN),
patents and companies are listed under institutes, not under people.

How it is scored: the text is searched for the kinds of evidence in EVIDENCE. Each kind adds its
points once, however many times it appears, and the sum gives the stars (BANDS):

    0 points 1 star; 1 point 2; 2-3 points 3; 4-5 points 4; 6 or more 5.

Unlike the research stars (profiles.py) it is an absolute scale, not a percentile: only the
authors whose BICyT profile was loaded can be rated. Without a summary there is no rating,
which is not the same as one star (a summary that mentions no transfer).

It measures what the author declares, not what was checked.
"""
import bisect
import re

BANDS = (1, 2, 4, 6)              # points needed for 2, 3, 4 and 5 stars
CONTEXT = 70                      # characters shown on each side of what was found
MAX_QUOTES = 3                    # per kind of evidence

# "Transferencia" is also physics, biology and social policy: "transferencia de calor", "de genes"...
NOT_TRANSFER = (r"(?!\s+(?:\w+\s+)?(?:de|del)\s+(?:la\s+|el\s+|los\s+|las\s+)?"
                r"(?:energia|masa|calor|carga|electron|proton|genes|genic|gen\b|material|momento|cantidad|"
                r"radiacion|ingreso|embrion|nucle|adn|arn|plasmid|spin|espin|fase|oxigeno|atomo|hidrogeno|"
                r"contamina|metal|nutrient|informacion genetica))"
                r"(?!\s+(?:electronic|energetic|termic|radiativ|genic|horizontal|embrion|nuclear|adoptiv|"
                r"fiscal|monetari|condicionad|lineal|placentari|trofic|de\s+ingresos))")

# (key, label, points, pattern over the text in lower case without accents)
EVIDENCE = tuple((key, label, points, re.compile(pattern)) for key, label, points, pattern in (
    ("propiedad", "Patentes, licencias o empresas creadas", 3,
     r"\bpatent(?:e|es|ed|s|ado|ada|ados|adas|amiento)?\b|\blicenciamiento|\blicencias? de (?:tecnologia|uso|patente|software)"
     r"|\bstart[\s-]?ups?\b|\bspin[\s-]?offs?\b|\bempresas? de base (?:tecnologica|cientifica)"
     r"|\b(?:co)?fundador[a]? de (?:la |una )?empresa|\bmodelos? de utilidad|\bobtentor"),
    ("servicios", "Servicios, consultorías o asesoramiento", 2,
     r"\bstans?\b|\bservicios? (?:tecnologic|tecnic|a terceros|de (?:transferencia|consultor|asesor|laboratorio|analisis))"
     r"|\bconsultor(?:ia|ias|a|es|as)?\b|\basesor(?:ia|ias|amiento|amientos|a|es|as|e|ando)?\b"
     r"|\bperit(?:o|a|aje|ajes)\b|\bconsult(?:ancy|ant|ing)\b"),
    ("transferencia", "Transferencia o vinculación tecnológica", 2,
     r"\btransferencias?\b" + NOT_TRANSFER +
     r"|\btransferir (?:\w+ ){0,3}(?:tecnologi|metodolog|conocimiento|resultado|desarrollo)"
     r"|\bvinculacion (?:tecnologic|con el (?:medio|sector))"
     r"|\bconvenios?\b|\b(?:technology|knowledge) transfer|\btransfer+ed to (?:a |an |the )?(?:\S+ )?(?:compan|industr|firm)"),
    ("destinatario", "Trabajo con empresas, Estado o productores", 1,
     r"\bsector(?:es)? (?:privado|productivo|publico|industrial|agropecuario|socio-?productivo)"
     r"|\b(?:con|para|en|a|de) (?:la |las |una |diversas |distintas |varias )?empresas?\b(?! recuperad)"
     r"|\b(?:en|para|a|con) (?:la |las )?industrias?\b|\b(?:para|con) (?:el |la |los |las )?(?:ministerio|municip|gobierno)"
     r"|\b(?:para|con|a) (?:los |las )?(?:pequenos |medianos )?product(?:ores|oras) (?!de )"
     r"|\borganismos de gestion|\b(?:for|with) (?:the )?(?:private sector|industry|companies)"),
    ("aplicacion", "Desarrollo de productos o aplicación industrial", 1,
     r"\baplicacion(?:es)? (?:\w+ ){0,2}industrial|\bdesarrollo de (?:nuevos |nuevas )?(?:productos|prototipos|dispositivos|equipos)\b"
     r"|\bprototipos? (?:industrial|funcional)|\bescala (?:industrial|piloto)|\bdesarrollos? tecnologicos?\b"
     r"|\binnovacion(?:es)? tecnologica"),
))

# Same length as the original, so that what is found can be quoted from it.
PLAIN = str.maketrans("áéíóúàèìòùâêîôûäëïöüãõñç", "aeiouaeiouaeiouaeiouaonc")


def plain(text):
    return "".join(c.lower() if len(c.lower()) == 1 else c for c in text).translate(PLAIN)


def quote(text, start, end):
    """[before, found, after], in whole words."""
    while end < len(text) and text[end].isalnum():
        end += 1
    left, right = max(0, start - CONTEXT), min(len(text), end + CONTEXT)
    before, after = text[left:start], text[end:right]
    if left:
        before = "…" + before.partition(" ")[2]
    if right < len(text):
        after = after.rpartition(" ")[0] + "…"
    return [before, text[start:end], after]


def transfer_profile(summary):
    """{"stars", "points", "evidence": [{key, label, points, quotes}]}, or None without a summary."""
    text = " ".join((summary or "").split())
    if not text:
        return None
    searched = plain(text)
    evidence = []
    for key, label, points, pattern in EVIDENCE:
        found = list(pattern.finditer(searched))
        if found:
            evidence.append({"key": key, "label": label, "points": points,
                             "quotes": [quote(text, *m.span()) for m in found[:MAX_QUOTES]]})
    total = sum(e["points"] for e in evidence)
    return {"stars": 1 + bisect.bisect_right(BANDS, total), "points": total, "evidence": evidence}


def method():
    return {"evidence": [[label, points] for _, label, points, _ in EVIDENCE], "bands": BANDS}
