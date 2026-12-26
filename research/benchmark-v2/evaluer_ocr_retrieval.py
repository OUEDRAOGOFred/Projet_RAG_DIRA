"""Évaluation équitable et indépendante du moteur OCR sur le lot gelé `test-ocr-v1` (20 Q. solubles)
au sein du corpus complet (531 PDF natifs + 18 PDF scannés = 549 PDF indexés).

Compare 3 conditions d'indexation sur les 18 PDF scannés :
  1. `sans_ocr`         : extraction Poppler native uniquement (mesure l'angle mort = 0 %)
  2. `tesseract_5`      : textes OCR Tesseract 5.5.0 (`fra`, CPU)
  3. `paddleocr_vl18`   : textes OCR PaddleOCR-VL-1.8 (0.9B, GPU L4)

Métriques 100 % neutres vis-à-vis des offsets OCR :
  - `doc@k`        : le document PDF exact (SHA-256) figure dans le top-k
  - `page_comp@k`  : TOUTES les pages physiques PDF requises par la preuve figurent dans le top-k
  - `tok_rec@5`    : rappel moyen des tokens normalisés (alphanumériques sans accents, hors stopwords)
                     des extraits de preuve dans les textes livrés par le top-5
  - `mrr_page@5`   : MRR@5 du premier rang où toutes les pages de preuve sont couvertes
"""
import argparse
import bisect
import json
import re
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
BENCH = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "research/experience-bm25"))
sys.path.insert(0, str(BENCH))

from comparer import STOP, lire, structure
from evaluer_retrieval import (
    blocs_n_mots,
    bootstrap_ci,
    chercher_k,
    classer_ref_k,
    fusionner_k,
    mcnemar_exact,
)
from references import index_references


def norm_tokens(text: str):
    t = unicodedata.normalize("NFD", (text or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return [w for w in re.findall(r"[a-z0-9]+", t) if w not in STOP and len(w) >= 2]


def construire_index_avec_ocr(docs, manifest, cache: Path, ocr_dir: Path | None, ocr_keys: set[str]):
    db = sqlite3.connect("")
    for name in ("fixe_100", "structure"):
        db.execute(
            f"CREATE VIRTUAL TABLE {name} USING fts5("
            "titre, texte, doc UNINDEXED, plages UNINDEXED, tokenize='unicode61 remove_diacritics 2')"
        )
    offsets = {}
    textes = {}
    counts = Counter()

    for d in docs:
        key = d["empreinte_sha256"]
        txt_path = None
        if ocr_dir is not None and key in ocr_keys:
            cand = ocr_dir / f"{key}.txt"
            if cand.is_file():
                txt_path = cand
        if txt_path is None and manifest.get(key) == "extrait":
            cand = cache / f"{key}.txt"
            if cand.is_file():
                txt_path = cand
        if txt_path is None:
            continue

        text = txt_path.read_text(encoding="utf-8", errors="replace")
        if not text.strip():
            continue

        textes[key] = text
        title = " ".join(
            filter(None, [d.get("titre_officiel"), d.get("numero_reference"), d.get("institution_source")])
        ).replace("_", " ")

        offsets[key] = []
        pos = 0
        for page in text.removesuffix("\f").split("\f"):
            offsets[key].append(pos)
            pos += len(page) + 1

        def insert(name, units):
            def recs():
                for spans in units:
                    body = " ".join(text[a:b] for a, b in spans)
                    counts[name] += 1
                    yield title, body, key, json.dumps(spans)
            db.executemany(f"INSERT INTO {name} VALUES (?,?,?,?)", recs())

        insert("fixe_100", blocs_n_mots(text, 100))
        struct_spans = []
        pos = 0
        for page in text.removesuffix("\f").split("\f"):
            for spans in structure(page):
                struct_spans.append([(a + pos, b + pos) for a, b in spans])
            pos += len(page) + 1
        insert("structure", struct_spans)

    db.commit()
    return db, offsets, textes, counts


def pages_couvertes_par_hit(key, spans, offsets):
    offs = offsets.get(key, [])
    if not offs:
        return set()
    res = set()
    for a, b in spans:
        p1 = max(1, bisect.bisect_right(offs, a))
        p2 = max(1, bisect.bisect_right(offs, max(a, b - 1)))
        res.update(range(p1, p2 + 1))
    return res


def evaluer_question_ocr(q, hits, offsets, textes):
    req_pairs = {(a["empreinte_sha256"], a["page_pdf"]) for a in q["preuves"]}
    req_docs = {d for d, _ in req_pairs}
    gold_toks = set()
    for a in q["preuves"]:
        gold_toks.update(norm_tokens(a["extrait"]))

    ev = {"id": q["id"], "famille": q["famille"]}
    for k in (1, 3, 5, 10):
        top = hits[:k]
        found_docs = {d for d, _ in top}
        found_pairs = set()
        for d, sp in top:
            for pg in pages_couvertes_par_hit(d, sp, offsets):
                found_pairs.add((d, pg))
        ev[f"doc@{k}"] = int(bool(found_docs & req_docs))
        ev[f"page_comp@{k}"] = int(req_pairs.issubset(found_pairs))

    # MRR@5 pour page_comp
    rr = 0.0
    cum_pairs = set()
    for r, (d, sp) in enumerate(hits[:5], 1):
        for pg in pages_couvertes_par_hit(d, sp, offsets):
            cum_pairs.add((d, pg))
        if req_pairs.issubset(cum_pairs):
            rr = 1.0 / r
            break
    ev["rr_page@5"] = rr

    # Rappel des tokens de preuve dans les textes livrés (top-5)
    top5_text = " ".join(
        textes[d][a:b] for d, sp in hits[:5] if d in textes for a, b in sp
    )
    top5_toks = set(norm_tokens(top5_text))
    ev["tok_rec@5"] = (len(gold_toks & top5_toks) / len(gold_toks)) if gold_toks else 0.0
    return ev


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lot", type=Path, default=BENCH / "test-ocr-v1")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dira/recherche")
    parser.add_argument("--sortie", type=Path, default=BENCH / "resultats-ocr-retrieval-test.json")
    args = parser.parse_args()

    docs = lire(ROOT / "metadata/documents.jsonl")
    manifest = json.loads((args.cache / "manifest.json").read_text(encoding="utf-8"))
    gold = [q for q in lire(args.lot / "corrige.jsonl") if q.get("preuves")]
    ocr_man = json.loads((BENCH / "ocr-manifest.json").read_text(encoding="utf-8"))
    ocr_keys = {d["empreinte_sha256"] for d in ocr_man["documents"]}

    conditions = [
        ("sans_ocr", None),
        ("tesseract_5", BENCH / "ocr-textes"),
        ("paddleocr_vl18", BENCH / "ocr-textes-paddleocr-vl18"),
    ]
    systemes = ("R1_fixe_100w", "R3_structure", "R4_iou_rrf", "R5_iou_rrf_ref_art")

    all_details = {}
    all_resume = {}

    for cond_name, ocr_dir in conditions:
        db, offsets, textes, counts = construire_index_avec_ocr(docs, manifest, args.cache, ocr_dir, ocr_keys)
        refs = index_references(d for d in docs if d["empreinte_sha256"] in offsets)

        with TemporaryDirectory(prefix="dira-ocr-eval-") as tmp:
            merged_cache = Path(tmp)
            for k in offsets:
                src = (ocr_dir / f"{k}.txt") if (ocr_dir is not None and k in ocr_keys and (ocr_dir / f"{k}.txt").is_file()) else (args.cache / f"{k}.txt")
                if src.is_file():
                    (merged_cache / f"{k}.txt").symlink_to(src.resolve())

            par_sys = {s: [] for s in systemes}
            for q in gold:
                qu = q["question"]
                h_f100 = chercher_k(db, "fixe_100", qu, 10)
                h_str = chercher_k(db, "structure", qu, 10)
                h_rrf5 = fusionner_k([h_f100[:5], h_str[:5]], 5)
                h_rrf10 = fusionner_k([h_f100, h_str], 10)
                h_rrf = h_rrf5 + [h for h in h_rrf10 if h not in h_rrf5][: 10 - len(h_rrf5)]
                h_ref5 = classer_ref_k(db, qu, h_rrf5, refs, merged_cache, 5, True)
                h_ref10 = classer_ref_k(db, qu, h_rrf10, refs, merged_cache, 10, True)
                h_ref = h_ref5 + [h for h in h_ref10 if h not in h_ref5][: 10 - len(h_ref5)]

                for s, hits in (
                    ("R1_fixe_100w", h_f100),
                    ("R3_structure", h_str),
                    ("R4_iou_rrf", h_rrf),
                    ("R5_iou_rrf_ref_art", h_ref),
                ):
                    par_sys[s].append(evaluer_question_ocr(q, hits, offsets, textes))

        all_details[cond_name] = par_sys
        res_c = {"docs_indexes": len(offsets), "tailles_index": dict(counts), "systemes": {}}
        for s in systemes:
            rows = par_sys[s]
            n = len(rows)
            p5 = [r["page_comp@5"] for r in rows]
            fam = defaultdict(list)
            for r in rows:
                fam[r["famille"]].append(r["page_comp@5"])
            res_c["systemes"][s] = {
                "n": n,
                "doc@1": sum(r["doc@1"] for r in rows),
                "doc@5": sum(r["doc@5"] for r in rows),
                "doc@10": sum(r["doc@10"] for r in rows),
                "page_comp@1": sum(r["page_comp@1"] for r in rows),
                "page_comp@5": sum(p5),
                "page_comp@5_pct": round(100 * sum(p5) / n, 1),
                "page_comp@5_ci95": bootstrap_ci(p5),
                "page_comp@10": sum(r["page_comp@10"] for r in rows),
                "mrr_page@5": round(sum(r["rr_page@5"] for r in rows) / n, 4),
                "tok_rec_moy@5": round(100 * sum(r["tok_rec@5"] for r in rows) / n, 1),
                "par_famille_page@5": {f: f"{sum(v)}/{len(v)}" for f, v in sorted(fam.items())},
            }
        all_resume[cond_name] = res_c

    mcnemar = {}
    for s in systemes:
        mcnemar[f"tesseract__vs__paddle_{s}"] = mcnemar_exact(
            [r["page_comp@5"] for r in all_details["tesseract_5"][s]],
            [r["page_comp@5"] for r in all_details["paddleocr_vl18"][s]],
        )
        mcnemar[f"sans_ocr__vs__paddle_{s}"] = mcnemar_exact(
            [r["page_comp@5"] for r in all_details["sans_ocr"][s]],
            [r["page_comp@5"] for r in all_details["paddleocr_vl18"][s]],
        )

    out = {"lot": "research/benchmark-v2/test-ocr-v1", "n_answerable": len(gold), "conditions": all_resume, "mcnemar_page_comp@5": mcnemar}
    args.sortie.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
