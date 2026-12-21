# Kit Opérationnel Phase 3 — Validation Humaine, Double Annotation & Gel

Ce kit permet aux 3 co-auteurs (**Sayouba**, **Eben-Ezer**, **Freddy**) de valider 100 % des **125 questions** (`100` natives `test-v1` + `25` scannées `test-ocr-v1`) et de calculer des scores d'accord inter-annotateurs (Cohen's $\kappa$, Jaccard document/page, Token-F1) **avant arbitrage**, puis de sceller cryptographiquement le benchmark (`gel.sha256`) avant l'exécution des systèmes sur le jeu `test`.

---

## Option recommandée (Option 2 : IAA stratifié 50 Q. + vérification complète 75 Q.)

Tous les fichiers sont prêts dans `research/benchmark-v2/relecture-iaa-50/` :

### 1. Double annotation indépendante à l'aveugle (50 questions = 40 `test-v1` + 10 `test-ocr-v1`, 11/11 domaines)
- **Co-auteur A** remplit `relecture-iaa-50/lecteur-a.csv` **sans consulter B ni aucun modèle**.
- **Co-auteur B** remplit `relecture-iaa-50/lecteur-b.csv` **sans consulter A ni aucun modèle**.
- Colonnes à remplir (règles complètes dans `GUIDE_ANNOTATION.md`) :
  - `decision` : `repondre` ou `insuffisant`
  - `reponse` : réponse minimale exacte en français (unités, dates, conditions, exceptions)
  - `preuves` : `NOM_FICHIER.pdf p.<PAGE_PHYSIQUE>` (séparés par `;` si plusieurs)
  - `extrait` : passage(s) minimal(aux) copié(s) du PDF (séparés par ` | `)
  - `element_manquant` : obligatoire si `decision = insuffisant`
- *Temps estimé : ~1 h 30 à 2 h par annotateur.*

### 2. Vérification humaine des 75 questions restantes (25 par co-auteur)
Chaque co-auteur ouvre sa feuille (les propositions de document, page et extrait y figurent pour accélérer la vérification directe contre le PDF source) :
- **Co-auteur 1** : `relecture-iaa-50/verif-simple-coauteur-1.csv` (25 Q.)
- **Co-auteur 2** : `relecture-iaa-50/verif-simple-coauteur-2.csv` (25 Q.)
- **Co-auteur 3** : `relecture-iaa-50/verif-simple-coauteur-3.csv` (25 Q.)
- Pour chaque ligne, vérifier sur le PDF original et remplir **`verdict_humain`** :
  - `ok` : question claire, décision juste, réponse exacte et prouvée par le passage cité.
  - `corriger` : renseigner uniquement les colonnes `*_corrigee` concernées + `commentaire_verificateur`.
  - `rejeter` : question ambiguë ou erronée à retirer avant gel (préciser le motif dans `commentaire_verificateur`).
- *Temps estimé : ~35 à 45 min par co-auteur.*

> **Option 3 (alternative exhaustive 125/125 en double annotation) :** si vous préférez faire la double annotation aveugle sur les 125 questions entières, utilisez directement `test-v1/relecture/lecteur-a.csv` & `lecteur-b.csv` (100 Q.) et `test-ocr-v1/relecture/lecteur-a.csv` & `lecteur-b.csv` (25 Q.).

---

## 3. Commandes automatiques dès retour des fichiers CSV

### Étape A — Calculer l'accord avant arbitrage (chiffres publiés dans l'article)
```bash
python3 -B research/benchmark-v2/calculer_accord.py \
  research/benchmark-v2/relecture-iaa-50/lecteur-a.csv \
  research/benchmark-v2/relecture-iaa-50/lecteur-b.csv \
  --sortie-json research/benchmark-v2/relecture-iaa-50/accord-avant-arbitrage.json \
  --arbitrage-csv research/benchmark-v2/relecture-iaa-50/feuille-arbitrage.csv
```

### Étape B — Arbitrage par le 3e co-auteur
Ouvrir `relecture-iaa-50/feuille-arbitrage.csv`, filtrer `besoin_arbitrage = oui`, trancher `decision_finale`, `preuves_finales` et `motif_arbitrage`.

### Étape C — Gel cryptographique définitif (`corrige.jsonl` + `gel.sha256`)
```bash
python3 -B research/benchmark-v2/geler_benchmark.py \
  --arbitrage research/benchmark-v2/relecture-iaa-50/feuille-arbitrage.csv \
  --verifs research/benchmark-v2/relecture-iaa-50/verif-simple-coauteur-1.csv \
           research/benchmark-v2/relecture-iaa-50/verif-simple-coauteur-2.csv \
           research/benchmark-v2/relecture-iaa-50/verif-simple-coauteur-3.csv
```

Dès que `GEL_OK` s'affiche, les jeux `test-v1` et `test-ocr-v1` sont officiellement gelés et prêts pour l'évaluation finale (Phases 4 et 5 : Retrieval R1–R8 + OCR + Lecteurs multi-LLM).
