# Beyond Signatures — Hybrid Intelligence for Network Intrusion Detection

**Conception et évaluation d'une couche d'intelligence artificielle complémentaire à un NIDS à signatures.**

Ce projet académique associe Suricata à des modèles de classification, de détection d'anomalies et d'analyse comportementale. Il étudie comment les caractéristiques d'un flux, son contexte temporel et les événements du NIDS peuvent éclairer la décision d'un analyste, sans remplacer les signatures existantes ni bloquer le réseau.

![Architecture générale](captures/D01_Architecture_IA_AEGIS.png)

## Problématique et contributions

Une signature détecte un motif connu ; un modèle statistique apprend des régularités dans des exemples historiques. Mais une bonne performance hors ligne ne garantit pas la détection sur un autre capteur. Notre démarche compare les deux niveaux de données (47 variables de recherche, 7 compatibles avec EVE), puis mesure le transfert vers un laboratoire réseau.

- NF-UNSW-NB15-v3 : audit de 2 365 424 flux bruts, préparation de 2 326 196 flux, séparation chronologique avec purge des groupes.
- Benchmark supervisé, non supervisé et neuronal ; ablation de variables, études CV et clustering. Sélection sur validation avant test.
- Stacking à quatre entrées (Random Forest, Histogram Gradient Boosting, MLP, Autoencoder), méta-classifieur de régression logistique ; comparaison et analyse des erreurs complémentaires.
- Deux voies d'inférence passives RF et stacking, analyse HGB de fenêtres TCP, corroboration explicite, événements de signatures conservés séparément.
- SHAP, contrôle de robustesse non adaptatif, mini-expérience Keras.
- Deux agents Q-learning : couverture des catégories historiques et aide au triage simulé ; deux playbooks SOAR avec validation humaine.
- Validation sur captures de laboratoire autorisé et interface Flask de consultation des preuves.

## Résultats mesurés

| Expérience | F1 attaque | FP | FN |
|---|---:|---:|---:|
| HGB recherche (47 variables, test final) | 99,9903 % | 5 | 1 |
| Random Forest réseau (7 variables, test final) | 99,8631 % | 59 | 26 |
| Stacking hybride réseau (7 variables, comparaison supplémentaire sur le même test) | 99,8373 % | 65 | 36 |
| HGB contextuel (fenêtres TCP historiques, autre unité d'analyse) | 98,9783 % | 22 | 35 |

Sources : [test indépendant](results/final_test/binary_metrics.csv), [comparaison duale](results/nids_dual_deployment/comparison_metrics.csv), [contexte](results/context_deployment/context_metrics.csv).

![Benchmark initial](captures/D17_Benchmark_Initial.png)

![Complémentarité des erreurs](captures/D19_Complementarite_Erreurs.png)

Le RF reste la référence opérationnelle ; le stacking est un comparateur, pas un gain artificiellement annoncé. Sur les 25 faux négatifs RF en validation, les autres modèles de base en signalent collectivement 23 ; leur combinaison ne récupère pas automatiquement ces erreurs. L'Autoencoder seul présente beaucoup de faux positifs avec sept variables.

### Validation réseau

| Scénario | Flux | RF | Stacking | HGB contextuel | Corroboration | Décision |
|---|---:|---|---|---|---|---|
| HTTP normal | 12 | Non signalé | Non signalé | Revue | Non | Revue seule |
| Reconnaissance TCP contrôlée | 21 | Non signalé | Non signalé | Revue | Oui | Alerte candidate |

Deux sessions distinctes correctement séparées au niveau de l'alerte corroborée, et non un taux universel de détection. Les huit contrôles de laboratoire couvrent 39 flux, dont HTTP, DNS et reconnaissance ; seuls les contrôles de reconnaissance représentent une activité de reconnaissance. Les refus HTTP fictifs ne sont pas des compromissions. Voir [résultats de sessions](results/final_lab_validation01/final_sessions.csv), [suite multi-protocole](results/live_suite01/suite_summary.csv).

### Apprentissage par renforcement

Le planificateur couvre 10/10 catégories en simulation (égal à la stratégie gloutonne) contre 6,46/10 en moyenne pour l'aléatoire. Le rejeu d'un échantillon historique de 936 flux n'est pas une attaque réelle.
Le deuxième agent réduit les incidents synthétiques ignorés de 26,55 % à 2,16 %, au prix de plus d'analyses et d'une récompense moyenne légèrement inférieure à celle de la règle. [Comparaison](results/triage_v3/metrics.csv).

## Démarrage rapide : consulter les preuves sans VM ni entraînement

Python 3.12 recommandé. Depuis la racine du clone :

```powershell
python -m pip install -r requirements-web.txt
python scripts/restore_evidence.py
python scripts/test_v3_local.py
python -m webapp
```

Ouvrir http://127.0.0.1:8765. L'interface lit les résultats agrégés déjà mesurés ; les scores individuels et adresses ne sont pas distribués dans le dépôt public ; seules les décisions simulées ajoutent des entrées au journal local. Aucun IPS, aucun contrôle de machines distantes. Le script de restauration copie uniquement les répertoires absents dans `artifacts/`. Pour refaire l'entraînement, utiliser **un clone distinct sans restauration**.

![Dossier de reconnaissance, interface locale](captures/C031_AEGIS_AI_SOC_Final_Dashboard.png)

## Refaire le projet de A à Z

Le dossier **[steps/](steps/README.md)** contient les commandes, les lieux d'exécution, les figures, les tests attendus et les solutions aux difficultés rencontrées. Les figures publiables sont conservées sous leur nom original ; les preuves détaillées du réseau restent locales.

| Ressource | Contenu |
|---|---|
| [Étapes de réalisation](steps/README.md) | Guide complet, de la collecte à l'évaluation |
| [Documents](reports/README.md) | Statut des livrables académiques |
| [Contrat des variables](docs/NIDS_FEATURE_CONTRACT.md) | Correspondance EVE / NetFlow et limites |
| [Journal scientifique](docs/EXPERIMENT_LOG.md) | Historique des expériences |
| [Discussion des résultats](steps/07-resultats-limites.md) | Comparaison, échecs, corrections et limites |
| [Sources du dataset](docs/DATASETS.md) | Lien et provenance de l'archive |
| [Résultats](results/README.md) | CSV/JSON de référence, sans données brutes |

## Organisation

```text
aegis/       pipeline Python, modèles, inférence, RL et SOAR
scripts/     reproduction, export, capture passive, audit, rapports
tests/       tests unitaires et fonctionnels
webapp/      application web Flask locale
steps/       guide de réalisation et tests illustré
docs/        décisions techniques et contrats
captures/    diagrammes, courbes, captures de résultats
results/     instantané des preuves et métriques mesurées
reports/     note sur les documents académiques
data/raw/    archive officielle à télécharger (non versionnée)
artifacts/   sorties générées localement (non versionnées)
```

Les identifiants de modules et noms historiques sont conservés pour que les commandes, sources LaTeX et preuves restent compatibles. Aucun dataset brut, poids de modèle, PCAP, clé SSH, journal personnel, prédiction individuelle ni adresse de flux réelle n'est inclus. Les PDF complets et captures contenant ces informations restent locaux. Les modèles sont reconstruits depuis les sources. Ne charger que ses propres modèles sérialisés de confiance.

**Cadre :** expérimentation pédagogique, réseau privé explicitement autorisé, analyse de PCAP hors ligne, aucun blocage automatique. Les performances historiques très élevées ne prouvent pas la généralisation ; l'équivalence complète des compteurs NetFlow/EVE n'est pas démontrée.

**Équipe — EMSI :** Yassine Razoki, Walid Rhazouani, Nabil Lemzabi, Malak Lashab. Encadrement : Dr Chaymae Taib.
