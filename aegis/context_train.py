"""Train a separate reconnaissance-window model on the original labeled NF3 corpus."""
from pathlib import Path
import shutil
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from .common import open_csv, source_path, sha256_file, new_output, write_json
from .final_eval import read_json
from .benchmark import binary_metrics, choose_threshold
from .context_features import FEATURES, aggregate, rule_alert, split_windows, WINDOW_MS, OFFSETS


def train_context(prepared, out):
    src = source_path("auto")
    p = read_json(prepared/"manifest.json")
    if sha256_file(src) != p["source_sha256"]:
        raise ValueError("Unexpected dataset")
    names = {"IPV4_SRC_ADDR":"src","IPV4_DST_ADDR":"dst","L4_SRC_PORT":"src_port",
             "L4_DST_PORT":"dst_port","PROTOCOL":"proto","IN_PKTS":"in_pkts","OUT_PKTS":"out_pkts",
             "FLOW_START_MILLISECONDS":"start_ms","FLOW_END_MILLISECONDS":"end_ms","Attack":"family"}
    with open_csv(src) as fh:
        data = pd.read_csv(fh,usecols=list(names),low_memory=False).rename(columns=names)
    data["family"] = data.family.astype(str).str.strip().str.lower().replace({"normal":"benign"})
    numeric = ["src_port","dst_port","in_pkts","out_pkts","start_ms","end_ms","proto"]
    for c in numeric:
        data[c] = pd.to_numeric(data[c],errors="coerce")
    keep = (data[numeric].notna().all(axis=1) & np.isfinite(data[numeric]).all(axis=1)
            & data.proto.eq(6) & data.src_port.between(0,65535) & data.dst_port.between(0,65535)
            & data.in_pkts.ge(0) & data.out_pkts.ge(0) & data.start_ms.ge(0)
            & data.end_ms.ge(data.start_ms) & data.src.notna() & data.dst.notna())
    data = data.loc[keep].drop_duplicates().copy()
    data["recon"] = data.family.eq("reconnaissance").astype(int)
    data["other"] = ~data.family.isin(["benign","reconnaissance"])
    print(f"TCP records retained: {len(data):,}",flush=True)
    w = aggregate(data)
    del data
    w = w.loc[~w.other.astype(bool)].copy()
    parts = split_windows(w, p["audit"]["boundary_validation_ms"], p["audit"]["boundary_test_ms"])
    for split, f in parts.items():
        print(split, len(f), "recon windows", int(f.recon.sum()),flush=True)
        if f.recon.nunique()!=2:
            raise ValueError(f"Both classes required in {split}")
    train, val = parts["train"],parts["validation"]
    model = HistGradientBoostingClassifier(max_iter=80,max_leaf_nodes=15,class_weight="balanced",
                                           early_stopping=False,random_state=42)
    model.fit(train[FEATURES],train.recon)
    threshold = float(choose_threshold(val.recon.to_numpy(),model.predict_proba(val[FEATURES])[:,1])[0])
    out = new_output(out)
    joblib.dump(model,out/"context_model.joblib")
    results=[]
    for split,f in parts.items():
        s=model.predict_proba(f[FEATURES])[:,1]
        r=rule_alert(f)
        for name, pred, score in (("context_hgb",s>=threshold,s),
                                  ("context_rule",r,r.astype(float)),
                                  ("context_fusion",(s>=threshold)|r,np.maximum(s,r.astype(float)))):
            results.append(dict(split=split,model=name,windows=len(f),**binary_metrics(f.recon,pred.astype(int),score)))
    metrics=pd.DataFrame(results)
    metrics.to_csv(out/"context_metrics.csv",index=False)
    for name in ("context_features.py","context_apply.py"):
        shutil.copy2(Path(__file__).with_name(name),out/name)
    write_json(out/"manifest.json",{"features":FEATURES,"window_ms":WINDOW_MS,"offsets":list(OFFSETS),
        "threshold":threshold,"model_sha256":sha256_file(out/"context_model.joblib"),
        "source_sha256":p["source_sha256"],"training":"TCP windows; benign versus reconnaissance; other families excluded",
        "rule":"10 distinct destination ports per pair in a 10-second window; explicit post-incident policy",
        "limitation":"Overlapping windows are dependent; historical test previously accessed for other models; independent lab validation needed."})
    print(metrics[["split","model","windows","f1_attack","recall_attack","fp","fn"]].to_string(index=False),flush=True)
    print("Context bundle:",out,flush=True)
