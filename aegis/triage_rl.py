"""Mini-expérience 7.6 : Q-learning de triage dans un environnement SIMULÉ."""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path
from statistics import mean

ACTIONS = ("ignorer", "analyser", "escalader")
SEED = 42
EPISODES = 4000
HORIZON = 40
EVAL_EPISODES = 300


def state_index(severity, confidence, workload):
    if any(type(i) is not int or not 0 <= i <= 2 for i in (severity, confidence, workload)):
        raise ValueError("Les trois composantes doivent être 0, 1 ou 2")
    return 9 * severity + 3 * confidence + workload


def scenario(seed, horizon=HORIZON):
    """Exogenous events; shared across policies. Labels are synthetic and hidden."""
    rng = random.Random(seed)
    events = []
    for _ in range(horizon):
        severity = rng.choices([0, 1, 2], [0.5, 0.35, 0.15])[0]
        confidence = rng.choices([0, 1, 2], [0.45, 0.35, 0.20])[0]
        probability = min(.95, .025 + .14 * severity + .20 * confidence + .035 * severity * confidence)
        events.append((severity, confidence, rng.random() < probability, rng.random() < .63))
    return events


def transition(action, event, load):
    severity, _, incident, release = event
    # Reward is a pedagogical cost/benefit utility, not a production estimate.
    if action == 0:
        r = -5.0 - 2.0 * severity if incident else 1.1
        work = 0
    elif action == 1:
        r = (2.8 + .25 * severity if incident else -.45) - .25 * load
        work = 1
    elif action == 2:
        r = (3.1 + 1.35 * severity if incident else -2.1) - .65 * load
        work = 2
    else:
        raise ValueError("Action inconnue")
    return r, max(0, min(2, load + work - int(release)))


def reference(s, c, w):
    if s == 2 and c == 2:
        return 2
    if s + c >= 2:
        return 1
    return 0


def train(seed=SEED, episodes=EPISODES):
    q = [[0.0] * 3 for _ in range(27)]
    rng = random.Random(seed)
    history = []
    for episode in range(episodes):
        events = scenario(seed * 100_000 + episode)
        load, rewards = 0, []
        epsilon = max(.04, .8 * (1 - episode / max(1, episodes * .85)))
        for i, event in enumerate(events):
            s, c, _, _ = event
            idx = state_index(s, c, load)
            action = rng.randrange(3) if rng.random() < epsilon else max(range(3), key=q[idx].__getitem__)
            reward, new_load = transition(action, event, load)
            future = 0.0 if i + 1 == len(events) else max(q[state_index(*events[i+1][:2], new_load)])
            q[idx][action] += .12 * (reward + .90 * future - q[idx][action])
            load = new_load
            rewards.append(reward)
        history.append(mean(rewards))
    return q, history


def evaluate(q, seed=SEED, episodes=EVAL_EPISODES):
    policies = {
        "q_learning": lambda s,c,w,r: max(range(3), key=q[state_index(s,c,w)].__getitem__),
        "regle": lambda s,c,w,r: reference(s,c,w),
        "toujours_analyser": lambda s,c,w,r: 1,
        "aleatoire": lambda s,c,w,r: r.randrange(3),
    }
    results = []
    for name, policy in policies.items():
        rewards, ignored_incident, incidents, escalation_benign, benign, counts = [], 0, 0, 0, 0, [0,0,0]
        for trial in range(episodes):
            rng = random.Random(seed + 900_000 + trial)
            load = 0
            for event in scenario(seed * 200_000 + trial):
                s,c,truth,_ = event
                action = policy(s,c,load,rng)
                reward,load = transition(action,event,load)
                rewards.append(reward)
                counts[action] += 1
                incidents += int(truth)
                benign += int(not truth)
                ignored_incident += int(truth and action == 0)
                escalation_benign += int(not truth and action == 2)
        results.append({"policy":name,"mean_reward":mean(rewards),"events":len(rewards),
                        "ignored_incidents":ignored_incident,"simulated_incidents":incidents,
                        "ignored_incident_rate":ignored_incident/incidents,
                        "benign_escalation_rate":escalation_benign/benign,
                        **{action:counts[i] for i,action in enumerate(ACTIONS)}})
    return results


def run(out: Path, captures: Path | None = None):
    out.mkdir(parents=True, exist_ok=True)
    q, history = train()
    metrics = evaluate(q)
    manifest = {"scope":"simulation uniquement ; aucune décision réseau",
                "states":27,"actions":list(ACTIONS),"train_episodes":EPISODES,
                "test_episodes":EVAL_EPISODES,"steps_per_episode":HORIZON,
                "seed":SEED,"alpha":.12,"gamma":.90,"q_table":q,"metrics":metrics,
                "limitations":"Événements et utilités synthétiques, non calibrés sur des incidents réels. Politique consultative."}
    (out/"summary.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    with (out/"metrics.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=list(metrics[0]))
        writer.writeheader()
        writer.writerows(metrics)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1,2,figsize=(12,4.3),layout="constrained")
    rolling=[mean(history[max(0,i-99):i+1]) for i in range(len(history))]
    axes[0].plot(rolling,color="#087D80",lw=1.5)
    axes[0].set(title="Apprentissage Q-learning (simulation)",xlabel="Épisode",ylabel="Récompense/action (moyenne 100 épisodes)")
    names=["Q-learning","Règle","Toujours analyser","Aléatoire"]
    vals=[r["mean_reward"] for r in metrics]
    axes[1].barh(names,vals,color=["#087D80","#56748A","#8A9AAE","#ADB8C3"])
    axes[1].invert_yaxis()
    axes[1].axvline(0,color="#64748b",lw=.8)
    axes[1].set(title="300 épisodes de test distincts",xlabel="Récompense moyenne par action")
    axes[1].set_xlim(-.9,.83)
    for i,v in enumerate(vals):
        axes[1].text(v+(.018 if v>=0 else -.018),i,f"{v:.3f}",va="center",ha="left" if v>=0 else "right",fontsize=9)
    fig.suptitle("Triage des alertes : 27 états, 3 actions",fontweight="bold",fontsize=14)
    fig.savefig(out/"triage_rl.png",dpi=180,bbox_inches="tight")
    if captures:
        captures.mkdir(parents=True,exist_ok=True)
        fig.savefig(captures/"D13_Triage_Q_Learning.png",dpi=180,bbox_inches="tight")
    plt.close(fig)
    print(json.dumps({k:v for k,v in manifest.items() if k!="q_table"},ensure_ascii=False,indent=2))
    return manifest


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--captures",type=Path)
    args=parser.parse_args()
    run(args.out,args.captures)
