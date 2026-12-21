"""Calcule l'accord inter-annotateurs (Cohen's kappa, accord documentaire, F1/IoU sur extraits)
et génère une feuille d'arbitrage pour le 3e co-auteur.

Compatible avec les grilles `lecteur-a.csv` / `lecteur-b.csv` du pilote (`pilote-fr-v1/relecture/`)
ainsi qu'avec les grilles enrichies du benchmark `benchmark-v2/`.
"""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

CHAMPS_MIN = ("decision", "reponse", "preuves", "element_manquant")
MOT_RE = re.compile(r"[^\W_]+", re.UNICODE)
DOC_PAGE_RE = re.compile(r"([A-Za-z0-9_.\-/]+)\s*(?:p\.?\s*(\d+)|#page=(\d+))?", re.I)


def normaliser_decision(val: str) -> str:
    v = (val or "").strip().lower()
    if v in ("repondre", "répondre", "answerable", "oui"):
        return "repondre"
    if v in ("insuffisant", "abstention", "abstention_ciblee", "unanswerable", "non"):
        return "insuffisant"
    return v


def tokens(texte: str) -> Counter:
    return Counter(MOT_RE.findall((texte or "").lower()))


def token_f1(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta and not tb:
        return 1.0
    if not ta or not tb:
        return 0.0
    commun = sum((ta & tb).values())
    if commun == 0:
        return 0.0
    prec = commun / sum(tb.values())
    rec = commun / sum(ta.values())
    return 2 * prec * rec / (prec + rec)


def token_jaccard(a: str, b: str) -> float:
    sa, sb = set(tokens(a)), set(tokens(b))
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def extraire_references_preuves(champ: str):
    """Extrait un ensemble normalisé de références documentaires/pages à partir du champ preuves."""
    morceaux = [m.strip() for m in re.split(r"[;\n|]+", champ or "") if m.strip()]
    docs = set()
    doc_pages = set()
    for m in morceaux:
        # Cherche des couples (identifiant_ou_fichier, page)
        for token in re.split(r"\s*,\s*(?=[A-Za-z0-9_./-]+\s*(?:p\.|#page=))", m):
            match = re.search(r"([A-Za-z0-9_./-]{3,})(?:[^0-9]{1,12}(?:p\.?\s*|page\s*|#page=)(\d+))?", token, re.I)
            if match:
                doc = Path(match.group(1)).name.lower()
                page = match.group(2)
                docs.add(doc)
                if page:
                    doc_pages.add((doc, int(page)))
    return docs, doc_pages


def cohen_kappa(labels_a, labels_b):
    """Calcule le kappa de Cohen et l'accord observé sur deux listes alignées."""
    n = len(labels_a)
    if n == 0:
        return {"n": 0, "accord_observe": None, "kappa": None, "matrice": {}}
    classes = sorted(set(labels_a) | set(labels_b))
    ca = Counter(labels_a)
    cb = Counter(labels_b)
    po = sum(1 for x, y in zip(labels_a, labels_b) if x == y) / n
    pe = sum((ca[c] / n) * (cb[c] / n) for c in classes)
    kappa = 1.0 if pe == 1.0 else (po - pe) / (1.0 - pe)
    matrice = Counter(zip(labels_a, labels_b))
    return {
        "n": n,
        "accord_observe": round(po, 4),
        "accord_hasard": round(pe, 4),
        "kappa": round(kappa, 4),
        "matrice": {f"{k[0]}__{k[1]}": v for k, v in sorted(matrice.items())},
    }


def charger_grille(chemin: Path):
    with chemin.open(encoding="utf-8-sig", newline="") as f:
        lecteur = csv.DictReader(f)
        champs = set(lecteur.fieldnames or [])
        if not {"id", "question", *CHAMPS_MIN}.issubset(champs):
            raise ValueError(f"{chemin} : colonnes requises manquantes ({CHAMPS_MIN})")
        lignes = {}
        incompletes = []
        for row in lecteur:
            ident = (row["id"] or "").strip()
            dec = normaliser_decision(row["decision"])
            rep = (row["reponse"] or "").strip()
            prv = (row["preuves"] or "").strip()
            manq = (row["element_manquant"] or "").strip()
            if dec not in ("repondre", "insuffisant") or not prv or (dec == "repondre" and not rep) or (dec == "insuffisant" and not manq):
                incompletes.append(ident)
            lignes[ident] = {
                "id": ident,
                "question": (row["question"] or "").strip(),
                "decision": dec,
                "reponse": rep,
                "preuves": prv,
                "extrait": (row.get("extrait") or "").strip(),
                "element_manquant": manq,
                "note": (row.get("note") or "").strip(),
            }
    return lignes, incompletes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lecteur_a", type=Path, help="Grille CSV remplie par le relecteur A.")
    parser.add_argument("lecteur_b", type=Path, help="Grille CSV remplie par le relecteur B.")
    parser.add_argument("--sortie-json", type=Path, help="Chemin du rapport JSON d'accord.")
    parser.add_argument("--arbitrage-csv", type=Path, help="Feuille CSV d'arbitrage pour le 3e co-auteur.")
    parser.add_argument("--autoriser-partiel", action="store_true", help="Calculer sur les lignes remplies des deux côtés.")
    args = parser.parse_args()

    a, inc_a = charger_grille(args.lecteur_a)
    b, inc_b = charger_grille(args.lecteur_b)
    if a.keys() != b.keys():
        raise SystemExit(f"Identifiants différents entre {args.lecteur_a} et {args.lecteur_b}.")
    if (inc_a or inc_b) and not args.autoriser_partiel:
        raise SystemExit(
            f"Grilles incomplètes : A={len(inc_a)} vide(s)/invalide(s), B={len(inc_b)} vide(s)/invalide(s). "
            "Complétez les deux grilles ou utilisez --autoriser-partiel."
        )

    ids = [i for i in a if i not in set(inc_a) and i not in set(inc_b)]
    if not ids:
        raise SystemExit("Aucune question annotée des deux côtés.")

    dec_a = [a[i]["decision"] for i in ids]
    dec_b = [b[i]["decision"] for i in ids]
    stats_dec = cohen_kappa(dec_a, dec_b)

    doc_exacts = []
    doc_jaccards = []
    page_jaccards = []
    extrait_f1s = []
    reponse_f1s = []
    desaccords = []

    lignes_arbitrage = []
    for i in ids:
        ra, rb = a[i], b[i]
        accord_dec = ra["decision"] == rb["decision"]
        da, pa = extraire_references_preuves(ra["preuves"])
        db, pb = extraire_references_preuves(rb["preuves"])
        doc_exact = int(da == db and bool(da))
        doc_j = (len(da & db) / len(da | db)) if (da | db) else 0.0
        page_j = (len(pa & pb) / len(pa | pb)) if (pa | pb) else (1.0 if not pa and not pb else 0.0)
        ex_f1 = token_f1(ra["extrait"] or ra["preuves"], rb["extrait"] or rb["preuves"])
        rep_f1 = token_f1(ra["reponse"], rb["reponse"])

        doc_exacts.append(doc_exact)
        doc_jaccards.append(doc_j)
        page_jaccards.append(page_j)
        extrait_f1s.append(ex_f1)
        reponse_f1s.append(rep_f1)

        besoin_arbitrage = (not accord_dec) or (doc_j < 1.0) or (pa and pb and page_j < 1.0)
        if besoin_arbitrage:
            desaccords.append(i)

        lignes_arbitrage.append({
            "id": i,
            "question": ra["question"],
            "accord_decision": "oui" if accord_dec else "non",
            "doc_jaccard": round(doc_j, 3),
            "page_jaccard": round(page_j, 3),
            "extrait_token_f1": round(ex_f1, 3),
            "besoin_arbitrage": "oui" if besoin_arbitrage else "non",
            "decision_a": ra["decision"],
            "decision_b": rb["decision"],
            "preuves_a": ra["preuves"],
            "preuves_b": rb["preuves"],
            "extrait_a": ra["extrait"],
            "extrait_b": rb["extrait"],
            "reponse_a": ra["reponse"],
            "reponse_b": rb["reponse"],
            "element_manquant_a": ra["element_manquant"],
            "element_manquant_b": rb["element_manquant"],
            "decision_finale": ra["decision"] if not besoin_arbitrage else "",
            "preuves_finales": ra["preuves"] if not besoin_arbitrage else "",
            "motif_arbitrage": "",
        })

    rapport = {
        "n_evaluees": len(ids),
        "n_total_grille": len(a),
        "decision": stats_dec,
        "preuves": {
            "accord_document_exact": round(sum(doc_exacts) / len(ids), 4),
            "jaccard_document_moyen": round(sum(doc_jaccards) / len(ids), 4),
            "jaccard_document_page_moyen": round(sum(page_jaccards) / len(ids), 4),
            "token_f1_extraits_moyen": round(sum(extrait_f1s) / len(ids), 4),
            "token_f1_reponses_moyen": round(sum(reponse_f1s) / len(ids), 4),
        },
        "n_cas_a_arbitrer": len(desaccords),
        "ids_a_arbitrer": desaccords,
    }

    if args.sortie_json:
        args.sortie_json.parent.mkdir(parents=True, exist_ok=True)
        args.sortie_json.write_text(json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.arbitrage_csv:
        args.arbitrage_csv.parent.mkdir(parents=True, exist_ok=True)
        with args.arbitrage_csv.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(lignes_arbitrage[0].keys()))
            w.writeheader()
            w.writerows(lignes_arbitrage)

    print(json.dumps(rapport, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
