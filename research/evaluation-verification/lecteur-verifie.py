"""Lecteur expérimental par sous-question avec contrôle d’ancrage."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from runpy import run_path

import requests

DOSSIER = Path(__file__).resolve().parent
OUTIL = run_path(str(DOSSIER.parent / "evaluation-hors-pilote/lecteur-ids.py"))
MODELE, URL, OPTIONS = (OUTIL[k] for k in ("MODELE", "URL", "OPTIONS"))
NOMBRE = re.compile(r"\d+(?:[.,]\d+)?")
ARTICLE = re.compile(r"\barticle\s+(\d+|premier)(?:er)?\b", re.I)
PROMPT = """Réponds à chaque sous-question à partir des extraits numérotés.
Rends un seul objet JSON avec une clé par sous-question, en reprenant exactement son nom.
Chaque clé contient decision, texte, citations. Pour decision, utilise repondre ou insuffisant.
Si la preuve est disponible, texte répond uniquement à cette partie. Si le document
ne donne pas l'information demandée, texte explique précisément la limite et indique
la pièce ou la donnée à consulter, sans inventer la valeur demandée.
citations contient les numéros des extraits qui établissent le texte ou le renvoi,
sans les recopier. Si aucun extrait ne justifie une réponse ou la limite, laisse texte
et citations vides. Vérifie que les extraits cités établissent chaque chiffre et chaque
article nommé dans ton texte. Réponds en français, brièvement."""


def articles(texte):
    return {"1" if a.lower() == "premier" else str(int(a)) for a in ARTICLE.findall(texte)}


def controler(objet, parties, extraits, fin):
    if fin != "stop" or not isinstance(objet, dict) or set(objet) != set(parties):
        return {"statut": "structure_incomplete", "elements": {}}
    elements = {}
    for cle in parties:
        item = objet[cle]
        if not isinstance(item, dict):
            return {"statut": "structure_incomplete", "elements": {}}
        decision = item.get("decision")
        if decision == "répondre":
            decision = "repondre"
        texte, rangs = item.get("texte"), item.get("citations")
        if (decision not in ("repondre", "insuffisant") or not isinstance(texte, str)
            or not texte.strip() or not isinstance(rangs, list) or not rangs
            or any(type(i) is not int or not 1 <= i <= len(extraits) for i in rangs)):
            return {"statut":"element_sans_preuve", "elements": {}, "element": cle}
        citations = [extraits[i - 1] for i in dict.fromkeys(rangs)]
        preuve = " ".join(e["texte"] for e in citations)
        preuve_nombres = set(NOMBRE.findall(preuve))
        # La mention « article premier » est une référence à l’article 1.
        preuve_nombres |= articles(preuve)
        if not set(NOMBRE.findall(texte)).issubset(preuve_nombres) or not articles(texte).issubset(articles(preuve)):
            return {"statut": "ancrage_manquant", "elements": {}, "element": cle}
        elements[cle] = {"decision": decision, "texte": texte.strip(), "citations": citations}
    return {"statut": "a_relire", "elements": elements}


def interroger(session, entree, parties):
    extraits = entree["extraits"]
    resume = "\n".join(f"{k}: {v}" for k, v in parties.items())
    contexte = "\n".join(f"[{e['id']}] {e['texte']}" for e in extraits)
    message = f"{entree['question']}\n\nSous-questions :\n{resume}\n\nExtraits :\n{contexte}"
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
    return {"id": entree["id"], "question": entree["question"], "modele": MODELE,
            "digest": entree["digest"], "brut": brut, "fin": fin,
            "tokens_sortie": data.get("eval_count"),
            "controle": controler(objet, parties, extraits, fin)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sortie", type=Path)
    parser.add_argument("--reprendre", action="store_true")
    parser.add_argument("--passages", type=Path, help="Rejouer avec un nouveau classement des mêmes questions.")
    parser.add_argument("--question", action="append", help="Ne traiter que les identifiants indiqués.")
    args = parser.parse_args()
    base = (DOSSIER / "reponses-base.jsonl").read_bytes()
    parties = (DOSSIER / "sous-questions.json").read_bytes()
    lots = json.loads(parties)
    entrees = {r["id"]: r for r in map(json.loads, base.splitlines())}
    if set(lots) != set(entrees):
        raise ValueError("Le lecteur initial doit avoir terminé les mêmes questions.")
    classement = args.passages.read_bytes() if args.passages else b""
    if classement:
        par_question = {r["question"]: r["passages"] for r in json.loads(classement)}
        if set(par_question) != {r["question"] for r in entrees.values()}:
            raise ValueError("Le classement ne couvre pas exactement les questions du lot.")
        for r in entrees.values():
            r["extraits"] = OUTIL["etiqueter"](par_question[r["question"]])
    if args.question:
        if set(args.question) - lots.keys():
            parser.error("Identifiant inconnu dans ce lot.")
        lots = {ident: cas for ident, cas in lots.items() if ident in args.question}
    protocole = hashlib.sha256(base + parties + classement + Path(__file__).read_bytes()).hexdigest()
    with requests.Session() as session:
        tags = session.get(URL + "/tags", timeout=10)
        tags.raise_for_status()
        digest = next(m["digest"] for m in tags.json()["models"] if m["name"] == MODELE)
        if any(r["digest"] != digest for r in entrees.values()):
            raise ValueError("Le digest du modèle a changé.")
        faits = set()
        if args.reprendre:
            for r in map(json.loads, args.sortie.read_text(encoding="utf-8").splitlines()):
                if (r["protocole"] != protocole or r["digest"] != digest
                    or r["id"] not in lots or r["id"] in faits):
                    raise ValueError("Journal incompatible.")
                faits.add(r["id"])
        with args.sortie.open("a" if args.reprendre else "x", encoding="utf-8") as f:
            for ident, cases in lots.items():
                if ident not in faits:
                    r = interroger(session, entrees[ident], cases)
                    f.write(json.dumps({**r, "protocole": protocole}, ensure_ascii=False) + "\n")
                    f.flush()


if __name__ == "__main__":
    main()
