"""Vérifie 100 % des ancrages (caractère par caractère / normalisation d'espaces) des propositions
de questions `test-v1` et `test-ocr-v1`, vérifie la disjonction stricte avec le pilote,
calcule les offsets exacts `debut`/`fin` et génère les grilles aveugles `lecteur-a.csv`/`lecteur-b.csv`.
"""
import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT_DIR))

from echantillonner import charger_exclusions
from preparer_grilles import auditer_questions, ecrire_grille


def trouver_span(page_txt: str, extrait: str):
    """Retourne (debut, fin, extrait_exact) dans page_txt, d'abord exact puis insensible aux espaces multiples."""
    pos = page_txt.find(extrait)
    if pos != -1:
        return pos, pos + len(extrait), extrait

    # Normalisation des espaces tout en conservant le mappage vers les positions d'origine
    mots = extrait.split()
    if not mots:
        return None
    pattern = r"\s+".join(re.escape(m) for m in mots)
    m = re.search(pattern, page_txt, re.S)
    if m:
        return m.start(), m.end(), page_txt[m.start() : m.end()]

    # Tolérance apostrophes typographiques / tirets
    def canon(s: str) -> str:
        return s.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-").replace("\u00a0", " ")

    c_page = canon(page_txt)
    c_mots = canon(extrait).split()
    c_pat = r"\s+".join(re.escape(w) for w in c_mots)
    cm = re.search(c_pat, c_page, re.S)
    if cm:
        return cm.start(), cm.end(), page_txt[cm.start() : cm.end()]
    return None


def verifier_lot(items, docs_by_sha, utilises_sha, groupes_exclus, cache: Path, ocr_dir: Path, est_ocr: bool):
    erreurs = []
    verifies = []
    sources_map = {}
    sha_to_code = {}

    for row in items:
        ident = row["id"]
        dec = row["decision"]
        champ_ancrages = "preuves" if dec == "repondre" else "contexte_limite"
        ancrages = row.get(champ_ancrages) or []
        if not ancrages:
            erreurs.append(f"{ident}: aucun ancrage dans {champ_ancrages}")
            continue

        ancrages_ok = []
        for idx, a in enumerate(ancrages, 1):
            sha = a["sha256"]
            if sha not in docs_by_sha:
                erreurs.append(f"{ident}#{idx}: sha256 inconnu du catalogue ({sha})")
                continue
            doc = docs_by_sha[sha]
            if sha in utilises_sha:
                erreurs.append(f"{ident}#{idx}: FUITE — PDF déjà utilisé dans les lots précédents ({doc['chemin_local']})")
                continue
            if doc.get("groupe_versions") and doc["groupe_versions"] in groupes_exclus:
                erreurs.append(f"{ident}#{idx}: FUITE — groupe_versions déjà utilisé ({doc['groupe_versions']})")
                continue

            txt_path = (ocr_dir / f"{sha}.txt") if est_ocr else (cache / f"{sha}.txt")
            if not txt_path.is_file():
                erreurs.append(f"{ident}#{idx}: fichier texte absent ({txt_path})")
                continue
            pages = txt_path.read_text(encoding="utf-8", errors="replace").removesuffix("\f").split("\f")
            pno = int(a["page_pdf"])
            if not (1 <= pno <= len(pages)):
                erreurs.append(f"{ident}#{idx}: page_pdf {pno} hors bornes (1..{len(pages)}) pour {doc['chemin_local']}")
                continue

            span = trouver_span(pages[pno - 1], a["extrait"])
            if span is None:
                # Chercher sur les pages voisines pour aider au diagnostic
                voisines = [
                    vp for vp in range(max(1, pno - 2), min(len(pages), pno + 2) + 1)
                    if vp != pno and trouver_span(pages[vp - 1], a["extrait"]) is not None
                ]
                erreurs.append(
                    f"{ident}#{idx}: extrait introuvable p.{pno} ({doc['chemin_local']}, voisines={voisines}) -> {a['extrait'][:90]!r}"
                )
                continue

            debut, fin, exact = span
            if sha not in sha_to_code:
                code = f"S{len(sha_to_code) + 1:03d}"
                sha_to_code[sha] = code
                sources_map[code] = {
                    "empreinte_sha256": sha,
                    "chemin_local": doc["chemin_local"],
                    "domaine_principal": doc.get("domaine_principal") or "",
                    "titre_officiel": doc.get("titre_officiel") or "",
                    "institution_source": doc.get("institution_source") or "",
                    "institution_emettrice": doc.get("institution_emettrice") or "",
                    "url_source": doc.get("url_source") or "",
                    "ocr": est_ocr,
                }
            ancrages_ok.append({
                "source": sha_to_code[sha],
                "empreinte_sha256": sha,
                "chemin_local": doc["chemin_local"],
                "page_pdf": pno,
                "debut": debut,
                "fin": fin,
                "extrait": exact,
            })

        entree = {
            "id": ident,
            "split": row["split"],
            "famille": row["famille"],
            "domaine": row.get("domaine") or (docs_by_sha[ancrages[0]["sha256"]].get("domaine_principal", "") if ancrages and ancrages[0]["sha256"] in docs_by_sha else ""),
            "decision": dec,
            "question": row["question"].strip(),
            "reponse_provisoire": row["reponse_provisoire"].strip(),
            "repere": row.get("repere", "").strip(),
            "preuves": ancrages_ok if dec == "repondre" else [],
            "contexte_limite": ancrages_ok if dec == "insuffisant" else [],
            "element_manquant": (row.get("element_manquant") or "").strip(),
            "statut_validation": "proposition_a_relire",
        }
        verifies.append(entree)

    return verifies, sources_map, erreurs


def ecrire_lot(dest: Path, items, sources_map, seed: int = 17):
    import random

    dest.mkdir(parents=True, exist_ok=True)
    # 1. questions.csv (pour le coordinateur)
    with (dest / "questions.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "famille", "domaine", "question"])
        for r in items:
            w.writerow([r["id"], r["famille"], r["domaine"], r["question"]])

    # 2. coordinateur-reperes.jsonl + sources.json (réservé au coordinateur, NE PAS remettre aux lecteurs A/B)
    (dest / "coordinateur-reperes.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in items) + "\n",
        encoding="utf-8",
    )
    (dest / "sources.json").write_text(
        json.dumps(sources_map, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # 3. Grilles strictement aveugles pour les relecteurs A et B (ordre mélangé, sans famille ni réponse)
    relecture = dest / "relecture"
    relecture.mkdir(parents=True, exist_ok=True)
    ordre = list(items)
    random.Random(seed).shuffle(ordre)
    ecrire_grille(relecture / "lecteur-a.csv", ordre)
    ecrire_grille(relecture / "lecteur-b.csv", ordre)

    # 4. Empreinte SHA-256 des questions et grilles aveugles
    empreintes = []
    for rel in ("questions.csv", "relecture/lecteur-a.csv", "relecture/lecteur-b.csv"):
        h = hashlib.sha256((dest / rel).read_bytes()).hexdigest()
        empreintes.append(f"{h}  {rel}")
    (dest / "empreintes-questions.sha256").write_text("\n".join(empreintes) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("entrees", type=Path, nargs="+", help="Fichier(s) JSON contenant les questions proposées.")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dira/recherche")
    parser.add_argument("--ocr-dir", type=Path, default=OUT_DIR / "ocr-textes")
    parser.add_argument("--ecrire", action="store_true", help="Écrire les lots validés dans test-v1/ et test-ocr-v1/.")
    args = parser.parse_args()

    docs = [json.loads(l) for l in (ROOT / "metadata/documents.jsonl").read_text(encoding="utf-8").splitlines()]
    docs_by_sha = {d["empreinte_sha256"]: d for d in docs}
    utilises_sha, groupes_exclus, _ = charger_exclusions(docs)

    tous = []
    for p in args.entrees:
        tous.extend(json.loads(p.read_text(encoding="utf-8")))

    natifs = [x for x in tous if x.get("split") == "test-v1"]
    ocrs = [x for x in tous if x.get("split") == "test-ocr-v1"]

    v_nat, s_nat, e_nat = verifier_lot(natifs, docs_by_sha, utilises_sha, groupes_exclus, args.cache, args.ocr_dir, False)
    v_ocr, s_ocr, e_ocr = verifier_lot(ocrs, docs_by_sha, utilises_sha, groupes_exclus, args.cache, args.ocr_dir, True)

    bilan = {
        "test_v1": {
            "total": len(v_nat),
            "pdfs_distincts": len(s_nat),
            "domaines": dict(sorted(Counter(r["domaine"] for r in v_nat).items())),
            "familles": dict(sorted(Counter(r["famille"] for r in v_nat).items())),
            "anti_biais": auditer_questions(v_nat),
            "erreurs_ancrage": e_nat,
        },
        "test_ocr_v1": {
            "total": len(v_ocr),
            "pdfs_distincts": len(s_ocr),
            "domaines": dict(sorted(Counter(r["domaine"] for r in v_ocr).items())),
            "familles": dict(sorted(Counter(r["famille"] for r in v_ocr).items())),
            "anti_biais": auditer_questions(v_ocr),
            "erreurs_ancrage": e_ocr,
        },
    }
    print(json.dumps(bilan, ensure_ascii=False, indent=2))

    if e_nat or e_ocr or bilan["test_v1"]["anti_biais"]["alertes"] or bilan["test_ocr_v1"]["anti_biais"]["alertes"]:
        raise SystemExit(1)

    if args.ecrire:
        if v_nat:
            ecrire_lot(OUT_DIR / "test-v1", v_nat, s_nat, seed=17)
        if v_ocr:
            ecrire_lot(OUT_DIR / "test-ocr-v1", v_ocr, s_ocr, seed=17)
        print("Lots test-v1 et test-ocr-v1 générés avec succès (0 erreur d'ancrage, 0 alerte anti-biais).")


if __name__ == "__main__":
    main()
