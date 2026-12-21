"""Échantillonnage stratifié de documents candidats strictement disjoints du pilote
pour construire `test-v1` (100 Q. natives, 11 domaines) et `test-ocr-v1` (slice OCR).
"""
import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent

ARTICLE_RE = re.compile(r"^\s*article\s+(?:premier|unique|\d+)", re.I | re.M)
RENVOI_RE = re.compile(
    r"\b(?:conformément\s+aux?\s+dispositions|fixé[es]?\s+par\s+(?:arrêté|décret|instruction|loi|décision|règlement)"
    r"|selon\s+les\s+modalités\s+fixées|renvoie\s+à|sous\s+réserve\s+des?\s+dispositions|par\s+dérogation)\b",
    re.I,
)
DEF_RE = re.compile(r"\b(?:au\s+sens\s+de\s+la\s+présente|on\s+entend\s+par|désigne|définitions?)\b", re.I)


def charger_exclusions(docs):
    """Retourne les empreintes SHA-256 et groupes de versions déjà utilisés dans les lots existants."""
    utilises_sha = set()
    pilote = json.loads((ROOT / "research/pilote-fr-v1/sources.json").read_text(encoding="utf-8"))
    for s in pilote.values():
        utilises_sha.add(s["empreinte_sha256"])
    for lot in ("evaluation-hors-pilote", "evaluation-confirmation", "evaluation-verification"):
        corr = ROOT / "research" / lot / "corrige.jsonl"
        if not corr.is_file():
            continue
        for line in corr.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if isinstance(row.get("source"), dict) and row["source"].get("empreinte_sha256"):
                utilises_sha.add(row["source"]["empreinte_sha256"])
            if row.get("empreinte_sha256"):
                utilises_sha.add(row["empreinte_sha256"])
            for champ in ("preuves", "contexte_limite"):
                for item in row.get(champ) or []:
                    if isinstance(item, dict) and item.get("empreinte_sha256"):
                        utilises_sha.add(item["empreinte_sha256"])

    groupes_exclus = {
        d["groupe_versions"]
        for d in docs
        if d["empreinte_sha256"] in utilises_sha and d.get("groupe_versions")
    }
    refs_exclues = {
        (d.get("type_texte") or "").lower() + "::" + (d.get("numero_reference") or "").strip().lower()
        for d in docs
        if d["empreinte_sha256"] in utilises_sha and d.get("numero_reference")
    }
    return utilises_sha, groupes_exclus, refs_exclues


def compter_lignes_tabulaires(texte: str) -> int:
    n = 0
    for line in texte.splitlines():
        s = line.strip()
        if s and re.search(r"\d", s) and len(re.findall(r" {2,}(?=[\d−-])", line)) >= 3:
            n += 1
    return n


def recommander_familles(nb_art, nb_tab, nb_renv, nb_def):
    tags = []
    if nb_tab >= 8:
        tags.append("tableau_financier")
    if nb_art >= 4 and nb_renv >= 2:
        tags.append("regle_exception_renvoi")
    if nb_renv >= 1:
        tags.append("information_insuffisante")
    if nb_def >= 1 or nb_art >= 3:
        tags.append("reference_definition")
    tags.append("langage_courant")
    return ";".join(dict.fromkeys(tags))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dira/recherche")
    parser.add_argument("--par-domaine", type=int, default=8, help="Nombre cible de candidats natifs par domaine.")
    parser.add_argument("--nb-ocr", type=int, default=18, help="Nombre cible de PDF scannés pour le slice OCR.")
    args = parser.parse_args()

    docs = [json.loads(l) for l in (ROOT / "metadata/documents.jsonl").read_text(encoding="utf-8").splitlines()]
    manifest = json.loads((args.cache / "manifest.json").read_text(encoding="utf-8"))
    utilises_sha, groupes_exclus, refs_exclues = charger_exclusions(docs)

    natifs_par_domaine = defaultdict(list)
    ocr_par_domaine = defaultdict(list)
    textes_exclus = set()
    for key_ex in utilises_sha:
        tf = args.cache / f"{key_ex}.txt"
        if tf.is_file():
            textes_exclus.add(hashlib.sha256(" ".join(tf.read_text(encoding="utf-8", errors="replace").split()).encode()).hexdigest())
    textes_vus = set(textes_exclus)

    for d in docs:
        key = d["empreinte_sha256"]
        if manifest.get(key) != "extrait":
            continue
        if key in utilises_sha:
            continue
        if d.get("groupe_versions") and d["groupe_versions"] in groupes_exclus:
            continue
        ref_cle = (d.get("type_texte") or "").lower() + "::" + (d.get("numero_reference") or "").strip().lower()
        if d.get("numero_reference") and ref_cle in refs_exclues:
            continue

        txt_file = args.cache / f"{key}.txt"
        texte = txt_file.read_text(encoding="utf-8", errors="replace") if txt_file.is_file() else ""
        non_ws = len(re.sub(r"\s+", "", texte))
        pages = d.get("nombre_pages") or (texte.count("\f") if texte else 0)
        dom = d.get("domaine_principal") or "inconnu"

        if non_ws >= 800 and 1 <= pages <= 120:
            txt_sig = hashlib.sha256(" ".join(texte.split()).encode()).hexdigest()
            if txt_sig in textes_vus:
                continue
            textes_vus.add(txt_sig)
            nb_art = len(ARTICLE_RE.findall(texte))
            nb_tab = compter_lignes_tabulaires(texte)
            nb_renv = len(RENVOI_RE.findall(texte))
            nb_def = len(DEF_RE.findall(texte))
            richesse = (
                min(nb_art, 25) * 2
                + min(nb_tab, 40) * 1.5
                + min(nb_renv, 10) * 3
                + min(nb_def, 5) * 4
                + (5 if 2 <= pages <= 35 else 0)
            )
            natifs_par_domaine[dom].append({
                "domaine": dom,
                "institution_source": d.get("institution_source") or "",
                "institution_emettrice": d.get("institution_emettrice") or "",
                "type_texte": d.get("type_texte") or "",
                "numero_reference": d.get("numero_reference") or "",
                "titre_officiel": d.get("titre_officiel") or "",
                "nombre_pages": pages,
                "chars_non_blancs": non_ws,
                "nb_articles": nb_art,
                "nb_lignes_tabulaires": nb_tab,
                "nb_renvois": nb_renv,
                "nb_definitions": nb_def,
                "familles_suggerees": recommander_familles(nb_art, nb_tab, nb_renv, nb_def),
                "score_richesse": round(richesse, 1),
                "groupe_versions": d.get("groupe_versions") or "",
                "empreinte_sha256": key,
                "chemin_local": d["chemin_local"],
            })
        elif non_ws == 0 and 2 <= pages <= 25:
            ocr_par_domaine[dom].append({
                "domaine": dom,
                "institution_source": d.get("institution_source") or "",
                "institution_emettrice": d.get("institution_emettrice") or "",
                "type_texte": d.get("type_texte") or "",
                "numero_reference": d.get("numero_reference") or "",
                "titre_officiel": d.get("titre_officiel") or "",
                "nombre_pages": pages,
                "taille_octets": d.get("taille_octets") or 0,
                "groupe_versions": d.get("groupe_versions") or "",
                "empreinte_sha256": key,
                "chemin_local": d["chemin_local"],
            })

    # Sélection stratifiée pour natifs : diversité d'institutions + équilibre tableaux / réglementaire
    selection_natifs = []
    groupes_pris = set()
    for dom in sorted(natifs_par_domaine):
        pool = sorted(natifs_par_domaine[dom], key=lambda r: (-r["score_richesse"], r["chemin_local"]))
        pris_dom = []
        inst_vu = defaultdict(int)
        # D'abord jusqu'à 2 documents riches en tableaux par domaine si disponibles
        tab_pool = [r for r in pool if r["nb_lignes_tabulaires"] >= 10]
        for r in tab_pool:
            if len(pris_dom) >= 2:
                break
            g = r["groupe_versions"]
            if g and g in groupes_pris:
                continue
            pris_dom.append(r)
            if g:
                groupes_pris.add(g)
            inst_vu[r["institution_source"]] += 1
        # Puis diversité d'institutions jusqu'à args.par_domaine
        for max_par_inst in (2, 4, 99):
            for r in pool:
                if len(pris_dom) >= args.par_domaine:
                    break
                if r in pris_dom:
                    continue
                g = r["groupe_versions"]
                if g and g in groupes_pris:
                    continue
                if inst_vu[r["institution_source"]] >= max_par_inst:
                    continue
                pris_dom.append(r)
                if g:
                    groupes_pris.add(g)
                inst_vu[r["institution_source"]] += 1
        selection_natifs.extend(pris_dom)

    # Sélection stratifiée pour le slice OCR : couvrir un maximum de domaines et d'institutions
    selection_ocr = []
    groupes_ocr = set()
    inst_ocr = defaultdict(int)
    doms_ocr = sorted(ocr_par_domaine)
    # Tri par nombre de pages idéal (3-12 pages d'abord, puis titre riche)
    for dom in doms_ocr:
        ocr_par_domaine[dom].sort(key=lambda r: (abs(r["nombre_pages"] - 6), r["chemin_local"]))
    round_idx = 0
    while len(selection_ocr) < args.nb_ocr and round_idx < 10:
        ajoute = False
        for dom in doms_ocr:
            if len(selection_ocr) >= args.nb_ocr:
                break
            for r in ocr_par_domaine[dom]:
                if r in selection_ocr:
                    continue
                g = r["groupe_versions"]
                if g and g in groupes_ocr:
                    continue
                if inst_ocr[r["institution_source"]] >= (1 if round_idx < 2 else 3):
                    continue
                selection_ocr.append(r)
                if g:
                    groupes_ocr.add(g)
                inst_ocr[r["institution_source"]] += 1
                ajoute = True
                break
        if not ajoute:
            round_idx += 1
        else:
            round_idx += 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if selection_natifs:
        with (OUT_DIR / "candidats-natifs.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(selection_natifs[0].keys()))
            w.writeheader()
            w.writerows(selection_natifs)
    if selection_ocr:
        with (OUT_DIR / "candidats-ocr.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(selection_ocr[0].keys()))
            w.writeheader()
            w.writerows(selection_ocr)

    # Résumé JSON
    res = {
        "natifs_selectionnes": len(selection_natifs),
        "natifs_par_domaine": {d: sum(1 for r in selection_natifs if r["domaine"] == d) for d in sorted({r["domaine"] for r in selection_natifs})},
        "natifs_riches_en_tableaux": sum(1 for r in selection_natifs if r["nb_lignes_tabulaires"] >= 10),
        "ocr_selectionnes": len(selection_ocr),
        "ocr_par_domaine": {d: sum(1 for r in selection_ocr if r["domaine"] == d) for d in sorted({r["domaine"] for r in selection_ocr})},
        "ocr_pages_totales": sum(r["nombre_pages"] for r in selection_ocr),
    }
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
