"""Passive comparison of RF and four-model stacking on the same scoped EVE flows."""
import argparse
from collections import Counter, defaultdict
import ipaddress
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

if __package__:
    from .nids_sensor import FEATURES, digest, in_scope, map_flow
else:
    from nids_sensor import FEATURES, digest, in_scope, map_flow

ORDER = ["rf", "gb", "mlp", "ae"]
FILES = ["rf.joblib", "gb.joblib", "mlp.pt", "mlp_preprocess.joblib",
         "ae.pt", "ae_preprocess.joblib", "stack_hybrid.joblib"]


class DualPredictor:
    def __init__(self, bundle):
        import torch
        from torch import nn
        self.torch = torch
        torch.set_num_threads(1)
        root = Path(bundle)
        self.manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        m = self.manifest
        if m["features"] != FEATURES or m["base_order"] != ORDER:
            raise ValueError("Unexpected features or stacking score order")
        if set(m["hashes"]) != set(FILES):
            raise ValueError("Incomplete bundle hashes")
        for name in FILES:
            if digest(root / "models" / name) != m["hashes"][name]:
                raise ValueError(f"Integrity mismatch: {name}")
        if set(m["thresholds"]) != {"rf", "stack_hybrid"} or not all(
                0 <= v <= 1 for v in m["thresholds"].values()):
            raise ValueError("Invalid decision thresholds")
        self.rf = joblib.load(root / "models/rf.joblib")
        self.gb = joblib.load(root / "models/gb.joblib")
        self.meta = joblib.load(root / "models/stack_hybrid.joblib")
        for tree in (self.rf, self.gb):
            if list(tree.feature_names_in_) != FEATURES or set(tree.classes_) != {0, 1}:
                raise ValueError("Unexpected base tree contract")
        if self.meta.n_features_in_ != 4 or set(self.meta.classes_) != {0, 1}:
            raise ValueError("Unexpected meta-model contract")
        d = len(FEATURES)
        self.mlp = nn.Sequential(nn.Linear(d,128),nn.ReLU(),nn.Dropout(.15),
                                 nn.Linear(128,64),nn.ReLU(),nn.Linear(64,1))
        self.ae = nn.Sequential(nn.Linear(d,64),nn.ReLU(),nn.Linear(64,16),
                                nn.ReLU(),nn.Linear(16,64),nn.ReLU(),nn.Linear(64,d))
        self.pre = {}
        for name, model in (("mlp", self.mlp), ("ae", self.ae)):
            model.load_state_dict(torch.load(root / "models" / f"{name}.pt",
                                             map_location="cpu", weights_only=True))
            model.eval()
            self.pre[name] = joblib.load(root / "models" / f"{name}_preprocess.joblib")

    def score(self, frame):
        torch = self.torch
        x = frame[FEATURES]
        scores = {name: model.predict_proba(x)[:, list(model.classes_).index(1)]
                  for name, model in (("rf", self.rf), ("gb", self.gb))}
        for name, model in (("mlp", self.mlp), ("ae", self.ae)):
            data = torch.from_numpy(np.clip(self.pre[name].transform(x),
                                            *self.manifest["clip"]).astype(np.float32))
            parts = []
            with torch.inference_mode():
                for batch in data.split(8192):
                    z = model(batch)
                    parts.append(((z - batch).square().mean(dim=1) if name == "ae"
                                  else torch.sigmoid(z).ravel()).numpy())
            scores[name] = np.concatenate(parts)
        z = np.column_stack([scores[name] for name in ORDER])
        scores["stack_hybrid"] = self.meta.predict_proba(z)[:, list(self.meta.classes_).index(1)]
        if any(not np.isfinite(v).all() for v in scores.values()):
            raise ValueError("Non-finite model output")
        return scores


def decisions(rf, hybrid, thresholds):
    r, h = bool(rf >= thresholds["rf"]), bool(hybrid >= thresholds["stack_hybrid"])
    return r, h, "both" if r and h else "rf_only" if r else "hybrid_only" if h else "neither"


def self_test(bundle):
    p = DualPredictor(bundle)
    smoke = json.loads((Path(bundle) / "smoke_vectors.json").read_text(encoding="utf-8"))
    scores = p.score(pd.DataFrame(smoke["features"]))
    for name in ORDER + ["stack_hybrid"]:
        expected = np.asarray(smoke["expected_scores"][name])
        if scores[name].shape != expected.shape or not np.allclose(
                scores[name], expected, rtol=1e-5, atol=1e-7):
            raise ValueError(f"Parity failure: {name}")
    print(json.dumps({"status": "OK", "vectors": len(smoke["features"]),
                      "models": ORDER + ["stack_hybrid"], "thresholds": p.manifest["thresholds"]}, indent=2))


def analyze(bundle, eve, out, lab_cidr):
    net = ipaddress.ip_network(lab_cidr, strict=True)
    if net.version != 4 or net.prefixlen < 24 or not any(net.subnet_of(ipaddress.ip_network(n))
            for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("Use an explicitly authorized private IPv4 /24 or smaller")
    predictor = DualPredictor(bundle)
    cuts = predictor.manifest["thresholds"]
    counts, rejected, agreement, sig_counts = Counter(), Counter(), Counter(), Counter()
    alerts, flows = defaultdict(list), []
    with Path(eve).open(encoding="utf-8") as stream:
        for line in stream:
            try:
                e = json.loads(line)
            except ValueError:
                rejected["invalid_json"] += 1
                continue
            if not isinstance(e, dict):
                rejected["invalid_event"] += 1
                continue
            kind = e.get("event_type", "unknown")
            counts[kind] += 1
            if kind == "alert" and in_scope(e, net) and e.get("flow_id") is not None:
                a = e.get("alert", {})
                hit = {"signature_id": a.get("signature_id"), "signature": a.get("signature")}
                alerts[str(e["flow_id"])].append(hit)
                sig_counts[str(hit["signature"])] += 1
            if kind != "flow":
                continue
            try:
                x = map_flow(e, net)
                if e.get("flow_id") is None:
                    raise ValueError("missing_flow_id")
            except (ValueError, TypeError, AttributeError, OverflowError) as exc:
                rejected[str(exc)] += 1
                continue
            flows.append((e, x))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    totals = Counter()
    with (out / "predictions.jsonl").open("w", encoding="utf-8") as stream:
        for start in range(0, len(flows), 4096):
            batch = flows[start:start+4096]
            scores = predictor.score(pd.DataFrame([v for _, v in batch], columns=FEATURES))
            for i, (e, v) in enumerate(batch):
                raw = {key: float(values[i]) for key, values in scores.items()}
                r, h, agree = decisions(raw["rf"], raw["stack_hybrid"], cuts)
                hits = alerts[str(e["flow_id"])]
                sig = bool(hits or e["flow"].get("alerted", False))
                agreement[agree] += 1
                totals["rf"] += r
                totals["stack_hybrid"] += h
                totals["suricata"] += sig
                row = {"flow_id": str(e["flow_id"]), "timestamp": e.get("timestamp"),
                       "src_ip": e["src_ip"], "dest_ip": e["dest_ip"],
                       "src_port": e.get("src_port"), "features": v, "scores": raw,
                       "rf_candidate_alert": r, "hybrid_candidate_alert": h,
                       "model_agreement": agree, "suricata_alerted": sig,
                       "suricata_signatures": hits, "review_required": r or h or sig,
                       "ground_truth": None,
                       "mapping_status": "pcap_checked_netflow_equivalence_unconfirmed"}
                stream.write(json.dumps(row, allow_nan=False) + "\n")
    summary = {"scope": str(net), "events": dict(counts), "mapped_flows": len(flows),
               "rejected_flows_or_records": dict(rejected), "candidate_alert_flows": dict(totals),
               "model_agreement": dict(agreement), "in_scope_signature_events": dict(sig_counts),
               "thresholds": cuts, "ground_truth_available": False,
               "mapping_status": "pcap_checked_netflow_equivalence_unconfirmed"}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path, default=Path("/app"))
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--eve", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--lab-cidr")
    a = p.parse_args()
    if a.self_test:
        self_test(a.bundle)
    else:
        if not all([a.eve, a.out, a.lab_cidr]):
            p.error("--eve, --out, --lab-cidr required")
        analyze(a.bundle, a.eve, a.out, a.lab_cidr)


if __name__ == "__main__":
    main()
