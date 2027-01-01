"""Mini MLP TensorFlow/Keras, indépendant du MLP PyTorch déployé."""
import argparse
import json
from pathlib import Path


def run(prepared, out, seed=42, max_train=60000, max_eval=30000, epochs=6):
    import os
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL","2")
    os.environ.setdefault("TF_NUM_INTRAOP_THREADS","2")
    os.environ.setdefault("TF_NUM_INTEROP_THREADS","2")
    import tensorflow as tf
    import numpy as np
    import pandas as pd
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from .benchmark import choose_threshold,binary_metrics
    from .robustness import matching_frames
    from .ensemble import NIDS_FEATURES
    from .common import sha256_file
    tf.keras.utils.set_random_seed(seed)
    out.mkdir(parents=True,exist_ok=False)
    frames,removed=matching_frames(prepared,seed,max_train,max_eval)
    train,val,test=(frames[s] for s in ("train","validation","test"))
    pre=make_pipeline(SimpleImputer(strategy="median"),StandardScaler()).fit(train[NIDS_FEATURES])
    x,v,t=[np.clip(pre.transform(f[NIDS_FEATURES]),-20,20).astype("float32") for f in (train,val,test)]
    y,yv,yt=[f.label.to_numpy(dtype="float32") for f in (train,val,test)]
    model=tf.keras.Sequential([tf.keras.Input(shape=(len(NIDS_FEATURES),)),
         tf.keras.layers.Dense(128,activation="relu"),tf.keras.layers.Dropout(.15),
         tf.keras.layers.Dense(64,activation="relu"),tf.keras.layers.Dense(1,activation="sigmoid")])
    model.compile(optimizer=tf.keras.optimizers.Adam(.001),loss="binary_crossentropy")
    weight=float(np.sqrt((len(y)-y.sum())/y.sum()))
    history=model.fit(x,y,validation_data=(v,yv),batch_size=1024,epochs=epochs,
                      class_weight={0:1.,1:weight},verbose=2)
    score_val=model.predict(v,batch_size=4096,verbose=0).ravel()
    threshold=choose_threshold(yv,score_val)[0]
    score_test=model.predict(t,batch_size=4096,verbose=0).ravel()
    metrics=binary_metrics(yt,(score_test>=threshold).astype(int),score_test)
    model.save(out/"mini_mlp.keras")
    import joblib
    joblib.dump(pre,out/"preprocessor.joblib")
    summary={"framework":"TensorFlow/Keras","version":tf.__version__,"architecture":[7,128,64,1],
             "scope":"Mini-exercice 7.7, nouvelle expérience historique auxiliaire; pas un remplacement du MLP PyTorch déjà déployé.",
             "sizes":{n:len(f) for n,f in frames.items()},"seed":seed,"epochs":epochs,
             "threshold":float(threshold),"positive_class_weight":weight,"metrics":metrics,
             "history":history.history,"invalid_original_rows_excluded":removed,
             "prepared_manifest_sha256":sha256_file(prepared/"manifest.json")}
    (out/"summary.json").write_text(json.dumps(summary,indent=2,default=float,allow_nan=False),encoding="utf-8")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(8,4.3),layout="constrained")
    ax.plot(range(1,epochs+1),history.history["loss"],"o-",label="Train",color="#087D80")
    ax.plot(range(1,epochs+1),history.history["val_loss"],"o-",label="Validation",color="#45617A")
    ax.set(title="Mini MLP Keras — apprentissage",xlabel="Époque",ylabel="Binary cross-entropy")
    ax.grid(alpha=.2);ax.legend()
    fig.savefig(out/"tensorflow_learning.png",dpi=180,bbox_inches="tight")
    print(json.dumps({k:v for k,v in summary.items() if k!="history"},indent=2,default=float))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepared",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--max-train",type=int,default=60000)
    p.add_argument("--max-eval",type=int,default=30000)
    p.add_argument("--epochs",type=int,default=6)
    a=p.parse_args()
    run(a.prepared,a.out,max_train=a.max_train,max_eval=a.max_eval,epochs=a.epochs)
