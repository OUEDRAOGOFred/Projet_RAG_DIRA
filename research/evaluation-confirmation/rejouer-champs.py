"""Rejoue le contrôle avec l’alias de champ response, sans modifier les textes ni citations."""
import argparse
import json
from pathlib import Path
from runpy import run_path

DOSSIER = Path(__file__).resolve().parent
controler = run_path(str(DOSSIER / "verifier-sous-questions.py"))["controler"]


def normaliser(objet):
    if not isinstance(objet, dict):
        return objet
    resultat = {}
    for numero, item in objet.items():
        if isinstance(item, dict) and "reponse" not in item and "response" in item:
            item = {("reponse" if k == "response" else k): valeur for k, valeur in item.items()}
        resultat[numero] = item
    return resultat


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sortie", type=Path)
    args = parser.parse_args()
    initial = {r["id"]: r["extraits"] for r in map(
        json.loads, (DOSSIER / "reponses.jsonl").read_text().splitlines())}
    with args.sortie.open("x", encoding="utf-8") as f:
        for ligne in (DOSSIER / "reponses-sous-questions.jsonl").read_text().splitlines():
            r = json.loads(ligne)
            try:
                objet = json.loads(r["brut"])
            except json.JSONDecodeError:
                objet = None
            strict = controler(objet, r["sous_questions"], initial[r["id"]], r["fin"])
            if strict != r["controle"]:
                raise ValueError(f"Contrôle strict divergent pour {r['id']}")
            normalise = controler(normaliser(objet), r["sous_questions"], initial[r["id"]], r["fin"])
            f.write(json.dumps({"id": r["id"], "strict": strict, "normalise": normalise},
                               ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
