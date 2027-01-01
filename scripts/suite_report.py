"""Summarize live case evidence without inventing malicious ground truth."""
import csv
import json
from pathlib import Path
import sys

CATALOG={
 "HTTP_OK":"benign baseline","HTTP_MISSING":"negative control",
 "ACCESS_DENIED":"authorization simulation","AUTH_DENIED":"authentication simulation",
 "DNS_OK":"benign baseline","DNS_NX":"negative control",
 "TCP_CLOSED":"connectivity control","TCP_RECON":"authorized reconnaissance"}
root=Path(sys.argv[1])
rows=[]
for case,role in CATALOG.items():
    base=root/case
    d=json.loads((base/"dual"/"summary.json").read_text(encoding="utf-8"))
    cp=base/"context"/"summary.json"
    c=json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else None
    counts=d["candidate_alert_flows"]
    rows.append(dict(case=case,role=role,flows=d["mapped_flows"],rf_flags=counts.get("rf",0),
                     hybrid_flags=counts.get("stack_hybrid",0),
                     raw_suricata_flags=counts.get("suricata",0),
                     context_status=c["triage_status"] if c else "not applicable (UDP)",
                     signatures=d["in_scope_signature_events"]))
with (root/"suite_summary.json").open("w",encoding="utf-8") as f:
    json.dump({"cases":rows,"limitation":"Each case is a separate small lab observation. Mock auth/access refusals are application-layer events, not proved compromise; flow-only models may not distinguish them. Context TCP only."},f,indent=2)
with (root/"suite_summary.csv").open("w",newline="",encoding="utf-8") as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
for r in rows:
    print(f"{r['case']:15} flows={r['flows']:3} RF={r['rf_flags']:3} Hybrid={r['hybrid_flags']:3} Suricata={r['raw_suricata_flags']:3} {r['context_status']}")
