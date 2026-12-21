"""Exécute l'OCR Tesseract (français) sur le slice de PDF scannés sélectionnés dans `candidats-ocr.csv`.

Produit des fichiers texte séparés par saut de page (`\\f`) compatibles avec Poppler/BM25,
ainsi qu'un manifeste de qualité OCR (confiance moyenne par document, nombre de mots, pages).
"""
import argparse
import csv
import hashlib
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent


def ocr_pdf(row, dest_dir: Path, dpi: int, lang: str):
    key = row["empreinte_sha256"]
    pdf_path = ROOT / row["chemin_local"]
    with pdf_path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != key:
            return {"empreinte_sha256": key, "statut": "empreinte_differente"}

    out_txt = dest_dir / f"{key}.txt"
    pages_text = []
    confs = []
    total_words = 0

    with TemporaryDirectory(prefix="dira-ocr-") as tmp:
        tmp_dir = Path(tmp)
        prefix = tmp_dir / "page"
        render = subprocess.run(
            ["pdftoppm", "-r", str(dpi), "-png", str(pdf_path), str(prefix)],
            capture_output=True,
            timeout=300,
        )
        if render.returncode != 0:
            return {"empreinte_sha256": key, "chemin_local": row["chemin_local"], "statut": "erreur_pdftoppm"}

        images = sorted(tmp_dir.glob("page-*.png"))
        env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
        for img in images:
            base = img.with_suffix("")
            # Un seul passage Tesseract produit à la fois .txt et .tsv
            subprocess.run(
                ["tesseract", str(img), str(base), "-l", lang, "--psm", "6", "txt", "tsv"],
                capture_output=True,
                env=env,
                timeout=120,
            )
            txt_p = base.with_suffix(".txt")
            tsv_p = base.with_suffix(".tsv")
            pages_text.append(txt_p.read_text(encoding="utf-8", errors="replace") if txt_p.is_file() else "")
            if tsv_p.is_file():
                for line in tsv_p.read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
                    cols = line.split("\t")
                    if len(cols) >= 12 and cols[11].strip():
                        try:
                            c = float(cols[10])
                            if c >= 0:
                                confs.append(c)
                                total_words += 1
                        except ValueError:
                            pass

    full_text = "\f".join(pages_text) + ("\f" if pages_text else "")
    out_txt.write_text(full_text, encoding="utf-8")
    return {
        "empreinte_sha256": key,
        "domaine": row["domaine"],
        "institution_source": row["institution_source"],
        "titre_officiel": row["titre_officiel"],
        "chemin_local": row["chemin_local"],
        "statut": "ok",
        "pages_ocr": len(pages_text),
        "mots_reconnus": total_words,
        "chars_non_blancs": len("".join(full_text.split())),
        "confiance_moyenne": round(sum(confs) / len(confs), 2) if confs else 0.0,
        "fichier_texte": str(out_txt.relative_to(ROOT)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidats", type=Path, default=OUT_DIR / "candidats-ocr.csv")
    parser.add_argument("--sortie", type=Path, default=OUT_DIR / "ocr-textes")
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--lang", default="fra")
    parser.add_argument("--limite", type=int, default=0, help="Limiter le nombre de PDF traités (0 = tous).")
    parser.add_argument("--reprendre", action="store_true", help="Réutiliser les documents déjà OCRisés dans ocr-manifest.json.")
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 2))
    args = parser.parse_args()

    # Vérifier la présence du modèle linguistique fra
    langs = subprocess.check_output(["tesseract", "--list-langs"], text=True, stderr=subprocess.STDOUT)
    if args.lang not in langs.splitlines():
        raise SystemExit(
            f"Modèle Tesseract '{args.lang}' absent. Langues installées : {langs.strip()}. "
            "Installez tesseract-ocr-fra ou utilisez --lang eng."
        )

    args.sortie.mkdir(parents=True, exist_ok=True)
    with args.candidats.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if args.limite:
        rows = rows[: args.limite]

    manifest_path = OUT_DIR / "ocr-manifest.json"
    deja = {}
    if args.reprendre and manifest_path.is_file():
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
        for item in old.get("documents", []):
            if item.get("statut") == "ok" and (ROOT / item["fichier_texte"]).is_file():
                deja[item["empreinte_sha256"]] = item

    a_faire = [r for r in rows if r["empreinte_sha256"] not in deja]
    nouveaux = {}
    if a_faire:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for res in pool.map(lambda r: ocr_pdf(r, args.sortie, args.dpi, args.lang), a_faire):
                nouveaux[res["empreinte_sha256"]] = res

    results = [deja.get(r["empreinte_sha256"]) or nouveaux[r["empreinte_sha256"]] for r in rows]

    manifest_path.write_text(
        json.dumps({"dpi": args.dpi, "lang": args.lang, "documents": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    ok = [r for r in results if r.get("statut") == "ok"]
    print(json.dumps({
        "traites": len(results),
        "reussis": len(ok),
        "pages_totales": sum(r["pages_ocr"] for r in ok),
        "mots_totaux": sum(r["mots_reconnus"] for r in ok),
        "confiance_moyenne_globale": round(sum(r["confiance_moyenne"] for r in ok) / len(ok), 2) if ok else 0.0,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
