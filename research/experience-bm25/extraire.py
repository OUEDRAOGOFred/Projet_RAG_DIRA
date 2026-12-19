"""Prépare un cache temporaire des PDF dont les octets correspondent au catalogue."""
import argparse
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def extraire(doc, cache):
    key = doc['empreinte_sha256']
    path = ROOT / doc['chemin_local']
    dest = cache / (key + '.txt')
    if doc['format'] != 'pdf':
        return 'hors_pdf'
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != key:
            return 'empreinte_differente'
    tmp = dest.with_suffix('.part')
    try:
        run = subprocess.run(['pdftotext', '-enc', 'UTF-8', '-layout', str(path), str(tmp)],
                             capture_output=True, timeout=180)
        if run.returncode:
            return 'erreur_poppler'
        tmp.replace(dest)
        return 'extrait'
    except subprocess.TimeoutExpired:
        return 'delai_depasse'
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache', type=Path)
    cache = parser.parse_args().cache
    cache.mkdir(parents=True, exist_ok=True)
    docs = list(map(json.loads, (ROOT / 'metadata/documents.jsonl').read_text().splitlines()))
    with ThreadPoolExecutor(max_workers=4) as pool:
        etats = list(pool.map(lambda doc: extraire(doc, cache), docs))
    (cache / 'manifest.json').write_text(json.dumps(dict(zip((d['empreinte_sha256'] for d in docs), etats))))
