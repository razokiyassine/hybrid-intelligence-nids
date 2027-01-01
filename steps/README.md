# Étapes de réalisation et de validation

Guide de reproduction organisé dans l'ordre de dépendance. Les commandes sont prévues pour **un nouveau clone**, sans répertoires de résultats existants. Pour seulement consulter les preuves historiques, utiliser le démarrage rapide du README. Les captures ci-dessous sont celles de l'expérience originale et ne prétendent pas montrer un nouveau test effectué aujourd'hui.

| Étape | But | Preuve principale |
|---|---|---|
| [01 — Données et préparation](01-donnees.md) | Schéma, audit, séparation temporelle, EDA | [Pipeline](../captures/D02_Pipeline_Dataset.png) |
| [02 — Benchmark et sélection](02-modeles.md) | ML, clustering, MLP, AE, ablation | [Benchmark](../captures/D17_Benchmark_Initial.png) |
| [03 — Stacking et évaluation](03-stacking.md) | Base/meta, validation, test, SHAP, diversité | [Stacking](../captures/D05_Stacking_Entrainement.png) |
| [04 — Intégration Suricata](04-integration.md) | Export, parité, EVE, contexte | [Parité](../captures/C014_Hybrid_Deployment_Parity.png) |
| [05 — Tests de laboratoire](05-validation.md) | Capture passive, protocole, rapports | [Validation finale](../captures/D12_Validation_Sessions_Reseau.png) |
| [06 — RL, SOAR, robustesse](06-extensions.md) | Couverture, triage, décisions, Keras | [Triage](../captures/D13_Triage_Q_Learning.png) |
| [07 — Bilan et problèmes](07-resultats-limites.md) | Tableau comparatif, problèmes et corrections | [Comparaison](../captures/D18_Selection_Stacking_NIDS.png) |

## Règles communes

- Exécuter uniquement sur un environnement autorisé. Le capteur est passif et ne bloque rien.
- Garder les résultats propres à chaque expérience ; les sorties existantes ne sont jamais à écraser.
- Les métriques historiques sont dans `results/` (référence), les nouvelles exécutions dans `artifacts/`.
- Les clés et données brutes ne sont pas distribuées. L'archive officielle doit être récupérée séparément.
- Une capture d'écran est une preuve visuelle, le CSV/JSON associé est la référence numérique.
- Pour reproduire les preuves, conserver la version des dépendances, le hash du dataset, les commandes, les labels de scénario et les sorties du test.
