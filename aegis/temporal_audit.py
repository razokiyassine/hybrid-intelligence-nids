"""Pre-split temporal exploration of the real NF3 dataset (no model fitting)."""
from __future__ import annotations

from array import array
from collections import Counter
import csv
from datetime import datetime, timezone
import io
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .common import new_output, open_csv, sha256_file, source_path, write_json
from .schema import canonical_family, normalize_header


def run_temporal_audit(input_path: str, out: Path) -> None:
    source = source_path(input_path)
    starts, ends, codes = array("q"), array("q"), array("B")
    families: dict[str, int] = {}
    daily: Counter = Counter()
    invalid = 0
    with open_csv(source) as stream:
        with io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as txt:
            reader = csv.reader(txt)
            header = [normalize_header(c) for c in next(reader)]
            ci, cj, ck, cl = (header.index(c) for c in
                             ("FLOW_START_MILLISECONDS", "FLOW_END_MILLISECONDS", "LABEL", "ATTACK"))
            for row in reader:
                try:
                    if len(row) != len(header):
                        raise ValueError("row length")
                    start, end = int(row[ci]), int(row[cj])
                    binary = int(row[ck])
                    family = canonical_family(row[cl])
                    if start < 0 or end < start or binary not in (0, 1) or ((binary == 0) != (family == "benign")):
                        raise ValueError("invalid observation")
                except (ValueError, OverflowError):
                    invalid += 1
                    continue
                code = families.setdefault(family, len(families))
                starts.append(start); ends.append(end); codes.append(code)
                daily[(end // 86_400_000, family)] += 1
                if len(ends) % 500_000 == 0:
                    print(f"Temporal audit: {len(ends):,} flux", flush=True)
    e = np.asarray(ends, dtype=np.int64); s = np.asarray(starts, dtype=np.int64)
    c = np.asarray(codes, dtype=np.uint8)
    if len(e) < 10:
        raise ValueError("Dataset trop petit")
    k1, k2 = int(len(e)*.70), int(len(e)*.85)
    sorted_part = np.partition(e, [k1, k2])
    b1, b2 = int(sorted_part[k1]), int(sorted_part[k2])
    if b1 >= b2:
        raise ValueError("Limites temporelles non distinctes")
    masks = {"train_candidate": e < b1, "validation_candidate": (e >= b1) & (e < b2),
             "test_candidate": e >= b2}
    overlap = {"train_candidate": np.zeros(len(e), dtype=bool), "validation_candidate": s < b1,
               "test_candidate": s < b2}
    support, cross = {}, {}
    for name, mask in masks.items():
        cross[name] = int(np.count_nonzero(mask & overlap[name]))
        support[name] = {family: int(np.count_nonzero(mask & (c == code))) for family, code in families.items()}
    days = sorted({day for day, _ in daily})
    dates = [datetime.fromtimestamp(day*86400, tz=timezone.utc).date().isoformat() for day in days]
    out = new_output(out)
    with (out / "daily_support.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["date_utc", *families])
        for day, date in zip(days, dates):
            writer.writerow([date, *[daily[(day, family)] for family in families]])
    with (out / "candidate_partition_support.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["family", *support])
        for family in families:
            writer.writerow([family, *[support[name][family] for name in support]])
    result = {"source": source.name, "source_sha256": sha256_file(source), "valid_raw_rows": len(e),
              "invalid_raw_rows": invalid, "candidate_boundary_validation_ms": b1, "candidate_boundary_test_ms": b2,
              "candidate_boundary_validation_utc": datetime.fromtimestamp(b1/1000, tz=timezone.utc).isoformat(),
              "candidate_boundary_test_utc": datetime.fromtimestamp(b2/1000, tz=timezone.utc).isoformat(),
              "raw_candidate_support": support, "boundary_overlapping_intervals": cross,
              "note": "Audit exploratoire avant contrôle des identifiants, dédoublonnage et purge 5-tuples; aucun modèle entraîné."}
    write_json(out / "temporal_audit.json", result)
    fig, ax = plt.subplots(figsize=(11, 5.5))
    x = np.arange(len(days))
    ax.plot(x, [daily[(day, "benign")] for day in days], "o-", color="#2475a9", label="Normal")
    ax.plot(x, [sum(daily[(day, f)] for f in families if f != "benign") for day in days],
            "o-", color="#c07639", label="Attaque")
    ax.set_yscale("symlog", linthresh=1)
    ax.set_xticks(x, dates, rotation=35, ha="right")
    ax.set(xlabel="Jours de capture présents (UTC)", ylabel="Nombre de flux (échelle symlog)",
           title="NF-UNSW-NB15-v3 — répartition chronologique des flux bruts")
    ax.grid(alpha=.2); ax.legend()
    fig.tight_layout(); fig.savefig(out / "raw_traffic_by_day.png", dpi=180); plt.close(fig)
    fig, ax = plt.subplots(figsize=(12, 6))
    names = list(families)
    x = np.arange(len(names))
    for i, name in enumerate(support):
        ax.bar(x+(i-1)*.25, [support[name][f] for f in names], width=.25, label=name)
    ax.set_yscale("symlog", linthresh=1)
    ax.set_xticks(x, names, rotation=35, ha="right")
    ax.set(ylabel="Flux (échelle symlog)", title="Couverture des classes — découpage temporel candidat 70/15/15 (brut)")
    ax.legend(); ax.grid(axis="y", alpha=.2)
    fig.tight_layout(); fig.savefig(out / "raw_candidate_partition_support.png", dpi=180); plt.close(fig)
    print(f"Audit temporel réel : {len(e):,} flux valides", flush=True)
    for name, counts in support.items():
        print(f"{name}: {sum(counts.values()):,} flux; familles présentes={sum(v>0 for v in counts.values())}; chevauchements={cross[name]}", flush=True)
