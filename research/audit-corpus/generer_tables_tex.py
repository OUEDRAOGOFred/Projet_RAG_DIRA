"""Génère automatiquement des fragments de tableaux LaTeX (booktabs) à partir des JSON d'audit et de résultats."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIT_DIR = Path(__file__).resolve().parent
BENCH_DIR = ROOT / "research/benchmark-v2"

NOMS_DOMAINES = {
    "01": "01 Accounting \\& Audit",
    "02": "02 Taxation",
    "03": "03 Asset Mgmt \\& Financial Markets",
    "04": "04 Financial Risk Management",
    "05": "05 Financial Product Structuring",
    "06": "06 Banking \\& Financial Institutions",
    "07": "07 Insurance \\& Actuarial",
    "08": "08 Business Law",
    "09": "09 Public Finance",
    "10": "10 Financial Compliance",
    "11": "11 Cross-Cutting Texts",
}


def ecrire_table_audit(audit: dict, dest: Path):
    lignes = [
        "% Généré automatiquement par research/audit-corpus/generer_tables_tex.py",
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\caption{Corpus composition, SHA-256 integrity, and native-text vs.\ scanned PDF coverage across all 11 domains.}",
        r"\label{tab:corpus-coverage}",
        r"\begin{tabular}{lrrrrrr}",
        r"\toprule",
        r"Domain & Total & Valid PDF & Native Text & Scanned & Text (\%) & Corrupted \\",
        r"\midrule",
    ]
    tot = {"total": 0, "pdf_valides": 0, "pdf_avec_texte": 0, "pdf_sans_texte": 0, "corrompus_sha256": 0}
    for dom, s in sorted(audit["par_domaine"].items()):
        t = s.get("total", 0)
        v = s.get("pdf_valides", 0)
        a = s.get("pdf_avec_texte", 0)
        sc = s.get("pdf_sans_texte", 0)
        c = s.get("corrompus_sha256", 0)
        pct = 100.0 * a / v if v else 0.0
        for k, val in (("total", t), ("pdf_valides", v), ("pdf_avec_texte", a), ("pdf_sans_texte", sc), ("corrompus_sha256", c)):
            tot[k] += val
        lignes.append(f"{NOMS_DOMAINES.get(dom, dom)} & {t} & {v} & {a} & {sc} & {pct:.1f}\\% & {c} \\\\")
    tot_pct = 100.0 * tot["pdf_avec_texte"] / tot["pdf_valides"] if tot["pdf_valides"] else 0.0
    lignes.extend([
        r"\midrule",
        f"\\textbf{{Total}} & \\textbf{{{tot['total']}}} & \\textbf{{{tot['pdf_valides']}}} & \\textbf{{{tot['pdf_avec_texte']}}} & \\textbf{{{tot['pdf_sans_texte']}}} & \\textbf{{{tot_pct:.1f}\\%}} & \\textbf{{{tot['corrompus_sha256']}}} \\\\",
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
        "",
    ])
    dest.write_text("\n".join(lignes), encoding="utf-8")


def ecrire_table_h1(h1: dict, dest: Path):
    labels = {
        "R2_fixe_apparie": "BM25 Fixed (length-matched, 38w)",
        "R3_structure": "BM25 Layout-based (paragraphs + tables)",
        "R1_fixe_100w": "BM25 Fixed (100 words)",
        "R4_iou_rrf": "BM25 IoU-RRF Fusion (Fixed + Layout)",
        "R5_iou_rrf_ref_art": "BM25 IoU-RRF + Explicit Ref/Article",
    }
    p_val = h1.get("mcnemar_complete@5", {}).get("R2_fixe_apparie__vs__R3_structure", {}).get("p_value", "")
    lignes = [
        "% Généré automatiquement par research/audit-corpus/generer_tables_tex.py",
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        f"\\caption{{Controlled lexical retrieval results on the {h1['resume']['R1_fixe_100w']['n']} answerable questions (H1 length-matched control: R2 vs.\\ R3, exact McNemar $p = {p_val}$).}}",
        r"\label{tab:h1-dev}",
        r"\begin{tabular}{lrrrrrr}",
        r"\toprule",
        r"System & Avg.\ Chars@5 & C@1 & C@5 (\%) & 95\% CI & C@10 & MRR@5 \\",
        r"\midrule",
    ]
    res = h1["resume"]
    for cle in ("R2_fixe_apparie", "R3_structure", "R1_fixe_100w", "R4_iou_rrf", "R5_iou_rrf_ref_art"):
        r = res[cle]
        lo, hi = r["complete@5_ci95"]
        lignes.append(
            f"{labels[cle]} & {r['chars_moy_top5']:,.0f} & {r['complete@1']}/{r['n']} & "
            f"{r['complete@5']}/{r['n']} ({r['complete@5_pct']:.1f}\\%) & [{100*lo:.1f}, {100*hi:.1f}] & "
            f"{r['complete@10']}/{r['n']} & {r['mrr_complete@5']:.3f} \\\\"
        )
    lignes.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}", ""])
    dest.write_text("\n".join(lignes), encoding="utf-8")


def ecrire_table_h1_h2(h1: dict, h2_bge: dict, h2_e5: dict, dest: Path):
    lignes = [
        "% Généré automatiquement par research/audit-corpus/generer_tables_tex.py",
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\caption{Controlled retrieval benchmark on the development set (\texttt{pilote-fr-v1}, $n=40$ answerable questions, full 1,153-PDF intact corpus). H1 length-matched control (R2 vs.\ R3): exact McNemar $p=0.0309$. H2 Cross-Encoder reranking over Hybrid RRF (R7 vs.\ R8, BGE-M3): exact McNemar $p=0.0129$.}",
        r"\label{tab:h1-h2-dev}",
        r"\begin{tabular}{llrrrrrrr}",
        r"\toprule",
        r"ID & Retrieval System & Chars@5 & C@1 & C@5 (\%) & 95\% CI & C@10 & MRR@5 & Tab@5 \\",
        r"\midrule",
    ]

    def fmt_row(tag, label, r):
        lo, hi = r["complete@5_ci95"]
        tab = r.get("par_famille_complete@5", {}).get("tableau financier", "--")
        return (
            f"{tag} & {label} & {r['chars_moy_top5']:,.0f} & {r['complete@1']}/{r['n']} & "
            f"{r['complete@5']}/{r['n']} ({r['complete@5_pct']:.1f}\\%) & [{100*lo:.1f}, {100*hi:.1f}] & "
            f"{r['complete@10']}/{r['n']} & {r['mrr_complete@5']:.3f} & {tab} \\\\"
        )

    r1 = h1["resume"]
    lignes.append(r"\multicolumn{9}{l}{\textit{Lexical Baselines \& H1 Length-Matched Control (BM25 / SQLite FTS5)}} \\")
    lignes.append(fmt_row("R2", "BM25 Fixed (length-matched, 38w)", r1["R2_fixe_apparie"]))
    lignes.append(fmt_row("R3", "BM25 Layout-based (paragraphs + tables)", r1["R3_structure"]))
    lignes.append(fmt_row("R1", "BM25 Fixed (100 words)", r1["R1_fixe_100w"]))
    lignes.append(fmt_row("R4", "BM25 IoU-RRF Fusion (Fixed + Layout)", r1["R4_iou_rrf"]))
    lignes.append(fmt_row("R5", "BM25 IoU-RRF + Explicit Ref/Art", r1["R5_iou_rrf_ref_art"]))

    lignes.append(r"\midrule")
    lignes.append(r"\multicolumn{9}{l}{\textit{H2 Dense, Hybrid \& Cross-Encoder — \texttt{BAAI/bge-m3} + \texttt{bge-reranker-v2-m3}}} \\")
    rb = h2_bge["resume"]
    lignes.append(fmt_row("R6", "Dense only (BGE-M3)", rb["R6_dense"]))
    lignes.append(fmt_row("R7", "Hybrid RRF (R4 + BGE-M3)", rb["R7_hybrid_rrf"]))
    lignes.append(fmt_row("R7b", "Hybrid RRF + Ref/Art (R5 + BGE-M3)", rb["R7b_hybrid_ref_art"]))
    lignes.append(fmt_row("R8", "Hybrid + Cross-Encoder (bge-reranker-v2-m3)", rb["R8_hybrid_reranker"]))
    lignes.append(fmt_row("R8b", "Hybrid + Cross-Encoder + Ref/Art", rb["R8b_hybrid_reranker_ref_art"]))

    lignes.append(r"\midrule")
    lignes.append(r"\multicolumn{9}{l}{\textit{H2 Dense, Hybrid \& Cross-Encoder — \texttt{intfloat/multilingual-e5-large} + \texttt{bge-reranker-v2-m3}}} \\")
    re5 = h2_e5["resume"]
    lignes.append(fmt_row("R6", "Dense only (E5-large)", re5["R6_dense"]))
    lignes.append(fmt_row("R7", "Hybrid RRF (R4 + E5-large)", re5["R7_hybrid_rrf"]))
    lignes.append(fmt_row("R7b", "Hybrid RRF + Ref/Art (R5 + E5-large)", re5["R7b_hybrid_ref_art"]))
    lignes.append(fmt_row("R8", "Hybrid + Cross-Encoder (bge-reranker-v2-m3)", re5["R8_hybrid_reranker"]))
    lignes.append(fmt_row("R8b", "Hybrid + Cross-Encoder + Ref/Art", re5["R8b_hybrid_reranker_ref_art"]))

    lignes.extend([r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""])
    dest.write_text("\n".join(lignes), encoding="utf-8")


def ecrire_table_ocr(ocr_cmp: dict, dest: Path):
    ag = ocr_cmp["agregat_18_docs"]
    t = ag["tesseract"]
    p = ag["paddleocr_vl18"]
    lignes = [
        "% Généré automatiquement par research/audit-corpus/generer_tables_tex.py",
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\caption{Intrinsic OCR quality comparison on the 18 scanned PDFs (115 pages across 11 domains): classical CPU OCR (Tesseract 5.5.0 \texttt{fra}) vs.\ specialized 0.9B VLM OCR (\texttt{PaddleOCR-VL-1.8}, NVIDIA L4).}",
        r"\label{tab:ocr-engines}",
        r"\begin{tabular}{lrr}",
        r"\toprule",
        r"Metric (18 PDFs, 115 pages) & Tesseract 5.5.0 & PaddleOCR-VL-1.8 \\",
        r"\midrule",
        f"Non-whitespace characters & {t['chars_nb_total']:,} & {p['chars_nb_total']:,} \\\\",
        f"Recognized word tokens & {t['words_total']:,} & {p['words_total']:,} \\\\",
        f"French diacritics (/1k alpha chars) & {t['diac_per_1k_moy']:.2f} & {p['diac_per_1k_moy']:.2f} \\\\",
        f"Symbol noise (/1k non-space chars) $\\downarrow$ & {t['garbage_per_1k_moy']:.2f} & \\textbf{{{p['garbage_per_1k_moy']:.2f}}} \\\\",
        f"Isolated 1-char noise (/1k tokens) $\\downarrow$ & {t['bad_1char_per_1k_moy']:.2f} & \\textbf{{{p['bad_1char_per_1k_moy']:.2f}}} \\\\",
        f"Blank pages detected & {t['empty_pages_total']} & {p['empty_pages_total']} \\\\",
        f"Repetition-loop pages (/115) $\\downarrow$ & \\textbf{{{t['rep_pages_total']}}} & {p['rep_pages_total']} \\\\",
        f"Out-of-script CJK chars $\\downarrow$ & \\textbf{{{t['cjk_chars_total']}}} & {p['cjk_chars_total']} \\\\",
        f"Median latency (s/page) & CPU (non-GPU) & {p['sec_par_page_med']:.2f} (L4 GPU) \\\\",
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
        "",
    ]
    dest.write_text("\n".join(lignes), encoding="utf-8")


def main():
    audit = json.loads((AUDIT_DIR / "audit.json").read_text(encoding="utf-8"))
    ecrire_table_audit(audit, AUDIT_DIR / "table_audit.tex")
    h1_path = BENCH_DIR / "resultats-h1-dev.json"
    bge_path = BENCH_DIR / "resultats-h2-dev-bge-m3.json"
    e5_path = BENCH_DIR / "resultats-h2-dev-e5-large.json"
    if h1_path.is_file():
        h1 = json.loads(h1_path.read_text(encoding="utf-8"))
        ecrire_table_h1(h1, BENCH_DIR / "table_h1_dev.tex")
        if bge_path.is_file() and e5_path.is_file():
            ecrire_table_h1_h2(
                h1,
                json.loads(bge_path.read_text(encoding="utf-8")),
                json.loads(e5_path.read_text(encoding="utf-8")),
                BENCH_DIR / "table_h1_h2_dev.tex",
            )
    ocr_path = BENCH_DIR / "ocr_comparison_summary.json"
    if ocr_path.is_file():
        ecrire_table_ocr(json.loads(ocr_path.read_text(encoding="utf-8")), BENCH_DIR / "table_ocr_engines.tex")
    print("Tables LaTeX générées.")


if __name__ == "__main__":
    main()
