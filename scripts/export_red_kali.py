"""Export existing learned Q-table to a portable JSON bundle for Kali."""
from pathlib import Path
import hashlib
import json
import shutil
import numpy as np

root=Path(__file__).resolve().parents[1]
src=root/"artifacts/red_audit"
out=root/"artifacts/red_kali_bundle"
out.mkdir(exist_ok=False)
m=json.loads((src/"manifest.json").read_text(encoding="utf-8"))
q=np.load(src/"q_table.npy",allow_pickle=False)
n=len(m["catalog"])
if q.shape!=(1<<n,n) or not np.isfinite(q).all():
    raise ValueError("Invalid learned Q-table")
(out/"policy.json").write_text(json.dumps({"catalog":m["catalog"],"q":q.tolist()},separators=(",",":")),encoding="utf-8")
for f in ("replay_comparison.csv","planner_comparison.csv"):
    shutil.copy2(src/f,out/f)
shutil.copy2(root/"scripts/red_console.py",out/"red_console.py")
files=["policy.json","replay_comparison.csv","planner_comparison.csv","red_console.py"]
(out/"bundle_manifest.json").write_text(json.dumps({"scope":"offline learned coverage plan and labelled replay; no traffic execution",
    "hashes":{f:hashlib.sha256((out/f).read_bytes()).hexdigest() for f in files},
    "source_q_table_sha256":hashlib.sha256((src/"q_table.npy").read_bytes()).hexdigest()},indent=2),encoding="utf-8")
print(out)
