"""Construit les réponses visibles à partir du journal du lecteur Dira."""
import argparse
import json
from pathlib import Path


MESSAGES = {
    "abstention": "Dira suspend sa réponse. Les extraits ci-dessous peuvent aider à poursuivre la vérification.",
    "sans_citation": "Dira suspend sa réponse faute de citation. Consultez les extraits ci-dessous.",
    "sortie_invalide": "Dira suspend sa réponse à la suite d’une erreur de lecture. Les extraits restent consultables.",
}


def preparer(entree):
    passages = entree["passages"]
    proposition = entree["sortie"]
    motif = "sortie_invalide"
    rangs = []
    texte = ""
    if entree["fin"] == "stop" and isinstance(proposition, dict):
        decision = proposition.get("decision")
        reponse = proposition.get("reponse")
        citations = proposition.get("citations")
        if decision == "insuffisant":
            motif = "abstention"
        elif decision == "repondre" and isinstance(reponse, str) and reponse.strip():
            if citations == []:
                motif = "sans_citation"
            elif isinstance(citations, list) and all(
                type(rang) is int and 1 <= rang <= len(passages) for rang in citations
            ):
                motif = "reponse_a_verifier"
                rangs = list(dict.fromkeys(citations))
                texte = reponse.strip()

    if not rangs:
        rangs = list(range(1, len(passages) + 1))
        texte = MESSAGES[motif]

    return {
        "id": entree["id"],
        "question": entree["question"],
        "statut": motif,
        "texte_affiche": texte,
        "passages": [{"rang": rang, **passages[rang - 1]} for rang in rangs],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("sortie", type=Path)
    args = parser.parse_args()
    # Un fichier distinct préserve le journal et les affichages déjà produits.
    with args.journal.open(encoding="utf-8") as lecture, args.sortie.open("x", encoding="utf-8") as sortie:
        for ligne in lecture:
            entree = json.loads(ligne)
            sortie.write(json.dumps(preparer(entree), ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
