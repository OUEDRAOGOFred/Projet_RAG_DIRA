"""Prépare le kit opérationnel de Phase 3 (Validation humaine & Double annotation)
pour le benchmark Dira v2 (`test-v1` = 100 Q. + `test-ocr-v1` = 25 Q. = 125 Q.).

Génère le protocole pragmatique recommandé (Option 2) dans `research/benchmark-v2/relecture-iaa-50/` :
- 50 questions stratifiées (40 `test-v1` = 8 x 5 familles + 10 `test-ocr-v1` = 2 x 5 familles)
  en DOUBLE ANNOTATION INDÉPENDANTE À L'AVEUGLE (`lecteur-a.csv` & `lecteur-b.csv`,
  sans colonne `famille`, ordre mélangé avec graine fixe) pour publier Cohen's kappa,
  accord document/page (Jaccard) et Token-F1 avant arbitrage.
- 75 questions restantes réparties équitablement en 3 feuilles de vérification humaine
  (`verif-simple-coauteur-1.csv`, `verif-simple-coauteur-2.csv`, `verif-simple-coauteur-3.csv` :
  25 Q. chacun) pour garantir que 100 % des 125 questions sont vérifiées par un humain
  contre le PDF original avant le gel cryptographique.

Conserve intacts les dossiers complets Option 3 (`test-v1/relecture/` et `test-ocr-v1/relecture/`)
si les co-auteurs préfèrent la double annotation sur 125/125 questions.
"""
import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent


def charger_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def echantillonner_stratifie(rows, par_famille_cible: int, rng: random.Random):
    """Sélectionne `par_famille_cible` questions par famille en maximisant la diversité de domaines et de PDF."""
    groupes = defaultdict(list)
    for r in rows:
        groupes[r["famille"]].append(r)

    choisis = []
    for fam in sorted(groupes):
        pool = list(groupes[fam])
        rng.shuffle(pool)
        # Trier pour étaler sur le maximum de domaines puis PDFs
        par_dom = defaultdict(list)
        for item in pool:
            par_dom[item["domaine"]].append(item)
        doms = sorted(par_dom)
        rng.shuffle(doms)
        sel = []
        while len(sel) < par_famille_cible and any(par_dom.values()):
            for d in doms:
                if par_dom[d] and len(sel) < par_famille_cible:
                    sel.append(par_dom[d].pop(0))
        if len(sel) != par_famille_cible:
            raise ValueError(f"Famille {fam}: attendu {par_famille_cible}, obtenu {len(sel)}")
        choisis.extend(sel)
    return choisis


def formater_preuves(row):
    ancs = row.get("preuves") or row.get("contexte_limite") or []
    parts = []
    extraits = []
    for a in ancs:
        nom = Path(a["chemin_local"]).name
        parts.append(f"{nom} p.{a['page_pdf']}")
        extraits.append(" ".join((a.get("extrait") or "").split()))
    return " ; ".join(parts), " | ".join(extraits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sortie", type=Path, default=BENCH_DIR / "relecture-iaa-50")
    parser.add_argument("--seed", type=int, default=17)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    natif = charger_jsonl(BENCH_DIR / "test-v1/coordinateur-reperes.jsonl")
    ocr = charger_jsonl(BENCH_DIR / "test-ocr-v1/coordinateur-reperes.jsonl")

    iaa_natif = echantillonner_stratifie(natif, 8, rng)   # 40 Q. (8 x 5 familles)
    iaa_ocr = echantillonner_stratifie(ocr, 2, rng)       # 10 Q. (2 x 5 familles)
    iaa_all = iaa_natif + iaa_ocr
    iaa_ids = {r["id"] for r in iaa_all}

    # Ordre aveugle mélangé pour les deux annotateurs (aucune fuite de famille/split/corrigé)
    ordre_iaa = list(iaa_all)
    rng.shuffle(ordre_iaa)

    args.sortie.mkdir(parents=True, exist_ok=True)
    cols_aveugles = ["id", "question", "decision", "reponse", "preuves", "extrait", "element_manquant", "note"]
    for nom in ("lecteur-a.csv", "lecteur-b.csv"):
        with (args.sortie / nom).open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols_aveugles)
            for r in ordre_iaa:
                w.writerow([r["id"], r["question"], "", "", "", "", "", ""])

    # Les 75 questions restantes (60 natif + 15 OCR) réparties 25 / 25 / 25
    reste = [r for r in (natif + ocr) if r["id"] not in iaa_ids]
    assert len(reste) == 75, f"Attendu 75 restantes, obtenu {len(reste)}"
    # Regrouper par famille puis distribuer en round-robin pour que chaque co-auteur ait le même équilibre
    reste_trie = sorted(reste, key=lambda r: (r["split"], r["famille"], r["domaine"], r["id"]))
    lots = [[], [], []]
    for i, r in enumerate(reste_trie):
        lots[i % 3].append(r)

    cols_verif = [
        "id", "split", "domaine", "famille", "question",
        "decision_proposee", "reponse_proposee", "preuves_proposees",
        "extrait_propose", "element_manquant_propose",
        "verdict_humain", "decision_corrigee", "reponse_corrigee",
        "preuves_corrigees", "element_manquant_corrige", "commentaire_verificateur",
    ]
    for idx, lot in enumerate(lots, 1):
        with (args.sortie / f"verif-simple-coauteur-{idx}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols_verif)
            for r in lot:
                prv_s, ext_s = formater_preuves(r)
                w.writerow([
                    r["id"], r["split"], r["domaine"], r["famille"], r["question"],
                    r["decision"], r["reponse_provisoire"], prv_s, ext_s, r.get("element_manquant", ""),
                    "", "", "", "", "", "",
                ])

    manifeste = {
        "seed": args.seed,
        "iaa_aveugle": {
            "total": len(iaa_all),
            "par_split": dict(Counter(r["split"] for r in iaa_all)),
            "par_famille": dict(Counter(r["famille"] for r in iaa_all)),
            "domaines_couverts": len(set(r["domaine"] for r in iaa_all)),
            "ids": [r["id"] for r in ordre_iaa],
        },
        "verification_simple_75": {
            "total": len(reste),
            "par_coauteur": [len(l) for l in lots],
            "par_split": dict(Counter(r["split"] for r in reste)),
            "par_famille": dict(Counter(r["famille"] for r in reste)),
        },
    }
    (args.sortie / "manifeste-repartition.json").write_text(
        json.dumps(manifeste, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifeste, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
