"""Additional validation-only baselines and common evaluation utilities."""
from pathlib import Path
import time
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.cluster import MiniBatchKMeans
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score, classification_report,
                             f1_score, precision_recall_curve, roc_curve)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .benchmark import binary_metrics, choose_threshold
from .common import load_prepared, new_output, sample_train, versions, write_json
from .eda import save


def scaled():
    return make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler())


def record_binary(out, name, y, scores, fit_seconds, inference_seconds):
    threshold, reason = choose_threshold(y, scores)
    pred = (scores >= threshold).astype(int)
    row = dict(model=name, **binary_metrics(y, pred, scores), threshold=threshold,
               fit_seconds=fit_seconds, inference_ms_per_flow=inference_seconds*1000/len(y))
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ConfusionMatrixDisplay.from_predictions(y, pred, labels=[0, 1], display_labels=["Normal", "Attack"], ax=ax, cmap="Blues", colorbar=False)
    ax.set_title(f"{name} - validation"); save(fig, out / f"confusion_{name}.png")
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.5))
    fpr, tpr, _ = roc_curve(y, scores)
    p, r, _ = precision_recall_curve(y, scores)
    axs[0].plot(fpr, tpr); axs[0].plot([0, 1], [0, 1], "--", color="gray")
    axs[0].set(xlabel="FPR", ylabel="Recall", title=f"ROC AUC={row['roc_auc']:.3f}")
    axs[1].plot(r, p); axs[1].axhline(np.mean(y), ls="--", color="gray")
    axs[1].set(xlabel="Recall", ylabel="Precision", title=f"AP={row['average_precision']:.3f}")
    save(fig, out / f"curves_{name}.png")
    return row, {"threshold": threshold, "selection": reason}


def record_multi(out, name, y, pred, fit_seconds):
    labels = sorted(set(y) | set(pred))
    row = dict(model=name, accuracy=accuracy_score(y, pred),
               f1_macro=f1_score(y, pred, labels=labels, average="macro", zero_division=0),
               f1_weighted=f1_score(y, pred, average="weighted", zero_division=0), fit_seconds=fit_seconds)
    report = classification_report(y, pred, labels=labels, zero_division=0, output_dict=True)
    write_json(out / f"multiclass_report_{name}.json", report)
    fig, ax = plt.subplots(figsize=(9, 8)); ConfusionMatrixDisplay.from_predictions(y, pred, labels=labels, normalize="true", values_format=".2f", cmap="Blues", ax=ax, xticks_rotation=45)
    ax.set_title(f"{name} - validation, recall by class"); save(fig, out / f"multiclass_confusion_{name}.png")
    return row


def run_advanced(prepared: Path, out: Path, seed: int, max_train: int):
    manifest, features, frames = load_prepared(prepared)
    train = sample_train(frames["train"], max_train, seed)
    val = frames["validation"]
    out = new_output(out); models = out / "models"; models.mkdir()
    x, v = train[features], val[features]
    y = val.label.to_numpy(); rows, multi, thresholds = [], [], {}
    # HistGB handles NaNs itself; no random early stopping split inside training.
    for task, label in [("binary", "label"), ("multiclass", "family")]:
        print(f"Histogram Gradient Boosting: {task}", flush=True)
        model = HistGradientBoostingClassifier(max_iter=80, max_leaf_nodes=31, learning_rate=.1,
                                               class_weight="balanced", early_stopping=False, random_state=seed)
        t = time.perf_counter(); model.fit(x, train[label]); fit = time.perf_counter()-t
        joblib.dump(model, models / f"hist_gradient_{task}.joblib")
        t = time.perf_counter()
        if task == "binary":
            scores = model.predict_proba(v)[:, list(model.classes_).index(1)]
            row, threshold = record_binary(out, "hist_gradient", y, scores, fit, time.perf_counter()-t)
            rows.append(row); thresholds["hist_gradient"] = threshold
        else:
            multi.append(record_multi(out, "hist_gradient", val.family.to_numpy(), model.predict(v), fit))
    print("MiniBatch K-means: normal-only distance baseline", flush=True)
    normal = x.loc[train.label == 0]
    k = min(12, len(normal)); t = time.perf_counter()
    model = make_pipeline(scaled(), MiniBatchKMeans(n_clusters=k, batch_size=1024, n_init=3, random_state=seed))
    model.fit(normal); fit = time.perf_counter()-t
    t = time.perf_counter(); scores = model.transform(v).min(axis=1); elapsed = time.perf_counter()-t
    row, threshold = record_binary(out, "kmeans_distance", y, scores, fit, elapsed)
    rows.append(row); thresholds["kmeans_distance"] = threshold
    joblib.dump(model, models / "kmeans_distance.joblib")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for i, name in [(0,"Normal"),(1,"Attack")]:
        ax.hist(np.log1p(scores[y==i]), bins=45, density=True, alpha=.45, label=name)
    ax.axvline(np.log1p(threshold["threshold"]), ls="--", color="black", label="Validation threshold")
    ax.set(xlabel="log(1 + distance to nearest centroid)", ylabel="Density", title="K-means anomaly scores"); ax.legend()
    save(fig, out / "kmeans_distance_distribution.png")
    pd.DataFrame(rows).to_csv(out / "binary_metrics.csv", index=False)
    pd.DataFrame(multi).to_csv(out / "multiclass_metrics.csv", index=False)
    write_json(out / "thresholds.json", thresholds)
    write_json(out / "manifest.json", dict(dataset=manifest["dataset"], source_sha256=manifest["source_sha256"], features=features,
        seed=seed, train_rows=len(train), validation_rows=len(val), evaluation_split="validation", threshold_selection="validation_only",
        test_used_for_evaluation=False, kmeans_clusters=k, kmeans_training="normal_only", versions=versions()))
    print(pd.DataFrame(rows)[["model","accuracy","f1_attack","recall_attack","fpr"]].to_string(index=False), flush=True)
