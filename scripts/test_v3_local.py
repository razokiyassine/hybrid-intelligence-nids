"""Local tests, deliberately separate from the Docker ML test suite."""
import sys
import tempfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aegis.triage_rl import train, evaluate, state_index
from aegis.soar import AuditLog, cases
from webapp import create_app


class LocalV3(unittest.TestCase):
    def test_rl_reproducible(self):
        self.assertEqual(len({state_index(s,c,w) for s in range(3) for c in range(3) for w in range(3)}), 27)
        q, h = train(42, 15)
        self.assertEqual((q,h), train(42,15))
        self.assertEqual(len(q), 27)
        result = evaluate(q,42,4)
        self.assertEqual(len(result),4)
        self.assertEqual({x["events"] for x in result},{160})
        self.assertEqual(len({x["simulated_incidents"] for x in result}),1)

    def test_soar_and_web(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"audit.jsonl"
            app=create_app(ROOT,path)
            app.testing=True
            client=app.test_client()
            self.assertEqual(client.get("/").status_code,200)
            state=client.get("/api/state").get_json()
            self.assertEqual(len(state["cases"]),8)
            base={"case":"TCP_RECON","decision":"approved","analyst":"TEST","note":"Test automatisé"}
            self.assertEqual(client.post("/api/decision",json=base).status_code,403)
            with client.session_transaction() as session:
                headers={"X-CSRF-Token":session["csrf"]}
            for override in ({"case":"HTTP_MISSING"},{"note":""},{"decision":"invalid"}):
                self.assertEqual(client.post("/api/decision", json={**base,**override},headers=headers).status_code,400)
            for decision in ("approved","rejected"):
                r=client.post("/api/decision",json={**base,"decision":decision},headers=headers)
                self.assertEqual(r.status_code,201)
                self.assertFalse(r.json["result"]["network_action"])
                self.assertEqual(bool(r.json["result"]["actions"]),decision=="approved")
            self.assertEqual(len(AuditLog(path).entries()),2)
            with client.get("/evidence/D13_Triage_Q_Learning.png") as response:
                self.assertEqual(response.status_code,200)


if __name__=="__main__":
    unittest.main()
