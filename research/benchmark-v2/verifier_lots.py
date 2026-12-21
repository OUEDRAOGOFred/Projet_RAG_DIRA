"""Vérifie l'intégrité cryptographique, l'absence de fuite avec le pilote et les ancrages exacts
des lots `test-v1` (PDF natifs via Poppler) et `test-ocr-v1` (textes OCR Tesseract).
"""
import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = Path(__file__).resolve().parent
sys.path.insert(0, str(BENCH))

from echantillonner import charger_exclusions

TITRES_FAMILLES = {
    "reference_definition": "Référence ou définition",
    "langage_courant": "Question en langage courant (0 référence / 0 article)",
    "regle_exception_renvoi": "Règle, exception ou renvoi",
    "tableau_financier": "Tableau financier",
    "information_insuffisante": "Information insuffisante (abstention justifiée)",
}


def generer_fiche_coordinateur(lot_dir: Path, est_ocr: bool):
    items = [json.loads(l) for l in (lot_dir / "coordinateur-reperes.jsonl").read_text(encoding="utf-8").splitlines()]
    titre = "Slice OCR (`test-ocr-v1`, 25 questions)" if est_ocr else "Jeu de test natif (`test-v1`, 100 questions)"
    lignes = [
        f"# Fiche coordinateur — {titre}",
        "",
        "> **CONFIDENTIEL COORDINATEUR (NE PAS REMETTRE AUX ANNOTATEURS A ET B).**",
        "> Pour la double annotation aveugle, remettre **uniquement** `relecture/lecteur-a.csv` au relecteur A et `relecture/lecteur-b.csv` au relecteur B, accompagnés de [GUIDE_ANNOTATION.md](../GUIDE_ANNOTATION.md).",
        "",
    ]
    par_fam = {}
    for r in items:
        par_fam.setdefault(r["famille"], []).append(r)

    for fam in ("reference_definition", "langage_courant", "regle_exception_renvoi", "tableau_financier", "information_insuffisante"):
        bloc = par_fam.get(fam, [])
        if not bloc:
            continue
        lignes.extend([f"## {TITRES_FAMILLES[fam]} ({len(bloc)})", ""])
        for r in bloc:
            lignes.append(f"**{r['id']}** *(domaine {r['domaine']})* — {r['question']}")
            lignes.append("")
            lignes.append(r["reponse_provisoire"])
            if r["element_manquant"]:
                lignes.append(f"  \n*Élément manquant :* {r['element_manquant']}")
            ancs = r["preuves"] if r["decision"] == "repondre" else r["contexte_limite"]
            liens = [
                f"[{Path(a['chemin_local']).name}, p. {a['page_pdf']}](../../../{a['chemin_local']}#page={a['page_pdf']})"
                for a in ancs
            ]
            lignes.append("")
            lignes.append(f"*{r['repere']}* · " + " · ".join(dict.fromkeys(liens)))
            lignes.append("")

    (lot_dir / "coordinateur-relecture.md").write_text("\n".join(lignes), encoding="utf-8")


def verifier_lot_dir(lot_dir: Path, cache: Path, ocr_dir: Path, est_ocr: bool, utilises_sha: set, groupes_exclus: set, docs_by_sha: dict):
    # 1. Empreintes questions & grilles aveugles
    for line in (lot_dir / "empreintes-questions.sha256").read_text(encoding="utf-8").splitlines():
        h_ref, rel = line.split("  ", 1)
        h_cur = hashlib.sha256((lot_dir / rel).read_bytes()).hexdigest()
        if h_cur != h_ref:
            raise AssertionError(f"Empreinte divergente pour {lot_dir / rel}")

    # 2. Cohérence questions.csv vs grilles aveugles vs coordinateur-reperes.jsonl
    with (lot_dir / "questions.csv").open(encoding="utf-8-sig", newline="") as f:
        q_rows = {r["id"]: r["question"] for r in csv.DictReader(f)}
    for grille in ("relecture/lecteur-a.csv", "relecture/lecteur-b.csv"):
        with (lot_dir / grille).open(encoding="utf-8-sig", newline="") as f:
            g_rows = {r["id"]: r["question"] for r in csv.DictReader(f)}
        if g_rows != q_rows:
            raise AssertionError(f"Grille désalignée : {lot_dir / grille}")

    # 3. Vérifier chaque SHA-256 PDF et chaque offset exact
    items = [json.loads(l) for l in (lot_dir / "coordinateur-reperes.jsonl").read_text(encoding="utf-8").splitlines()]
    if {r["id"]: r["question"] for r in items} != q_rows:
        raise AssertionError(f"coordinateur-reperes.jsonl désaligné avec questions.csv dans {lot_dir}")

    sources = json.loads((lot_dir / "sources.json").read_text(encoding="utf-8"))
    for code, s in sources.items():
        sha = s["empreinte_sha256"]
        if sha in utilises_sha:
            raise AssertionError(f"Fuite SHA-256 avec le pilote : {code} ({s['chemin_local']})")
        g = docs_by_sha[sha].get("groupe_versions")
        if g and g in groupes_exclus:
            raise AssertionError(f"Fuite groupe_versions avec le pilote : {code} ({g})")
        pdf_path = ROOT / s["chemin_local"]
        with pdf_path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                raise AssertionError(f"PDF modifié sur disque : {pdf_path}")

    pages_cache = {}
    nb_ancrages = 0
    for r in items:
        ancs = r["preuves"] if r["decision"] == "repondre" else r["contexte_limite"]
        if not ancs:
            raise AssertionError(f"{r['id']}: aucun ancrage")
        for a in ancs:
            sha = a["empreinte_sha256"]
            if sha not in pages_cache:
                txt_path = (ocr_dir / f"{sha}.txt") if est_ocr else (cache / f"{sha}.txt")
                pages_cache[sha] = txt_path.read_text(encoding="utf-8", errors="replace").removesuffix("\f").split("\f")
            pg = pages_cache[sha][a["page_pdf"] - 1]
            tranche = pg[a["debut"] : a["fin"]]
            if tranche != a["extrait"]:
                raise AssertionError(f"{r['id']} p.{a['page_pdf']}: offset mismatch ({a['debut']}:{a['fin']})")
            nb_ancrages += 1

    return len(items), len(sources), nb_ancrages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dira/recherche")
    parser.add_argument("--ocr-dir", type=Path, default=BENCH / "ocr-textes")
    parser.add_argument("--generer-fiches", action="store_true")
    args = parser.parse_args()

    docs = [json.loads(l) for l in (ROOT / "metadata/documents.jsonl").read_text(encoding="utf-8").splitlines()]
    docs_by_sha = {d["empreinte_sha256"]: d for d in docs}
    utilises_sha, groupes_exclus, _ = charger_exclusions(docs)

    for nom, est_ocr in (("test-v1", False), ("test-ocr-v1", True)):
        lot_dir = BENCH / nom
        if args.generer_fiches:
            generer_fiche_coordinateur(lot_dir, est_ocr)
        nq, ns, na = verifier_lot_dir(lot_dir, args.cache, args.ocr_dir, est_ocr, utilises_sha, groupes_exclus, docs_by_sha)
        print(f"{nom}: {nq} questions, {ns} PDF (SHA-256 + disjonction OK), {na} ancrages exacts vérifiés.")


if __name__ == "__main__":
    main()
