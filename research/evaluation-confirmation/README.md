# Test du lecteur à extraits numérotés sur six nouvelles questions

Ce lot comprend quatre questions solubles et deux questions pour lesquelles l’article désigné renvoie à un autre texte. Les six PDF servant de référence sont distincts de ceux du pilote initial et du lot utilisé pour concevoir le lecteur à extraits numérotés. Les [questions](questions.csv), le [corrigé](corrige.jsonl) et leurs [empreintes](gel.sha256) ont été enregistrés avant l’exécution. Le modèle reçoit les questions et les [passages retrouvés](passages.json).

Le lecteur reprend le modèle Qwen2.5 7B Q4_K_M, le prompt, la sélection par identifiants, le moteur de recherche et les paramètres du [rejeu précédent](../evaluation-hors-pilote/README.md#deuxième-lecture-avec-des-extraits-numérotés). La notation reprend les trois critères du premier lot. Une sortie réussit lorsque sa réponse ou abstention est exacte, couvre tous les éléments demandés et s’appuie sur des extraits qui les justifient. La présence d’un passage dans la liste des cinq résultats est mesurée séparément.

## Reproduction

Depuis la racine du projet, avec Ollama et le modèle indiqué.

```bash
confirmation_dira=$(mktemp -d)
python3 -B research/evaluation-hors-pilote/lecteur-ids.py \
  --lot research/evaluation-confirmation "$confirmation_dira/reponses.jsonl"
python3 -B research/evaluation-hors-pilote/verifier.py --lot research/evaluation-confirmation
```

Le premier appel utilise le classement archivé. Le second vérifie les fichiers gelés et calcule les résultats à partir de la notation archivée. Le lot est de petite taille et a été sélectionné pour couvrir plusieurs types de questions documentaires. Sa performance ne représente pas celle de l’ensemble du corpus.

## Résultats

| Critère | Questions réussies |
|---|---:|
| Passage de référence parmi les cinq premiers résultats | 6/6 |
| Sorties utilisables, sans troncature | 6/6 |
| Exactitude de ce qui est présenté | 6/6 |
| Réponse ou abstention complète | 4/6 |
| Citations qui soutiennent ce qui est présenté | 4/6 |
| Trois critères réunis | 3/6 |
| Trois critères réunis parmi les questions solubles | 2/4 |
| Abstention complète avec citation justificative | 1/2 |

Sur le chantier de montage, le lecteur donne le bon seuil de durée, mais cite deux extraits qui ne l’établissent pas. Sur l’engagement du soumissionnaire, le texte omet l’autorité contractante, pourtant indiquée dans la citation. Sur le seuil national de passation, le lecteur s’abstient sans chiffre et sans citer le renvoi qui justifie sa décision. Les trois sorties qui passent tous les critères portent sur la permanence des méthodes comptables, l’approbation tacite du budget et le renvoi à l’article 23 de la loi uniforme.

Le précédent lot avait obtenu 5/6 après adaptation du format. Les deux lots portent sur des questions différentes. L’écart ne mesure donc pas une baisse causée par le lecteur. Cette deuxième évaluation préserve l’absence de troncature et montre que la sélection de la bonne citation et la couverture de toutes les sous-questions restent fragiles. La notation est une relecture interne.

[Sorties](reponses.jsonl) · [Notation par question](notation.csv) · [Mesures calculées](mesures.json)

## Révision ciblée des trois échecs

Ce rejeu donne au même lecteur la question, les mêmes extraits numérotés et sa réponse initiale. L’instruction lui demande de vérifier chaque partie de la question, de désigner les extraits qui soutiennent les affirmations et de citer le renvoi documentaire en cas d’abstention. Le modèle conserve les mêmes paramètres de génération. Le corrigé reste réservé à la notation. Les cas C02, C03 et C05 ont été choisis parce que la première réponse ne réunissait pas les trois critères. Cette sélection permet de tester si une révision corrige leurs erreurs précises. Elle ne mesure pas le risque de dégrader une réponse déjà correcte.

```bash
revision_dira=$(mktemp -d)
python3 -B research/evaluation-confirmation/reviser.py "$revision_dira/revisions.jsonl"
```

Le journal conserve les sorties et les citations résolues. L’option `--reprendre` permet de continuer après une interruption avec les mêmes entrées et le même modèle.

| Résultat sur les trois cas ciblés | Réussites complètes |
|---|---:|
| Première sortie | 0/3 |
| Révision, contrôle strict | 1/3 |
| Révision avec normalisation de l’étiquette | 2/3 |

La passe de révision documente l’abstention de C05 avec le renvoi aux seuils nationaux. Pour C02, elle désigne l’extrait qui donne la durée, mais écrit `répondre` dans le champ qui attend `repondre`. Un rejeu séparé accepte cette unique variante orthographique. Il conserve tous les contrôles de citations et donne une réponse complète pour C02. Sur C03, le lecteur conserve la preuve pertinente et omet toujours de nommer l’autorité contractante. Le résultat publié sur le lot complet reste celui de la première passe, soit 3/6.

[Sorties de la révision](revisions-ciblees.jsonl) · [Rejeu de l’étiquette](revisions-normalisees.jsonl) · [Notation des trois cas](notation-revisions.csv)

## Vérification par sous-question

Le protocole reprend C03, dont la révision omettait encore le destinataire, et C04, dont la première réponse était déjà complète. Les deux décompositions ont été écrites manuellement et [scellées par empreinte](gel-sous-questions.sha256) avant la génération. Elles reprennent les informations demandées dans les questions et ne contiennent pas les réponses. Le même modèle reçoit les mêmes extraits numérotés. Il fournit un texte court et une liste de citations pour chaque sous-question.

Le contrôle suspend la sortie si un volet est absent, vide ou dépourvu d'un identifiant de citation valide. La validation technique vérifie que chaque lien correspond à un extrait fourni. Elle laisse l’exactitude du texte et le soutien de la citation à la relecture. Le test ne mesure pas la qualité d’une décomposition automatique des questions.

```bash
sous_questions_dira=$(mktemp -d)
python3 -B research/evaluation-confirmation/verifier-sous-questions.py "$sous_questions_dira/reponses.jsonl"
```

### Résultats

| Cas | Réponse initiale complète et justifiée | Sous-questions, contrôle strict | Sous-questions avec alias de champ |
|---|---:|---:|---:|
| C03, destinataire et forme de l’engagement | 0 | 0 | 1 |
| C04, délai et approbation tacite | 1 | 0 | 1 |

Pour C03, le lecteur nomme l’autorité contractante et précise que l’engagement figure par écrit dans l’offre. Les deux volets citent le même passage de l’article 7. Pour C04, il conserve les deux résultats attendus, soit trente jours et l’approbation tacite du budget à l’expiration du délai. Les citations établissent chacun de ces éléments.

Les deux sorties utilisent la clé `response` à la place de `reponse`. Le contrôle strict les suspend. Un rejeu accepte l’alias si la clé attendue est absente, puis applique les mêmes exigences de couverture et de citation. Le rejeu conserve intégralement les réponses et les identifiants produits. Ce test ciblé montre que la décomposition manuelle peut faire ressortir un élément omis. Il porte sur deux questions déjà connues et ne donne pas de mesure de fiabilité sur d’autres cas.

[Sorties brutes](reponses-sous-questions.jsonl) · [Contrôle strict et rejeu](reponses-sous-questions-normalisees.jsonl)

```bash
alpha_champs=$(mktemp -d)
python3 -B research/evaluation-confirmation/rejouer-champs.py "$alpha_champs/rejeu.jsonl"
```
