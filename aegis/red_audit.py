"""Offline Red Team validation planner: optimize coverage of approved replay categories.
No target selection, attack generation, network execution, or detector-evasion reward.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from .common import load_prepared, new_output, write_json
from .dual_sensor import DualPredictor, FEATURES
from .benchmark import binary_metrics

# Immutable catalogue of labelled dataset replay categories. One credit per category.
CATALOG = ["benign","reconnaissance","analysis","backdoor","dos","exploits",
           "fuzzers","generic","shellcode","worms"]


def train_q(n, seed=42, episodes=4000):
    """State = set of replay categories already covered; action = one replay category.
    Reward new coverage (+1), duplicate (-1). No detection score in reward.
    """
    rng=np.random.default_rng(seed)
    q=np.zeros((1<<n,n),dtype=float)
    full=(1<<n)-1
    history=[]
    for ep in range(episodes):
        state=0
        total=0
        eps=max(.05,.9*(1-ep/episodes))
        for _ in range(n):
            action=int(rng.integers(n)) if rng.random()<eps else int(rng.choice(
                np.flatnonzero(np.isclose(q[state],q[state].max()))))
            nxt=state|(1<<action)
            reward=1.0 if nxt!=state else -1.0
            total+=reward
            target=reward+(0 if nxt==full else .9*q[nxt].max())
            q[state,action]+=.2*(target-q[state,action])
            state=nxt
            if state==full:
                break
        history.append({"episode":ep+1,"reward":total,"categories_covered":state.bit_count()})
    return q,pd.DataFrame(history)


def plan(q,n,seed,method):
    rng=np.random.default_rng(seed)
    state=0
    actions=[]
    for _ in range(n):
        if method=="random":
            action=int(rng.integers(n))
        elif method=="greedy_coverage":
            choices=[i for i in range(n) if not state&(1<<i)]
            action=choices[0] if choices else 0
        else:
            action=int(rng.choice(np.flatnonzero(np.isclose(q[state],q[state].max()))))
        actions.append(action)
        state|=1<<action
    return actions,state.bit_count()


def run_red_audit(prepared:Path,bundle:Path,out:Path):
    source,_,frames=load_prepared(prepared)
    detector=DualPredictor(bundle)
    if source["source_sha256"]!=detector.manifest["source_sha256"]:
        raise ValueError("Dataset mismatch")
    test=frames["test"]
    cats=[name for name in CATALOG if (test.family==name).any()]
    if len(cats)<2:
        raise ValueError("Insufficient scenario coverage")
    q,history=train_q(len(cats))
    out=new_output(out)
    history.to_csv(out/"q_learning_history.csv",index=False)
    np.save(out/"q_table.npy",q)
    comparisons=[]
    for method in ("random","greedy_coverage","q_learning"):
        values=[plan(q,len(cats),seed,method)[1] for seed in range(100)]
        comparisons.append(dict(policy=method,mean_categories=float(np.mean(values)),full_coverage_rate=float(np.mean(np.array(values)==len(cats)))))
    pd.DataFrame(comparisons).to_csv(out/"planner_comparison.csv",index=False)
    actions,_=plan(q,len(cats),42,"q_learning")
    queue=list(dict.fromkeys(actions))
    # Guarantee comprehensive batch auditing independently of learned policy performance.
    remaining=[i for i in range(len(cats)) if i not in queue]
    schedule=queue+remaining
    audit=[]
    for order,i in enumerate(schedule,1):
        name=cats[i]
        frame=test.loc[test.family==name]
        sample=frame.sample(n=min(100,len(frame)),random_state=42)
        scores=detector.score(sample[FEATURES])
        for model in ("rf","stack_hybrid"):
            flags=scores[model]>=detector.manifest["thresholds"][model]
            audit.append(dict(order=order,scenario=name,model=model,flows=len(sample),
                              flagged=int(flags.sum()),flag_rate=float(flags.mean()),
                              expected="normal" if name=="benign" else "attack"))
    df=pd.DataFrame(audit)
    df.to_csv(out/"replay_comparison.csv",index=False)
    write_json(out/"manifest.json",{"scope":"offline labelled historical flow replay only",
      "catalog":cats,"planned_categories":[cats[i] for i in queue],
      "fallback_categories":[cats[i] for i in remaining],"reward":"coverage only, no detector feedback",
      "sample_policy":"up to 100 held-out historical flows per category; not new network captures",
      "limitations":"Q-learning environment is simulated; greedy is optimal by construction; replay uses the previously accessed test partition and is supplementary."})
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(9,4))
    history.reward.rolling(100,min_periods=1).mean().plot(ax=ax,color="#2563eb")
    ax.set(title="Q-learning: coverage reward (100 episode moving average)",xlabel="Episode",ylabel="Reward")
    fig.tight_layout();fig.savefig(out/"q_learning_curve.png",dpi=160);plt.close(fig)
    fig,ax=plt.subplots(figsize=(10,5))
    df.pivot(index="scenario",columns="model",values="flag_rate").plot.bar(ax=ax,ylim=(0,1.05),rot=30)
    ax.set(title="Offline replay: fraction of flagged flows by family",ylabel="Flag rate")
    fig.tight_layout();fig.savefig(out/"red_replay_comparison.png",dpi=160);plt.close(fig)
    print(pd.DataFrame(comparisons).to_string(index=False))
    print(df.to_string(index=False))
    print("Offline audit:",out)
