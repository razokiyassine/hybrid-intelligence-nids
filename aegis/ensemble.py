"""Temporal, group-purged stacking. Test is not scored by this command."""
from pathlib import Path
import time
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import ConfusionMatrixDisplay, roc_curve, precision_recall_curve
from .advanced import scaled, record_multi
from .benchmark import supervised, binary_metrics, choose_threshold
from .common import load_prepared, new_output, sample_train, versions, write_json
from .eda import save

NIDS_FEATURES = ["PROTOCOL","L4_DST_PORT","IN_BYTES","OUT_BYTES","IN_PKTS","OUT_PKTS","FLOW_DURATION_MILLISECONDS"]


def temporal_stack_split(frame):
    ordered = frame.sort_values("flow_end_ms", kind="stable")
    boundary = int(ordered.flow_end_ms.iloc[int(.8*len(ordered))])
    a = ordered.loc[ordered.flow_end_ms < boundary]
    b = ordered.loc[(ordered.flow_end_ms >= boundary) & (ordered.flow_start_ms >= boundary)]
    overlap = set(a.group_id) & set(b.group_id)
    a = a.loc[~a.group_id.isin(overlap)]; b = b.loc[~b.group_id.isin(overlap)]
    if not len(a) or not len(b) or a.label.nunique()!=2 or b.label.nunique()!=2:
        raise ValueError("Temporal base/meta split lacks both binary classes")
    return a, b, boundary


def enriched_sample(frame, cap, seed):
    """Retain rare cases without duplicating rows; only base training is enriched."""
    if cap <= 0 or len(frame)<=cap: return frame.copy()
    floor = min(1000, max(1, cap//(4*frame.family.nunique())))
    keep = pd.concat([g.sample(n=min(len(g),floor),random_state=seed) for _,g in frame.groupby("family")])
    rest = frame.loc[~frame.index.isin(keep.index)].sample(n=cap-len(keep),random_state=seed)
    return pd.concat([keep,rest]).sample(frac=1,random_state=seed)


def run_ensemble(prepared: Path, out: Path, seed: int, max_train: int, max_meta: int, epochs: int, feature_set: str):
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, TensorDataset
    if epochs < 1: raise ValueError("epochs must be positive")
    torch.set_num_threads(2); torch.manual_seed(seed)
    source, features, frames=load_prepared(prepared)
    if feature_set=="nids":
        if not set(NIDS_FEATURES).issubset(features): raise ValueError("Missing candidate NIDS features")
        features=NIDS_FEATURES.copy()
    pool_a,pool_b,boundary=temporal_stack_split(frames["train"])
    base=enriched_sample(pool_a,max_train,seed); meta=sample_train(pool_b,max_meta,seed); val=frames["validation"]
    x,m,v=base[features],meta[features],val[features]; ym=meta.label.to_numpy(); yv=val.label.to_numpy()
    out=new_output(out); models=out/"models"; models.mkdir()
    sm,sv,cost={}, {}, {}; history=[]
    def remember(name, fun):
        sm[name]=fun(m); t=time.perf_counter(); sv[name]=fun(v); cost[name]=1000*(time.perf_counter()-t)/len(v)
    rf=supervised(seed)["random_forest"]
    gb=HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=31,learning_rate=.1,class_weight="balanced",early_stopping=False,random_state=seed)
    for name,model in [("rf",rf),("gb",gb)]:
        print(f"Base binary model: {name}",flush=True); model.fit(x,base.label)
        joblib.dump(model,models/f"{name}.joblib")
        remember(name,lambda f,model=model: model.predict_proba(f)[:,list(model.classes_).index(1)])

    def tensor(pre,frame): return torch.from_numpy(np.clip(pre.transform(frame),-20,20).astype(np.float32))
    def fit_nn(name, model, a, labels, loss, n_epochs):
        opt=torch.optim.Adam(model.parameters(),lr=.001)
        loader=DataLoader(TensorDataset(a,labels),batch_size=1024,shuffle=True,generator=torch.Generator().manual_seed(seed))
        for epoch in range(1,n_epochs+1):
            model.train(); total=0.
            for xb,yb in loader:
                opt.zero_grad(); err=loss(model(xb),yb); err.backward(); opt.step(); total+=err.item()*len(xb)
            history.append(dict(model=name,epoch=epoch,train_loss=total/len(a)))
            print(f"{name} epoch {epoch}/{n_epochs}: train loss {total/len(a):.5f}",flush=True)
        model.eval(); torch.save(model.state_dict(),models/f"{name}.pt")
    def infer_nn(model,pre,frame,ae=False):
        a=tensor(pre,frame); results=[]; model.eval()
        with torch.no_grad():
            for xb in a.split(8192):
                z=model(xb); results.append(((z-xb).square().mean(dim=1) if ae else torch.sigmoid(z).ravel()).numpy())
        return np.concatenate(results)
    d=len(features); pre=scaled().fit(x); a=tensor(pre,x)
    mlp=nn.Sequential(nn.Linear(d,128),nn.ReLU(),nn.Dropout(.15),nn.Linear(128,64),nn.ReLU(),nn.Linear(64,1))
    positive=int(base.label.sum()); negative=len(base)-positive
    fit_nn("mlp",mlp,a,torch.from_numpy(base.label.to_numpy(dtype=np.float32)).reshape(-1,1),nn.BCEWithLogitsLoss(pos_weight=torch.tensor([(negative/positive)**.5])),min(epochs,8))
    joblib.dump(pre,models/"mlp_preprocess.joblib"); remember("mlp",lambda f:infer_nn(mlp,pre,f)); del a
    normal=x.loc[base.label==0]; pre_ae=scaled().fit(normal); a=tensor(pre_ae,normal)
    ae=nn.Sequential(nn.Linear(d,64),nn.ReLU(),nn.Linear(64,16),nn.ReLU(),nn.Linear(16,64),nn.ReLU(),nn.Linear(64,d))
    fit_nn("ae",ae,a,a,nn.MSELoss(),epochs); joblib.dump(pre_ae,models/"ae_preprocess.joblib"); remember("ae",lambda f:infer_nn(ae,pre_ae,f,True)); del a
    names=["rf","gb","mlp"]; cuts={n:choose_threshold(ym,sm[n])[0] for n in names}
    candidates={n:sv[n] for n in sm}; dependencies={n:[n] for n in sm}; fixed={}
    candidates["hard_vote"]=np.column_stack([sv[n]>=cuts[n] for n in names]).mean(1); dependencies["hard_vote"]=names; fixed["hard_vote"]=.5
    weights=np.array([binary_metrics(ym,(sm[n]>=cuts[n]).astype(int),sm[n])["f1_attack"] for n in names]); weights=weights/weights.sum() if weights.sum() else np.ones(len(names))/len(names)
    candidates["soft_vote"]=np.column_stack([sv[n] for n in names])@weights; dependencies["soft_vote"]=names
    stack_names={"stack_trees":["rf","gb"],"stack_supervised":names,"stack_hybrid":["rf","gb","mlp","ae"],"stack_ae_trees":["rf","gb","ae"]}
    for name,cols in stack_names.items():
        z=np.column_stack([sm[n] for n in cols]); q=np.column_stack([sv[n] for n in cols])
        model=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,random_state=seed))
        model.fit(z,ym); joblib.dump(model,models/f"{name}.joblib")
        candidates[name]=model.predict_proba(q)[:,1]; dependencies[name]=cols
    rows=[]; thresholds={}
    for name,scores in candidates.items():
        threshold=fixed.get(name,choose_threshold(yv,scores)[0]); thresholds[name]=float(threshold)
        pred=(scores>=threshold).astype(int)
        rows.append(dict(model=name,**binary_metrics(yv,pred,scores),threshold=threshold,base_inference_ms_per_flow=sum(cost[n] for n in dependencies[name])))
    tab=pd.DataFrame(rows).sort_values(["f1_attack","fpr"],ascending=[False,True]); tab.to_csv(out/"binary_metrics.csv",index=False)
    best=str(tab.iloc[0].model); best_score=candidates[best]; winner=(best_score>=thresholds[best]).astype(int)
    fig,ax=plt.subplots(figsize=(6,5)); ConfusionMatrixDisplay.from_predictions(yv,winner,labels=[0,1],display_labels=["Normal","Attack"],ax=ax,cmap="Blues"); ax.set_title(f"{best} - validation"); save(fig,out/"ensemble_best_confusion.png")
    fig,axs=plt.subplots(1,2,figsize=(13,5)); tab.set_index("model")[["f1_attack","recall_attack"]].plot.bar(ax=axs[0],ylim=(0,1.05)); tab.set_index("model")[["fp","fn"]].plot.bar(ax=axs[1],logy=True); axs[0].set_title("Validation scores"); axs[1].set_title("False positives / false negatives (log scale)"); save(fig,out/"ensemble_comparison.png")
    fig,axs=plt.subplots(1,2,figsize=(12,5))
    for name,scores in candidates.items():
        fpr,tpr,_=roc_curve(yv,scores); p,r,_=precision_recall_curve(yv,scores); axs[0].plot(fpr,tpr,label=name); axs[1].plot(r,p,label=name)
    axs[0].set(xlabel="FPR",ylabel="Recall",title="ROC validation"); axs[1].set(xlabel="Recall",ylabel="Precision",title="Precision-recall validation"); axs[1].legend(fontsize=7); save(fig,out/"ensemble_curves.png")
    h=pd.DataFrame(history); h.to_csv(out/"ensemble_nn_history.csv",index=False)
    fig,axs=plt.subplots(1,2,figsize=(9,4));
    for ax,(name,part) in zip(axs,h.groupby("model")): ax.plot(part.epoch,part.train_loss,"o-"); ax.set(xlabel="Epoch",ylabel="Loss",title=name)
    save(fig,out/"ensemble_nn_training.png")
    # Multiclass research branch uses the same enriched base but does not claim lab-family compatibility.
    if feature_set=="full":
        multi=[]
        for name,model in [("rf_enriched",supervised(seed)["random_forest"]),("gb_enriched",HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=31,learning_rate=.1,class_weight="balanced",early_stopping=False,random_state=seed))]:
            print(f"Multiclass enriched: {name}",flush=True); t=time.perf_counter(); model.fit(x,base.family); dt=time.perf_counter()-t
            joblib.dump(model,models/f"{name}.joblib"); multi.append(record_multi(out,name,val.family.to_numpy(),model.predict(v),dt))
        pd.DataFrame(multi).to_csv(out/"multiclass_metrics.csv",index=False)
    write_json(out/"manifest.json",dict(dataset=source["dataset"],source_sha256=source["source_sha256"],features=features,feature_set=feature_set,seed=seed,epochs=epochs,
        base_rows=len(base),meta_rows=len(meta),validation_rows=len(val),base_meta_boundary_ms=boundary,base_meta_shared_groups=0,
        base_family_support=base.family.value_counts().to_dict(),meta_family_support=meta.family.value_counts().to_dict(),base_pool_rows=len(pool_a),meta_pool_rows=len(pool_b),
        best_validation_model=best,thresholds=thresholds,hard_vote_thresholds=cuts,soft_vote_weights=weights.tolist(),soft_vote_models=names,stack_models=stack_names,
        dependencies=dependencies,mlp_layers=[d,128,64,1],ae_layers=[d,64,16,64,d],clip=[-20,20],evaluation_split="validation",test_used_for_evaluation=False,
        threshold_selection="validation_only_except_fixed_majority",nids_contract_status="candidate_only_not_validated_against_live_sensor",versions=versions(),torch_version=str(torch.__version__)))
    print(tab[["model","f1_attack","recall_attack","fp","fn"]].to_string(index=False),flush=True)
