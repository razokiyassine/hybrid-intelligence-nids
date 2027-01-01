"""Aggregate validation error overlap of frozen NIDS models (no training or threshold tuning)."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd

from .dual_sensor import DualPredictor, ORDER
from .nids_sensor import FEATURES
from .common import sha256_file


def run(prepared, bundle, ensemble, out):
    """Measure complementary errors without exposing individual misclassified rows."""
    manifest=json.loads((ensemble/"manifest.json").read_text(encoding="utf-8"))
    predictor=DualPredictor(bundle)
    if manifest["features"]!=FEATURES or manifest["source_sha256"]!=predictor.manifest["source_sha256"]:
        raise ValueError("Incompatible validation manifest")
    if sha256_file(ensemble/"manifest.json")!=predictor.manifest["validation_manifest_sha256"]:
        raise ValueError("Unexpected ensemble manifest")
    frame=pd.read_parquet(prepared/"validation.parquet",columns=FEATURES+["label","split"])
    if len(frame)!=manifest["validation_rows"] or not (frame.split=="validation").all():
        raise ValueError("Unexpected validation population")
    y=frame.label.to_numpy(dtype=int)
    models=ORDER+["stack_hybrid"]
    thresholds={name:float(manifest["thresholds"][name]) for name in models}
    for name in ["rf","stack_hybrid"]:
        if thresholds[name]!=predictor.manifest["thresholds"][name]:
            raise ValueError("Frozen threshold mismatch")
    scores=predictor.score(frame)
    flags={name:scores[name]>=thresholds[name] for name in models}
    metrics={}
    for name,p in flags.items():
        metrics[name]={"fp":int((p & (y==0)).sum()),"fn":int((~p & (y==1)).sum())}
    expected=pd.read_csv(ensemble/"binary_metrics.csv").set_index("model")
    for name in models:
        for key in ["fp","fn"]:
            if metrics[name][key]!=int(expected.loc[name,key]):
                raise ValueError(f"Validation parity failure: {name} {key}, measured {metrics[name][key]}, expected {expected.loc[name,key]}")
    # Pairwise counts are descriptive, not a hypothetical detector using truth at inference.
    missed={n:(~flags[n]) & (y==1) for n in models}
    fp={n:flags[n] & (y==0) for n in models}
    rows=[]
    for name in models[1:]:
        rows.append({"model":name,"rf_misses":metrics["rf"]["fn"],
                     "rf_misses_flagged_by_model":int((missed["rf"] & flags[name]).sum()),
                     "model_misses_flagged_by_rf":int((missed[name] & flags["rf"]).sum()),
                     "common_misses":int((missed["rf"] & missed[name]).sum()),
                     "rf_false_alerts_not_flagged_by_model":int((fp["rf"] & ~flags[name]).sum()),
                     "model_false_alerts_not_flagged_by_rf":int((fp[name] & ~flags["rf"]).sum()),
                     "common_false_alerts":int((fp["rf"] & fp[name]).sum())})
    all_four_miss=int(np.logical_and.reduce([missed[n] for n in ORDER]).sum())
    summary={"scope":"Frozen models; historical validation only; no adaptation or network operation.",
             "n":len(frame),"attacks":int((y==1).sum()),"thresholds":thresholds,"metrics":metrics,
             "rf_relative":rows,"common_misses_all_four":all_four_miss,
             "limitation":"Complementary errors do not imply that a learned ensemble automatically selects the correct model."}
    out.mkdir(parents=True,exist_ok=False)
    pd.DataFrame(rows).to_csv(out/"rf_relative.csv",index=False)
    (out/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(pd.DataFrame(rows).to_string(index=False))
    print("Common false negatives across all four base models:",all_four_miss)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ["prepared","bundle","ensemble","out"]:p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    run(a.prepared,a.bundle,a.ensemble,a.out)
