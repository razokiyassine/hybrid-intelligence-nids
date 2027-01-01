"""Add the already-trained hybrid comparator without modifying original selection."""
from pathlib import Path
import importlib.metadata as metadata
import json
import shutil

import numpy as np
import pandas as pd
from .common import new_output, sha256_file, write_json, load_prepared
from .final_eval import read_json, verify_run, Predictor
from .benchmark import binary_metrics
from .dual_sensor import FEATURES, ORDER, FILES, DualPredictor


def export_dual(prepared, frozen, final, out):
    selection = read_json(frozen / "selection.json")
    result = read_json(final / "manifest.json")
    if (result["selection_sha256"] != sha256_file(frozen / "selection.json")
            or result["fit_on_test"] or result["thresholds_changed"]):
        raise ValueError("Original final evaluation does not match selected artifacts")
    spec = selection["runs"]["nids"]
    root, m = verify_run(spec)
    if (spec["selection"]["selected_binary"] != "rf" or m["features"] != FEATURES
            or m["dependencies"]["stack_hybrid"] != ORDER or m["clip"] != [-20, 20]
            or m["test_used_for_evaluation"] or m["evaluation_split"] != "validation"):
        raise ValueError("Incorrect training run or model architecture")
    if m["mlp_layers"] != [7,128,64,1] or m["ae_layers"] != [7,64,16,64,7]:
        raise ValueError("Unexpected neural architecture")
    source, _, frames = load_prepared(prepared)
    if source["source_sha256"] != spec["source_sha256"]:
        raise ValueError("Source mismatch")
    val = pd.read_csv(root / "binary_metrics.csv").set_index("model")
    cuts = {name: m["thresholds"][name] for name in ("rf", "stack_hybrid")}
    if cuts["rf"] != spec["thresholds"]["rf"] or any(
            not np.isclose(cuts[n], val.loc[n, "threshold"], rtol=0, atol=1e-15) for n in cuts):
        raise ValueError("Threshold differs from historical validation")
    out = new_output(out)
    (out / "models").mkdir()
    for name in FILES:
        shutil.copy2(root / "models" / name, out / "models" / name)
    for name in ("dual_sensor.py", "nids_sensor.py"):
        shutil.copy2(Path(__file__).with_name(name), out / name)
    manifest = {"features": FEATURES, "base_order": ORDER, "clip": m["clip"],
                "thresholds": cuts, "hashes": {f: sha256_file(out / "models" / f) for f in FILES},
                "original_selection_sha256": result["selection_sha256"],
                "validation_manifest_sha256": sha256_file(root / "manifest.json"),
                "source_sha256": spec["source_sha256"],
                "policy": "RF selected on validation; full hybrid added later as requested comparator",
                "hybrid_integrity_note": "MLP and full hybrid hashes first recorded by this addendum",
                "fit_on_test": False, "thresholds_changed": False}
    write_json(out / "manifest.json", manifest)
    ref = Predictor(root, m)
    sample = pd.concat([g.sample(n=min(8,len(g)), random_state=42)
                        for _,g in frames["validation"].groupby("label")])[FEATURES]
    expected = {name: ref.base(name, sample) for name in ORDER}
    expected["stack_hybrid"] = ref.score("stack_hybrid", sample)
    write_json(out / "smoke_vectors.json", {"features": json.loads(sample.to_json(orient="records")),
               "expected_scores": {n:s.tolist() for n,s in expected.items()},
               "source": "validation only, parity not performance"})
    runtime = DualPredictor(out)
    actual = runtime.score(sample)
    for name in expected:
        if actual[name].shape != expected[name].shape or not np.allclose(
                actual[name], expected[name], rtol=1e-5, atol=1e-7):
            raise ValueError(f"Parity mismatch: {name}")
    # Supplementary test comparison; no further model selection or tuning.
    rows = []
    for split in ("validation", "test"):
        frame = frames[split]
        score = runtime.score(frame[FEATURES])
        y = frame.label.to_numpy()
        for n, cut in cuts.items():
            row = dict(split=split, model=n, threshold=cut,
                       **binary_metrics(y,(score[n]>=cut).astype(int),score[n]))
            if split == "validation" and abs(row["f1_attack"] - val.loc[n, "f1_attack"]) > 1e-6:
                raise ValueError(f"Validation reproduction mismatch: {n}")
            rows.append(row)
    metrics = pd.DataFrame(rows)
    metrics.to_csv(out / "comparison_metrics.csv",index=False)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    test = metrics.loc[metrics.split=="test"].set_index("model")
    fig, ax = plt.subplots(1,2,figsize=(11,4))
    test[["fp","fn"]].plot.bar(ax=ax[0],rot=0,title="Supplementary test: errors")
    test[["f1_attack","recall_attack"]].plot.bar(ax=ax[1],rot=0,title="Supplementary test: scores",ylim=(0,1.05))
    fig.tight_layout()
    fig.savefig(out / "dual_test_comparison.png",dpi=160)
    plt.close(fig)
    libs = ["numpy","pandas","scikit-learn","joblib","scipy","threadpoolctl","python-dateutil","pytz","tzdata"]
    (out / "requirements.txt").write_text("\n".join(f"{p}=={metadata.version(p)}" for p in libs)+"\n",encoding="ascii")
    (out / "Dockerfile").write_text(
        'FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76\n'
        'ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONUNBUFFERED=1\n'
        'WORKDIR /app\nCOPY requirements.txt .\nRUN pip install --no-cache-dir -r requirements.txt\n'
        'RUN pip install --no-cache-dir torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu\n'
        'COPY dual_sensor.py nids_sensor.py manifest.json smoke_vectors.json ./\nCOPY models ./models\n'
        'ENTRYPOINT ["python","dual_sensor.py"]\n',encoding="ascii")
    print(metrics[["split","model","f1_attack","recall_attack","fp","fn"]].to_string(index=False))
    print(f"Dual deployment bundle: {out}")
