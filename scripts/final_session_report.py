"""Summarize separate labelled final lab sessions; distinguish review from candidate alert."""
import json
from pathlib import Path
import csv
import argparse


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    root=a.root
    rows=[]
    for scenario,label in (("normal",False),("recon",True)):
        dual=json.loads((root/scenario/"dual"/"summary.json").read_text())
        ctx=json.loads((root/scenario/"context"/"summary.json").read_text())
        if not dual["mapped_flows"] or ctx["tcp_flows"]!=dual["mapped_flows"]:
            raise ValueError(f"Missing or unmatched TCP observations: {scenario}")
        candidates=ctx["corroborated_candidates"]
        review=ctx["session_review"]
        rows.append({"scenario":scenario,"expected_reconnaissance":label,
                     "flows":dual["mapped_flows"],"rf":review["rf"],
                     "stack_hybrid":review["stack_hybrid"],"context_hgb":review["context_ml"],
                     "context_policy":review["context_policy"],"context_corroborated":candidates["context"],
                     "rf_plus_context":candidates["rf_plus_context"],
                     "hybrid_plus_context":candidates["hybrid_plus_context"],
                     "triage":ctx["triage_status"],
                     "suricata_raw_flagged_flows":dual["candidate_alert_flows"]["suricata"],
                     "suricata_signature_events":dual["in_scope_signature_events"]})
    counts={}
    for method in ("rf","stack_hybrid","context_hgb","context_policy","rf_plus_context","hybrid_plus_context"):
        counts[method]={"correct_sessions":sum(r[method]==r["expected_reconnaissance"] for r in rows),
                        "sessions":len(rows)}
    result={"sessions":rows,"scenario_accuracy_counts":counts,
            "limitations":"Two new controlled lab sessions, not population metrics; reconnaissance is not compromise. "
                          "Context model alerts and policy corroboration remain distinguishable; "
                          "raw Suricata events are not attack ground truth. Offline PCAP processing, no IPS."}
    (root/"final_summary.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    with (root/"final_sessions.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=[k for k in rows[0] if k!="suricata_signature_events"])
        writer.writeheader();writer.writerows({k:v for k,v in r.items() if k!="suricata_signature_events"} for r in rows)
    print("SCENARIO  FLOWS  RF  STACK  HGB  POLICY  RF+CTX  STACK+CTX  TRIAGE")
    for r in rows:
        print(f"{r['scenario']:8} {r['flows']:5}  "+
              " ".join(f"{int(r[k]):5}" for k in ("rf","stack_hybrid","context_hgb","context_policy","rf_plus_context","hybrid_plus_context"))+
              f"  {r['triage']}")
    print(json.dumps(counts,indent=2))
    print("Report:",root/"final_summary.json")


if __name__=="__main__":
    main()
