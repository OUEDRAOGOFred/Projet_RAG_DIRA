"""Compare deux segmentations par BM25 sur les mêmes PDF et questions."""
import argparse
import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PILOTE = ROOT / 'research/pilote-fr-v1'
MOTS = re.compile(r'\S+')
ARTICLE = re.compile(r'^\s*(?:article\s+(?:premier|unique|\d+)|titre\s+[ivx\d]+|chapitre\s+)', re.I)
STOP = set("a à au aux ce ces cet cette dans de des du d en est et l la le les leur leurs un une ou où par pour qui que quel quels quelle quelles qu on t il elle ils elles sur selon d’après après je se si son sa ses avec doit peut me mon ma ne pas plus même nous vous y entre fait être dont comme".split())


def lire(path):
    return [json.loads(l) for l in path.read_text().splitlines()]


def blocs(text):
    group = []
    for m in MOTS.finditer(text):
        group.append(m)
        if len(group) == 100:
            yield [(group[0].start(), group[-1].end())]
            group = []
    if group:
        yield [(group[0].start(), group[-1].end())]


def structure(page):
    lines = [(m.start(), m.end(), m.group().strip()) for m in re.finditer(r'[^\n]+', page) if m.group().strip()]
    numeric = [i for i, (a,b,s) in enumerate(lines) if re.search(r'\d', s) and len(re.findall(r' {2,}(?=[\d−-])', page[a:b])) >= 3]
    table = len(numeric) >= 3 and 0 < numeric[0] <= 12
    header = [(lines[0][0],lines[numeric[0]-1][1])] if table else []
    paragraph = []
    previous = 0
    for i,(a,b,s) in enumerate(lines):
        is_row = table and i in numeric
        if paragraph and (is_row or ARTICLE.match(s) or '\n\n' in page[previous:a] or b-paragraph[0][0]>1500):
            yield [(paragraph[0][0],paragraph[-1][1])]
            paragraph = []
        if is_row:
            yield header + [(a,b)]
        else:
            paragraph.append((a,b))
        previous=b
    if paragraph:
        yield [(paragraph[0][0],paragraph[-1][1])]


def indexer(db, docs, manifest, cache):
    offsets = {}
    counts = Counter()
    for name in ('fixe','structure'):
        db.execute(f'CREATE VIRTUAL TABLE {name} USING fts5(titre, texte, doc UNINDEXED, plages UNINDEXED)')
    for d in docs:
        key=d['empreinte_sha256']
        if manifest[key]!='extrait':
            continue
        text=(cache/(key+'.txt')).read_text()
        title=d['titre_officiel'] or ''
        title += ' '+(d['numero_reference'] or '')+' '+(d['institution_source'] or '')
        title=title.replace('_',' ')
        offsets[key]=[]
        def insert(name, units, origin=0):
            def records():
                for spans in units:
                    spans=[(a+origin,b+origin) for a,b in spans]
                    body=' '.join(text[a:b] for a,b in spans)
                    counts[name]+=1
                    yield title,body,key,json.dumps(spans)
            db.executemany(f'insert into {name} values(?,?,?,?)',records())
        insert('fixe',blocs(text))
        pos=0
        for page in text.removesuffix('\f').split('\f'):
            offsets[key].append(pos)
            insert('structure',structure(page),pos)
            pos+=len(page)+1
        if text.strip():
            counts['pdf_avec_texte']+=1
    db.commit()
    return offsets,counts


def chercher(db,name,question,documents=None):
    words=dict.fromkeys(w for w in re.findall(r'[^\W_]+',question.lower()) if w not in STOP)
    if not words or documents == ():
        return []
    query=' OR '.join('"'+w+'"' for w in words)
    filtre = ""
    params = (query,)
    if documents is not None:
        filtre = " AND doc IN (" + ",".join("?" for _ in documents) + ")"
        params += tuple(documents)
    return [(k,json.loads(s)) for k,s in db.execute(
        f'SELECT doc,plages FROM {name} WHERE {name} MATCH ?{filtre} ORDER BY rank,rowid LIMIT 5',params)]


def couvert(anchor, hits, offsets, sources):
    key=sources[anchor['source']]['empreinte_sha256']
    start=offsets[key][anchor['page_pdf']-1]+anchor['debut']
    # Les blancs de mise en page entre deux mots ne portent pas de preuve.
    intervals=sorted(pair for doc,spans in hits if doc==key for pair in spans)
    for m in MOTS.finditer(anchor['extrait']):
        if not any(a<=start+m.start() and start+m.end()<=b for a,b in intervals):
            return False
    return True


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('sortie',type=Path)
    args=p.parse_args()
    args.sortie.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((args.cache/'manifest.json').read_text())
    db=sqlite3.connect('')  # Base temporaire propre à cette exécution.
    offsets,counts=indexer(db,lire(ROOT/'metadata/documents.jsonl'),manifest,args.cache)
    sources=json.loads((PILOTE/'sources.json').read_text())
    gold={r['id']:r for r in lire(PILOTE/'corrige.jsonl')}
    with (PILOTE/'questions.csv').open() as f:
        questions=list(csv.DictReader(f))
    with (args.sortie/'resultats.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['id','famille','methode','document_top5','passage_top5','complet_top5','resultats_top5_sha256_et_positions'])
        for q in questions:
            r=gold[q['id']]
            for name in ('fixe','structure'):
                hits=chercher(db,name,q['question'])
                scores=['','','']
                if r['preuves']:
                    sets=[r['preuves'],*r.get('preuves_alternatives',[])]
                    flags=[[couvert(a,hits,offsets,sources) for a in ensemble] for ensemble in sets]
                    keys={sources[a['source']]['empreinte_sha256'] for ensemble in sets for a in ensemble}
                    scores=[int(any(k in keys for k,_ in hits)),int(any(map(any,flags))),int(any(map(all,flags)))]
                w.writerow([q['id'],r['famille'],name,*scores,json.dumps(hits)])
    (args.sortie/'volumes.json').write_text(json.dumps({'catalogue':dict(Counter(manifest.values())), 'index':dict(counts),'sqlite':sqlite3.sqlite_version},indent=2)+'\n')


if __name__=='__main__':
    main()
