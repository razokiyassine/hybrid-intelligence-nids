"""Lightweight real dataset audit, runnable with the Python standard library."""
from __future__ import annotations

import csv
import io
from collections import Counter
from pathlib import Path

from .common import new_output, open_csv, sha256_file, source_path, write_json
from .schema import canonical_family, normalize_header, select_features


def audit(input_path: str, out: Path) -> dict:
    source = source_path(input_path)
    counts, binary = Counter(), Counter()
    rows = valid = bad_size = bad_label = bad_time = 0
    first = last = None
    with open_csv(source) as binary_stream:
        with io.TextIOWrapper(binary_stream, encoding="utf-8-sig", newline="") as text:
            reader = csv.reader(text)
            actual = next(reader)
            headers = [normalize_header(c) for c in actual]
            features = select_features(headers)
            if len(headers) != len(set(headers)):
                raise ValueError("Colonnes en double.")
            i_l, i_a, i_start, i_end = (headers.index(c) for c in
                                       ("LABEL", "ATTACK", "FLOW_START_MILLISECONDS", "FLOW_END_MILLISECONDS"))
            for row in reader:
                rows += 1
                if len(row) != len(headers):
                    bad_size += 1; continue
                try:
                    value = float(row[i_l])
                    if value not in (0, 1):
                        raise ValueError("label")
                    label = int(value)
                    family = canonical_family(row[i_a])
                    if (label == 0) != (family == "benign"):
                        raise ValueError("label/family mismatch")
                except (ValueError, OverflowError):
                    bad_label += 1; continue
                counts[family] += 1; binary[label] += 1
                try:
                    start, end = int(row[i_start]), int(row[i_end])
                    if start < 0 or end < start:
                        raise ValueError("timestamp")
                except (ValueError, OverflowError):
                    bad_time += 1; continue
                first = start if first is None else min(first, start)
                last = end if last is None else max(last, end)
                valid += 1
                if rows % 500_000 == 0:
                    print(f"Audit brut : {rows:,} flux lus", flush=True)
    output = {"source": source.name, "source_bytes": source.stat().st_size, "sha256": sha256_file(source),
              "rows": rows, "column_count": len(headers), "columns": headers,
              "features_candidate": features, "model_feature_count_candidate": len(features),
              "class_counts_label_valid": dict(counts.most_common()),
              "binary_counts_label_valid": {str(k): v for k, v in binary.items()},
              "valid_timestamp_and_label_rows": valid, "malformed_rows": bad_size,
              "label_incoherent_or_invalid_rows": bad_label, "invalid_timestamp_rows": bad_time,
              "first_start_ms": first, "last_end_ms": last,
              "note": "Audit des données brutes uniquement, avant contrôle des identifiants, purge, dédoublonnage et entraînement."}
    out = new_output(out)
    write_json(out / "raw_audit.json", output)
    print(f"Audit terminé : {rows:,} lignes ; {len(headers)} colonnes ; {len(counts)} familles.", flush=True)
    for key, val in counts.most_common():
        print(f"  {key:20s} {val:>10,}", flush=True)
    return output
