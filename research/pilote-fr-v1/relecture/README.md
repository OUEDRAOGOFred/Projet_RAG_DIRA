# Relecture indépendante du pilote Dira

Le coordinateur remet à chaque lecteur **sa propre grille**, les consignes ci-dessous et l’accès aux originaux et au [catalogue documentaire](../../../metadata/documents.csv). Distribuer uniquement ces pièces. Le dossier parent contient les réponses provisoires. Chaque lecteur conserve sa copie en privé jusqu’à la remise.

## Consignes aux lecteurs

Répondez aux 50 questions dans leur ordre, en respectant la date, l’édition et le périmètre indiqués. Vous pouvez rechercher dans le catalogue et les textes extraits. Vérifiez les passages retenus dans le document original. Pour les questions sur une fiche du catalogue, relevez aussi le champ pertinent.

- Dans **decision**, saisir `repondre` ou `insuffisant`. Laisser vide une question encore à examiner.
- Dans **reponse**, inscrire votre réponse minimale, avec les réserves, dates et unités nécessaires.
- Dans **preuves**, donner pour chaque passage le chemin ou l’identifiant catalogue, la page physique du PDF (première page = 1), l’article ou la cellule, et les mots utiles pour le retrouver. Pour un tableau, indiquer aussi les en-têtes et la note nécessaire. Distinguer les passages nécessaires ensemble des passages équivalents.
- Si la pièce ne permet pas de trancher, expliquer dans **element_manquant** quelle pièce ou donnée manque. Dans **preuves**, préciser le périmètre effectivement vérifié. Une recherche infructueuse à elle seule ne prouve pas l’absence de réponse.
- Dans **note**, signaler une question ambiguë, une autre édition ou une extraction difficile à lire. Conserver les identifiants et enregistrer en CSV UTF-8.

## Rapprochement par le coordinateur

Après remise des deux grilles, garder les originaux des annotations. Depuis ce dossier, exécuter la commande suivante avec les deux fichiers remplis.

```bash
python3 rapprocher.py lecteur-a.csv lecteur-b.csv > comparaison.csv
```

Le rapport aligne les réponses par identifiant. Examiner d’abord les divergences de décision, puis les preuves et les réponses, même lorsque les deux lecteurs s’accordent sur la possibilité de répondre. Un troisième lecteur consigne sa décision et son motif dans les deux dernières colonnes pour chaque désaccord. Accepter les preuves équivalentes qui justifient la réponse entière. Comparer ensuite la référence arbitrée au corrigé provisoire. Rapporter l’accord initial sur les décisions et, séparément, le recouvrement des passages. Une concordance de décision seule ne valide pas la preuve.
