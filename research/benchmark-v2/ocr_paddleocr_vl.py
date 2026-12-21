"""Pipeline OCR neuronal spécialisé (PaddlePaddle/PaddleOCR-VL-1.8, 0.9B) sur GPU
pour les 18 PDF scannés de `candidats-ocr.csv` (115 pages sur les 11 domaines).

Utilise l'API native `transformers >= 5.25` (AutoModelForImageTextToText, bfloat16)
avec inférence par lots de pages (`--batch-size 4`) et reprise incrémentale (`--reprendre`).
"""
import argparse
import csv
import json
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modele", default="PaddlePaddle/PaddleOCR-VL-1.8")
    parser.add_argument("--candidats", type=Path, default=OUT_DIR / "candidats-ocr.csv")
    parser.add_argument("--sortie", type=Path, default=OUT_DIR / "ocr-textes-paddleocr-vl18")
    parser.add_argument("--manifest", type=Path, default=OUT_DIR / "ocr-manifest-paddleocr-vl18.json")
    parser.add_argument("--dpi", type=int, default=180)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--max-new-tokens", type=int, default=2048)
    parser.add_argument("--reprendre", action="store_true")
    parser.add_argument("--limite", type=int, default=0)
    args = parser.parse_args()

    import torch
    from PIL import Image
    from transformers import AutoModelForImageTextToText, AutoProcessor

    args.sortie.mkdir(parents=True, exist_ok=True)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    with args.candidats.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if args.limite:
        rows = rows[: args.limite]

    deja = {}
    if args.reprendre and args.manifest.is_file():
        old = json.loads(args.manifest.read_text(encoding="utf-8"))
        for item in old.get("documents", []):
            fp = Path(item["fichier_texte"])
            if not fp.is_absolute():
                fp = ROOT / fp
            if item.get("statut") == "ok" and fp.is_file():
                deja[item["empreinte_sha256"]] = item

    a_faire = [r for r in rows if r["empreinte_sha256"] not in deja]
    print(f"PaddleOCR-VL ({args.modele}) : {len(a_faire)} / {len(rows)} documents à traiter", flush=True)

    if a_faire:
        t_load = time.time()
        processor = AutoProcessor.from_pretrained(args.modele)
        if getattr(processor, "tokenizer", None) is not None:
            processor.tokenizer.padding_side = "left"
        model = AutoModelForImageTextToText.from_pretrained(
            args.modele, dtype=torch.bfloat16
        ).to("cuda").eval()
        print(f"Modèle chargé en {time.time() - t_load:.1f}s (batch_size={args.batch_size})", flush=True)

        img_kwargs = {
            "images_kwargs": {
                "size": {
                    "shortest_edge": processor.image_processor.size["shortest_edge"],
                    "longest_edge": 1280 * 28 * 28,
                }
            }
        }
        eos_id = processor.tokenizer.eos_token_id

        for idx, row in enumerate(a_faire, 1):
            key = row["empreinte_sha256"]
            pdf_path = ROOT / row["chemin_local"]
            t0 = time.time()
            pages_txt = []

            with TemporaryDirectory(prefix="dira-paddle-ocr-") as tmp:
                tmp_dir = Path(tmp)
                subprocess.check_call(
                    ["pdftoppm", "-r", str(args.dpi), "-png", str(pdf_path), str(tmp_dir / "page")],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                images = sorted(tmp_dir.glob("page-*.png"))
                for start in range(0, len(images), args.batch_size):
                    batch_paths = images[start : start + args.batch_size]
                    msgs = [
                        [{
                            "role": "user",
                            "content": [
                                {"type": "image", "image": Image.open(p).convert("RGB")},
                                {"type": "text", "text": "OCR:"},
                            ],
                        }]
                        for p in batch_paths
                    ]
                    inputs = processor.apply_chat_template(
                        msgs,
                        add_generation_prompt=True,
                        tokenize=True,
                        padding=True,
                        return_dict=True,
                        return_tensors="pt",
                        processor_kwargs=img_kwargs,
                    ).to("cuda")
                    prompt_len = inputs["input_ids"].shape[-1]
                    with torch.inference_mode():
                        out = model.generate(
                            **inputs,
                            max_new_tokens=args.max_new_tokens,
                            do_sample=False,
                        )
                    for row_ids in out[:, prompt_len:].tolist():
                        # Couper au premier EOS
                        if eos_id in row_ids:
                            row_ids = row_ids[: row_ids.index(eos_id)]
                        pages_txt.append(processor.decode(row_ids, skip_special_tokens=True).strip())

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
            print(
                f"[{idx}/{len(a_faire)}] OK {len(pages_txt)}p en {rec['duree_sec']}s "
                f"({rec['chars_non_blancs']} car.) : {Path(row['chemin_local']).name[:58]}",
                flush=True,
            )
            docs_ordered = [deja[r["empreinte_sha256"]] for r in rows if r["empreinte_sha256"] in deja]
            args.manifest.write_text(
                json.dumps({"modele": args.modele, "dpi": args.dpi, "batch_size": args.batch_size, "documents": docs_ordered}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

    total_p = sum(d["pages_ocr"] for d in deja.values())
    total_s = sum(d["duree_sec"] for d in deja.values())
    print(f"TERMINÉ : {len(deja)}/{len(rows)} docs, {total_p} pages en {total_s:.1f}s ({total_s/max(1,total_p):.2f} s/page)", flush=True)


if __name__ == "__main__":
    main()
