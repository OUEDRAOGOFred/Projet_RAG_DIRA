"""Récupération contrôlée et vérifiée par SHA-256 des PDF à empreinte divergente."""
import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
AUDIT_DIR = Path(__file__).resolve().parent
USER_AGENT = "DiraCorpusAudit/1.0 (+https://github.com/dira-research)"


def sha256_fichier(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pdf_lisible(path: Path) -> bool:
    try:
        r = subprocess.run(["pdfinfo", str(path)], capture_output=True, timeout=30)
        return r.returncode == 0
    except Exception:
        return False


def lister_corrompus():
    docs = [json.loads(l) for l in (ROOT / "metadata/documents.jsonl").read_text(encoding="utf-8").splitlines()]
    corrompus = []
    for d in docs:
        p = ROOT / d["chemin_local"]
        if not p.is_file() or sha256_fichier(p) != d["empreinte_sha256"]:
            corrompus.append(d)
    return corrompus


def restaurer_depuis_sauvegarde(corrompus, dossier_sauvegarde: Path):
    """Recherche dans un dossier local (sauvegarde/disque) les fichiers par empreinte SHA-256 exacte."""
    cibles = {d["empreinte_sha256"]: d for d in corrompus}
    tailles_cibles = {d.get("taille_octets") for d in corrompus}
    restaures = 0
    for candidat in dossier_sauvegarde.rglob("*"):
        if not candidat.is_file():
            continue
        if tailles_cibles and candidat.stat().st_size not in tailles_cibles:
            continue
        h = sha256_fichier(candidat)
        if h in cibles:
            doc = cibles.pop(h)
            dest = ROOT / doc["chemin_local"]
            tmp = dest.with_suffix(dest.suffix + ".restore")
            tmp.write_bytes(candidat.read_bytes())
            if sha256_fichier(tmp) == h:
                tmp.replace(dest)
                restaures += 1
                print(f"[RESTAURÉ] {doc['chemin_local']} <- {candidat}")
            else:
                tmp.unlink(missing_ok=True)
            if not cibles:
                break
    print(f"Bilan restauration locale : {restaures} restauré(s), {len(cibles)} restant(s).")


def urls_candidates(doc):
    vues = []
    for k in ("url_telechargement", "url_requete", "url_source"):
        u = (doc.get(k) or "").strip()
        if u and u not in vues and u.startswith(("http://", "https://")):
            vues.append(u)
    return vues


def tester_urls(corrompus, delai: float):
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    journal = AUDIT_DIR / "test-urls-corrompus.jsonl"
    ok = 0
    with journal.open("w", encoding="utf-8") as f:
        for d in corrompus:
            statuts = []
            for url in urls_candidates(d):
                try:
                    r = session.head(url, allow_redirects=True, timeout=20)
                    if r.status_code in (403, 405, 501):
                        r = session.get(url, headers={"Range": "bytes=0-1023"}, allow_redirects=True, timeout=20, stream=True)
                        r.close()
                    statuts.append({"url": url, "code": r.status_code, "content_type": r.headers.get("Content-Type", ""), "content_length": r.headers.get("Content-Length", "")})
                except Exception as exc:
                    statuts.append({"url": url, "erreur": str(exc)})
                time.sleep(delai)
            accessible = any(s.get("code") in (200, 206) for s in statuts)
            ok += int(accessible)
            row = {"chemin_local": d["chemin_local"], "sha256_attendu": d["empreinte_sha256"], "accessible": accessible, "tests": statuts}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
    print(f"URLs accessibles : {ok}/{len(corrompus)} (détail : {journal})")


def telecharger_et_verifier(corrompus, delai: float, limite: int):
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    quarantaine = AUDIT_DIR / "quarantaine-recuperes"
    quarantaine.mkdir(parents=True, exist_ok=True)
    journal = AUDIT_DIR / "journal-reparation.jsonl"

    exact = 0
    nouvelle_version = 0
    echecs = 0

    with journal.open("a", encoding="utf-8") as log:
        for idx, d in enumerate(corrompus[: limite or None], 1):
            attendu = d["empreinte_sha256"]
            dest = ROOT / d["chemin_local"]
            resultat = {"chemin_local": d["chemin_local"], "sha256_attendu": attendu, "statut": "echec", "essais": []}

            for url in urls_candidates(d):
                tmp = quarantaine / f"{attendu[:12]}.part"
                try:
                    with session.get(url, allow_redirects=True, timeout=120, stream=True) as r:
                        if r.status_code != 200:
                            resultat["essais"].append({"url": url, "code": r.status_code})
                            continue
                        h = hashlib.sha256()
                        taille = 0
                        with tmp.open("wb") as out:
                            for chunk in r.iter_content(chunk_size=131072):
                                if chunk:
                                    out.write(chunk)
                                    h.update(chunk)
                                    taille += len(chunk)
                        obtenu = h.hexdigest()
                        if obtenu == attendu:
                            tmp.replace(dest)
                            resultat["statut"] = "restaure_sha256_exact"
                            resultat["url_reussie"] = url
                            resultat["taille"] = taille
                            exact += 1
                            print(f"[{idx}/{len(corrompus)}] OK SHA-256 exact : {d['chemin_local']}")
                            break
                        elif pdf_lisible(tmp):
                            cible_q = quarantaine / f"{attendu[:12]}_{obtenu[:12]}.pdf"
                            tmp.replace(cible_q)
                            resultat["statut"] = "pdf_valide_sha256_different"
                            resultat["sha256_obtenu"] = obtenu
                            resultat["fichier_quarantaine"] = str(cible_q.relative_to(ROOT))
                            resultat["url_reussie"] = url
                            resultat["taille"] = taille
                            nouvelle_version += 1
                            print(f"[{idx}/{len(corrompus)}] PDF valide mais empreinte différente (quarantaine) : {d['chemin_local']}")
                            break
                        else:
                            tmp.unlink(missing_ok=True)
                            resultat["essais"].append({"url": url, "code": 200, "note": "non_pdf_ou_illisible", "taille": taille})
                except Exception as exc:
                    tmp.unlink(missing_ok=True)
                    resultat["essais"].append({"url": url, "erreur": str(exc)})
                time.sleep(delai)

            if resultat["statut"] == "echec":
                echecs += 1
                print(f"[{idx}/{len(corrompus)}] ÉCHEC : {d['chemin_local']}")
            log.write(json.dumps(resultat, ensure_ascii=False) + "\n")
            log.flush()

    print(f"Bilan : {exact} restauré(s) à l'identique, {nouvelle_version} mis en quarantaine (PDF valide différent), {echecs} échec(s).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verifier", action="store_true", help="Lister les fichiers corrompus sans accès réseau (défaut).")
    mode.add_argument("--depuis-sauvegarde", type=Path, help="Restaurer par SHA-256 exact depuis un dossier/disque local.")
    mode.add_argument("--tester-urls", action="store_true", help="Tester la disponibilité HTTP des URL sans télécharger.")
    mode.add_argument("--telecharger", action="store_true", help="Re-télécharger et remplacer uniquement si SHA-256 exact.")
    parser.add_argument("--delai", type=float, default=0.5, help="Pause en secondes entre requêtes HTTP.")
    parser.add_argument("--limite", type=int, default=0, help="Limiter le nombre de téléchargements (0 = tous).")
    args = parser.parse_args()

    corrompus = lister_corrompus()
    print(f"Fichiers à empreinte divergente détectés : {len(corrompus)}")
    if not corrompus:
        return
    if args.depuis_sauvegarde:
        restaurer_depuis_sauvegarde(corrompus, args.depuis_sauvegarde)
    elif args.tester_urls:
        tester_urls(corrompus, args.delai)
    elif args.telecharger:
        telecharger_et_verifier(corrompus, args.delai, args.limite)
    else:
        avec_url = sum(1 for d in corrompus if urls_candidates(d))
        print(f"  Dont avec au moins une URL HTTP(S) exploitable : {avec_url}/{len(corrompus)}")
        print("Options : --depuis-sauvegarde <DOSSIER> | --tester-urls | --telecharger")


if __name__ == "__main__":
    main()
