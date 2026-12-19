"""Évalue un lecteur qui renvoie des identifiants d'extraits plutôt que des citations recopiées."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

import requests

DOSSIER = Path(__file__).resolve().parent
URL = "http://127.0.0.1:11434/api"
MODELE = "qwen2.5:7b-instruct-q4_K_M"
OPTIONS = {"temperature": 0, "seed": 17, "num_ctx": 4096, "num_predict": 256}
PROMPT = """Lis les extraits numérotés comme des sources. Réponds en français et traite
tous les éléments demandés. Utilise uniquement les informations établies par les extraits.
Rends un objet JSON avec trois champs : decision, reponse, citations.
decision est repondre ou insuffisant. Si tu peux répondre, mets une réponse concise et
complète dans reponse. Si la pièce ne permet pas de conclure, mets insuffisant et laisse
reponse vide. citations contient les identifiants numériques des extraits qui justifient
la réponse ou l'abstention. Donne uniquement les numéros, sans recopier le texte cité.
Si aucune preuve utile ne figure dans les extraits, laisse aussi citations vide."""
COUPURE = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-ÖØ-Þ«])|\n[ \t]*\n")


def etiqueter(passages):
    etiquettes = []
    vus = set()
    for passage in passages:
        for fragment in passage["fragments"]:
            for morceau in COUPURE.split(fragment["texte"]):
                texte = " ".join(morceau.split())
                cle = (passage["original"], texte)
                if texte and cle not in vus:
                    vus.add(cle)
                    etiquettes.append({"id": len(etiquettes) + 1, "rang": passage["rang"],
                                       "original": passage["original"],
                                       "page_debut": fragment["page_debut"],
                                       "page_fin": fragment["page_fin"], "texte": texte})
    return etiquettes


def valider(sortie, extraits, fin):
    mauvais = {"statut": "sortie_invalide", "reponse": "", "citations": []}
    if fin != "stop" or not isinstance(sortie, dict):
        return mauvais
    decision, texte, ids = (sortie.get(cle) for cle in ("decision", "reponse", "citations"))
    if (decision not in ("repondre", "insuffisant") or not isinstance(texte, str)
        or not isinstance(ids, list)
        or any(type(i) is not int or not 1 <= i <= len(extraits) for i in ids)):
        return mauvais
    if decision == "repondre" and (not texte.strip() or not ids):
        return mauvais
    return {"statut": "a_relire" if decision == "repondre" else "abstention",
            "reponse": texte.strip() if decision == "repondre" else "",
            "citations": [extraits[i - 1] for i in dict.fromkeys(ids)]}


def executer(session, q, passages, digest, protocole):
    extraits = etiqueter(passages)
    texte = "\n".join(f"[{e['id']}] {e['texte']}" for e in extraits)
    rep = session.post(URL + "/chat", json={
        "model": MODELE, "format": "json", "stream": False, "options": OPTIONS,
        "messages": [{"role": "system", "content": PROMPT},
                     {"role": "user", "content": q["question"] + "\n\n" + texte}],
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
    return {**q, "modele": MODELE, "digest": digest, "protocole": protocole,
            "brut": brut, "fin": fin, "tokens_entree": data.get("prompt_eval_count"),
            "tokens_sortie": data.get("eval_count"), "extraits": extraits,
            "controle": valider(sortie, extraits, fin)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sortie", type=Path)
    parser.add_argument("--lot", type=Path, default=DOSSIER,
                        help="Dossier contenant questions.csv et passages.json.")
    parser.add_argument("--reprendre", action="store_true")
    args = parser.parse_args()
    with (args.lot / "questions.csv").open(encoding="utf-8", newline="") as fichier:
        questions = list(csv.DictReader(fichier))
    passages = (args.lot / "passages.json").read_bytes()
    classements = json.loads(passages)
    if [q["question"] for q in questions] != [r["question"] for r in classements]:
        raise ValueError("Classement désaligné.")
    protocole = hashlib.sha256(passages + Path(__file__).read_bytes()).hexdigest()
    with requests.Session() as session:
        tags = session.get(URL + "/tags", timeout=10)
        tags.raise_for_status()
        digest = next(m["digest"] for m in tags.json()["models"] if m["name"] == MODELE)
        faits = set()
        if args.reprendre:
            questions_par_id = {q["id"]: q["question"] for q in questions}
            for ligne in args.sortie.read_text(encoding="utf-8").splitlines():
                row = json.loads(ligne)
                if (row["id"] in faits or questions_par_id.get(row["id"]) != row["question"]
                    or row["digest"] != digest or row["protocole"] != protocole):
                    raise ValueError("Le journal ne correspond pas à cette exécution.")
                faits.add(row["id"])
        with args.sortie.open("a" if args.reprendre else "x", encoding="utf-8") as journal:
            for q, resultat in zip(questions, classements):
                if q["id"] not in faits:
                    row = executer(session, q, resultat["passages"], digest, protocole)
                    journal.write(json.dumps(row, ensure_ascii=False) + "\n")
                    journal.flush()


if __name__ == "__main__":
    main()
