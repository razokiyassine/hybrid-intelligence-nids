"""SHAP explanations on validation data for frozen tree candidates."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.pipeline import Pipeline
from .common import load_prepared, new_output, write_json, sha256_file
from .final_eval import read_json, verify_run, Predictor
from .eda import save


def run_explain(prepared: Path, frozen: Path, out: Path, seed: int=42):
    import shap
    source,_,frames=load_prepared(prepared); val=frames["validation"]
    selected=read_json(frozen/"selection.json"); out=new_output(out); summaries={}
    for role,spec in selected["runs"].items():
        root,m=verify_run(spec); name=spec["selection"]["selected_binary"]
        if source["source_sha256"]!=spec["source_sha256"]: raise ValueError("Dataset mismatch")
        if name not in ("rf","gb"): raise ValueError("This TreeSHAP experiment requires a selected tree model")
        model=Predictor(root,m).load(name); features=m["features"]
        # Balanced sample for visualization; not a prevalence/performance estimate.
        sample=pd.concat([g.sample(n=min(250,len(g)),random_state=seed) for _,g in val.groupby("label")]); x=sample[features]
        if isinstance(model,Pipeline): tree=model[-1]; transform=lambda f:model[:-1].transform(f)
        else: tree=model; transform=lambda f:f.to_numpy()
        explainer=shap.TreeExplainer(tree,model_output="raw")
        pos=list(tree.classes_).index(1)
        def explain(frame):
            a=np.asarray(transform(frame)); raw=explainer(a)
            values=np.asarray(raw.values); base=np.asarray(raw.base_values)
            if values.ndim==3: values=values[:,:,pos]; base=base[:,pos] if base.ndim==2 else base[pos]
            return shap.Explanation(values=values,base_values=base,data=a,feature_names=features)
        e=explain(x); importance=pd.Series(np.abs(e.values).mean(0),index=features).sort_values(ascending=False)
        importance.rename("mean_abs_shap").to_csv(out/f"{role}_shap_importance.csv")
        shap.plots.bar(e,max_display=15,show=False); plt.gcf().suptitle(f"{role}: {name} - global SHAP",fontsize=12); save(plt.gcf(),out/f"{role}_shap_bar.png")
        shap.plots.beeswarm(e,max_display=15,show=False); save(plt.gcf(),out/f"{role}_shap_beeswarm.png")
        score=model.predict_proba(val[features])[:,list(model.classes_).index(1)]; y=val.label.to_numpy(); threshold=spec["thresholds"][name]; pred=score>=threshold
        local={}
        for case,mask in [("TP",(y==1)&pred),("TN",(y==0)&~pred),("FP",(y==0)&pred),("FN",(y==1)&~pred)]:
            ids=np.flatnonzero(mask)
            if not len(ids): continue
            i=int(ids[0]); ee=explain(val.iloc[[i]][features]); shap.plots.waterfall(ee[0],max_display=10,show=False); save(plt.gcf(),out/f"{role}_shap_{case}.png")
            local[case]={"validation_row":i,"score":float(score[i]),"threshold":threshold,"truth":int(y[i]),"prediction":int(pred[i])}
        comparator=spec["selection"]["stack_comparator"]; meta=Predictor(root,m).load(comparator)
        weights=pd.Series(meta[-1].coef_[0],index=m["stack_models"][comparator]); weights.rename("standardized_logit_coefficient").to_csv(out/f"{role}_meta_coefficients.csv")
        fig,ax=plt.subplots(figsize=(7,4)); weights.plot.bar(ax=ax); ax.axhline(0,color="gray"); ax.set(title=f"{comparator} - standardized score coefficients",ylabel="Logistic coefficient"); save(fig,out/f"{role}_meta_coefficients.png")
        summaries[role]={"model":name,"sample_rows":len(sample),"sample_by_label":sample.label.value_counts().to_dict(),"top_features":importance.head(5).index.tolist(),"output_units":"raw log odds" if name=="gb" else "class-1 probability","local_examples":local,"stack_comparator":comparator}
        print(f"SHAP {role}: {name}, {len(sample)} validation rows",flush=True)
    write_json(out/"manifest.json",dict(selection_sha256=sha256_file(frozen/"selection.json"),explanation_split="validation",seed=seed,shap_version=shap.__version__,results=summaries))
