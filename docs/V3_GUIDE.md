# AEGIS AI SOC V3 — réalisation et soutenance

Depuis la racine du projet, dans Windows PowerShell :

```powershell
cd C:\Razoki\5CIR1\IA\Projectv2
docker compose build deep tensorflow
docker compose run --rm --entrypoint python deep -m pytest -q --disable-warnings
docker compose run --rm --entrypoint python deep -m aegis.robustness --prepared artifacts/prepared --out artifacts/robustness_v3
docker compose run --rm --entrypoint python tensorflow -m aegis.tf_bridge --prepared artifacts/prepared --out artifacts/tensorflow_v3
python scripts/finalize_v3.py
```

Les deux entraînements écrivent des résultats dans des répertoires neufs. Ne pas
relancer sur un répertoire déjà créé ; en cas d'échec, conserver les traces et
utiliser un nouveau répertoire ou déplacer manuellement le répertoire partiel.
Le script d'actualisation ne fabriquerait aucun résultat si un résumé manque.

## Application web locale

```powershell
python -m pip install -r requirements-web.txt
python scripts/test_v3_local.py
python -m webapp
```

Ouvrir http://127.0.0.1:8765 dans le navigateur. L'interface lit les artefacts
de laboratoire, sans SSH, aucun lancement d'attaque, aucun IPS.

1. Ouvrir `TCP_RECON`, sélectionner un flux et comparer les cinq scores.
2. Examiner le contexte, changer la charge simulée (faible, moyenne, élevée)
   et expliquer les trois valeurs Q de l'agent. Faire une capture
   `captures/C032_SOAR_Casebook.png`.
3. Saisir son propre nom et un motif, approuver la simulation ou refuser.
   Cette décision est datée et conservée dans `artifacts/soar_v3/audit_web.jsonl`.
4. Ouvrir HTTP_OK et examiner le second playbook (revue seule).
5. Ouvrir le journal des décisions et faire une capture
   `captures/C033_SOAR_Audit.png`.
6. Les onglets comparaison des modèles, agent de triage, robustesse, couverture
   et bibliothèque montrent exclusivement les artefacts présents.

Les captures de démonstration existantes ne doivent jamais être présentées comme de
nouvelles attaques. Aucun résultat protocolaire 401/403/404 ou NXDOMAIN ne constitue
une preuve d'exploitation.

## Compilation LaTeX

Après les tests et les captures, lancer à nouveau `python scripts/finalize_v3.py`.
Le répertoire unique `captures/` reste à la racine, y compris les diagrammes D13,
D14 et, si les deux entraînements terminent, D15, D16.

```powershell
cd artifacts\report_build\AEGIS_Overleaf
pdflatex -interaction=nonstopmode -halt-on-error rapport_aegis.tex
pdflatex -interaction=nonstopmode -halt-on-error rapport_aegis.tex
cd ..\..\..
cd artifacts\presentation_build\AEGIS_Presentation
pdflatex -interaction=nonstopmode -halt-on-error presentation_aegis.tex
pdflatex -interaction=nonstopmode -halt-on-error presentation_aegis.tex
```

La présentation principale contient 16 diapositives après l'intégration de
l'étude de complémentarité (15 sans cette étude), la version détaillée
`presentation_aegis_detaillee.tex` conserve les explications complémentaires.
Les ZIP contiennent uniquement les sources ; importer le dossier `captures/`
original à côté des fichiers TeX sur Overleaf.

## Transparence scientifique

- Le Q-learning de triage utilise des récompenses et incidents synthétiques :
  12 000 décisions par politique, 3 427 incidents simulés. Le taux ignoré est
  de 2,16 % contre 26,55 % pour la règle, qui garde une récompense moyenne
  légèrement supérieure. Les deux métriques doivent rester visibles.
- Le SOAR pratique deux playbooks simulés et conserve les décisions utilisateur
  à part des deux approbations fictives du test automatisé.
- Le test de robustesse est un stress test non adaptatif sur la précision
  temporelle et l'intégrité des variables ; ce n'est pas une évaluation
  exhaustive des attaques adversariales. Le RF expérimental ne remplace pas
  le modèle gelé.
- Keras est un mini-exercice auxiliaire ; ne pas le présenter comme un des
  composants du stacking déjà déployé.
- La reconnaissance réelle et les contrôles HTTP/DNS vérifient la chaîne
  NIDS sur le labo. Le rejeu historique n'est pas une attaque réseau. Le
  transfert à de nouvelles familles et la validation externe demeurent ouverts.
- `D17_Benchmark_Initial.png` compare les candidats à 47 variables ;
  `D18_Selection_Stacking_NIDS.png` compare les modèles à 7 variables.
- `D19_Complementarite_Erreurs.png` présente l'étude sur 345 229 flux de
  validation : 23 des 25 faux négatifs du RF sont signalés par au moins
  un autre modèle de base. Seuls 2 sont manqués par les quatre. L'AE seul
  génère beaucoup de faux positifs et le stacking complet manque 34 attaques,
  contre 25 pour RF. Ne pas confondre la diversité avec un gain opérationnel.
