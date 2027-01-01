"""Validation-only feature audit: identify dataset shortcuts and test a lean model."""
from pathlib import Path
import time
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.tree import DecisionTreeClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from .benchmark import supervised, binary_metrics, choose_threshold, binary_scores
from .common import load_prepared, new_output, sample_train, versions, write_json
from .eda import save


def run_diagnostics(prepared: Path, out: Path, seed: int, max_train: int):
    manifest, features, frames = load_prepared(prepared)
    train = sample_train(frames["train"], max_train, seed)
    val = frames["validation"]; out = new_output(out)
    models_dir = out / "models"; models_dir.mkdir()
    y = val.label.to_numpy()
    if len(np.unique(y)) != 2: raise ValueError("Validation must contain both binary classes")
    rows, groups, thresholds = [], [], {}

    def evaluate(name, model, cols):
        begin = time.perf_counter(); model.fit(train[cols], train.label); elapsed = time.perf_counter()-begin
        scores = binary_scores(model, val[cols], name)
        threshold, _ = choose_threshold(y, scores)
        metrics = binary_metrics(y, (scores>=threshold).astype(int), scores)
        return dict(model=name, feature_count=len(cols), **metrics, threshold=threshold, fit_seconds=elapsed)

    print("Full Random Forest / training-only feature importance", flush=True)
    base = supervised(seed)["random_forest"]
    rows.append(evaluate("full_rf",base,features))
    importance = pd.Series(base[-1].feature_importances_, index=features).sort_values(ascending=False)
    importance.rename("mdi_importance").to_csv(out / "rf_feature_importance.csv",header=True)
    fig, ax = plt.subplots(figsize=(9,6)); importance.head(15).sort_values().plot.barh(ax=ax)
    ax.set(xlabel="Mean decrease in impurity (train)", title="Random Forest - feature audit"); save(fig,out / "rf_feature_importance.png")
    for feature in features:
        model = make_pipeline(SimpleImputer(strategy="median",keep_empty_features=True),DecisionTreeClassifier(max_depth=2,class_weight="balanced",random_state=seed))
        groups.append(dict(feature=feature, **evaluate("stump",model,[feature])))
    univariate = pd.DataFrame(groups).sort_values("f1_attack",ascending=False)
    univariate.to_csv(out / "single_feature_validation.csv",index=False)
    fig,ax=plt.subplots(figsize=(9,6)); univariate.head(15).set_index("feature").f1_attack.sort_values().plot.barh(ax=ax)
    ax.set(xlabel="Validation F1 (shallow single-feature tree)",title="Audit of unusually predictive single features",xlim=(0,1.0)); save(fig,out / "single_feature_validation.png")
    # Candidate interface-level fields; actual Suricata semantics must be verified separately.
    candidates = [c for c in ["PROTOCOL","L4_DST_PORT","IN_BYTES","OUT_BYTES","IN_PKTS","OUT_PKTS","FLOW_DURATION_MILLISECONDS"] if c in features]
    configurations = {"without_top1_rf":[c for c in features if c not in importance.head(1).index],
                      "without_top3_rf":[c for c in features if c not in importance.head(3).index],
                      "candidate_nids_rf":candidates}
    if not candidates: configurations.pop("candidate_nids_rf")
    model_features = {"full_rf":features, **configurations}
    for name, cols in configurations.items():
        if not cols: continue
        print(f"Validation feature ablation: {name}, {len(cols)} variables",flush=True)
        model=supervised(seed)["random_forest"]; rows.append(evaluate(name,model,cols))
        joblib.dump(model,models_dir/f"{name}.joblib")
    table=pd.DataFrame(rows); table.to_csv(out/"feature_ablation.csv",index=False)
    thresholds={row["model"]:row["threshold"] for row in rows}
    fig,ax=plt.subplots(figsize=(10,5)); table.set_index("model")[["f1_attack","recall_attack","fpr"]].plot.bar(ax=ax)
    ax.set(ylabel="Validation score",title="Feature ablation and candidate NIDS model",ylim=(0,1.05)); ax.tick_params(axis="x",rotation=15); save(fig,out/"feature_ablation.png")
    write_json(out/"manifest.json",dict(dataset=manifest["dataset"],source_sha256=manifest["source_sha256"],train_rows=len(train),validation_rows=len(val),seed=seed,
        feature_sets=model_features,top3_training_importance=importance.head(3).index.tolist(),thresholds=thresholds,threshold_selection="validation_only",evaluation_split="validation",
        test_used_for_evaluation=False,nids_contract_status="candidate_only_not_validated_against_live_sensor",versions=versions()))
    print(table[["model","feature_count","f1_attack","recall_attack","fpr"]].to_string(index=False),flush=True)
