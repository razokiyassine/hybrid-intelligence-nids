# 03 — Stacking hybride, test final et interprétabilité

## Entraîner les ensembles et figer la sélection

```powershell
docker compose run --rm deep ensemble --prepared artifacts/prepared --out artifacts/ensemble_full --feature-set full
docker compose run --rm deep ensemble --prepared artifacts/prepared --out artifacts/ensemble_nids --feature-set nids
docker compose run --rm deep freeze --full artifacts/ensemble_full --nids artifacts/ensemble_nids --out artifacts/frozen_selection
docker compose run --rm deep final-test --prepared artifacts/prepared --frozen artifacts/frozen_selection --out artifacts/final_test
docker compose run --rm deep explain --prepared artifacts/prepared --frozen artifacts/frozen_selection --out artifacts/explainability
docker compose run --rm deep export-dual --prepared artifacts/prepared --frozen artifacts/frozen_selection --final artifacts/final_test --out artifacts/nids_dual_deployment
docker compose run --rm --entrypoint python deep -m aegis.model_diversity --prepared artifacts/prepared --bundle artifacts/nids_dual_deployment --ensemble artifacts/ensemble_nids --out artifacts/diversity_v3
```

Ensemble : 500 000 observations base, 150 000 meta au maximum, sous-partitions chronologiques disjointes ; modèle et seuil sélectionnés sur validation. Le test ne sert pas à ajuster les paramètres.

![Entraînement stacking](../captures/D05_Stacking_Entrainement.png)

![Inférence](../captures/D06_Stacking_Inference.png)

Le méta-modèle applique StandardScaler puis régression logistique aux quatre scores RF, HGB, MLP et erreur de reconstruction de l'AE. Il apprend un arbitrage ; il ne s'agit pas d'un vote majoritaire. Le RF est retenu comme référence réseau, le stacking complet est maintenu à titre comparatif. Le test du stacking complet est une comparaison supplémentaire sur le test déjà consulté, pas une nouvelle sélection indépendante.

![Comparaison réseau](../captures/D18_Selection_Stacking_NIDS.png)

![Test indépendant](../captures/C008_Final_Independent_Test.png)

![Diversité](../captures/D19_Complementarite_Erreurs.png)

La validation trouve 25 faux négatifs RF, dont 23 signalés par au moins un autre modèle de base ; 2 sont communs aux quatre. Cela justifie l'étude de complémentarité, sans démontrer que le stacking améliore les performances. [CSV diversité](../results/diversity_v3/rf_relative.csv).

## Explicabilité

![SHAP réseau](../captures/nids_shap_beeswarm.png)

SHAP décompose l'influence des variables sur les scores de modèles d'arbres. Il explique le modèle, pas la causalité d'une intrusion. [Rapports du test](../results/final_test/), [coefficients meta](../results/explainability/nids_meta_coefficients.csv).
