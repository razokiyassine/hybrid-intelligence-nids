# 01 — Audit, préparation et analyse exploratoire

## Prérequis (poste de travail)

Git, Python 3.12, Docker avec Compose v2, mode conteneurs Linux. L'expérience originale a utilisé le CPU (PyTorch et TensorFlow CPU). Prévoir plusieurs Go de RAM et plusieurs dizaines de Go de disque selon les images, les données et les modèles. Les durées varient avec le matériel.

```powershell
git clone https://github.com/razokiyassine/hybrid-intelligence-nids.git
cd hybrid-intelligence-nids
docker compose build deep
docker compose run --rm --entrypoint python deep -m pytest -q
```

Télécharger NF-UNSW-NB15-v3 depuis [la source universitaire](../docs/DATASETS.md), placer une seule archive compatible dans `data/raw/`. Vérifier l'empreinte originale documentée : `6d51554df43e324ba8d68fc31a02a83d860ba0a3a93d63320a4a6fc314c9cdfd`. Une autre version nécessite une nouvelle évaluation.

```powershell
Get-FileHash .\data\raw\*.zip -Algorithm SHA256
docker compose run --rm deep audit --input auto --out artifacts/raw_audit
docker compose run --rm deep temporal-audit --input auto --out artifacts/temporal_audit
docker compose run --rm deep raw-figures --audit artifacts/raw_audit
docker compose run --rm deep prepare --input auto --out artifacts/prepared
docker compose run --rm deep eda --prepared artifacts/prepared --out artifacts/eda
```

**Pourquoi ?** Contrôler les valeurs, les labels, la chronologie et les doublons. Retirer les identifiants et timestamps absolus des entrées des classifieurs ; garder les groupes pour la purge. Les transformations du modèle apprennent sur le train. La séparation initiale 70/15/15 est ajustée après nettoyage.

| Partition | Flux préparés |
|---|---:|
| Apprentissage | 1 632 823 |
| Validation | 345 229 |
| Test | 348 144 |
| Total | 2 326 196 |

Le corpus brut comporte 2 365 424 flux, dont 127 693 attaques. Le déséquilibre impose de compléter l'accuracy par F1, rappel, FP/FN et F1 macro des familles. Les partitions temporelles contiennent les dix catégories.

![Pipeline de données](../captures/D02_Pipeline_Dataset.png)

![Distribution des classes](../captures/01_class_distribution.png)

![PCA 2D](../captures/07_pca_2d.png)

La PCA est une visualisation des projections des variables standardisées, pas une preuve de séparabilité parfaite. Les résultats d'audit sont consultables dans [raw_audit](../results/raw_audit/), [temporal_audit](../results/temporal_audit/) et [manifest préparé](../results/prepared/manifest.json).

**Point de contrôle :** les trois Parquet et le manifeste doivent exister ; ne pas entraîner le modèle tant que l'audit n'est pas cohérent.
