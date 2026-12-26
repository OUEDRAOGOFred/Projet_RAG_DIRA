"""Exécuteur complet sur Google Colab Pro (GPU L4) pour les phases 4 et 5 finales
sur le jeu `test-v1` cryptographiquement gelé (`gel.sha256`).

Réutilise les embeddings FP16 déjà mis en cache dans `/content/drive/MyDrive/dira_embs`
pour BGE-M3 et multilingual-e5-large (aucun ré-encodage du corpus nécessaire !) :
  1. H2 Dense + Hybride + Cross-Encoder (BGE-M3 + bge-reranker-v2-m3) sur `test-v1` (80 Q. solubles)
  2. H2 Dense + Hybride + Cross-Encoder (E5-large + bge-reranker-v2-m3) sur `test-v1` (80 Q. solubles)
  3. Export des passages Top-5 R8 (`passages_r8_test_v1.json`) sur les 100 Q. de `test-v1`
  4. Matrice contrôlée des lecteurs multi-LLM via Ollama (8 runs x 100 Q. = 800 générations,
     `max_tokens=512`, `temperature=0`, `seed=17`, reprise incrémentale `--reprendre`) :
     - `mistral-nemo:12b-instruct-2407-q4_K_M` x {oracle, top5} x {ids, copie}
     - `qwen2.5:7b-instruct-q4_K_M`            x {oracle, top5} x {ids, copie}
"""
import bisect
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/content/Projet_RAG_DIRA")
CACHE = Path("/content/cache_dira")
EMB_CACHE = Path("/content/drive/MyDrive/dira_embs")
OUT_ROOT = Path("/content/drive/MyDrive/dira_results/frozen_test_v1")
OUT_READERS = OUT_ROOT / "readers"
OUT_READERS.mkdir(parents=True, exist_ok=True)
LOT = ROOT / "research/benchmark-v2/test-v1"
PASSAGES_OUT = OUT_ROOT / "passages_r8_test_v1.json"

sys.path.insert(0, str(ROOT / "research/experience-bm25"))
sys.path.insert(0, str(ROOT / "research/benchmark-v2"))


def verifier_gel():
    gel = LOT / "gel.sha256"
    assert gel.is_file(), f"Fichier de gel introuvable : {gel}"
    for line in gel.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        sha_exp, nom = line.split()
        got = hashlib.sha256((LOT / nom).read_bytes()).hexdigest()
        assert got == sha_exp, f"SHA-256 rompu sur {nom}: {got} != {sha_exp}"
    print("[GEL OK] Empreintes SHA-256 de test-v1 vérifiées.", flush=True)


def run_h2_dense():
    script = str(ROOT / "research/benchmark-v2/dense_eval_gpu.py")
    jobs = [
        ("BAAI/bge-m3", OUT_ROOT / "h2_test_bge_m3_full.json"),
        ("intfloat/multilingual-e5-large", OUT_ROOT / "h2_test_e5_large_full.json"),
    ]
    for modele, out_json in jobs:
        if out_json.is_file():
            print(f"[SKIP H2] {out_json.name} existe déjà.", flush=True)
            continue
        t0 = time.time()
        print(f"\n[H2] Évaluation full-corpus {modele} + bge-reranker-v2-m3 sur test-v1...", flush=True)
        subprocess.check_call([
            "python3", "-u", script,
            "--modele", modele,
            "--reranker", "BAAI/bge-reranker-v2-m3",
            "--cache", str(CACHE),
            "--emb-cache", str(EMB_CACHE),
            "--lot", str(LOT),
            "--corrige", "corrige.jsonl",
            "--mode", "full",
            "--sortie", str(out_json),
        ])
        print(f"[H2 DONE] {out_json.name} en {time.time() - t0:.1f}s", flush=True)


def build_r8_passages():
    if PASSAGES_OUT.is_file():
        print(f"[SKIP] {PASSAGES_OUT.name} existe déjà.", flush=True)
        return
    import numpy as np
    import torch
    from sentence_transformers import CrossEncoder, SentenceTransformer
    from comparer import lire
    from evaluer_retrieval import chercher_k, fusionner_k, indexer_tous
    from dense_eval_gpu import construire_ou_charger_index_dense, formater_texte, recherche_dense_topk

    # Choisir l'encodeur qui a obtenu le meilleur MRR@5 (ou E5-large par défaut)
    modele = "intfloat/multilingual-e5-large"
    bge_p = OUT_ROOT / "h2_test_bge_m3_full.json"
    e5_p = OUT_ROOT / "h2_test_e5_large_full.json"
    if bge_p.is_file() and e5_p.is_file():
        rb = json.loads(bge_p.read_text(encoding="utf-8"))["resume"]["R8_hybrid_reranker"]
        re5 = json.loads(e5_p.read_text(encoding="utf-8"))["resume"]["R8_hybrid_reranker"]
        if (rb["complete@5"], rb["mrr_complete@5"]) > (re5["complete@5"], re5["mrr_complete@5"]):
            modele = "BAAI/bge-m3"
    print(f"\n[PASSAGES R8] Export Top-5 R8 ({modele} + bge-reranker-v2-m3) sur les 100 Q. de test-v1...", flush=True)
    t0 = time.time()

    docs = lire(ROOT / "metadata/documents.jsonl")
    doc_by_key = {d["empreinte_sha256"]: d for d in docs}
    doc_titles = {
        d["empreinte_sha256"]: " ".join(
            filter(None, [d.get("titre_officiel"), d.get("numero_reference"), d.get("institution_source")])
        ).replace("_", " ")
        for d in docs
    }
    manifest = json.loads((CACHE / "manifest.json").read_text(encoding="utf-8"))
    lot_rows = lire(LOT / "corrige.jsonl")

    db = sqlite3.connect("")
    offsets, _ = indexer_tous(db, docs, manifest, CACHE, mots_apparies=38)

    encodeur = SentenceTransformer(modele, device="cuda", model_kwargs={"torch_dtype": torch.float16})
    encodeur.max_seq_length = 512
    cross_enc = CrossEncoder("BAAI/bge-reranker-v2-m3", device="cuda")
    embs, metas = construire_ou_charger_index_dense(db, "fixe_100", modele, encodeur, EMB_CACHE, 64, fp16=True)

    textes_cache = {}
    def get_txt(key):
        if key not in textes_cache:
            textes_cache[key] = (CACHE / f"{key}.txt").read_text(encoding="utf-8", errors="replace")
        return textes_cache[key]

    def lire_span(key, spans):
        t = get_txt(key)
        return doc_titles.get(key, "") + " — " + " ".join(t[a:b] for a, b in spans)

    def page_of(key, pos):
        offs = offsets[key]
        return max(1, bisect.bisect_right(offs, pos))

    sortie = []
    for q in lot_rows:
        qu = q["question"]
        h_f100 = chercher_k(db, "fixe_100", qu, 50)
        h_str = chercher_k(db, "structure", qu, 50)
        h_bm25_rrf25 = fusionner_k([h_f100[:25], h_str[:25]], 25)
        q_emb = encodeur.encode([formater_texte(modele, qu, True)], normalize_embeddings=True, convert_to_numpy=True)[0]
        dense_50 = recherche_dense_topk(q_emb, embs, metas, k=50)
        pool = fusionner_k([h_bm25_rrf25, dense_50[:25]], 40)
        paires = [(qu, lire_span(k, sp)[:2000]) for k, sp in pool]
        ce_scores = cross_enc.predict(paires, batch_size=16, show_progress_bar=False)
        ord_ce = np.argsort(-np.asarray(ce_scores))
        top5 = [pool[int(i)] for i in ord_ce[:5]]

        passages = []
        for rang, (key, spans) in enumerate(top5, 1):
            t = get_txt(key)
            d = doc_by_key[key]
            frags = [
                {
                    "page_debut": page_of(key, a),
                    "page_fin": page_of(key, max(a, b - 1)),
                    "texte": t[a:b],
                }
                for a, b in spans
            ]
            passages.append({
                "rang": rang,
                "titre": doc_titles.get(key, "") or Path(d["chemin_local"]).stem,
                "original": d["chemin_local"],
                "fragments": frags,
            })
        sortie.append({"id": q["id"], "question": qu, "modele_r8": modele, "passages": passages})

    PASSAGES_OUT.write_text(json.dumps(sortie, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[PASSAGES R8 DONE] {len(sortie)} questions -> {PASSAGES_OUT} en {time.time() - t0:.1f}s", flush=True)
    del encodeur, cross_enc, embs
    torch.cuda.empty_cache()


def ensure_ollama():
    print("\n[OLLAMA] Vérification / démarrage...", flush=True)
    if not shutil.which("ollama"):
        subprocess.check_call("curl -fsSL https://ollama.com/install.sh | sh", shell=True)
    import requests
    def alive():
        try:
            return requests.get("http://127.0.0.1:11434/api/tags", timeout=2).status_code == 200
        except Exception:
            return False
    if not alive():
        logf = open("/tmp/ollama_serve.log", "ab")
        subprocess.Popen(["ollama", "serve"], stdout=logf, stderr=subprocess.STDOUT)
        for _ in range(30):
            if alive():
                break
            time.sleep(1)
    assert alive(), "Ollama serve n'a pas démarré !"
    print("[OLLAMA] Prêt sur 127.0.0.1:11434", flush=True)


def pull_model(candidates):
    for tag in candidates:
        print(f"  Pulling {tag}...", flush=True)
        if subprocess.run(["ollama", "pull", tag]).returncode == 0:
            return tag
    raise RuntimeError(f"Impossible de pull : {candidates}")


def run_readers():
    ensure_ollama()
    models = [
        ("mistral_nemo_12b", ["mistral-nemo:12b-instruct-2407-q4_K_M", "mistral-nemo:12b"]),
        ("qwen25_7b", ["qwen2.5:7b-instruct-q4_K_M", "qwen2.5:7b"]),
    ]
    script = str(ROOT / "research/benchmark-v2/evaluer_lecteur.py")

    for short, tags in models:
        tag = pull_model(tags)
        for ctx in ("oracle", "top5"):
            for fmt in ("ids", "copie"):
                out_file = OUT_READERS / f"test_{short}_{ctx}_{fmt}.jsonl"
                if out_file.is_file() and sum(1 for _ in out_file.open(encoding="utf-8")) >= 100:
                    print(f"[SKIP COMPLETE 100/100] {out_file.name}", flush=True)
                    continue
                cmd = [
                    "python3", "-u", script,
                    "--lot", str(LOT),
                    "--cache", str(CACHE),
                    "--contexte", ctx,
                    "--format", fmt,
                    "--backend", "ollama",
                    "--modele", tag,
                    "--max-tokens", "512",
                    "--seed", "17",
                    "--reprendre",
                    "--sortie", str(out_file),
                ]
                if ctx == "top5":
                    cmd.extend(["--passages", str(PASSAGES_OUT)])
                t0 = time.time()
                print(f"\n>>> RUN {out_file.name} ({tag} | {ctx} | {fmt})", flush=True)
                subprocess.check_call(cmd)
                print(f"<<< DONE {out_file.name} en {time.time() - t0:.1f}s", flush=True)


def main():
    verifier_gel()
    run_h2_dense()
    build_r8_passages()
    run_readers()
    print("\nALL_FROZEN_TEST_V1_FINISHED", flush=True)


if __name__ == "__main__":
    main()
