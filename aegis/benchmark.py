"""Reproducible benchmark: binary thresholds chosen exclusively on validation."""
from __future__ import annotations

import time
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier, IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
                             roc_auc_score, average_precision_score, confusion_matrix,
                             classification_report, precision_recall_curve, roc_curve,
                             ConfusionMatrixDisplay)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from .common import load_prepared, new_output, sample_train, versions, write_json
from .eda import save


def choose_threshold(y, scores, fallback: float = .5) -> tuple[float, str]:
    if len(np.unique(y)) < 2:
        return float(fallback), "fallback: validation mono-classe"
    precision, recall, thresholds = precision_recall_curve(y, scores)
    if len(thresholds) == 0:
        return float(fallback), "fallback: aucun seuil"
    f1 = np.divide(2 * precision[:-1] * recall[:-1], precision[:-1] + recall[:-1],
                   out=np.zeros_like(thresholds, dtype=float), where=(precision[:-1] + recall[:-1]) > 0)
    # Ties favor the highest threshold, reducing alerts without reducing validation F1.
    best = np.flatnonzero(np.isclose(f1, f1.max(), rtol=0, atol=1e-12))[-1]
    return float(thresholds[best]), "validation_max_f1"


def binary_metrics(y, pred, scores) -> dict:
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    both = len(np.unique(y)) == 2
    return {"accuracy": float(accuracy_score(y, pred)), "precision_attack": float(precision_score(y, pred, zero_division=0)),
            "recall_attack": float(recall_score(y, pred, zero_division=0)),
            "f1_attack": float(f1_score(y, pred, zero_division=0)),
            "f1_macro": float(f1_score(y, pred, labels=[0, 1], average="macro", zero_division=0)),
            "roc_auc": float(roc_auc_score(y, scores)) if both else None,
            "average_precision": float(average_precision_score(y, scores)) if both else None,
            "fpr": float(fp/(fp+tn)) if fp+tn else None, "fnr": float(fn/(fn+tp)) if fn+tp else None,
            "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}


def supervised(seed: int):
    return {
        "logistic": make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(),
                                  LogisticRegression(max_iter=500, class_weight="balanced", random_state=seed)),
        "decision_tree": make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                       DecisionTreeClassifier(max_depth=16, min_samples_leaf=4, class_weight="balanced", random_state=seed)),
        "random_forest": make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                      RandomForestClassifier(n_estimators=120, max_depth=22, min_samples_leaf=2,
                                                             class_weight="balanced_subsample", n_jobs=2, oob_score=True, random_state=seed)),
    }


def binary_scores(model, x, name: str):
    if name == "isolation_forest":
        return -model.score_samples(x)
    return model.predict_proba(x)[:, list(model.classes_).index(1)]


def run_benchmark(prepared: Path, out: Path, seed: int = 42, max_train: int = 200_000, evaluation_split: str = "test"):
    manifest, features, frames = load_prepared(prepared)
    train = sample_train(frames["train"], max_train, seed)
    if evaluation_split not in {"validation", "test"}:
        raise ValueError("evaluation_split doit etre validation ou test")
    val, evaluation = frames["validation"], frames[evaluation_split]
    eval_title = "validation (selection)" if evaluation_split == "validation" else "test independant"
    if train.label.nunique() != 2:
        raise ValueError("Le sous-ensemble train doit inclure les deux classes.")
    out = new_output(out)
    models_dir = out / "models"; models_dir.mkdir()
    x_train, x_val, x_eval = (f[features] for f in (train, val, evaluation))
    y_train, y_val, y_eval = (f.label.to_numpy(dtype=int) for f in (train, val, evaluation))
    models = {"always_normal": DummyClassifier(strategy="constant", constant=0), **supervised(seed),
              "isolation_forest": make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(),
              IsolationForest(n_estimators=120, contamination="auto", random_state=seed, n_jobs=2))}
    rows, thresholds, reports = [], {}, {}
    fig_roc, ax_roc = plt.subplots(figsize=(8, 6))
    fig_pr, ax_pr = plt.subplots(figsize=(8, 6))
    fig_threshold, ax_threshold = plt.subplots(figsize=(9, 6))
    for name, model in models.items():
        print(f"Entraînement binaire : {name}", flush=True)
        begin = time.perf_counter()
        if name == "isolation_forest":
            model.fit(x_train.loc[y_train == 0])
            fallback = float(np.quantile(binary_scores(model, x_train.loc[y_train == 0], name), .95))
        else:
            # Dummy accepts an array with missing values, but use finite zeros for it.
            model.fit(x_train.fillna(0) if name == "always_normal" else x_train, y_train)
            fallback = .5
        duration = time.perf_counter() - begin
        scores_val = binary_scores(model, x_val.fillna(0) if name == "always_normal" else x_val, name)
        threshold, reason = (.5, "fixed_baseline") if name == "always_normal" else choose_threshold(y_val, scores_val, fallback)
        thresholds[name] = {"threshold": threshold, "selection": reason}
        begin = time.perf_counter()
        scores = binary_scores(model, x_eval.fillna(0) if name == "always_normal" else x_eval, name)
        pred = (scores >= threshold).astype(int)
        infer = time.perf_counter() - begin
        row = {"model": name, **binary_metrics(y_eval, pred, scores), "threshold": threshold,
               "fit_seconds": round(duration, 4), "inference_ms_per_flow": round(infer*1000/len(evaluation), 6)}
        if name == "random_forest":
            row["oob_accuracy"] = float(model[-1].oob_score_)
        rows.append(row)
        reports[name] = classification_report(y_eval, pred, labels=[0, 1], target_names=["normal", "attack"], zero_division=0, output_dict=True)
        joblib.dump(model, models_dir / f"{name}.joblib")
        fig, ax = plt.subplots(figsize=(5.5, 5))
        ConfusionMatrixDisplay.from_predictions(y_eval, pred, labels=[0, 1], display_labels=["Normal", "Attaque"], ax=ax, cmap="Blues", colorbar=False)
        ax.set_title(f"{name} — test indépendant")
        save(fig, out / f"confusion_{name}.png")
        if len(np.unique(y_eval)) == 2:
            fpr, tpr, _ = roc_curve(y_eval, scores)
            ax_roc.plot(fpr, tpr, label=f"{name} (AUC {row['roc_auc']:.3f})")
            p, r, _ = precision_recall_curve(y_eval, scores)
            ax_pr.plot(r, p, label=f"{name} (AP {row['average_precision']:.3f})")
        if len(np.unique(y_val)) == 2 and name != "always_normal":
            p, r, t = precision_recall_curve(y_val, scores_val)
            f1 = np.divide(2*p[:-1]*r[:-1], p[:-1]+r[:-1], out=np.zeros_like(t, dtype=float), where=(p[:-1]+r[:-1])>0)
            # Classifier probabilities and anomaly scores use unlike scales; show each threshold plot separately.
            fig, ax = plt.subplots(figsize=(7.5, 4.5))
            ax.plot(t, p[:-1], label="Précision"); ax.plot(t, r[:-1], label="Rappel"); ax.plot(t, f1, label="F1")
            ax.axvline(threshold, ls="--", color="gray", label="Seuil retenu")
            ax.set(xlabel="Seuil", ylabel="Score", title=f"{name} — optimisation sur validation")
            ax.legend(); save(fig, out / f"threshold_{name}.png")
    plt.close(fig_threshold)
    ax_roc.plot([0, 1], [0, 1], ls="--", color="gray"); ax_roc.set(xlabel="FPR", ylabel="TPR", title="ROC — test indépendant")
    if ax_roc.get_legend_handles_labels()[0]: ax_roc.legend(fontsize=8)
    save(fig_roc, out / f"roc_{evaluation_split}.png")
    ax_pr.axhline(float(y_eval.mean()), ls="--", color="gray", label="Prévalence")
    ax_pr.set(xlabel="Rappel", ylabel="Précision", title="Precision-Recall — test indépendant")
    ax_pr.legend(fontsize=8); save(fig_pr, out / f"precision_recall_{evaluation_split}.png")
    binary = pd.DataFrame(rows); binary.to_csv(out / "binary_metrics.csv", index=False)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    binary.set_index("model")[["precision_attack", "recall_attack", "f1_attack", "fpr"]].plot.bar(ax=ax)
    ax.set(ylabel="Score", title="Comparaison binaire — test indépendant", ylim=(0, 1.05))
    save(fig, out / "binary_comparison.png")
    write_json(out / "thresholds.json", thresholds); write_json(out / "binary_reports.json", reports)
    multi_rows, multi_reports = [], {}
    for name, model in supervised(seed).items():
        print(f"Entraînement multiclasses : {name}", flush=True)
        begin = time.perf_counter(); model.fit(x_train, train.family); duration = time.perf_counter() - begin
        pred = model.predict(x_eval)
        labels = sorted(set(evaluation.family) | set(pred))
        multi_rows.append({"model": name, "accuracy": float(accuracy_score(evaluation.family, pred)),
                           "f1_macro": float(f1_score(evaluation.family, pred, labels=labels, average="macro", zero_division=0)),
                           "f1_weighted": float(f1_score(evaluation.family, pred, average="weighted", zero_division=0)), "fit_seconds": duration})
        multi_reports[name] = classification_report(evaluation.family, pred, labels=labels, zero_division=0, output_dict=True)
        fig, ax = plt.subplots(figsize=(max(7, len(labels)*.8), max(6, len(labels)*.70)))
        ConfusionMatrixDisplay.from_predictions(evaluation.family, pred, labels=labels, ax=ax, cmap="Blues", colorbar=False, xticks_rotation=55)
        ax.set_title(f"{name} — multiclasses")
        save(fig, out / f"multiclass_confusion_{name}.png")
        joblib.dump(model, models_dir / f"multiclass_{name}.joblib")
    pd.DataFrame(multi_rows).to_csv(out / "multiclass_metrics.csv", index=False)
    write_json(out / "multiclass_reports.json", multi_reports)
    write_json(out / "manifest.json", {"dataset": manifest["dataset"], "source_sha256": manifest["source_sha256"],
               "features": features, "seed": seed, "max_train": max_train, "train_rows": len(train),
               "train_family_support": {str(k): int(v) for k, v in train.family.value_counts().items()},
               "validation_rows": len(val), "test_rows": len(frames["test"]), "evaluation_split": evaluation_split, "evaluation_rows": len(evaluation), "threshold_selection": "validation_only",
               "evaluation_families_absent_from_training_sample": sorted(set(evaluation.family) - set(train.family)),
               "versions": versions()})
    print(f"Benchmark terminé : {out}", flush=True)
