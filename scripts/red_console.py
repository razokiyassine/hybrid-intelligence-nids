"""Read-only Red Team coverage console. No traffic generation or command execution."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from random import Random
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parent
CATALOG=[
    ("HTTP_OK","HTTP legitimate","baseline","TCP"),
    ("HTTP_MISSING","HTTP missing resource","negative control","TCP"),
    ("ACCESS_DENIED","Mock restricted resource","authorization simulation","TCP"),
    ("AUTH_DENIED","Mock failed login","authentication simulation","TCP"),
    ("DNS_OK","DNS A lookup","baseline","UDP"),
    ("DNS_NX","DNS nonexistent name","negative control","UDP"),
    ("TCP_CLOSED","Single closed-port connection","connectivity control","TCP"),
    ("TCP_RECON","Bounded authorized reconnaissance","reconnaissance","TCP"),
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def policy():
    p=json.loads((ROOT/"policy.json").read_text(encoding="utf-8"))
    m=json.loads((ROOT/"bundle_manifest.json").read_text(encoding="utf-8"))
    for name,digest in m["hashes"].items():
        if sha(ROOT/name)!=digest:
            raise ValueError(f"Bundle integrity failure: {name}")
    n=len(p["catalog"])
    if len(p["q"])!=1<<n or any(len(row)!=n for row in p["q"]):
        raise ValueError("Q table shape mismatch")
    return p


def show_plan(seed):
    p=policy()
    n=len(p["catalog"])
    rng=Random(seed)
    state=0
    print("AEGIS RED IA | Q-learning policy inference | OFFLINE REPLAY ONLY")
    print("STEP  CATEGORY            Q-VALUE  COVERAGE")
    for step in range(n):
        values=p["q"][state]
        best=max(values)
        action=rng.choice([i for i,v in enumerate(values) if abs(v-best)<=1e-8])
        state|=1<<action
        print(f"{step+1:4}  {p['catalog'][action]:18}  {values[action]:7.3f}  {state.bit_count():2}/{n}")
    print(f"Coverage={state.bit_count()}/{n}; simulated policy, no network execution.")


def catalog():
    print("ID              SCENARIO                     ROLE                          PROTO")
    for ident,title,role,proto in CATALOG:
        print(f"{ident:15} {title:28} {role:29} {proto}")
    print("These are labelled lab checks, not eight successful attacks.")


def replay():
    policy()
    with (ROOT/"replay_comparison.csv").open(encoding="utf-8") as f:
        print("Historical labelled replay (already measured on Windows)")
        for row in csv.DictReader(f):
            print(f"{row['scenario']:17} {row['model']:14} {row['flagged']:>4}/{row['flows']:<4} flagged  expected={row['expected']}")


def record(scenario,evidence):
    evidence=Path(evidence).resolve(strict=True)
    if not evidence.is_file():
        raise ValueError("Evidence must be an existing file")
    row={"scenario":scenario,"evidence":str(evidence),"sha256":sha(evidence),
         "recorded_at_utc":datetime.now(timezone.utc).isoformat(),"status":"evidence_registered",
         "note":"Recording does not imply detection or attack success."}
    with (ROOT/"evidence.jsonl").open("a",encoding="utf-8") as f:
        f.write(json.dumps(row)+"\n")
    print(json.dumps(row,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    plan=sub.add_parser("plan");plan.add_argument("--seed",type=int,default=42)
    sub.add_parser("catalog");sub.add_parser("replay")
    r=sub.add_parser("record");r.add_argument("scenario",choices=[x[0] for x in CATALOG]);r.add_argument("evidence")
    a=p.parse_args()
    if a.command=="plan": show_plan(a.seed)
    elif a.command=="catalog": catalog()
    elif a.command=="replay": replay()
    elif a.command=="record": record(a.scenario,a.evidence)


if __name__=="__main__":
    main()
