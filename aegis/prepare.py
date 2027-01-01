"""Chunked NF3 ingestion, leakage-aware splitting, and dataset audit."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .common import new_output, sha256_file, source_path, versions, write_json, open_csv
from .schema import IDENTIFIERS, LABELS, TIMESTAMPS, normalize_header, select_features


def group_hash(chunk: pd.DataFrame) -> pd.Series:
    """Hash the direction-independent transport 5-tuple solely for group splitting."""
    a = chunk["IPV4_SRC_ADDR"].astype(str) + ":" + chunk["L4_SRC_PORT"].astype("int64").astype(str)
    b = chunk["IPV4_DST_ADDR"].astype(str) + ":" + chunk["L4_DST_PORT"].astype("int64").astype(str)
    order = a <= b
    canonical = pd.DataFrame({"a": a.where(order, b), "b": b.where(order, a),
                              "protocol": chunk["PROTOCOL"].astype("int64")})
    return pd.util.hash_pandas_object(canonical, index=False)


def clean_chunk(chunk: pd.DataFrame, features: list[str]) -> tuple[pd.DataFrame, dict]:
    chunk = chunk.copy()
    chunk.columns = [normalize_header(c) for c in chunk.columns]
    original = len(chunk)
    start, end = (pd.to_numeric(chunk[c], errors="coerce") for c in TIMESTAMPS)
    label = pd.to_numeric(chunk["LABEL"], errors="coerce")
    family = chunk["ATTACK"].astype("string").str.strip().str.casefold().replace({"normal": "benign"})
    valid = (start.notna() & end.notna() & np.isfinite(start) & np.isfinite(end)
             & (start >= 0) & (end >= start) & label.isin([0, 1]) & family.notna()
             & ~family.isin(["", "nan", "none", "null"])
             & ((label == 0) == (family == "benign")))
    for c in IDENTIFIERS[:2]:
        valid &= chunk[c].notna() & chunk[c].astype(str).str.strip().ne("")
    for c, max_val in [("L4_SRC_PORT", 65535), ("L4_DST_PORT", 65535), ("PROTOCOL", 255)]:
        values = pd.to_numeric(chunk[c], errors="coerce")
        valid &= values.notna() & values.between(0, max_val) & (values % 1 == 0)
        chunk[c] = values
    valid = valid.fillna(False)
    chunk = chunk.loc[valid].copy()
    out = pd.DataFrame(index=chunk.index)
    for c in features:
        numeric = pd.to_numeric(chunk[c], errors="coerce")
        # Negative counts/durations and infinities are invalid observations, not zeros.
        numeric = numeric.where(np.isfinite(numeric) & (numeric >= 0))
        out[c] = numeric.astype("float32")
        out[c] = out[c].where(np.isfinite(out[c]))
    out["flow_start_ms"] = start.loc[valid].astype("int64")
    out["flow_end_ms"] = end.loc[valid].astype("int64")
    out["group_id"] = group_hash(chunk).astype("uint64")
    out["label"] = label.loc[valid].astype("int8")
    out["family"] = family.loc[valid].astype(str)
    out["record_id"] = pd.util.hash_pandas_object(out.drop(columns=["label", "family"]), index=False).astype("uint64")
    return out.reset_index(drop=True), {"input": original, "invalid": original - len(out)}


def split_temporal(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    if len(df) < 10:
        raise ValueError("Trop peu de flux pour un découpage temporel.")
    ordered = df.sort_values("flow_end_ms", kind="stable").reset_index(drop=True)
    b1 = int(ordered.flow_end_ms.iloc[int(len(ordered) * .70)])
    b2 = int(ordered.flow_end_ms.iloc[int(len(ordered) * .85)])
    if b1 >= b2:
        raise ValueError("Le dataset ne contient pas suffisamment de timestamps distincts.")
    ordered["split"] = np.select([ordered.flow_end_ms < b1, ordered.flow_end_ms < b2],
                                  ["train", "validation"], default="test")
    overlap = ((ordered.split == "validation") & (ordered.flow_start_ms < b1)) | ((ordered.split == "test") & (ordered.flow_start_ms < b2))
    overlap_count = int(overlap.sum())
    ordered = ordered.loc[~overlap].copy()
    crossing = ordered.groupby("group_id", sort=False).split.transform("nunique").gt(1)
    group_purged = int(crossing.sum())
    ordered = ordered.loc[~crossing].copy()
    counts = {s: int((ordered.split == s).sum()) for s in ("train", "validation", "test")}
    if min(counts.values()) == 0:
        raise ValueError("Une partition est vide après purge. Inspecter la distribution temporelle et par groupe.")
    return ordered, {"boundary_validation_ms": b1, "boundary_test_ms": b2,
                     "overlapping_intervals_removed": overlap_count, "cross_partition_group_rows_removed": group_purged,
                     "split_counts": counts}


def prepare(input_path: str, out: Path, chunksize: int = 100_000) -> None:
    if chunksize <= 0:
        raise ValueError("chunksize doit être positif")
    source = source_path(input_path)
    with open_csv(source) as stream:
        header = list(pd.read_csv(stream, nrows=0).columns)
    normalized = [normalize_header(c) for c in header]
    if len(normalized) != len(set(normalized)):
        raise ValueError("Colonnes dupliquées après normalisation.")
    features = select_features(normalized)
    keep = set(features) | set(IDENTIFIERS) | set(TIMESTAMPS) | set(LABELS)
    original_columns = [h for h in header if normalize_header(h) in keep]
    chunks = []
    audit = {"rows_input": 0, "invalid_rows": 0}
    with open_csv(source) as stream:
        for i, piece in enumerate(pd.read_csv(stream, usecols=original_columns, chunksize=chunksize, low_memory=False), 1):
            cleaned, stats = clean_chunk(piece, features)
            audit["rows_input"] += stats["input"]
            audit["invalid_rows"] += stats["invalid"]
            chunks.append(cleaned)
            if i % 5 == 0:
                print(f"Lecture: {audit['rows_input']:,} flux", flush=True)
    if not chunks:
        raise ValueError("CSV vide.")
    df = pd.concat(chunks, ignore_index=True)
    del chunks
    duplicate_rows = df.loc[df.record_id.duplicated(keep=False), ["record_id", "family", "label"]]
    conflicting = duplicate_rows.groupby("record_id").family.nunique()
    conflict_ids = conflicting[conflicting > 1].index
    conflict_mask = df.record_id.isin(conflict_ids)
    audit["conflicting_label_rows_removed"] = int(conflict_mask.sum())
    df = df.loc[~conflict_mask].copy()
    audit["duplicates_removed"] = int(df.record_id.duplicated().sum())
    df = df.drop_duplicates("record_id")
    df, partition_audit = split_temporal(df)
    audit.update(partition_audit)
    train = df.loc[df.split == "train"]
    # Remove feature columns unavailable on training; no validation/test-driven feature selection.
    usable = [c for c in features if train[c].notna().any()]
    audit["all_missing_on_train_features"] = sorted(set(features) - set(usable))
    if not usable:
        raise ValueError("Aucune variable exploitable sur le train.")
    if train.label.nunique() != 2:
        raise ValueError("Le train ne couvre pas les deux classes binaires; réviser le protocole.")
    df = df.drop(columns=audit["all_missing_on_train_features"])
    out = new_output(out)
    coverage = {}
    for s in ("train", "validation", "test"):
        part = df.loc[df.split == s]
        part.to_parquet(out / f"{s}.parquet", index=False, compression="zstd")
        coverage[s] = {str(k): int(v) for k, v in part.family.value_counts().items()}
    audit["class_support"] = coverage
    audit["test_families_absent_from_train"] = sorted(set(coverage["test"]) - set(coverage["train"]))
    dictionary = pd.DataFrame({"feature": usable, "dtype": [str(train[c].dtype) for c in usable],
                               "missing_fraction_train": [float(train[c].isna().mean()) for c in usable],
                               "distinct_train": [int(train[c].nunique()) for c in usable]})
    dictionary.to_csv(out / "feature_dictionary.csv", index=False)
    write_json(out / "manifest.json", {"dataset": source.name, "source_sha256": sha256_file(source), "features": usable,
               "excluded_columns": sorted(set(normalized) - set(usable)), "protocol": "temporal_end_timestamp_purged_5tuple",
               "audit": audit, "versions": versions()})
    print(f"Préparation terminée: {out}; {audit['split_counts']}", flush=True)
