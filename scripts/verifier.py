#!/usr/bin/env python3
"""Vérifie les octets archivés et la cohérence des quatre exports de l’index."""

import argparse
import csv
import hashlib
import json
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from commun import ROOT, now


def inspecte(row):
    path = ROOT / row["chemin_local"]
    if not path.is_file():
        return path, "original absent"
    if path.stat().st_size != row["taille_octets"]:
        return path, "taille différente"
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != row["empreinte_sha256"]:
            return path, "empreinte SHA-256 différente"
    if row["controle_integrite"] not in {"ouvert_pdfinfo", "parse_html", "format_ouvert"}:
        return path, f"lecture du format à vérifier ({row['controle_integrite']})"
    if row["chemin_texte"] and not (ROOT / row["chemin_texte"]).is_file():
        return path, "représentation texte absente"
    return path, None


def run(args):
    folder = ROOT / "metadata"
    documents = json.loads((folder / "documents.json").read_text(encoding="utf-8"))
    rows_jsonl = [json.loads(line) for line in (folder / "documents.jsonl").read_text(encoding="utf-8").splitlines()]
    with (folder / "documents.csv").open(encoding="utf-8-sig", newline="") as file:
        rows_csv = list(csv.DictReader(file))
    with sqlite3.connect(folder / "documents.sqlite") as indexed:
        index_health = indexed.execute("PRAGMA integrity_check").fetchone()[0]
        sql_files = indexed.execute("SELECT identifiant,empreinte_sha256,chemin_local,taille_octets FROM documents").fetchall()
        foreign = indexed.execute("PRAGMA foreign_key_check").fetchall()
    original_keys = {(row["identifiant"], row["empreinte_sha256"], row["chemin_local"], row["taille_octets"]) for row in documents}
    csv_keys = {(r["identifiant"], r["empreinte_sha256"], r["chemin_local"], int(r["taille_octets"])) for r in rows_csv}
    exports_ok = bool(documents) and len(original_keys) == len(documents) == len(rows_csv) == len(sql_files) and documents == rows_jsonl and original_keys == csv_keys == set(sql_files) and index_health == "ok" and not foreign
    with sqlite3.connect(args.etat) as collection:
        states = dict(collection.execute("SELECT state,count(*) FROM jobs GROUP BY state"))
        paths = collection.execute("SELECT 'sha256:'||sha,sha,path,bytes FROM paths").fetchall()
        records = collection.execute("SELECT count(*) FROM observations").fetchone()[0]
        times = collection.execute("SELECT min(date_telechargement),max(date_telechargement) FROM paths").fetchone()
        if args.depuis:
            recents = collection.execute("SELECT count(*) FROM paths WHERE date_telechargement >= ?", (args.depuis,)).fetchone()[0]
            repris = collection.execute("""SELECT count(DISTINCT actuel.url) FROM events actuel
                WHERE actuel.date >= ? AND actuel.state='telecharge' AND EXISTS (
                  SELECT 1 FROM events ancien WHERE ancien.url=actuel.url AND ancien.state='echec' AND ancien.date < ?
                )""", (args.depuis, args.depuis)).fetchone()[0]
    exact_snapshot = original_keys == set(paths)
    with ThreadPoolExecutor(max_workers=args.parallelisme) as pool:
        anomalies = [(str(path.relative_to(ROOT)), warning) for path, warning in pool.map(inspecte, documents) if warning]
    physical = {
        str(item.relative_to(ROOT))
        for directory in ROOT.glob("[0-9][0-9]_*")
        for item in directory.rglob("*")
        if item.is_file() and item.suffix.lower().lstrip(".") in {"pdf", "doc", "docx", "xls", "xlsx", "ods", "odt", "csv", "html"}
    }
    unindexed = sorted(physical - {row["chemin_local"] for row in documents})
    types = Counter(row["format"] for row in documents)
    size = sum(row["taille_octets"] for row in documents)
    output = [
        "# Vérification des téléchargements",
        "",
        f"Contrôle effectué le {now()}. Horodatage de Casablanca.",
        "",
        f"- {len(documents)} originaux contrôlés, pour {format(size, ',').replace(',', ' ')} octets.",
        f"- Formats archivés {', '.join(f'{value} {key.upper()}' for key, value in sorted(types.items()))}.",
        f"- Première et dernière conservation d’un original dans cet état de collecte, {times[0]} et {times[1]}.",
        f"- {records} occurrences URL–SHA-256. {records - len(paths)} occurrences correspondent à des octets déjà présents.",
        f"- {'Quatre exports cohérents' if exports_ok and exact_snapshot else 'Écart constaté entre les exports ou avec l’état de collecte'}.",
        f"- {len(anomalies)} anomalies de contrôle et {len(unindexed)} originaux présents hors de l’instantané.",
        f"- File de reprise à l’instantané, {states.get('pending', 0)} URL en attente, {states.get('echec', 0)} en échec, "
        f"{states.get('restriction', 0)} restreintes et {states.get('verification_manuelle', 0)} à vérifier manuellement.",
        "",
    ]
    if args.depuis:
        output.extend(["## Résultat de la relance", "", f"- {recents} nouveaux originaux depuis le {args.depuis}.",
                       f"- {repris} URL précédemment en échec ont livré un document à la même adresse.",
                       f"- {states.get('resolu_fichier', 0)} fiches CIMA en échec ont été rapprochées d’un fichier direct archivé.", ""])
    if anomalies:
        output.extend(["## Anomalies", "", *(f"- `{path}` — {warning}" for path, warning in anomalies), ""])
    if unindexed:
        output.extend(["## Originaux hors de l’instantané", "", *(f"- `{path}`" for path in unindexed), ""])
    report = ROOT / "logs" / "verification_telechargements.md"
    report.write_text("\n".join(output), encoding="utf-8")
    print("\n".join(output[:13]))
    if not exports_ok or not exact_snapshot or anomalies:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--etat", type=Path, default=ROOT / "metadata" / "collecte_unifiee.sqlite")
    parser.add_argument("--parallelisme", type=int, default=8)
    parser.add_argument("--depuis", help="Horodatage ISO 8601 de début pour les chiffres de reprise")
    run(parser.parse_args())
