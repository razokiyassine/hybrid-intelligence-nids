"""AEGIS Decision Lab: local, read-only evidence and simulated human decisions."""
from __future__ import annotations

import csv
import json
import secrets
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_from_directory, session

from aegis.soar import AuditLog, PLAYBOOKS, advise, cases

ROOT = Path(__file__).resolve().parents[1]


def create_app(root=ROOT, audit_path=None):
    root = Path(root)
    artifacts = root / "artifacts"
    app = Flask(__name__)
    app.config.update(SECRET_KEY=secrets.token_hex(32), MAX_CONTENT_LENGTH=8192,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict")
    log = AuditLog(audit_path or artifacts / "soar_v3" / "audit_web.jsonl")

    def js(path):
        p = artifacts / path
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    def rows(path):
        p = artifacts / path
        if not p.is_file():
            return []
        with p.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        session.setdefault("csrf", secrets.token_urlsafe(24))
        return render_template("index.html", csrf=session["csrf"])

    @app.get("/api/state")
    def state():
        policy = js("triage_v3/summary.json")
        try:
            data = cases(artifacts)
        except FileNotFoundError:
            data = []
        for item in data:
            item["advice"] = advise(item, policy)
        return jsonify(
            cases=data, playbooks=PLAYBOOKS, audit=log.entries(),
            simulation=js("soar_v3/summary.json"),
            historical=rows("nids_dual_deployment/comparison_metrics.csv"),
            selection=js("model_selection_v3/summary.json"),
            diversity=js("diversity_v3/summary.json"),
            context=rows("context_deployment/context_metrics.csv"),
            multiclass=rows("final_test/multiclass_metrics.csv"),
            red=rows("red_audit/replay_comparison.csv"),
            planner=rows("red_audit/planner_comparison.csv"), triage=policy,
            robustness=js("robustness_v3/summary.json"), tensorflow=js("tensorflow_v3/summary.json"),
            evidence=sorted(p.name for p in (root / "captures").glob("*.png") if p.is_file()),
        )

    @app.post("/api/decision")
    def decision():
        if not session.get("csrf") or request.headers.get("X-CSRF-Token") != session["csrf"]:
            abort(403)
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(error="Requête invalide."), 400
        key = payload.get("case")
        selected = next((c for c in cases(artifacts) if c["id"] == key), None)
        if selected is None:
            return jsonify(error="Dossier inconnu."), 404
        if not all(isinstance(payload.get(k), str) for k in ("decision", "analyst", "note")):
            return jsonify(error="Champs manquants."), 400
        workload = payload.get("workload", 0)
        if type(workload) is not int or not 0 <= workload <= 2:
            return jsonify(error="Charge invalide."), 400
        try:
            row = log.decide(selected, advise(selected, js("triage_v3/summary.json"), workload),
                             payload["decision"], payload["analyst"], payload["note"])
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(row), 201

    @app.get("/evidence/<name>")
    def evidence(name):
        if not name.endswith(".png") or Path(name).name != name:
            abort(404)
        return send_from_directory(root / "captures", name)

    return app
