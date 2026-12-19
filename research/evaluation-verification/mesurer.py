"""Agrège les notations appariées après vérification des données gelées."""
import csv
import hashlib
import json
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
ROOT = DOSSIER.parents[1]


def lire_jsonl(nom):
    return list(map(json.loads, (DOSSIER / nom).read_text(encoding="utf-8").splitlines()))


def agrégat(sorties, notes):
    criteres = ("exacte", "complete", "citations_justificatives")
    if any(row[k] not in ("0", "1") for row in notes for k in criteres):
        raise ValueError("Les notes doivent être binaires.")
    return {
        "sorties": len(sorties),
        "sorties_suspendues": sum(r["controle"]["statut"] not in ("a_relire", "abstention") for r in sorties),
        **{k: sum(r[k] == "1" for r in notes) for k in criteres},
        "trois_criteres": sum(all(r[k] == "1" for k in criteres) for r in notes),
    }


def main():
    for ligne in (DOSSIER / "gel.sha256").read_text().splitlines():
        empreinte, fichier = ligne.split(maxsplit=1)
        if hashlib.sha256((ROOT / fichier).read_bytes()).hexdigest() != empreinte:
            raise ValueError(f"Le fichier gelé a changé : {fichier}")
    ids = [r["id"] for r in lire_jsonl("corrige.jsonl")]
    base = lire_jsonl("reponses-base.jsonl")
    verifie = lire_jsonl("reponses-verifiees.jsonl")
    if [r["id"] for r in base] != ids or [r["id"] for r in verifie] != ids:
        raise ValueError("Questions et journaux désalignés.")
    if len({r["digest"] for r in base + verifie}) != 1:
        raise ValueError("Le modèle diffère entre les deux essais.")
    mesures = {}
    for mode, sorties in (("base", base), ("verifie", verifie)):
        with (DOSSIER / f"notation-{mode}.csv").open(encoding="utf-8", newline="") as fichier:
            notes = list(csv.DictReader(fichier))
        if [r["id"] for r in notes] != ids:
            raise ValueError(f"Notation désalignée pour {mode}.")
        mesures[mode] = agrégat(sorties, notes)
    print(json.dumps(mesures, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
