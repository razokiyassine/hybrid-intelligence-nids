"""Export a minimal CPU inference image with the exact frozen selected NIDS model."""
from pathlib import Path
import importlib.metadata as metadata
import shutil
import numpy as np
import pandas as pd
import joblib
from .common import new_output, sha256_file, write_json, load_prepared
from .final_eval import read_json, verify_run
from .nids_sensor import FEATURES


def export_nids(prepared: Path, frozen: Path, final: Path, out: Path):
    selection=read_json(frozen/"selection.json"); result=read_json(final/"manifest.json")
    if result["selection_sha256"]!=sha256_file(frozen/"selection.json") or result["fit_on_test"] or result["thresholds_changed"]: raise ValueError("Final evaluation does not match frozen selection")
    spec=selection["runs"]["nids"]; root,m=verify_run(spec); name=spec["selection"]["selected_binary"]
    if name!="rf" or m["features"]!=FEATURES: raise ValueError("This deployment targets the frozen seven-variable RF only")
    source,_,frames=load_prepared(prepared)
    if source["source_sha256"]!=spec["source_sha256"]: raise ValueError("Source mismatch")
    out=new_output(out); shutil.copy2(root/"models/rf.joblib",out/"model.joblib")
    shutil.copy2(Path(__file__).with_name("nids_sensor.py"),out/"nids_sensor.py")
    model=joblib.load(out/"model.joblib"); sample=pd.concat([g.sample(n=min(4,len(g)),random_state=42) for _,g in frames["validation"].groupby("label")]); x=sample[FEATURES]
    scores=model.predict_proba(x)[:,list(model.classes_).index(1)]
    # Strict JSON null for missing values if any; pandas restores them as NaN.
    import json
    vectors=json.loads(x.to_json(orient="records"))
    write_json(out/"smoke_vectors.json",{"features":vectors,"expected_scores":scores.tolist(),"source":"public dataset validation, functional parity only"})
    libs=["numpy","pandas","scikit-learn","joblib","scipy","threadpoolctl","python-dateutil","pytz","tzdata"]
    (out/"requirements.txt").write_text("\n".join(f"{p}=={metadata.version(p)}" for p in libs)+"\n",encoding="ascii")
    (out/"Dockerfile").write_text('FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76\nENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONUNBUFFERED=1\nWORKDIR /app\nCOPY requirements.txt .\nRUN pip install --no-cache-dir -r requirements.txt\nCOPY nids_sensor.py model.joblib manifest.json smoke_vectors.json ./\nENTRYPOINT ["python", "nids_sensor.py"]\n',encoding="ascii")
    metrics=pd.read_csv(final/"binary_metrics.csv"); selected=metrics.loc[(metrics.role=="nids")&(metrics.model=="rf")]
    if len(selected)!=1: raise ValueError("Missing independent test record")
    write_json(out/"manifest.json",dict(model="random_forest",features=FEATURES,threshold=spec["thresholds"][name],model_sha256=sha256_file(out/"model.joblib"),selection_sha256=result["selection_sha256"],source_sha256=spec["source_sha256"],mapping_status="provisional_not_field_validated",test_metrics=selected.iloc[0].to_dict()))
    print(f"Deployment bundle: {out}",flush=True)
