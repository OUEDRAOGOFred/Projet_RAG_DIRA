"""Aligne deux annotations complètes et indépendantes, sans consulter le corrigé."""
import argparse
import csv
import sys
from pathlib import Path

CHAMPS = ("decision", "reponse", "preuves", "element_manquant", "note")


def charger(chemin, questions):
    with chemin.open(encoding="utf-8-sig", newline="") as fichier:
        lecteur = csv.DictReader(fichier)
        if not {"id", "question", *CHAMPS}.issubset(lecteur.fieldnames or []):
            raise ValueError(f"{chemin} : colonnes manquantes")
        lignes = {}
        for ligne in lecteur:
            ident = ligne["id"]
            if ident in lignes or ident not in questions or ligne["question"] != questions[ident]:
                raise ValueError(f"{chemin} : identifiant ou question invalide ({ident})")
            valeurs = [(ligne[c] or "").strip() for c in CHAMPS]
            decision, reponse, preuves, manque, _ = valeurs
            if decision not in ("repondre", "insuffisant") or not reponse or not preuves or (decision == "insuffisant" and not manque):
                raise ValueError(f"{chemin} : annotation incomplète ou décision invalide ({ident})")
            lignes[ident] = valeurs
    if lignes.keys() != questions.keys():
        raise ValueError(f"{chemin} : questions manquantes")
    return lignes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("grilles", type=Path, nargs=2)
    args = parser.parse_args()
    if args.grilles[0].samefile(args.grilles[1]):
        parser.error("Deux fichiers distincts sont nécessaires.")
    with (Path(__file__).resolve().parent.parent / "questions.csv").open(encoding="utf-8", newline="") as f:
        questions = {r["id"]: r["question"] for r in csv.DictReader(f)}
    try:
        a, b = [charger(p, questions) for p in args.grilles]
    except ValueError as erreur:
        parser.error(str(erreur))
    sortie = csv.writer(sys.stdout)
    sortie.writerow(["id", "question", "accord_decision", *[f"{c}_{r}" for r in "ab" for c in CHAMPS], "arbitrage", "motif"])
    for ident, question in questions.items():
        accord = "oui" if a[ident][0] == b[ident][0] else "non"
        sortie.writerow([ident, question, accord, *a[ident], *b[ident], "", ""])


if __name__ == "__main__":
    main()
