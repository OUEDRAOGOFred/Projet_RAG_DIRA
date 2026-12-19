# Première évaluation sur des questions hors pilote

Six nouvelles questions portent sur six actes ou documents dont les PDF n’avaient pas servi à annoter le pilote. Cinq questions sont solubles et une demande un montant que l’article désigné ne précise pas. Le lot vise à examiner les réponses finales et leurs preuves. Le choix des six questions ne permet pas d’estimer la performance sur l’ensemble du corpus.

Les [questions](questions.csv) et le [corrigé avec extraits de référence](corrige.jsonl) ont été figés avant l’envoi des requêtes au lecteur. [Empreintes du gel](gel.sha256). La recherche utilise l’index Dira normal avec fusion et priorité aux articles. Le [journal des cinq passages par question](passages.json) contient les entrées du lecteur. Le lecteur reçoit chaque question et ses passages, avec les rangs et les titres. Le corrigé sert seulement à l’évaluation.

## Résultats

| Critère | Questions réussies |
|---|---:|
| Passage de référence retrouvé dans les cinq résultats | 6/6 |
| Exactitude | 2/6 |
| Complétude | 1/6 |
| Citations qui justifient la sortie présentée | 2/6 |
| Trois critères réunis | 1/6 |
| Trois critères réunis sur les questions solubles | 0/5 |

La réussite est l’abstention sur le montant de l’agrément de la BRVM. Le lecteur cite l’article 4, qui renvoie à une autre instruction pour fixer la somme. Une réponse donne un délai de sept jours avec une citation exacte mais omet le point de départ. Une autre donne correctement les deux périodes de constitution des réserves et renvoie au mauvais passage pour la seconde. Les trois autres sorties sont tronquées au plafond de 256 tokens. La preuve était disponible dans les cinq résultats pour chaque question.

La notation compare la sortie que le contrôle laisserait consulter au corrigé gelé. Elle compte comme échec une réponse suspendue même si son brouillon contient une partie juste. Les mesures sont descriptives et concernent le lecteur et les réglages testés. [Mesures calculées](mesures.json) · [Détail de la notation](notation.csv)

## Barème

| Critère | Réussite |
|---|---|
| Exactitude | La réponse présentée fournit au moins un élément de fond demandé et n’avance aucune affirmation erronée ou hors du périmètre de la question. Pour une abstention attendue, elle ne donne pas de montant et établit que la pièce est insuffisante. |
| Complétude | La réponse couvre tous les éléments du corrigé. Une abstention attendue couvre la raison documentaire et indique l’élément manquant. |
| Citations | Chaque affirmation essentielle est soutenue par la citation indiquée, vérifiée dans le PDF. La seule présence d’une citation dans un passage ne suffit pas. Une citation qui décrit la limite est requise pour l’abstention attendue. |
| Réussite complète | Les trois critères sont réunis sur la même question. |

Une sortie tronquée, une réponse suspendue par le contrôle ou une abstention injustifiée ne valide aucun des trois critères sur une question soluble. Une citation valide dans une réponse incomplète peut être jugée suffisante pour les affirmations effectivement présentées. La complétude reste alors évaluée séparément. Des preuves équivalentes sont recevables si elles établissent la même affirmation dans le document et la version demandés. Le détail des appréciations est conservé par question.

Le lecteur utilise Qwen2.5 7B quantifié Q4_K_M avec une instruction qui demande des citations courtes et regroupe les éléments couverts par une même preuve. Le relevé conserve le texte brut, le motif de fin, le contrôle strict et le contrôle autorisant un rapprochement typographique unique. Le rapprochement rétablit la graphie de l’original. L’évaluation s’appuie sur le résultat après ce contrôle puis sur une lecture des citations.

## Reproduction

Depuis la racine, avec le modèle local et le classement archivé, lancer le lecteur avec un nouveau chemin de sortie. La vérification des mesures publiées utilise la notation humaine archivée.

```bash
rejeu_dira=$(mktemp -d)
python3 -B research/evaluation-hors-pilote/lancer.py "$rejeu_dira/reponses.jsonl"
python3 -B research/evaluation-hors-pilote/verifier.py
```

Si une exécution s’interrompt, l’option `--reprendre` réutilise le même journal en contrôlant le digest du modèle et du protocole. [Sorties du lecteur](reponses.jsonl) · [Notation par question](notation.csv)

## Deuxième lecture avec des extraits numérotés

Le rejeu conserve les six questions, le corrigé, les cinq résultats de recherche, le modèle, la quantification, la température, la graine et le plafond de 256 tokens. Le nouveau format découpe le texte des passages en unités courtes, retire les doublons textuels dans un même PDF et attribue un identifiant à chaque unité. Les titres et les pages restent associés aux citations dans le résultat. Le modèle reçoit les extraits numérotés et renvoie une réponse courte avec les identifiants des éléments qui la soutiennent. Le logiciel rétablit les mots de la source à partir de ces identifiants. Le prompt, le découpage du contexte et le format de sortie changent ensemble.

Un identifiant invalide ou un JSON tronqué suspend la réponse. Une réponse qui choisit de s’abstenir garde les extraits valides et écarte le texte rédigé par le modèle. Le même barème sert à examiner la complétude et le soutien de chaque réponse. Le contrôle des identifiants garantit l’origine des extraits affichés. Leur pertinence pour les affirmations reste une question de lecture.

```bash
rejeu_dira=$(mktemp -d)
python3 -B research/evaluation-hors-pilote/lecteur-ids.py "$rejeu_dira/reponses.jsonl"
```

Ce rejeu intervient après observation des erreurs du premier essai. Les six cas servent ici à diagnostiquer la correction. Ils restent insuffisants pour estimer la performance du format sur de nouvelles questions.

### Résultats du rejeu

| Critère | Citations recopiées par le modèle | Extraits numérotés |
|---|---:|---:|
| Sorties tronquées | 3/6 | 0/6 |
| Sorties rejetées par le contrôle technique | 4/6 | 0/6 |
| Exactitude | 2/6 | 5/6 |
| Complétude | 1/6 | 6/6 |
| Citations justificatives | 2/6 | 5/6 |
| Trois critères réunis | 1/6 | 5/6 |
| Trois critères réunis sur les questions solubles | 0/5 | 4/5 |
| Tokens générés par sortie, médiane | 243 | 75 |

Le passage sur le délai étaye désormais la durée et son point de départ. Sur les réserves, chacun des deux extraits est correctement attribué. La réponse budgétaire couvre les deux montants et la réponse sur la directive identifie les deux acteurs. L’abstention sur l’agrément reste justifiée. La seule réponse qui échoue sur l’ensemble du barème attribue à l’article 3 une règle qui figure à l’article premier. Les bonnes citations sont présentes malgré l’erreur dans le texte rédigé.

[Sorties du rejeu](reponses-ids.jsonl) · [Notation](notation-ids.csv) · [Mesures vérifiables](mesures-ids.json)

```bash
python3 -B research/evaluation-hors-pilote/verifier.py \
  --journal research/evaluation-hors-pilote/reponses-ids.jsonl \
  --notation research/evaluation-hors-pilote/notation-ids.csv
```
