# Comparaison de deux lecteurs sur quatre nouvelles questions

Ce test utilise quatre PDF distincts de ceux des trois lots précédents. Deux questions demandent deux éléments documentaires et deux demandent si une valeur ou un délai peut être établi à partir d’un seul article. Les [questions](questions.csv), le [corrigé](corrige.jsonl) et les [sous-questions](sous-questions.json) ont été figés avant génération. Les sous-questions donnent la structure attendue, sans fournir de réponse. [Empreintes](gel.sha256)

## Comparaison

Les deux lecteurs reçoivent les mêmes cinq passages, découpés en extraits numérotés, avec le même modèle Qwen2.5 7B Q4_K_M, la même température, la même graine et le même plafond de génération. Le lecteur de référence est celui du lot précédent. Le lecteur expérimental reçoit en plus les sous-questions et produit un texte et des citations pour chacune. Lors d’une abstention, le texte doit préciser ce qui manque et les citations doivent documenter cette limite. Les variantes utilisent des instructions et des formats de sortie différents.

Le contrôle technique vérifie les clés des sous-questions, les citations et la présence des nombres écrits en chiffres et des numéros d’article dans les extraits indiqués. Il suspend les éléments incomplets ou dépourvus de ce rapprochement. Ce contrôle lexical peut rejeter une reformulation équivalente et peut laisser passer une affirmation qui détourne un chiffre présent dans la citation. La relecture évalue donc séparément le sens et la portée de chaque extrait.

## Barème

- **Exactitude** : au moins un élément demandé exact, sans affirmation erronée. Pour une abstention attendue, la sortie doit reconnaître l’insuffisance sans inventer la valeur.
- **Complétude** : tous les éléments demandés sont couverts. Pour une abstention attendue, la raison et l’information nécessaire sont identifiables dans la sortie ou sa citation.
- **Citations** : les extraits indiqués soutiennent effectivement tous les éléments formulés et se rapportent à la pièce demandée.
- **Réussite complète** : les trois critères sont réunis. Une sortie suspendue par le contrôle est comptée comme un échec de livraison. Une abstention prudente face à un défaut de recherche est signalée dans la notation, même quand la question possède une réponse dans le corpus.

La recherche et la rédaction ont des effets distincts. Le passage de référence est intégralement présent parmi les cinq résultats pour V01 et V03. Pour V02, le moteur remonte notamment le titre de l’article 2 sans son alinéa fixant le délai. Pour V04, il remonte un texte qui s’interrompt avant le renvoi attendu. Le classement est conservé intégralement pour les deux lecteurs. [Passages fournis](passages.json)

## Résultats

| Critère sur quatre questions | Lecteur de référence | Lecteur avec contrôle |
|---|---:|---:|
| Sorties suspendues | 0/4 | 3/4 |
| Sorties exactes | 3/4 | 1/4 |
| Sorties complètes | 1/4 | 1/4 |
| Sorties avec citations justificatives | 2/4 | 1/4 |
| Trois critères réunis | 1/4 | 1/4 |

Les deux lecteurs ont fourni la réponse complète sur les fréquences du TOFE. Le lecteur contrôlé l’a répartie en deux éléments, chacun soutenu par son extrait. Sur le délai boursier, le premier lecteur a affirmé un délai de 60 jours à compter de la clôture, avec un numéro de page et un en-tête en guise de citations. Le nouveau lecteur a reconnu dans son brouillon que le délai manquait, mais n’a produit qu’un seul volet sous une forme invalide. La sortie a été suspendue. Appliqué séparément à la première réponse, le contrôle lexical bloque aussi le chiffre de 60 jours absent de ses citations.

Sur le taux national, le lecteur de référence a correctement expliqué la fourchette, sans préciser quelle pièce nationale consulter. Le nouveau lecteur a trouvé l’extrait pertinent mais a laissé l’explication vide. Sur la mise à jour du profil, le renvoi attendu manquait dans les deux contextes. Le nouveau lecteur a laissé l’explication vide, ce qui a déclenché la suspension.

Le contrôle a donc réduit les affirmations livrées sans preuve sur cet échantillon, au prix de sorties partielles ou d’abstentions non livrées. Le taux de réponses complètes et justifiées n’a pas augmenté. Le faible effectif et les différences de format et de consigne limitent l’interprétation. La notation a été effectuée par lecture des textes et des citations sur quatre cas. Le lecteur contrôlé reste expérimental.

[Mesures](mesures.json) · [Notations du lecteur de référence](notation-base.csv) · [Notations du lecteur avec contrôle](notation-verifie.csv) · [Sorties de référence](reponses-base.jsonl) · [Sorties contrôlées](reponses-verifiees.jsonl)

## Reproduction

Les commandes relancent les deux lecteurs dans un répertoire neuf. Le script de mesure relit les sorties et les notations archivées.

```bash
essai_verification=$(mktemp -d)
python3 -B research/evaluation-hors-pilote/lecteur-ids.py \
  --lot research/evaluation-verification "$essai_verification/base.jsonl"
python3 -B research/evaluation-verification/lecteur-verifie.py "$essai_verification/controle.jsonl"
python3 -B research/evaluation-verification/mesurer.py
```

Le deuxième appel utilise les extraits numérotés du journal initial archivé, dont il vérifie le digest de modèle. Les nouvelles sorties restent distinctes des sorties de l’expérience.

## Rejeu après correction de la recherche d’article

Sur V02, l’article 2 commence après un saut de page dans le texte extrait. Le détecteur reconnaît désormais cette position comme un début de ligne. Sur V04, la question limite explicitement la lecture à l’article 6 et mentionne l’article 5 pour décrire le renvoi. Le détecteur retient le premier comme article demandé. Les questions qui citent plusieurs articles sans en désigner un de cette manière restent traitées par le classement général.

Les passages annotés de V02 et V04 arrivent au rang 1 après correction. Les classements de V01 et V03 restent identiques. Le nouveau classement est archivé séparément. Le rejeu des deux cas utilise le même modèle, les mêmes sous-questions, le même prompt et les mêmes contrôles de sortie. Il permet d’observer l’effet du changement de recherche sur ces cas connus.

[Classement après correction](passages-articles.json) · [Empreinte du classement](gel-passages-articles.sha256)

```bash
rejeu_articles=$(mktemp -d)
python3 -B research/evaluation-verification/lecteur-verifie.py \
  --passages research/evaluation-verification/passages-articles.json \
  --question V02 --question V04 "$rejeu_articles/reponses.jsonl"
```

| Mesure du rejeu ciblé | Avant | Après |
|---|---:|---:|
| Passage attendu au premier rang | 0/2 | 2/2 |
| Sortie exacte, complète et justifiée | 0/2 | 1/2 |

Sur V02, la réponse indique les trente jours et la date de tenue des assemblées générales ordinaires appelées à approuver les comptes. Le même extrait de l’article 2 justifie les deux éléments. Sur V04, le lecteur s’abstient sans texte ni citation malgré le renvoi disponible au point 3 de l’article 5. Le contrôle suspend toujours cette sortie.

Le fichier des classements du pilote est identique octet par octet après reconstruction. Les 50 classements et le score de 25/40 pour les questions solubles restent donc identiques. Les deux cas rejoués ont servi à diagnostiquer les erreurs de recherche. Ils permettent d’attribuer le changement de contexte à la correction, avec une seule réponse complète observée après rejeu. [Sorties du rejeu](reponses-articles.jsonl) · [Notation](notation-articles.csv)
