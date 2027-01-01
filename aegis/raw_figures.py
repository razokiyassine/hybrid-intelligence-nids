"""Publication-quality first figures from the actual raw dataset audit."""
from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def run_raw_figures(audit_dir: Path) -> None:
    data = json.loads((audit_dir / "raw_audit.json").read_text(encoding="utf-8"))
    counts = data["class_counts_label_valid"]
    binary = data["binary_counts_label_valid"]
    total = sum(binary.values())
    normal, attack = binary.get("0", 0), binary.get("1", 0)
    fig, ax = plt.subplots(figsize=(10, 5.8))
    families = list(reversed(list(counts)))
    values = [counts[name] for name in families]
    bars = ax.barh(families, values, color=["#2475a9" if n == "benign" else "#c07639" for n in families])
    ax.set_xscale("log")
    ax.set(xlabel="Nombre de flux (échelle logarithmique)", title="NF-UNSW-NB15-v3 — distribution des 10 classes")
    ax.grid(axis="x", alpha=.20)
    ax.bar_label(bars, labels=[f"{v:,}".replace(",", " ") for v in values], padding=5, fontsize=9)
    ax.set_xlim(10, max(values)*4.5)
    fig.tight_layout()
    fig.savefig(audit_dir / "raw_class_distribution.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(8.5, 3.4))
    ax.barh(["Dataset brut"], [100*normal/total], height=.42, color="#2475a9", label=f"Normal : {normal:,} ({100*normal/total:.2f} %)".replace(",", " "))
    ax.barh(["Dataset brut"], [100*attack/total], height=.42, left=[100*normal/total], color="#c07639", label=f"Attaque : {attack:,} ({100*attack/total:.2f} %)".replace(",", " "))
    ax.text(100*normal/total/2, 0, f"{100*normal/total:.2f} %", color="white", ha="center", va="center", fontweight="bold")
    ax.annotate(f"{100*attack/total:.2f} %", xy=(100*(normal+attack/2)/total, .21),
                xytext=(94, .39), ha="right", va="center", color="#a45320", fontweight="bold",
                arrowprops={"arrowstyle": "-", "color": "#a45320"})
    ax.set(xlim=(0, 100), ylim=(-.38, .54), xlabel="Proportion des flux (%)", title="Déséquilibre binaire — données originales")
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.25), ncol=2, frameon=False)
    fig.tight_layout()
    fig.savefig(audit_dir / "raw_binary_imbalance.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"Deux figures réelles générées dans {audit_dir}", flush=True)
