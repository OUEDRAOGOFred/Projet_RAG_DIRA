#!/usr/bin/env python3
"""Exporte le catalogue, contrôle les originaux et prépare leur texte intégral."""

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from collecter import STATE_FILE
from commun import CIMA, OHADA, UMOA, ROOT, STATUSES, clean, domain_matches, fold, source_title, text_title
from extraire import extract, write_text_variant

DATE = r"(\d{1,2})(?:er)?\s+(janvier|f[eé]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[eé]cembre)\s+(\d{4})"
MONTHS = "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split()
TYPES = r"acte\s+uniforme|loi\s+organique|loi\s+uniforme|loi|décret|arrêté|ordonnance|règlement|directive|instruction|circulaire|décision|avis|convention|note\s+de\s+service"
REF = r"[0-9][0-9A-Za-z]*(?:\s*[-/]\s*[0-9A-Za-z]+)+"
NUMBER = re.compile(rf"\b({TYPES})\s+n\s*[°ºo0]\s*:?\s*({REF})", re.I)
TYPE_START = re.compile(rf"^(?:projet\s+(?:de|d[’'])\s*)?({TYPES}|code|guide|journal officiel|dispositif|plan comptable|rapport)\b", re.I)
TITLE_LINE = re.compile(r"\b(?:portant|relati[fv](?:e)?(?:s)?\s+(?:au|aux|à|a)|modifiant|fixant|concernant|instituant|déterminant|completant|complétant|sur)\b", re.I)
RELATION_VERB = re.compile(r"\b(abroge(?:e|es|s|ant)?|modifie(?:e|es|s|ant)?|complet[ée](?:s|e|es)?|remplac[eé](?:e|es|s|ant)?)\b", re.I)
REGIONAL_PUBLISHERS = {"BCEAO", "CB-UMOA", "Commission bancaire de l’UMOA", "AMF-UMOA", "CREPMF", "UEMOA", "CIMA", "OHADA", "BRVM", "UMOA-Titres", "DC/BR", "Conseil des ministres de l’UEMOA"}
KNOWN_REGIMES = (
    (("OHADA",), "OHADA", OHADA),
    (("CIMA",), "CIMA", CIMA),
    (("UEMOA", "Conseil des ministres de l’UEMOA"), "UEMOA", UMOA),
    (("BCEAO", "CB-UMOA", "Commission bancaire de l’UMOA", "AMF-UMOA", "CREPMF", "BRVM", "UMOA-Titres", "DC/BR"), "UMOA", UMOA),
)


def normalize_ref(text):
    return re.sub(r"\s*([/-])\s*", r"\1", clean(text).upper()) if text else None


def french_date(match):
    if not match:
        return None
    day, month, year = match.groups()
    try:
        return date(int(year), MONTHS.index(fold(month)) + 1, int(day)).isoformat()
    except ValueError:
        return None


def get_title(entry, parsed):
    if entry.get("titre"):
        return clean(entry["titre"]), "intitulé de la source institutionnelle"
    if parsed.get("titre_extrait"):
        return parsed["titre_extrait"], "titre de la page institutionnelle"
    label = text_title(entry.get("titre_source"))
    if label and len(label) > 28 and TYPE_START.match(label) and TITLE_LINE.search(label):
        return label, "intitulé affiché dans l’index institutionnel"
    return None, None


def territorial(entry, refs):
    explicit = entry.get("juridiction")
    publisher = entry["institution"]
    if publisher == "GIABA":
        is_country = "burkina faso" in fold(" ".join((entry.get("titre") or "", entry.get("titre_source") or "", entry["url"])))
        return explicit or "GIABA", ["Burkina Faso"] if is_country else [], "documentaire" if is_country else "a_verifier"
    if "burkina" in fold(publisher) or publisher in {"ARCOP", "ASCE-LC", "ONECCA-BF", "Présidence du Faso"}:
        # Les dépôts nationaux peuvent aussi republier des actes communautaires.
        if not explicit and refs and "UEMOA" in refs:
            return "UEMOA", list(UMOA), "membre_du_cadre_regional"
        return explicit or "Burkina Faso", ["Burkina Faso"] if not explicit or "burkina" in fold(explicit) else [], "territoire_national" if not explicit or "burkina" in fold(explicit) else "a_verifier"
    for aliases, area, countries in KNOWN_REGIMES:
        if publisher in aliases:
            defined_countries = entry.get("pays_concernes")
            return explicit or area, list(countries if defined_countries is None else defined_countries), "membre_du_cadre_regional"
    return explicit, entry.get("pays_concernes", []), entry.get("applicabilite_burkina_faso", "a_verifier")


def emitter(entry, ref, doc_type):
    explicit = entry.get("institution_emettrice")
    if explicit:
        return explicit
    publisher = entry["institution"]
    doc_type = str(doc_type or "").lower()
    if publisher in REGIONAL_PUBLISHERS and publisher not in {"UEMOA", "Conseil des ministres de l’UEMOA"}:
        # Une republication officielle ne suffit pas à identifier l'émetteur.
        if publisher == "OHADA" and (doc_type in {"acte uniforme", "journal officiel"} or not doc_type):
            return "OHADA"
        if publisher in {"CIMA", "AMF-UMOA", "CREPMF"} and doc_type in {"règlement", "instruction", "circulaire", "décision", "avis"}:
            return publisher
    if ref:
        if "/ALT" in ref:
            return "Assemblée législative de transition du Burkina Faso"
        if "/CNT" in ref:
            return "Conseil national de la transition du Burkina Faso"
        if re.search(r"/AN$", ref):
            return "Assemblée nationale du Burkina Faso"
        if re.search(r"/(?:PRES|PF)(?:/|$)", ref):
            return "Présidence du Faso"
        if re.search(r"CM[-/]UEMOA", ref):
            return "Conseil des ministres de l’UEMOA"
    if entry.get("titre") and publisher in {"Assemblée nationale du Burkina Faso", "Assemblée législative de transition du Burkina Faso", "Conseil national de la transition du Burkina Faso", "Présidence du Faso"}:
        return publisher
    return None


def logical_evidence(entry, parsed):
    title, title_origin = get_title(entry, parsed)
    label = entry.get("titre_source") or source_title(entry["url"])
    raw_top = clean(parsed.get("preview", "")[:3200])
    strong = NUMBER.search(title or "")
    heading_match = NUMBER.search(raw_top[:1500])
    if not strong and heading_match and heading_match.start() <= 350:
        strong = heading_match
    source_match = NUMBER.search(label) if len(label) < 450 else None
    match = strong or source_match
    ref = normalize_ref(entry.get("reference") or (match.group(2) if match else None))
    type_match = TYPE_START.match(title or "") or TYPE_START.match(label)
    doc_type = entry.get("type_texte") or (match.group(1).lower() if match else type_match.group(1).lower() if type_match else None)
    adopted = entry.get("date_adoption")
    if not adopted and strong:
        adoption = re.match(rf"\s*,?\s*du\s+{DATE}", strong.string[strong.end():], flags=re.I)
        adopted = french_date(adoption)
    area, countries, applicability = territorial(entry, ref)
    if entry.get("applicabilite_burkina_faso"):
        applicability = entry["applicabilite_burkina_faso"]
    return {
        "titre_officiel": title, "titre_source": label or None, "source_titre": title_origin,
        "institution_emettrice": emitter(entry, ref, doc_type), "institution_source": entry["institution"],
        "type_texte": doc_type, "numero_reference": ref, "date_publication": entry.get("date_publication"),
        "date_adoption": adopted, "date_signature_source": entry.get("date_signature_source") or entry.get("date_signature_tableau"),
        "date_entree_en_vigueur": entry.get("date_entree_en_vigueur") or entry.get("date_entree_vigueur"),
        "juridiction": area, "pays_concernes": countries, "applicabilite_burkina_faso": applicability,
    }


def relation_list(values):
    if values is None:
        return []
    return values if isinstance(values, list) else [values]


def verified_extraction(root_path, row, entry, cached, args):
    path = root_path / row["path"]
    if not path.is_file():
        return {"integrite": "fichier_absent"}
    if path.stat().st_size != row["bytes"]:
        return {"integrite": "taille_incoherente"}
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != row["sha"]:
            return {"integrite": "sha256_incoherent"}
    key = [row["path"], entry.get("html_selector"), args.ocr_pages]
    if row["format"] == "html":
        key.append(3)
    cache_key = json.dumps(key, ensure_ascii=False)
    if cached and cached[0] == cache_key:
        previous = json.loads(cached[1])
        if previous.get("chemin_texte") and (root_path / previous["chemin_texte"]).is_file():
            return previous
    try:
        result = extract(path, row["format"], entry, ocr_pages=args.ocr_pages)
        result["chemin_texte"] = write_text_variant(row["path"], row["format"], result.pop("markdown"))
    except (RuntimeError, ValueError, OSError, ImportError, subprocess.TimeoutExpired) as error:
        return {"integrite": "extraction_en_echec", "avertissement_extraction": str(error), "cle_cache": cache_key}
    result["cle_cache"] = cache_key
    return result


def record(row, observation, entry, parsed):
    inferred = logical_evidence(entry, parsed)
    title = inferred["titre_officiel"] or inferred["titre_source"] or ""
    secondary = set(entry.get("domaines_secondaires") or [])
    secondary.update(domain_matches(title))
    secondary.discard(entry["domaine"])
    proof = entry.get("source_verification_statut") or entry.get("source_statut") or entry.get("source_verification_statut_juridique")
    status = entry.get("statut_juridique")
    if status not in STATUSES or not proof:
        status = "non_verifie"
    lang = entry.get("langue")
    if not lang:
        text = fold(" ".join((parsed.get("preview", "")[:10000], title)))
        french = len(re.findall(r"\b(?:des|les|dans|pour|une|est|portant|relatif)\b", text))
        english = len(re.findall(r"\b(?:the|and|this|that|were|with|for|report)\b", text))
        if french > 4 and french > english * 2:
            lang = "fr"
        elif english > 4 and english > french * 2:
            lang = "en"
    data = {"identifiant": "sha256:" + row["sha"], **inferred}
    data.update(
        date_telechargement=row["date_telechargement"],
        domaine_principal=entry["domaine"],
        domaines_secondaires=sorted(secondary),
        url_source=entry.get("source_url") or entry["url"],
        url_tableau_officiel=entry.get("url_tableau_officiel"),
        url_telechargement=observation["final_url"],
        url_requete=observation["url"],
        chemin_local=row["path"],
        format=row["format"],
        langue=lang,
        nombre_pages=parsed.get("nombre_pages"),
        empreinte_sha256=row["sha"],
        taille_octets=row["bytes"],
        statut_juridique=status,
        statut_source_libelle=entry.get("statut_source_libelle"),
        textes_modifies=relation_list(entry.get("textes_modifies")),
        textes_modificatifs=relation_list(entry.get("textes_modificatifs")),
        textes_abroges=relation_list(entry.get("textes_abroges")),
        source_verification_statut_juridique=proof,
        chemin_texte=parsed.get("chemin_texte"),
        controle_integrite=parsed.get("integrite"),
        pages_sans_texte=parsed.get("pages_sans_texte", []),
        pages_ocr_tentees=parsed.get("pages_ocr_tentees", 0),
        avertissement_extraction=parsed.get("avertissement_extraction"),
        urls_versions_meme_texte=[],
        groupe_versions=None,
    )
    return data


def find_relations(doc, parsed):
    title = doc["titre_officiel"] or doc["titre_source"] or ""
    evidence = clean((title + " " + parsed.get("preview", "")[:6500]))
    found = {}
    self_ref = doc["numero_reference"]
    for match in NUMBER.finditer(evidence):
        target = normalize_ref(match.group(2))
        if target == self_ref:
            continue
        segment = evidence[max(0, match.start() - 85):match.start()].strip()
        verbs = list(RELATION_VERB.finditer(segment))
        relation = "renvoi"
        if verbs:
            verb = fold(verbs[-1].group(0))
            relation = "abrogation_a_verifier" if verb.startswith("abrog") else "modification_a_verifier"
        found[target] = (relation, evidence[max(0, match.start() - 95): min(len(evidence), match.end() + 45)], False)
    for field, kind in (("textes_modifies", "modifie"), ("textes_modificatifs", "modifie_par"), ("textes_abroges", "abroge")):
        for item in doc[field]:
            value = item.get("reference") if isinstance(item, dict) else item
            if value:
                match = NUMBER.search(value)
                found[normalize_ref(match.group(2) if match else value)] = (kind, doc["source_verification_statut_juridique"] or doc["url_source"], True)
    return [
        {"identifiant_source": doc["identifiant"], "reference_cible": target, "relation": values[0],
         "preuve": values[1], "verifie": values[2]}
        for target, values in sorted(found.items())
    ]


def group_versions(documents, observations):
    groups = defaultdict(set)
    for doc in documents:
        if doc["numero_reference"]:
            groups[(doc["juridiction"], fold(doc["type_texte"] or ""), doc["numero_reference"])].add(doc["identifiant"])
    indexed = {doc["identifiant"]: doc for doc in documents}
    for key, items in groups.items():
        if len(items) < 2:
            continue
        version_key = "ref:" + ":".join(map(str, key))
        for identifier in items:
            indexed[identifier]["groupe_versions"] = version_key
            indexed[identifier]["urls_versions_meme_texte"] = sorted(indexed[item]["url_telechargement"] for item in items if item != identifier)
    by_link = defaultdict(set)
    for observation in observations:
        by_link[observation["url"]].add("sha256:" + observation["sha"])
    for url, items in by_link.items():
        if len(items) < 2:
            continue
        for identifier in items:
            doc = indexed[identifier]
            doc["groupe_versions"] = doc["groupe_versions"] or "url:" + url
            doc["urls_versions_meme_texte"] = sorted(set(doc["urls_versions_meme_texte"]) | {indexed[item]["url_telechargement"] for item in items if item != identifier})


def save_json(path, payload, lines=False):
    temp = path.with_name(path.name + ".tmp")
    with temp.open("w", encoding="utf-8") as out:
        if lines:
            for item in payload:
                out.write(json.dumps(item, ensure_ascii=False) + "\n")
        else:
            json.dump(payload, out, ensure_ascii=False, indent=2)
            out.write("\n")
    temp.replace(path)


def db_value(value):
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value


def export_all(documents, relations, observations):
    folder = ROOT / "metadata"
    save_json(folder / "documents.json", documents)
    save_json(folder / "documents.jsonl", documents, lines=True)
    save_json(folder / "relations.jsonl", relations, lines=True)
    if not documents:
        raise RuntimeError("Aucun original catalogué")
    fields = list(documents[0])
    csv_path = folder / "documents.csv"
    temp = csv_path.with_suffix(".csv.tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fields)
        writer.writeheader()
        writer.writerows({k: db_value(v) for k, v in row.items()} for row in documents)
    temp.replace(csv_path)
    database = folder / "documents.sqlite"
    staging = database.with_suffix(".sqlite.tmp")
    staging.unlink(missing_ok=True)
    with sqlite3.connect(staging) as db:
        integer_columns = {"nombre_pages", "taille_octets", "pages_ocr_tentees"}
        schema = ", ".join(f'{field} {"INTEGER" if field in integer_columns else "TEXT"}{" PRIMARY KEY" if field == "identifiant" else ""}' for field in fields)
        db.execute(f"CREATE TABLE documents ({schema})")
        db.executemany(f"INSERT INTO documents VALUES ({','.join('?' for _ in fields)})", ([db_value(row[field]) for field in fields] for row in documents))
        db.execute("CREATE INDEX ref_idx ON documents (numero_reference)")
        db.execute("CREATE INDEX domaine_idx ON documents (domaine_principal)")
        db.execute("CREATE INDEX statut_idx ON documents (statut_juridique)")
        db.execute("CREATE TABLE occurrences (identifiant TEXT REFERENCES documents(identifiant), url TEXT, url_finale TEXT, url_source TEXT, institution_source TEXT, date_telechargement TEXT, PRIMARY KEY (identifiant, url))")
        db.executemany("INSERT INTO occurrences VALUES (?,?,?,?,?,?)",
                       (("sha256:" + row["sha"], row["url"], row["final_url"], entry.get("source_url"), entry["institution"], row["downloaded"]) for row in observations for entry in [json.loads(row["data"])]))
        db.execute("CREATE TABLE relations (identifiant_source TEXT REFERENCES documents(identifiant), reference_cible TEXT, relation TEXT, preuve TEXT, verifie INTEGER)")
        db.executemany("INSERT INTO relations VALUES (?,?,?,?,?)", (list(row.values()) for row in relations))
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("Catalogue SQLite incohérent")
    staging.replace(database)


def ranked(entry):
    return sum(weight for key, weight in (("titre", 3), ("reference", 2), ("source_verification_statut", 6), ("date_adoption", 2), ("institution_emettrice", 3), ("titre_source", 1)) if entry.get(key))


def run(args):
    with sqlite3.connect(args.etat, timeout=45) as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE IF NOT EXISTS extraction (sha TEXT PRIMARY KEY, cle TEXT, donnees TEXT)")
        db.commit()
        db.execute("BEGIN")
        files = db.execute("SELECT * FROM paths ORDER BY path").fetchall()
        observations = db.execute("SELECT * FROM observations ORDER BY sha, downloaded, url").fetchall()
        jobs = {row["url"]: json.loads(row["data"]) for row in db.execute("SELECT data,url FROM jobs")}
        cache = {row["sha"]: (row["cle"], row["donnees"]) for row in db.execute("SELECT * FROM extraction")}
        db.commit()
        grouped = defaultdict(list)
        for observation in observations:
            prior = json.loads(observation["data"])
            replacement = jobs.get(observation["url"], {})
            entry = {**prior, **replacement} if ranked(replacement) >= ranked(prior) else prior
            grouped[observation["sha"]].append((observation, entry))
        selected = [(row, *max(grouped[row["sha"]], key=lambda item: ranked(item[1]))) for row in files if grouped[row["sha"]]]
        def worker(item):
            row, observation, entry = item
            parsed = verified_extraction(ROOT, row, entry, cache.get(row["sha"]), args)
            doc = record(row, observation, entry, parsed)
            return row["sha"], doc, parsed
        documents, relations = [], []
        cache_updates = []
        with ThreadPoolExecutor(max_workers=args.parallelisme) as pool:
            for sha, doc, parsed in pool.map(worker, selected):
                documents.append(doc)
                relations.extend(find_relations(doc, parsed))
                if parsed.get("cle_cache"):
                    cache_updates.append((sha, parsed["cle_cache"], json.dumps(parsed, ensure_ascii=False)))
                if len(documents) % 100 == 0:
                    db.executemany("INSERT OR REPLACE INTO extraction VALUES (?,?,?)", cache_updates)
                    db.commit()
                    cache_updates.clear()
                    print(f"{len(documents)} originaux contrôlés et indexés", flush=True)
        db.executemany("INSERT OR REPLACE INTO extraction VALUES (?,?,?)", cache_updates)
        db.commit()
        if args.cache_seulement:
            print(f"{len(documents)} originaux vérifiés et extraits en cache.", flush=True)
            return
        group_versions(documents, observations)
        export_all(documents, relations, observations)
        try:
            from rapports import generer
        except ModuleNotFoundError as error:
            if error.name != "rapports":
                raise
        else:
            generer(ROOT, db, documents, relations)
    print(f"{len(documents)} originaux et {len(relations)} relations indexés.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--etat", type=Path, default=STATE_FILE)
    parser.add_argument("--ocr-pages", type=int, default=0, help="Nombre maximal de pages sans texte à traiter par PDF")
    parser.add_argument("--parallelisme", type=int, default=6)
    parser.add_argument("--cache-seulement", action="store_true", help="Prépare l’extraction sans publier d’exports")
    run(parser.parse_args())
