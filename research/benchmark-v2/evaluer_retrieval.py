"""Évaluation contrôlée du retrieval lexical (H1 à longueur appariée, k ∈ {1,3,5,10},
MRR, intervalles de confiance bootstrap 95 % et test exact de McNemar).

Fonctionne sur `pilote-fr-v1` (dev) comme sur tout futur jeu `test-v1` au même format JSONL.
"""
import argparse
import csv
import json
import math
import random
import re
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/experience-bm25"))

from comparer import ARTICLE, MOTS, STOP, blocs, couvert, lire, structure
from fusion import fusionner, longueur, recouvrement
from references import article_cite, index_references, QUESTION, groupes


def normaliser_fr(texte: str) -> str:
    """Retire les diacritiques et normalise les apostrophes pour la variante lexicale normalisée."""
    t = unicodedata.normalize("NFD", texte.lower())
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return t.replace("’", "'")


def blocs_n_mots(text: str, taille_mots: int):
    group = []
    for m in MOTS.finditer(text):
        group.append(m)
        if len(group) == taille_mots:
            yield [(group[0].start(), group[-1].end())]
            group = []
    if group:
        yield [(group[0].start(), group[-1].end())]


def structure_multipages(text: str):
    """Variante structurée qui collecte les passages page par page ET tente de relier
    un article tronqué au saut de page avec le début de la page suivante (plafonné à 1 800 car.).
    """
    pages = text.removesuffix("\f").split("\f")
    pos = 0
    raw_units = []
    for page in pages:
        for spans in structure(page):
            raw_units.append([(a + pos, b + pos) for a, b in spans])
        pos += len(page) + 1

    merged = []
    i = 0
    while i < len(raw_units):
        cur = raw_units[i]
        # Si le segment courant commence par un en-tête d'article (1 seul span) et que le suivant
        # est sur la page suivante sans nouvel en-tête d'article et tient dans 1 800 car., on les fusionne.
        if (
            len(cur) == 1
            and i + 1 < len(raw_units)
            and len(raw_units[i + 1]) == 1
            and "\f" in text[cur[0][1] : raw_units[i + 1][0][0]]
            and ARTICLE.match(text[cur[0][0] : cur[0][1]].strip())
            and not ARTICLE.match(text[raw_units[i + 1][0][0] : raw_units[i + 1][0][1]].strip())
            and (raw_units[i + 1][0][1] - cur[0][0]) <= 1800
        ):
            merged.append([(cur[0][0], raw_units[i + 1][0][1])])
            i += 2
        else:
            merged.append(cur)
            i += 1
    return merged


def indexer_tous(db, docs, manifest, cache: Path, mots_apparies: int):
    offsets = {}
    counts = Counter()
    tables = ("fixe_100", "fixe_apparie", "structure", "structure_mp")
    for name in tables:
        db.execute(
            f"CREATE VIRTUAL TABLE {name} USING fts5("
            "titre, texte, doc UNINDEXED, plages UNINDEXED, tokenize='unicode61 remove_diacritics 2')"
        )
    for d in docs:
        key = d["empreinte_sha256"]
        if manifest.get(key) != "extrait":
            continue
        text = (cache / f"{key}.txt").read_text(encoding="utf-8", errors="replace")
        title = " ".join(
            filter(None, [d.get("titre_officiel"), d.get("numero_reference"), d.get("institution_source")])
        ).replace("_", " ")

        offsets[key] = []
        pos = 0
        for page in text.removesuffix("\f").split("\f"):
            offsets[key].append(pos)
            pos += len(page) + 1

        def insert(name, units):
            def recs():
                for spans in units:
                    body = " ".join(text[a:b] for a, b in spans)
                    counts[name] += 1
                    yield title, body, key, json.dumps(spans)
            db.executemany(f"INSERT INTO {name} VALUES (?,?,?,?)", recs())

        insert("fixe_100", blocs_n_mots(text, 100))
        insert("fixe_apparie", blocs_n_mots(text, mots_apparies))

        struct_spans = []
        pos = 0
        for page in text.removesuffix("\f").split("\f"):
            for spans in structure(page):
                struct_spans.append([(a + pos, b + pos) for a, b in spans])
            pos += len(page) + 1
        insert("structure", struct_spans)
        insert("structure_mp", structure_multipages(text))
    db.commit()
    return offsets, counts


def chercher_k(db, table: str, question: str, k: int = 10, documents=None):
    words = dict.fromkeys(w for w in re.findall(r"[^\W_]+", question.lower()) if w not in STOP)
    if not words or documents == ():
        return []
    query = " OR ".join('"' + w + '"' for w in words)
    filtre = ""
    params = (query,)
    if documents is not None:
        filtre = " AND doc IN (" + ",".join("?" for _ in documents) + ")"
        params += tuple(documents)
    params += (k,)
    return [
        (doc, json.loads(spans))
        for doc, spans in db.execute(
            f"SELECT doc, plages FROM {table} WHERE {table} MATCH ?{filtre} ORDER BY rank, rowid LIMIT ?",
            params,
        )
    ]


def fusionner_k(listes, k: int = 10):
    candidats = []
    for origine, liste in enumerate(listes):
        autre = listes[1 - origine]
        for rang, hit in enumerate(liste, 1):
            soutien = max(
                (recouvrement(hit, voisin) / (60 + pos) for pos, voisin in enumerate(autre, 1)),
                default=0.0,
            )
            candidats.append((1 / (60 + rang) + soutien, rang, origine, hit))
    candidats.sort(key=lambda c: (-c[0], c[1], c[2]))
    retenus = []
    for seuil in (0.8, 1.0):
        for _, _, _, hit in candidats:
            if all(recouvrement(hit, h) < seuil for h in retenus):
                retenus.append(hit)
                if len(retenus) == k:
                    return retenus
    return retenus


def classer_ref_k(db, question: str, base_hits, refs, cache: Path, k: int = 10, avec_article: bool = True):
    mentions = {(m["type"].lower(), groupes(m["numero"])) for m in QUESTION.finditer(question)}
    cibles = set().union(*(refs.get(ref, set()) for ref in mentions)) if mentions else set()
    candidat = base_hits
    if cibles:
        listes = [chercher_k(db, m, question, k, tuple(sorted(cibles))) for m in ("fixe_100", "structure")]
        prio = fusionner_k(listes, k)
        candidat = (prio + [h for h in base_hits if h not in prio])[:k]
    if avec_article:
        prov = article_cite(question, cibles, cache)
        if prov:
            candidat = (prov + [h for h in candidat if h not in prov])[:k]
    return candidat


def evaluer_hits(question, hits, offsets, sources, ks=(1, 3, 5, 10)):
    ensembles = [question["preuves"], *question.get("preuves_alternatives", [])]
    docs_attendus = {sources[a["source"]]["empreinte_sha256"] for jeu in ensembles for a in jeu}
    res = {}
    for k in ks:
        top = hits[:k]
        couverts = [[couvert(a, top, offsets, sources) for a in jeu] for jeu in ensembles]
        res[f"doc@{k}"] = int(any(d in docs_attendus for d, _ in top))
        res[f"any@{k}"] = int(any(map(any, couverts)))
        res[f"complete@{k}"] = int(any(map(all, couverts)))
        res[f"chars@{k}"] = sum(longueur(h) for h in top)
    # MRR@5 pour le premier rang où l'ensemble complet devient couvert (ou premier document attendu)
    rr_complete = 0.0
    rr_doc = 0.0
    for r in range(1, min(5, len(hits)) + 1):
        if rr_doc == 0.0 and hits[r - 1][0] in docs_attendus:
            rr_doc = 1.0 / r
        if rr_complete == 0.0:
            couverts = [[couvert(a, hits[:r], offsets, sources) for a in jeu] for jeu in ensembles]
            if any(map(all, couverts)):
                rr_complete = 1.0 / r
    res["rr_doc@5"] = rr_doc
    res["rr_complete@5"] = rr_complete
    return res


def mcnemar_exact(a_bits, b_bits):
    """Test exact bilatéral de McNemar (binomial exact sur les paires discordantes b et c)."""
    b = sum(1 for x, y in zip(a_bits, b_bits) if x == 1 and y == 0)  # A gagne, B perd
    c = sum(1 for x, y in zip(a_bits, b_bits) if x == 0 and y == 1)  # B gagne, A perd
    n = b + c
    if n == 0:
        return {"a_seul": 0, "b_seul": 0, "p_value": 1.0}
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n) * 2
    return {"a_seul": b, "b_seul": c, "p_value": round(min(1.0, p), 4)}


def bootstrap_ci(bits, n_resamples=10000, seed=17):
    rng = random.Random(seed)
    n = len(bits)
    if n == 0:
        return [0.0, 0.0]
    means = sorted(sum(bits[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_resamples))
    return [round(means[int(0.025 * n_resamples)], 4), round(means[int(0.975 * n_resamples)], 4)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dira/recherche")
    parser.add_argument("--lot", type=Path, default=ROOT / "research/pilote-fr-v1")
    parser.add_argument("--mots-apparies", type=int, default=38, help="Taille des fenêtres fixes appariées en longueur à BM25-Layout (~1620 car. sur 5 passages).")
    parser.add_argument("--sortie", type=Path, default=Path(__file__).resolve().parent / "resultats-h1-dev.json")
    args = parser.parse_args()

    docs = lire(ROOT / "metadata/documents.jsonl")
    manifest = json.loads((args.cache / "manifest.json").read_text(encoding="utf-8"))
    sources = json.loads((args.lot / "sources.json").read_text(encoding="utf-8"))
    gold = [q for q in lire(args.lot / "corrige.jsonl") if q.get("preuves")]

    db = sqlite3.connect("")
    offsets, counts = indexer_tous(db, docs, manifest, args.cache, args.mots_apparies)
    refs = index_references(d for d in docs if d["empreinte_sha256"] in offsets)

    systemes = ("R1_fixe_100w", "R2_fixe_apparie", "R3_structure", "R3b_structure_mp", "R4_iou_rrf", "R5_iou_rrf_ref_art")
    par_sys = {s: [] for s in systemes}

    for q in gold:
        qu = q["question"]
        h_f100 = chercher_k(db, "fixe_100", qu, 10)
        h_fapp = chercher_k(db, "fixe_apparie", qu, 10)
        h_str = chercher_k(db, "structure", qu, 10)
        h_smp = chercher_k(db, "structure_mp", qu, 10)
        h_rrf = fusionner_k([h_f100[:5], h_str[:5]], 5) + fusionner_k([h_f100, h_str], 10)[5:]
        h_ref = classer_ref_k(db, qu, fusionner_k([h_f100[:5], h_str[:5]], 5), refs, args.cache, 5, True)
        # Étendre h_ref à 10 pour @10 cohérent
        h_ref10 = classer_ref_k(db, qu, fusionner_k([h_f100, h_str], 10), refs, args.cache, 10, True)
        h_ref_full = h_ref + [h for h in h_ref10 if h not in h_ref][: 10 - len(h_ref)]

        runs = {
            "R1_fixe_100w": h_f100,
            "R2_fixe_apparie": h_fapp,
            "R3_structure": h_str,
            "R3b_structure_mp": h_smp,
            "R4_iou_rrf": h_rrf,
            "R5_iou_rrf_ref_art": h_ref_full,
        }
        for s, hits in runs.items():
            ev = evaluer_hits(q, hits, offsets, sources)
            ev["id"] = q["id"]
            ev["famille"] = q["famille"]
            par_sys[s].append(ev)

    resume = {}
    for s in systemes:
        rows = par_sys[s]
        n = len(rows)
        comp5 = [r["complete@5"] for r in rows]
        familles = defaultdict(list)
        for r in rows:
            familles[r["famille"]].append(r["complete@5"])
        resume[s] = {
            "n": n,
            "complete@1": sum(r["complete@1"] for r in rows),
            "complete@3": sum(r["complete@3"] for r in rows),
            "complete@5": sum(comp5),
            "complete@5_pct": round(100 * sum(comp5) / n, 1),
            "complete@5_ci95": bootstrap_ci(comp5),
            "complete@10": sum(r["complete@10"] for r in rows),
            "any@5": sum(r["any@5"] for r in rows),
            "doc@5": sum(r["doc@5"] for r in rows),
            "mrr_doc@5": round(sum(r["rr_doc@5"] for r in rows) / n, 4),
            "mrr_complete@5": round(sum(r["rr_complete@5"] for r in rows) / n, 4),
            "chars_moy_top5": round(sum(r["chars@5"] for r in rows) / n, 1),
            "par_famille_complete@5": {f: f"{sum(v)}/{len(v)}" for f, v in sorted(familles.items())},
        }

    paires = [
        ("R2_fixe_apparie", "R3_structure"),
        ("R2_fixe_apparie", "R3b_structure_mp"),
        ("R1_fixe_100w", "R3_structure"),
        ("R1_fixe_100w", "R4_iou_rrf"),
        ("R1_fixe_100w", "R5_iou_rrf_ref_art"),
        ("R3_structure", "R4_iou_rrf"),
        ("R3_structure", "R3b_structure_mp"),
    ]
    tests_mcnemar = {}
    for a, b in paires:
        tests_mcnemar[f"{a}__vs__{b}"] = mcnemar_exact(
            [r["complete@5"] for r in par_sys[a]],
            [r["complete@5"] for r in par_sys[b]],
        )

    out = {
        "lot": str(args.lot.resolve().relative_to(ROOT)) if args.lot.resolve().is_relative_to(ROOT) else str(args.lot),
        "mots_apparies": args.mots_apparies,
        "tailles_index": dict(counts),
        "resume": resume,
        "mcnemar_complete@5": tests_mcnemar,
    }
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    args.sortie.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"resume": resume, "mcnemar_complete@5": tests_mcnemar}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
