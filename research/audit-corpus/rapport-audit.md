# Audit exhaustif du corpus Dira (Phase 1 — Piste A)

## 1. Vue d’ensemble

- **Originaux catalogués :** 1165 (1153 PDF, 12 hors-PDF)
- **PDF valides (SHA-256 conforme) :** 1153
  - Dont **avec texte natif exploitable (Poppler)** : **531** (46.1 % des PDF valides, 45.6 % du corpus)
  - Dont **sans texte (scannés / images)** : **622** (53.9 % des PDF valides)
- **PDF à empreinte divergente (corrompus) :** **0**
- **PDF textuels déjà utilisés dans les 66 questions existantes :** 34
- **Réservoir de PDF textuels neufs pour le jeu `test-v1` :** **497**
- **Relations juridiques :** 467 (19 vérifiées, 448 non vérifiées)

## 2. Intégrité SHA-256 des originaux

- **100 % des 1 165 originaux catalogués** (dont les 1 153 PDF) correspondent octet pour octet à leur `empreinte_sha256` du catalogue (0 fichier corrompu après restauration vérifiée depuis la sauvegarde locale).

## 3. Couverture texte natif vs scans par domaine

| Domaine | Total | PDF valides | Avec texte | Sans texte (scans) | Taux texte (%) | Corrompus SHA-256 |
|---|---:|---:|---:|---:|---:|---:|
| 01 | 57 | 57 | 33 | 24 | 57.9 % | 0 |
| 02 | 141 | 140 | 67 | 73 | 47.9 % | 0 |
| 03 | 118 | 118 | 46 | 72 | 39.0 % | 0 |
| 04 | 56 | 55 | 19 | 36 | 34.5 % | 0 |
| 05 | 28 | 28 | 8 | 20 | 28.6 % | 0 |
| 06 | 171 | 171 | 86 | 85 | 50.3 % | 0 |
| 07 | 150 | 147 | 20 | 127 | 13.6 % | 0 |
| 08 | 31 | 31 | 18 | 13 | 58.1 % | 0 |
| 09 | 323 | 318 | 188 | 130 | 59.1 % | 0 |
| 10 | 61 | 61 | 34 | 27 | 55.7 % | 0 |
| 11 | 29 | 27 | 12 | 15 | 44.4 % | 0 |

## 4. Couverture texte natif vs scans par institution source (top 15 en volume)

| Institution source | Total | PDF valides | Avec texte | Sans texte (scans) | Taux texte (%) | Corrompus |
|---|---:|---:|---:|---:|---:|---:|
| Commission bancaire de l’UMOA | 203 | 203 | 111 | 92 | 54.7 % | 0 |
| CIMA | 138 | 134 | 18 | 116 | 13.4 % | 0 |
| AMF-UMOA | 120 | 120 | 39 | 81 | 32.5 % | 0 |
| Assemblée nationale du Burkina Faso | 100 | 100 | 50 | 50 | 50.0 % | 0 |
| Présidence du Faso | 93 | 93 | 3 | 90 | 3.2 % | 0 |
| Direction générale du Budget du Burkina Faso | 87 | 87 | 80 | 7 | 92.0 % | 0 |
| Secrétariat général du Gouvernement et du Conseil des ministres du Burkina Faso | 77 | 77 | 4 | 73 | 5.2 % | 0 |
| Ministère de l'Économie et des Finances du Burkina Faso | 71 | 71 | 36 | 35 | 50.7 % | 0 |
| Direction générale des impôts du Burkina Faso | 59 | 58 | 41 | 17 | 70.7 % | 0 |
| OHADA | 41 | 39 | 25 | 14 | 64.1 % | 0 |
| BCEAO | 36 | 36 | 32 | 4 | 88.9 % | 0 |
| UEMOA | 34 | 34 | 30 | 4 | 88.2 % | 0 |
| Direction générale du Trésor et de la Comptabilité publique du Burkina Faso | 22 | 17 | 17 | 0 | 100.0 % | 0 |
| Direction générale du contrôle des marchés publics et des engagements financiers | 21 | 21 | 13 | 8 | 61.9 % | 0 |
| Assemblée législative de transition du Burkina Faso | 13 | 13 | 4 | 9 | 30.8 % | 0 |
