"""Contrôle l'équilibre et l'anti-biais d'un fichier `questions.csv` (benchmark v2),
puis génère les grilles d'annotation aveugles `lecteur-a.csv` et `lecteur-b.csv`
(ordre mélangé avec graine fixe, sans colonne `famille`).
"""
import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/experience-bm25"))

from references import ARTICLE_DEMANDE, QUESTION


def auditer_questions(rows):
    par_famille = Counter()
    ref_par_famille = Counter()
    art_par_famille = Counter()
    alertes = []

    ids_vus = set()
    for r in rows:
        ident = (r.get("id") or "").strip()
        fam = (r.get("famille") or "non_specifiee").strip()
        q = (r.get("question") or "").strip()
        if not ident or not q:
            alertes.append(f"Ligne invalide (id ou question vide) : {r}")
            continue
        if ident in ids_vus:
            alertes.append(f"Identifiant dupliqué : {ident}")
        ids_vus.add(ident)
        par_famille[fam] += 1

        a_ref = bool(QUESTION.search(q))
        a_art = bool(ARTICLE_DEMANDE.search(q))
        if a_ref:
            ref_par_famille[fam] += 1
        if a_art:
            art_par_famille[fam] += 1

        if fam == "langage_courant" and (a_ref or a_art):
            alertes.append(f"[ANTI-BIAIS] {ident} (langage_courant) cite une référence ou un article explicite : {q[:80]}")

    if par_famille.get("reference_definition"):
        ratio_art = art_par_famille["reference_definition"] / par_famille["reference_definition"]
        if ratio_art > 0.5:
            alertes.append(
                f"[ANTI-BIAIS] reference_definition : {art_par_famille['reference_definition']}/{par_famille['reference_definition']} "
                f"({100*ratio_art:.0f} %) citent un numéro d'article (plafond recommandé : 50 %)."
            )

    return {
        "total": len(rows),
        "par_famille": dict(sorted(par_famille.items())),
        "avec_reference_explicite": {f: f"{ref_par_famille[f]}/{n}" for f, n in sorted(par_famille.items())},
        "avec_article_explicite": {f: f"{art_par_famille[f]}/{n}" for f, n in sorted(par_famille.items())},
        "alertes": alertes,
    }


def ecrire_grille(chemin: Path, rows):
    cols = ["id", "question", "decision", "reponse", "preuves", "extrait", "element_manquant", "note"]
    with chemin.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([r["id"].strip(), r["question"].strip(), "", "", "", "", "", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions_csv", type=Path, help="CSV avec colonnes id, famille, question.")
    parser.add_argument("--sortie", type=Path, help="Dossier où écrire lecteur-a.csv et lecteur-b.csv.")
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--strict", action="store_true", help="Échouer si une alerte anti-biais est levée.")
    args = parser.parse_args()

    with args.questions_csv.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    bilan = auditer_questions(rows)
    print(json.dumps(bilan, ensure_ascii=False, indent=2))
    if args.strict and bilan["alertes"]:
        raise SystemExit(1)

    if args.sortie:
        args.sortie.mkdir(parents=True, exist_ok=True)
        ordre = list(rows)
        random.Random(args.seed).shuffle(ordre)
        ecrire_grille(args.sortie / "lecteur-a.csv", ordre)
        ecrire_grille(args.sortie / "lecteur-b.csv", ordre)
        print(f"Grilles aveugles créées dans {args.sortie} (seed={args.seed}).")


if __name__ == "__main__":
    main()
