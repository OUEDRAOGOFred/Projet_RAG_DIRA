"""Contrôle le gel des questions et résume la notation des réponses hors pilote."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
ROOT = DOSSIER.parents[1]


def canonique(texte):
    return " ".join(texte.split())


def verifier(journal, notation, dossier=DOSSIER):
    for ligne in (dossier / "gel.sha256").read_text().splitlines():
        empreinte, fichier = ligne.split(maxsplit=1)
        if hashlib.sha256((ROOT / fichier).read_bytes()).hexdigest() != empreinte:
            raise ValueError(f"Le fichier gelé a changé : {fichier}")
    with (dossier / "questions.csv").open() as f:
        questions = {r["id"]: r["question"] for r in csv.DictReader(f)}
    corrige = {r["id"]: r for r in map(json.loads, (dossier / "corrige.jsonl").read_text().splitlines())}
    passages = json.loads((dossier / "passages.json").read_text())
    pilote = json.loads((ROOT / "research/pilote-fr-v1/sources.json").read_text())
    sources_pilote = {s["empreinte_sha256"] for s in pilote.values()}
    if dossier.resolve() != DOSSIER:
        anciennes = map(json.loads, (DOSSIER / "corrige.jsonl").read_text().splitlines())
        sources_pilote.update(c["empreinte_sha256"] for c in anciennes)
    sources_test = {c["empreinte_sha256"] for c in corrige.values()}
    if sources_pilote & sources_test or len(sources_test) != len(questions):
        raise ValueError("Les PDF de référence doivent être distincts.")
    if questions.keys() != corrige.keys() or list(questions.values()) != [r["question"] for r in passages]:
        raise ValueError("Questions et pièces désalignées.")
    couverture = {}
    for ident, r in zip(questions, passages):
        g = corrige[ident]
        couverture[ident] = [
            p["rang"] for p in r["passages"] if p["empreinte_sha256"] == g["empreinte_sha256"]
            and any(canonique(g["extrait"]) in canonique(fr["texte"]) for fr in p["fragments"])
        ]
    reponses = list(map(json.loads, journal.read_text().splitlines()))
    with notation.open() as f:
        notes = list(csv.DictReader(f))
    if list(questions) != [r["id"] for r in reponses] or list(questions) != [r["id"] for r in notes]:
        raise ValueError("Il faut une réponse et une notation pour chacune des questions, dans le même ordre.")
    if any(r["question"] != questions[r["id"]] for r in reponses):
        raise ValueError("Les réponses ne correspondent pas aux questions gelées.")
    for champ in ("digest", "protocole"):
        if len({r[champ] for r in reponses}) != 1 or not re.fullmatch("[0-9a-f]{64}", reponses[0][champ]):
            raise ValueError(f"Plusieurs valeurs ou une valeur invalide pour {champ}.")
    criteres = ("exacte", "complete", "citations_justificatives")
    for note in notes:
        if any(note[c] not in ("0", "1") for c in criteres):
            raise ValueError(f"Notation invalide : {note['id']}")
    return {
        "questions": len(questions),
        "sorties_tronquees": sum(r["fin"] == "length" for r in reponses),
        "sorties_rejetees": sum(r["controle"]["statut"] not in ("a_relire", "abstention") for r in reponses),
        "passage_de_reference_dans_les_cinq": sum(map(bool, couverture.values())),
        "rangs_de_reference": couverture,
        **{c: sum(r[c] == "1" for r in notes) for c in criteres},
        "trois_criteres": sum(all(r[c] == "1" for c in criteres) for r in notes),
        "trois_criteres_questions_solubles": sum(
            corrige[r["id"]]["decision"] == "repondre" and all(r[c] == "1" for c in criteres)
            for r in notes
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lot", type=Path, default=DOSSIER)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--notation", type=Path)
    args = parser.parse_args()
    journal = args.journal or args.lot / "reponses.jsonl"
    notation = args.notation or args.lot / "notation.csv"
    print(json.dumps(verifier(journal, notation, args.lot), ensure_ascii=False, indent=2))
