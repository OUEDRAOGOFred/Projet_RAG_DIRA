"""Pipeline OCR neuronal (VLM Qwen2.5-VL-7B-Instruct sur GPU Colab Pro) sur les 18 PDF scannés
de `candidats-ocr.csv`, pour comparer directement Tesseract 5 CPU vs OCR neuronal moderne.

Installation sur Colab Pro (L4 / A100) :
    pip install -q transformers accelerate qwen-vl-utils pillow

Usage :
    python3 -B research/benchmark-v2/ocr_gpu_vlm.py \
        --modele Qwen/Qwen2.5-VL-7B-Instruct \
        --sortie research/benchmark-v2/ocr-textes-vlm \
        --reprendre
"""
import argparse
import csv
import hashlib
import json
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent

PROMPT_OCR = (
    "Transcris fidèlement et intégralement le texte français de cette page de document juridique ou financier officiel. "
    "Conserve les numéros d'articles, titres, chiffres, montants, pourcentages et la structure des tableaux (en colonnes alignées ou texte lisible). "
    "Ne résume pas, ne commente pas, n'ajoute rien qui ne figure pas sur l'image."
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modele", default="Qwen/Qwen2.5-VL-7B-Instruct")
    parser.add_argument("--candidats", type=Path, default=OUT_DIR / "candidats-ocr.csv")
    parser.add_argument("--sortie", type=Path, default=OUT_DIR / "ocr-textes-vlm")
    parser.add_argument("--dpi", type=int, default=180)
    parser.add_argument("--max-new-tokens", type=int, default=2048)
    parser.add_argument("--reprendre", action="store_true")
    parser.add_argument("--limite", type=int, default=0)
    args = parser.parse_args()

    import torch
    from PIL import Image
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

    args.sortie.mkdir(parents=True, exist_ok=True)
    with args.candidats.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if args.limite:
        rows = rows[: args.limite]

    manifest_path = OUT_DIR / "ocr-manifest-vlm.json"
    deja = {}
    if args.reprendre and manifest_path.is_file():
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
        for item in old.get("documents", []):
            fp = Path(item["fichier_texte"])
            if not fp.is_absolute():
                fp = ROOT / fp
            if item.get("statut") == "ok" and fp.is_file():
                deja[item["empreinte_sha256"]] = item

    a_faire = [r for r in rows if r["empreinte_sha256"] not in deja]
    print(f"Documents à OCRiser via {args.modele} : {len(a_faire)} / {len(rows)}")

    if a_faire:
        print(f"Chargement de {args.modele} en bfloat16 sur GPU...")
        model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
            args.modele,
            torch_dtype=torch.bfloat16,
            device_map="auto",
        )
        processor = AutoProcessor.from_pretrained(
            args.modele,
            min_pixels=256 * 28 * 28,
            max_pixels=1280 * 28 * 28,
        )

        for idx, row in enumerate(a_faire, 1):
            key = row["empreinte_sha256"]
            pdf_path = ROOT / row["chemin_local"]
            t0 = time.time()
            pages_txt = []
            with TemporaryDirectory(prefix="dira-vlm-ocr-") as tmp:
                tmp_dir = Path(tmp)
                subprocess.check_call(
                    ["pdftoppm", "-r", str(args.dpi), "-png", str(pdf_path), str(tmp_dir / "page")],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                images = sorted(tmp_dir.glob("page-*.png"))
                for img_p in images:
                    image = Image.open(img_p).convert("RGB")
                    messages = [{
                        "role": "user",
                        "content": [
                            {"type": "image", "image": image},
                            {"type": "text", "text": PROMPT_OCR},
                        ],
                    }]
                    text_prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
                    inputs = processor(text=[text_prompt], images=[image], padding=True, return_tensors="pt").to(model.device)
                    with torch.inference_mode():
                        out_ids = model.generate(**inputs, max_new_tokens=args.max_new_tokens, do_sample=False)
                    gen_ids = out_ids[:, inputs.input_ids.shape[1] :]
                    page_out = processor.batch_decode(gen_ids, skip_special_tokens=True)[0].strip()
                    pages_txt.append(page_out)

            full_text = "\f".join(pages_txt) + ("\f" if pages_txt else "")
            out_txt = args.sortie / f"{key}.txt"
            out_txt.write_text(full_text, encoding="utf-8")
            rec = {
                "empreinte_sha256": key,
                "domaine": row["domaine"],
                "institution_source": row["institution_source"],
                "titre_officiel": row["titre_officiel"],
                "chemin_local": row["chemin_local"],
                "statut": "ok",
                "modele": args.modele,
                "pages_ocr": len(pages_txt),
                "chars_non_blancs": len("".join(full_text.split())),
                "duree_sec": round(time.time() - t0, 1),
                "fichier_texte": str(out_txt.resolve().relative_to(ROOT)) if out_txt.resolve().is_relative_to(ROOT) else str(out_txt),
            }
            deja[key] = rec
            print(f"[{idx}/{len(a_faire)}] OK {len(pages_txt)}p en {rec['duree_sec']}s : {Path(row['chemin_local']).name[:60]}")
            # Sauvegarde incrémentale
            docs_ordered = [deja[r["empreinte_sha256"]] for r in rows if r["empreinte_sha256"] in deja]
            manifest_path.write_text(
                json.dumps({"modele": args.modele, "dpi": args.dpi, "documents": docs_ordered}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

    print(f"Manifest VLM OCR prêt : {manifest_path}")


if __name__ == "__main__":
    main()
