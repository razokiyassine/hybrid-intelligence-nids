"""Command line entry point, with lazy imports to make --help independent."""

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(prog="aegis", description="AEGIS-AI-SOC scientific pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("audit", help="Stream a raw NF3 audit without third-party packages")
    audit.add_argument("--input", default="auto")
    audit.add_argument("--out", type=Path, required=True)
    temporal = sub.add_parser("temporal-audit", help="Inspect chronologic class coverage before committing to a split")
    temporal.add_argument("--input", default="auto")
    temporal.add_argument("--out", type=Path, required=True)
    raw_fig = sub.add_parser("raw-figures", help="Plot the actual results of the lightweight raw dataset audit")
    raw_fig.add_argument("--audit", type=Path, required=True)
    prep = sub.add_parser("prepare", help="Validate and split a public NetFlow v3 dataset")
    prep.add_argument("--input", default="auto")
    prep.add_argument("--out", type=Path, required=True)
    prep.add_argument("--chunksize", type=int, default=100_000)
    p=sub.add_parser("freeze",help="Freeze validation-only model selection and hashes")
    p.add_argument("--full",type=Path,required=True); p.add_argument("--nids",type=Path,required=True); p.add_argument("--out",type=Path,required=True)
    p=sub.add_parser("export-nids",help="Export frozen RF inference bundle")
    p.add_argument("--prepared",type=Path,required=True); p.add_argument("--frozen",type=Path,required=True); p.add_argument("--final",type=Path,required=True); p.add_argument("--out",type=Path,required=True)
    p=sub.add_parser("red-audit",help="Offline coverage planner and labelled replay")
    p.add_argument("--prepared",type=Path,required=True); p.add_argument("--bundle",type=Path,required=True); p.add_argument("--out",type=Path,required=True)
    p=sub.add_parser("train-context",help="Train temporal reconnaissance model")
    p.add_argument("--prepared",type=Path,required=True); p.add_argument("--out",type=Path,required=True)
    p=sub.add_parser("export-dual",help="Export RF and four-model hybrid comparison")
    p.add_argument("--prepared",type=Path,required=True); p.add_argument("--frozen",type=Path,required=True); p.add_argument("--final",type=Path,required=True); p.add_argument("--out",type=Path,required=True)
    for name in ("final-test","explain"):
        p=sub.add_parser(name,help="Independent test" if name=="final-test" else "SHAP validation explanations")
        p.add_argument("--prepared",type=Path,required=True); p.add_argument("--frozen",type=Path,required=True); p.add_argument("--out",type=Path,required=True)
    for name in ("eda", "benchmark", "study", "advanced", "deep", "diagnose", "ensemble"):
        p = sub.add_parser(name, help={"eda": "Explore prepared data", "benchmark": "Compare initial models", "study": "Study hyperparameters and clustering", "advanced": "Gradient boosting and K-means anomaly detection", "deep": "Train CPU PyTorch MLP and autoencoder", "diagnose": "Audit feature importance and validate lean candidate model", "ensemble": "Temporal stacking and voting"}[name])
        p.add_argument("--prepared", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--seed", type=int, default=42)
        if name == "benchmark":
            p.add_argument("--max-train", type=int, default=200_000, help="0 = use all training flows")
            p.add_argument("--evaluation-split", choices=("validation", "test"), default="test", help="Use validation for model development; reserve test for final evaluation")
        elif name == "study":
            p.add_argument("--max-train", type=int, default=10_000)
        elif name in ("advanced", "deep", "diagnose"):
            p.add_argument("--max-train", type=int, default=200_000)
            if name == "deep":
                p.add_argument("--epochs", type=int, default=12)
        elif name == "ensemble":
            p.add_argument("--max-train", type=int, default=500_000)
            p.add_argument("--max-meta", type=int, default=150_000)
            p.add_argument("--epochs", type=int, default=12)
            p.add_argument("--feature-set", choices=("full", "nids"), default="full")
    args = parser.parse_args()
    if args.command == "audit":
        from .audit import audit
        audit(args.input, args.out)
    elif args.command == "temporal-audit":
        from .temporal_audit import run_temporal_audit
        run_temporal_audit(args.input, args.out)
    elif args.command == "raw-figures":
        from .raw_figures import run_raw_figures
        run_raw_figures(args.audit)
    elif args.command == "prepare":
        from .prepare import prepare
        prepare(args.input, args.out, args.chunksize)
    elif args.command == "eda":
        from .eda import run_eda
        run_eda(args.prepared, args.out, args.seed)
    elif args.command == "benchmark":
        from .benchmark import run_benchmark
        run_benchmark(args.prepared, args.out, args.seed, args.max_train, args.evaluation_split)
    elif args.command == "advanced":
        from .advanced import run_advanced
        run_advanced(args.prepared, args.out, args.seed, args.max_train)
    elif args.command == "deep":
        from .deep import run_deep
        run_deep(args.prepared, args.out, args.seed, args.max_train, args.epochs)
    elif args.command == "diagnose":
        from .diagnostics import run_diagnostics
        run_diagnostics(args.prepared, args.out, args.seed, args.max_train)
    elif args.command == "ensemble":
        from .ensemble import run_ensemble
        run_ensemble(args.prepared, args.out, args.seed, args.max_train, args.max_meta, args.epochs, args.feature_set)
    elif args.command == "freeze":
        from .final_eval import freeze_selection
        freeze_selection(args.full,args.nids,args.out)
    elif args.command == "final-test":
        from .final_eval import run_final
        run_final(args.prepared,args.frozen,args.out)
    elif args.command == "explain":
        from .explain import run_explain
        run_explain(args.prepared,args.frozen,args.out)
    elif args.command == "export-nids":
        from .deploy import export_nids
        export_nids(args.prepared,args.frozen,args.final,args.out)
    elif args.command == "red-audit":
        from .red_audit import run_red_audit
        run_red_audit(args.prepared,args.bundle,args.out)
    elif args.command == "train-context":
        from .context_train import train_context
        train_context(args.prepared,args.out)
    elif args.command == "export-dual":
        from .dual_deploy import export_dual
        export_dual(args.prepared,args.frozen,args.final,args.out)
    else:
        from .study import run_study
        run_study(args.prepared, args.out, args.seed, args.max_train)


if __name__ == "__main__":
    main()
