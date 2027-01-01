"""Freeze validation-selected candidates and evaluate the untouched temporal test."""
from pathlib import Path
import json
import time
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import ConfusionMatrixDisplay, roc_curve, precision_recall_curve, classification_report, accuracy_score, f1_score
from .benchmark import binary_metrics
from .common import new_output, load_prepared, sha256_file, write_json
from .eda import save


def read_json(path): return json.loads(Path(path).read_text(encoding="utf-8"))


def freeze_selection(full: Path, nids: Path, out: Path):
    runs={}
    for role,root in [("research",full),("nids",nids)]:
        m=read_json(root/"manifest.json")
        if m["evaluation_split"]!="validation" or m["test_used_for_evaluation"]: raise ValueError("Only validation runs may be frozen")
        if m["feature_set"] != ("full" if role=="research" else "nids"): raise ValueError("Unexpected feature set for frozen role")
        tab=pd.read_csv(root/"binary_metrics.csv").sort_values(["f1_attack","fpr"],ascending=[False,True])
        chosen=str(tab.iloc[0].model); stack=str(tab.loc[tab.model.str.startswith("stack_")].iloc[0].model)
        if chosen!=m["best_validation_model"]: raise ValueError("Selection does not match run manifest")
        selection={"selected_binary":chosen,"stack_comparator":stack}
        files={"manifest.json","binary_metrics.csv"}
        for name in set([chosen,stack]):
            for dep in m["dependencies"][name]:
                if dep in ("rf","gb"): files.add(f"models/{dep}.joblib")
                else: files.update([f"models/{dep}.pt",f"models/{dep}_preprocess.joblib"])
            if name.startswith("stack_"): files.add(f"models/{name}.joblib")
        if role=="research":
            multi=pd.read_csv(root/"multiclass_metrics.csv").sort_values("f1_macro",ascending=False)
            name=str(multi.iloc[0].model); selection["selected_multiclass"]=name
            files.update(["multiclass_metrics.csv",f"models/{name}.joblib"])
        runs[role]={"run_dir":str(root),"features":m["features"],"selection":selection,
                    "thresholds":{k:m["thresholds"][k] for k in {chosen,stack}},"source_sha256":m["source_sha256"],
                    "hashes":{p:sha256_file(root/p) for p in sorted(files)}}
    if runs["research"]["source_sha256"]!=runs["nids"]["source_sha256"]: raise ValueError("Inconsistent datasets")
    out=new_output(out); write_json(out/"selection.json",{"policy":"max validation F1; tie lower FPR; multiclass macro F1; no test tuning","runs":runs})
    print(json.dumps({k:v["selection"] for k,v in runs.items()},indent=2),flush=True)


def verify_run(spec):
    root=Path(spec["run_dir"])
    for path,digest in spec["hashes"].items():
        if sha256_file(root/path)!=digest: raise ValueError(f"Frozen artifact changed: {path}")
    return root,read_json(root/"manifest.json")


class Predictor:
    """Trusted local trained artifacts; no fit or threshold changes during inference."""
    def __init__(self, root, manifest): self.root=Path(root); self.m=manifest; self.cache={}
    def load(self,name):
        if name not in self.cache: self.cache[name]=joblib.load(self.root/"models"/f"{name}.joblib")
        return self.cache[name]
    def base(self,name,frame):
        if name in ("rf","gb"):
            model=self.load(name); return model.predict_proba(frame)[:,list(model.classes_).index(1)]
        import torch
        from torch import nn
        d=len(self.m["features"]); torch.set_num_threads(2)
        if name not in self.cache:
            if name=="mlp": model=nn.Sequential(nn.Linear(d,128),nn.ReLU(),nn.Dropout(.15),nn.Linear(128,64),nn.ReLU(),nn.Linear(64,1))
            elif name=="ae": model=nn.Sequential(nn.Linear(d,64),nn.ReLU(),nn.Linear(64,16),nn.ReLU(),nn.Linear(16,64),nn.ReLU(),nn.Linear(64,d))
            else: raise ValueError(name)
            model.load_state_dict(torch.load(self.root/"models"/f"{name}.pt",map_location="cpu",weights_only=True)); model.eval()
            self.cache[name]=model
        pre=self.load(f"{name}_preprocess"); model=self.cache[name]
        a=torch.from_numpy(np.clip(pre.transform(frame),*self.m["clip"]).astype(np.float32)); scores=[]
        with torch.no_grad():
            for xb in a.split(8192):
                z=model(xb); scores.append(((z-xb).square().mean(dim=1) if name=="ae" else torch.sigmoid(z).ravel()).numpy())
        return np.concatenate(scores)
    def score(self,name,frame):
        frame=frame[self.m["features"]]
        deps=self.m["dependencies"][name]; z=np.column_stack([self.base(n,frame) for n in deps])
        if name.startswith("stack_"): return self.load(name).predict_proba(z)[:,1]
        if name=="hard_vote": return (z>=np.array([self.m["hard_vote_thresholds"][n] for n in deps])).mean(1)
        if name=="soft_vote": return z@np.asarray(self.m["soft_vote_weights"])
        return z[:,0]


def run_final(prepared: Path, frozen: Path, out: Path):
    selected=read_json(frozen/"selection.json"); source,_,frames=load_prepared(prepared); test=frames["test"]
    out=new_output(out); rows=[]; multi=[]
    for role,spec in selected["runs"].items():
        if source["source_sha256"]!=spec["source_sha256"]: raise ValueError("Dataset differs from frozen selection")
        root,m=verify_run(spec); predictor=Predictor(root,m); y=test.label.to_numpy(); sel=spec["selection"]
        fig,axs=plt.subplots(1,2,figsize=(11,5))
        for name in dict.fromkeys([sel["selected_binary"],sel["stack_comparator"]]):
            print(f"Independent test: {role} / {name}",flush=True)
            t=time.perf_counter(); scores=predictor.score(name,test); elapsed=time.perf_counter()-t
            threshold=spec["thresholds"][name]; pred=(scores>=threshold).astype(int)
            rows.append(dict(role=role,model=name,selected=name==sel["selected_binary"],threshold=threshold,**binary_metrics(y,pred,scores),batch_ms_per_flow=elapsed*1000/len(test)))
            fig2,ax=plt.subplots(figsize=(6,5)); ConfusionMatrixDisplay.from_predictions(y,pred,labels=[0,1],display_labels=["Normal","Attack"],ax=ax,cmap="Blues"); ax.set_title(f"{role}: {name} - independent test"); save(fig2,out/f"{role}_{name}_test_confusion.png")
            fpr,tpr,_=roc_curve(y,scores); p,r,_=precision_recall_curve(y,scores); axs[0].plot(fpr,tpr,label=name); axs[1].plot(r,p,label=name)
        axs[0].set(xlabel="FPR",ylabel="Recall",title="ROC - test"); axs[1].set(xlabel="Recall",ylabel="Precision",title="Precision-recall - test")
        for ax in axs: ax.legend(fontsize=8)
        save(fig,out/f"{role}_test_curves.png")
        if "selected_multiclass" in sel:
            name=sel["selected_multiclass"]; pred=predictor.load(name).predict(test[m["features"]]); labels=sorted(set(test.family)|set(pred))
            multi.append(dict(model=name,accuracy=accuracy_score(test.family,pred),f1_macro=f1_score(test.family,pred,labels=labels,average="macro",zero_division=0),f1_weighted=f1_score(test.family,pred,average="weighted",zero_division=0)))
            write_json(out/"multiclass_report.json",classification_report(test.family,pred,labels=labels,output_dict=True,zero_division=0))
            fig,ax=plt.subplots(figsize=(10,8)); ConfusionMatrixDisplay.from_predictions(test.family,pred,labels=labels,normalize="true",values_format=".2f",xticks_rotation=45,ax=ax,cmap="Blues"); ax.set_title("Multiclass - independent test, recall by class"); save(fig,out/"multiclass_test_confusion.png")
    tab=pd.DataFrame(rows); tab.to_csv(out/"binary_metrics.csv",index=False); pd.DataFrame(multi).to_csv(out/"multiclass_metrics.csv",index=False)
    write_json(out/"manifest.json",dict(selection_sha256=sha256_file(frozen/"selection.json"),source_sha256=source["source_sha256"],test_rows=len(test),fit_on_test=False,thresholds_changed=False))
    print(tab[["role","model","selected","f1_attack","recall_attack","fp","fn"]].to_string(index=False),flush=True)
