"""Soumet les questions hors pilote au lecteur local et conserve les sorties."""
import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from runpy import run_path

import requests

DOSSIER = Path(__file__).resolve().parent
LECTURE = DOSSIER.parent / "experience-lecture"
sys.path.insert(0, str(LECTURE))
outil = run_path(str(LECTURE / "lecteur-citations.py"))
MODELE = outil["MODELE"]
URL = outil["URL"]
CONTROLER = outil["controler"]
DECODER = outil["decoder"]
OPTIONS = {"temperature": 0, "seed": 17, "num_ctx": 4096, "num_predict": 256}
PROMPT = """Tu réponds en français en t'appuyant uniquement sur les passages numérotés.
Retourne un seul objet JSON avec les champs decision et preuves.
Si les passages permettent de répondre, decision vaut repondre. Dans preuves, donne les
éléments nécessaires à la réponse, en regroupant ceux qu'un même passage établit.
Chaque objet contient rang (entier), extrait (citation exacte du passage, la plus courte
possible) et affirmation (phrase concise justifiée par cet extrait).
Si la pièce demandée ne permet pas de conclure, decision vaut insuffisant. Dans ce cas,
cites un passage qui établit la limite si tu le trouves et laisse affirmation vide.
Si tu ne disposes d'aucun passage utile, preuves vaut []. N'ajoute ni montant ni conclusion
qui dépend d'une autre pièce. Ne répète pas une citation dans plusieurs objets."""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sortie", type=Path)
    parser.add_argument("--reprendre", action="store_true")
    args = parser.parse_args()
    with (DOSSIER / "questions.csv").open(encoding="utf-8", newline="") as f:
        questions = list(csv.DictReader(f))
    donnees = (DOSSIER / "passages.json").read_bytes()
    classement = json.loads(donnees)
    if [q["question"] for q in questions] != [r["question"] for r in classement]:
        raise ValueError("Les passages n’ont pas été préparés pour ces questions.")
    protocole = hashlib.sha256(donnees + PROMPT.encode() + json.dumps(OPTIONS).encode()).hexdigest()
    with requests.Session() as session:
        rep = session.get(URL + "/tags", timeout=10)
        rep.raise_for_status()
        digest = next(m["digest"] for m in rep.json()["models"] if m["name"] == MODELE)
        faits = set()
        if args.reprendre:
            attendus = {q["id"]: q["question"] for q in questions}
            with args.sortie.open(encoding="utf-8") as journal:
                for ligne in journal:
                    r = json.loads(ligne)
                    if (r["id"] in faits or attendus.get(r["id"]) != r["question"]
                        or r["protocole"] != protocole or r["digest"] != digest):
                        raise ValueError("Le journal précédent correspond à un protocole différent.")
                    faits.add(r["id"])
        with args.sortie.open("a" if args.reprendre else "x", encoding="utf-8") as f:
            for q, resultat in zip(questions, classement):
                if q["id"] in faits:
                    continue
                lire_question(session, f, q, resultat["passages"], protocole, digest)


def lire_question(session, journal, q, pieces, protocole, digest):
    contexte = []
    for piece in pieces:
        texte = "\n".join(fr["texte"] for fr in piece["fragments"])
        contexte.append(f"[{piece['rang']}] {piece['titre']}\n{texte}")
    message = q["question"] + "\n\n" + "\n\n".join(contexte)
    rep = session.post(URL + "/chat", json={
        "model": MODELE, "stream": False, "format": "json", "options": OPTIONS,
        "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": message}],
    }, timeout=1200)
    if rep.status_code == 500 and "token repeat limit" in rep.text:
        data = {"done_reason":"token_repeat_limit", "message":{"content":""}}
    else:
        rep.raise_for_status()
        data = rep.json()
    brut, fin = data["message"]["content"], data["done_reason"]
    objet = DECODER(brut)
    resultat = {
        **q, "protocole": protocole, "digest": digest, "modele": MODELE,
        "brut": brut, "fin": fin,
        "controle_strict": CONTROLER(objet, pieces, fin),
        "controle": CONTROLER(objet, pieces, fin, rapprochement=True),
        "tokens_entree": data.get("prompt_eval_count"), "tokens_sortie": data.get("eval_count"),
    }
    journal.write(json.dumps(resultat, ensure_ascii=False) + "\n")
    journal.flush()


if __name__ == "__main__":
    main()
