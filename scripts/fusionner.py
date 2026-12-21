#!/usr/bin/env python3
"""Réunit les journaux de collecte de lots indépendants sans perdre leurs occurrences."""

import argparse
import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
from urllib.parse import quote

from collecter import SCHEMA
from commun import ROOT


def richer(current, incoming):
    weights = ("titre", "reference", "source_verification_statut", "date_adoption", "institution_emettrice", "titre_source")
    return sum(bool(incoming.get(key)) for key in weights) >= sum(bool(current.get(key)) for key in weights)


def merge_job(target, row):
    row = dict(row)
    key = row["url"]
    current = target.execute("SELECT * FROM jobs WHERE url=?", (key,)).fetchone()
    if current:
        current = dict(current)
        incoming_data, current_data = json.loads(row["data"]), json.loads(current["data"])
        config = row if (row["priority"], row["depth"]) < (current["priority"], current["depth"]) or richer(current_data, incoming_data) else current
        previous_success = current["state"] in {"telecharge", "explore", "inchange"}
        new_success = row["state"] in {"telecharge", "explore", "inchange"}
        newest = max((current, row), key=lambda candidate: candidate["visited"] or "")
        if (previous_success or new_success) and current["kind"] == row["kind"]:
            newest = max((candidate for candidate in (current, row) if candidate["state"] in {"telecharge", "explore", "inchange"}), key=lambda candidate: candidate["visited"] or "")
        row = {**newest, **{name: config[name] for name in ("kind", "priority", "depth", "data")}}
    target.execute(
        """INSERT INTO jobs VALUES (:url,:kind,:priority,:depth,:data,:state,:etag,:modified,:visited,:last_url,:detail)
        ON CONFLICT(url) DO UPDATE SET kind=excluded.kind,priority=excluded.priority,depth=excluded.depth,data=excluded.data,
        state=excluded.state,etag=excluded.etag,modified=excluded.modified,visited=excluded.visited,
        last_url=excluded.last_url,detail=excluded.detail""", row,
    )


def partial_directory(db_file):
    namespace = hashlib.sha256(str(db_file.resolve()).encode()).hexdigest()[:12]
    return ROOT / "logs" / "partiels" / namespace


def merge_partials(source, output, target):
    destination = partial_directory(output)
    source_folder = partial_directory(source)
    if not source_folder.is_dir():
        return
    destination.mkdir(exist_ok=True, parents=True)
    unfinished = {hashlib.sha256(row[0].encode()).hexdigest() for row in target.execute(
        "SELECT url FROM jobs WHERE state IN ('pending','echec')")}
    for original in source_folder.glob("*.part"):
        if original.stem not in unfinished:
            continue
        metadata = original.with_suffix(".json")
        copy = destination / original.name
        note = copy.with_suffix(".json")
        temporary = copy.with_suffix(".merge")
        try:
            source_text = metadata.read_text(encoding="utf-8")
            if not json.loads(source_text).get("validator"):
                continue
            size = original.stat().st_size
            if not size or copy.exists() and (not note.exists() or note.read_text(encoding="utf-8") != source_text or copy.stat().st_size >= size):
                continue
            shutil.copyfile(original, temporary)
            if temporary.stat().st_size != size or original.stat().st_size != size or source_text != metadata.read_text(encoding="utf-8"):
                continue
            temporary.replace(copy)
            note.write_text(source_text, encoding="utf-8")
        except (FileNotFoundError, ValueError):
            continue
        finally:
            temporary.unlink(missing_ok=True)


def merge(source, target):
    tag = str(source.resolve())
    with sqlite3.connect(f"file:{quote(tag)}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        for row in db.execute("SELECT * FROM seeds"):
            target.execute("INSERT OR REPLACE INTO seeds VALUES (?,?,?)", tuple(row))
        for row in db.execute("SELECT * FROM jobs"):
            merge_job(target, row)
        for row in db.execute("SELECT * FROM paths"):
            selected = target.execute("SELECT path FROM paths WHERE sha = ?", (row["sha"],)).fetchone()
            if selected and row["path"] != selected["path"]:
                continue
            target.execute("INSERT OR IGNORE INTO paths VALUES (?,?,?,?,?)", tuple(row))
        for row in db.execute("SELECT * FROM observations"):
            target.execute("INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?)", tuple(row))
        for row in db.execute("SELECT * FROM leads"):
            target.execute("INSERT OR IGNORE INTO leads VALUES (?,?,?)", tuple(row))
        for row in db.execute("SELECT * FROM events"):
            note = target.execute("INSERT OR IGNORE INTO lots VALUES (?,?)", (tag, row["id"]))
            if note.rowcount:
                target.execute(
                    "INSERT INTO events(date,url,institution,state,final_url,detail,bytes) VALUES (?,?,?,?,?,?,?)",
                    tuple(row)[1:],
                )
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='extraction'").fetchone():
            target.execute("CREATE TABLE IF NOT EXISTS extraction (sha TEXT PRIMARY KEY, cle TEXT, donnees TEXT)")
            for row in db.execute("SELECT * FROM extraction"):
                target.execute("INSERT OR IGNORE INTO extraction VALUES (?,?,?)", tuple(row))


def main(args):
    output = args.sortie.resolve()
    if any(file.resolve() == output for file in args.sources):
        raise SystemExit("La sortie ne peut pas être un lot d’origine.")
    with sqlite3.connect(output) as target:
        target.row_factory = sqlite3.Row
        target.executescript(SCHEMA)
        target.execute("CREATE TABLE IF NOT EXISTS lots (source TEXT, id INTEGER, PRIMARY KEY(source,id))")
        for source in args.sources:
            merge(source, target)
        for source in args.sources:
            merge_partials(source, output, target)
        target.commit()
        print(target.execute("SELECT count(*) FROM paths").fetchone()[0], "originaux uniques après fusion.")
        if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("La base de collecte est incohérente")
        target.execute("PRAGMA wal_checkpoint(TRUNCATE)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sortie", type=Path, required=True)
    parser.add_argument("sources", type=Path, nargs="+")
    main(parser.parse_args())
