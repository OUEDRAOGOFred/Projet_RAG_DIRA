"""Évaluation Dense complète (full-corpus) & Hybride (BM25 IoU-RRF + Dense + Cross-Encoder)
pour tester rigoureusement H2 sur GPU (Google Colab Pro L4/A100/T4).

Systèmes évalués (sur `pilote-fr-v1` ou `test-v1`, sans fuite) :
- BM25_fixe_100w       : baseline lexicale fixe 100 mots
- BM25_iou_rrf         : fusion lexicale multi-granularité (fixe + structuré)
- R6_dense_full        : recherche dense complète sur tout l'index (zéro filtre BM25)
- R7_hybrid_rrf        : fusion RRF(BM25_iou_rrf, R6_dense_full)
- R7b_hybrid_ref_art   : R7 + priorité déterministe acte/article
- R8_reranker (opt.)   : Cross-Encoder (`BAAI/bge-reranker-v2-m3`) sur top-50 hybride -> top-10

Installation sur Colab Pro :
    pip install -q sentence-transformers torch
"""
import argparse
import hashlib
import json
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/experience-bm25"))
sys.path.insert(0, str(ROOT / "research/benchmark-v2"))

from comparer import lire
from evaluer_retrieval import (
    bootstrap_ci,
    chercher_k,
    classer_ref_k,
    evaluer_hits,
    fusionner_k,
    indexer_tous,
    mcnemar_exact,
)
from references import index_references


def formater_texte(nom_modele: str, texte: str, est_requete: bool) -> str:
    low = nom_modele.lower()
    if "e5" in low:
        return ("query: " if est_requete else "passage: ") + texte
    return texte


def construire_ou_charger_index_dense(db, table: str, modele_nom: str, encodeur, emb_cache: Path, batch_size: int, fp16: bool):
    """Encode tous les passages de `table` sur GPU (avec cache disque .npy + .json)."""
    import numpy as np

    rows = db.execute(f"SELECT doc, plages, titre, texte FROM {table} ORDER BY rowid").fetchall()
    sig_src = f"{modele_nom}|{table}|{len(rows)}|{rows[0][0] if rows else ''}|{rows[-1][0] if rows else ''}"
    sig = hashlib.sha256(sig_src.encode()).hexdigest()[:16]
    emb_cache.mkdir(parents=True, exist_ok=True)
    npy_path = emb_cache / f"embs_{table}_{sig}.npy"
    meta_path = emb_cache / f"meta_{table}_{sig}.json"

    if npy_path.is_file() and meta_path.is_file():
        print(f"[CACHE] Chargement des embeddings {npy_path.name} ({len(rows)} passages)...")
        embs = np.load(npy_path, mmap_mode="r")
        metas = json.loads(meta_path.read_text(encoding="utf-8"))
        return embs, metas

    print(f"[GPU] Encodage complet de {len(rows)} passages ({table}) avec {modele_nom}...")
    t0 = time.time()
    metas = [(doc, json.loads(plages)) for doc, plages, _, _ in rows]
    textes = [formater_texte(modele_nom, f"{titre} — {texte}", False) for _, _, titre, texte in rows]
    embs = encodeur.encode(
        textes,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    )
    if fp16:
        embs = embs.astype(np.float16)
    np.save(npy_path, embs)
    meta_path.write_text(json.dumps(metas), encoding="utf-8")
    print(f"[GPU] Encodage terminé en {time.time() - t0:.1f}s -> {npy_path.name} ({embs.shape}, {embs.dtype})")
    return embs, metas


def recherche_dense_topk(q_emb, embs, metas, k: int = 50, chunk_size: int = 20000):
    """Produit scalaire par blocs (faible empreinte RAM) sur tout le corpus."""
    import numpy as np

    q32 = q_emb.astype(np.float32)
    n = embs.shape[0]
    best_scores = np.empty(0, dtype=np.float32)
    best_idx = np.empty(0, dtype=np.int64)
    for start in range(0, n, chunk_size):
        end = min(n, start + chunk_size)
        blk = embs[start:end].astype(np.float32)
        sc = blk @ q32
        kk = min(k, len(sc))
        top_local = np.argpartition(-sc, kk - 1)[:kk]
        cand_sc = np.concatenate([best_scores, sc[top_local]])
        cand_id = np.concatenate([best_idx, top_local + start])
        if len(cand_sc) > k:
            keep = np.argpartition(-cand_sc, k - 1)[:k]
            best_scores, best_idx = cand_sc[keep], cand_id[keep]
        else:
            best_scores, best_idx = cand_sc, cand_id
    ordre = np.argsort(-best_scores)
    return [metas[int(best_idx[i])] for i in ordre[:k]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modele", default="BAAI/bge-m3", help="Encodeur dense (ex. BAAI/bge-m3, intfloat/multilingual-e5-large).")
    parser.add_argument("--reranker", default="", help="Optionnel : Cross-Encoder (ex. BAAI/bge-reranker-v2-m3).")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dira/recherche")
    parser.add_argument("--emb-cache", type=Path, default=Path("/content/cache_embs"))
    parser.add_argument("--lot", type=Path, default=ROOT / "research/pilote-fr-v1")
    parser.add_argument("--corrige", default="corrige.jsonl", help="Nom du fichier JSONL dans --lot.")
    parser.add_argument("--table-dense", choices=("fixe_100", "structure"), default="fixe_100")
    parser.add_argument("--mode", choices=("full", "rerank"), default="full", help="full = recherche dense complète sur tout le corpus (recommandé).")
    parser.add_argument("--candidats-bm25", type=int, default=100, help="Utilisé uniquement en mode --mode rerank.")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--sortie", type=Path, required=True)
    args = parser.parse_args()

    import numpy as np
    import torch
    from sentence_transformers import CrossEncoder, SentenceTransformer

    docs = lire(ROOT / "metadata/documents.jsonl")
    manifest = json.loads((args.cache / "manifest.json").read_text(encoding="utf-8"))
    sources = json.loads((args.lot / "sources.json").read_text(encoding="utf-8"))
    gold = [q for q in lire(args.lot / args.corrige) if q.get("preuves")]
    doc_titles = {
        d["empreinte_sha256"]: " ".join(
            filter(None, [d.get("titre_officiel"), d.get("numero_reference"), d.get("institution_source")])
        ).replace("_", " ")
        for d in docs
    }

    db = sqlite3.connect("")
    offsets, counts = indexer_tous(db, docs, manifest, args.cache, mots_apparies=38)
    refs = index_references(d for d in docs if d["empreinte_sha256"] in offsets)

    model_kwargs = {"torch_dtype": torch.float16} if args.device.startswith("cuda") else {}
    encodeur = SentenceTransformer(args.modele, device=args.device, model_kwargs=model_kwargs)
    encodeur.max_seq_length = 512
    cross_enc = CrossEncoder(args.reranker, device=args.device) if args.reranker else None

    embs = metas = None
    if args.mode == "full":
        embs, metas = construire_ou_charger_index_dense(
            db, args.table_dense, args.modele, encodeur, args.emb_cache, args.batch_size, fp16=True
        )

    textes_cache = {}
    def lire_span(key, spans):
        if key not in textes_cache:
            textes_cache[key] = (args.cache / f"{key}.txt").read_text(encoding="utf-8", errors="replace")
        t = textes_cache[key]
        return doc_titles.get(key, "") + " — " + " ".join(t[a:b] for a, b in spans)

    systemes = ["R1_bm25_fixe", "R4_bm25_iou_rrf", "R5_bm25_ref_art", "R6_dense", "R7_hybrid_rrf", "R7b_hybrid_ref_art"]
    if cross_enc:
        systemes.extend(["R8_hybrid_reranker", "R8b_hybrid_reranker_ref_art"])
    par_sys = {s: [] for s in systemes}

    for q in gold:
        qu = q["question"]
        h_f100 = chercher_k(db, "fixe_100", qu, 50)
        h_str = chercher_k(db, "structure", qu, 50)
        h_bm25_rrf5 = fusionner_k([h_f100[:5], h_str[:5]], 5)
        h_bm25_rrf25 = fusionner_k([h_f100[:25], h_str[:25]], 25)
        h_bm25_rrf = h_bm25_rrf5 + [h for h in h_bm25_rrf25 if h not in h_bm25_rrf5][:5]
        h_bm25_ref5 = classer_ref_k(db, qu, h_bm25_rrf5, refs, args.cache, 5, True)
        h_bm25_ref10 = classer_ref_k(db, qu, h_bm25_rrf, refs, args.cache, 10, True)
        h_bm25_ref = h_bm25_ref5 + [h for h in h_bm25_ref10 if h not in h_bm25_ref5][:5]

        q_emb = encodeur.encode(
            [formater_texte(args.modele, qu, True)],
            normalize_embeddings=True,
            convert_to_numpy=True,
        )[0]

        if args.mode == "full":
            dense_50 = recherche_dense_topk(q_emb, embs, metas, k=50)
        else:
            cands = chercher_k(db, args.table_dense, qu, args.candidats_bm25)
            p_txt = [formater_texte(args.modele, lire_span(k, sp), False) for k, sp in cands]
            if p_txt:
                p_embs = encodeur.encode(p_txt, batch_size=args.batch_size, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
                ordre = np.argsort(-(p_embs @ q_emb))
                dense_50 = [cands[int(i)] for i in ordre[:50]]
            else:
                dense_50 = []

        # Hybride = IoU-RRF entre BM25_iou_rrf (top-25) et Dense (top-25)
        hybrid_25 = fusionner_k([h_bm25_rrf25, dense_50[:25]], 25)
        hybrid_ref5 = classer_ref_k(db, qu, hybrid_25[:5], refs, args.cache, 5, True)
        hybrid_ref10 = classer_ref_k(db, qu, hybrid_25[:10], refs, args.cache, 10, True)
        hybrid_ref = hybrid_ref5 + [h for h in hybrid_ref10 if h not in hybrid_ref5][:5]

        runs = {
            "R1_bm25_fixe": h_f100[:10],
            "R4_bm25_iou_rrf": h_bm25_rrf[:10],
            "R5_bm25_ref_art": h_bm25_ref[:10],
            "R6_dense": dense_50[:10],
            "R7_hybrid_rrf": hybrid_25[:10],
            "R7b_hybrid_ref_art": hybrid_ref[:10],
        }

        if cross_enc:
            pool_rerank = fusionner_k([h_bm25_rrf25, dense_50[:25]], 40)
            paires = [(qu, lire_span(k, sp)[:2000]) for k, sp in pool_rerank]
            if paires:
                ce_scores = cross_enc.predict(paires, batch_size=16, show_progress_bar=False)
                ord_ce = np.argsort(-np.asarray(ce_scores))
                r8 = [pool_rerank[int(i)] for i in ord_ce[:10]]
            else:
                r8 = []
            r8_ref5 = classer_ref_k(db, qu, r8[:5], refs, args.cache, 5, True)
            r8_ref10 = classer_ref_k(db, qu, r8, refs, args.cache, 10, True)
            runs["R8_hybrid_reranker"] = r8
            runs["R8b_hybrid_reranker_ref_art"] = r8_ref5 + [h for h in r8_ref10 if h not in r8_ref5][:5]

        for s, hits in runs.items():
            ev = evaluer_hits(q, hits, offsets, sources)
            ev["id"] = q["id"]
            ev["famille"] = q["famille"]
            par_sys[s].append(ev)

    resume = {}
    for s in systemes:
        rows_s = par_sys[s]
        n = len(rows_s)
        comp5 = [r["complete@5"] for r in rows_s]
        fam = defaultdict(list)
        for r in rows_s:
            fam[r["famille"]].append(r["complete@5"])
        resume[s] = {
            "n": n,
            "complete@1": sum(r["complete@1"] for r in rows_s),
            "complete@3": sum(r["complete@3"] for r in rows_s),
            "complete@5": sum(comp5),
            "complete@5_pct": round(100 * sum(comp5) / n, 1),
            "complete@5_ci95": bootstrap_ci(comp5),
            "complete@10": sum(r["complete@10"] for r in rows_s),
            "any@5": sum(r["any@5"] for r in rows_s),
            "doc@5": sum(r["doc@5"] for r in rows_s),
            "mrr_doc@5": round(sum(r["rr_doc@5"] for r in rows_s) / n, 4),
            "mrr_complete@5": round(sum(r["rr_complete@5"] for r in rows_s) / n, 4),
            "chars_moy_top5": round(sum(r["chars@5"] for r in rows_s) / n, 1),
            "par_famille_complete@5": {f: f"{sum(v)}/{len(v)}" for f, v in sorted(fam.items())},
        }

    paires_test = [
        ("R1_bm25_fixe", "R6_dense"),
        ("R4_bm25_iou_rrf", "R6_dense"),
        ("R4_bm25_iou_rrf", "R7_hybrid_rrf"),
        ("R5_bm25_ref_art", "R7b_hybrid_ref_art"),
        ("R6_dense", "R7_hybrid_rrf"),
    ]
    if cross_enc:
        paires_test.extend([
            ("R7_hybrid_rrf", "R8_hybrid_reranker"),
            ("R5_bm25_ref_art", "R8b_hybrid_reranker_ref_art"),
        ])
    mcnemar = {
        f"{a}__vs__{b}": mcnemar_exact(
            [r["complete@5"] for r in par_sys[a]],
            [r["complete@5"] for r in par_sys[b]],
        )
        for a, b in paires_test
    }

    out = {
        "modele": args.modele,
        "reranker": args.reranker or None,
        "mode": args.mode,
        "table_dense": args.table_dense,
        "lot": str(args.lot.resolve().relative_to(ROOT)) if args.lot.resolve().is_relative_to(ROOT) else str(args.lot),
        "tailles_index": dict(counts),
        "resume": resume,
        "mcnemar_complete@5": mcnemar,
    }
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    args.sortie.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"resume": resume, "mcnemar_complete@5": mcnemar}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
