"""Apply passive contextual detector; preserve existing RF/stacking predictions separately."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import ipaddress
import json
from pathlib import Path
import joblib
import pandas as pd
from context_features import aggregate, FEATURES, rule_alert


def stamp(s):
    d=datetime.fromisoformat(s.replace("Z","+00:00"))
    if d.tzinfo is None:
        raise ValueError("Timestamp timezone required")
    return int(d.timestamp()*1000)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--eve",type=Path,required=True)
    p.add_argument("--dual",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parent
    m=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    model_path=root/"context_model.joblib"
    if hashlib.sha256(model_path.read_bytes()).hexdigest()!=m["model_sha256"] or m["features"]!=FEATURES:
        raise ValueError("Context model integrity mismatch")
    model=joblib.load(model_path)
    with a.dual.open(encoding="utf-8") as f:
        dual={str(e["flow_id"]):e for e in map(json.loads,f)}
    net=ipaddress.ip_network("192.168.10.0/24")
    events=[]
    with a.eve.open(encoding="utf-8") as f:
        for e in map(json.loads,f):
            if e.get("event_type")!="flow" or e.get("proto")!="TCP":
                continue
            if not all(ipaddress.ip_address(e[k]) in net for k in ("src_ip","dest_ip")):
                continue
            ident=str(e["flow_id"])
            if ident not in dual:
                continue
            flow=e["flow"]
            events.append(dict(src=e["src_ip"],dst=e["dest_ip"],src_port=e["src_port"],dst_port=e["dest_port"],
                               start_ms=stamp(flow["start"]),end_ms=stamp(flow["end"]),
                               in_pkts=flow["pkts_toserver"],out_pkts=flow["pkts_toclient"]))
    if not events:
        raise ValueError("No mapped TCP flows")
    windows=aggregate(pd.DataFrame(events))
    windows["context_score"]=model.predict_proba(windows[FEATURES])[:,list(model.classes_).index(1)]
    windows["context_ml_alert"]=windows.context_score>=m["threshold"]
    windows["context_policy_alert"]=rule_alert(windows)
    windows["context_alert"]=windows.context_ml_alert|windows.context_policy_alert
    a.out.mkdir(parents=True,exist_ok=False)
    windows.to_csv(a.out/"windows.csv",index=False)
    rf=any(e["rf_candidate_alert"] for e in dual.values())
    hybrid=any(e["hybrid_candidate_alert"] for e in dual.values())
    ml=bool(windows.context_ml_alert.any())
    policy=bool(windows.context_policy_alert.any())
    corroborated=bool((windows.context_ml_alert & windows.context_policy_alert).any())
    summary={"tcp_flows":len(events),"overlapping_windows":len(windows),
             "max_distinct_dst_ports":int(windows.distinct_dst_ports.max()),
             "max_context_score":float(windows.context_score.max()),
             "context_threshold":m["threshold"],
             "session_review":{"rf":rf,"stack_hybrid":hybrid,"context_ml":ml,"context_policy":policy,
                               "rf_plus_context":rf or ml or policy,"hybrid_plus_context":hybrid or ml or policy},
             "corroborated_candidates":{"context":corroborated,
                                        "rf_plus_context":rf or corroborated,
                                        "hybrid_plus_context":hybrid or corroborated},
             "triage_status":"candidate_alert" if rf or hybrid or corroborated else "review_only" if ml or policy else "normal",
             "scope":"authorized laboratory; session review, not compromise proof",
             "ground_truth":"external scenario labels"}
    (a.out/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
