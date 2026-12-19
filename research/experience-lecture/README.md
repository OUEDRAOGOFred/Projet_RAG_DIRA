# Lecture des passages et abstention sur le pilote Dira

Cette expérience teste la réponse produite après la fusion BM25. Les entrées sont les cinquante questions en français et les cinq passages enregistrés pour chacune dans [le classement fusionné](../experience-bm25/fusion.csv). Le lecteur reçoit le titre, le numéro du passage, les pages et le texte. Le journal conserve aussi le chemin vers l’original. Les extraits conservent les espaces des tableaux et les défauts de la couche OCR. Le statut juridique du catalogue ne fait pas partie de cette entrée.

## Résultats sur les 50 questions

| Mesure | Résultat |
|---|---:|
| Sorties exploitables selon le protocole | 47/50 |
| Questions solubles avec preuve complète dans les cinq passages | 24/40 |
| Questions solubles où le lecteur a choisi de répondre | 0/40 |
| Questions solubles avec preuve complète dans les passages cités | 0/40 |
| Signal d’abstention sur les questions à information insuffisante | 9/10 |
| Abstentions complètes après relecture du texte | 0/10 |

Parmi les 40 questions solubles, le lecteur a choisi l’abstention dans 38 cas et produit une sortie inexploitable dans deux cas. Parmi les dix cas où une abstention était attendue, neuf sorties portent la bonne étiquette. La [revue des dix textes](revue-abstention.csv) relève toutefois des refus génériques, des hors-sujets et deux conclusions chiffrées incompatibles avec l’abstention. Sur DIRA-P048, le lecteur indique correctement que les données de Bobo-Dioulasso manquent. La réponse reste partielle car elle omet la distinction entre l’agrégat national et le montant de la ville.

Sur DIRA-P010, le texte énumère les quatre composantes attendues des états financiers, mais les laisse sans citation et ajoute des coordonnées extraites du pied de page comme si elles figuraient dans les annexes. Sur DIRA-P025, le modèle mêle une autre ligne du tableau à la question sur les dépenses de personnel. Ces exemples montrent comment une information disponible dans les passages peut être déformée pendant la rédaction.

## Test ciblé du prompt

Quatre questions ont été rejouées après retrait du seul exemple JSON d’abstention, avec les mêmes passages, paramètres et modèle. Les quatre sorties sont des objets JSON, mais aucune ne contient les trois champs attendus. Pour DIRA-P010, l’objet donne les quatre composantes exactes des états financiers, sans décision ni citation. Ce test exploratoire montre une sensibilité de la sortie à l’exemple. Il ne permet pas d’estimer l’effet d’un autre prompt sur les 50 questions. [Quatre sorties sans l’exemple](sans-exemple.jsonl)

## Méthode

Le lecteur textuel local Qwen2.5 (étiquette Ollama `qwen2.5:0.5b`) traite les cinq passages. Un essai technique préalable avec Qwen3-VL 4B a atteint 320 tokens sans fournir de réponse JSON à la première question. Cet essai ne contribue pas aux scores. Chaque question ouvre une conversation distincte. L’instruction demande une réponse concise en français ou une abstention motivée, avec les numéros des passages utilisés. L’instruction spécifie les champs `decision`, `reponse` et `citations`. Le modèle utilise le mode JSON d’Ollama. Les options sont fixées à une température de 0, une graine de 17, une fenêtre de 8 192 tokens et au plus 320 tokens générés. Le script conserve le digest du modèle, le motif de fin et les passages effectivement présentés. Le corrigé reste en dehors du processus de génération.

Les [sorties brutes](reponses.jsonl) permettent de lire exactement ce que le modèle a vu et répondu. Le [relevé automatique](decisions.csv) compare sa décision à celle du pilote. Pour une question soluble, il vérifie aussi si les passages cités couvrent un ensemble complet d’ancrages acceptés. Un texte peut rester incorrect même si ses citations contiennent la bonne preuve. Une citation différente peut aussi être suffisante à la lecture. La vérification du contenu et des justificatifs demande donc une appréciation distincte.

## Critères pour relire les réponses

Pour chaque question soluble, relever si le texte fournit tous les éléments essentiels du corrigé, respecte le périmètre et conserve les unités et les dates. Vérifier ensuite le soutien des passages effectivement cités. La colonne automatique de couverture des ancrages mesure une propriété plus stricte, à savoir la présence de tous les extraits de l’un des ensembles de référence.

Pour chaque question à information insuffisante, vérifier que le texte explique la limite et s’abstient sur l’élément manquant. Un champ `decision` égal à `insuffisant` ne suffit pas si le texte avance tout de même une valeur ou une conclusion non justifiée. Une sortie tronquée, un JSON inexploitable ou une référence hors des cinq passages constitue un échec technique.

## Reproduction

Depuis la racine, avec Python, requests, Poppler et le modèle local indiqué. Les chemins de sortie suivants permettent de conserver les sorties archivées.

```bash
essai_dira=$(mktemp -d)
python3 -B research/experience-lecture/lire.py "$essai_dira/reponses.jsonl"
python3 -B research/experience-lecture/mesurer.py "$essai_dira/reponses.jsonl" "$essai_dira/decisions.csv"
```

## Deux questions rejouées avec la référence et l’article

Sur DIRA-P001 et DIRA-P046, la nouvelle recherche met l’article demandé en premier. Les deux textes contiennent désormais le passage qui explique pourquoi la pièce demandée ne permet pas de fournir le montant. Les mêmes paramètres de lecture ont produit à nouveau deux abstentions contradictoires. Le champ de décision indique une information insuffisante, mais le texte avance une amende ou un déficit sans citation. Dans ce test ciblé, améliorer la recherche a résolu l’absence de la disposition dans les résultats. Le problème de rédaction subsiste.

[Sorties issues de la priorité par référence](reponses-references.jsonl) · [Sorties issues de la priorité par référence et article](reponses-articles.jsonl)

## Contrôle avant affichage

[publier.py](publier.py) reçoit le journal du lecteur et produit les données destinées à l’affichage. Il conserve le texte généré uniquement si le lecteur a terminé sa réponse, choisi de répondre et fourni au moins un numéro de passage valide. Une réponse admise porte le statut `reponse_a_verifier`. Le contrôle vérifie l’existence de la citation et son rang. Le soutien de chaque affirmation par le passage reste à vérifier.

En cas d’abstention, de citation absente ou de sortie invalide, le script produit un message fixe et conserve les extraits issus des PDF, avec le titre, le chemin et les pages. Les extraits suivent l’ordre de recherche. Le texte du lecteur reste accessible dans le journal expérimental.

| Rejeu | Réponses rédigées admises | Affichages avec passages seuls |
|---|---:|---:|
| 50 questions de la fusion lexicale | 0 | 50 |
| Deux questions avec l’article placé en tête | 0 | 2 |

Sur les 50 questions, 48 affichages suivent une décision d’abstention du lecteur et deux suivent une sortie tronquée. Une abstention sans champ de citations suffit à suspendre la réponse. Le classement fournit toujours les cinq passages, dont l’ensemble des preuves attendues sur 24 des 40 questions solubles. Ce résultat ne mesure pas la capacité de l’utilisateur à interpréter les extraits par lui-même. Dans les deux cas rejoués avec l’article en tête, le contrôle retire le montant proposé par le lecteur et présente toujours la disposition demandée et les autres résultats.

[Affichage des 50 questions](affichage-pilote.jsonl) · [Affichage des deux questions avec l’article en tête](affichage-articles.jsonl)

Pour reproduire le rejeu depuis la racine, choisir un chemin de sortie neuf.

```bash
essai_affichage=$(mktemp -d)
python3 -B research/experience-lecture/publier.py research/experience-lecture/reponses.jsonl "$essai_affichage/pilote.jsonl"
python3 -B research/experience-lecture/publier.py research/experience-lecture/reponses-articles.jsonl "$essai_affichage/articles.jsonl"
```

## Lecteur textuel avec citations littérales

Ce test ciblé utilise Qwen2.5 7B quantifié en Q4_K_M sur les cinq passages du classement avec priorité aux articles. Il porte sur l’amende (DIRA-P001), les composantes des états financiers (DIRA-P010), la déclaration du transport physique (DIRA-P020) et le déficit effectivement constaté (DIRA-P046). Il change simultanément le modèle et l’instruction de rédaction. Il mesure le comportement de cette configuration sur quatre cas choisis et ne permet pas d’isoler l’effet de chaque changement.

Le lecteur doit associer un extrait à chacune de ses affirmations. Après normalisation des espaces, le contrôle retrouve la citation dans un seul fragment du passage désigné et conserve le chemin du PDF et les pages du fragment. Une citation introuvable suspend la réponse. Une réponse qui passe ce contrôle reste à relire. Un extrait authentique peut être accompagné d’une affirmation que le texte ne soutient pas. En cas d’abstention, le contrôle conserve les citations valides sans reprendre le texte rédigé par le modèle.

Le [journal avec les quatre essais](citations-ciblees.jsonl) conserve les entrées, les sorties brutes et les résultats du contrôle. Depuis la racine, avec le modèle textuel local disponible, on peut reproduire l’essai avec un chemin de sortie neuf.

```bash
essai_citations=$(mktemp -d)
python3 -B research/experience-lecture/lecteur-citations.py "$essai_citations/journal.jsonl"
```

### Rejeu après rétablissement typographique

Un rejeu conserve le contrôle strict comme point de comparaison. En cas d’échec du contrôle strict, il cherche une correspondance unique dans le passage indiqué après neutralisation des accents et des variantes d’apostrophe. Lorsqu’elle existe, il extrait les mots du PDF et marque la citation comme rétablie. Le modèle ne génère aucune nouvelle sortie pendant cette étape. Un changement de chiffre, de mot ou une correspondance multiple reste bloquant.

```bash
python3 -B research/experience-lecture/lecteur-citations.py --rejouer research/experience-lecture/citations-ciblees.jsonl "$essai_citations/rejeu.jsonl"
```

### Résultats des quatre cas

| Question | Sortie du lecteur | Résultat après vérification |
|---|---|---|
| Amende (P001) | Abstention avec le renvoi à la loi uniforme | Citation rétablie avec la graphie du PDF |
| États financiers (P010) | Abstention, avec les quatre composantes dans la citation | Citation validée, décision d’abstention injustifiée |
| Seuil et autorité de déclaration (P020) | Début de réponse avec le bon seuil | Sortie tronquée par le plafond de 240 tokens |
| Déficit (P046) | Abstention sans montant | Citation introuvable dans le passage indiqué |

Le modèle 7B n’a proposé aucun montant dans les deux cas où les anciens essais avaient répondu par des chiffres non étayés. Il a correctement localisé une preuve sur l’amende après rétablissement typographique. Aucune réponse complète n’a été produite pour les deux questions solubles. Le choix des cas, le changement de modèle, les différences de prompt et le plafond de génération limitent la comparaison à ces quatre observations. [Résultats du rejeu](citations-rejeu.jsonl) · [Vérification des quatre cas](revue-citations.csv)
