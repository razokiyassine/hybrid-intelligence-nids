"""TP-style experiments on train/validation only; no test-driven tuning."""
from __future__ import annotations

from pathlib import Path
import time
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.cluster import KMeans, DBSCAN
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import (f1_score, recall_score, precision_score, silhouette_score, mean_absolute_error,
                             mean_squared_error, r2_score)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier, plot_tree
from .common import load_prepared, new_output, sample_train, versions, write_json
from .eda import save


def _scaled():
    return make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler())


def _windows(frame: pd.DataFrame) -> pd.DataFrame:
    """Predict the next adjacent 60-second window, never use current target bytes as input."""
    f = frame[["flow_end_ms", "IN_BYTES", "OUT_BYTES", "IN_PKTS", "OUT_PKTS", "label"]].dropna().copy()
    f["window"] = f.flow_end_ms // 60_000
    f["bytes"] = f.IN_BYTES + f.OUT_BYTES
    f["packets"] = f.IN_PKTS + f.OUT_PKTS
    w = f.groupby("window").agg(bytes=("bytes", "sum"), packets=("packets", "sum"),
                                flows=("label", "size"), attack=("label", "max"))
    w["previous_window"] = w.index.to_series().shift(1)
    for c in ("bytes", "packets", "flows", "attack"):
        w[f"previous_{c}"] = w[c].shift(1)
    return w.loc[(w.index.to_series() - w.previous_window) == 1].dropna()


def regression_study(train, val, out):
    a, b = _windows(train), _windows(val)
    a = a.loc[(a.attack == 0) & (a.previous_attack == 0)]
    inputs = ["previous_bytes", "previous_packets", "previous_flows"]
    if len(a) < 10 or len(b) < 2:
        return {"status": "insufficient_adjacent_normal_train_or_validation_windows", "train": len(a), "validation": len(b)}
    model = LinearRegression().fit(a[inputs], a.bytes)
    pred = np.maximum(0, model.predict(b[inputs]))
    naive = b.previous_bytes.to_numpy()
    residual = b.bytes.to_numpy() - pred
    result = b[["bytes", "attack"]].copy()
    result["prediction"] = pred; result["residual"] = residual
    result.to_csv(out / "regression_validation_predictions.csv")
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.scatter(b.bytes, pred, s=10, alpha=.6)
    lo, hi = float(min(b.bytes.min(), pred.min())), float(max(b.bytes.max(), pred.max()))
    ax.plot([lo, hi], [lo, hi], "--", color="gray")
    ax.set(xlabel="Octets observés", ylabel="Octets prédits", title="Régression — fenêtres adjacentes de validation")
    save(fig, out / "regression_actual_vs_predicted.png")
    fig, ax = plt.subplots(figsize=(9, 4.5)); ax.hist(residual, bins=35)
    ax.set(xlabel="Résidu (octets)", ylabel="Nombre de fenêtres", title="Distribution des résidus de validation")
    save(fig, out / "regression_residuals.png")
    fig, ax = plt.subplots(figsize=(12, 4.5))
    first = min(200, len(result)); ax.plot(result.bytes.iloc[:first].to_numpy(), label="observé")
    ax.plot(pred[:first], label="prédit")
    ax.set(xlabel="Fenêtres adjacentes conservées (ordre temporel)", ylabel="Octets", title="Prévision d'une fenêtre future")
    ax.legend(); save(fig, out / "regression_timeline.png")
    def metrics(p):
        return {"mae": float(mean_absolute_error(b.bytes, p)), "mse": float(mean_squared_error(b.bytes, p)),
                "r2": float(r2_score(b.bytes, p))}
    return {"status": "ok", "train_windows": len(a), "validation_windows": len(b), "model": metrics(pred), "persistence_baseline": metrics(naive),
            "inputs": inputs, "coefficients": model.coef_.tolist(), "intercept": float(model.intercept_), "target": "next_window_bytes"}


def cv_study(train, features, seed, out):
    x, y, groups = train[features], train.label.to_numpy(), train.group_id.to_numpy()
    splitter = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=seed)
    folds = list(splitter.split(x, y, groups))
    if any(len(np.unique(y[a])) < 2 or len(np.unique(y[b])) < 2 for a, b in folds):
        return {"status": "insufficient_class_coverage_in_group_cv"}
    configs = []
    for criterion in ("gini", "entropy"):
        for depth in (5, 12, None):
            configs.append(("decision_tree", f"{criterion};depth={depth}", make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                DecisionTreeClassifier(criterion=criterion, max_depth=depth, class_weight="balanced", random_state=seed))))
    for n in (30, 60, 120):
        for criterion in ("gini", "entropy"):
            configs.append(("random_forest", f"{criterion};n={n}", make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                RandomForestClassifier(n_estimators=n, criterion=criterion, min_samples_leaf=2, max_depth=18, n_jobs=2,
                                       oob_score=True, class_weight="balanced_subsample", random_state=seed))))
    for c in (.1, 1, 10):
        for gamma in ("scale", .01, .1):
            configs.append(("svm_rbf", f"C={c};gamma={gamma}", make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                StandardScaler(), SVC(kernel="rbf", C=c, gamma=gamma, class_weight="balanced", cache_size=512))))
    for c in (.1, 1, 10):
        configs.append(("svm_linear", f"C={c}", make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
            StandardScaler(), SVC(kernel="linear", C=c, class_weight="balanced", cache_size=512))))
    for degree in (2, 3, 4):
        configs.append(("svm_poly", f"degree={degree}", make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
            StandardScaler(), SVC(kernel="poly", degree=degree, C=1, class_weight="balanced", cache_size=512))))
    rows = []
    from sklearn.base import clone
    for family, config, model in configs:
        scores, train_scores, recalls, oob, times = [], [], [], [], []
        print(f"CV: {family} {config}", flush=True)
        for a, b in folds:
            fitted = clone(model); begin = time.perf_counter()
            fitted.fit(x.iloc[a], y[a]); times.append(time.perf_counter()-begin)
            scores.append(f1_score(y[b], fitted.predict(x.iloc[b]), zero_division=0))
            train_scores.append(f1_score(y[a], fitted.predict(x.iloc[a]), zero_division=0))
            recalls.append(recall_score(y[b], fitted.predict(x.iloc[b]), zero_division=0))
            if family == "random_forest": oob.append(fitted[-1].oob_score_)
        rows.append({"model": family, "config": config, "f1_cv_mean": float(np.mean(scores)),
                     "f1_cv_std": float(np.std(scores)), "f1_train_mean": float(np.mean(train_scores)),
                     "recall_cv_mean": float(np.mean(recalls)), "fit_seconds_mean": float(np.mean(times)),
                     "oob_accuracy_mean": float(np.mean(oob)) if oob else None})
    table = pd.DataFrame(rows); table.to_csv(out / "hyperparameter_cv.csv", index=False)
    for family, subset in table.groupby("model"):
        fig, ax = plt.subplots(figsize=(max(7, len(subset)*.7), 5))
        xx = np.arange(len(subset)); ax.plot(xx, subset.f1_train_mean, "o-", label="train")
        ax.errorbar(xx, subset.f1_cv_mean, yerr=subset.f1_cv_std, fmt="o-", label="CV moyenne ± écart-type")
        ax.set_xticks(xx, subset.config, rotation=45, ha="right", fontsize=8); ax.set_ylim(0, 1.05)
        ax.set(ylabel="F1 attaque", title=f"{family} — étude sur train (CV groupée)")
        ax.legend(); save(fig, out / f"cv_{family}.png")
    forest = table[table.model == "random_forest"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for c in ("gini", "entropy"):
        sub = forest[forest.config.str.startswith(c)]
        n = sub.config.str.extract(r"n=(\d+)")[0].astype(int)
        ax.plot(n, sub.oob_accuracy_mean, "o-", label=c)
    ax.set(xlabel="Nombre d'arbres", ylabel="Accuracy OOB", title="Random Forest — moyenne OOB par configuration")
    ax.legend(); save(fig, out / "random_forest_oob.png")
    tree = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), DecisionTreeClassifier(max_depth=3, class_weight="balanced", random_state=seed)).fit(x, y)
    fig, ax = plt.subplots(figsize=(15, 7.5)); plot_tree(tree[-1], feature_names=features, class_names=["normal", "attaque"], filled=True, ax=ax, fontsize=7)
    ax.set_title("Arbre d'explication (profondeur 3) ajusté sur train"); save(fig, out / "decision_tree_structure.png")
    return {"status": "ok", "configurations": len(rows), "folds": 3, "train_rows": len(train),
            "best_by_family": table.loc[table.groupby("model").f1_cv_mean.idxmax(), ["model", "config", "f1_cv_mean"]].to_dict("records")}


def clustering_study(train, features, seed, out):
    sampled = train.sample(n=min(len(train), 3000), random_state=seed)
    x = _scaled().fit_transform(sampled[features])
    pca = PCA(n_components=2, random_state=seed).fit(x)
    z = pca.transform(x)
    rows = []
    for k in range(2, min(9, len(x))):
        model = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(x)
        sil = silhouette_score(x, model.labels_, sample_size=min(len(x), 2000), random_state=seed) if 1 < len(set(model.labels_)) < len(x) else np.nan
        rows.append({"k": k, "inertia": model.inertia_, "silhouette": sil})
    tab = pd.DataFrame(rows)
    tab.to_csv(out / "kmeans_study.csv", index=False)
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.5))
    axs[0].plot(tab.k, tab.inertia, "o-"); axs[0].set(xlabel="K", ylabel="Inertie", title="Méthode du coude")
    axs[1].plot(tab.k, tab.silhouette, "o-"); axs[1].set(xlabel="K", ylabel="Silhouette", title="Score de silhouette")
    save(fig, out / "kmeans_elbow_silhouette.png")
    if tab.silhouette.notna().any():
        best = int(tab.loc[tab.silhouette.idxmax(), "k"])
        cluster = KMeans(n_clusters=best, n_init=10, random_state=seed).fit_predict(x)
        fig, ax = plt.subplots(figsize=(7, 5.5)); ax.scatter(z[:, 0], z[:, 1], c=cluster, s=8, cmap="tab10", alpha=.5)
        ax.set(xlabel="PC1", ylabel="PC2", title=f"K-Means K={best} — projection PCA (train)"); save(fig, out / "kmeans_clusters.png")
    db_rows = []
    fig, axs = plt.subplots(2, 3, figsize=(12, 8))
    # DBSCAN is an exploratory 2D density study on PCA projection, not an attack classifier.
    for ax, (eps, minimum) in zip(axs.flat, [(e, m) for m in (4, 8) for e in (.2, .5, 1.0)]):
        labels = DBSCAN(eps=eps, min_samples=minimum).fit_predict(z)
        core = labels != -1; clusters = len(set(labels[core]))
        sil = silhouette_score(z[core], labels[core], sample_size=min(int(core.sum()), 1000), random_state=seed) if 1 < clusters < int(core.sum()) else np.nan
        db_rows.append({"eps": eps, "min_samples": minimum, "clusters": clusters,
                        "noise_fraction": float(np.mean(~core)), "silhouette_assigned_only": sil})
        ax.scatter(z[:, 0], z[:, 1], c=np.where(labels == -1, -1, labels), cmap="tab10", s=6, alpha=.6)
        ax.set_title(f"eps={eps}, min={minimum}, bruit={np.mean(~core):.1%}", fontsize=9)
    save(fig, out / "dbscan_parameter_grid.png")
    pd.DataFrame(db_rows).to_csv(out / "dbscan_study.csv", index=False)
    return {"sample_rows": len(sampled), "dbscan_space": "2D PCA exploratory", "noise_is_not_attack": True}


def isolation_study(train, val, features, seed, out):
    normal = train.loc[train.label == 0]
    transform = _scaled().fit(normal[features])
    x_normal, x_val = transform.transform(normal[features]), transform.transform(val[features])
    pca = PCA(n_components=.90, random_state=seed).fit(x_normal)
    rows = []
    for name, a, b in [("raw", x_normal, x_val), ("pca90", pca.transform(x_normal), pca.transform(x_val))]:
        model = IsolationForest(n_estimators=100, contamination="auto", n_jobs=2, random_state=seed).fit(a)
        clean_scores, scores = -model.score_samples(a), -model.score_samples(b)
        for contamination in (.01, .03, .05, .10):
            threshold = float(np.quantile(clean_scores, 1-contamination))
            pred = (scores >= threshold).astype(int)
            rows.append({"space": name, "components": a.shape[1], "contamination_target_train": contamination,
                         "threshold": threshold, "precision": precision_score(val.label, pred, zero_division=0),
                         "recall": recall_score(val.label, pred, zero_division=0), "f1": f1_score(val.label, pred, zero_division=0),
                         "alerts": int(pred.sum())})
    tab = pd.DataFrame(rows); tab.to_csv(out / "isolation_contamination_pca.csv", index=False)
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.5))
    for ax, (space, sub) in zip(axs, tab.groupby("space")):
        for metric in ["precision", "recall", "f1"]:
            ax.plot(sub.contamination_target_train, sub[metric], "o-", label=metric)
        ax.set(xlabel="Contamination cible sur train normal", ylabel="Score validation", title=space, ylim=(0,1.05)); ax.legend()
    save(fig, out / "isolation_contamination_pca.png")
    return {"train_normal": len(normal), "validation": len(val), "pca_components": int(pca.n_components_)}


def run_study(prepared: Path, out: Path, seed: int, max_train: int):
    manifest, features, frames = load_prepared(prepared)
    out = new_output(out)
    if max_train < 100 or max_train > 30_000:
        raise ValueError("Étude : choisir --max-train entre 100 et 30000 pour limiter le coût des kernels SVM.")
    train = sample_train(frames["train"], max_train, seed)
    val = frames["validation"].sample(n=min(50_000, len(frames["validation"])), random_state=seed)
    # Use full time-ordered partitions for the regression windows, separate from random ML sample.
    result = {"regression": regression_study(frames["train"], frames["validation"], out),
              "cv": cv_study(train, features, seed, out),
              "clustering": clustering_study(train, features, seed, out),
              "isolation": isolation_study(train, val, features, seed, out)}
    write_json(out / "manifest.json", {"dataset": manifest["dataset"], "source_sha256": manifest["source_sha256"],
               "features": features, "seed": seed, "sample_train_rows": len(train), "sample_validation_rows": len(val),
               "test_used_for_tuning": False, "experiments": result, "versions": versions()})
    print(f"Études TP : {out}", flush=True)
