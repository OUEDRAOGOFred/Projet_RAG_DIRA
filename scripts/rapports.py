"""Produire les rapports de collecte à partir de l’état et de l’index."""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from commun import DOMAINS, now


ETATS_BLOQUES = {"echec", "restriction", "verification_manuelle", "pending"}
ETATS_REUSSIS = {"explore", "telecharge", "inchange"}


def lire(db, sql):
    curseur = db.execute(sql)
    noms = [col[0] for col in curseur.description]
    return [dict(zip(noms, ligne)) for ligne in curseur]


def ecrire_csv(path, champs, lignes):
    with NamedTemporaryFile(
        mode="w", encoding="utf-8-sig", newline="", dir=path.parent, delete=False,
    ) as fichier:
        temporaire = Path(fichier.name)
        try:
            redaction = csv.DictWriter(fichier, fieldnames=champs, extrasaction="ignore")
            redaction.writeheader()
            redaction.writerows(lignes)
        except BaseException:
            temporaire.unlink(missing_ok=True)
            raise
    temporaire.replace(path)


def domaine(code):
    return DOMAINS.get(code, "").replace("_", " ") or "Non renseigné"


def site(url):
    if not url:
        return ""
    return (urlsplit(url).hostname or "").removeprefix("www.")


def quantite(nombre):
    return f"{nombre:,}".replace(",", " ")


def volume(octets):
    return f"{quantite(octets)} octets ({octets / 1024 ** 2:,.2f} Mio)".replace(",", " ").replace(".", ",")


def echapper(valeur):
    return str(valeur).replace("|", r"\|").replace("\r", " ").replace("\n", " ")


def generer(root, state_db_connection, documents, relations):
    """Régénère les cinq rapports à partir d’un instantané de l’index."""
    root = Path(root)
    logs = root / "logs"
    logs.mkdir(exist_ok=True)
    db = state_db_connection
    jobs = lire(db, "SELECT url, kind, data, state, detail, last_url, visited FROM jobs ORDER BY url")
    seeds = lire(db, "SELECT url, institution, data FROM seeds ORDER BY institution, url")
    observations = lire(
        db,
        """SELECT o.sha, o.url, o.final_url, o.data, o.downloaded, p.path
           FROM observations o JOIN paths p ON p.sha = o.sha
           ORDER BY o.sha, o.downloaded, o.url""",
    )
    originaux = lire(db, "SELECT sha, path, format, bytes FROM paths ORDER BY path")
    evenements = lire(db, "SELECT url, final_url, state, institution, bytes FROM events")
    archives = {observation["url"] for observation in observations}
    decouverts = archives | {job["url"] for job in jobs if job["kind"] in {"document", "html"}}
    sites_tentes = {site(item["url"]) for item in evenements}
    sites_atteints = {site(item["final_url"] or item["url"]) for item in evenements if item["state"] in ETATS_REUSSIS}
    sites_seeds = {site(seed["url"]) for seed in seeds}
    sites_sans_tentative = sites_seeds - sites_tentes
    sites_sans_succes = sites_tentes - {
        site(item["url"]) for item in evenements if item["state"] in ETATS_REUSSIS
    }
    etats = Counter(job["state"] for job in jobs)
    recensement = defaultdict(Counter)
    institutions = Counter()
    domaines = Counter()
    sources_index = Counter()
    inaccessibles = []
    for job in jobs:
        entry = json.loads(job["data"])
        institution = entry["institution"]
        code = entry.get("domaine")
        ligne = recensement[institution, code]
        if job["url"] in decouverts:
            ligne["documents_decouverts"] += 1
        if job["state"] in {"echec", "restriction", "verification_manuelle"}:
            ligne["incidents_ouverts"] += 1
        if job["state"] == "pending":
            ligne["en_attente"] += 1
        sans_lien = job["state"] == "explore" and (job["detail"] or "").startswith("Aucun lien retenu")
        if job["state"] not in ETATS_BLOQUES and not sans_lien:
            continue
        inaccessibles.append({
            "institution_source": institution,
            "domaine": code,
            "genre_url": job["kind"],
            "etat": "aucun_lien_retenu" if sans_lien else job["state"],
            "titre": entry.get("titre") or entry.get("titre_source"),
            "url_source": entry.get("source_url"),
            "url": job["url"],
            "url_finale": job["last_url"],
            "derniere_tentative": job["visited"],
            "detail": job["detail"] or ("URL à traiter" if job["state"] == "pending" else ""),
            "copie_archivee": "oui" if job["url"] in archives else "",
        })

    for original in originaux:
        path = root / original["path"]
        inscrit = original["bytes"]
        try:
            taille_sur_disque = path.stat().st_size if path.is_file() else None
        except OSError:
            taille_sur_disque = None
        if taille_sur_disque != inscrit:
            inaccessibles.append({
                "genre_url": "fichier_local", "etat": "original_absent_ou_taille_incorrecte",
                "titre": original["path"],
                "detail": f"Octets attendus {inscrit} | octets sur disque {taille_sur_disque}",
            })

    par_sha = defaultdict(list)
    for observation in observations:
        entry = json.loads(observation["data"])
        recensement[entry["institution"], entry.get("domaine")]["observations_telechargees"] += 1
        par_sha[observation["sha"]].append(observation)
    documents_par_sha = {doc["empreinte_sha256"]: doc for doc in documents}
    doublons = []
    for sha, copies in sorted(par_sha.items()):
        if len(copies) < 2:
            continue
        doc = documents_par_sha.get(sha, {})
        retenue = next(
            (item for item in copies if item["final_url"] == doc.get("url_telechargement")), copies[0],
        )
        for copie in copies:
            if copie is retenue:
                continue
            entry = json.loads(copie["data"])
            doublons.append({
                "identifiant": doc.get("identifiant"),
                "empreinte_sha256": sha,
                "chemin_local": copie["path"],
                "url_retenue": retenue["final_url"],
                "url_en_double": copie["url"],
                "url_finale_en_double": copie["final_url"],
                "url_source_en_double": entry.get("source_url"),
                "institution_source_en_double": entry["institution"],
                "date_telechargement": copie["downloaded"],
            })

    statuts_non_verifies = []
    controles = Counter()
    for doc in documents:
        emetteur = doc.get("institution_emettrice") or "Non renseignée"
        institution_source = doc.get("institution_source") or "Non renseignée"
        code = doc.get("domaine_principal")
        institutions[emetteur] += 1
        sources_index[institution_source] += 1
        domaines[code] += 1
        integrite = doc.get("controle_integrite") or "non_renseigne"
        controles[integrite] += 1
        if integrite in {"sha256_incoherent", "extraction_en_echec"}:
            inaccessibles.append({
                "institution_source": institution_source, "domaine": code, "genre_url": "fichier_local",
                "etat": integrite, "titre": doc.get("chemin_local"), "url_source": doc.get("url_source"),
                "url": doc.get("url_telechargement"), "detail": doc.get("avertissement_extraction"),
                "copie_archivee": "oui",
            })
        ligne = recensement[institution_source, code]
        ligne["documents_uniques"] += 1
        if doc.get("statut_juridique") in (None, "", "non_verifie"):
            ligne["statuts_non_verifies"] += 1
            statuts_non_verifies.append(doc)

    for seed in seeds:
        entry = json.loads(seed["data"])
        recensement[seed["institution"], entry.get("domaine")]["points_entree"] += 1

    couverture = [
        {
            "institution_source": institution, "domaine": code, "libelle_domaine": domaine(code),
            **{nom: valeurs[nom] for nom in (
                "points_entree", "documents_decouverts", "observations_telechargees",
                "documents_uniques", "statuts_non_verifies", "incidents_ouverts", "en_attente",
            )},
        }
        for (institution, code), valeurs in sorted(recensement.items(), key=lambda paire: (paire[0][0], paire[0][1] or ""))
    ]
    ecrire_csv(logs / "inaccessibles.csv", (
        "institution_source", "domaine", "genre_url", "etat", "titre", "url_source", "url", "url_finale",
        "derniere_tentative", "detail", "copie_archivee",
    ), inaccessibles)
    ecrire_csv(logs / "doublons.csv", (
        "identifiant", "empreinte_sha256", "chemin_local", "url_retenue", "url_en_double",
        "url_finale_en_double", "url_source_en_double", "institution_source_en_double", "date_telechargement",
    ), doublons)
    ecrire_csv(logs / "statuts_non_verifies.csv", (
        "identifiant", "institution_emettrice", "institution_source", "domaine_principal",
        "titre_officiel", "titre_source", "numero_reference", "date_adoption", "date_publication", "statut_juridique",
        "statut_source_libelle", "source_verification_statut_juridique", "url_source", "url_telechargement", "chemin_local",
    ), statuts_non_verifies)
    ecrire_csv(logs / "couverture.csv", (
        "institution_source", "domaine", "libelle_domaine", "points_entree", "documents_decouverts",
        "observations_telechargees", "documents_uniques", "statuts_non_verifies", "incidents_ouverts", "en_attente",
    ), couverture)

    telecharges = [event for event in evenements if event["state"] == "telecharge"]
    rapports_local = sum(ligne["etat"] == "original_absent_ou_taille_incorrecte" for ligne in inaccessibles)
    echecs = sum(etats[etat] for etat in ("echec", "restriction", "verification_manuelle"))
    format_compte = Counter(item["format"] for item in originaux)
    taille_archives = sum(item["bytes"] for item in originaux)
    repertoire = [
        "# Rapport de collecte", "", f"État généré le {now()} par l’indexeur.", "",
        "## Résultats", "", "| Indicateur | Total |", "|---|---:|",
    ]
    indicateurs = [
        ("Sites configurés (hôtes distincts des points d’entrée)", quantite(len(sites_seeds))),
        ("Sites explorés avec succès (hôtes finaux distincts)", quantite(len(sites_atteints))),
        ("Sites d’origine ayant fait l’objet d’une tentative", quantite(len(sites_tentes))),
        ("Points d’entrée configurés", quantite(len(seeds))),
        ("URL documentaires découvertes", quantite(len(decouverts))),
        ("Documents téléchargés (couples URL et empreinte)", quantite(len(observations))),
        ("Téléchargements de documents réussis (événements, reprises comprises)", quantite(len(telecharges))),
        ("Originaux uniques archivés", quantite(len(originaux))),
        ("Documents uniques présents dans l’index", quantite(len(documents))),
        ("Doublons binaires (observations supplémentaires pour la même empreinte)", quantite(len(doublons))),
        ("Échecs ou restrictions ouverts dans l’état consolidé", quantite(echecs)),
        ("Échecs de récupération", quantite(etats["echec"])),
        ("Restrictions d’accès", quantite(etats["restriction"])),
        ("Vérifications manuelles", quantite(etats["verification_manuelle"])),
        ("URL en attente", quantite(etats["pending"])),
        ("Fiches CIMA en échec résolues par un fichier direct archivé", quantite(etats["resolu_fichier"])),
        ("Documents au statut juridique non vérifié", quantite(len(statuts_non_verifies))),
        ("Relations juridiques présentes dans l’index", quantite(len(relations))),
        ("Originaux absents ou de taille inattendue", quantite(rapports_local)),
        ("Volume des téléchargements de documents réussis", volume(sum(event["bytes"] for event in telecharges))),
        ("Volume des corps de réponse enregistrés, pages de navigation comprises", volume(sum(event["bytes"] for event in evenements))),
        ("Taille cumulée inscrite pour les originaux uniques", volume(taille_archives)),
    ]
    repertoire.extend(f"| {echapper(label)} | {echapper(valeur)} |" for label, valeur in indicateurs)
    repertoire.extend(["", "## Répartition par institution", "", "| Institution émettrice | Originaux indexés |", "|---|---:|"])
    repertoire.extend(f"| {echapper(nom)} | {quantite(nombre)} |" for nom, nombre in sorted(institutions.items()))
    repertoire.extend(["", "| Institution source | Originaux indexés |", "|---|---:|"])
    repertoire.extend(f"| {echapper(nom)} | {quantite(nombre)} |" for nom, nombre in sorted(sources_index.items()))
    repertoire.extend(["", "## Répartition par domaine et format", "", "| Domaine principal | Originaux indexés |", "|---|---:|"])
    repertoire.extend(f"| {echapper(domaine(code))} | {quantite(domaines[code])} |" for code in DOMAINS)
    if domaines[None]:
        repertoire.append(f"| Non renseigné | {quantite(domaines[None])} |")
    repertoire.extend(["", "| Format | Originaux archivés |", "|---|---:|"])
    repertoire.extend(f"| {echapper(nom)} | {quantite(nombre)} |" for nom, nombre in sorted(format_compte.items()))
    repertoire.extend(["", "| Contrôle d’intégrité de l’index | Originaux indexés |", "|---|---:|"])
    repertoire.extend(f"| {echapper(nom)} | {quantite(nombre)} |" for nom, nombre in sorted(controles.items()))
    repertoire.extend(["", "## Limites de couverture", ""])
    sans_texte = sum(len(document.get("pages_sans_texte") or []) for document in documents)
    if sans_texte:
        repertoire.append(f"- {quantite(sans_texte)} pages PDF sont signalées sans texte exploitable. Les originaux et les numéros de page restent accessibles.")
    if sites_sans_tentative:
        repertoire.append("- Hôtes configurés sans tentative enregistrée. " + ", ".join(sorted(sites_sans_tentative)) + ".")
    if sites_sans_succes:
        repertoire.append("- Hôtes d’origine sans récupération réussie. " + ", ".join(sorted(sites_sans_succes)) + ".")
    repertoire.extend([
        "- Les chiffres décrivent les archives locales et les points d’entrée parcourus. "
        "Les filtres thématiques, la profondeur de navigation, les interfaces dynamiques et les archives à accès restreint peuvent limiter la découverte.",
        "- Les volumes des téléchargements et des corps de réponse décrivent des fichiers reconstitués, y compris par reprise partielle. Les en-têtes, fichiers robots.txt, redirections et essais intermédiaires ne sont pas comptabilisés.",
        "- Le rapprochement par empreinte distingue les fichiers binaires. Des éditions ou numérisations différentes restent distinctes.",
        "- Le statut juridique dépend des références de vérification renseignées par document. "
        "Les statuts à vérifier et les incidents ouverts figurent dans les inventaires dédiés.",
        "- Les institutions sources regroupent les points d’entrée pour la collecte, y compris les copies hébergées par une autre institution. "
        "Les citations des actes doivent suivre les métadonnées de l’émetteur et du document.",
        "- Le contrôle physique du rapport compare le chemin et la taille de l’original à l’état de collecte. "
        "L’empreinte SHA-256 est calculée lors de l’archivage.",
        "", "## Fichiers de contrôle", "",
        "- [Couverture par institution et domaine](couverture.csv)",
        "- [Inaccessibles et vérifications manuelles](inaccessibles.csv)",
        "- [Doublons binaires](doublons.csv)",
        "- [Statuts juridiques non vérifiés](statuts_non_verifies.csv)", "",
    ])
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=logs, delete=False) as fichier:
        fichier.write("\n".join(repertoire))
        temporaire = Path(fichier.name)
    temporaire.replace(logs / "rapport_collecte.md")
