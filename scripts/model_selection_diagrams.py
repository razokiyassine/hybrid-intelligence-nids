"""Build pedagogical comparison figures from the recorded validation metrics."""
from pathlib import Path
import csv
import json
import shutil
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/"artifacts"
CAP=ROOT/"captures"
LABELS={"always_normal":"Toujours normal","logistic":"Régression logistique","decision_tree":"Decision Tree",
        "random_forest":"Random Forest","hist_gradient":"Histogram GB","isolation_forest":"Isolation Forest",
        "kmeans_distance":"MiniBatch K-means","mlp":"MLP","autoencoder":"Autoencoder",
        "rf":"Random Forest","gb":"Histogram GB","ae":"Autoencoder","stack_trees":"Stacking arbres",
        "stack_supervised":"Stacking supervisé","stack_ae_trees":"Stacking arbres + AE",
        "stack_hybrid":"Stacking hybride (4)","hard_vote":"Vote dur","soft_vote":"Vote doux"}
BASE={"random_forest","hist_gradient","mlp","autoencoder","rf","gb","ae"}
TEAL="#087d80"; NAVY="#17324d"; GREY="#a8b8c5"; LIGHT="#edf4f3"


def read_csv(path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))


def plot_robustness(summary):
    fig,axs=plt.subplots(1,2,figsize=(11,4.2),layout="constrained")
    labels=["Propre","10 ms","100 ms"]
    for name,color,label in (("rf_control",NAVY,"RF contrôle"),("rf_defended",TEAL,"RF augmenté")):
        rows=[next(x for x in summary["metrics"] if x["model"]==name and x["scenario"]==s)
              for s in ("clean","resolution_10ms","resolution_100ms")]
        ys=np.array([float(x["f1_attack"])*100 for x in rows])
        fs=np.array([x["fn"] for x in rows])
        axs[0].plot(labels,ys,"o-",lw=2,label=label,color=color)
        axs[1].plot(labels,fs,"o-",lw=2,label=label,color=color)
        for i,(a,b) in enumerate(zip(ys,fs)):
            axs[0].annotate(f"{a:.3f} %",(i,a),xytext=(0,9 if name=="rf_control" else -13),textcoords="offset points",ha="center",color=color,fontsize=10)
            axs[1].annotate(str(b),(i,b),xytext=(0,9),textcoords="offset points",ha="center",color=color,fontsize=10)
    axs[0].set_ylim(min(x["f1_attack"] for x in summary["metrics"])*100-.06,max(x["f1_attack"] for x in summary["metrics"])*100+.09)
    axs[0].set_title("F1 attaque (axe agrandi)")
    axs[1].set_ylim(0,19);axs[1].set_yticks([0,5,10,15]);axs[1].set_title("Faux négatifs (sur 4 550 attaques)")
    for ax in axs:ax.set_xlim(-.22,2.22);ax.grid(alpha=.2);ax.legend(loc="lower left");ax.spines[["top","right"]].set_visible(False)
    fig.suptitle("Robustesse expérimentale : 50 000 flux historiques",fontsize=15,fontweight="bold",color=NAVY)
    fig.savefig(CAP/"D15_Robustesse.png",dpi=200,bbox_inches="tight",pad_inches=.15);plt.close(fig)


def plot_diversity(summary):
    rows=summary["rf_relative"]
    fig,ax=plt.subplots(figsize=(10,4.6),layout="constrained")
    y=np.arange(len(rows))
    recovered=np.array([x["rf_misses_flagged_by_model"] for x in rows])
    missed=np.array([x["common_misses"] for x in rows])
    ax.barh(y,recovered,color=TEAL,label="Signalés par cet autre modèle")
    ax.barh(y,missed,left=recovered,color="#b7c8cc",label="Manqués par les deux")
    for i,(a,b) in enumerate(zip(recovered,missed)):
        if a:ax.text(a/2,i,str(a),ha="center",va="center",color="white",fontweight="bold")
        if b:ax.text(a+b/2,i,str(b),ha="center",va="center",color=NAVY,fontweight="bold")
    ax.set_yticks(y,[LABELS[x["model"]] for x in rows]);ax.invert_yaxis()
    ax.set_xlim(0,max(x["rf_misses"] for x in rows)*1.04)
    ax.set_xlabel("Attaques manquées par RF (validation)")
    ax.legend(loc="upper center",bbox_to_anchor=(.5,-.18),ncols=2,frameon=False)
    ax.set_title(f"Recouvrement des {rows[0]['rf_misses']} faux négatifs RF",fontsize=15,fontweight="bold",color=NAVY)
    ax.spines[["top","right"]].set_visible(False)
    fig.savefig(CAP/"D19_Complementarite_Erreurs.png",dpi=200,bbox_inches="tight",pad_inches=.15);plt.close(fig)


def generate():
    CAP.mkdir(exist_ok=True)
    result=[]
    for folder in ("benchmark_validation","advanced_validation","deep_validation"):
        manifest=json.loads((ART/folder/"manifest.json").read_text(encoding="utf-8"))
        assert len(manifest["features"])==47 and manifest["validation_rows"]==345229
        assert manifest["train_rows"]==200000
        result+=read_csv(ART/folder/"binary_metrics.csv")
    result.sort(key=lambda x:float(x["f1_attack"]),reverse=True)
    names=[LABELS[x["model"]] for x in result]
    colors=[TEAL if x["model"] in BASE else GREY for x in result]
    f1=np.array([float(x["f1_attack"])*100 for x in result])
    fp=np.array([int(x["fp"]) for x in result])
    fn=np.array([int(x["fn"]) for x in result])
    # F1 chart has a zero-based scale; exact numbers reveal the small differences.
    fig,axs=plt.subplots(1,3,figsize=(13,6),gridspec_kw={"width_ratios":[2.7,1.25,1.25]},layout="constrained")
    y=np.arange(len(result))
    axs[0].barh(y,f1,color=colors,height=.65)
    axs[0].set_yticks(y,names)
    axs[0].invert_yaxis();axs[0].set_xlim(0,115)
    axs[0].set_xlabel("F1 attaque (%)")
    for i,v in enumerate(f1):axs[0].text(v+1.2,i,f"{v:.3f}",va="center",fontsize=10,color=NAVY)
    for ax,vals,title in [(axs[1],fp,"Faux positifs"),(axs[2],fn,"Faux négatifs")]:
        # log1p keeps zeros visible and accommodates five orders of magnitude.
        ax.barh(y,np.log10(vals+1),color=colors,height=.65)
        ax.set_ylim(axs[0].get_ylim());ax.set_yticks([])
        ax.set_xlim(0,5.6);ax.set_xticks([0,1,2,3,4,5],["0","9","99","999","9 999","99 999"],rotation=35,ha="right")
        ax.set_xlabel(title+" (échelle log)")
        for i,v in enumerate(vals):ax.text(np.log10(v+1)+.07,i,f"{v:,}".replace(","," "),va="center",fontsize=10,color=NAVY)
    for ax in axs:
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(axis="x",color="#dfe9ea",linewidth=.6);ax.set_axisbelow(True)
    fig.suptitle("Benchmark initial : 47 variables, 345 229 flux de validation",fontsize=17,fontweight="bold",color=NAVY)
    fig.text(.5,-.015,"Vert : les quatre architectures retenues pour l'expérience de stacking. DBSCAN : exploration séparée, pas de F1 binaire.",ha="center",fontsize=11,color=NAVY)
    fig.savefig(CAP/"D17_Benchmark_Initial.png",dpi=200,bbox_inches="tight",pad_inches=.15);plt.close(fig)

    ens=read_csv(ART/"ensemble_nids/binary_metrics.csv")
    order=["rf","gb","mlp","ae","stack_trees","stack_supervised","stack_ae_trees","stack_hybrid"]
    rows=[next(x for x in ens if x["model"]==name) for name in order]
    fig,ax=plt.subplots(figsize=(10.5,5.5),layout="constrained")
    y=np.arange(len(rows)); values=[float(x["f1_attack"])*100 for x in rows]
    colors=[TEAL if x["model"]=="stack_hybrid" else NAVY if x["model"]=="rf" else GREY for x in rows]
    ax.barh(y,values,color=colors,height=.63)
    ax.set_yticks(y,[LABELS[x["model"]] for x in rows]);ax.invert_yaxis()
    ax.set_xlim(0,128);ax.set_xticks([0,25,50,75,100]);ax.set_xlabel("F1 attaque (%)")
    for i,(v,x) in enumerate(zip(values,rows)):ax.text(v+1.0,i,f"{v:.3f} %",va="center",fontsize=11,color=NAVY)
    ax.axhline(3.5,color="#aabbbd",lw=1)
    ax.grid(axis="x",color="#dfe9ea");ax.set_axisbelow(True);ax.spines[["top","right"]].set_visible(False)
    ax.set_title("Validation NIDS : 7 variables",fontsize=17,fontweight="bold",color=NAVY,pad=15)
    fig.text(.5,-.025,"Même validation, entraînement révisé. RF : référence sélectionnée ; hybride complet : comparateur.",ha="center",fontsize=11,color=NAVY)
    fig.savefig(CAP/"D18_Selection_Stacking_NIDS.png",dpi=200,bbox_inches="tight",pad_inches=.15);plt.close(fig)
    # Preserve exact original filenames for the first benchmark plots.
    for name in ["binary_comparison.png","roc_validation.png","precision_recall_validation.png",
                 "confusion_random_forest.png","confusion_logistic.png","confusion_decision_tree.png","confusion_isolation_forest.png"]:
        source=ART/"benchmark_validation"/name
        target=CAP/name
        if not target.exists():shutil.copy2(source,target)
        elif target.read_bytes()!=source.read_bytes():raise ValueError(f"Capture existante différente : {name}")
    out=ART/"model_selection_v3";out.mkdir(exist_ok=True)
    (out/"summary.json").write_text(json.dumps({"scope":"validation historique, pas réseau réel","initial":result,"nids":rows},indent=2,ensure_ascii=False),encoding="utf-8")
    print("D17 et D18 : comparaisons générées à partir des CSV originaux.")


if __name__=="__main__":generate()
