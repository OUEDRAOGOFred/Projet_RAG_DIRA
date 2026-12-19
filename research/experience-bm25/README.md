# Première comparaison de recherche lexicale sur Dira

**Question de recherche.** À moteur identique, un découpage fondé sur les paragraphes et les lignes de tableau permet-il de retrouver plus souvent tous les passages nécessaires qu’un découpage fixe en blocs de 100 mots ?

## Résultats sur les 40 questions avec réponse

| Parmi les cinq premiers passages | Blocs de 100 mots | Découpage structuré |
|---|---:|---:|
| Au moins un original attendu | 36/40 | 38/40 |
| Au moins un extrait annoté complet | 25/40 | 22/40 |
| Tous les extraits nécessaires | 19/40 (47,5 %) | 18/40 (45,0 %) |

| Questions avec preuves complètes par famille | Fixe | Structuré |
|---|---:|---:|
| Références et définitions | 6/10 | 4/10 |
| Formulations courantes | 4/10 | 5/10 |
| Règles, exceptions et renvois | 6/10 | 3/10 |
| Tableaux financiers | 3/10 | 6/10 |

Les deux méthodes réussissent sur huit mêmes questions. Onze réussites sont propres au découpage fixe, dix au structuré, et onze questions échouent dans les deux configurations. Le faible écart global masque des résultats différents selon la question. Pour DIRA-P043, seul le découpage structuré couvre les en-têtes et les deux taux de recettes fiscales. Pour DIRA-P023, seuls les blocs fixes couvrent le prélèvement et le seuil auquel il cesse d’être obligatoire. La fusion ci-dessous teste cette complémentarité avec le même plafond de cinq résultats.

Sur 1 064 PDF traités, 490 ont livré au moins un caractère hors espaces et sauts de page, contre 574 sans texte. Les 18 sources annotées disposent de texte. Le moteur a indexé 83 014 blocs fixes et 376 023 passages structurés. Un passage peut être très court, notamment un numéro de page. Les 89 PDF à empreinte discordante et les 12 originaux d’un autre format sont hors de cette comparaison. Ces décomptes portent sur l’extraction directe, sans nouvel OCR.

## Fusion des deux listes de cinq passages

La fusion retrouve toute la preuve pour **24 des 40 questions**. Face au découpage fixe, elle gagne sept questions et en perd deux. Face au structuré, elle en gagne neuf et en perd trois. Ses 24 réussites figurent toutes parmi les 29 réussites cumulées des deux méthodes. Un original attendu apparaît pour 38 questions et au moins un extrait annoté pour 28 questions.

| Famille | Fixe | Structuré | Fusion |
|---|---:|---:|---:|
| Références et définitions | 6 | 4 | 7 |
| Formulations courantes | 4 | 5 | 5 |
| Règles, exceptions et renvois | 6 | 3 | 6 |
| Tableaux financiers | 3 | 6 | 6 |

Chaque passage reçoit un poids de 1/(60 + rang), les rangs commençant à 1. On y ajoute la meilleure contribution de l’autre liste, pondérée par le rapport intersection/union des positions de caractères dans le même PDF. Ce choix adapte la fusion par rang aux frontières différentes des deux index. Une première passe écarte les candidats dont le recouvrement avec un passage déjà retenu atteint 80 %. Si nécessaire, une seconde passe complète la liste en excluant les doublons exacts. En cas d’égalité de score, le meilleur rang individuel prime, puis la liste fixe. Les deux paramètres sont des choix expérimentaux. Le calcul du classement utilise uniquement les positions et rangs des candidats.

Les 50 requêtes ont chacune reçu cinq passages. Sur les 40 questions notées, cela représente en moyenne 2 979 caractères de source pour la fusion, 4 215 pour le fixe et 1 620 pour le structuré, espaces inclus, recouvrements entre résultats comptés à chaque occurrence. L’expérience contrôle le nombre de passages. Le temps de lecture et la qualité des réponses générées restent à mesurer.

Pour reproduire cette étape seule depuis la racine, lancer `python3 -B research/experience-bm25/fusion.py`. Le script utilise les classements archivés, relit les 18 originaux annotés, vérifie les trois scores des méthodes initiales pour chaque question et écrit le [détail des résultats fusionnés](fusion.csv).

## Protocole exécuté

Les deux index partagent les PDF, le texte extrait, les questions, les champs interrogeables et le classement BM25 de SQLite FTS5. Le corpus de recherche inclut tous les PDF dont l’empreinte correspond au catalogue, y compris les documents extérieurs au pilote. Poppler extrait directement les originaux avec l’option `-layout`. Cette expérience utilise la couche texte disponible, y compris l’OCR déjà incorporé dans les PDF. Les fichiers texte historiques de Dira relèvent d’une autre extraction.

- **Fixe.** Blocs disjoints de 100 mots délimités par les espaces, en continu dans chaque document. Le dernier bloc peut être plus court.
- **Structuré.** Dans chaque page, les lignes blanches, les débuts d’article ou de chapitre et un seuil de 1 500 caractères délimitent les passages. Sur les pages présentant plusieurs lignes à colonnes numériques, une heuristique rattache aux lignes détectées le début du tableau, pris comme en-tête. Les bornes sont des positions dans le texte original. Cette première version ne reconstitue pas les articles sur plusieurs pages ni les libellés de tableaux sur plusieurs lignes.
- **Requête et classement.** Les mots de la question, après retrait d’une liste fixe de mots courants, sont recherchés avec un OU. Les index utilisent le même titre, la même référence et la même institution source en plus du texte du passage. Le score BM25 emploie les poids par défaut. Les ex æquo sont départagés par ordre d’insertion. Cinq passages sont renvoyés, éventuellement du même document.
- **Mesure principale.** Les cinq résultats doivent couvrir ensemble tous les extraits d’au moins un jeu de preuves accepté, à la bonne position dans le bon original. Les espaces entre mots sont ignorés. Les titres ajoutés pour le classement ne comptent pas comme preuves. Pour les tableaux, les valeurs, unités et en-têtes annotés doivent aussi être couverts. Un passage équivalent situé ailleurs peut échapper à cette mesure s’il n’a pas été annoté.
- **Diagnostics.** `document_top5` indique la présence d’au moins un des originaux attendus, même si la question en exige deux. `passage_top5` indique qu’au moins un extrait annoté est entièrement couvert, ce qui peut être un simple en-tête. Les scores sont vides pour les dix questions à information insuffisante. Le classement brut y reste disponible pour une future évaluation de l’abstention.

Les résultats décrivent la recherche de passages sur le jeu de développement. Les cinq résultats peuvent représenter des longueurs de texte différentes. La comparaison ne permet donc pas d’attribuer à la seule position des coupures tout écart entre les deux index.

## Reproduction

Depuis la racine du projet, avec Python 3.11 ou ultérieur, SQLite FTS5 et Poppler (version utilisée : 26.01.0). Employer un dossier temporaire distinct pour chaque exécution.

```bash
cache_dira=$(mktemp -d)
python3 research/experience-bm25/extraire.py "$cache_dira"
python3 research/experience-bm25/comparer.py "$cache_dira" "$cache_dira/resultats"
```

Le [fichier par question](resultats.csv) contient les empreintes et les intervalles de caractères des cinq passages, dans l’ordre du classement. Les positions sont comptées depuis le début du texte complet produit par Poppler, sauts de page inclus, avec borne finale exclue. Le [relevé des volumes](volumes.json) donne les effectifs et la version de SQLite. Le corrigé sert uniquement à noter les passages retrouvés.

## Recherche par référence explicite

Le script [references.py](references.py) détecte des références numériques précédées d’un type d’acte dans la question. Il cherche ce couple dans le numéro du catalogue et dans les noms de fichiers dont la référence suit le type d’acte. Il tient compte des séparateurs comme le tiret ou la barre oblique et conserve les groupes de chiffres. Plusieurs documents identifiés par le même couple peuvent concourir. La règle ignore une date isolée ou un numéro d’article.

Pour chaque index, SQLite BM25 classe les passages issus des documents correspondants avec les mêmes mots de la question et les mêmes statistiques d’index. Le script fusionne ces listes, donne la priorité à leurs résultats et complète au besoin avec la fusion lexicale précédente. Quand aucune référence ne correspond, la fusion d’origine s’applique. Les pages et les positions restent liées aux originaux. Le corrigé intervient uniquement dans la mesure, après le classement.

La mesure `contexte_limite` indique si les passages couvrent l’ensemble des extraits qui documentent la limite d’une question sans réponse complète. Elle ne mesure ni l’abstention ni les champs du catalogue absents des passages. Les deux variantes conservent la limite de cinq résultats.

Après extraction du même fonds, la comparaison se reproduit depuis la racine.

```bash
python3 -B research/experience-bm25/references.py "$cache_dira" --sortie "$cache_dira/references.csv"
```

### Résultats

| Preuve parmi les cinq résultats | Fusion | Référence exacte | Référence et article |
|---|---:|---:|---:|
| Au moins un document attendu | 38/40 | 38/40 | 38/40 |
| Au moins un extrait annoté | 28/40 | 29/40 | 30/40 |
| Ensemble complet | 24/40 | 24/40 | 25/40 |

Le détecteur a identifié une référence sur 18 questions, dont 13 avec réponse. La priorité par document a gagné DIRA-P028 et perdu DIRA-P023. Dans cette dernière, le document est le bon, mais le classement écarte l’alinéa qui fixe le seuil d’arrêt du prélèvement. Sur les 32 autres questions, les cinq résultats sont les mêmes que dans la fusion de départ.

La variante `--article` cherche un en-tête d’article correspondant dans le PDF lorsqu’une seule référence aboutit à un seul PDF et qu’un seul numéro d’article est demandé. Elle place en tête le texte allant de l’en-tête jusqu’à l’en-tête d’article suivant ou la fin du document, à condition que le segment identifié soit unique et ne dépasse pas 2 000 caractères. Le cinquième résultat précédent cède sa place si la liste est pleine. La règle s’applique à trois questions. Elle fournit la preuve complète à DIRA-P005 et couvre le passage qui explique l’information manquante pour DIRA-P001 et DIRA-P046. Pour DIRA-P001, la référence seule donne cinq passages de la bonne instruction mais laisse l’article 2 hors de la liste. La règle de l’article résout précisément ce manque.

[Résultats par référence](references.csv) · [Résultats par référence et article](references-articles.csv) · [Vérification du lecteur sur les deux abstentions](../experience-lecture/README.md)

Pour reproduire la variante par article, ajouter `--article` à la commande ci-dessus et choisir un fichier de sortie distinct.
