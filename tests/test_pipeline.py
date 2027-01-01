"""Synthetic test fixtures verify mechanics only; never report as scientific results."""
import json
import numpy as np
import pandas as pd
from aegis.benchmark import binary_metrics, choose_threshold, run_benchmark
from aegis.common import load_prepared, sample_train
from aegis.eda import run_eda
from aegis.prepare import prepare


def local_fixture():
    rows = []
    for i in range(180):
        attack = int(i % 3 == 0)
        rows.append({
            "IPV4_SRC_ADDR": "10.0.1.2", "IPV4_DST_ADDR": "10.0.1.3",
            "L4_SRC_PORT": 4000+i, "L4_DST_PORT": 80, "PROTOCOL": 6,
            "IN_BYTES": 100+i*2+attack*10, "OUT_BYTES": 110+i, "IN_PKTS": 1+i%3,
            "OUT_PKTS": 2+i%7, "FLOW_DURATION_MILLISECONDS": 10+i%5,
            "FLOW_START_MILLISECONDS": 1_700_000_000_000 + i*60_000,
            "FLOW_END_MILLISECONDS": 1_700_000_000_010 + i*60_000,
            "Label": attack, "Attack": "Benign" if not attack else ("Reconnaissance" if i % 2 else "DoS")
        })
    rows.append(rows[3].copy())  # exact duplicate
    invalid = rows[2].copy(); invalid["Label"] = 1; rows.append(invalid)  # inconsistent ground-truth
    return pd.DataFrame(rows)


def test_prepare_eda_and_split(tmp_path):
    raw = tmp_path / "fixture.csv"
    local_fixture().to_csv(raw, index=False)
    prepared = tmp_path / "prepared"
    prepare(str(raw), prepared, chunksize=40)
    manifest, features, frames = load_prepared(prepared)
    assert manifest["audit"]["invalid_rows"] == 1
    assert manifest["audit"]["duplicates_removed"] == 1
    assert len(set(frames["train"].group_id) & set(frames["test"].group_id)) == 0
    assert frames["train"].flow_end_ms.max() < frames["validation"].flow_start_ms.min()
    assert frames["validation"].flow_end_ms.max() < frames["test"].flow_start_ms.min()
    assert all(s not in features for s in ["label", "family", "LABEL", "ATTACK", "FLOW_END_MILLISECONDS"])
    assert len(sample_train(frames["train"], 20, 42)) == 20
    eda = tmp_path / "eda"
    run_eda(prepared, eda)
    assert (eda / "06_pca_variance.png").stat().st_size > 0
    assert (eda / "07_pca_2d.png").stat().st_size > 0


def test_threshold_and_metric_math():
    y = np.array([0, 0, 1, 1])
    threshold, source = choose_threshold(y, np.array([.1, .2, .8, .9]))
    assert source == "validation_max_f1"
    assert .2 < threshold <= .8
    assert choose_threshold(np.zeros(3), np.array([.1, .2, .3]), .42)[0] == .42
    m = binary_metrics([0, 0, 1, 1], [0, 1, 0, 1], [.1, .9, .2, .8])
    assert m["fpr"] == m["fnr"] == m["f1_attack"] == .5
    assert [m["tn"], m["fp"], m["fn"], m["tp"]] == [1, 1, 1, 1]


def test_benchmark_smoke(tmp_path):
    raw = tmp_path / "fixture.csv"
    local_fixture().to_csv(raw, index=False)
    prepared, result = tmp_path / "prepared", tmp_path / "benchmark"
    prepare(str(raw), prepared)
    run_benchmark(prepared, result, seed=42, max_train=75, evaluation_split="validation")
    assert len(pd.read_csv(result / "binary_metrics.csv")) == 5
    assert len(pd.read_csv(result / "multiclass_metrics.csv")) == 3
    manifest = json.loads((result / "manifest.json").read_text())
    assert manifest["threshold_selection"] == "validation_only"
    assert manifest["train_rows"] == 75
    assert manifest["evaluation_split"] == "validation"
    assert manifest["evaluation_rows"] == manifest["validation_rows"]
    assert (result / "roc_validation.png").stat().st_size > 0
    assert not (result / "roc_test.png").exists()


def test_advanced_smoke(tmp_path):
    from aegis.advanced import run_advanced
    raw = tmp_path / "fixture.csv"; local_fixture().to_csv(raw, index=False)
    prepared, out = tmp_path / "prepared", tmp_path / "advanced"
    prepare(str(raw), prepared)
    run_advanced(prepared, out, seed=42, max_train=75)
    assert set(pd.read_csv(out / "binary_metrics.csv").model) == {"hist_gradient", "kmeans_distance"}
    assert json.loads((out / "manifest.json").read_text())["test_used_for_evaluation"] is False


def test_deep_smoke(tmp_path):
    import pytest
    pytest.importorskip("torch")
    from aegis.deep import run_deep
    raw = tmp_path / "fixture.csv"; local_fixture().to_csv(raw, index=False)
    prepared, out = tmp_path / "prepared", tmp_path / "deep"
    prepare(str(raw), prepared)
    run_deep(prepared, out, seed=42, max_train=75, epochs=1)
    assert set(pd.read_csv(out / "binary_metrics.csv").model) == {"mlp", "autoencoder"}
    assert (out / "models" / "mlp.pt").is_file()
    assert json.loads((out / "manifest.json").read_text())["test_used_for_evaluation"] is False


def test_diagnostics_smoke(tmp_path):
    from aegis.diagnostics import run_diagnostics
    raw = tmp_path / "fixture.csv"; local_fixture().to_csv(raw, index=False)
    prepared, out = tmp_path / "prepared", tmp_path / "diagnostics"
    prepare(str(raw), prepared)
    run_diagnostics(prepared, out, seed=42, max_train=75)
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["test_used_for_evaluation"] is False
    assert "full_rf" in set(pd.read_csv(out / "feature_ablation.csv").model)
    assert (out / "single_feature_validation.csv").is_file()


def test_ensemble_smoke(tmp_path):
    import pytest
    pytest.importorskip("torch")
    from aegis.ensemble import run_ensemble, temporal_stack_split
    raw = tmp_path / "fixture.csv"; local_fixture().to_csv(raw, index=False)
    prepared, out = tmp_path / "prepared", tmp_path / "ensemble"
    prepare(str(raw), prepared)
    _, _, frames = load_prepared(prepared)
    a, b, boundary = temporal_stack_split(frames["train"])
    assert not set(a.group_id) & set(b.group_id)
    assert a.flow_end_ms.max() < boundary <= b.flow_start_ms.min()
    run_ensemble(prepared, out, seed=42, max_train=75, max_meta=25, epochs=1, feature_set="full")
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["test_used_for_evaluation"] is False
    assert manifest["base_meta_shared_groups"] == 0
    assert "stack_hybrid" in set(pd.read_csv(out / "binary_metrics.csv").model)
    from aegis.final_eval import freeze_selection, run_final
    nids, frozen, result = tmp_path / "nids", tmp_path / "frozen", tmp_path / "final"
    run_ensemble(prepared, nids, seed=42, max_train=75, max_meta=25, epochs=1, feature_set="nids")
    freeze_selection(out,nids,frozen)
    run_final(prepared,frozen,result)
    final=json.loads((result / "manifest.json").read_text())
    assert final["fit_on_test"] is False and final["thresholds_changed"] is False
    assert set(pd.read_csv(result / "binary_metrics.csv").role)=={"research","nids"}
