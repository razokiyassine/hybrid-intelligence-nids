"""Shared temporal features for NF3 training and passive EVE inference."""
import numpy as np
import pandas as pd

WINDOW_MS = 10_000
OFFSETS = (0, 5_000)
FEATURES = ["flow_count", "distinct_dst_ports", "distinct_src_ports", "dst_port_ratio",
            "mean_in_pkts", "mean_out_pkts", "short_fraction"]


def aggregate(frame):
    """Overlapping 10-second windows per source/destination pair; no IP input to model."""
    x = frame.copy()
    x["short"] = ((x["in_pkts"] <= 1) & (x["out_pkts"] <= 1)).astype(int)
    parts = []
    for offset in OFFSETS:
        x["window_ms"] = ((x["start_ms"]-offset)//WINDOW_MS)*WINDOW_MS+offset
        spec = dict(flow_count=("dst_port","size"), distinct_dst_ports=("dst_port","nunique"),
                    distinct_src_ports=("src_port","nunique"), mean_in_pkts=("in_pkts","mean"),
                    mean_out_pkts=("out_pkts","mean"), short_fraction=("short","mean"),
                    max_end_ms=("end_ms","max"))
        if "recon" in x:
            spec.update(recon=("recon","max"), other=("other","max"))
        a = x.groupby(["src","dst","window_ms"],sort=False).agg(**spec).reset_index()
        a["dst_port_ratio"] = a["distinct_dst_ports"]/a["flow_count"]
        a["window_end_ms"] = a["window_ms"]+WINDOW_MS
        parts.append(a)
    return pd.concat(parts,ignore_index=True)


def rule_alert(windows):
    # Explicit contextual policy added after incident review, not a learned model.
    # A policy threshold is not proof of malicious intent.
    return (windows["distinct_dst_ports"] >= 10).to_numpy()


def split_windows(w, b1, b2):
    end = np.maximum(w.window_end_ms, w.max_end_ms)
    return {"train": w.loc[end < b1],
            "validation": w.loc[(w.window_ms >= b1)&(end < b2)],
            "test": w.loc[w.window_ms >= b2]}
