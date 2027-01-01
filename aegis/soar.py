"""Evidence-backed, simulated SOAR (D1-D5). No remote operations."""
from __future__ import annotations

import csv
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .triage_rl import ACTIONS, state_index

PLAYBOOKS = {
    "PB01": {
        "title":"Investigation de reconnaissance réseau",
        "steps":["Ouvrir un ticket de reconnaissance (simulé)",
                 "Conserver les références PCAP/EVE et les fenêtres contextuelles",
                 "Comparer les scores et la corroboration au seuil",
                 "Escalader pour revue humaine (simulé)"],
    },
    "PB02": {
        "title":"Triage d'une anomalie non corroborée",
        "steps":["Ouvrir un ticket d'investigation (simulé)",
                 "Vérifier le contrat de variables et les signatures informatives",
                 "Demander une revue des flux et du contexte (simulé)",
                 "Maintenir la surveillance sans blocage (simulé)"],
    },
}

CASE_NAMES = {
    "HTTP_OK":"HTTP normal", "HTTP_MISSING":"Ressource absente",
    "ACCESS_DENIED":"Autorisation refusée (simulée)", "AUTH_DENIED":"Authentification refusée (simulée)",
    "DNS_OK":"DNS positif", "DNS_NX":"DNS NXDOMAIN",
    "TCP_CLOSED":"Port fermé", "TCP_RECON":"Reconnaissance TCP",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def cases(root: Path):
    suite=root/"live_suite01"
    manifest=read_json(root/"nids_dual_deployment"/"manifest.json")
    thresholds=manifest["thresholds"]
    rows=[]
    with (suite/"suite_summary.csv").open(encoding="utf-8-sig",newline="") as f:
        for raw in csv.DictReader(f):
            key=raw["case"]
            if key not in CASE_NAMES:
                continue
            folder=suite/key
            prediction_path=folder/"dual"/"predictions.jsonl"
            predictions=[json.loads(line) for line in prediction_path.read_text(encoding="utf-8").splitlines() if line.strip()] if prediction_path.is_file() else []
            context=read_json(folder/"context"/"summary.json") if (folder/"context"/"summary.json").is_file() else None
            candidate=bool(int(raw["rf_flags"]) or int(raw["hybrid_flags"]) or raw["context_status"]=="candidate_alert")
            review=raw["context_status"]=="review_only"
            dual_consensus=any(p["rf_candidate_alert"] and p["hybrid_candidate_alert"] for p in predictions)
            priority, severity, confidence, playbook, reason=("P4",0,0,None,"Aucune alerte candidate; les signatures brutes ne sont pas une preuve d'attaque.")
            if candidate:
                priority,severity,confidence,playbook=("P1",2,2,"PB01") if dual_consensus else ("P2",2,1,"PB01")
                reason="Alerte candidate par modèle de flux ou corroboration contextuelle; validation humaine requise."
            elif review:
                priority,severity,confidence,playbook="P3",1,1,"PB02"
                reason="Score contextuel élevé non corroboré; revue uniquement."
            rows.append({"id":key,"title":CASE_NAMES[key],"role":raw["role"],"flows":int(raw["flows"]),
                         "rf_flags":int(raw["rf_flags"]),"hybrid_flags":int(raw["hybrid_flags"]),
                         "raw_suricata":int(raw["raw_suricata_flags"]),"context_status":raw["context_status"],
                         "priority":priority,"severity":severity,"confidence":confidence,"playbook":playbook,
                         "reason":reason,"candidate":candidate,"review":review,"thresholds":thresholds,
                         "context":context,"predictions":predictions,
                         "source":f"live_suite01/{key}","provenance":"Capture de laboratoire précédemment mesurée"})
    return rows


def advise(case, q_policy, workload=0):
    if not q_policy:
        return {"action":None,"state":None,"q_values":[],"scope":"Politique non disponible"}
    s,c,w=case["severity"],case["confidence"],workload
    q=q_policy["q_table"][state_index(s,c,w)]
    return {"action":ACTIONS[max(range(3),key=q.__getitem__)],"state":[s,c,w],
            "q_values":q,"scope":"Conseil fondé sur un environnement synthétique, jamais une décision réelle"}


class AuditLog:
    _lock=threading.Lock()

    def __init__(self, path: Path):
        self.path=path
        self.path.parent.mkdir(parents=True,exist_ok=True)

    def entries(self):
        if not self.path.is_file():
            return []
        with self._lock:
            return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def decide(self, case, advice, decision, analyst, note):
        if not case["playbook"] or case["playbook"] not in PLAYBOOKS:
            raise ValueError("Aucun playbook pour un contrôle sans alerte")
        if decision not in {"approved","rejected"}:
            raise ValueError("Décision humaine invalide")
        analyst=analyst.strip()
        note=note.strip()
        if not analyst or len(analyst)>80 or not note or len(note)>500:
            raise ValueError("Analyste et justification requis (80/500 caractères maximum)")
        ticket="AEG-"+uuid.uuid4().hex[:8].upper()
        steps=PLAYBOOKS[case["playbook"]]["steps"] if decision=="approved" else []
        record={"ticket":ticket,"timestamp":datetime.now(timezone.utc).isoformat(),
                "case":case["id"],"priority":case["priority"],"event_source":case["source"],
                "prediction":{"rf_flags":case["rf_flags"],"hybrid_flags":case["hybrid_flags"],
                              "context_status":case["context_status"],"candidate":case["candidate"]},
                "justification":case["reason"],"rl_advice":advice,"playbook":case["playbook"],
                "human_decision":decision,"analyst":analyst,"human_justification":note,
                "result":{"mode":"SIMULATION","actions":steps,
                          "status":"simulated" if steps else "rejected_no_action",
                          "network_action":False}}
        with self._lock:
            with self.path.open("a",encoding="utf-8") as stream:
                stream.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+"\n")
        return record


def demo(artifacts: Path, out: Path, policy):
    """Reproducible dry run. Explicitly not an actual human approval."""
    out.mkdir(parents=True,exist_ok=True)
    data=cases(artifacts)
    log=AuditLog(out/"audit_demo.jsonl")
    entries=[]
    for case in data:
        if case["playbook"]:
            entries.append(log.decide(case,advise(case,policy),"approved","DEMO_SIMULEE",
                                      "Approbation fictive pour démontrer le workflow ; aucune action réelle."))
    summary={"scope":"Rejeu des preuves existantes, approbations fictives uniquement",
             "cases":len(data),"candidate_alerts":sum(c["candidate"] for c in data),
             "review_only":sum(c["review"] for c in data),"playbooks_exercised":sorted({e["playbook"] for e in entries}),
             "simulated_records":len(entries),"network_actions":0,"records":entries}
    (out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    return summary
