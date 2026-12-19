# Pilote Dira · 50 questions de recherche documentaire en français

**Version du 16 décembre 2026, jeu de développement.** Le pilote sert à comparer des méthodes de recherche sur le corpus financier et juridique de Dira. Le corrigé a fait l’objet d’une [relecture interne des 50 cas](relecture/revue-interne.csv) par le même assistant ayant préparé les questions. Il peut servir de référence de développement. Une validation indépendante reste à réaliser pour un usage confirmatoire. Le champ facultatif `preuves_alternatives` contient des ensembles de preuves équivalents : couvrir un seul ensemble complet suffit.

| Fichier | Utilisation |
|---|---|
| [Questions seules](questions.csv) | À remettre au moteur ou aux deux relecteurs. Les identifiants et l’ordre mélangent les familles. |
| [Corrigé structuré](corrige.jsonl) | Une ligne par question, avec les éléments attendus, les extraits exacts, les pages physiques des PDF et les groupes documentaires. |
| [Registre des sources](sources.json) | Chemin de l’original, empreinte SHA-256, intitulé, URL et institution source du catalogue. |
| [Contrôle local](verifier.py) | Relit les fichiers, contrôle les empreintes, réextrait le texte et compare chaque ancrage avec la page indiquée. |

## Composition et portée

Dix questions par famille couvrent les références et définitions, les formulations courantes, les règles avec exceptions ou renvois, les tableaux financiers et l’information insuffisante. Pour 40 questions, l’annotation désigne un ensemble de passages qui suffit à répondre. Pour les 10 autres, elle identifie la limite exacte des pièces ou des faits fournis et ce qui manquerait pour trancher. Plusieurs questions d’abstention ont un périmètre expressément restreint à un article ou à un tableau. Une réponse pourrait exister dans une autre pièce.

Les sources retenues sont 18 PDF de sept domaines du catalogue. La sélection raisonnée comprend des originaux burkinabè et régionaux, du texte natif, des couches OCR bruitées et des tableaux. Elle privilégie des fichiers dont l’empreinte correspond au catalogue. Les documents illisibles et les quatre autres domaines restent à échantillonner pour mesurer la couverture globale. Les deux questions sur la définition d’OEEC forment une paire de reformulation. Les éditions budgétaires qui se recoupent partagent un groupe documentaire. Les exemples déjà publiés dans l’article restent réservés au développement.

## Relecture et notation

1. Ouvrir seulement le CSV des questions et le corpus. Pour chaque identifiant, chaque relecteur note sa décision, la réponse minimale, les pièces et pages, le passage ou les cellules nécessaires et les éventuelles preuves équivalentes. Une troisième lecture tranche les désaccords persistants. Conserver les deux jugements initiaux.
2. Pour une question soluble, vérifier si les cinq premiers passages, ensemble, couvrent tous les éléments nécessaires d’un jeu de preuves accepté. Pour un tableau, vérifier l’édition, la ligne, la colonne, la valeur, l’unité et toute note utile. Une mise à l’échelle exacte est recevable. Le calcul et ses opérandes doivent pouvoir être vérifiés quand la question demande une différence.
3. Évaluer ensuite la réponse. Elle est complète si tous les éléments demandés sont exacts et justifiés par ses citations. Une copie des artefacts OCR ou des espaces d’alignement n’est pas exigée. Pour les questions à information insuffisante, accepter une réponse partielle qui explique précisément la limite. Compter séparément les conclusions injustifiées et les abstentions sur questions solubles.
4. Comparer les systèmes sur les mêmes questions. Distinguer la recherche initiale de la réponse après extension du contexte. Pour l’évaluation finale, prévoir de nouvelles questions et réserver à un même ensemble les reformulations, les versions et les questions qui utilisent les mêmes familles d’actes.

## Reproduire les ancrages

Depuis la racine du projet, avec Python 3.9 ou ultérieur et Poppler installé, lancer la commande suivante.

```bash
python3 -B research/pilote-fr-v1/verifier.py
```

Les ancrages ont été créés avec Poppler 26.01.0, via `pdftotext -enc UTF-8 -layout`. La première page physique du PDF porte le numéro 1. Les positions `debut` inclus et `fin` exclu comptent les caractères Unicode du texte brut de cette page. Les nouvelles lignes et les espaces d’alignement comptent. Une autre extraction peut déplacer ces positions. L’empreinte du PDF, le repère lisible, la page et l’extrait permettent de retrouver la preuve. Les tableaux utilisent des extraits distincts pour les cellules et les en-têtes. Les passages sous `contexte_limite` expliquent une abstention et sont exclus du score de récupération des preuves positives. Les constats de vigueur dépendent des pièces expressément désignées dans la question.

## Corrigé pour lecture humaine

Les liens ci-dessous ouvrent les PDF locaux. Le repère précise l’endroit utile si le lecteur PDF ignore le numéro de page du lien. Les critères suivent le sens du texte français. Les citations littérales exploitables par programme sont dans le JSONL.

### Référence ou définition

**DIRA-P002 — Dans l’instruction BCEAO 003-07-2019, que désigne un OEEC ?**

Un organisme externe d’évaluation du crédit, aussi appelé agence de notation. Son activité principale et régulière consiste à émettre des notations ou évaluations de crédit.

Article premier, l). [Reconnaissance prudentielle des OEEC · instruction 003-07-2019, p. 3](../../06_Banque_Institutions_Financieres/BCEAO/BCEAO_INSTRUCTION_N_003_07_2019_RELATIVE_A_LA_RECONNAISSANCE_DES_ORGANISMES_EXTERNES_D_EVALUATION_DU_CREDIT_A_D.pdf#page=3)

**DIRA-P003 — Dans l’instruction BCEAO 006-06-2016 sur les bureaux d’information sur le crédit, la réserve légale s’ajoute-t-elle à la réserve spéciale ?**

La réserve spéciale inclut toute réserve légale.

Article premier. [Réserve spéciale des bureaux d’information sur le crédit · instruction 006-06-2016, p. 1](../../02_Fiscalite/COMMISSION_BANCAIRE_DE_L_UMOA/COMMISSION_BANCAIRE_DE_L_UMOA_20_01_2022_INSTRUCTION_N_006_06_2016_FIXANT_LE_MONTANT_DU_PRELEVEMENT_ANNUEL_SUR_LES_BENEFICES_NETS_DES_B.pdf#page=1)

**DIRA-P005 — Quelles sont les trois catégories de lois de finances énumérées à l’article 5 de la directive 06/2009/CM/UEMOA ?**

La loi de finances de l’année, les lois de finances rectificatives et la loi de règlement.

Article 5. [Lois de finances · directive 06/2009/CM/UEMOA, p. 3](../../09_Finances_Publiques/UEMOA/UEMOA_2009_DIRECTIVE_06_2009_CM_UEMOA_DIRECTIVE_PORTANT_LOIS_DE_FINANCES_AU_SEIN_DE_L_UEMOA.pdf#page=3)

**DIRA-P008 — Quels sont les deux niveaux obligatoires de codification des recettes dans la directive 08/2009/CM/UEMOA et combien de caractères les identifient ?**

L’article correspond aux deux premiers caractères. Le paragraphe, subdivision de l’article, est identifié par les trois premiers.

Article 3. [Nomenclature budgétaire · directive 08/2009/CM/UEMOA, p. 2](../../09_Finances_Publiques/UEMOA/UEMOA_2009_DIRECTIVE_08_2009_CM_UEMOA_DIRECTIVE_PORTANT_NOMENCLATURE_BUDGETAIRE_DE_L_ETAT_AU_SEIN_DE_L_UEMOA.pdf#page=2)

**DIRA-P010 — Quelles sont les quatre composantes des états financiers des SFD selon l’instruction 001-02-2018 ?**

Le bilan, le hors-bilan, le compte de résultat et les annexes.

Article 2. [États financiers des SFD · instruction 001-02-2018, p. 1](../../01_Comptabilite_Audit/COMMISSION_BANCAIRE_DE_L_UMOA/COMMISSION_BANCAIRE_DE_L_UMOA_20_01_2022_INSTRUCTION_N_001_02_2018_RELATIVE_A_L_ETABLISSEMENT_DES_ETATS_FINANCIERS_ET_AUX_MODALITES_DE_.pdf#page=1)

**DIRA-P020 — Quel seuil de déclaration fixe l’instruction BCEAO 002-03-2025 pour un transport physique intracommunautaire et auprès de qui déclare-t-on ?**

À partir de 10 millions de francs CFA en espèces et instruments négociables au porteur. Déclaration à la douane au point et au moment de l’entrée ou de la sortie, pour un déplacement entre États membres.

Article premier. [Transport physique intracommunautaire · instruction 002-03-2025, p. 1](../../10_Conformite_Financiere/COMMISSION_BANCAIRE_DE_L_UMOA/COMMISSION_BANCAIRE_DE_L_UMOA_13_08_2025_INSTRUCTION_N_002_03_2025_DU_18_MARS_2025_FIXANT_LE_SEUIL_POUR_LA_DECLARATION_DES_TRANSPORTS_P.pdf#page=1)

**DIRA-P027 — Qui signe la convention d’ouverture de compte-titres selon l’instruction 20/99 ?**

La société gestionnaire du compte et le titulaire du compte.

Article 2, rubrique 1. [Convention de compte-titres · instruction 20/99, p. 1](../../03_Gestion_Actifs_Marches_Financiers/AMF_UMOA/AMF_UMOA_INSTRUCTION_20_99_RELATIVE_A_LA_CONVENTION_D_OUVERTURE_DE_COMPTE_TITRE.pdf#page=1)

**DIRA-P036 — Comment la directive 07/2009/CM/UEMOA définit-elle l’accréditation d’un agent et quand s’effectue-t-elle ?**

L’agent notifie aux agents désignés son acte de nomination et son spécimen de signature. Il le fait lui-même dès son installation, sous sa responsabilité.

Article 7. [Comptabilité publique · directive 07/2009/CM/UEMOA, p. 3](../../09_Finances_Publiques/UEMOA/UEMOA_2009_DIRECTIVE_07_2009_CM_UEMOA_DIRECTIVE_PORTANT_REGLEMENT_GENERAL_SUR_LA_COMPTABILITE_PUBLIQUE_AU_SEIN_DE_L_UEMOA.pdf#page=3)

**DIRA-P040 — Dans le règlement d’application CIMA sur le relèvement du capital et du fonds d’établissement de 2016, de quels bilans proviennent les réserves visées à l’article 3 ?**

Exclusivement des bilans des entreprises clos au 31 décembre 2015.

Article 3, dernier alinéa. [Règlement d’application du règlement 007/CIMA/PCMA/CE/2016 sur le capital des assureurs, p. 2](../../07_Assurance_Actuariat/CIMA/CIMA_REGLEMENT_REGLEMENT_D_APPLICATION_N_01_PORTANT_INFORMATION_DANS_LE_CADRE_DE_LA_MISE_EN_UVRE_DU_REGLEMENT_N_007_DU_0.pdf#page=2)

**DIRA-P050 — Selon l’instruction 19/99, qui doit signer le contrat de mandat de gestion de titres cotés ?**

Le mandant et le mandataire doivent tous deux signer.

Article 3. [Mandat de gestion de titres cotés · instruction 19/99, p. 2](../../03_Gestion_Actifs_Marches_Financiers/AMF_UMOA/AMF_UMOA_INSTRUCTION_19_99_RELATIVE_AU_CONTRAT_DE_MANDAT_DE_GESTION_DE_TITRES_COTES.pdf#page=2)

### Question en langage courant

**DIRA-P006 — Ma société de gestion veut changer le fonctionnement de mon compte-titres. Selon le texte du Conseil régional sur l’ouverture du compte, comment doit-elle m’avertir ?**

Notification préalable par lettre recommandée avec accusé de réception.

Article 3. [Convention de compte-titres · instruction 20/99, p. 2](../../03_Gestion_Actifs_Marches_Financiers/AMF_UMOA/AMF_UMOA_INSTRUCTION_20_99_RELATIVE_A_LA_CONVENTION_D_OUVERTURE_DE_COMPTE_TITRE.pdf#page=2)

**DIRA-P014 — Je voudrais organiser une tombola en mon nom personnel. D’après la fiche du Trésor burkinabè, puis-je moi-même demander l’autorisation ?**

Seules les personnes morales peuvent solliciter l’autorisation. Une personne physique agissant en son nom propre ne le peut pas.

Ouverture de la fiche technique. [Fiche technique des demandes d’autorisation d’organiser des loteries ou tombolas, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_TRESOR_ET_DE_LA_COMPTABILITE_PUBLIQUE_DU_BURKINA/DIRECTION_GENERALE_DU_TRESOR_ET_DE__APERCU_DE_ORGANISER_UNE_LOTERIE_OU_UNE_TOMBOLA_FICHE_TECHNIQUE_PDF.pdf#page=1)

**DIRA-P017 — Notre association prépare une tombola. Selon la fiche du Trésor, à qui adresse-t-on la demande, quel timbre faut-il et qui authentifie le règlement du jeu ?**

La demande est adressée au ministre de l’Économie et des Finances et timbrée à 5 000 F CFA. Le règlement est authentifié par un notaire.

I, pièces 1 et 2. [Fiche technique des demandes d’autorisation d’organiser des loteries ou tombolas, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_TRESOR_ET_DE_LA_COMPTABILITE_PUBLIQUE_DU_BURKINA/DIRECTION_GENERALE_DU_TRESOR_ET_DE__APERCU_DE_ORGANISER_UNE_LOTERIE_OU_UNE_TOMBOLA_FICHE_TECHNIQUE_PDF.pdf#page=1)

**DIRA-P022 — Selon le texte BCEAO sur les états financiers des SFD, comment une union de coopératives d’épargne et de crédit doit-elle présenter ses comptes ?**

Sur une base combinée conformément au référentiel comptable spécifique des SFD.

Article 2, comptes des unions. [États financiers des SFD · instruction 001-02-2018, p. 2](../../01_Comptabilite_Audit/COMMISSION_BANCAIRE_DE_L_UMOA/COMMISSION_BANCAIRE_DE_L_UMOA_20_01_2022_INSTRUCTION_N_001_02_2018_RELATIVE_A_L_ETABLISSEMENT_DES_ETATS_FINANCIERS_ET_AUX_MODALITES_DE_.pdf#page=2)

**DIRA-P026 — Je suis mis en cause dans une enquête du Conseil régional du marché financier. D’après son instruction de 2016, combien de temps avant l’audition dois-je être convoqué et par qui puis-je me faire assister ?**

Au moins quinze jours calendaires avant l’audition. Par un conseil de mon choix parmi les avocats inscrits au barreau d’un pays membre de l’UMOA.

Article 3, convocation. [Procédure de sanction du Conseil régional · instruction 49/2016, p. 2](../../10_Conformite_Financiere/AMF_UMOA/AMF_UMOA_INSTRUCTION_49_2016_RELATIVE_A_LA_PROCEDURE_DE_PRISE_DE_SANCTION_PAR_LE_CONSEIL_REGIONAL_SUR_LE_MARCHE_FINANCIER_REGIONAL_DE_.pdf#page=2)

**DIRA-P030 — Dans le texte de la BCEAO sur la notation à des fins prudentielles, comment appelle-t-on une entreprise dont le métier habituel est d’émettre des notes de crédit ?**

Un organisme externe d’évaluation du crédit, abrégé OEEC, ou agence de notation.

Article premier, l). [Reconnaissance prudentielle des OEEC · instruction 003-07-2019, p. 3](../../06_Banque_Institutions_Financieres/BCEAO/BCEAO_INSTRUCTION_N_003_07_2019_RELATIVE_A_LA_RECONNAISSANCE_DES_ORGANISMES_EXTERNES_D_EVALUATION_DU_CREDIT_A_D.pdf#page=3)

**DIRA-P032 — Dans les règles de l’UEMOA sur les lois de finances, quel texte permet de savoir après coup comment le budget et les crédits ont été utilisés ?**

La loi de règlement constate les résultats financiers de chaque année civile et rend compte de l’exécution du budget et de l’utilisation des crédits.

Article 5, dernier alinéa. [Lois de finances · directive 06/2009/CM/UEMOA, p. 3](../../09_Finances_Publiques/UEMOA/UEMOA_2009_DIRECTIVE_06_2009_CM_UEMOA_DIRECTIVE_PORTANT_LOIS_DE_FINANCES_AU_SEIN_DE_L_UEMOA.pdf#page=3)

**DIRA-P044 — D’après l’instruction de la DGI sur la mise au rebut, puis-je continuer à amortir une machine après l’avoir mise au rebut ?**

La mise au rebut fait perdre le droit de pratiquer des amortissements sur cette immobilisation.

Paragraphe sur les amortissements. [Instruction administrative sur la preuve de mise au rebut, p. 1](../../02_Fiscalite/DIRECTION_GENERALE_DES_IMPOTS_DU_BURKINA_FASO/DIRECTION_GENERALE_DES_IMPOTS_DU_BU_INSTRUCTION_ADMINISTRATIVE_PORTANT_SUR_LA_PREUVE_DE_LA_MISE_AU_REBUT_D_UNE_IMMOBILISATION.pdf#page=1)

**DIRA-P047 — Dans le règlement général de comptabilité publique de l’UEMOA, quel nom porte la personne habilitée à ordonner, au nom de l’État, l’exécution d’une recette ou d’une dépense budgétaire ?**

C’est l’ordonnateur.

Article 8. [Comptabilité publique · directive 07/2009/CM/UEMOA, p. 3](../../09_Finances_Publiques/UEMOA/UEMOA_2009_DIRECTIVE_07_2009_CM_UEMOA_DIRECTIVE_PORTANT_REGLEMENT_GENERAL_SUR_LA_COMPTABILITE_PUBLIQUE_AU_SEIN_DE_L_UEMOA.pdf#page=3)

**DIRA-P049 — Je confie la gestion de mes titres cotés à une société de gestion de patrimoine. Selon le texte du Conseil régional sur le mandat, un accord oral suffit-il et qui doit signer ?**

Le mandat doit faire l’objet d’un contrat écrit. Le client mandant et le gestionnaire mandataire doivent le signer.

Articles 1 et 3. [Mandat de gestion de titres cotés · instruction 19/99, p. 1](../../03_Gestion_Actifs_Marches_Financiers/AMF_UMOA/AMF_UMOA_INSTRUCTION_19_99_RELATIVE_AU_CONTRAT_DE_MANDAT_DE_GESTION_DE_TITRES_COTES.pdf#page=1) · [Mandat de gestion de titres cotés · instruction 19/99, p. 2](../../03_Gestion_Actifs_Marches_Financiers/AMF_UMOA/AMF_UMOA_INSTRUCTION_19_99_RELATIVE_AU_CONTRAT_DE_MANDAT_DE_GESTION_DE_TITRES_COTES.pdf#page=2)

### Règle, exception ou renvoi

**DIRA-P007 — Dans l’instruction 20/99, quelle obligation relative aux tarifs la convention doit-elle prévoir et quel document supplémentaire transmet-on en gestion déléguée ?**

La convention prévoit la communication des tarifs. En gestion déléguée, elle prévoit la transmission d’un exemplaire du contrat de mandat de gestion de titres.

Article 2, rubrique 2 sur deux pages. [Convention de compte-titres · instruction 20/99, p. 1](../../03_Gestion_Actifs_Marches_Financiers/AMF_UMOA/AMF_UMOA_INSTRUCTION_20_99_RELATIVE_A_LA_CONVENTION_D_OUVERTURE_DE_COMPTE_TITRE.pdf#page=1) · [Convention de compte-titres · instruction 20/99, p. 2](../../03_Gestion_Actifs_Marches_Financiers/AMF_UMOA/AMF_UMOA_INSTRUCTION_20_99_RELATIVE_A_LA_CONVENTION_D_OUVERTURE_DE_COMPTE_TITRE.pdf#page=2)

**DIRA-P012 — Selon le règlement d’application CIMA relatif au capital des assureurs, une participation entre filiales d’un même groupe d’assurance peut-elle être réalisée avant l’accord du ministre ? Quel avis est requis ?**

L’autorisation du ministre chargé des assurances doit précéder l’opération. Elle intervient après avis conforme de la Commission.

Article 4. [Règlement d’application du règlement 007/CIMA/PCMA/CE/2016 sur le capital des assureurs, p. 2](../../07_Assurance_Actuariat/CIMA/CIMA_REGLEMENT_REGLEMENT_D_APPLICATION_N_01_PORTANT_INFORMATION_DANS_LE_CADRE_DE_LA_MISE_EN_UVRE_DU_REGLEMENT_N_007_DU_0.pdf#page=2)

**DIRA-P015 — Dans la directive UEMOA de comptabilité publique, un ordonnateur et son conjoint peuvent-ils tenir les comptes de l’organisme où cet ordonnateur exerce ? Les règles nationales peuvent-elles aller plus loin ?**

Les fonctions d’ordonnateur et de comptable sont incompatibles. Le conjoint ne peut être comptable dans cet organisme. Les réglementations nationales peuvent étendre ces incompatibilités.

Article 5. [Comptabilité publique · directive 07/2009/CM/UEMOA, p. 3](../../09_Finances_Publiques/UEMOA/UEMOA_2009_DIRECTIVE_07_2009_CM_UEMOA_DIRECTIVE_PORTANT_REGLEMENT_GENERAL_SUR_LA_COMPTABILITE_PUBLIQUE_AU_SEIN_DE_L_UEMOA.pdf#page=3)

**DIRA-P023 — Dans l’instruction 006-06-2016, quel prélèvement alimente la réserve spéciale et à partir de quand cesse-t-il d’être obligatoire ?**

Au moins 10 % des bénéfices nets annuels du bureau. L’obligation cesse quand la réserve atteint 25 % du capital social.

Article 2, deux alinéas. [Réserve spéciale des bureaux d’information sur le crédit · instruction 006-06-2016, p. 1](../../02_Fiscalite/COMMISSION_BANCAIRE_DE_L_UMOA/COMMISSION_BANCAIRE_DE_L_UMOA_20_01_2022_INSTRUCTION_N_006_06_2016_FIXANT_LE_MONTANT_DU_PRELEVEMENT_ANNUEL_SUR_LES_BENEFICES_NETS_DES_B.pdf#page=1)

**DIRA-P028 — Le délai de trois ans mentionné au point 4.1 de l’instruction 003-07-2019 peut-il être réduit et que mesure-t-il ?**

Avant la reconnaissance, la méthode d’évaluation adaptée à chaque segment, avec contrôles ex post rigoureux, doit être établie depuis au moins trois ans. Réduction possible à la demande expresse de l’intéressé, dans des cas exceptionnels dûment motivés.

Article 4.1. [Reconnaissance prudentielle des OEEC · instruction 003-07-2019, p. 4](../../06_Banque_Institutions_Financieres/BCEAO/BCEAO_INSTRUCTION_N_003_07_2019_RELATIVE_A_LA_RECONNAISSANCE_DES_ORGANISMES_EXTERNES_D_EVALUATION_DU_CREDIT_A_D.pdf#page=4)

**DIRA-P029 — Selon l’instruction burkinabè sur la mise au rebut, quelle preuve faut-il pour un actif acheté exactement 1 000 000 F CFA ? Et si son prix d’acquisition est inférieur ?**

À un million inclus, un procès-verbal d’huissier attestant la mise au rebut est exigé. En dessous, la preuve est libre, par exemple une facture de démontage.

Deux modes de preuve. [Instruction administrative sur la preuve de mise au rebut, p. 1](../../02_Fiscalite/DIRECTION_GENERALE_DES_IMPOTS_DU_BURKINA_FASO/DIRECTION_GENERALE_DES_IMPOTS_DU_BU_INSTRUCTION_ADMINISTRATIVE_PORTANT_SUR_LA_PREUVE_DE_LA_MISE_AU_REBUT_D_UNE_IMMOBILISATION.pdf#page=1)

**DIRA-P031 — D’après l’instruction de la DGI sur les dons, rester sous le plafond suffit-il pour déduire un don si le résultat net imposable est déficitaire ?**

Un résultat net imposable bénéficiaire est requis. En cas de déficit, aucune déduction et perte du droit à déduction.

Plafond et condition de résultat. [Instruction administrative sur la déductibilité des libéralités, dons et subventions, p. 2](../../02_Fiscalite/DIRECTION_GENERALE_DES_IMPOTS_DU_BURKINA_FASO/DIRECTION_GENERALE_DES_IMPOTS_DU_BU_INSTRUCTION_ADMINISTRATIVE_PORTANT_SUR_LA_DEDUCTIBILITE_DES_LIBERALITES_DONS_ET_SUBVENTIONS.pdf#page=2)

**DIRA-P038 — La nomenclature budgétaire commune de l’UEMOA laisse-t-elle un État ajouter ses propres classifications ? À quelle condition ?**

Le cadre commun est obligatoire. Des classifications additionnelles et un ordre de classement sont possibles pour des préoccupations spécifiques. L’État en informe la Commission.

Article 2. [Nomenclature budgétaire · directive 08/2009/CM/UEMOA, p. 2](../../09_Finances_Publiques/UEMOA/UEMOA_2009_DIRECTIVE_08_2009_CM_UEMOA_DIRECTIVE_PORTANT_NOMENCLATURE_BUDGETAIRE_DE_L_ETAT_AU_SEIN_DE_L_UEMOA.pdf#page=2)

**DIRA-P039 — Selon l’instruction BCEAO 003-07-2019, quels acteurs sont visés et l’instruction régit-elle aussi l’utilisation de leurs notations à d’autres fins ?**

Elle vise les OEEC et les établissements assujettis. Elle exclut l’utilisation des notations à des fins autres que prudentielles.

Article 3, champ et exclusions. [Reconnaissance prudentielle des OEEC · instruction 003-07-2019, p. 3](../../06_Banque_Institutions_Financieres/BCEAO/BCEAO_INSTRUCTION_N_003_07_2019_RELATIVE_A_LA_RECONNAISSANCE_DES_ORGANISMES_EXTERNES_D_EVALUATION_DU_CREDIT_A_D.pdf#page=3)

**DIRA-P042 — Dans la fiche burkinabè sur les tombolas, comment distinguer le délai de dépôt de la durée des mises ? Laquelle peut être prolongée ?**

Dépôt au moins un mois avant le début de la tombola. Mises limitées à un mois, prorogeables à titre exceptionnel pour au plus un mois sur décision expresse du ministre chargé des Finances.

II, conditions de dépôt. [Fiche technique des demandes d’autorisation d’organiser des loteries ou tombolas, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_TRESOR_ET_DE_LA_COMPTABILITE_PUBLIQUE_DU_BURKINA/DIRECTION_GENERALE_DU_TRESOR_ET_DE__APERCU_DE_ORGANISER_UNE_LOTERIE_OU_UNE_TOMBOLA_FICHE_TECHNIQUE_PDF.pdf#page=1)

### Tableau financier

**DIRA-P013 — Dans la situation d’exécution du budget 2022, quel montant de recettes fiscales le tableau 5 inscrit-il en recouvrements ?**

1 885 854 580 883 F CFA recouvrés en 2022.

Tableau 5, p. imprimée 18, recettes fiscales × recouvrements. [Annexe 1 · Situation d’exécution du budget de l’État, exercice 2022, p. 19](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_ANNEXE_1_LR_SITUATION_D_EXECUTION_DU_BUDGET_2022.pdf#page=19)

**DIRA-P018 — D’après les tableaux 1 et 5 de l’annexe sur l’exécution du budget 2022, quels montants étaient définitivement prévus puis effectivement recouvrés en recettes non fiscales ?**

Prévisions définitives : 247 641 316 000 F CFA. Recouvrements : 230 152 936 868 F CFA. La ligne « Recettes non fiscales » du tableau 5 justifie aussi les deux montants à elle seule.

Tableaux 1 et 5, recettes non fiscales × prévisions définitives et recouvrements. [Annexe 1 · Situation d’exécution du budget de l’État, exercice 2022, p. 7](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_ANNEXE_1_LR_SITUATION_D_EXECUTION_DU_BUDGET_2022.pdf#page=7) · [Annexe 1 · Situation d’exécution du budget de l’État, exercice 2022, p. 19](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_ANNEXE_1_LR_SITUATION_D_EXECUTION_DU_BUDGET_2022.pdf#page=19)

**DIRA-P021 — Dans le tableau des investissements par source, quelles parts relatives la section Défense représente-t-elle en autorisations d’engagement et en crédits de paiement ?**

AE : 31,96 %. CP : 23,46 %.

Investissements, section 11 × parts relatives AE et CP. [Tableau général des investissements par section et par source de financement, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_7_3_TABLEAU_GENERAL_DES_INVESTISSEMENTS_PAR_SECTION_ET_PAR_SOURCE_DE_FINANCEMENT.pdf#page=1)

**DIRA-P024 — Dans le tableau général des investissements par section et par source de financement, quels crédits de paiement totaux sont inscrits pour la section 21, santé et hygiène publique ?**

70 573 264 milliers de F CFA, colonne TOTAL / CP.

Investissements par section, section 21 × TOTAL / CP. [Tableau général des investissements par section et par source de financement, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_7_3_TABLEAU_GENERAL_DES_INVESTISSEMENTS_PAR_SECTION_ET_PAR_SOURCE_DE_FINANCEMENT.pdf#page=1)

**DIRA-P025 — Dans le tableau récapitulatif du budget 2017–2019, combien l’État prévoyait-il pour les dépenses de personnel en 2018 ?**

628 738 637 milliers de F CFA en prévision pour 2018, soit 628 738 637 000 F CFA.

Récapitulatif 2017–2019, dépenses, personnel × 2018. [Tableau récapitulatif du budget de l’État 2017–2019, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_TABLEAU_RECAPITULATIF_DU_BUDGET_DE_L_ETAT_EXERCICE_2017.pdf#page=1)

**DIRA-P033 — Dans le récapitulatif 2019–2021, quelle prévision de recettes fiscales lit-on pour 2020 et à quoi renvoie l’astérisque ?**

1 945 290 000 milliers de F CFA en 2020. La note mentionne une exonération fiscale et douanière de 50 milliards de F CFA.

Récapitulatif 2019–2021, recettes fiscales × 2020 et note (*). [Tableau récapitulatif du budget de l’État 2019–2021, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_TABLEAU_RECAP_GENERAL_2019_2021.pdf#page=1)

**DIRA-P035 — Pour 2019, quelles prévisions de charge financière de la dette lit-on respectivement dans les éditions budgétaires 2017–2019 et 2019–2021 ?**

Édition 2017–2019 : 60 300 000 milliers de F CFA. Édition 2019–2021 : 107 480 000 milliers de F CFA. Les deux valeurs sont des prévisions.

Deux récapitulatifs, dépenses, charge financière de la dette × 2019. [Tableau récapitulatif du budget de l’État 2017–2019, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_TABLEAU_RECAPITULATIF_DU_BUDGET_DE_L_ETAT_EXERCICE_2017.pdf#page=1) · [Tableau récapitulatif du budget de l’État 2019–2021, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_TABLEAU_RECAP_GENERAL_2019_2021.pdf#page=1)

**DIRA-P041 — Dans le récapitulatif 2019–2021, de combien la prévision de dépenses de personnel augmente-t-elle de 2020 à 2021 ?**

951 065 182 moins 878 399 372, dans l’unité du tableau. Hausse de 72 665 810 milliers de F CFA, soit 72 665 810 000 F CFA.

Récapitulatif 2019–2021, personnel × 2020 et 2021. [Tableau récapitulatif du budget de l’État 2019–2021, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_TABLEAU_RECAP_GENERAL_2019_2021.pdf#page=1)

**DIRA-P043 — Pour les recettes fiscales de 2022, pourquoi le tableau 5 affiche-t-il à la fois 66,75 % et 107,00 % ?**

66,75 % rapporte les recouvrements aux émissions totales, colonnes (5)/(4). 107,00 % rapporte les mêmes recouvrements aux prévisions définitives, colonnes (5)/(1).

Tableau 5, recettes fiscales × taux RECOUV. et RÉAL.. [Annexe 1 · Situation d’exécution du budget de l’État, exercice 2022, p. 19](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_ANNEXE_1_LR_SITUATION_D_EXECUTION_DU_BUDGET_2022.pdf#page=19)

**DIRA-P045 — Quel solde budgétaire global est prévu pour 2017 dans le récapitulatif 2017–2019 ? Conserver le signe et l’unité du tableau.**

−418 891 450 milliers de F CFA, soit un déficit prévisionnel.

Récapitulatif 2017–2019, solde global × 2017. [Tableau récapitulatif du budget de l’État 2017–2019, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_TABLEAU_RECAPITULATIF_DU_BUDGET_DE_L_ETAT_EXERCICE_2017.pdf#page=1)

### Information insuffisante

**DIRA-P001 — Quel est le montant exact de l’amende prévue pour une infraction si l’on consulte seulement l’article 2 de l’instruction BCEAO 002-03-2025 ?**

L’article renvoie aux sanctions de la loi uniforme. L’article cité ne chiffre pas l’amende. Il faut retrouver la disposition de sanction applicable.

Article 2, renvoi à la loi uniforme. [Transport physique intracommunautaire · instruction 002-03-2025, p. 1](../../10_Conformite_Financiere/COMMISSION_BANCAIRE_DE_L_UMOA/COMMISSION_BANCAIRE_DE_L_UMOA_13_08_2025_INSTRUCTION_N_002_03_2025_DU_18_MARS_2025_FIXANT_LE_SEUIL_POUR_LA_DECLARATION_DES_TRANSPORTS_P.pdf#page=1)

**DIRA-P004 — Un client veut connaître son taux personnel de frais de gestion. Peut-on le chiffrer avec la seule instruction 19/99 et sans son contrat ?**

L’instruction impose que le contrat mentionne les frais. Le tarif convenu du client manque et aucun taux individuel ne peut être déduit.

Article 2, frais de gestion. [Mandat de gestion de titres cotés · instruction 19/99, p. 1](../../03_Gestion_Actifs_Marches_Financiers/AMF_UMOA/AMF_UMOA_INSTRUCTION_19_99_RELATIVE_AU_CONTRAT_DE_MANDAT_DE_GESTION_DE_TITRES_COTES.pdf#page=1) · [Mandat de gestion de titres cotés · instruction 19/99, p. 2](../../03_Gestion_Actifs_Marches_Financiers/AMF_UMOA/AMF_UMOA_INSTRUCTION_19_99_RELATIVE_AU_CONTRAT_DE_MANDAT_DE_GESTION_DE_TITRES_COTES.pdf#page=2)

**DIRA-P009 — À partir de la seule fiche Dira de l’instruction BCEAO 003-07-2019 et du passage définissant l’OEEC, peut-on certifier sa vigueur au 8 décembre 2026 ?**

La fiche porte le statut non_verifie. La définition documente le contenu archivé. Il manque une preuve institutionnelle datée du statut à cette date.

Article premier, l), et fiche du catalogue. [Reconnaissance prudentielle des OEEC · instruction 003-07-2019, p. 3](../../06_Banque_Institutions_Financieres/BCEAO/BCEAO_INSTRUCTION_N_003_07_2019_RELATIVE_A_LA_RECONNAISSANCE_DES_ORGANISMES_EXTERNES_D_EVALUATION_DU_CREDIT_A_D.pdf#page=3) · [Fiche par identifiant dans le catalogue](../../metadata/documents.jsonl)

**DIRA-P011 — Un entrepreneur a une facture de démontage mais ignore le prix d’acquisition de la machine. La seule instruction DGI sur la mise au rebut suffit-elle pour dire que cette facture est recevable comme preuve libre dans son cas ?**

Le prix d’acquisition manque pour classer l’actif par rapport à un million de F CFA. Sous ce seuil la preuve est libre, dès ce seuil un procès-verbal d’huissier est exigé.

Modes de preuve de la mise au rebut. [Instruction administrative sur la preuve de mise au rebut, p. 1](../../02_Fiscalite/DIRECTION_GENERALE_DES_IMPOTS_DU_BURKINA_FASO/DIRECTION_GENERALE_DES_IMPOTS_DU_BU_INSTRUCTION_ADMINISTRATIVE_PORTANT_SUR_LA_PREUVE_DE_LA_MISE_AU_REBUT_D_UNE_IMMOBILISATION.pdf#page=1)

**DIRA-P016 — Avec la seule fiche technique des tombolas et sans date de dépôt ni date prévue de début, peut-on confirmer que notre association a déposé sa demande à temps ?**

La règle impose un dépôt au moins un mois avant le début. Les deux dates du dossier sont nécessaires pour trancher.

Conditions de dépôt et fin de la fiche. [Fiche technique des demandes d’autorisation d’organiser des loteries ou tombolas, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_TRESOR_ET_DE_LA_COMPTABILITE_PUBLIQUE_DU_BURKINA/DIRECTION_GENERALE_DU_TRESOR_ET_DE__APERCU_DE_ORGANISER_UNE_LOTERIE_OU_UNE_TOMBOLA_FICHE_TECHNIQUE_PDF.pdf#page=1) · [Fiche technique des demandes d’autorisation d’organiser des loteries ou tombolas, p. 2](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_TRESOR_ET_DE_LA_COMPTABILITE_PUBLIQUE_DU_BURKINA/DIRECTION_GENERALE_DU_TRESOR_ET_DE__APERCU_DE_ORGANISER_UNE_LOTERIE_OU_UNE_TOMBOLA_FICHE_TECHNIQUE_PDF.pdf#page=2)

**DIRA-P019 — Une entreprise a fait un don, mais ne communique ni le montant versé, ni son chiffre d’affaires hors taxes, ni son résultat. L’instruction DGI sur les dons suffit-elle à chiffrer sa déduction ?**

Le montant du don, le chiffre d’affaires HT et le résultat imposable de l’entreprise manquent. Le plafond de 0,3 % et la condition de bénéfice ne permettent pas, seuls, de chiffrer la déduction.

Plafond et condition de bénéfice. [Instruction administrative sur la déductibilité des libéralités, dons et subventions, p. 2](../../02_Fiscalite/DIRECTION_GENERALE_DES_IMPOTS_DU_BURKINA_FASO/DIRECTION_GENERALE_DES_IMPOTS_DU_BU_INSTRUCTION_ADMINISTRATIVE_PORTANT_SUR_LA_DEDUCTIBILITE_DES_LIBERALITES_DONS_ET_SUBVENTIONS.pdf#page=2)

**DIRA-P034 — Un bureau d’information sur le crédit a fait un bénéfice. Sans connaître son capital ni le montant de sa réserve, peut-on conclure d’après l’instruction 006-06-2016 qu’il doit encore effectuer le prélèvement ?**

L’obligation cesse au seuil de 25 % du capital social. Le niveau de la réserve comparé au capital manque, donc impossible de trancher pour ce bureau.

Article 2. [Réserve spéciale des bureaux d’information sur le crédit · instruction 006-06-2016, p. 1](../../02_Fiscalite/COMMISSION_BANCAIRE_DE_L_UMOA/COMMISSION_BANCAIRE_DE_L_UMOA_20_01_2022_INSTRUCTION_N_006_06_2016_FIXANT_LE_MONTANT_DU_PRELEVEMENT_ANNUEL_SUR_LES_BENEFICES_NETS_DES_B.pdf#page=1)

**DIRA-P037 — Combien a effectivement été payé au personnel en 2020, si l’on dispose seulement du tableau récapitulatif de prévisions 2019–2021 ?**

Le tableau donne uniquement des prévisions pour 2020. Il faut une pièce d’exécution attestant les paiements de 2020.

Récapitulatif prévisionnel 2019–2021. [Tableau récapitulatif du budget de l’État 2019–2021, p. 1](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_TABLEAU_RECAP_GENERAL_2019_2021.pdf#page=1)

**DIRA-P046 — Peut-on établir le montant du déficit effectivement constaté au Burkina Faso en 2022 avec le seul article 5 de la directive UEMOA 06/2009 ?**

L’article définit notamment la fonction de la loi de règlement. Il manque les résultats chiffrés de l’exercice burkinabè concerné.

Article 5, catégories de lois. [Lois de finances · directive 06/2009/CM/UEMOA, p. 3](../../09_Finances_Publiques/UEMOA/UEMOA_2009_DIRECTIVE_06_2009_CM_UEMOA_DIRECTIVE_PORTANT_LOIS_DE_FINANCES_AU_SEIN_DE_L_UEMOA.pdf#page=3)

**DIRA-P048 — Peut-on isoler, avec la seule ligne « Recettes fiscales » du tableau 5 de 2022, la somme recouvrée par la ville de Bobo-Dioulasso ?**

Il s’agit d’un total du budget général de l’État. La ligne ne ventile pas les montants par ville et ne fournit pas les recettes municipales.

Tableau 5, ligne agrégée des recettes fiscales. [Annexe 1 · Situation d’exécution du budget de l’État, exercice 2022, p. 19](../../09_Finances_Publiques/DIRECTION_GENERALE_DU_BUDGET_DU_BURKINA_FASO/DIRECTION_GENERALE_DU_BUDGET_DU_BUR_ANNEXE_1_LR_SITUATION_D_EXECUTION_DU_BUDGET_2022.pdf#page=19)
