"""Passive, offline EVE adapter for a frozen binary RF. Scores are provisional."""
import argparse
from datetime import datetime
import hashlib
import ipaddress
import json
import math
from pathlib import Path
from collections import Counter, defaultdict
import joblib
import numpy as np
import pandas as pd

FEATURES=["PROTOCOL","L4_DST_PORT","IN_BYTES","OUT_BYTES","IN_PKTS","OUT_PKTS","FLOW_DURATION_MILLISECONDS"]


def digest(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()


def timestamp(value):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None: raise ValueError("missing_timestamp_timezone")
    return dt


def in_scope(event,network):
    try: return all(ipaddress.ip_address(event[key]) in network for key in ("src_ip","dest_ip"))
    except (ValueError,KeyError,TypeError): return False


def map_flow(event,network):
    if event.get("event_type")!="flow": raise ValueError("not_flow")
    if not in_scope(event,network): raise ValueError("outside_lab_scope")
    proto={"TCP":6,"UDP":17}.get(str(event.get("proto", "")).upper())
    if proto is None: raise ValueError("unsupported_protocol")
    f=event.get("flow")
    if not isinstance(f,dict): raise ValueError("missing_flow_object")
    if f.get("bypass") or f.get("bypassed") or f.get("state")=="bypassed": raise ValueError("bypassed_flow")
    try:
        def number(value):
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0 or int(value)!=value: raise ValueError("invalid_counter")
            return int(value)
        port=number(event["dest_port"])
        if port>65535: raise ValueError("invalid_port")
        duration=(timestamp(f["end"])-timestamp(f["start"])).total_seconds()*1000
        if not math.isfinite(duration) or duration<0: raise ValueError("invalid_duration")
        return dict(zip(FEATURES,[proto,port,number(f["bytes_toserver"]),number(f["bytes_toclient"]),number(f["pkts_toserver"]),number(f["pkts_toclient"]),duration]))
    except KeyError as exc: raise ValueError(f"missing_field:{exc.args[0]}") from exc


def load_model(bundle):
    bundle=Path(bundle); config=json.loads((bundle/"manifest.json").read_text(encoding="utf-8"))
    if config["features"]!=FEATURES or digest(bundle/"model.joblib")!=config["model_sha256"]: raise ValueError("Model integrity or feature contract mismatch")
    model=joblib.load(bundle/"model.joblib")
    if list(model.feature_names_in_)!=FEATURES or set(model.classes_)!={0,1}: raise ValueError("Unexpected model input contract")
    return config,model


def self_test(bundle):
    config,model=load_model(bundle); sample=json.loads((Path(bundle)/"smoke_vectors.json").read_text())
    x=pd.DataFrame(sample["features"],columns=FEATURES); got=model.predict_proba(x)[:,list(model.classes_).index(1)]
    if not np.allclose(got,sample["expected_scores"],rtol=1e-7,atol=1e-9): raise ValueError("Deployment prediction mismatch")
    print(json.dumps({"status":"OK","vectors":len(x),"model_sha256":config["model_sha256"],"threshold":config["threshold"]},indent=2))


def analyze(bundle,eve,out,lab_cidr):
    network=ipaddress.ip_network(lab_cidr,strict=True)
    if network.version!=4 or not any(network.subnet_of(ipaddress.ip_network(n)) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")) or network.prefixlen<24:
        raise ValueError("Use an explicitly authorized IPv4 private lab network /24 or smaller")
    config,model=load_model(bundle); out=Path(out); out.mkdir(parents=True,exist_ok=False)
    alerts=defaultdict(list); flows=[]; rejected=Counter(); counts=Counter()
    with Path(eve).open(encoding="utf-8") as stream:
        for line in stream:
            try: event=json.loads(line)
            except (ValueError,TypeError): rejected["invalid_json"]+=1; continue
            if not isinstance(event,dict): rejected["invalid_event"]+=1; continue
            kind=event.get("event_type","unknown"); counts[kind]+=1
            if kind=="alert" and in_scope(event,network) and event.get("flow_id") is not None:
                a=event.get("alert",{}); alerts[str(event["flow_id"])].append({"signature_id":a.get("signature_id"),"signature":a.get("signature")})
            if kind!="flow": continue
            try: vector=map_flow(event,network)
            except (ValueError,TypeError,AttributeError,OverflowError) as exc: rejected[str(exc)]+=1; continue
            if event.get("flow_id") is None: rejected["missing_flow_id"]+=1; continue
            flows.append((event,vector))
    decisions=Counter()
    with (out/"predictions.jsonl").open("w",encoding="utf-8") as stream:
        for offset in range(0,len(flows),4096):
            batch=flows[offset:offset+4096]; x=pd.DataFrame([v for _,v in batch],columns=FEATURES)
            scores=model.predict_proba(x)[:,list(model.classes_).index(1)]
            for (event,vector),score in zip(batch,scores):
                ident=str(event["flow_id"]); hits=alerts.get(ident,[]); sig=bool(hits or event["flow"].get("alerted",False)); suspect=bool(score>=config["threshold"])
                agreement=("both" if sig and suspect else "suricata_only" if sig else "ai_only" if suspect else "neither")
                decisions[agreement]+=1
                row={"flow_id":ident,"timestamp":event.get("timestamp"),"src_ip":event.get("src_ip"),"dest_ip":event.get("dest_ip"),"features":vector,
                     "ai_score":float(score),"ai_candidate_alert":suspect,"suricata_alerted":sig,"suricata_signatures":hits,"agreement":agreement,
                     "review_required":sig or suspect,"mapping_status":"provisional_not_field_validated","ground_truth":None}
                stream.write(json.dumps(row,ensure_ascii=False)+"\n")
    summary={"scope":str(network),"source_eve":str(eve),"events":dict(counts),"mapped_flows":len(flows),"rejected_flows_or_records":dict(rejected),"agreement":dict(decisions),"mapping_status":"provisional_not_field_validated","ground_truth_available":False,"model_sha256":config["model_sha256"],"threshold":config["threshold"]}
    (out/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8"); print(json.dumps(summary,indent=2))


def main():
    p=argparse.ArgumentParser(description="Passive EVE flow scorer; no traffic generation or blocking")
    p.add_argument("--bundle",type=Path,default=Path("/app")); p.add_argument("--self-test",action="store_true"); p.add_argument("--eve",type=Path); p.add_argument("--out",type=Path); p.add_argument("--lab-cidr")
    args=p.parse_args()
    if args.self_test: self_test(args.bundle)
    else:
        if not all([args.eve,args.out,args.lab_cidr]): p.error("--eve, --out and --lab-cidr required")
        analyze(args.bundle,args.eve,args.out,args.lab_cidr)


if __name__=="__main__": main()
