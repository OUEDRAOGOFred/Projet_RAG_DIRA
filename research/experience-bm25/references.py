"""Mesure la priorité donnée à une référence documentaire explicite."""
import argparse
import csv
import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

from comparer import PILOTE, ROOT, chercher, couvert, indexer, lire
from fusion import DOSSIER, RANGS, fusionner, mesurer

TYPES = r'instruction|directive|règlement|décision|circulaire|arrêté|ordonnance|décret|loi'
NUMERO = r'(?P<numero>\d{1,4}(?:\s*[-/–_−]\s*\d{1,2}\s*[-/–_−]\s*\d{4}|\s*[/_]\s*\d{2,4}))(?!\d|\s*[-/–_−]\s*\d)'
QUESTION = re.compile(rf'\b(?P<type>{TYPES})\s+(?:[A-Za-zÀ-ÿ]+\s+){{0,3}}(?:n[°ºo]\s*)?{NUMERO}', re.I)
FICHIER = re.compile(rf'(?:^|_)(?P<type>{TYPES})_(?:N_)?{NUMERO}(?=_|\.|$)', re.I)
CHAMP = re.compile(NUMERO, re.I)
ARTICLE_DEMANDE = re.compile(r"\barticle\s+(premier|unique|\d+)(?:er)?\b", re.I)
ARTICLE_LIMITE = re.compile(
    r"\b(?:seul[e]?\s+(?:lecture\s+de\s+l['’]\s*)?|(?:seulement|uniquement)\s+l['’]\s*)"
    r"article\s+(premier|unique|\d+)(?:er)?\b", re.I
)
ENTETE_ARTICLE = re.compile(
    r"(?:^|(?<=\f))[ \t]*article[ \t]+(premier|unique|\d+)(?:er)?\b[^\n\f]*", re.I | re.M
)


def groupes(numero):
    return tuple(re.findall(r'\d+', numero))


def article_cite(question, cibles, cache):
    numeros = {m.lower() for m in (ARTICLE_LIMITE.findall(question) or ARTICLE_DEMANDE.findall(question))}
    if len(cibles) != 1 or len(numeros) != 1:
        return []
    key, = cibles
    texte = (cache / (key + '.txt')).read_text()
    entetes = list(ENTETE_ARTICLE.finditer(texte))
    numero, = numeros
    cible = '1' if numero == 'premier' else numero
    plages = []
    for i, m in enumerate(entetes):
        trouve = m[1].lower()
        if ('1' if trouve == 'premier' else trouve) == cible:
            fin = entetes[i + 1].start() if i + 1 < len(entetes) else len(texte)
            fin = m.start() + len(texte[m.start():fin].rstrip())
            plages.append((m.start(), fin))
    if len(plages) == 1 and plages[0][1] - plages[0][0] <= 2000:
        return [[key, [list(plages[0])]]]
    return []


def index_references(docs):
    refs = defaultdict(set)
    for doc in docs:
        key = doc['empreinte_sha256']
        kind = (doc['type_texte'] or '').lower()
        champ = CHAMP.match(doc['numero_reference'] or '')
        if champ and re.fullmatch(TYPES, kind):
            refs[kind, groupes(champ['numero'])].add(key)
        nom = Path(doc['chemin_local']).stem
        for hit in FICHIER.finditer(nom):
            refs[hit['type'].lower(), groupes(hit['numero'])].add(key)
    return refs


def classer(db, question, precedent, refs, cache, avec_article=False):
    mentions = {(m['type'].lower(), groupes(m['numero'])) for m in QUESTION.finditer(question)}
    cibles = set().union(*(refs.get(ref, set()) for ref in mentions))
    candidat = precedent
    if cibles:
        listes = [chercher(db, methode, question, tuple(sorted(cibles)))
                  for methode in ('fixe', 'structure')]
        priorite = fusionner(listes)
        candidat = (priorite + [h for h in precedent if h not in priorite])[:5]
    provision = article_cite(question, cibles, cache) if avec_article else []
    if provision:
        candidat = (provision + [h for h in candidat if h not in provision])[:5]
    return candidat, mentions, cibles, bool(provision)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    parser.add_argument('--sortie', type=Path, default=DOSSIER / 'references.csv')
    parser.add_argument('--article', action='store_true')
    args = parser.parse_args()
    docs = lire(ROOT/'metadata/documents.jsonl')
    manifest = json.loads((args.cache/'manifest.json').read_text())
    sources = json.loads((PILOTE/'sources.json').read_text())
    with (DOSSIER/'fusion.csv').open() as fichier:
        base = {r['id']:r for r in csv.DictReader(fichier)}
    db = sqlite3.connect('')
    offsets, _ = indexer(db, docs, manifest, args.cache)
    refs = index_references(d for d in docs if d['empreinte_sha256'] in offsets)
    questions = lire(PILOTE/'corrige.jsonl')
    with args.sortie.open('w', newline='') as fichier:
        w = csv.writer(fichier)
        w.writerow(['id','famille','references','pdf_cibles','passages_cibles_base','passages_cibles_reference',
                    'document_top5','passage_top5','complet_top5','contexte_limite_base',
                    'contexte_limite_reference',*(['article_prioritaire'] if args.article else []),RANGS])
        for q in questions:
            precedent = json.loads(base[q['id']][RANGS])
            candidat, mentions, cibles, provision = classer(
                db, q['question'], precedent, refs, args.cache, args.article
            )
            scores = mesurer(q, candidat, offsets, sources)
            limites = [int(all(couvert(a, hits, offsets, sources) for a in q['contexte_limite']))
                       if q['contexte_limite'] else '' for hits in (precedent, candidat)]
            occurrences = [sum(hit[0] in cibles for hit in hits) for hits in (precedent, candidat)]
            article = [int(bool(provision))] if args.article else []
            w.writerow([q['id'],q['famille'],json.dumps(sorted(mentions)),json.dumps(sorted(cibles)),
                        *occurrences,*scores,*limites,*article,json.dumps(candidat)])


if __name__ == '__main__':
    main()
