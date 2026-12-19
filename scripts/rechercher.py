"""Recherche locale de passages dans les originaux PDF du catalogue Dira."""
import argparse
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
RECHERCHE = ROOT / "research"
sys.path.insert(0, str(RECHERCHE / "experience-bm25"))
sys.path.insert(0, str(RECHERCHE / "experience-lecture"))

from comparer import chercher, indexer
from fusion import fusionner
from lire import original, passages
from references import classer, index_references


def ouvrir_index(cache, docs, manifest, version):
    destination = cache / "recherche.sqlite"
    if destination.is_file():
        with closing(sqlite3.connect(destination)) as db:
            etat = db.execute("SELECT version FROM provenance").fetchone()
            if etat == (version,):
                return destination
    with TemporaryDirectory(prefix="construction-", dir=cache) as temporaire:
        fichier = Path(temporaire) / "recherche.sqlite"
        db = sqlite3.connect(fichier)
        try:
            indexer(db, docs.values(), manifest, cache)
            db.execute("CREATE TABLE provenance(version TEXT NOT NULL)")
            db.execute("INSERT INTO provenance VALUES (?)", (version,))
            db.commit()
        finally:
            db.close()
        fichier.replace(destination)
    return destination


def rechercher(db, question, cache, docs, refs):
    precedent = fusionner([chercher(db, mode, question) for mode in ("fixe", "structure")])
    hits, mentions, cibles, article = classer(db, question, precedent, refs, cache, True)
    pieces = passages(hits, docs)
    for rang, (piece, (key, _)) in enumerate(zip(pieces, hits), 1):
        texte_pdf, _ = original(ROOT / piece["original"], key)
        if texte_pdf != (cache / (key + ".txt")).read_text(encoding="utf-8"):
            raise ValueError(f"Extraction différente pour {piece['original']}. Repréparez le cache.")
        piece.update(rang=rang, empreinte_sha256=key, url_source=docs[key]["url_source"],
                     document_cible=key in cibles)
    return {"question": question, "mode": "extraits", "article_prioritaire": article,
            "references_reconnues": [{"type": type_acte, "numero": "-".join(numero)}
                                     for type_acte, numero in sorted(mentions)],
            "documents_cibles": sorted(cibles), "passages": pieces}


def texte(resultat):
    if not resultat["passages"]:
        return "Aucun passage trouvé dans l’index local."
    lignes = ["Passages trouvés dans les PDF archivés"]
    for passage in resultat["passages"]:
        lignes.append(f"\n{passage['rang']}. {passage['titre']}")
        for fr in passage["fragments"]:
            page = f"p. {fr['page_debut']}"
            if fr["page_fin"] != fr["page_debut"]:
                page += f"–{fr['page_fin']}"
            lignes.extend([f"{page} · {passage['original']}#page={fr['page_debut']}", fr["texte"].strip()])
    return "\n".join(lignes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/dira/recherche",
                        help="Dossier préparé par extraire.py (par défaut ~/.cache/dira/recherche).")
    parser.add_argument("--json", action="store_true", help="Renvoyer des résultats structurés.")
    parser.add_argument("question", nargs="+", help="Une ou plusieurs questions entre guillemets.")
    args = parser.parse_args()
    catalogue = (ROOT / "metadata/documents.jsonl").read_bytes()
    manifeste = args.cache / "manifest.json"
    if not manifeste.is_file():
        parser.error("Manifest manquant. Préparez le dossier avec research/experience-bm25/extraire.py.")
    manifest = manifeste.read_bytes()
    etat = json.loads(manifest)
    docs = {d["empreinte_sha256"]: d for d in map(json.loads, catalogue.splitlines())}
    if docs.keys() != etat.keys():
        parser.error("Le cache et le catalogue contiennent des documents différents. Repréparez le cache.")
    version = hashlib.sha256(catalogue + manifest + (RECHERCHE / "experience-bm25/comparer.py").read_bytes()).hexdigest()
    fichier = ouvrir_index(args.cache, docs, etat, version)
    refs = index_references(d for key, d in docs.items() if etat[key] == "extrait")
    with closing(sqlite3.connect(fichier)) as db:
        resultats = [rechercher(db, question, args.cache, docs, refs) for question in args.question]
    if args.json:
        print(json.dumps(resultats, ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(texte(resultat) for resultat in resultats))


if __name__ == "__main__":
    main()
