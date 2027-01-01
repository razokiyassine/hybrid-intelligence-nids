# Registre des décisions techniques — AEGIS-AI-SOC

Ce document répond à la règle de travail convenue avec Yassine :
**aucun nouvel outil, modèle, composant, protocole ou réglage majeur n'est adopté
sans explication, justification, limites, validation et trace de l'approbation.**

Le code de la phase 1 a été préparé avant cette règle ; sa présence ne signifie
pas que chacun de ses choix est approuvé ni qu'il est validé expérimentalement.
Les deux figures brutes et l'audit ont déjà été exécutés ; les entraînements
restent en attente.

## Statuts

- **Approuvé** : choix explicitement accepté par Yassine.
- **Proposé** : choix à discuter et à approuver avant exécution opérationnelle.
- **Prévu** : piste à étudier lors d'une phase ultérieure ; non installée et non adoptée.
- **Vérifié** : preuve expérimentale passée ; ce statut n'implique pas une approbation.
- **Abandonné** : choix rejeté, avec raison et alternative.

Pour chaque choix futur, ajouter : ID, date, statut, objectif, fonctionnement,
pourquoi ce choix, alternatives, coûts/limites, protocole d'évaluation, figures
attendues, fichiers concernés, décision et date de validation.

## 1. Infrastructure et reproductibilité

| ID | Choix | Fonctionnement et raison | Limites / alternative | Statut |
|---|---|---|---|---|
| INF-01 | Docker Desktop en mode Linux/WSL2 | Exécute des conteneurs Linux sur Windows. Isolation des services et environnement identique pour les quatre étudiants. | Conteneur ≠ VM entièrement isolée ; accès au moteur et ressources limités. Alternative : VM Linux. | **Approuvé** — Docker demandé par Yassine. |
| INF-02 | Docker Compose | Un fichier YAML décrit les services, réseaux, montages et commandes. Un lancement reproductible remplace des installations manuelles dispersées. | Un fichier mal configuré peut ouvrir un port ou donner un accès excessif. | **Approuvé** - 23/12/2026 |
| INF-03 | Python 3.12, image slim | Runtime stable de l'environnement IA, indépendant du Python 3.14 de Windows. Image légère et versions de paquets définies. | Image à télécharger et construire, dépendances à maintenir. Alternative : venv local. | **Approuvé** - 23/12/2026 |
| INF-04 | Isolation du service ML | `network_mode: none`, données brutes montées en lecture seule, suppression des capacités, aucun nouveau privilège. L'entraînement n'a pas besoin du réseau. | Le build utilise Internet pour obtenir les dépendances. Cette isolation ne remplace pas un contrôle de provenance. | Proposé |
| INF-05 | Volumes/montages Docker | `data/` fournit les données en lecture seule ; `artifacts/` reçoit rapports, modèles et figures. Les fichiers survivent au conteneur. | Protéger les données privées, éviter de publier données et artefacts volumineux. | Proposé |
| INF-06 | Limitation à 2 threads de calcul | Contrôle OpenMP/BLAS et nombre de jobs des modèles, afin de conserver du CPU/RAM pour Windows et Docker sur le PC de 16 Go. | Entraînement plus long ; ajuster seulement après mesure des ressources. | Proposé |
| INF-07 | PowerShell / scripts | Le script `scripts/run_phase1.ps1` orchestre la construction, les tests et les expériences ; chaque sortie est horodatée. | Éviter une exécution aveugle : présenter les commandes, entrées, sorties, captures et erreurs. | Proposé |
| INF-08 | Git / GitHub | Git conserve les versions du code ; GitHub rend le projet documenté, partageable et reproductible. | Initialiser et publier après validation du nom et de la visibilité. Ne jamais versionner dataset, identifiants, secrets ou rapports tiers. | **Approuvé pour l'objectif de publication** — dépôt à créer/valider. |

**État matériel communiqué par Yassine le 23/12/2026 :** Docker 29.8.1, Compose
5.5.1, conteneurs Linux WSL2, 16 CPU et environ 9,713 GiB de mémoire Docker.
Le moteur fonctionne dans son PowerShell interactif. Le runtime d'assistance
reçoit encore un refus d'accès au pipe Docker ; le build doit être exécuté
dans le terminal de Yassine si cette restriction persiste.

## 2. Bibliothèques Python de la phase 1

Les versions exactes proposées sont inscrites dans `requirements.txt`. Toute
modification de ces versions ou nouvelle dépendance est tracée.

| ID | Bibliothèque | Ce qu'elle fait | Pourquoi dans AEGIS-AI / limite | Statut |
|---|---|---|---|---|
| LIB-01 | NumPy | Tableaux numériques, calculs vectorisés, statistiques et opérations matricielles. | Manipuler efficacement des millions de valeurs ; éviter les boucles Python inutiles. | **Approuvé** - 23/12/2026 |
| LIB-02 | pandas | Lecture CSV par lots, nettoyage, concaténation, groupement temporel et tableaux de résultats. | Préparation, audit et manipulation des données réseau ; surveiller la RAM. Alternative : Polars. | **Approuvé** - 23/12/2026 |
| LIB-03 | PyArrow / Parquet | Écriture et lecture de données colonnaires comprimées. | Stocker train/validation/test efficacement et éviter de relire le gros CSV à chaque expérience. | **Approuvé** - 23/12/2026 |
| LIB-04 | scikit-learn | Prétraitements, modèles classiques, PCA, clustering, métriques et validation croisée. | Couvre directement les TP du professeur ; ne fournit pas un système SOC complet. | **Approuvé** - 23/12/2026 |
| LIB-05 | Matplotlib | Produit des figures scientifiques PNG à partir des vrais résultats. | Figures réutilisables dans le rapport, lisibles sans dashboard ; déjà utilisé pour les deux figures brutes. | **Approuvé** - 23/12/2026 |
| LIB-06 | joblib | Sauvegarde/recharge les pipelines et modèles entraînés. | Réutiliser exactement le même modèle dans l'inférence. Ne jamais charger un fichier joblib non fiable : il peut exécuter du code. | **Approuvé** - 23/12/2026 |
| LIB-07 | pytest / unittest | Exécute des tests automatisés, notamment contrat des variables, séparation, seuils et pipeline. | Preuves reproductibles ; fixtures synthétiques uniquement pour tester le code, jamais comme résultats scientifiques. | **Approuvé** - 23/12/2026 |
| LIB-08 | Bibliothèque standard Python | CSV, ZIP/GZIP, JSON, pathlib, hashlib, argparse, collections, time et unittest. | Lire et auditer les fichiers sans dépendances, vérifier l'empreinte SHA-256, fournir une CLI et des tests. | **Approuvé** - 23/12/2026 |

## 3. Dataset et protocole scientifique

| ID | Décision | Fonctionnement, raison et limites | Statut |
|---|---|---|---|
| DATA-01 | NF-UNSW-NB15-v3 | Dataset public avec 53 caractéristiques de flux et deux étiquettes. Le vrai fichier téléchargé contient 2 365 424 lignes, dont 127 693 attaques et 2 237 731 flux normaux ; 10 classes. | **Approuvé** - 23/12/2026 |
| DATA-02 | CSV, ZIP et empreinte SHA-256 | Le fichier compressé est lu sans exécuter ni extraire automatiquement son contenu. SHA-256 identifie exactement l'archive utilisée. Dictionnaire CSV ignoré lors de l'import du dataset. | Proposé (usage préalable à la règle) |
| DATA-03 | Classification binaire et multiclasses | Binaire : normal/attaque. Multiclasses : normal ou famille d'attaque. Deux tâches et métriques distinctes. Une famille rare n'est pas automatiquement bien détectée. | Proposé |
| DATA-04 | Contrat de caractéristiques | 47 candidates sur 53, sans IP brutes, port source, identifiant DNS, timestamps absolus. Labels exclus des entrées. Les timestamps/identifiants servent à l'audit et au découpage. | Proposé |
| DATA-05 | Contrôle qualité et doublons | Étiquettes cohérentes, ports et timestamps valides, valeurs numériques non finies/négatives traitées comme manquantes, duplications/conflicts retirés et comptabilisés. Ne pas supprimer arbitrairement les observations atypiques légitimes. | Proposé |
| DATA-06 | Découpage temporel train/validation/test | Cibles 70/15/15 approximatives dans l'ordre des fins de flux ; purge des flux chevauchant les limites et groupes 5-tuples présents dans plusieurs partitions. Peut modifier les proportions des classes : les supports seront documentés. | Proposé |
| DATA-07 | Imputation médiane | Remplacer une mesure manquante par la médiane apprise sur le train, robuste aux grands écarts. Toute colonne totalement absente sur train est exclue. Limite : risque de masquer un signal de donnée manquante. | Proposé |
| DATA-08 | Standardisation | Centrer/réduire les variables numériques avec moyenne/écart-type appris sur le train ; utile pour SVM, régression logistique, PCA, K-Means. Les arbres n'en ont pas besoin. | Proposé |
| DATA-09 | Variables catégorielles | Identifier protocoles, ports, indicateurs TCP et codes de service. Les premiers scripts les traitent numériquement : c'est une baseline à discuter, car une distance entre codes n'a pas toujours de sens. Proposer un encodage catégoriel adéquat pour modèles sensibles à la distance ; mesurer par ablation plutôt qu'imposer automatiquement. | Proposé, amélioration non implémentée |
| DATA-10 | Déséquilibre | Pondération des classes dans les modèles supervisés plutôt que dupliquer artificiellement les attaques. L'échantillonnage initial conserve des familles dans le train ; aucun rééquilibrage du test. Analyse des classes rares obligatoire. | Proposé |
| DATA-11 | Échantillon de train plafonné | Benchmark initial : au plus 200 000 flux de train ; étude SVM/clustering : au plus 10 000. Val/test indépendant ; même échantillon entre modèles d'une comparaison. Mesurer temps et mémoire avant une expérience plus large. | Proposé |
| DATA-12 | Seed 42 | Initialise les tirages reproductibles pour comparer modèles et configurations. Un seul seed ne prouve pas la stabilité : répéter les expériences finales si nécessaire. | Proposé |
| DATA-13 | Généralisation externe | Tester ultérieurement NF-ToN-IoT-v3 puis, selon stockage, NF-CSE-CIC-IDS2018-v3. Vérifier unités/sémantiques, commencer binaire si familles différentes. Le résultat interne ne garantit pas une généralisation. | Prévu |

Source : https://staff.itee.uq.edu.au/marius/NIDS_datasets/ et
https://arxiv.org/abs/2503.04404 ; les comptes ci-dessus viennent de l'audit
local du fichier et non d'une extrapolation de l'article.

## 4. Modèles et méthodes du socle

| ID | Méthode | Fonctionnement | Pourquoi / limites | Statut |
|---|---|---|---|---|
| ML-00 | Baseline toujours normal | Prédit toujours la classe majoritaire. | Démontre pourquoi l'accuracy seule est trompeuse ; rappel attaque nul. | Proposé |
| ML-01 | Régression linéaire | Ajuste une combinaison linéaire des variables en minimisant les erreurs quadratiques. Prédit les octets de la prochaine fenêtre de 60 s à partir des données de la précédente. | TP régression : valeurs observées/prédites, résidus, MAE/MSE/R². Un écart n'est pas une preuve d'attaque. | Proposé |
| ML-02 | Logistic Regression | Transforme un score linéaire en probabilité via la sigmoïde ; apprend en réduisant la log-loss. | Baseline supervisée explicable et rapide, binaire/multiclasses. Frontière linéaire limitée. | Proposé |
| ML-03 | Decision Tree | Sépare récursivement les données selon un seuil et l'impureté Gini/entropie. | Visualiser l'arbre et étudier profondeur/overfitting. Un arbre seul peut surapprendre. | Proposé |
| ML-04 | Random Forest | Construit des arbres sur des échantillons bootstrap et sous-ensembles de variables, puis agrège leurs votes/probabilités. | Détection tabulaire robuste, comparaison avec arbre unique, importance des variables et score OOB. Plus coûteux et moins lisible. | Proposé |
| ML-05 | SVM (RBF, linéaire, polynomial) | Trouve une frontière maximisant la marge ; le noyau transforme implicitement l'espace de décision. | TP : comparer C, gamma, degré et noyaux avec CV groupée. Non linéaire coûteux sur 2,36 M de flux. | Proposé |
| ML-06 | Isolation Forest | Isole les observations par des divisions aléatoires ; un chemin court suggère un comportement atypique. | Anomalies non supervisées, entraînement sur train normal, contamination/seuil. Anomalie ≠ attaque. | Proposé |
| ML-07 | K-Means | Assigne chaque point au centroïde le plus proche et minimise l'inertie intra-cluster. | TP coude, silhouette et analyse des profils ; suppose des clusters approximativement compacts. | Proposé |
| ML-08 | DBSCAN | Regroupe par densité, avec eps et min_samples, et marque les points isolés comme bruit. | Étude exploratoire PCA 2D et bruit. Pas de prédiction native pour un nouveau flux, donc pas de détecteur opérationnel initial. | Proposé |
| ML-09 | PCA | Projette les variables standardisées sur des directions orthogonales de variance maximale. | Visualisation 2D, variance cumulée, comparaison Isolation Forest avant/après PCA. Une variance élevée ne garantit pas une meilleure détection. | Proposé |

### Réglages de référence proposés dans le code initial

| Modèle | Paramètre(s) | Justification |
|---|---|---|
| Logistic Regression | max_iter=500, class_weight=balanced | Laisser converger et limiter la domination des flux normaux. |
| Decision Tree | profondeur 16, min_samples_leaf=4 | Limiter un arbre très complexe ; comparer profondeur 5, 12, illimitée et Gini/entropie par CV. |
| Random Forest | 120 arbres, profondeur 22, min_samples_leaf=2, bootstrap + OOB, pondération, 2 jobs | Compromis initial coût/complexité ; tester 30, 60, 120 arbres et critères. |
| SVM | RBF : C={0.1,1,10}, gamma={scale,.01,.1} ; linéaire : mêmes C ; poly : degré={2,3,4} | Étude pédagogique du biais/variance, coût et marges. |
| K-Means | K=2 à 8, 10 initialisations | Rechercher profils stables, coude et silhouette. |
| DBSCAN | eps=.2,.5,1 ; min_samples=4,8 | Méthode exploratoire sur PCA 2D ; les unités d'eps dépendent des transformations. |
| Isolation Forest | 120 arbres benchmark, 100 étude ; seuil normaux p95 en fallback, contamination .01,.03,.05,.10 | Séparer score et niveau d'alerte ; comparer PCA avant/après. |

Il s'agit de valeurs de départ, pas d'hyperparamètres optimaux. La sélection
se fait sur le train/CV ou la validation, jamais sur le test.

## 5. Métriques, figures et décisions

| ID | Mesure / figure | Signification et utilité | Statut |
|---|---|---|---|
| EVAL-01 | Matrice de confusion | TP, TN, FP, FN ; visualiser les erreurs et familles confondues. | Proposé |
| EVAL-02 | Accuracy, précision, rappel | Accuracy = proportion correcte ; précision = part des alertes justifiées ; rappel = part des attaques détectées. Un modèle à forte accuracy peut ne rien détecter. | Proposé |
| EVAL-03 | F1 attaque / macro / pondéré | Moyenne harmonique précision-rappel ; macro donne le même poids à chaque classe ; pondéré tient compte du support. | Proposé |
| EVAL-04 | FPR / FNR | FPR = FP/(FP+TN) ; FNR = FN/(FN+TP). Mesure la charge d'alertes et les menaces manquées. | Proposé |
| EVAL-05 | ROC-AUC et Average Precision | ROC : TPR/FPR à différents seuils ; PR : précision/rappel. AP résume la courbe PR ; utile pour les classes rares. | Proposé |
| EVAL-06 | Seuil de décision | Choisir le seuil maximisant F1 attaque sur validation uniquement, avec seuil de secours si validation mono-classe. Pour un SOC, étudier ensuite une contrainte de taux de faux positifs. | Proposé |
| EVAL-07 | MAE, MSE, R² et résidus | MAE = erreur absolue moyenne ; MSE pénalise les grandes erreurs au carré ; R² compare à la baseline moyenne ; résidu = observé - prédit. Comparer à la persistance (valeur précédente). | Proposé |
| EVAL-08 | CV groupée et OOB | CV sur train sans mélanger les groupes ; score OOB sur observations hors échantillon de chaque arbre. Moyenne et dispersion, jamais synonymes de test final. | Proposé |
| EVAL-09 | Inertie et silhouette | Inertie = somme des distances au carré aux centroïdes ; silhouette mesure cohésion/séparation des clusters. Ne pas confondre cluster et attaque. | Proposé |
| EVAL-10 | Variance expliquée PCA | Proportion de variance représentée par chaque composante ; étudier 90 % cumulée et projection 2D. | Proposé |
| EVAL-11 | Temps de calcul | Temps d'entraînement et latence par flux, afin de comparer le coût de modèles de qualité proche. | Proposé |
| EVAL-12 | Figures EDA | Distribution des classes, valeurs manquantes, corrélations de Spearman, histogrammes, boxplots. EDA des features sur train pour ne pas sélectionner selon le test. | Proposé |

## 6. Pistes futures — justification à approfondir avant adoption

Ces éléments ne sont pas encore introduits dans la phase 1.

| ID | Technologie / approche | Fonction et objectif potentiel | Limite / validation requise | Statut |
|---|---|---|---|---|
| ADV-01 | XGBoost | Boosting : arbres séquentiels corrigeant les erreurs ; classification tabulaire avancée. | Comparer véritablement au RF, y compris coût et stabilité. | Prévu |
| ADV-02 | PyTorch et MLP | Réseau dense multicouches entraîné par rétropropagation et descente de gradient. | Choisir architecture, perte, optimiseur, learning rate, batch, epochs, régularisation et courbes train/val avant installation. | Prévu |
| ADV-03 | TensorFlow/Keras | Second framework, mini-exemple reproductible exigé par l'énoncé. | Ne pas dupliquer inutilement tout le système, comparer à protocole identique. | Prévu |
| ADV-04 | GRU | Réseau récurrent à portes qui mémorise un contexte temporel de séquences. | Fenêtres causales, pas de mélange de sessions ni d'événements futurs. | Prévu |
| ADV-05 | Autoencoder | Encodeur compresse, décodeur reconstruit ; erreur de reconstruction comme score d'anomalie appris sur données normales. | Anomalie non équivalente à attaque ; choisir seuil sur validation, benchmark IF. | Prévu |
| ADV-06 | SHAP | Contributions attribuées aux variables d'une prédiction, à l'aide de valeurs de Shapley. | Explication ≠ causalité ; coût et biais des variables corrélées. | Prévu |
| ADV-07 | ART / robustesse | Évaluer un modèle sur des perturbations autorisées et plausibles de données locales ; comparer défenses avant/après. | Contraintes réseau et validité physique, train adversarial distinct du test ; approche et périmètre à approuver. | Prévu |
| ADV-08 | Q-learning | Évalue des actions par états et récompenses, puis choisit une politique de triage SOC. | Simulateur uniquement ; documenter états, actions, fonction de récompense, alpha, gamma, exploration et politique de référence. | Prévu |
| ADV-09 | MLflow / Optuna | MLflow enregistre paramètres et métriques ; Optuna propose des configurations d'hyperparamètres. | Choisir si apporte un bénéfice par rapport au registre CSV/JSON ; éviter surcharge. | Prévu |
| ADV-10 | Collecteur réseau / Zeek / NetFlow | Produit observations de trafic à partir de traces et journaux. | Vérifier compatibilité exacte des caractéristiques/units avec le public NF3 ; ne jamais mélanger deux schémas sans validation. | Prévu |
| ADV-11 | Red assistant et SOAR | Assistant recommandant des tests préapprouvés ; SOAR simule des actions et journalise la validation humaine. | Pas de décision offensive autonome ni de réponse réelle. Scénarios et modèles à approuver. | Prévu |
| ADV-12 | Dashboard (Streamlit), API (FastAPI), stockage (PostgreSQL) | Visualiser résultats, recevoir des flux compatibles, conserver décisions et alertes. | Introduire uniquement si nécessaire après benchmark ; comparer alternatives simples. | Prévu |

## 7. Approbations et journal

| Date | ID | Décision / preuve |
|---|---|---|
| 23/12/2026 | INF-01 | Docker explicitement demandé comme environnement. |
| 23/12/2026 | INF-08 | Publication du code sur GitHub demandée ; choix du dépôt/visibilité à valider. |
| 23/12/2026 | DATA-01, DATA-02, LIB-05, LIB-08 | Audit brut réel effectué avant la nouvelle règle d'approbation ; 2 figures générées. Validation rétrospective à demander. |
| 23/12/2026 | INF-02, LIB-07 | Syntaxe Compose vérifiée et trois tests du schéma passés. Les tests d'intégration et entraînements n'ont pas encore été exécutés. |
| 23/12/2026 | INF-01, INF-02, INF-03, INF-08, LIB-01 à LIB-08, DATA-01 | Yassine : « ok approved, continue » après présentation des technologies phase 1 et du dataset NF-UNSW-NB15-v3. Technologies et source approuvées. L'architecture scientifique détaillée, les modèles, paramètres et métriques restent soumis à validation par lot. |
| 23/12/2026 | DATA-06, EVAL-12 | Audit chronologique effectué par Yassine, 2 365 424 flux, 10 classes dans chacune des trois partitions candidates, 54 chevauchements. Protocole candidat retenu pour préparer les données ; revérifier après purge. Preuves dans EXP-002 de EXPERIMENT_LOG.md. |

Avant l'entraînement, faire valider les choix détaillés DATA-02 à DATA-12,
ML-00 à ML-09 et EVAL-01 à EVAL-12, ou choisir les éléments à modifier.
L'approbation peut être regroupée par lot, mais chaque ID doit rester traçable.

## 28/12/2026 - Proposition groupee : elargissement des modeles
- Gradient boosting histogramme : 80 iterations, 31 feuilles, learning rate 0,1, ponderation des classes ; baseline supervisee differente du bagging RF.
- K-means : etude du coude/silhouette existante + MiniBatchKMeans (12 centres maximum, train normal uniquement) ; distance au centre utilisee comme score d'anomalie, seuil sur validation. Un cluster n'est pas une classe d'attaque.
- MLP PyTorch CPU : 47 -> 128 -> 64 -> 10, ReLU, dropout 0,15, Adam 0,001, 12 epoques max, ponderation inverse racine de l'effectif, early stopping macro F1 validation. Score binaire = 1 - sortie softmax benign.
- Autoencoder : 47 -> 64 -> 16 -> 64 -> 47 ; train normal, erreur de reconstruction MSE, seuil validation, early stopping MSE normal validation. Transformations apprises exclusivement sur train approprie, standardisation et clipping [-20,20] pour les reseaux.
- Comparaison sur validation commune, 200 000 flux d'entrainement, test non evalue. Les modeles faibles ne seront retenus que si leur apport complementaire est demontre par ablation.
- Code implemente ; compilation et syntaxe Compose verifiees. Tests reels et metriques a produire par execution Docker. Parametres proposes, a valider par execution de Yassine.
