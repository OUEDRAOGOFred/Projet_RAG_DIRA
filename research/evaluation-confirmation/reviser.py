"""Rejoue une révision ciblée en gardant les extraits et la sortie initiale."""
import argparse
import hashlib
import json
from pathlib import Path
from runpy import run_path

import requests

DOSSIER = Path(__file__).resolve().parent
OUTIL = run_path(str(DOSSIER.parent / "evaluation-hors-pilote/lecteur-ids.py"))
MODELE, URL, OPTIONS = (OUTIL[cle] for cle in ("MODELE", "URL", "OPTIONS"))
CAS = ("C02", "C03", "C05")
PROMPT = """Révise la réponse provisoire en utilisant seulement les extraits numérotés.
Identifie tout ce que la question demande, puis rédige une réponse concise qui couvre
chaque élément et cite les extraits qui établissent réellement ces éléments.
Un titre seul ne justifie ni un chiffre, ni une date, ni une condition.
Si le texte demandé renvoie à une autre pièce et ne permet pas de répondre,
garde la décision insuffisant, laisse reponse vide et cite précisément le renvoi.
Rends un seul objet JSON avec decision (repondre ou insuffisant), reponse (texte)
et citations (liste de numéros d'extraits, sans recopier le contenu)."""


def reviser(session, entree):
    extraits = entree["extraits"]
    precedent = entree["controle"]
    brouillon = {
        "statut": precedent["statut"], "reponse": precedent["reponse"],
        "citations": [c["id"] for c in precedent["citations"]],
    }
    contexte = "\n".join(f"[{e['id']}] {e['texte']}" for e in extraits)
    message = f"{entree['question']}\n\nRéponse provisoire : {json.dumps(brouillon, ensure_ascii=False)}\n\n{contexte}"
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
        sortie = json.loads(brut)
    except json.JSONDecodeError:
        sortie = None
    return {"id": entree["id"], "question": entree["question"],
            "modele": MODELE, "digest": entree["digest"], "brut": brut, "fin": fin,
            "options": OPTIONS, "tokens_sortie": data.get("eval_count"),
            "controle": OUTIL["valider"](sortie, extraits, fin)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sortie", type=Path)
    parser.add_argument("--reprendre", action="store_true")
    args = parser.parse_args()
    entree = (DOSSIER / "reponses.jsonl").read_bytes()
    lignes = {r["id"]: r for r in map(json.loads, entree.splitlines())}
    protocole = hashlib.sha256(entree + Path(__file__).read_bytes()).hexdigest()
    with requests.Session() as session:
        tags = session.get(URL + "/tags", timeout=10)
        tags.raise_for_status()
        digest = next(m["digest"] for m in tags.json()["models"] if m["name"] == MODELE)
        if any(lignes[k]["digest"] != digest for k in CAS):
            raise ValueError("Le digest du modèle a changé depuis la première lecture.")
        faits = set()
        if args.reprendre:
            for row in map(json.loads, args.sortie.read_text(encoding="utf-8").splitlines()):
                if row["protocole"] != protocole or row["digest"] != digest or row["id"] in faits:
                    raise ValueError("Journal de révision incompatible.")
                faits.add(row["id"])
        with args.sortie.open("a" if args.reprendre else "x", encoding="utf-8") as fichier:
            for ident in CAS:
                if ident not in faits:
                    r = reviser(session, lignes[ident])
                    r["protocole"] = protocole
                    fichier.write(json.dumps(r, ensure_ascii=False) + "\n")
                    fichier.flush()


if __name__ == "__main__":
    main()
