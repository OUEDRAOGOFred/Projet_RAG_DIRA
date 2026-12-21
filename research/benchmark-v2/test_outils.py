"""Tests unitaires rapides pour les outils du benchmark v2 (calcul d'accord et statistiques)."""
import csv
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/benchmark-v2"))

from calculer_accord import cohen_kappa, extraire_references_preuves, token_f1
from evaluer_retrieval import bootstrap_ci, mcnemar_exact


def test_kappa():
    k_parfait = cohen_kappa(["repondre", "insuffisant", "repondre"], ["repondre", "insuffisant", "repondre"])
    assert k_parfait["kappa"] == 1.0
    k_partiel = cohen_kappa(
        ["repondre", "repondre", "repondre", "insuffisant"],
        ["repondre", "repondre", "insuffisant", "insuffisant"],
    )
    assert 0.4 < k_partiel["kappa"] < 0.6 and k_partiel["accord_observe"] == 0.75


def test_mcnemar_et_bootstrap():
    # 7 vs 2 discordants -> p = 2 * (C(9,0)+C(9,1)+C(9,2)) / 512 = 2 * 46 / 512 = 0.1797
    m = mcnemar_exact([1]*7 + [0]*2 + [1]*10, [0]*7 + [1]*2 + [1]*10)
    assert m["a_seul"] == 7 and m["b_seul"] == 2 and abs(m["p_value"] - 0.1797) < 1e-3
    lo, hi = bootstrap_ci([1]*24 + [0]*16)
    assert 0.4 <= lo < 0.6 < hi <= 0.8


def test_cli_accord():
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        for nom, dec2 in (("a.csv", "repondre"), ("b.csv", "insuffisant")):
            with (d / nom).open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["id", "question", "decision", "reponse", "preuves", "extrait", "element_manquant", "note"])
                w.writerow(["T001", "Q1 ?", "repondre", "10 millions", "DOC1.pdf p.1", "seuil de 10 millions", "", ""])
                w.writerow(["T002", "Q2 ?", dec2, "renvoi", "DOC2.pdf p.3", "article 2 renvoie", "montant absent" if dec2 == "insuffisant" else "", ""])
        out_json = d / "accord.json"
        out_csv = d / "arb.csv"
        subprocess.check_call([
            sys.executable, "-B", str(ROOT / "research/benchmark-v2/calculer_accord.py"),
            str(d / "a.csv"), str(d / "b.csv"),
            "--sortie-json", str(out_json),
            "--arbitrage-csv", str(out_csv),
        ], stdout=subprocess.DEVNULL)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        assert data["n_evaluees"] == 2 and data["n_cas_a_arbitrer"] == 1
        assert data["preuves"]["accord_document_exact"] == 1.0


if __name__ == "__main__":
    test_kappa()
    test_mcnemar_et_bootstrap()
    test_cli_accord()
    print("Tous les tests unitaires benchmark-v2 sont passés.")
