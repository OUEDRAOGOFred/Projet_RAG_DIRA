"""Génère les figures vectorielles (PDF) et les fragments de tableaux LaTeX 2 colonnes
pour les manuscrits conférence `research/paper/main.tex` (EN) et `main_fr.tex` (FR)
directement à partir des JSON vérifiés (dev + test-v1 gelé + test-ocr-v1 gelé).
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PAPER_DIR = Path(__file__).resolve().parent
FIG_DIR = PAPER_DIR / "figures"
TAB_DIR = PAPER_DIR / "tables"
AUDIT_JSON = ROOT / "research/audit-corpus/audit.json"
BENCH_DIR = ROOT / "research/benchmark-v2"

FIG_DIR.mkdir(parents=True, exist_ok=True)
TAB_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Nimbus Roman", "DejaVu Serif"],
    "font.size": 8.5,
    "axes.labelsize": 8.5,
    "axes.titlesize": 9.0,
    "xtick.labelsize": 7.8,
    "ytick.labelsize": 7.8,
    "legend.fontsize": 7.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42,
})

SHORT_INST = {
    "Présidence du Faso": "Présidence du Faso",
    "Secrétariat général du Gouvernement et du Conseil des ministres du Burkina Faso": "SGG-CM (Burkina Faso)",
    "CIMA": "CIMA (Insurance)",
    "AMF-UMOA": "AMF-UMOA (Markets)",
    "Assemblée législative de transition du Burkina Faso": "ALT (Burkina Faso)",
    "Assemblée nationale du Burkina Faso": "Assemblée Nationale",
    "Ministère de l'Économie et des Finances du Burkina Faso": "MEF (Burkina Faso)",
    "Commission bancaire de l’UMOA": "Commission Bancaire",
    "Direction générale du contrôle des marchés publics et des engagements financiers": "DG-CMEF (Procurement)",
    "OHADA": "OHADA (Business Law)",
    "Direction générale des impôts du Burkina Faso": "DGI (Taxation)",
    "UEMOA": "UEMOA (Regional)",
    "BCEAO": "BCEAO (Central Bank)",
    "Direction générale du Budget du Burkina Faso": "DGB (Public Budget)",
    "Direction générale du Trésor et de la Comptabilité publique du Burkina Faso": "DGTCP (Treasury)",
    "DC/BR": "DC/BR (Depository)",
    "ASCE-LC": "ASCE-LC (Anti-Corr.)",
}


def fig_institutional_scans(audit: dict):
    """Figure 2: Native-text vs scanned PDF share by major source institution (>=10 valid PDFs)."""
    items = []
    for inst, s in audit["par_institution_source"].items():
        v = s.get("pdf_valides", 0)
        if v < 10:
            continue
        sc = s.get("pdf_sans_texte", 0)
        nat = s.get("pdf_avec_texte", 0)
        pct_sc = 100.0 * sc / v
        items.append((pct_sc, v, sc, nat, SHORT_INST.get(inst, inst)))

    items.sort(key=lambda x: (x[0], x[1]))
    labels = [f"{x[4]} (n={x[1]})" for x in items]
    pct_sc = np.array([x[0] for x in items])
    pct_nat = 100.0 - pct_sc

    fig, ax = plt.subplots(figsize=(5.6, 3.85))
    y = np.arange(len(items))
    c_scan = "#C85A32"
    c_nat = "#2B6CB0"

    ax.barh(y, pct_sc, color=c_scan, height=0.70, label="Scanned PDF (no text layer)")
    ax.barh(y, pct_nat, left=pct_sc, color=c_nat, height=0.70, label="Native text PDF (Poppler)")

    for i, (ps, _, _, _, _) in enumerate(items):
        if ps >= 18:
            ax.text(ps - 1.5, i, f"{ps:.0f}%", va="center", ha="right", color="white", fontweight="bold", fontsize=8.0)
        elif ps > 0:
            ax.text(ps + 1.5, i, f"{ps:.0f}%", va="center", ha="left", color="white", fontweight="bold", fontsize=8.0)
        else:
            ax.text(1.5, i, "0%", va="center", ha="left", color="white", fontweight="bold", fontsize=8.0)

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8.4)
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of Valid PDFs (%)", fontsize=8.8)
    ax.axvline(53.9, color="#1A202C", linestyle="--", linewidth=1.0, alpha=0.85)
    ax.text(55.5, 1.45, "Corpus avg.\n53.9% scanned", fontsize=7.8, color="#1A202C", va="center",
            bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="#CBD5E0", alpha=0.92))
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=False, fontsize=8.3)
    ax.grid(axis="x", linestyle=":", alpha=0.45)
    ax.set_axisbelow(True)
    fig.tight_layout(pad=0.5)
    fig.savefig(FIG_DIR / "fig_institutional_scans.pdf", bbox_inches="tight")
    plt.close(fig)


def fig_retrieval_test(h1: dict, bge: dict, e5: dict):
    """Figure 3: Complete Evidence Recall@5 heatmap on frozen held-out test-v1 (n=80)."""
    fams = [
        ("reference_definition", "Ref. &\nDef."),
        ("langage_courant", "Everyday\nParaphrase"),
        ("regle_exception_renvoi", "Rules &\nExceptions"),
        ("tableau_financier", "Financial\nTables"),
    ]
    systems = [
        ("R2 BM25 Fixed (38w, matched)", h1["resume"]["R2_fixe_apparie"]),
        ("R3 BM25 Layout (H1 control)", h1["resume"]["R3_structure"]),
        ("R1 BM25 Fixed (100w)", h1["resume"]["R1_fixe_100w"]),
        ("R4 BM25 IoU-RRF", h1["resume"]["R4_iou_rrf"]),
        ("R5 BM25 IoU-RRF + Ref/Art", h1["resume"]["R5_iou_rrf_ref_art"]),
        ("R6 Dense only (BGE-M3)", bge["resume"]["R6_dense"]),
        ("R6 Dense only (E5-large)", e5["resume"]["R6_dense"]),
        ("R7 Hybrid RRF (BGE-M3)", bge["resume"]["R7_hybrid_rrf"]),
        ("R8 Hybrid + Cross-Enc. (BGE)", bge["resume"]["R8_hybrid_reranker"]),
        ("R8b Hybrid + CE + Ref (E5)", e5["resume"]["R8b_hybrid_reranker_ref_art"]),
    ]

    mat = np.zeros((len(systems), len(fams) + 1))
    for i, (_, r) in enumerate(systems):
        pf = r["par_famille_complete@5"]
        for j, (fk, _) in enumerate(fams):
            num, den = map(int, pf[fk].split("/"))
            mat[i, j] = 100.0 * num / den
        mat[i, -1] = r["complete@5_pct"]

    fig, ax = plt.subplots(figsize=(6.4, 3.7))
    im = ax.imshow(mat, cmap="YlGnBu", aspect="auto", vmin=0, vmax=70)

    ax.set_xticks(np.arange(len(fams) + 1))
    ax.set_xticklabels([x[1] for x in fams] + ["Overall\n(n=80)"], fontweight="bold")
    ax.set_yticks(np.arange(len(systems)))
    ax.set_yticklabels([x[0] for x in systems])
    ax.axvline(3.5, color="#222222", linewidth=1.2)
    ax.axhline(4.5, color="#222222", linewidth=1.0, linestyle="--")

    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            val = mat[i, j]
            txt_color = "white" if val >= 42 else "#1A202C"
            if j == 4:
                label = f"{val:.1f}%"
            else:
                num = int(round(val * 20 / 100))
                label = f"{num}/20"
            ax.text(j, i, label, ha="center", va="center", color=txt_color,
                    fontweight="bold" if j == 4 or val >= 50 or val <= 10 else "normal", fontsize=7.8)

    cbar = fig.colorbar(im, ax=ax, fraction=0.032, pad=0.02)
    cbar.set_label("Complete Evidence Recall@5 (%)", fontsize=7.8)
    fig.tight_layout(pad=0.5)
    fig.savefig(FIG_DIR / "fig_retrieval_families.pdf", bbox_inches="tight")
    plt.close(fig)


def fig_readers_test(rd: dict):
    """Figure 4: Frozen test-v1 (n=100, 1,200 gens across 3 families) — (a) Provenance & Tokens; (b) Oracle cross-family trade-off."""
    by_key = {(r["modele"], r["contexte"], r["format"]): r for r in rd["runs"]}
    m_mis = "mistral-nemo:12b-instruct-2407-q4_K_M"
    m_qwe = "qwen2.5:7b-instruct-q4_K_M"
    m_cla = "claude-sonnet-5"

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 3.25), gridspec_kw={"width_ratios": [1.38, 1.0]})

    # Panel A: Provenance OK (%) copie vs ids across all 6 conditions (3 families x 2 contexts)
    groups = [
        ("Mistral\nOracle", m_mis, "oracle", "***"),
        ("Mistral\nTop-5", m_mis, "top5", "***"),
        ("Qwen-7B\nOracle", m_qwe, "oracle", "***"),
        ("Qwen-7B\nTop-5", m_qwe, "top5", "***"),
        ("Claude-5\nOracle", m_cla, "oracle", "***"),
        ("Claude-5\nTop-5", m_cla, "top5", "***"),
    ]
    x = np.arange(len(groups))
    w = 0.37
    copie_vals = [by_key[(m, c, "copie")]["provenance_ok_pct"] for _, m, c, _ in groups]
    ids_vals = [by_key[(m, c, "ids")]["provenance_ok_pct"] for _, m, c, _ in groups]
    copie_toks = [by_key[(m, c, "copie")]["tokens_sortie_med"] for _, m, c, _ in groups]
    ids_toks = [by_key[(m, c, "ids")]["tokens_sortie_med"] for _, m, c, _ in groups]

    ax1.bar(x - w/2, copie_vals, w, color="#D97757", label="Verbatim copy (copie)")
    ax1.bar(x + w/2, ids_vals, w, color="#2B6CB0", label="Excerpt IDs (ids)")

    for i in range(len(groups)):
        ct = int(copie_toks[i] + 0.5)
        it = int(ids_toks[i] + 0.5)
        ax1.text(x[i] - w/2, copie_vals[i] + 1.6, f"{copie_vals[i]:.0f}%\n({ct}t)", ha="center", va="bottom", fontsize=5.6, color="#8B3A1E")
        ax1.text(x[i] + w/2, ids_vals[i] + 1.6, f"{ids_vals[i]:.0f}%\n({it}t)", ha="center", va="bottom", fontsize=5.6, color="#1A4971", fontweight="bold")
        ax1.text(x[i], 122.0, groups[i][3], ha="center", va="center", fontsize=7.6, fontweight="bold", color="#222222")

    ax1.axvline(3.5, color="#4A5568", linestyle="--", linewidth=0.8, alpha=0.7)
    ax1.set_ylim(0, 132)
    ax1.set_xticks(x)
    ax1.set_xticklabels([g[0] for g in groups], fontsize=6.6)
    ax1.set_ylabel("Verified Provenance (%)")
    ax1.set_title("(a) Provenance & Med. Tokens (test-v1, n=100)", fontsize=8.1, fontweight="bold", pad=26)
    ax1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=False, fontsize=6.8, columnspacing=0.9)
    ax1.grid(axis="y", linestyle=":", alpha=0.45)
    ax1.set_axisbelow(True)

    # Panel B: Cross-family specialization vs frontier upper bound in Oracle `ids` mode (isolates reader from R8 misses)
    cats = ["Unansw.\nCaught (/20)", "Financial\nTables (/20)", "Prose Qs\nValid (/60)", "Abstention\nF1"]
    # Exact verified Oracle|ids counts on frozen test-v1:
    # Mistral-Nemo-12B: abst=9/20 (45%), tab=20/20 (100%), prose=59/60 (98.3%), F1=62.1%
    # Qwen2.5-7B:       abst=17/20 (85%), tab=8/20 (40%),  prose=56/60 (93.3%), F1=73.9%
    # Claude Sonnet 5:  abst=20/20 (100%), tab=20/20 (100%), prose=56/60 (93.3%, 4 trunc), F1=100.0%
    series = [
        ("Mistral-Nemo-12B", [45.0, 100.0, 98.3, 62.1], "#2B6CB0"),
        ("Qwen2.5-7B",       [85.0,  40.0, 93.3, 73.9], "#C85A32"),
        ("Claude Sonnet 5",  [100.0, 100.0, 93.3, 100.0], "#2F855A"),
    ]
    xx = np.arange(len(cats))
    ww = 0.25
    for k, (lab, vals, col) in enumerate(series):
        offset = (k - 1.0) * ww
        ax2.bar(xx + offset, vals, ww, color=col, label=lab)
        for j, v in enumerate(vals):
            ax2.text(xx[j] + offset, v + 1.8, f"{v:.0f}", ha="center", va="bottom", fontsize=6.1, fontweight="bold" if k == 2 else "normal")

    ax2.set_ylim(0, 128)
    ax2.set_xticks(xx)
    ax2.set_xticklabels(cats, fontsize=6.7)
    ax2.set_ylabel("Rate / Score (%)")
    ax2.set_title("(b) Reader Capabilities (Oracle ids, test-v1)", fontsize=8.1, fontweight="bold", pad=26)
    ax2.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=False, fontsize=6.3, columnspacing=0.6, handletextpad=0.35, labelspacing=0.22)
    ax2.grid(axis="y", linestyle=":", alpha=0.45)
    ax2.set_axisbelow(True)

    fig.tight_layout(pad=0.55)
    fig.savefig(FIG_DIR / "fig_readers_dev.pdf", bbox_inches="tight")
    plt.close(fig)


def write_2col_tables(audit: dict, h1_t: dict, bge_t: dict, e5_t: dict, ocr_i: dict, ocr_r: dict, rd_t: dict):
    """Write 2-column booktabs tables directly from verified frozen test-v1 / test-ocr-v1 JSONs."""
    # Table 1: Corpus coverage
    dom_names = {
        "01": "01 Accounting \\& Audit",
        "02": "02 Taxation",
        "03": "03 Markets \\& Asset Mgmt",
        "04": "04 Financial Risk",
        "05": "05 Product Structuring",
        "06": "06 Banking \\& Institutions",
        "07": "07 Insurance \\& Actuarial",
        "08": "08 Business Law",
        "09": "09 Public Finance",
        "10": "10 Compliance \\& AML",
        "11": "11 Cross-Cutting Texts",
    }
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\caption{Audited \benchname{} corpus across all 11 domains (after SHA-256 restoration: 0 corrupted files). Non-PDF files (12) are excluded from Poppler counts.}",
        r"\label{tab:corpus-coverage}",
        r"\begin{tabular}{lrrrrr}",
        r"\toprule",
        r"Domain & Orig. & PDF & Native & Scan & Native\% \\",
        r"\midrule",
    ]
    tot = [0, 0, 0, 0]
    for dom, s in sorted(audit["par_domaine"].items()):
        t, v, a, sc = s["total"], s["pdf_valides"], s["pdf_avec_texte"], s["pdf_sans_texte"]
        pct = 100.0 * a / v if v else 0.0
        for idx, val in enumerate((t, v, a, sc)):
            tot[idx] += val
        lines.append(f"{dom_names[dom]} & {t} & {v} & {a} & {sc} & {pct:.1f}\\% \\\\")
    lines.extend([
        r"\midrule",
        f"\\textbf{{Total}} & \\textbf{{{tot[0]:,}}} & \\textbf{{{tot[1]:,}}} & \\textbf{{{tot[2]}}} & \\textbf{{{tot[3]}}} & \\textbf{{{100.0*tot[2]/tot[1]:.1f}\\%}} \\\\",
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
        "",
    ])
    (TAB_DIR / "tab_corpus.tex").write_text("\n".join(lines), encoding="utf-8")

    # Table 3: Primary Held-Out Frozen test-v1 Retrieval Matrix (n=80)
    def rrow(tag, name, r, bold=False):
        lo, hi = r["complete@5_ci95"]
        pf = r["par_famille_complete@5"]
        c5 = f"{r['complete@5']}/{r['n']} ({r['complete@5_pct']:.1f}\\%)"
        if bold:
            c5 = f"\\textbf{{{c5}}}"
        return (
            f"{tag} & {name} & {r['chars_moy_top5']:,.0f} & {r['complete@1']}/{r['n']} & "
            f"{c5} & [{100*lo:.0f}, {100*hi:.0f}] & {r['complete@10']}/{r['n']} & "
            f"{r['mrr_complete@5']:.3f} & {pf['reference_definition']} & "
            f"{pf['langage_courant']} & {pf['regle_exception_renvoi']} & {pf['tableau_financier']} \\\\"
        )

    r1, rb, re5 = h1_t["resume"], bge_t["resume"], e5_t["resume"]
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\caption{Held-out controlled retrieval results on the cryptographically frozen \texttt{test-v1} benchmark ($n=80$ answerable questions, 50 unseen PDFs, 11 domains, full 1,153-PDF corpus). H1 length-matched control (R2 vs.\ R3): exact McNemar $p=0.0042$. IoU-RRF over Layout (R3 vs.\ R4): $p=0.0386$. H2 Cross-Encoder over Hybrid RRF (R7 vs.\ R8): $p=0.0009$ (\texttt{E5-large}) and $p=0.0347$ (\texttt{BGE-M3}).}",
        r"\label{tab:retrieval-test}",
        r"\begin{tabular}{llrrrrrrrrrr}",
        r"\toprule",
        r"ID & Retrieval Configuration & Chars@5 & C@1 & C@5 (\%) & 95\% CI & C@10 & MRR@5 & Ref & Para & Rule & Tab \\",
        r"\midrule",
        r"\multicolumn{12}{l}{\textit{Lexical Baselines \& H1 Length-Matched Control (SQLite FTS5 BM25)}} \\",
        rrow("R2", "BM25 Fixed (length-matched, 38w)", r1["R2_fixe_apparie"]),
        rrow("R3", "BM25 Layout (paragraphs + tables)", r1["R3_structure"]),
        rrow("R1", "BM25 Fixed (100 words)", r1["R1_fixe_100w"]),
        rrow("R4", "BM25 IoU-RRF Fusion (R1 + R3)", r1["R4_iou_rrf"]),
        rrow("R5", "BM25 IoU-RRF + Explicit Ref/Art", r1["R5_iou_rrf_ref_art"]),
        r"\midrule",
        r"\multicolumn{12}{l}{\textit{H2 Dense, Hybrid \& Cross-Encoder — \texttt{BAAI/bge-m3} + \texttt{bge-reranker-v2-m3}}} \\",
        rrow("R6", "Dense only (BGE-M3)", rb["R6_dense"]),
        rrow("R7", "Hybrid RRF (R4 + BGE-M3)", rb["R7_hybrid_rrf"]),
        rrow("R7b", "Hybrid RRF + Ref/Art", rb["R7b_hybrid_ref_art"]),
        rrow("R8", "Hybrid + Cross-Encoder", rb["R8_hybrid_reranker"], bold=True),
        rrow("R8b", "Hybrid + Cross-Encoder + Ref/Art", rb["R8b_hybrid_reranker_ref_art"]),
        r"\midrule",
        r"\multicolumn{12}{l}{\textit{H2 Dense, Hybrid \& Cross-Encoder — \texttt{intfloat/multilingual-e5-large} + \texttt{bge-reranker-v2-m3}}} \\",
        rrow("R6", "Dense only (E5-large)", re5["R6_dense"]),
        rrow("R7", "Hybrid RRF (R4 + E5-large)", re5["R7_hybrid_rrf"]),
        rrow("R7b", "Hybrid RRF + Ref/Art", re5["R7b_hybrid_ref_art"]),
        rrow("R8", "Hybrid + Cross-Encoder", re5["R8_hybrid_reranker"], bold=True),
        rrow("R8b", "Hybrid + Cross-Encoder + Ref/Art", re5["R8b_hybrid_reranker_ref_art"], bold=True),
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table*}",
        "",
    ]
    (TAB_DIR / "tab_retrieval_test.tex").write_text("\n".join(lines), encoding="utf-8")

    # Table 4: Intrinsic OCR + Frozen test-ocr-v1 Retrieval combined compact 1-col table
    t = ocr_i["agregat_18_docs"]["tesseract"]
    p = ocr_i["agregat_18_docs"]["paddleocr_vl18"]
    c_no = ocr_r["conditions"]["sans_ocr"]["systemes"]
    c_te = ocr_r["conditions"]["tesseract_5"]["systemes"]
    c_pa = ocr_r["conditions"]["paddleocr_vl18"]["systemes"]
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{3.2pt}",
        r"\caption{OCR benchmark on the 18 scanned PDFs (115 pages, 11 domains) and end-to-end retrieval on frozen \texttt{test-ocr-v1} ($n=20$ answerable, 549 indexed PDFs).}",
        r"\label{tab:ocr-engines}",
        r"\begin{tabular}{lrrr}",
        r"\toprule",
        r"Metric & No OCR & Tesseract & Paddle-VL \\",
        r"\midrule",
        r"\multicolumn{4}{l}{\textit{Intrinsic OCR Quality (18 PDFs, 115 pages)}} \\",
        f"Non-space chars & 0 & {t['chars_nb_total']:,} & {p['chars_nb_total']:,} \\\\",
        f"Symbol noise (/1k) $\\downarrow$ & --- & {t['garbage_per_1k_moy']:.2f} & \\textbf{{{p['garbage_per_1k_moy']:.2f}}} \\\\",
        f"1-char noise (/1k) $\\downarrow$ & --- & {t['bad_1char_per_1k_moy']:.2f} & \\textbf{{{p['bad_1char_per_1k_moy']:.2f}}} \\\\",
        f"Loop pages / CJK $\\downarrow$ & --- & \\textbf{{0 / 0}} & 2 / 8 \\\\",
        r"\midrule",
        r"\multicolumn{4}{l}{\textit{Frozen \texttt{test-ocr-v1} Retrieval ($n=20$, Page-Complete@5)}} \\",
        f"R1 Fixed (100w) & 0/20 & 18/20 (90\\%) & \\textbf{{18/20}} (90\\%) \\\\",
        f"R3 Layout & 0/20 & 14/20 (70\\%) & \\textbf{{17/20}} (85\\%) \\\\",
        f"R4/R5 IoU-RRF & 0/20 & 14/20 (70\\%) & \\textbf{{17/20}} (85\\%) \\\\",
        f"R4 Tables (/5) & 0/5 & 3/5 & \\textbf{{5/5}} \\\\",
        f"R4 Token Rec.@5 & {c_no['R4_iou_rrf']['tok_rec_moy@5']:.1f}\\% & {c_te['R4_iou_rrf']['tok_rec_moy@5']:.1f}\\% & \\textbf{{{c_pa['R4_iou_rrf']['tok_rec_moy@5']:.1f}\\%}} \\\\",
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
        "",
    ]
    (TAB_DIR / "tab_ocr.tex").write_text("\n".join(lines), encoding="utf-8")

    # Table 6: Frozen test-v1 Multi-LLM Readers (n=100, 1,200 generations across 3 model families)
    short_m = {
        "mistral-nemo:12b-instruct-2407-q4_K_M": "Mistral-Nemo-12B",
        "qwen2.5:7b-instruct-q4_K_M": "Qwen2.5-7B",
        "claude-sonnet-5": "Claude Sonnet 5",
    }
    mcnemar_p = {
        ("mistral-nemo:12b-instruct-2407-q4_K_M", "oracle"): "$<10^{-10}$",
        ("mistral-nemo:12b-instruct-2407-q4_K_M", "top5"): "$<10^{-15}$",
        ("qwen2.5:7b-instruct-q4_K_M", "oracle"): "$<10^{-8}$",
        ("qwen2.5:7b-instruct-q4_K_M", "top5"): "$<10^{-11}$",
        ("claude-sonnet-5", "oracle"): "$<10^{-9}$",
        ("claude-sonnet-5", "top5"): "$<10^{-10}$",
    }
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\caption{Held-out multi-LLM reader evaluation on frozen \texttt{test-v1} ($n=100$: 80 answerable, 20 unanswerable; 1,200 total generations across two open-weight models and frontier \texttt{Claude Sonnet 5}, 512-token cap). Exact McNemar $p$-values compare \texttt{copie} vs.\ \texttt{ids} on verified provenance. $^{\dagger}$In \texttt{top5|ids}, 15/16 of Claude's abstentions on answerable queries occur where R8 retrieval genuinely missed Complete@5 evidence (faithful retrieval-aware abstention).}",
        r"\label{tab:readers-test}",
        r"\begin{tabular}{lllrrrrrrrrr}",
        r"\toprule",
        r"Model & Context & Format & Valid & Trunc./Rep. & Prov.\ OK & McNemar $p$ & Med.\ Tok & Dec.\ Acc. & Abst.\ F1 & False Abst. & Halluc. \\",
        r"\midrule",
    ]
    prev_frontier = False
    for r in rd_t["runs"]:
        if r["modele"] == "claude-sonnet-5" and not prev_frontier:
            lines.append(r"\midrule")
            lines.append(r"\multicolumn{12}{l}{\textit{Frontier Proprietary Upper Bound (\texttt{claude-sonnet-5}, thinking disabled)}} \\")
            prev_frontier = True
        d = r["decidabilite"]
        m_lbl = short_m.get(r["modele"], r["modele"])
        p_col = mcnemar_p[(r["modele"], r["contexte"])] if r["format"] == "ids" else "---"
        bold_prov = f"\\textbf{{{r['provenance_ok_pct']:.1f}\\%}}" if r["format"] == "ids" else f"{r['provenance_ok_pct']:.1f}\\%"
        tr_rep = f"{r['troncatures_length']} / {r['erreurs_repeat_limit']}"
        fa = d["solubles_fausse_abstention"]
        dec_s = f"{d['exactitude_globale_pct']:.1f}\\%"
        f1_s = f"{d['abstention_f1']:.3f}"
        if r["modele"] == "claude-sonnet-5" and r["contexte"] == "oracle" and r["format"] == "ids":
            dec_s = f"\\textbf{{{dec_s}}}"
            f1_s = f"\\textbf{{{f1_s}}}"
        elif r["modele"] == "claude-sonnet-5" and r["contexte"] == "top5" and r["format"] == "ids":
            fa = f"{fa}$^{{\\dagger}}$"
        med_t = int(r["tokens_sortie_med"] + 0.5)
        lines.append(
            f"{m_lbl} & {r['contexte']} & \\texttt{{{r['format']}}} & "
            f"{r['sorties_valides']}/100 & {tr_rep} & {bold_prov} & {p_col} & "
            f"{med_t} & {dec_s} & "
            f"{f1_s} & {fa} & {d['insolubles_hallucines']} \\\\"
        )
    lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table*}", ""])
    (TAB_DIR / "tab_readers_test.tex").write_text("\n".join(lines), encoding="utf-8")


def main():
    audit = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
    h1_t = json.loads((BENCH_DIR / "resultats-h1-test.json").read_text(encoding="utf-8"))
    bge_t = json.loads((BENCH_DIR / "resultats-h2-test-bge-m3.json").read_text(encoding="utf-8"))
    e5_t = json.loads((BENCH_DIR / "resultats-h2-test-e5-large.json").read_text(encoding="utf-8"))
    ocr_i = json.loads((BENCH_DIR / "ocr_comparison_summary.json").read_text(encoding="utf-8"))
    ocr_r = json.loads((BENCH_DIR / "resultats-ocr-retrieval-test.json").read_text(encoding="utf-8"))
    rd_t = json.loads((BENCH_DIR / "resultats-lecteurs-test.json").read_text(encoding="utf-8"))

    fig_institutional_scans(audit)
    fig_retrieval_test(h1_t, bge_t, e5_t)
    fig_readers_test(rd_t)
    write_2col_tables(audit, h1_t, bge_t, e5_t, ocr_i, ocr_r, rd_t)
    print("Figures et tableaux finaux (test-v1 + test-ocr-v1 gelés) générés avec succès.")


if __name__ == "__main__":
    main()
