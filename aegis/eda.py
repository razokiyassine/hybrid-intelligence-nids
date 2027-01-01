"""Visual exploration with all fitted transformations restricted to train."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.decomposition import PCA
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from .common import load_prepared, new_output, sample_train, versions, write_json


def save(fig, path: Path):
    fig.tight_layout()
    fig.savefig(path, dpi=170, bbox_inches="tight")
    plt.close(fig)


def run_eda(prepared: Path, out: Path, seed: int = 42) -> None:
    manifest, features, frames = load_prepared(prepared)
    out = new_output(out)
    train = frames["train"]
    coverage = pd.DataFrame({s: f.family.value_counts() for s, f in frames.items()}).fillna(0).astype(int)
    coverage.to_csv(out / "class_support.csv")
    fig, ax = plt.subplots(figsize=(11, 5.5))
    coverage.plot.bar(ax=ax, logy=True)
    ax.set(ylabel="Nombre de flux (échelle log.)", title="Support de chaque famille par partition")
    save(fig, out / "01_class_distribution.png")
    missing = train[features].isna().mean().mul(100).sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(10, 7))
    missing.head(20).sort_values().plot.barh(ax=ax, color="#ca7740")
    ax.set(title="Valeurs manquantes — train, 20 premières variables", xlabel="% de valeurs manquantes")
    save(fig, out / "02_missing_values.png")
    chosen = features[:min(20, len(features))]
    sample = sample_train(train, min(50_000, len(train)), seed)
    corr = sample[chosen].corr(method="spearman")
    fig, ax = plt.subplots(figsize=(12, 10))
    heat = ax.imshow(corr.to_numpy(), cmap="coolwarm", vmin=-1, vmax=1)
    ax.set_xticks(range(len(chosen)), chosen, rotation=90, fontsize=7)
    ax.set_yticks(range(len(chosen)), chosen, fontsize=7)
    ax.set_title("Corrélations de Spearman — sous-ensemble train")
    fig.colorbar(heat, ax=ax)
    save(fig, out / "03_correlations.png")
    hist_cols = [c for c in ("IN_BYTES", "OUT_BYTES", "IN_PKTS", "OUT_PKTS", "FLOW_DURATION_MILLISECONDS", "SRC_TO_DST_IAT_AVG") if c in features]
    fig, axs = plt.subplots(2, 3, figsize=(12, 7))
    for ax, c in zip(axs.flat, hist_cols):
        for binary, name, color in [(0, "normal", "#2879b5"), (1, "attaque", "#cb563d")]:
            values = np.log1p(sample.loc[sample.label == binary, c].dropna().to_numpy())
            if len(values):
                ax.hist(values, bins=35, density=True, histtype="step", label=name, color=color)
        ax.set_title(c, fontsize=9); ax.set_xlabel("log(1+x)"); ax.legend(fontsize=8)
    for ax in list(axs.flat)[len(hist_cols):]:
        ax.set_visible(False)
    save(fig, out / "04_feature_histograms.png")
    fig, ax = plt.subplots(figsize=(10, 5.5))
    box_data = [np.log1p(sample[c].dropna().to_numpy()) for c in hist_cols]
    ax.boxplot(box_data, tick_labels=hist_cols, showfliers=False)
    ax.tick_params(axis="x", rotation=25, labelsize=8)
    ax.set(ylabel="log(1+x)", title="Dispersion des caractéristiques du train (hors points extrêmes)")
    save(fig, out / "05_boxplots.png")
    pre = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler())
    pca_train = pre.fit_transform(sample[features])
    pca = PCA(random_state=seed).fit(pca_train)
    p = pca.transform(pca_train)
    explained = np.nan_to_num(pca.explained_variance_ratio_)
    cumulative = explained.cumsum()
    fig, ax = plt.subplots(figsize=(8, 5))
    x = np.arange(1, len(explained)+1)
    ax.bar(x, explained, alpha=.55, label="Variance par composante")
    ax.plot(x, cumulative, marker=".", label="Variance cumulée")
    ax.axhline(.9, ls="--", color="gray", label="90 %")
    ax.set(xlabel="Composante principale", ylabel="Proportion", title="PCA — ajustée sur un échantillon du train")
    ax.legend(); save(fig, out / "06_pca_variance.png")
    if p.shape[1] >= 2:
        fig, ax = plt.subplots(figsize=(8, 6))
        for binary, name, color in [(0, "normal", "#2879b5"), (1, "attaque", "#cb563d")]:
            mask = sample.label.to_numpy() == binary
            ax.scatter(p[mask, 0], p[mask, 1], s=5, alpha=.25, label=name, color=color)
        ax.set(xlabel="PC1", ylabel="PC2", title="PCA 2D — projection du sous-ensemble train")
        ax.legend(); save(fig, out / "07_pca_2d.png")
    write_json(out / "manifest.json", {"dataset": manifest["dataset"], "source_sha256": manifest["source_sha256"],
               "seed": seed, "sample_rows": len(sample), "pca_explained_variance": explained.tolist(),
               "pca_components_for_90pct": int(np.searchsorted(cumulative, .90) + 1) if cumulative[-1] >= .90 else None,
               "features": features, "versions": versions()})
    print(f"Figures EDA : {out}", flush=True)
