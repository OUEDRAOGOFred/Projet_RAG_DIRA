"""Mesure l’effet de la seule normalisation du libellé répondre."""
import argparse
import json
from pathlib import Path
from runpy import run_path

DOSSIER = Path(__file__).resolve().parent
valider = run_path(str(DOSSIER.parent / "evaluation-hors-pilote/lecteur-ids.py"))["valider"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sortie", type=Path)
    args = parser.parse_args()
    base = {r["id"]: r["extraits"] for r in map(
        json.loads, (DOSSIER / "reponses.jsonl").read_text().splitlines())}
    with args.sortie.open("x", encoding="utf-8") as f:
        for ligne in (DOSSIER / "revisions-ciblees.jsonl").read_text().splitlines():
            r = json.loads(ligne)
            try:
                objet = json.loads(r["brut"])
            except json.JSONDecodeError:
                objet = None
            extraits = base[r["id"]]
            strict = valider(objet, extraits, r["fin"])
            if strict != r["controle"]:
                raise ValueError(f"Le contrôle strict diverge pour {r['id']}.")
            retabli = isinstance(objet, dict) and objet.get("decision") == "répondre"
            if retabli:
                objet["decision"] = "repondre"
            sortie = {"id": r["id"], "strict": strict,
                      "etiquette_normalisee": retabli,
                      "normalise": valider(objet, extraits, r["fin"])}
            f.write(json.dumps(sortie, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
