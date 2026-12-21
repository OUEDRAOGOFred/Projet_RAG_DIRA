# Benchmark Dira v2 — Infrastructure Piste A (Soumission Conférence)

Ce dossier regroupe les outils reproductibles construits en Phase 1 pour transformer le projet Dira en un article **Ressource & Benchmark + Étude empirique contrôlée** (LREC / JURIX / ICAIL / NLLP).

## Contenu du dossier

| Fichier | Rôle |
|---|---|
| [GUIDE_ANNOTATION.md](GUIDE_ANNOTATION.md) | Protocole de double annotation indépendante + arbitrage (3 co-auteurs) et règles anti-biais. |
| [echantillonner.py](echantillonner.py) | Sélection stratifiée de candidats strictement disjoints du pilote (par SHA-256, `groupe_versions`, référence et empreinte texte). |
| [candidats-natifs.csv](candidats-natifs.csv) | 85 PDF natifs neufs couvrant les **11 domaines** (dont 9 très riches en tableaux), après restauration des 89 PDF. |
| [candidats-ocr.csv](candidats-ocr.csv) | 18 PDF scannés (115 pages) couvrant les **11 domaines** pour le slice OCR. |
| [ocr_slice.py](ocr_slice.py) | Pipeline OCR français (`tesseract -l fra --psm 6`, un passage `txt`+`tsv`, mode `--reprendre`) + manifeste `ocr-manifest.json`. |
| [creer_template_questions.py](creer_template_questions.py) | Génère [questions-brouillon.csv](questions-brouillon.csv) (100 slots `test-v1` + 25 slots `test-ocr-v1`). |
| [preparer_grilles.py](preparer_grilles.py) | Vérifie automatiquement les contraintes anti-biais (détection regex actes/articles) et génère les grilles aveugles mélangées `lecteur-a.csv` / `lecteur-b.csv`. |
| [calculer_accord.py](calculer_accord.py) | Calcule le $\kappa$ de Cohen sur la décidabilité, l’accord documentaire, le Jaccard page et le Token-F1 des extraits avant arbitrage, et exporte la feuille d’arbitrage. |
| [evaluer_retrieval.py](evaluer_retrieval.py) | Évaluation lexicale contrôlée (H1 à longueur appariée, `k ∈ {1,3,5,10}`, MRR@5, IC 95 % bootstrap, test exact de McNemar). |
| [dense_eval_gpu.py](dense_eval_gpu.py) | Script prêt pour Colab Pro / GPU pour évaluer `BAAI/bge-m3` / `multilingual-e5-large` (R6 Dense & R7 Hybride). |
| [evaluer_lecteur.py](evaluer_lecteur.py) | Harnais unifié multi-LLM (Ollama, OpenAI ou Anthropic natif), comparant `top5` vs `oracle` et `copie` vs `ids` à budget identique (`max_tokens=512`). |
| [Dira_Colab_Pro_H2_and_Readers.ipynb](Dira_Colab_Pro_H2_and_Readers.ipynb) | Notebook clé en main pour exécuter R6/R7 (H2) et les lecteurs open-weights (`0 $` API) sur Google Colab Pro. |
| [test_outils.py](test_outils.py) | Tests unitaires automatisés (`calculer_accord`, McNemar, bootstrap). |
| [compiler_et_verifier.py](compiler_et_verifier.py) | Compile les propositions de questions, calcule les offsets exacts `debut`/`fin`, vérifie la disjonction et l’anti-biais, et génère les grilles aveugles. |
| [verifier_lots.py](verifier_lots.py) | Vérifie l’intégrité SHA-256, l’absence de fuite et les **243 ancrages exacts** des lots `test-v1` (100 Q.) et `test-ocr-v1` (25 Q.). |

## Lots de test prêts pour la Phase 3 (double annotation aveugle)

| Lot | Questions | PDF distincts (disjoints du dev) | Domaines | Ancrages vérifiés | Réf. / Art. explicites (`langage_courant`) | Grilles aveugles |
|---|---:|---:|---:|---:|---:|---|
| `test-v1` (natif) | **100** (5 × 20) | **50** | **11/11** | **203** | **0/20** / **0/20** (total : 11/100 réf., 18/100 art.) | [lecteur-a.csv](test-v1/relecture/lecteur-a.csv) · [lecteur-b.csv](test-v1/relecture/lecteur-b.csv) |
| `test-ocr-v1` (OCR) | **25** (5 × 5) | **16** | **11/11** | **40** | **0/5** / **0/5** (total : 2/25 réf., 2/25 art.) | [lecteur-a.csv](test-ocr-v1/relecture/lecteur-a.csv) · [lecteur-b.csv](test-ocr-v1/relecture/lecteur-b.csv) |

- Fiches de relecture **réservées au coordinateur** (ne pas remettre aux annotateurs A et B) : [test-v1/coordinateur-relecture.md](test-v1/coordinateur-relecture.md) et [test-ocr-v1/coordinateur-relecture.md](test-ocr-v1/coordinateur-relecture.md).
- Vérification reproductible complète : `python3 -B research/benchmark-v2/verifier_lots.py`.

## Résultat clé déjà établi sur le `dev` (corpus complet 1 153 PDF intacts — contrôle H1)

L’exécution de `evaluer_retrieval.py` ([resultats-h1-dev.json](resultats-h1-dev.json), [table_h1_dev.tex](table_h1_dev.tex)) sur les 40 questions solubles du pilote `pilote-fr-v1` (index complet des **531 PDF textuels intacts**) lève la confusion de longueur qui masquait l’effet des frontières dans le manuscrit v1 :

| Système | Caractères moy. (Top-5) | Complete@1 | Complete@3 | Complete@5 (IC 95 %) | Complete@10 | MRR Complete@5 | Tableaux (@5) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `R2_fixe_apparie` (38 mots) | 1 686,5 | 2/40 | 6/40 | **8/40 (20,0 %)** [7,5–32,5] | 11/40 | 0,1083 | 0/10 |
| `R3_structure` (mise en page) | 1 675,5 | 9/40 | 17/40 | **18/40 (45,0 %)** [30,0–60,0] | 21/40 | 0,3187 | **6/10** |
| `R1_fixe_100w` (100 mots) | 4 273,5 | 10/40 | 16/40 | 19/40 (47,5 %) [32,5–62,5] | 24/40 | 0,3342 | 3/10 |
| `R4_iou_rrf` (Fusion R1+R3) | 2 997,9 | 9/40 | 17/40 | **24/40 (60,0 %)** [45,0–75,0] | 27/40 | 0,3483 | 6/10 |
| `R5_iou_rrf_ref_art` (+ Ref/Art) | 3 020,0 | 11/40 | 19/40 | **25/40 (62,5 %)** [47,5–77,5] | **31/40** | **0,3950** | 6/10 |

- **Test exact de McNemar (`R2_fixe_apparie` vs `R3_structure`) :** 14 victoires structuré contre 4 victoires fixe apparié (**$p = 0{,}0309$**, statistiquement significatif à $\alpha = 0{,}05$ dès $n=40$, à budget de caractères quasi identique : **1 675,5 vs 1 686,5 caractères**, soit un écart de 0,6 %).
- **Efficacité contextuelle :** `R5_iou_rrf_ref_art` atteint **62,5 %** (et **39/40** documents attendus dans le top-5, **31/40** à `@10`) tout en consommant **29 % de texte en moins** que `R1_fixe_100w` (3 020 vs 4 274 caractères).
