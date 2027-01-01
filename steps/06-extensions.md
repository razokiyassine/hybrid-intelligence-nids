# 06 — Reinforcement Learning, SOAR et expériences complémentaires

## Couverture Red Team hors ligne

Après l'export dual, sur le poste de travail :

```powershell
docker compose run --rm deep red-audit --prepared artifacts/prepared --bundle artifacts/nids_dual_deployment --out artifacts/red_audit
python -m pip install numpy
python scripts/export_red_kali.py
```

Transférer le dossier `artifacts/red_kali_bundle` vers sa VM Kali, ou consulter le bundle historique directement depuis le clone (Python standard suffit) :

```powershell
cd results/red_kali_bundle
python red_console.py plan
python red_console.py replay
python red_console.py catalog
cd ../..
```

Le Q-learning de couverture apprend quelles catégories restent à choisir ; la récompense est la couverture, pas le contournement d'un détecteur. Résultat 10/10, identique à la stratégie gloutonne. Les 936 flux (836 attaques labellisées et 100 normaux) sont issus du test historique déjà consulté. Le rejeu ne génère pas de trafic.

![Q-learning sur Kali](../captures/C025_Red_Team_Q_Learning_Kali.png)

## Robustesse et second framework

```powershell
docker compose run --rm --entrypoint python deep -m aegis.robustness --prepared artifacts/prepared --out artifacts/robustness_v3
docker compose build tensorflow
docker compose run --rm --entrypoint python tensorflow -m aegis.tf_bridge --prepared artifacts/prepared --out artifacts/tensorflow_v3
```

Le stress test est non adaptatif : résolution temporelle réduite de façon contrôlée et rejet de valeurs hors domaine. Deux RF expérimentaux comparés sur les mêmes observations, sans remplacer le RF déployé. À 100 ms, 9 FN pour le contrôle et 15 pour l'augmentation ; pas de gain global démontré. Le contrôle de domaine abstient sur les données invalides, sans les classifier comme attaque.

![Robustesse](../captures/D15_Robustesse.png)

Le MLP auxiliaire Keras (7-128-64-1, 6 époques) donne F1 68,30 % et rappel 58,36 % sur son échantillon de test. Il ne remplace pas le MLP PyTorch.

![TensorFlow](../captures/D16_TensorFlow.png)

## Triage et SOAR

Après import de la suite réelle (étape 05), installer Python 3.12 et les dépendances locales :

```powershell
python -m pip install -r requirements.txt -r requirements-web.txt
python -m aegis.triage_rl --out artifacts/triage_v3 --captures captures
python -c "import json; from pathlib import Path; from aegis.soar import demo; a=Path('artifacts'); demo(a,a/'soar_v3',json.loads((a/'triage_v3/summary.json').read_text(encoding='utf-8')))"
python scripts/test_v3_local.py
python -m webapp
```

L'agent de triage possède 27 états (gravité, confiance, charge), trois actions (ignorer, analyser, escalader), et apprend dans une simulation. Sur 12 000 décisions de test par politique, il ignore 74 incidents sur 3 427, contre 910 pour la règle. Récompense moyenne 0,604 vs 0,621 : la règle est meilleure selon cette utilité, le RL limite davantage les incidents ignorés au prix d'analyses supplémentaires.

![Triage RL](../captures/D13_Triage_Q_Learning.png)

![Processus SOAR](../captures/D14_SOAR_Decision.png)

Ouvrir http://127.0.0.1:8765. Sélectionner TCP_RECON, comparer les résultats agrégés, changer la charge de travail simulée, examiner les valeurs Q, approuver/refuser avec un motif, consulter le journal. Refaire avec HTTP_OK : revue seule. Aucun blocage ni changement réseau.

![Synthèse de la validation](../captures/C031_AEGIS_AI_SOC_Final_Dashboard.png)

![Journal](../captures/D14_SOAR_Decision.png)

Les deux approbations automatiques SOAR sont fictives ; le journal des décisions humaines local n'est volontairement pas distribué. [Métriques](../results/triage_v3/metrics.csv) · [SOAR](../results/soar_v3/summary.json).
