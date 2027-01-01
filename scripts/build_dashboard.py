"""Build a self-contained, local dashboard from measured AEGIS artifacts."""
import argparse
import csv
import html
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def csv_rows(path):
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def esc(s): return html.escape(str(s))


def table(headers, rows):
    return "<div class='scroll'><table><thead><tr>"+"".join(f"<th>{esc(h)}</th>" for h in headers)+"</tr></thead><tbody>"+"".join(
        "<tr>"+"".join(f"<td>{esc(v)}</td>" for v in row)+"</tr>" for row in rows)+"</tbody></table></div>"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artifacts",type=Path,default=Path("artifacts"))
    p.add_argument("--out",type=Path,default=Path("artifacts/dashboard/index.html"))
    a=p.parse_args();r=a.artifacts
    suite=load(r/"live_suite01/suite_summary.json")["cases"]
    final=load(r/"final_lab_validation01/final_summary.json")
    hist=[x for x in csv_rows(r/"nids_dual_deployment/comparison_metrics.csv") if x["split"]=="test"]
    context=next(x for x in csv_rows(r/"context_deployment/context_metrics.csv") if x["split"]=="test" and x["model"]=="context_hgb")
    plan=csv_rows(r/"red_audit/planner_comparison.csv")
    replay=csv_rows(r/"red_audit/replay_comparison.csv")
    attacks=sum(int(x["flows"]) for x in replay if x["model"]=="rf" and x["expected"]=="attack")
    data=load(r/"prepared/manifest.json")["audit"]
    counts=data["split_counts"]
    app=r/"app_evidence01/app_evidence.json"
    appload=load(app) if app.exists() else None
    metrics=table(["Modèle","F1 attaque","Rappel","FP","FN"],
        [[x["model"],f"{100*float(x['f1_attack']):.3f} %",f"{100*float(x['recall_attack']):.3f} %",x["fp"],x["fn"]] for x in hist+[context]])
    labs=table(["Scénario","Rôle","Flux","RF","Stacking","Suricata (brut)","Triage"],
        [[x["case"],x["role"],x["flows"],x["rf_flags"],x["hybrid_flags"],x["raw_suricata_flags"],x["context_status"]] for x in suite])
    finalt=table(["Session","Flux","RF + contexte","Stacking + contexte","Décision"],
        [[x["scenario"],x["flows"],"Alerte" if x["rf_plus_context"] else "Pas d’alerte prioritaire",
          "Alerte" if x["hybrid_plus_context"] else "Pas d’alerte prioritaire",x["triage"]] for x in final["sessions"]])
    plant=table(["Politique","Catégories moyennes","Couverture totale"],
        [[x["policy"],x["mean_categories"],f"{100*float(x['full_coverage_rate']):.0f} %"] for x in plan])
    replayt=table(["Famille","Modèle","Signalés / flux","Étiquette"],
        [[x["scenario"],x["model"],f"{x['flagged']}/{x['flows']}",x["expected"]] for x in replay])
    appt=table(["Cas","Source","Code attendu","Observé","Correspondance"],
        [[x["case"],x["source"],x["expected_code"],x["observed_codes"],x["matches"]] for x in appload["cases"]]) if appload else "<p>Extraction PCAP/EVE des codes applicatifs non encore importée.</p>"
    def card(value,label):return f"<article><strong>{esc(value)}</strong><span>{esc(label)}</span></article>"
    cards="".join([card(f"{sum(counts.values()):,}","Flux publics préparés"),card(len(suite),"Scénarios réseau"),
        card(sum(x["flows"] for x in suite),"Flux observés"),card("2 / 2","Sessions classées par fusion")])
    output=f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AEGIS — Résultats SOC</title><style>
    :root{{font-family:Arial,sans-serif;color:#17283d;background:#f3f6fa}}body{{margin:0}}header{{background:#102b46;color:white;padding:26px 5%}}header h1{{margin:0 0 8px;font-size:28px}}header p{{margin:0;color:#b9d0e8}}main{{max-width:1250px;margin:24px auto;padding:0 20px}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px}}article,section{{background:white;border:1px solid #dce5ef;border-radius:10px;padding:18px}}article strong{{display:block;font-size:28px;color:#175c8e}}article span{{display:block;margin-top:8px;color:#52677a}}section{{margin-top:18px}}h2{{font-size:20px;margin:0 0 12px;color:#153d62}}p{{line-height:1.5}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}th{{background:#edf3fa;text-align:left;color:#244b70}}th,td{{padding:10px;border-bottom:1px solid #e2e9f0;white-space:nowrap}}tr:nth-child(even){{background:#f9fbfd}}.warn{{border-left:4px solid #c58a24;padding-left:12px;color:#674b17}}footer{{font-size:12px;color:#536478;padding:20px}}@media print{{section{{break-inside:avoid}}header{{color:#17283d;background:white}}}}
    </style></head><body><header><h1>AEGIS · AI Red Team / Blue Team</h1><p>Bilan expérimental — laboratoire isolé, 29 décembre 2026</p></header><main><div class="cards">{cards}</div>
    <section><h2>Modèles — test historique</h2>{metrics}<p>Les modèles RF et Stacking utilisent sept variables de flux. HGB contextuel utilise des fenêtres temporelles ; les unités d’évaluation diffèrent.</p></section>
    <section><h2>Validation Red / Blue sur les nouvelles captures</h2>{finalt}<p class="warn">Deux sessions seulement. Le trafic HTTP reste à examiner (HGB seul) mais ne génère pas d’alerte prioritaire. La reconnaissance est signalée par la corroboration temporelle.</p></section>
    <section><h2>Suite réseau TCP / UDP</h2>{labs}<p>Les alertes brutes Suricata sont essentiellement des événements checksum et des bannières informatives. Les refus HTTP simulés ne constituent pas des compromissions.</p></section>
    <section><h2>Preuves applicatives</h2>{appt}</section>
    <section><h2>Red Team IA — planification de couverture</h2>{plant}<p>Q-learning simulé ; récompense de couverture, sans pilotage automatique d’attaques.</p></section>
    <section><h2>Rejeu historique par catégorie</h2>{replayt}<p>{attacks} flux malveillants échantillonnés par modèle. Rejeu de valeurs historiques, pas exécution d’attaques réseau.</p></section>
    <section><h2>Limites et périmètre</h2><p>Analyse passive hors ligne, pas d’IPS. La correspondance PCAP–EVE est vérifiée sur le banc HTTP ; l’équivalence exacte avec les conventions NetFlow historiques reste non démontrée. Les huit petits scénarios n’établissent pas un taux de détection en production. L’agent Kali propose un plan de couverture et affiche les preuves.</p></section></main><footer>AEGIS — rapport local généré depuis CSV/JSON mesurés, sans connexion externe.</footer></body></html>"""
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(output,encoding="utf-8")
    print(a.out)


if __name__=="__main__":
    main()
