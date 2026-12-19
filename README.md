# Bibliothèque juridique et financière de Dira Consulting

Corpus documentaire de référence pour le Burkina Faso. Les fichiers sont classés dans les répertoires thématiques `01_…` à `11_…`. Chaque répertoire institutionnel utilise l’émetteur lorsque les éléments de collecte l’identifient et l’institution source dans les autres cas. Les sources et les émetteurs sont distingués dans le catalogue.

Les originaux sont conservés localement. Un nom de fichier peut inclure l’institution, l’année, le type, la référence et l’intitulé lorsqu’ils sont disponibles au moment du téléchargement. Un suffixe SHA-256 identifie les collisions de nom. Les URL officielles, les URL effectives et les chemins relatifs figurent dans l’index. Lorsque plusieurs URL fournissent les mêmes octets, le catalogue conserve un original et liste toutes les occurrences connues.

## Catalogue et rapports

Pour le projet de recherche RAG, consulter [l’article en anglais](research/dira-evidence-retrieval.pdf), [l’examen global et les résultats reproductibles](research/examen-global.md) et [le pilote de 50 questions en français](research/pilote-fr-v1/README.md). Le pilote relie chaque question aux passages de référence ou aux éléments manquants pour conclure.

| Fichier | Contenu |
|---|---|
| [documents.csv](metadata/documents.csv), [documents.json](metadata/documents.json), [documents.jsonl](metadata/documents.jsonl) | Métadonnées des originaux, une ligne par empreinte SHA-256. |
| [documents.sqlite](metadata/documents.sqlite) | Catalogue interrogeable. Les tables `occurrences` et `relations` complètent la table `documents`. |
| [relations.jsonl](metadata/relations.jsonl) | Renvois détectés et relations juridiques documentées. Le champ `verifie` identifie les relations liées à une preuve institutionnelle. |
| [Rapport de collecte](logs/rapport_collecte.md) | Volumes, répartitions, incidents et limites constatées. |
| [Vérification des téléchargements](logs/verification_telechargements.md) | Contrôles d’intégrité et état de la file à la date de l’instantané. |
| [Inaccessibles](logs/inaccessibles.csv), [Doublons](logs/doublons.csv) | Échecs, restrictions, pages à vérifier et URL aux octets identiques. |
| [Couverture](logs/couverture.csv), [Statuts à vérifier](logs/statuts_non_verifies.csv) | Couverture par institution et domaine, et liste des statuts juridiques en attente de preuve. |

Les champs vides correspondent à des informations non établies. L’appartenance à l’UMOA, à l’UEMOA, à l’OHADA ou à la CIMA donne le cadre territorial à examiner pour chaque acte. Le caractère applicable à une entité ou une opération précise dépend du champ matériel, des dates et des dispositions transitoires. Une page d’archive ou une date de mise en ligne ne prouve pas la vigueur juridique. `non_verifie` couvre les cas sans preuve suffisante. Les libellés explicites du registre source et leurs liens sont conservés lorsqu’ils sont disponibles. Les groupes de versions par référence ou URL sont des rapprochements bibliographiques, y compris lorsque plusieurs publications reproduisent le même acte avec des octets différents.

## Rechercher dans les PDF archivés

Depuis la racine du projet, avec Python 3.11 ou plus récent, SQLite FTS5, Poppler et la dépendance `requests` installés, lancer une question avec le [mode recherche](scripts/rechercher.py).

```bash
python3 -B scripts/rechercher.py "Quelles sont les quatre composantes des états financiers des SFD selon l’instruction 001-02-2018 ?"
```

La commande retourne jusqu’à cinq extraits avec le titre, la page physique du PDF et le chemin de l’original. Si la question cite un acte et un numéro d’article que le moteur identifie dans le PDF, l’article passe en tête. L’option `--json` expose les résultats structurés avec, quand le catalogue la renseigne, l’URL de la source. Le mode recherche affiche le texte extrait des originaux.

Sur une autre machine ou avec un nouvel instantané, préparer un dossier de cache dédié. Le premier lancement de la recherche construit les deux index SQLite et les réutilise pour les requêtes suivantes.

```bash
python3 -B research/experience-bm25/extraire.py ~/.cache/dira/recherche
python3 -B scripts/rechercher.py "Quels textes traitent des comptes des institutions de microfinance ?"
```

Pour utiliser un autre dossier, le fournir à `extraire.py` puis à `rechercher.py --cache`. Le cache utilise les couches texte disponibles dans les PDF dont l’empreinte correspond au catalogue. Les pages dépourvues de texte nécessitent une extraction OCR distincte.

## Reprendre la collecte

Les commandes ci-dessous décrivent la collecte historique. Dans cette copie, les scripts et configurations correspondants sont vides et la base de reprise consolidée présente des erreurs d’intégrité. Le mode recherche utilise les PDF et le catalogue archivés. [État vérifié](research/examen-global.md)

Utiliser Python 3.11 ou plus récent. Installer Poppler pour `pdfinfo`, `pdftotext` et `pdftoppm`. Tesseract avec les modèles `fra` et `eng` permet de traiter les scans. Antiword lit les anciens fichiers Word, et LibreOffice prend en charge leur conversion ainsi que celle des anciens fichiers Excel.

```bash
python -m pip install -r requirements.txt
python -B scripts/collecter.py --etat metadata/collecte_unifiee.sqlite --reessayer-reseau
python -B scripts/indexer.py --etat metadata/collecte_unifiee.sqlite
python -B scripts/verifier.py --etat metadata/collecte_unifiee.sqlite
```

Avec la même base d’état, la commande reprend les URL en attente et conserve les téléchargements validés. Les échecs temporaires sont remis en file par `--reessayer-reseau`. `--reessayer-echoues` remet aussi en file les autres échecs de récupération, dont les réponses HTTP 404. Quand un serveur accepte les requêtes par plage et fournit un validateur HTTP exploitable, la collecte peut reprendre un transfert incomplet à partir des octets déjà reçus. Dans les autres cas, la collecte reprend le fichier depuis le début. `--actualiser` revalide les URL déjà traitées avec les validateurs HTTP disponibles. `--reessayer` revérifie également les autres incidents, en appliquant de nouveau les restrictions d’accès. Un seul collecteur doit utiliser une même base d’état à la fois.

Les fichiers `scripts/sources_national.json`, `scripts/sources_banking.json` et `scripts/sources_community.json` contiennent les points d’entrée, URL documentaires et éléments de provenance. Les clés `url_include` et `link_selector` servent à cibler les paginations et liens d’un site. Les pages dont le contenu est uniquement généré côté client demandent des liens publics explicitement identifiés dans ces configurations. `python -B scripts/actualiser_amf.py` actualise les liens des trois registres publics de l’AMF-UMOA. Le collecteur limite le débit par hôte, vérifie `robots.txt`, conserve les réponses en échec au journal et laisse les pages authentifiées, protégées ou inaccessibles à l’inventaire. Le journal partagé des requêtes est disponible dans `logs/collecte.log`.

Pour exécuter des lots indépendants, utiliser une base d’état distincte par lot et des URL disjointes. Consolider ensuite les bases dans une nouvelle sortie ou dans une sortie de consolidation existante avec `scripts/fusionner.py --sortie SORTIE LOT1 LOT2`. Les fichiers `collecte*.sqlite` gardent l’état de reprise et l’historique des tentatives. Ils servent au collecteur, tandis que `documents.sqlite` est destiné à la consultation.

Pour la CIMA, le collecteur lit les cibles des boutons « Télécharger » dans les fiches et dans la dernière colonne des tableaux officiels. Les champs `url_source`, `url_telechargement` et, lorsqu’il est connu, `url_tableau_officiel` permettent de retrouver le document et sa provenance. Une fiche en échec peut passer à `resolu_fichier` lorsqu’un lien documenté mène à un original archivé. Ses tentatives précédentes restent au journal.

## Texte intégral

Le texte juridique extrait est conservé dans `metadata/textes/`. Le Markdown des pages HTML est placé à côté de leur original. Les commentaires `<!-- page: N -->` identifient les pages PDF. L’extraction garde les titres, articles, annexes, renvois et tableaux dans la mesure où la structure de l’original est lisible.

```bash
python -B scripts/indexer.py --etat metadata/collecte_unifiee.sqlite --ocr-pages 3
```

`--ocr-pages` fixe, par PDF, le nombre maximal de pages sans couche texte à reconnaître. Augmenter la limite selon les moyens disponibles. Les résultats OCR peuvent contenir des erreurs de reconnaissance. Le catalogue signale les pages sans texte exploitable, les avertissements et les échecs d’extraction. Pour toute citation ou vérification juridique, consulter la page de l’original conservé.
