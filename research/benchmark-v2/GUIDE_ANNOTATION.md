# Guide de double annotation — Benchmark Dira v2 (`test-v1` + `test-ocr-v1`)

Ce guide formalise le protocole de double annotation indépendante et d’arbitrage entre les 3 co-auteurs pour garantir la reproductibilité scientifique (accord inter-annotateurs $\kappa$ de Cohen + recouvrement de preuves avant arbitrage).

## 1. Répartition des rôles (zéro fuite)

- **Auteur 1 (Coordinateur / Rédacteur & Arbitre) :** sélectionne les documents disjoints à partir de `candidats-natifs.csv` et `candidats-ocr.csv`, rédige les questions équilibrées (5 familles × 20 + 20–30 OCR) et génère deux grilles vierges identiques : `lecteur-a.csv` et `lecteur-b.csv`. **Ne transmet jamais ses notes ni le corrigé aux Auteurs 2 et 3.**
- **Auteurs 2 et 3 (Annotateurs indépendants A et B) :** annotent chacun leur grille **sans consulter l’autre annotateur** ni aucune sortie de modèle RAG/LLM.
- **Arbitrage final (Auteur 1) :** après calcul automatique des scores d’accord avant arbitrage (`calculer_accord.py`), tranche chaque cas marqué `besoin_arbitrage = oui` et documente le `motif_arbitrage`. Les preuves équivalentes légitimes sont conservées dans `preuves_alternatives`.

## 2. Règles strictes de rédaction des questions (anti-biais)

| Famille | Cible | Contrainte obligatoire |
|---|---:|---|
| `reference_definition` | 20 | **Au plus 10/20** citent un numéro d’article précis ; les 10 autres citent l’acte sans numéro d’article ou un terme/sigle précis. |
| `langage_courant` | 20 | **0/20** ne mentionne de numéro d’acte ni de numéro d’article (formulation métier réaliste d’un praticien). |
| `regle_exception_renvoi` | 20 | Exige au moins **deux éléments indissociables** (règle + exception, délai + point de départ, seuil + condition, ou renvoi entre deux articles/pages). |
| `tableau_financier` | 20 | Exige la valeur **plus** son contexte minimal vérifiable (ligne, colonne/année, unité, signe, ou note astérisque). |
| `information_insuffisante` | 20 | Répartition équilibrée : ~8 renvois à un texte tiers absent du périmètre demandé, ~6 faits client manquants, ~6 agrégats incompatibles ou statut juridique `non_verifie`. |
| `slice_ocr` | 20–30 | Questions issues exclusivement des PDF scannés de `candidats-ocr.csv` (mélange équilibré des 5 familles). |

## 3. Remplissage des colonnes (`lecteur-a.csv` / `lecteur-b.csv`)

| Colonne | Format attendu |
|---|---|
| `decision` | Strictement `repondre` ou `insuffisant`. |
| `reponse` | Réponse minimale exacte en français (avec unités, dates, conditions et exceptions). Pour `insuffisant`, résumer ce que la pièce dit sans inventer la valeur manquante. |
| `preuves` | Liste séparée par `;` au format `NOM_FICHIER.pdf p.<PAGE_PHYSIQUE>` (ex. `AMF_UMOA_INSTRUCTION_20_99.pdf p.2 ; AMF_UMOA_INSTRUCTION_20_99.pdf p.3`). **Toujours indiquer la page physique du PDF (1-indexée).** |
| `extrait` | Passage(s) minimal(aux) suffisant(s) copié(s) depuis l’extraction PDF (ou transcrit(s) depuis l’image de la page pour le slice OCR), séparés par ` | `. |
| `element_manquant` | Obligatoire si `decision = insuffisant` : nommer précisément l’information ou le texte tiers manquant pour trancher. Laisser vide si `repondre`. |
| `note` | Facultatif : ambiguïté, autre passage équivalent possible, défaut OCR constaté. |

## 4. Contrôle et calcul d’accord

Une fois `lecteur-a.csv` et `lecteur-b.csv` remplis (avant toute discussion entre A et B) :

```bash
python3 -B research/benchmark-v2/calculer_accord.py \
  research/benchmark-v2/lecteur-a.csv \
  research/benchmark-v2/lecteur-b.csv \
  --sortie-json research/benchmark-v2/accord-avant-arbitrage.json \
  --arbitrage-csv research/benchmark-v2/feuille-arbitrage.csv
```

Les chiffres publiés dans l’article (Cohen’s $\kappa$ sur `decision`, accord document exact, Jaccard document/page et Token-F1 des extraits) sont **toujours ceux calculés avant arbitrage**.
