# 02 — Benchmark et choix des modèles

À effectuer sur le poste de travail après la préparation de l'étape 01. Toutes les comparaisons de développement se font sur la validation, pas sur le test final.

```powershell
docker compose run --rm deep benchmark --prepared artifacts/prepared --out artifacts/benchmark_validation --evaluation-split validation --max-train 200000
docker compose run --rm deep advanced --prepared artifacts/prepared --out artifacts/advanced_validation --max-train 200000
docker compose run --rm deep deep --prepared artifacts/prepared --out artifacts/deep_validation --max-train 200000 --epochs 12
docker compose run --rm deep study --prepared artifacts/prepared --out artifacts/study --max-train 5000
docker compose run --rm deep diagnose --prepared artifacts/prepared --out artifacts/diagnostics --max-train 200000
```

| Algorithme | Principe et rôle |
|---|---|
| Régression logistique | Modèle linéaire probabiliste, référence simple |
| Arbre de décision | Séparations successives de variables, modèle interprétable |
| Random Forest | Votes d'arbres construits avec aléa, référence déployée |
| HGB | Arbres séquentiels corrigeant les erreurs précédentes, histogrammes |
| Isolation Forest | Isolement de points atypiques |
| K-means | Distance aux centres de groupes appris sur le normal |
| DBSCAN | Clusters de densité et observations isolées (étude exploratoire PCA) |
| SVM | Frontières de séparation et noyaux, étude CV |
| MLP | Réseau de neurones supervisé, apprend des interactions non linéaires |
| Autoencoder | Reconstruction du normal ; erreur de reconstruction comme anomalie |

![Benchmark initial](../captures/D17_Benchmark_Initial.png)

Le benchmark à 47 variables compare les candidats. DBSCAN et SVM sont étudiés dans des conditions distinctes, ne pas comparer directement leurs résultats CV aux scores complets. Voir [études](../results/study/) et [benchmark](../results/benchmark_validation/).

![Entraînement profond](../captures/C003_DeepLearning_Training.png)

![Courbe MLP](../captures/mlp_learning_curves.png)

![Courbe autoencoder](../captures/autoencoder_learning_curves.png)

L'ablation des variables mesure la sensibilité à la réduction de l'entrée. Les sept variables candidates NIDS permettent un pont avec EVE, mais la sémantique des octets doit être vérifiée.

![Ablation](../captures/feature_ablation.png)

**Contrôle :** consulter les CSV de validation et les courbes, ne pas retenir uniquement le modèle ayant la meilleure accuracy. [Résultats deep](../results/deep_validation/binary_metrics.csv), [ablation](../results/diagnostics/feature_ablation.csv).
