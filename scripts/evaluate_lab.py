"""Compare existing passive predictions from two independently labelled lab sessions.

Normal HTTP and a bounded, authorized reconnaissance exercise. Labels represent
the test scenario, not confirmed compromise. Suricata raw alerts are contextual.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path


def read_session(path, name, allowed_ports):
    rows = []
    seen = set()
    with Path(path).open(encoding="utf-8") as stream:
        for n, line in enumerate(stream, 1):
            row = json.loads(line)
            ident = row["flow_id"]
            if ident in seen:
                raise ValueError(f"{name}: duplicate flow ID on line {n}")
            seen.add(ident)
            f = row["features"]
            if (row["src_ip"] != "192.168.10.20" or row["dest_ip"] != "192.168.10.10"
                    or f["PROTOCOL"] != 6 or f["L4_DST_PORT"] not in allowed_ports):
                raise ValueError(f"{name}: unexpected traffic on line {n}; inspect capture before labeling")
            for key in ("rf_candidate_alert", "hybrid_candidate_alert", "suricata_alerted"):
                if type(row[key]) is not bool:
                    raise ValueError(f"Invalid decision: {key}")
            rows.append(row)
    if not rows:
        raise ValueError(f"No flows in {name}")
    return rows


def confusion(normal, recon, key):
    fp = sum(r[key] for r in normal)
    tp = sum(r[key] for r in recon)
    tn, fn = len(normal) - fp, len(recon) - tp
    return {"tn": tn, "fp": fp, "fn": fn, "tp": tp,
            "normal_flag_rate": fp/len(normal), "recon_flag_rate": tp/len(recon),
            "precision_scenario": tp/(tp+fp) if tp+fp else None,
            "f1_scenario": 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--normal", required=True)
    p.add_argument("--recon", required=True)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    normal = read_session(a.normal, "normal_http", {18082})
    recon = read_session(a.recon, "controlled_recon", range(18080, 18101))
    result = []
    for model, key in (("rf", "rf_candidate_alert"), ("stack_hybrid", "hybrid_candidate_alert")):
        result.append({"model": model, **confusion(normal, recon, key)})
    alert_context = {}
    for name, rows in (("normal_http", normal), ("controlled_recon", recon)):
        sigs = Counter(str(hit["signature"]) for row in rows for hit in row["suricata_signatures"])
        alert_context[name] = {"flow_count": len(rows),
                               "raw_suricata_flagged_flows": sum(row["suricata_alerted"] for row in rows),
                               "signature_events": dict(sigs),
                               "model_agreement": dict(Counter(row["model_agreement"] for row in rows))}
    summary = {"scope": "authorized isolated lab; TCP only", "normal_flows": len(normal),
               "recon_flows": len(recon), "metrics": result, "suricata_context": alert_context,
               "ground_truth_method": "separate captures; known normal HTTP and authorized reconnaissance",
               "limitations": "Small scenario sample. Reconnaissance does not establish compromise. "
                              "No generalization claim; NetFlow equivalence remains unconfirmed."}
    a.out.mkdir(parents=True, exist_ok=False)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with (a.out / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(result[0]))
        writer.writeheader()
        writer.writerows(result)
    with (a.out / "scores.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["scenario","flow_id","dest_port","rf","gb","mlp","ae","stack_hybrid"])
        writer.writeheader()
        for scenario, rows in (("normal_http",normal),("controlled_recon",recon)):
            for row in rows:
                writer.writerow({"scenario": scenario, "flow_id": row["flow_id"],
                                 "dest_port": row["features"]["L4_DST_PORT"], **row["scores"]})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
