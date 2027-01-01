"""Restore the archived, public evidence for the local viewer (never overwrite a run)."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
source = root / "results"
dest = root / "artifacts"
# Only evidence needed for the viewer; no incomplete training-output folders.
folders = ("live_suite01", "nids_dual_deployment", "final_test", "red_audit",
           "triage_v3", "soar_v3", "robustness_v3", "tensorflow_v3",
           "context_deployment", "model_selection_v3", "diversity_v3",
           "final_lab_validation01", "app_evidence01")
dest.mkdir(exist_ok=True)
for name in folders:
    target = dest / name
    if target.exists():
        print(f"Skipped existing: {target.relative_to(root)}")
        continue
    shutil.copytree(source / name, target)
    print(f"Restored {target.relative_to(root)}")
print("Archive consultation only. For fresh training use a separate clean clone.")
