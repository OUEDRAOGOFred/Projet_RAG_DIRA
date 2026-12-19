"""Vérifie la livraison d'une réponse et de citations pour chaque sous-question."""
import argparse
import hashlib
import json
from pathlib import Path
from runpy import run_path

import requests

DOSSIER = Path(__file__).resolve().parent
OUTIL = run_path(str(DOSSIER.parent / "evaluation-hors-pilote/lecteur-ids.py"))
MODELE, URL, OPTIONS = (OUTIL[k] for k in ("MODELE", "URL", "OPTIONS"))
PROMPT = """Réponds à chaque sous-question à partir des extraits numérotés.
Retourne un seul objet JSON avec exactement les clés "1" et "2".
Chaque clé contient un objet avec reponse (texte court) et citations (liste des
identifiants numériques des extraits qui justifient ce texte).
Réponds à la sous-question 1 dans la clé "1", et à la sous-question 2 dans la clé "2".
Une citation doit établir précisément le fait répondu dans la même clé.
Si une sous-question ne peut être résolue, laisse son texte et ses citations vides.
Ne copie pas les extraits et n'ajoute pas de commentaire."""


def controler(objet, sous_questions, extraits, fin):
    if fin != "stop" or not isinstance(objet, dict) or set(objet) != set(sous_questions):
        return {"statut": "structure_incomplete", "elements": {}}

    elements = {}
    for numero in sous_questions:
        element = objet[numero]
        if not isinstance(element, dict):
            return {"statut": "structure_incomplete", "elements": {}}
        controle = OUTIL["valider"](
            {"decision": "repondre", "reponse": element.get("reponse"),
             "citations": element.get("citations")}, extraits, fin
        )
        if controle["statut"] != "a_relire":
            return {"statut": "element_sans_reponse_citee", "elements": {}}
        elements[numero] = controle
    return {"statut": "a_relire", "elements": elements}


def interroger(session, entree, parties):
    extraits = entree["extraits"]
    questions = "\n".join(f"{id_}. {q}" for id_, q in parties.items())
    preuves = "\n".join(f"[{e['id']}] {e['texte']}" for e in extraits)
    message = f"Question : {entree['question']}\n\nSous-questions :\n{questions}\n\nExtraits :\n{preuves}"
    rep = session.post(URL + "/chat", json={
        "model": MODELE, "format": "json", "stream": False, "options": OPTIONS,
        "messages": [{"role": "system", "content": PROMPT},
                     {"role": "user", "content": message}],
    }, timeout=1200)
    if rep.status_code == 500 and "token repeat limit" in rep.text:
        data = {"done_reason": "token_repeat_limit", "message": {"content": ""}}
    else:
        rep.raise_for_status()
        data = rep.json()
    brut, fin = data["message"]["content"], data["done_reason"]
    try:
        objet = json.loads(brut)
    except json.JSONDecodeError:
        objet = None
    return {"id": entree["id"], "question": entree["question"], "sous_questions": parties,
            "modele": MODELE, "digest": entree["digest"], "brut": brut, "fin": fin,
            "tokens_sortie": data.get("eval_count"),
            "controle": controler(objet, parties, extraits, fin)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sortie", type=Path)
    parser.add_argument("--reprendre", action="store_true")
    args = parser.parse_args()
    base = (DOSSIER / "reponses.jsonl").read_bytes()
    definition = (DOSSIER / "sous-questions.json").read_bytes()
    entrees = {r["id"]: r for r in map(json.loads, base.splitlines())}
    lots = json.loads(definition)
    protocole = hashlib.sha256(base + definition + Path(__file__).read_bytes()).hexdigest()
    with requests.Session() as session:
        tags = session.get(URL + "/tags", timeout=10)
        tags.raise_for_status()
        digest = next(m["digest"] for m in tags.json()["models"] if m["name"] == MODELE)
        if any(entrees[k]["digest"] != digest for k in lots):
            raise ValueError("Le digest du modèle a changé.")
        deja = set()
        if args.reprendre:
            for r in map(json.loads, args.sortie.read_text(encoding="utf-8").splitlines()):
                if r["protocole"] != protocole or r["digest"] != digest or r["id"] in deja or r["id"] not in lots:
                    raise ValueError("Journal incompatible avec ce protocole.")
                deja.add(r["id"])
        with args.sortie.open("a" if args.reprendre else "x", encoding="utf-8") as fichier:
            for ident, parties in lots.items():
                if ident not in deja:
                    r = interroger(session, entrees[ident], parties)
                    fichier.write(json.dumps({**r, "protocole": protocole}, ensure_ascii=False) + "\n")
                    fichier.flush()


if __name__ == "__main__":
    main()
