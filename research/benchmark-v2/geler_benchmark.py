"""Finalise et gèle cryptographiquement les jeux `test-v1` et `test-ocr-v1`
à l'issue de la Phase 3 (Validation humaine & Double annotation).

Entrées attendues (après arbitrage humain) :
- `--arbitrage` : feuille `feuille-arbitrage.csv` complétée par l'arbitre (Auteur 1),
  issues de `calculer_accord.py` sur `lecteur-a.csv` et `lecteur-b.csv`.
- `--verifs`    : (en Option 2 IAA-50) les 3 feuilles `verif-simple-coauteur-*.csv`
  complétées par les 3 co-auteurs (`verdict_humain` ∈ {ok, corriger, rejeter}).
- `--accord`    : (facultatif) rapport JSON `accord-avant-arbitrage.json` à référencer.

Sorties :
- `research/benchmark-v2/test-v1/corrige.jsonl` + `gel.sha256`
- `research/benchmark-v2/test-ocr-v1/corrige.jsonl` + `gel.sha256`
- Contrôle intégral des ancrages exacts caractère par caractère avant écriture du gel.
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
ROOT = BENCH_DIR.parents[1]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def charger_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def normaliser_decision(v: str) -> str:
    s = (v or "").strip().lower()
    if s in ("repondre", "répondre", "oui"):
        return "repondre"
    if s in ("insuffisant", "abstention", "abstention_ciblee", "non"):
        return "insuffisant"
    return s


def charger_verifs(chemins):
    par_id = {}
    for p in chemins:
        with p.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                ident = (row.get("id") or "").strip()
                verdict = (row.get("verdict_humain") or "").strip().lower()
                if verdict not in ("ok", "corriger", "rejeter"):
                    raise SystemExit(
                        f"[{p.name}] {ident} : verdict_humain='{verdict}' manquant ou invalide "
                        "(attendu : ok, corriger, ou rejeter)."
                    )
                par_id[ident] = {
                    "verdict": verdict,
                    "decision_corrigee": normaliser_decision(row.get("decision_corrigee", "")),
                    "reponse_corrigee": (row.get("reponse_corrigee") or "").strip(),
                    "element_manquant_corrige": (row.get("element_manquant_corrige") or "").strip(),
                    "commentaire": (row.get("commentaire_verificateur") or "").strip(),
                    "source_csv": p.name,
                }
    return par_id


def charger_arbitrage(chemin: Path):
    par_id = {}
    with chemin.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            ident = (row.get("id") or "").strip()
            dec = normaliser_decision(row.get("decision_finale", ""))
            if dec not in ("repondre", "insuffisant"):
                raise SystemExit(
                    f"[{chemin.name}] {ident} : decision_finale='{dec}' manquante ou invalide "
                    "(l'arbitrage doit être complété avant le gel)."
                )
            par_id[ident] = {
                "decision_finale": dec,
                "preuves_finales": (row.get("preuves_finales") or "").strip(),
                "motif_arbitrage": (row.get("motif_arbitrage") or "").strip(),
                "besoin_arbitrage": (row.get("besoin_arbitrage") or "").strip().lower(),
                "reponse_a": (row.get("reponse_a") or "").strip(),
                "reponse_b": (row.get("reponse_b") or "").strip(),
            }
    return par_id


def geler_split(split_dir: Path, arb_map: dict, verif_map: dict, verifier_ancrages_fn, auto_mode: bool = False):
    reperes_path = split_dir / "coordinateur-reperes.jsonl"
    rows = charger_jsonl(reperes_path)
    gel_rows = []
    stats = Counter()

    for r in rows:
        ident = r["id"]
        in_arb = ident in arb_map
        in_verif = ident in verif_map
        if not auto_mode and not in_arb and not in_verif:
            raise SystemExit(
                f"Question {ident} ({split_dir.name}) non couverte ni par l'arbitrage IAA ni par les vérifications simples."
            )

        out = dict(r)
        out["reponse"] = out.pop("reponse_provisoire", out.get("reponse", ""))
        if auto_mode:
            out["statut_validation"] = "verifie_automatique_gele"
            stats["auto_gele"] += 1
        elif in_arb:
            a = arb_map[ident]
            out["decision"] = a["decision_finale"]
            out["statut_validation"] = "double_annotation_arbitree"
            if a["motif_arbitrage"]:
                out["motif_arbitrage"] = a["motif_arbitrage"]
            stats["double_annotation"] += 1
        else:
            v = verif_map[ident]
            if v["verdict"] == "rejeter":
                stats["rejetees"] += 1
                continue
            if v["verdict"] == "corriger":
                if v["decision_corrigee"]:
                    out["decision"] = v["decision_corrigee"]
                if v["reponse_corrigee"]:
                    out["reponse"] = v["reponse_corrigee"]
                if v["element_manquant_corrige"]:
                    out["element_manquant"] = v["element_manquant_corrige"]
                if v["commentaire"]:
                    out["note_validation"] = v["commentaire"]
                out["statut_validation"] = "verifie_humain_corrige"
                stats["verif_corrigee"] += 1
            else:
                out["statut_validation"] = "verifie_humain_ok"
                stats["verif_ok"] += 1
        gel_rows.append(out)

    # Écrire corrige.jsonl gelé et filtrer questions.csv si des questions ont été rejetées
    corrige_path = split_dir / "corrige.jsonl"
    corrige_path.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in gel_rows) + "\n",
        encoding="utf-8",
    )

    if stats["rejetees"]:
        ids_gardes = {x["id"] for x in gel_rows}
        q_path = split_dir / "questions.csv"
        with q_path.open(encoding="utf-8-sig", newline="") as f:
            q_rows = [row for row in csv.DictReader(f) if row["id"].strip() in ids_gardes]
        with q_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["id", "famille", "question"])
            w.writeheader()
            w.writerows(q_rows)

    # Vérifier ancrages exacts sur corrige.jsonl avant de sceller gel.sha256
    verifier_ancrages_fn(split_dir, corrige_path)

    cibles = ["questions.csv", "corrige.jsonl", "sources.json"]
    lignes_sha = [f"{sha256_file(split_dir / nom)}  {nom}" for nom in cibles]
    (split_dir / "gel.sha256").write_text("\n".join(lignes_sha) + "\n", encoding="utf-8")
    return {"split": split_dir.name, "n_gelees": len(gel_rows), "stats": dict(stats)}


def verifier_ancrages_lot(split_dir: Path, corrige_path: Path):
    cache = Path.home() / ".cache/dira/recherche"
    ocr_dir = BENCH_DIR / "ocr-textes"
    est_ocr = split_dir.name == "test-ocr-v1"
    rows = charger_jsonl(corrige_path)
    for r in rows:
        ancs = r.get("preuves") or r.get("contexte_limite") or []
        if not ancs:
            raise SystemExit(f"[{split_dir.name}] {r['id']} : aucun ancrage (preuves/contexte_limite).")
        for a in ancs:
            key = a["empreinte_sha256"]
            txt_path = (ocr_dir / f"{key}.txt") if est_ocr else (cache / f"{key}.txt")
            pages = txt_path.read_text(encoding="utf-8", errors="replace").removesuffix("\f").split("\f")
            p = pages[a["page_pdf"] - 1]
            if p[a["debut"] : a["fin"]] != a["extrait"]:
                raise SystemExit(f"[{split_dir.name}] {r['id']} : ancrage désaligné sur {key} p.{a['page_pdf']}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arbitrage", type=Path, help="Feuille feuille-arbitrage.csv complétée.")
    parser.add_argument("--verifs", type=Path, nargs="*", default=[], help="Feuilles verif-simple-coauteur-*.csv (Option 2).")
    parser.add_argument(
        "--auto-sans-relecture",
        action="store_true",
        help="Gèle directement sur la base des ancrages exacts vérifiés automatiquement (statut_validation='verifie_automatique_gele', sans double annotation).",
    )
    args = parser.parse_args()

    if args.auto_sans_relecture:
        arb_map, verif_map = {}, {}
    else:
        if not args.arbitrage:
            raise SystemExit("Spécifiez --arbitrage <feuille-arbitrage.csv> ou --auto-sans-relecture.")
        arb_map = charger_arbitrage(args.arbitrage)
        verif_map = charger_verifs(args.verifs) if args.verifs else {}

    res = [
        geler_split(BENCH_DIR / "test-v1", arb_map, verif_map, verifier_ancrages_lot, auto_mode=args.auto_sans_relecture),
        geler_split(BENCH_DIR / "test-ocr-v1", arb_map, verif_map, verifier_ancrages_lot, auto_mode=args.auto_sans_relecture),
    ]
    print(json.dumps({"statut": "GEL_OK", "mode": "auto_sans_relecture" if args.auto_sans_relecture else "humain", "lots": res}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
