# Examen global de Dira

**Bilan.** Dira est utilisable pour retrouver des extraits dans les PDF archivés et ouvrir les pages correspondantes. Les résultats du pilote montrent un gain de recherche par rapport aux blocs fixes. Le lecteur génératif reste expérimental. Son dernier essai sur des questions inédites livre trois sorties exactes, complètes et justifiées sur six. L’article en anglais documente les résultats et leur périmètre. [Manuscrit](dira-evidence-retrieval.pdf)

## Résultats vérifiés

| Périmètre | Mesure | Résultat |
|---|---|---:|
| Pilote de recherche, 40 questions solubles | Preuves complètes dans les cinq résultats, blocs fixes | 19/40 |
| Même pilote | Preuves complètes, fusion des deux découpages | 24/40 |
| Même pilote | Preuves complètes, fusion avec priorité à l’article cité | 25/40 |
| Premier lot de six questions | Sorties exactes, complètes et justifiées, citations recopiées | 1/6 |
| Rejeu du même lot après changement de format | Sorties réunissant les trois critères, extraits numérotés | 5/6 |
| Deuxième lot, six questions inédites | Passage de référence retrouvé dans les cinq résultats | 6/6 |
| Même lot inédit | Sorties réunissant les trois critères | 3/6 |
| Même lot inédit | Réponses complètes et justifiées sur questions solubles | 2/4 |

Le passage de 19 à 25 représente six questions supplémentaires, soit 15 points sur ce pilote. Le gain concerne la preuve récupérée et le nombre de passages est constant. La longueur du texte rendu varie selon le découpage. Les 5/6 avec extraits numérotés sont issus d’un rejeu sur les cas qui ont servi à développer le format. Les 3/6 proviennent du lot suivant, avec le lecteur fixé avant l’essai. Les deux mini-lots ne permettent pas d’estimer la fiabilité générale ni d’attribuer leurs écarts à une seule modification. [Recherche](experience-bm25/README.md) · [Premier lot](evaluation-hors-pilote/README.md) · [Lot inédit](evaluation-confirmation/README.md)

## Ce qui est prêt et ce qui reste ouvert

| Composant | État vérifié |
|---|---|
| Recherche locale | La commande trouve des passages sur une question libre, place l’article demandé en tête lorsqu’il est reconnu et gère une requête vide. Les classements du pilote sont reproductibles avec l’index local. |
| Citations | Les extraits retournés proviennent des PDF et les chemins et pages sont vérifiables. Le lecteur peut encore choisir une citation authentique qui ne justifie pas l’affirmation. |
| Réponses rédigées | Les essais ont observé des sous-questions omises, des citations mal sélectionnées et des erreurs de format. La décomposition manuelle a corrigé un cas connu après normalisation d’un champ JSON. Son effet sur de nouvelles questions et la décomposition automatique restent à évaluer. |
| Intégrité du corpus | Les 1 165 originaux sont présents. 1 076 empreintes correspondent au catalogue et 89 diffèrent. Le catalogue SQLite de consultation passe le contrôle rapide. La base de reprise de la collecte présente des erreurs SQLite. |
| Couverture et collecte | Sur les 1 064 PDF conformes traités par Poppler, 490 ont fourni une extraction non vide. Les 574 autres sont hors de la couverture de cet index. Les scripts et configurations de collecte présents dans cette copie sont vides. |

Le mode disponible pour l’utilisateur est le **mode recherche avec extraits et pages**. Le choix de conserver ce mode comme résultat utilisable découle des tests en conditions locales. L’évaluation sur des instruments dont les PDF sont lisibles et déjà catalogués ne couvre pas la recherche après OCR ni la maintenance de la collecte.

## Reproduire les contrôles

Depuis la racine du projet, ces commandes relisent le pilote et recalculent les mesures à partir des sorties et notations archivées. Elles ne relancent pas Ollama.

```bash
python3 -B research/pilote-fr-v1/verifier.py
python3 -B research/evaluation-hors-pilote/verifier.py
python3 -B research/evaluation-hors-pilote/verifier.py \
  --journal research/evaluation-hors-pilote/reponses-ids.jsonl \
  --notation research/evaluation-hors-pilote/notation-ids.csv
python3 -B research/evaluation-hors-pilote/verifier.py --lot research/evaluation-confirmation
```

L’examen a aussi comparé les rejeux de normalisation et la fusion BM25 aux fichiers archivés. La notation de contenu reste l’annotation de recherche archivée. Le recalcul vérifie les chiffres qui en découlent. [Commande de recherche et préparation du cache](../README.md#rechercher-dans-les-pdf-archivés)
