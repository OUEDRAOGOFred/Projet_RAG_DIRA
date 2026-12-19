"""Contrôle en lecture seule des questions et de leurs ancrages dans les PDF."""

import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path


DOSSIER = Path(__file__).resolve().parent
RACINE = DOSSIER.parents[1]


def lire_jsonl(chemin):
    return [json.loads(ligne) for ligne in chemin.read_text(encoding="utf-8").splitlines()]


def exiger(condition, message):
    if not condition:
        raise ValueError(message)


def verifier():
    sources = json.loads((DOSSIER / "sources.json").read_text(encoding="utf-8"))
    catalogue = {
        doc["chemin_local"]: doc
        for doc in lire_jsonl(RACINE / "metadata" / "documents.jsonl")
    }
    pages = {}
    for cle, source in sources.items():
        chemin = RACINE / source["chemin_local"]
        doc = catalogue[source["chemin_local"]]
        empreinte = hashlib.sha256(chemin.read_bytes()).hexdigest()
        exiger(empreinte == source["empreinte_sha256"] == doc["empreinte_sha256"], f"{cle} : empreinte")
        contenu = subprocess.check_output(
            ["pdftotext", "-enc", "UTF-8", "-layout", str(chemin), "-"]
        ).decode("utf-8")
        pages[cle] = contenu.removesuffix("\f").split("\f")
        exiger(len(pages[cle]) == source["nombre_pages"], f"{cle} : pagination")

    with (DOSSIER / "questions.csv").open(encoding="utf-8", newline="") as fichier:
        questions = list(csv.DictReader(fichier))
    corrige = lire_jsonl(DOSSIER / "corrige.jsonl")
    identifiants = [item["id"] for item in corrige]
    exiger(len(corrige) == len(set(identifiants)) == 50, "Effectif ou identifiant répété")
    exiger(questions == [{k: r[k] for k in ("id", "question")} for r in corrige], "Questions désalignées")
    effectifs = Counter(r["famille"] for r in corrige)
    exiger(len(effectifs) == 5 and set(effectifs.values()) == {10}, "Répartition des familles")
    controles = 0
    for item in corrige:
        identifiant = item["id"]
        repondre = item["famille"] != "information insuffisante"
        exiger(item["decision"] == ("répondre" if repondre else "abstention_ciblee"), identifiant)
        exiger(bool(item["preuves"]) == repondre and bool(item["contexte_limite"]) != repondre, identifiant)
        exiger(all(item["attendus"]) and item["attendus"], f"{identifiant} : critères manquants")
        alternatives = item.get("preuves_alternatives", [])
        exiger(all(alternatives) and (repondre or not alternatives), identifiant)
        spans = item["preuves"] + item["contexte_limite"]
        for ensemble in alternatives:
            spans = spans + ensemble
        for span in spans:
            numero = span["page_pdf"]
            document = pages[span["source"]]
            exiger(1 <= numero <= len(document), f"{identifiant} : page")
            page = document[numero - 1]
            debut, fin = span["debut"], span["fin"]
            exiger(0 <= debut < fin <= len(page), f"{identifiant} : offsets")
            exiger(page[debut:fin] == span["extrait"], f"{identifiant} : extrait différent du PDF")
            controles += 1
        if "preuve_catalogue" in item:
            reference = item["preuve_catalogue"]
            doc = catalogue[sources[reference["source"]]["chemin_local"]]
            exiger(doc[reference["champ"]] == reference["valeur"], f"{identifiant} : métadonnée")
    print(f"{len(corrige)} questions, {len(pages)} PDF, {controles} extraits vérifiés.")


if __name__ == "__main__":
    verifier()
