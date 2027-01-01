"""CPU PyTorch MLP and normal-only autoencoder, selected on validation only."""
from pathlib import Path
import time
import copy
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import f1_score
from .advanced import scaled, record_binary, record_multi
from .common import load_prepared, new_output, sample_train, versions, write_json
from .eda import save


def run_deep(prepared: Path, out: Path, seed: int, max_train: int, epochs: int):
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, TensorDataset
    if epochs < 1:
        raise ValueError("epochs must be positive")
    torch.manual_seed(seed); torch.set_num_threads(2)
    manifest, features, frames = load_prepared(prepared)
    train = sample_train(frames["train"], max_train, seed); val = frames["validation"]
    out = new_output(out); models = out / "models"; models.mkdir()
    x, v = train[features], val[features]
    classes = sorted(train.family.unique().tolist()); lookup = {c:i for i,c in enumerate(classes)}
    if not set(val.family).issubset(lookup) or "benign" not in lookup:
        raise ValueError("Training sample must cover every validation family and benign")
    y_train = np.array([lookup[c] for c in train.family], dtype=np.int64)
    y_val = np.array([lookup[c] for c in val.family], dtype=np.int64)
    binary = val.label.to_numpy(); d = len(features)
    rows, multi, thresholds = [], [], {}

    def transform(pre, frame):
        # Deterministic clipping of standardized extremes, identical at inference.
        return torch.from_numpy(np.clip(pre.transform(frame), -20, 20).astype(np.float32))

    def batches(*tensors, shuffle=False, size=1024):
        return DataLoader(TensorDataset(*tensors), batch_size=size, shuffle=shuffle,
                          generator=torch.Generator().manual_seed(seed))

    def collect(model, values, reconstruct=False):
        model.eval(); output = []
        with torch.no_grad():
            for (xb,) in batches(values, size=8192):
                z = model(xb)
                output.append(((z-xb).square().mean(dim=1) if reconstruct else z).numpy())
        return np.concatenate(output)

    pre = scaled().fit(x); xt, xv = transform(pre, x), transform(pre, v)
    yt, yv = torch.from_numpy(y_train), torch.from_numpy(y_val)
    counts = np.bincount(y_train, minlength=len(classes)); weights = 1 / np.sqrt(counts.astype(float)); weights /= weights.mean()
    mlp = nn.Sequential(nn.Linear(d,128), nn.ReLU(), nn.Dropout(.15), nn.Linear(128,64), nn.ReLU(), nn.Linear(64,len(classes)))
    criterion = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32))
    opt = torch.optim.Adam(mlp.parameters(), lr=.001)
    history = []; best, best_state, stale = -1., None, 0; begin = time.perf_counter()
    loader = batches(xt, yt, shuffle=True)
    for epoch in range(1, epochs+1):
        mlp.train(); total = 0.; weight_total = 0.
        for xb, yb in loader:
            opt.zero_grad(); loss = criterion(mlp(xb), yb); loss.backward(); opt.step()
            wb = float(criterion.weight[yb].sum()); total += loss.item()*wb; weight_total += wb
        logits = collect(mlp, xv); pred = logits.argmax(axis=1)
        macro = f1_score(y_val, pred, labels=list(range(len(classes))), average="macro", zero_division=0)
        val_loss = float(criterion(torch.from_numpy(logits), yv))
        train_logits = collect(mlp, xt)
        train_macro = f1_score(y_train, train_logits.argmax(axis=1), labels=list(range(len(classes))), average="macro", zero_division=0)
        history.append(dict(epoch=epoch, train_loss=total/weight_total, validation_loss=val_loss, train_f1_macro=train_macro, validation_f1_macro=macro))
        print(f"MLP epoch {epoch}: validation macro F1={macro:.4f}", flush=True)
        if macro > best+1e-6:
            best, best_state, best_epoch, stale = macro, copy.deepcopy(mlp.state_dict()), epoch, 0
        else:
            stale += 1
            if stale >= 3: break
    mlp.load_state_dict(best_state); fit = time.perf_counter()-begin
    torch.save(mlp.state_dict(), models / "mlp.pt"); joblib.dump(pre, models / "mlp_preprocess.joblib")
    t = time.perf_counter(); logits = collect(mlp, xv); prob = torch.softmax(torch.from_numpy(logits), dim=1).numpy(); score = 1-prob[:,lookup["benign"]]; elapsed = time.perf_counter()-t
    row, threshold = record_binary(out, "mlp", binary, score, fit, elapsed); rows.append(row); thresholds["mlp"] = threshold
    multi.append(record_multi(out, "mlp", val.family.to_numpy(), np.asarray(classes)[logits.argmax(axis=1)], fit))
    h = pd.DataFrame(history); h.to_csv(out / "mlp_history.csv", index=False)
    fig, axs = plt.subplots(1,2,figsize=(11,4.5))
    for c in ["train_loss","validation_loss"]: axs[0].plot(h.epoch,h[c],"o-",label=c)
    for c in ["train_f1_macro","validation_f1_macro"]: axs[1].plot(h.epoch,h[c],"o-",label=c)
    for ax in axs: ax.axvline(best_epoch,ls="--",color="gray"); ax.set_xlabel("Epoch"); ax.legend(fontsize=8)
    axs[0].set_title("MLP - weighted cross entropy"); axs[1].set_title("MLP - macro F1")
    save(fig,out / "mlp_learning_curves.png")
    del xt, xv, train_logits, logits, prob, loader

    normal = x.loc[train.label==0]; pre_ae = scaled().fit(normal)
    a, b = transform(pre_ae, normal), transform(pre_ae, v)
    normal_mask = binary==0
    ae = nn.Sequential(nn.Linear(d,64), nn.ReLU(), nn.Linear(64,16), nn.ReLU(), nn.Linear(16,64), nn.ReLU(), nn.Linear(64,d))
    opt = torch.optim.Adam(ae.parameters(), lr=.001); mse = nn.MSELoss(); history = []
    best, stale, best_state = float("inf"), 0, None; begin = time.perf_counter(); loader = batches(a, shuffle=True)
    for epoch in range(1,epochs+1):
        ae.train(); total = 0.
        for (xb,) in loader:
            opt.zero_grad(); loss = mse(ae(xb), xb); loss.backward(); opt.step(); total += loss.item()*len(xb)
        val_loss = float(collect(ae,b[normal_mask],True).mean())
        history.append(dict(epoch=epoch, train_loss=total/len(a), validation_normal_loss=val_loss))
        print(f"Autoencoder epoch {epoch}: validation normal MSE={val_loss:.6f}", flush=True)
        if val_loss < best-1e-7:
            best,best_state,ae_epoch,stale = val_loss,copy.deepcopy(ae.state_dict()),epoch,0
        else:
            stale+=1
            if stale>=3: break
    ae.load_state_dict(best_state); fit=time.perf_counter()-begin
    torch.save(ae.state_dict(), models / "autoencoder.pt"); joblib.dump(pre_ae, models / "autoencoder_preprocess.joblib")
    t=time.perf_counter(); score=collect(ae,b,True); elapsed=time.perf_counter()-t
    row, threshold=record_binary(out,"autoencoder",binary,score,fit,elapsed); rows.append(row); thresholds["autoencoder"]=threshold
    h=pd.DataFrame(history); h.to_csv(out / "autoencoder_history.csv",index=False)
    fig,ax=plt.subplots(figsize=(8,4.5))
    for c in ["train_loss","validation_normal_loss"]: ax.plot(h.epoch,h[c],"o-",label=c)
    ax.axvline(ae_epoch,ls="--",color="gray"); ax.set(xlabel="Epoch",ylabel="MSE",title="Autoencoder - normal reconstruction"); ax.legend(); save(fig,out / "autoencoder_learning_curves.png")
    fig,ax=plt.subplots(figsize=(8,4.5))
    for k,name in [(0,"Normal"),(1,"Attack")]: ax.hist(np.log1p(score[binary==k]),bins=50,density=True,alpha=.45,label=name)
    ax.axvline(np.log1p(threshold["threshold"]),ls="--",color="black",label="Validation threshold")
    ax.set(xlabel="log(1 + reconstruction MSE)",ylabel="Density",title="Autoencoder anomaly scores"); ax.legend(); save(fig,out / "autoencoder_score_distribution.png")
    pd.DataFrame(rows).to_csv(out / "binary_metrics.csv",index=False); pd.DataFrame(multi).to_csv(out / "multiclass_metrics.csv",index=False)
    write_json(out / "thresholds.json",thresholds)
    write_json(out / "manifest.json",dict(dataset=manifest["dataset"],source_sha256=manifest["source_sha256"],features=features,classes=classes,
        train_rows=len(train),validation_rows=len(val),seed=seed,epochs_max=epochs,mlp_best_epoch=best_epoch,autoencoder_best_epoch=ae_epoch,
        mlp_layers=[d,128,64,len(classes)],autoencoder_layers=[d,64,16,64,d],mlp_class_weights=weights.tolist(),standardized_clip=[-20,20],
        evaluation_split="validation",threshold_selection="validation_only",test_used_for_evaluation=False,torch_version=str(torch.__version__),versions=versions()))
    print(pd.DataFrame(rows)[["model","accuracy","f1_attack","recall_attack","fpr"]].to_string(index=False),flush=True)
