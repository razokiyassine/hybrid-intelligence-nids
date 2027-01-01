"""Offline stress test of telemetry integrity; no adaptive search or network traffic."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from .benchmark import choose_threshold, binary_metrics
from .common import sample_train, sha256_file
from .ensemble import NIDS_FEATURES

DURATION = "FLOW_DURATION_MILLISECONDS"
INTEGERS = [c for c in NIDS_FEATURES if c != DURATION]


def valid_rows(frame):
    """Conservative domain contract; no claim of complete packet-level equivalence."""
    x = frame[NIDS_FEATURES].to_numpy(dtype=float)
    ok = np.isfinite(x).all(axis=1) & (x >= 0).all(axis=1)
    for col in INTEGERS:
        y = frame[col].to_numpy(dtype=float)
        ok &= y == np.floor(y)
    ok &= (frame["PROTOCOL"].to_numpy() <= 255)
    ok &= (frame["L4_DST_PORT"].to_numpy() <= 65535)
    return ok


def quantized(frame, resolution):
    """Fixed export timing precision, all classes alike; no score-driven changes."""
    y = frame.copy()
    y[DURATION] = np.round(y[DURATION].to_numpy(dtype=float) / resolution) * resolution
    return y


def matching_frames(prepared, seed, max_train, max_eval):
    cols = NIDS_FEATURES + ["label", "family", "split", "group_id"]
    frames, removed = {}, {}
    groups = {}
    for j, name in enumerate(("train","validation","test")):
        frame = pd.read_parquet(prepared / f"{name}.parquet", columns=cols)
        if not (frame["split"] == name).all():
            raise ValueError("Partition incohérente")
        groups[name] = set(frame.group_id)
        mask = valid_rows(frame)
        removed[name] = int((~mask).sum())
        frame = frame.loc[mask].copy()
        if name == "train":
            frame = sample_train(frame, max_train, seed)
        elif max_eval and len(frame)>max_eval:
            frame = frame.sample(n=max_eval, random_state=seed+j)
        if frame.label.nunique()!=2:
            raise ValueError("Deux classes requises")
        frames[name]=frame.reset_index(drop=True)
    if any(groups[a] & groups[b] for a,b in (("train","validation"),("train","test"),("validation","test"))):
        raise ValueError("Groupes partagés")
    return frames,removed


def run(prepared, out, seed=42, max_train=100000, max_eval=50000):
    out.mkdir(parents=True,exist_ok=False)
    frames,removed=matching_frames(prepared,seed,max_train,max_eval)
    train,val,test=(frames[n] for n in ("train","validation","test"))
    x=train[NIDS_FEATURES]
    rng=np.random.default_rng(seed)
    choices=rng.integers(0,3,len(x))
    augmented=x.copy()
    for level,resolution in ((1,10.),(2,100.)):
        idx=choices==level
        augmented.loc[idx,DURATION]=quantized(x.loc[idx],resolution)[DURATION].to_numpy()
    # Same records, hyperparameters and sample size; only augmentation differs.
    def rf():
        return RandomForestClassifier(n_estimators=80,max_depth=22,min_samples_leaf=2,
                    class_weight="balanced_subsample",random_state=seed,n_jobs=2)
    models={"rf_control":rf(),"rf_defended":rf()}
    models["rf_control"].fit(x,train.label)
    models["rf_defended"].fit(augmented,train.label)
    rows=[]
    clean=test[NIDS_FEATURES].copy()
    stresses={"clean":clean,"resolution_10ms":quantized(clean,10.),"resolution_100ms":quantized(clean,100.)}
    for name,model in models.items():
        score_val=model.predict_proba(val[NIDS_FEATURES])[:,1]
        threshold=choose_threshold(val.label.to_numpy(),score_val)[0]
        for scenario,features in stresses.items():
            assert valid_rows(features).all()
            scores=model.predict_proba(features)[:,1]
            metrics=binary_metrics(test.label.to_numpy(),(scores>=threshold).astype(int),scores)
            rows.append({"model":name,"scenario":scenario,"threshold":float(threshold),"n":len(test),**metrics})
    # Invalid integrity challenge: independent of labels and model outputs.
    broken=clean.copy()
    injected=np.zeros(len(clean),dtype=bool)
    positions=rng.choice(len(clean),size=max(1,len(clean)//10),replace=False)
    injected[positions]=True
    # Deliberately impossible domain value, rejected before inference.
    broken.loc[positions,"L4_DST_PORT"]=-1
    rejected=~valid_rows(broken)
    guard={"rows":len(broken),"injected":int(injected.sum()),"rejected":int(rejected.sum()),
           "injected_rejected":int((rejected & injected).sum()),
           "clean_rejected":int((rejected & ~injected).sum()),
           "invalid_passed":int((~rejected & injected).sum()),
           "attack_rows_abstained":int((rejected & (test.label.to_numpy()==1)).sum()),
           "abstention_is_not_detection":True}
    pd.DataFrame(rows).to_csv(out/"metrics.csv",index=False)
    summary={"protocol":"Supplemental offline test on historical partitions already used elsewhere; not new independent external test.",
             "threat":"Manipulation/corruption of exported timing metadata and invalid port values; no adaptive evasion, no packets generated.",
             "features":NIDS_FEATURES,"seed":seed,"sizes":{n:len(f) for n,f in frames.items()},
             "invalid_original_rows_excluded":removed,
             "train_augmentation_counts":{str(i):int((choices==i).sum()) for i in range(3)},
             "guard":guard,"metrics":rows,
             "prepared_manifest_sha256":sha256_file(prepared/"manifest.json"),
             "limitations":"Temporal precision scenarios are plausible exporter transformations, not proof of packet-level feasible evasion. Domain guard abstains rather than detecting attacks. No ART/CleverHans gradient attack: discrete tabular integrity test with a nondifferentiable RF; custom deterministic protocol.",
             "model_scope":"Matched experimental RF control/defense, not replacement of frozen deployed RF."}
    (out/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False,default=float),encoding="utf-8")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    table=pd.DataFrame(rows)
    fig,axes=plt.subplots(1,2,figsize=(12,4.5),layout="constrained")
    for name,color in (("rf_control","#56748A"),("rf_defended","#087D80")):
        sub=table[table.model==name]
        label="RF contrôle" if name=="rf_control" else "RF défense"
        axes[0].plot(["Propre","10 ms","100 ms"],sub.f1_attack,"o-",label=label,color=color)
        axes[1].plot(["Propre","10 ms","100 ms"],sub.recall_attack,"o-",label=label,color=color)
    for ax,title in zip(axes,("F1 attaque","Rappel attaque")):
        ax.set(title=title,ylabel="Score",ylim=(0,1.03))
        ax.grid(axis="y",alpha=.2); ax.legend()
    fig.suptitle("Robustesse hors ligne — précision temporelle dégradée",fontweight="bold")
    fig.savefig(out/"robustness_comparison.png",dpi=180,bbox_inches="tight")
    print(pd.DataFrame(rows)[["model","scenario","f1_attack","recall_attack","fp","fn"]].to_string(index=False))
    print(json.dumps(guard,indent=2))
    return summary


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepared",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--max-train",type=int,default=100000)
    p.add_argument("--max-eval",type=int,default=50000)
    a=p.parse_args()
    run(a.prepared,a.out,a.seed,a.max_train,a.max_eval)
