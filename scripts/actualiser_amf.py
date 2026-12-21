"""Actualise les liens directs des registres publics de l’AMF-UMOA."""

import argparse
import json
from pathlib import Path
import re
import tempfile
from urllib.parse import urlencode, urlsplit

import requests

from collecter import AccessError, Web
from commun import classify, clean


HOST = "https://www.amf-umoa.org"
REGISTER = HOST + "/service/api/elastic/actualite"
DOWNLOAD = HOST + "/service/api/elastic/download/actualite"
RUBRIQUES = {"Instruction": "Instruction", "Circulaire": "Circulaire", "Decision": "Décision"}
PAGE_SIZE = 20
SOURCES = Path(__file__).with_name("sources_banking.json")


def notice(item, categorie):
    label = clean(item.get("titre"))
    titre = clean(item.get("resume")) or label
    reference = re.sub(
        r"^(?:(?:instruction|circulaire|décision|decision|avis|lettre-circulaire)\s*)+(?:n[°ºo.]\s*)?",
        "", label, flags=re.IGNORECASE,
    )
    source = f"{HOST}/reglementation/{categorie.lower()}"
    domaine, secondaires = classify(titre, "03")
    resume = {
        "url": f"{DOWNLOAD}/{item['id']}/doc",
        "institution": "AMF-UMOA",
        "domaine": domaine,
        "domaines_secondaires": secondaires,
        "kind": "document",
        "juridiction": "UMOA",
        "titre": titre,
        "source_url": source,
        "type_texte": "Avis" if label.upper().startswith("AVIS") else RUBRIQUES[categorie],
    }
    if reference != label and re.search(r"\d", reference) and len(reference) <= 75:
        resume["reference"] = reference
    if categorie == "Decision" and re.match(r"CM(?:[ /-]|$)", reference):
        resume["institution_emettrice"] = "Conseil des ministres de l’UMOA"
    elif "CREPMF" in label.upper() or "CREPMF" in titre.upper().split("RELATIVE", 1)[0]:
        resume["institution_emettrice"] = "CREPMF"
    if categorie != "Decision" and isinstance(item.get("abroge"), bool):
        resume["source_verification_statut"] = source
        resume["statut_source_libelle"] = "ABROGE(E)" if item["abroge"] else "NON ABROGE(E)"
        resume["statut_juridique"] = "abroge" if item["abroge"] else "non_verifie"
    return resume


def lire_registre(web, categorie):
    page = 0
    ids = set()
    while True:
        query = urlencode({
            "size": PAGE_SIZE, "page": page, "categorie": categorie,
            "type": "[Actuality Component] Fetch Actualities list", "langue": "fr",
        })
        url = f"{REGISTER}?{query}"
        web.check_robots(url)
        with web.request(url, {"Accept": "application/json"}) as response:
            response.raise_for_status()
            route = urlsplit(response.url)
            if route.scheme != "https" or route.netloc != urlsplit(HOST).netloc or route.path != urlsplit(REGISTER).path:
                raise ValueError(f"Redirection inattendue du registre des {categorie}")
            items = response.json()
            total = int(response.headers["X-Total-Count"])
        if not isinstance(items, list) or (not items and len(ids) < total):
            raise ValueError(f"Page incohérente dans le registre des {categorie}")
        for item in items:
            identifiant = item["id"]
            if type(identifiant) is not int or identifiant < 1 or identifiant in ids:
                raise ValueError(f"Identifiant invalide ou répété dans le registre des {categorie}")
            ids.add(identifiant)
            if item.get("valide") is True and item.get("documentUrl"):
                yield notice(item, categorie)
        if len(ids) >= total:
            break
        page += 1


def fusionner(sources, notices):
    initial = json.loads(sources.read_text(encoding="utf-8"))
    existantes = {row["url"]: row for row in initial}
    ajouts = 0
    for nouvelle in notices:
        url = nouvelle["url"]
        if url not in existantes:
            initial.append(nouvelle)
            existantes[url] = nouvelle
            ajouts += 1
            continue
        ancienne = existantes[url]
        for cle, valeur in nouvelle.items():
            if cle == "statut_source_libelle" or not ancienne.get(cle):
                ancienne[cle] = valeur
        if nouvelle.get("statut_juridique") == "abroge":
            ancienne["statut_juridique"] = "abroge"
            ancienne["source_verification_statut"] = nouvelle["source_verification_statut"]
    with tempfile.NamedTemporaryFile(
        dir=sources.parent, mode="w", encoding="utf-8", prefix=f".{sources.stem}-", delete=False,
    ) as fichier:
        temporaire = Path(fichier.name)
        try:
            json.dump(initial, fichier, ensure_ascii=False, indent=2)
            fichier.write("\n")
            fichier.close()
            temporaire.chmod(sources.stat().st_mode & 0o777)
            temporaire.replace(sources)
        finally:
            temporaire.unlink(missing_ok=True)
    return ajouts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, default=SOURCES, help="Fichier JSON régional à actualiser")
    parser.add_argument("--timeout", type=float, default=15, help="Délai réseau en secondes")
    args = parser.parse_args()
    web = Web({"amf-umoa.org"}, delay=0.65, timeout=args.timeout, max_bytes=2 * 1024 * 1024)
    try:
        notices = [notice for rubrique in RUBRIQUES for notice in lire_registre(web, rubrique)]
        ajouts = fusionner(args.sources, notices)
    except (AccessError, requests.RequestException, KeyError, ValueError, OSError) as exc:
        parser.exit(1, f"Actualisation AMF interrompue : {exc}\n")
    print(f"{len(notices)} notices publiques lues, {ajouts} nouveaux liens directs.")


if __name__ == "__main__":
    main()
