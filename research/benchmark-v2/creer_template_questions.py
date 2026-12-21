"""Génère un gabarit CSV structuré (`questions-brouillon.csv`) pour rédiger les 100 questions
natives (`test-v1`, 5 familles × 20) et 25 questions OCR (`test-ocr-v1`, 5 familles × 5)
à partir des documents candidats stratifiés.
"""
import csv
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent
FAMILLES = (
    "reference_definition",
    "langage_courant",
    "regle_exception_renvoi",
    "tableau_financier",
    "information_insuffisante",
)


def main():
    with (OUT_DIR / "candidats-natifs.csv").open(encoding="utf-8-sig", newline="") as f:
        natifs = list(csv.DictReader(f))
    with (OUT_DIR / "candidats-ocr.csv").open(encoding="utf-8-sig", newline="") as f:
        ocrs = list(csv.DictReader(f))

    tab_docs = [r for r in natifs if int(r["nb_lignes_tabulaires"]) >= 10]
    autres_docs = [r for r in natifs if int(r["nb_lignes_tabulaires"]) < 10]

    lignes = []
    idx_nat = 1
    for fam in FAMILLES:
        pool = tab_docs if fam == "tableau_financier" else autres_docs
        for k in range(20):
            doc = pool[k % len(pool)]
            consigne = ""
            if fam == "reference_definition":
                consigne = "Avec n° article autorisé" if k < 10 else "SANS n° article (terme ou acte seul)"
            elif fam == "langage_courant":
                consigne = "SANS n° d'acte ni n° d'article"
            elif fam == "regle_exception_renvoi":
                consigne = "Exiger >= 2 éléments (règle + exception/délai/renvoi)"
            elif fam == "tableau_financier":
                consigne = "Exiger valeur + unité/année/note ou écart vérifiable"
            elif fam == "information_insuffisante":
                consigne = "Renvoi texte tiers" if k < 8 else ("Fait client absent" if k < 14 else "Agrégat/périmètre ou vigueur non_verifie")
            lignes.append({
                "id": f"DIRA-T{idx_nat:03d}",
                "split": "test-v1",
                "famille": fam,
                "consigne_anti_biais": consigne,
                "domaine_suggere": doc["domaine"],
                "document_suggere": doc["chemin_local"],
                "question": "",
            })
            idx_nat += 1

    idx_ocr = 1
    for fam in FAMILLES:
        for k in range(5):
            doc = ocrs[(idx_ocr - 1) % len(ocrs)]
            lignes.append({
                "id": f"DIRA-OCR{idx_ocr:02d}",
                "split": "test-ocr-v1",
                "famille": fam,
                "consigne_anti_biais": "Document scanné OCR — varier avec/sans n° article",
                "domaine_suggere": doc["domaine"],
                "document_suggere": doc["chemin_local"],
                "question": "",
            })
            idx_ocr += 1

    dest = OUT_DIR / "questions-brouillon.csv"
    with dest.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0].keys()))
        w.writeheader()
        w.writerows(lignes)
    print(f"Gabarit créé : {dest} ({len(lignes)} lignes : 100 test-v1 + 25 test-ocr-v1)")


if __name__ == "__main__":
    main()
