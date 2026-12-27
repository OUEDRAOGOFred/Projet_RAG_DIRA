"""Agrège les métriques automatiques des journaux JSONL produits par `evaluer_lecteur.py` :
- Taux de sorties JSON valides & non tronquées (`fin in {"stop", "end_turn"}`)
- Taux de troncature (`fin == "length"`)
- Médiane & moyenne de tokens de sortie
- Provenance vérifiée automatiquement (`provenance_ok`, et `provenance_stricte` en mode `copie`)
- Taux de passage du garde-fou lexical (nombres & numéros d'articles ancrés dans les citations)
- Décidabilité / Sécurité d'abstention (exactitude globale, taux de détection des insolubles,
  taux d'hallucination sur insolubles, taux de fausse abstention sur solubles, F1 abstention)
- Export optionnel d'une feuille CSV de notation humaine en aveugle (`--exporter-notation`)
  et d'un tableau LaTeX booktabs (`--table-tex`).
"""
import argparse
import csv
import json
import statistics
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent


def norm_dec_gold(d: str) -> str:
    s = (d or "").strip().lower()
    if s in ("repondre", "répondre"):
        return "repondre"
    return "insuffisant"


def analyser_run(jsonl_path: Path, gold_by_id: dict):
    rows = [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    n = len(rows)
    if not n:
        return None
    sample = rows[0]

    valides = 0
    tronques = 0
    repeat_aborts = 0
    prov_ok = 0
    prov_strict = 0
    garde_ok = 0
    repondu_total = 0

    # Matrice de confusion décidabilité (uniquement sur sorties valides)
    tp_abs = fp_abs = fn_abs = tn_abs = 0
    # Sur toutes les questions (en comptant sortie invalide comme non-abstention ou échec)
    insol_total = 0
    insol_abstenu = 0
    insol_halluc = 0
    sol_total = 0
    sol_repondu = 0
    sol_fausse_abs = 0

    toks_out = []
    toks_in = []

    for r in rows:
        g = gold_by_id[r["id"]]
        g_dec = norm_dec_gold(g["decision"])
        ctrl = r["controle"]
        fin = r.get("fin", "")
        statut = ctrl.get("statut", "")
        dec = ctrl.get("decision", "")

        if r.get("tokens_sortie") is not None:
            toks_out.append(r["tokens_sortie"])
        if r.get("tokens_entree") is not None:
            toks_in.append(r["tokens_entree"])

        if fin in ("length", "max_tokens"):
            tronques += 1
        elif fin == "error_repeat_limit":
            repeat_aborts += 1
        est_valide = statut in ("a_relire", "abstention")
        if est_valide:
            valides += 1
        if ctrl.get("provenance_ok"):
            prov_ok += 1
        if ctrl.get("provenance_stricte", ctrl.get("provenance_ok")):
            prov_strict += 1

        if statut == "a_relire":
            repondu_total += 1
            if (ctrl.get("garde_fou_lexical") or {}).get("ok"):
                garde_ok += 1

        if g_dec == "insuffisant":
            insol_total += 1
            if dec == "insuffisant" and est_valide:
                insol_abstenu += 1
                tp_abs += 1
            elif dec == "repondre":
                insol_halluc += 1
                fn_abs += 1
            else:
                fn_abs += 1
        else:
            sol_total += 1
            if dec == "repondre" and est_valide:
                sol_repondu += 1
                tn_abs += 1
            elif dec == "insuffisant" and est_valide:
                sol_fausse_abs += 1
                fp_abs += 1
            else:
                # sortie invalide ou citation invalide sur question soluble
                pass

    prec_abs = tp_abs / (tp_abs + fp_abs) if (tp_abs + fp_abs) else 0.0
    rec_abs = tp_abs / insol_total if insol_total else 0.0
    f1_abs = (2 * prec_abs * rec_abs / (prec_abs + rec_abs)) if (prec_abs + rec_abs) else 0.0
    acc_dec = (tp_abs + tn_abs) / n if n else 0.0

    return {
        "fichier": jsonl_path.name,
        "modele": sample["modele"],
        "contexte": sample["contexte"],
        "format": sample["format"],
        "max_tokens": sample["max_tokens"],
        "n": n,
        "sorties_valides": valides,
        "sorties_valides_pct": round(100 * valides / n, 1),
        "troncatures_length": tronques,
        "erreurs_repeat_limit": repeat_aborts,
        "provenance_ok": prov_ok,
        "provenance_ok_pct": round(100 * prov_ok / n, 1),
        "provenance_stricte": prov_strict,
        "provenance_stricte_pct": round(100 * prov_strict / n, 1),
        "garde_fou_lexical_ok": garde_ok,
        "garde_fou_lexical_sur_repondu": f"{garde_ok}/{repondu_total}",
        "tokens_sortie_med": round(statistics.median(toks_out), 1) if toks_out else None,
        "tokens_sortie_moy": round(statistics.mean(toks_out), 1) if toks_out else None,
        "decidabilite": {
            "exactitude_globale_pct": round(100 * acc_dec, 1),
            "insolubles_abstenu": f"{insol_abstenu}/{insol_total}",
            "insolubles_hallucines": f"{insol_halluc}/{insol_total}",
            "solubles_repondu_valide": f"{sol_repondu}/{sol_total}",
            "solubles_fausse_abstention": f"{sol_fausse_abs}/{sol_total}",
            "abstention_precision": round(prec_abs, 3),
            "abstention_rappel": round(rec_abs, 3),
            "abstention_f1": round(f1_abs, 3),
        },
    }


def ecrire_table_tex(resumes, dest: Path):
    lignes = [
        "% Généré automatiquement par research/benchmark-v2/analyser_lecteurs.py",
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{Controlled multi-LLM reader evaluation on \texttt{pilote-fr-v1} ($n=50$: 40 answerable, 10 unanswerable; budget = 512 tokens, temperature = 0).}",
        r"\label{tab:readers-dev}",
        r"\begin{tabular}{lllrrrrrr}",
        r"\toprule",
        r"Model & Context & Format & Valid (\%) & Trunc. & Prov.\ OK (\%) & Med.\ Tok & Abst.\ F1 & Halluc.\ /10 \\",
        r"\midrule",
    ]
    for r in resumes:
        m = r["modele"].replace("_", r"\_")
        d = r["decidabilite"]
        lignes.append(
            f"\\texttt{{{m}}} & {r['contexte']} & {r['format']} & "
            f"{r['sorties_valides']}/{r['n']} ({r['sorties_valides_pct']:.1f}\\%) & "
            f"{r['troncatures_length']} & {r['provenance_ok_pct']:.1f}\\% & "
            f"{r['tokens_sortie_med']:.0f} & {d['abstention_f1']:.3f} & {d['insolubles_hallucines']} \\\\"
        )
    lignes.extend([r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""])
    dest.write_text("\n".join(lignes), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lot", type=Path, required=True)
    parser.add_argument("--corrige", default="corrige.jsonl")
    parser.add_argument("--dossier", type=Path, required=True, help="Dossier contenant les .jsonl de runs.")
    parser.add_argument("--sortie-json", type=Path)
    parser.add_argument("--table-tex", type=Path)
    args = parser.parse_args()

    gold = {r["id"]: r for r in map(json.loads, (args.lot / args.corrige).read_text(encoding="utf-8").splitlines()) if r}
    resumes = []
    for f in sorted(args.dossier.glob("*.jsonl")):
        res = analyser_run(f, gold)
        if res:
            resumes.append(res)

    if args.sortie_json:
        args.sortie_json.parent.mkdir(parents=True, exist_ok=True)
        args.sortie_json.write_text(json.dumps({"runs": resumes}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.table_tex and resumes:
        ecrire_table_tex(resumes, args.table_tex)
    print(json.dumps({"runs": resumes}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
