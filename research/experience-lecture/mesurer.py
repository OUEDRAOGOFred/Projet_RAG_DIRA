"""Mesure les décisions et la couverture des extraits par les citations du lecteur."""
import argparse
import csv
import json
import sys
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER.parent / "experience-bm25"))
from fusion import PILOTE, RANGS, mesurer, positions
from comparer import lire


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reponses",type=Path)
    parser.add_argument("sortie",type=Path)
    args=parser.parse_args()
    gold={r["id"]:r for r in lire(PILOTE/"corrige.jsonl")}
    sources=json.loads((PILOTE/"sources.json").read_text())
    offsets=positions(sources)
    with (DOSSIER.parent/"experience-bm25/fusion.csv").open() as f:
        fusion={r["id"]:r for r in csv.DictReader(f)}
    rows=lire(args.reponses)
    if len(rows)!=len(gold) or {r["id"] for r in rows}!=gold.keys():
        raise ValueError("Il faut exactement une réponse par question.")
    with args.sortie.open("w",newline="") as f:
        w=csv.writer(f)
        w.writerow(["id","attendu","decision","fusion_complete","citations_completes","rangs_cites","reponse"])
        for row in rows:
            key=row["id"]
            observed = row["sortie"] if isinstance(row["sortie"], dict) else {}
            answerable=bool(gold[key]["preuves"])
            ranks=observed.get("citations")
            decision=observed.get("decision")
            valid=(row["fin"]=="stop" and decision in ("repondre","insuffisant")
                   and isinstance(observed.get("reponse"),str) and bool(observed["reponse"].strip())
                   and isinstance(ranks,list)
                   and all(type(r) is int and 1<=r<=5 for r in ranks))
            hits=json.loads(fusion[key][RANGS])
            cited=[hits[r-1] for r in ranks] if valid else []
            complete=mesurer(gold[key],cited,offsets,sources)[2]
            w.writerow([key,"repondre" if answerable else "insuffisant",
                        decision if valid else "erreur",fusion[key]["complet_top5"],
                        complete,json.dumps(ranks),observed.get("reponse","")])


if __name__=="__main__":
    main()
