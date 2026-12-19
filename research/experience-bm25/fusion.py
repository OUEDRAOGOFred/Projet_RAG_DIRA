"""Fusion des deux listes BM25 archivées, puis notation sur le pilote."""
import argparse
import csv
import hashlib
import json
import subprocess
from pathlib import Path

from comparer import PILOTE, ROOT, couvert, lire

DOSSIER = Path(__file__).resolve().parent
RANGS = "resultats_top5_sha256_et_positions"


def longueur(hit):
    return sum(b - a for a, b in hit[1])


def recouvrement(x, y):
    if x[0] != y[0]:
        return 0.0
    intersection = sum(max(0, min(b, d) - max(a, c))
                       for a, b in x[1] for c, d in y[1])
    return intersection / (longueur(x) + longueur(y) - intersection)


def fusionner(listes):
    candidats = []
    for origine, liste in enumerate(listes):
        autre = listes[1 - origine]
        for rang, hit in enumerate(liste, 1):
            soutien = max((recouvrement(hit, voisin) / (60 + position)
                           for position, voisin in enumerate(autre, 1)), default=0)
            candidats.append((1 / (60 + rang) + soutien, rang, origine, hit))
    candidats.sort(key=lambda c: (-c[0], c[1], c[2]))
    retenus = []
    for seuil in (0.8, 1.0):
        for _, _, _, hit in candidats:
            if all(recouvrement(hit, h) < seuil for h in retenus):
                retenus.append(hit)
                if len(retenus) == 5:
                    return retenus
    return retenus


def positions(sources):
    offsets = {}
    for source in sources.values():
        path = ROOT / source['chemin_local']
        key = source['empreinte_sha256']
        if hashlib.sha256(path.read_bytes()).hexdigest() != key:
            raise ValueError(f'Empreinte différente : {path}')
        pages = subprocess.check_output(['pdftotext', '-enc', 'UTF-8', '-layout',
                                         str(path), '-']).decode().removesuffix('\f').split('\f')
        debut = 0
        offsets[key] = []
        for page in pages:
            offsets[key].append(debut)
            debut += len(page) + 1
    return offsets


def mesurer(question, hits, offsets, sources):
    if not question['preuves']:
        return ['', '', '']
    ensembles = [question['preuves'], *question.get('preuves_alternatives', [])]
    documents = {sources[a['source']]['empreinte_sha256'] for jeu in ensembles for a in jeu}
    couverts = [[couvert(a, hits, offsets, sources) for a in jeu] for jeu in ensembles]
    return [int(any(doc in documents for doc, _ in hits)),
            int(any(map(any, couverts))), int(any(map(all, couverts)))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--classements', type=Path, default=DOSSIER / 'resultats.csv')
    parser.add_argument('--sortie', type=Path, default=DOSSIER / 'fusion.csv')
    args = parser.parse_args()
    with args.classements.open() as fichier:
        lignes = {(r['id'], r['methode']): r for r in csv.DictReader(fichier)}
    sources = json.loads((PILOTE / 'sources.json').read_text())
    offsets = positions(sources)
    with args.sortie.open('w', newline='') as fichier:
        sortie = csv.writer(fichier)
        sortie.writerow(['id','famille','document_top5','passage_top5','complet_top5',
                         'caracteres_fixe','caracteres_structure','caracteres_fusion',RANGS])
        for q in lire(PILOTE / 'corrige.jsonl'):
            listes = []
            for methode in ('fixe', 'structure'):
                r = lignes[q['id'], methode]
                hits = json.loads(r[RANGS])
                scores = mesurer(q, hits, offsets, sources)
                if list(map(str, scores)) != [r[k] for k in ('document_top5','passage_top5','complet_top5')]:
                    raise ValueError(f"Score initial divergent pour {q['id']} / {methode}")
                listes.append(hits)
            fusion = fusionner(listes)
            tailles = [sum(map(longueur, liste)) for liste in [*listes, fusion]]
            sortie.writerow([q['id'], q['famille'], *mesurer(q, fusion, offsets, sources),
                             *tailles, json.dumps(fusion)])


if __name__ == '__main__':
    main()
