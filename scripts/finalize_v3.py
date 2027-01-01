"""Refresh V3 scientific results and LaTeX builds without duplicating captures."""
from __future__ import annotations
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
ART=ROOT/"artifacts"
CAP=ROOT/"captures"
from aegis.triage_rl import run as train_triage
from aegis.soar import demo


def read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def pct(n,d=2):
    return f"{100*float(n):.{d}f}".replace(".",",")+r"\,\%"


def small(n,d=3):
    return f"{float(n):.{d}f}".replace(".",",")


def soa_diagram(summary):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch
    fig,ax=plt.subplots(figsize=(12,4.8),layout="constrained")
    ax.set_xlim(0,12);ax.set_ylim(0,5);ax.axis("off")
    def box(x,y,w,h,title,body,color="#e9f4f3"):
        ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=.04,rounding_size=.10",facecolor=color,edgecolor="#9cb8b4",linewidth=1.2))
        ax.text(x+w/2,y+h*.7,title,ha="center",va="center",fontweight="bold",color="#17324D",fontsize=12)
        ax.text(x+w/2,y+h*.32,body,ha="center",va="center",color="#45617A",fontsize=10)
    def arrow(a,b):ax.annotate("",xy=b,xytext=a,arrowprops=dict(arrowstyle="-|>",lw=1.5,color="#087D80"))
    box(.2,2.9,2.4,1.4,"Preuves EVE / IA",f"{summary['cases']} dossiers\nRF + stacking + contexte")
    box(3.05,2.9,2.4,1.4,"Priorité + conseil RL",f"{summary['candidate_alerts']} candidat · {summary['review_only']} revue\nQ(s,a), 3 actions")
    box(5.9,2.9,2.4,1.4,"Décision humaine","Approuver ou refuser\n+ justification", "#fff2db")
    box(8.75,2.9,3.0,1.4,"Journal horodaté",f"{summary['simulated_records']} traces de démonstration\n0 action réseau")
    for a,b in [((2.6,3.6),(3.05,3.6)),((5.45,3.6),(5.9,3.6)),((8.3,3.6),(8.75,3.6))]:arrow(a,b)
    box(3.1,.5,3.0,1.25,"PB01","Reconnaissance : ticket\net investigation simulés")
    box(6.55,.5,3.0,1.25,"PB02","Anomalie non corroborée :\nrevue simulée")
    arrow((7.1,2.9),(4.6,1.75));arrow((7.1,2.9),(8.05,1.75))
    ax.set_title("Chaîne SOAR : décision explicite et traçabilité",fontsize=16,fontweight="bold",color="#17324D",pad=14)
    fig.savefig(CAP/"D14_SOAR_Decision.png",dpi=200,bbox_inches="tight");plt.close(fig)


def refresh():
    from model_selection_diagrams import generate
    generate()
    if not (ART/"triage_v3/summary.json").is_file():
        train_triage(ART/"triage_v3",CAP)
    triage=read(ART/"triage_v3/summary.json")
    if not (ART/"soar_v3/summary.json").is_file():
        demo(ART,ART/"soar_v3",triage)
    soa=read(ART/"soar_v3/summary.json")
    soa_diagram(soa)
    robust=read(ART/"robustness_v3/summary.json")
    tf=read(ART/"tensorflow_v3/summary.json")
    for folder,src,dst in [("robustness_v3","robustness_comparison.png","D15_Robustesse.png"),
                           ("tensorflow_v3","tensorflow_learning.png","D16_TensorFlow.png")]:
        p=ART/folder/src
        if p.is_file():shutil.copy2(p,CAP/dst)
    if robust:
        from model_selection_diagrams import plot_robustness
        plot_robustness(robust)
    return triage,soa,robust,tf


def snippets(triage,soa,robust,tf):
    q,rule,always,random=triage["metrics"]
    rlrows="\n".join(f"{name} & {small(row['mean_reward'])} & {row['ignored_incidents']} & {pct(row['ignored_incident_rate'])} & {row['analyser']} "+r"\\" for name,row in zip(["Q-learning","Règle","Toujours analyser","Aléatoire"],[q,rule,always,random]))
    robust_report=r"\textit{Expérience implémentée, exécution des modèles en attente ; aucune performance n'est revendiquée.}"
    robust_slide=r"\textcolor{warn}{Résultats non encore disponibles.}"
    if robust:
        rows="\n".join(f"{'Contrôle' if x['model']=='rf_control' else 'Défense'} & {dict(clean='Propre',resolution_10ms='10 ms',resolution_100ms='100 ms')[x['scenario']]} & {pct(x['f1_attack'],3)} & {pct(x['recall_attack'],3)} & {pct(x['fnr'],3)} & {x['fp']} & {x['fn']} "+r"\\" for x in robust["metrics"])
        g=robust["guard"]
        sample=robust["sizes"]
        robust_report=rf"""Échantillons : {sample['train']:,} train, {sample['validation']:,} validation et {sample['test']:,} test (partitions historiques existantes).
\begin{{table}}[H]\centering\small
\begin{{tabular}}{{llrrrrr}}\toprule Modèle & Précision & F1 & Rappel & FNR & FP & FN \\\midrule
{rows}
\bottomrule\end{{tabular}}\caption{{Comparaison avant/après augmentation de la durée, sur les mêmes flux.}}\end{{table}}
Le contrôle de domaine rejette {g['injected_rejected']} des {g['injected']} valeurs invalides injectées sur {g['rows']} observations et {g['clean_rejected']} lignes non injectées. Le rejet est une abstention, non une détection d'intrusion.
\fig{{D15_Robustesse.png}}{{F1 et nombre de faux négatifs selon la précision temporelle.}}"""
        a,b=[next(x for x in robust["metrics"] if x["model"]==m and x["scenario"]=="resolution_100ms") for m in ["rf_control","rf_defended"]]
        robust_slide=rf"À 100 ms : rappel contrôle {pct(a['recall_attack'],2)} ; défense {pct(b['recall_attack'],2)}. Rejets invalides : {g['injected_rejected']}/{g['injected']}."
        robust_report+=rf"""
À 100 ms, l'augmentation produit {b['fn']} faux négatifs contre {a['fn']} et {b['fp']} faux positifs contre {a['fp']}. Le F1 passe de {pct(a['f1_attack'],3)} à {pct(b['f1_attack'],3)}. Elle ne démontre donc pas d'amélioration globale dans ce protocole ; le RF de référence reste inchangé. En revanche le contrôle de domaine rejette les valeurs impossibles injectées. """
    tf_report=r"\textit{Mini-exercice Keras implémenté ; exécution et mesures en attente.}"
    tf_slide=r"\textcolor{warn}{Résultats Keras non encore disponibles.}"
    if tf:
        m=tf["metrics"]
        tf_report=rf"""TensorFlow {tf['version']}, {tf['epochs']} époques, {tf['sizes']['train']:,} flux d'apprentissage et {tf['sizes']['test']:,} de test historique. F1 attaque : {pct(m['f1_attack'],3)} ; rappel : {pct(m['recall_attack'],3)} ; FP={m['fp']}, FN={m['fn']}.
\fig{{D16_TensorFlow.png}}{{Courbes de perte Keras (train et validation).}}"""
        tf_slide=rf"F1 {pct(m['f1_attack'],3)}, rappel {pct(m['recall_attack'],3)} ({tf['epochs']} époques)."
        tf_report+=r" Le rappel reste limité (plus de mille faux négatifs) : ce mini-exercice valide une seconde implémentation, pas un nouveau modèle opérationnel. Les conditions d'apprentissage diffèrent de celles du MLP principal."
    report=rf"""
\chapter{{Robustesse, apprentissage du triage et SOAR simulé}}
\section{{Test de robustesse des métadonnées}}
Le modèle déployé reste gelé. Pour tester la sensibilité aux métadonnées, deux Random Forest expérimentaux de mêmes hyperparamètres (80 arbres, profondeur maximale 22) utilisent les mêmes lignes d'apprentissage. Le contrôle apprend sur les valeurs originales. La défense apprend avec une augmentation de la résolution de durée (originale, 10 ou 100 ms, affectation aléatoire indépendante des étiquettes). La validation fixe chaque seuil avant le test. Les perturbations s'appliquent aux deux classes, sans optimisation contre le détecteur.

Le protocole sépare deux phénomènes : la dégradation plausible de la précision d'un export et une corruption manifestement invalide (port négatif). Un contrôle de domaine vérifie la finitude, les bornes et les compteurs avant inférence. Un FNR est calculé par $FN/(TP+FN)$ ; le rappel vaut $1-FNR$. Le test mesure l'effet de l'augmentation, sans supposer que celle-ci améliore nécessairement toutes les métriques.
{robust_report}
\evidence{{artifacts/robustness_v3/summary.json}}
Ce test reproductible est une expérience de robustesse tabulaire non adaptative et non une attaque adversariale optimisée. ART/CleverHans n'est pas exécuté : nous utilisons un protocole déterministe adapté au Random Forest non différentiable et aux contraintes de domaine. La faisabilité complète au niveau paquet reste à établir. La défense expérimentale ne remplace pas le modèle gelé.

\section{{Deuxième framework : mini MLP Keras}}
L'exercice indépendant réutilise sept variables NIDS, une normalisation ajustée sur train et un réseau $7\rightarrow128\rightarrow64\rightarrow1$ (ReLU, sortie sigmoïde), avec Adam et entropie croisée binaire. Il illustre une seconde implémentation neuronale et la reproductibilité méthodologique, sans modifier le MLP PyTorch de l'ensemble hybride.
{tf_report}
\evidence{{artifacts/tensorflow_v3/summary.json}}

\section{{Q-learning appliqué à la décision de triage}}
L'agent de couverture Red Team ne décide pas de la réponse. Un deuxième agent apprend une politique distincte dans un environnement simulé : $s=(g,c,l)$, où gravité, confiance et charge prennent chacune trois valeurs. Les 27 états et trois actions (ignorer, analyser, escalader) donnent 81 valeurs Q.

La mise à jour $Q(s,a) \leftarrow Q(s,a)+\alpha[r+\gamma\max_{{a'}}Q(s',a')-Q(s,a)]$ utilise $\alpha=0,12$ et $\gamma=0,90$. L'exploration décroît pendant 4,000 épisodes de 40 événements. La récompense synthétique pénalise davantage un incident ignoré qu'une analyse inutile ; une charge élevée pénalise l'analyse et l'escalade. Le test utilise 300 épisodes distincts de 40 événements, identiques pour les quatre politiques, soit 12,000 décisions et 3,427 incidents simulés par stratégie.
\begin{{table}}[H]\centering\small
\begin{{tabular}}{{lrrrr}}\toprule Politique & Récompense/action & Ignorés & Taux ignoré & Analyses \\\midrule
{rlrows}
\bottomrule\end{{tabular}}\caption{{Comparaison des politiques de triage sur événements synthétiques.}}\end{{table}}
\fig{{D13_Triage_Q_Learning.png}}{{Évolution de la récompense et comparaison des politiques sur les épisodes de test.}}
Le Q-learning réduit les incidents ignorés de {pct(rule['ignored_incident_rate'])} à {pct(q['ignored_incident_rate'])}, avec davantage d'analyses ({q['analyser']} contre {rule['analyser']}) et une récompense moyenne légèrement inférieure. La règle reste meilleure pour la fonction d'utilité choisie ; le compromis démontre l'intérêt de comparer plusieurs objectifs plutôt que de retenir uniquement le score maximal. Ces estimations ne décrivent pas un SOC en production.
\evidence{{artifacts/triage_v3/metrics.csv}}

\section{{SOAR : priorisation et validation humaine}}
La plateforme exploite les résultats des huit dossiers du banc réel préexistant. Elle sépare une alerte candidate d'une revue non corroborée. Les scores RF et stacking, les décisions contextuelles et les signatures brutes demeurent visibles séparément. Une priorité explicite P1 à P4 organise la file ; le Q-learning propose une action, sans remplacer l'analyste.
\fig{{D14_SOAR_Decision.png}}{{Chaîne de décision fondée sur les preuves et les deux playbooks simulés.}}
\begin{{itemize}}
\item PB01 : ouvrir un ticket de reconnaissance, conserver les références de preuves, comparer les résultats et transmettre une demande d'investigation humaine (simulation).
\item PB02 : documenter une anomalie non corroborée, examiner la qualité des variables et demander une revue (simulation).
\end{{itemize}}
Pour chaque approbation ou refus, le journal JSONL conserve l'identifiant du ticket, l'heure UTC, la priorité, le modèle, la recommandation RL, le nom de l'analyste, son motif et le résultat. Un refus ne déclenche aucune action. La démonstration automatisée contient {soa['simulated_records']} traces fictives distinctes, deux playbooks et zéro action réseau ; elle ne prétend pas représenter des approbations humaines réelles.
\evidence{{artifacts/soar_v3/summary.json}}

\section{{Application web d'investigation}}
AEGIS Decision Lab est une interface Flask locale, HTML/CSS et JavaScript, dédiée aux décisions IA. Elle permet de sélectionner un flux, comparer les scores RF, GB, MLP, AE et stacking aux seuils applicables, examiner le contexte, approuver ou refuser un playbook simulé et consulter le journal. Les métriques historiques, résultats du triage RL et preuves visuelles restent accessibles. Les données proviennent des artefacts de mesure, sans valeurs inventées. L'application ne commande pas les machines distantes et ne bloque aucun trafic.
\IfFileExists{{\aegiscaptures C032_SOAR_Casebook.png}}{{\proof{{C032_SOAR_Casebook.png}}{{Dossier de reconnaissance et décision simulée dans l'interface web.}}}}{{}}
\IfFileExists{{\aegiscaptures C033_SOAR_Audit.png}}{{\proof{{C033_SOAR_Audit.png}}{{Journal des décisions humaines simulées.}}}}{{}}
"""
    slides=rf"""
\begin{{frame}}[t]{{Robustesse : contrôle et augmentation}}
\aegissub{{Deux RF expérimentaux comparés sur les mêmes flux historiques, sans modifier le modèle de production.}}
\begin{{columns}}[T,totalwidth=\textwidth]
\begin{{column}}{{0.50\textwidth}}
\aegishead{{Protocole}}
\begin{{itemize}}
\item Durée exportée avec précision dégradée : 10 et 100 ms.
\item Même échantillon, mêmes hyperparamètres et seuils fixés sur validation.
\item Contrôle de domaine : rejet des ports invalides.
\end{{itemize}}
\end{{column}}
\begin{{column}}{{0.46\textwidth}}
\aegishead{{Résultats expérimentaux}}
{robust_slide}\par\smallskip
\IfFileExists{{\aegiscaptures D15_Robustesse.png}}{{\aegispic{{D15_Robustesse.png}}{{\linewidth}}{{3.1cm}}}}{{}}
\end{{column}}
\end{{columns}}
\aegistake{{Robustesse tabulaire hors ligne, non adaptative : aucune preuve de résistance universelle.}}
\note{{La défense apprend sur une partie des flux avec une résolution temporelle différente. Un port impossible provoque une abstention, pas une détection.}}
\end{{frame}}
\begin{{frame}}[t]{{Mini-exercice TensorFlow / Keras}}
\aegissub{{Deuxième framework du module : le MLP Keras complète l'expérience PyTorch.}}
\begin{{columns}}[T,totalwidth=\textwidth]
\begin{{column}}{{0.49\textwidth}}
\aegishead{{Architecture}}
\[7\longrightarrow128\longrightarrow64\longrightarrow1\]
\begin{{itemize}}
\item ReLU, sigmoid, Adam.
\item Normalisation ajustée sur train.
\item Seuil choisi sur validation.
\end{{itemize}}
{tf_slide}
\end{{column}}
\begin{{column}}{{0.47\textwidth}}
\IfFileExists{{\aegiscaptures D16_TensorFlow.png}}{{\aegispic{{D16_TensorFlow.png}}{{\linewidth}}{{4.4cm}}}}{{\aegispic{{D04_Reseaux_MLP_Autoencoder.png}}{{\linewidth}}{{3.8cm}}}}
\end{{column}}
\end{{columns}}
\aegistake{{Exercice auxiliaire : aucun changement du stacking déployé.}}
\end{{frame}}
\begin{{frame}}[t]{{Q-learning : apprendre le triage}}
\aegissub{{27 états, ignorer / analyser / escalader. Simulation : 12 000 décisions de test par politique.}}
\begin{{columns}}[T,totalwidth=\textwidth]
\begin{{column}}{{0.62\textwidth}}
\aegispic{{D13_Triage_Q_Learning.png}}{{\linewidth}}{{4.35cm}}
\end{{column}}
\begin{{column}}{{0.35\textwidth}}
\aegishead{{Incidents ignorés}}
\aegisstat{{{pct(q['ignored_incident_rate'])}}}{{Q-learning (74/3427)}}
\vspace{{0.2cm}}
\aegisstat{{{pct(rule['ignored_incident_rate'])}}}{{Règle (910/3427)}}
\smallskip
\scriptsize Récompense : {small(q['mean_reward'])} contre {small(rule['mean_reward'])}. Plus d'analyses avec Q-learning.
\end{{column}}
\end{{columns}}
\aegistake{{L'agent réduit les incidents ignorés, mais la règle obtient une récompense légèrement supérieure.}}
\note{{Les données et les récompenses sont synthétiques. Gravité, confiance et charge valent 0, 1 ou 2. L'agent conseille l'analyste.}}
\end{{frame}}
\begin{{frame}}[t]{{SOAR : investigation et décision humaine}}
\aegissub{{Les sorties IA alimentent deux playbooks simulés, sans action sur le réseau.}}
\aegispic{{D14_SOAR_Decision.png}}{{0.98\linewidth}}{{4.6cm}}
\aegistake{{8 dossiers, 1 alerte candidate, 1 revue ; deux playbooks et deux journaux de démonstration fictive.}}
\note{{Nous avons séparé la décision des prédictions. L'utilisateur peut approuver ou refuser un playbook simulé et motiver son choix dans l'interface web.}}
\end{{frame}}
"""
    compact=rf"""
\begin{{frame}}[t]{{Robustesse et deuxième framework}}
\aegissub{{Deux exercices complémentaires : stabilité des mesures et mini MLP Keras.}}
\begin{{columns}}[T,totalwidth=\textwidth]
\begin{{column}}{{0.49\textwidth}}
\aegishead{{Robustesse tabulaire}}
\small Deux RF appariés : précision temporelle dégradée, défense par augmentation, rejet des valeurs impossibles.\par\medskip
{robust_slide}\par
\IfFileExists{{\aegiscaptures D15_Robustesse.png}}{{\aegispic{{D15_Robustesse.png}}{{\linewidth}}{{2.9cm}}}}{{}}
\end{{column}}
\begin{{column}}{{0.47\textwidth}}
\aegishead{{TensorFlow / Keras}}
\small $7\rightarrow128\rightarrow64\rightarrow1$ ; ReLU, sigmoid, Adam.\par\medskip
{tf_slide}\par
\IfFileExists{{\aegiscaptures D16_TensorFlow.png}}{{\aegispic{{D16_TensorFlow.png}}{{\linewidth}}{{2.9cm}}}}{{}}
\end{{column}}
\end{{columns}}
\aegistake{{Expériences auxiliaires hors ligne, distinctes des modèles déployés.}}
\end{{frame}}
"""
    return report,slides,compact


def base_paths(text):
    if r"\def\aegiscaptures" not in text:
        text=text.replace(r"\graphicspath{{captures/}}",
            r"\IfFileExists{captures/emsi_logo.png}{\def\aegiscaptures{captures/}}{\def\aegiscaptures{../../../captures/}}"+"\n"+r"\graphicspath{{\aegiscaptures}}")
        text=text.replace("captures/#1",r"\aegiscaptures #1")
    return text


def safe_remove_duplicate(folder):
    if not folder.exists():return
    expected=folder.parent.resolve()/ "captures"
    if folder.resolve()!=expected or not folder.resolve().is_relative_to(ART.resolve()) or folder.is_symlink():
        raise RuntimeError(f"Répertoire hors périmètre : {folder}")
    for path in folder.rglob("*"):
        if path.is_symlink():raise RuntimeError(f"Lien inattendu : {path}")
        if path.is_file():
            dest=CAP/path.relative_to(folder)
            if not dest.exists():
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(path,dest)
            elif dest.read_bytes()!=path.read_bytes():
                raise RuntimeError(f"Capture différente, conservation du dossier : {path}")
    shutil.rmtree(folder)


def package():
    triage,soa,robust,tf=refresh()
    report,slides,compact=snippets(triage,soa,robust,tf)
    rp=ROOT/"rapport_aegis.tex"; pp=ROOT/"presentation_aegis.tex"
    report_source=base_paths(rp.read_text(encoding="utf-8"))
    anchor=r"\chapter{Synthèse, limites et perspectives}"
    if r"\input{v3_report}" not in report_source:
        assert anchor in report_source
        report_source=report_source.replace(anchor,r"\input{v3_report}"+"\n\n"+anchor,1)
        report_source=report_source.replace(r"\textbf{Mots-clés :}", "Un agent Q-learning distinct apprend le triage en simulation. Deux playbooks SOAR démontrent la priorisation et le journal des décisions, avec validation humaine dans une interface web locale. Des expériences complémentaires examinent la robustesse des métadonnées et un second framework neuronal.\n\n"+r"\textbf{Mots-clés :}",1)
    if "D17_Benchmark_Initial.png" not in report_source:
        anchor=r"\evidence{artifacts/benchmark_validation/binary_metrics.csv}"
        report_source=report_source.replace(anchor,r"\fig{D17_Benchmark_Initial.png}{Benchmark initial : F1 et erreurs de validation des modèles binaires. En vert, les quatre architectures du stacking.}"+"\n"+anchor,1)
    if r"\input{v3_selection}" not in report_source:
        anchor=r"\section{Évaluation historique après sélection}"
        assert anchor in report_source
        report_source=report_source.replace(anchor,r"\input{v3_selection}"+"\n\n"+anchor,1)
    diversity=read(ART/"diversity_v3/summary.json")
    selection=r"""
\subsection{Justification des quatre algorithmes}
La sélection des architectures combine le benchmark initial et une hypothèse de diversité des mécanismes. RF obtient un F1 de 99,9565\,\% et HGB de 99,9666\,\% sur les 47 variables. RF réduit la variance par agrégation d'arbres entraînés sur des échantillons différents ; HGB optimise progressivement la fonction de perte. MLP (F1 99,8830\,\%) apprend une frontière non linéaire avec des couches neuronales. L'Autoencoder (F1 99,7099\,\%) offre un signal distinct : il apprend à reconstruire les flux normaux.

Sur cette validation initiale, l'Autoencoder et K-means ne manquent que deux attaques chacun ; le premier génère 172 faux positifs, contre 3\,486 pour K-means. Cela motive le choix de l'Autoencoder comme candidat non supervisé. DBSCAN est étudié sur 3\,000 observations en PCA 2D pour comprendre la structure et le bruit ; aucun F1 binaire ne lui est attribué. La régression logistique, Decision Tree et Isolation Forest restent des comparateurs, et les SVM font l'objet d'une étude d'hyperparamètres séparée. Le choix des quatre architectures n'est donc pas un classement mécanique des quatre plus hauts F1.
\fig{D18_Selection_Stacking_NIDS.png}{Nouvelle validation avec les sept variables déployables candidates et plusieurs candidats de fusion.}
Après réduction à sept variables et réentraînement dans le protocole d'ensemble, les F1 individuels MLP et AE diminuent à 94,0621\,\% et 50,6213\,\%. Le RF conserve 99,8913\,\% de F1. Le méta-modèle apprend à combiner les scores sans leur imposer un vote égal. Sur validation, les arbres avec AE réalisent 41 FP et 33 FN, contre 45 FP et 33 FN pour les arbres seuls ; l'hybride complet obtient 44 FP et 34 FN, contre 40 FP et 25 FN pour le RF seul. Ces comparaisons démontrent un intérêt d'étude, mais pas de supériorité générale du stacking complet.
"""
    diversity_frame=""
    if diversity:
        from model_selection_diagrams import plot_diversity
        plot_diversity(diversity)
        rf_fn=diversity['metrics']['rf']['fn']
        shared=diversity['common_misses_all_four']
        recovered=rf_fn-shared
        recovered_pct=f"{100*recovered/rf_fn:.0f}"
        comparisons="\n".join(f"{x['model'].replace('_',r'\_')} & {x['rf_misses_flagged_by_model']} & {x['common_misses']} & {x['model_misses_flagged_by_rf']} "+r"\\" for x in diversity["rf_relative"])
        selection+=rf"""
\begin{{table}}[H]\centering\small
\begin{{tabular}}{{lrrr}}\toprule Modèle & FN RF retrouvés & FN communs & FN modèle retrouvés par RF \\\midrule
{comparisons}
\bottomrule\end{{tabular}}\caption{{Complémentarité des erreurs sur la validation historique.}}\end{{table}}
\paragraph{{Diversité observée.}} Sur les {diversity['attacks']} flux malveillants de validation, RF en manque {rf_fn}. Parmi eux, au moins un des trois autres modèles en signale {recovered} ({recovered_pct}\,\%) et seuls {shared} sont manqués par les quatre modèles de base aux seuils figés. Les ensembles d'erreurs se recouvrent : il ne faut pas additionner les nombres de détections complémentaires. L'Autoencoder signale 21 des 25 faux négatifs de RF, mais génère 47\,156 faux positifs au total. Le stacking retrouve seulement deux faux négatifs de RF et manque 11 flux malveillants correctement détectés par RF. Le bilan net de l'hybride est donc de neuf faux négatifs supplémentaires. Cette étude mesure la diversité des prédictions, pas le gain d'un système opérationnel. Le RF demeure le meilleur compromis mesuré.
\fig{{D19_Complementarite_Erreurs.png}}{{Recouvrement des faux négatifs de RF avec les autres modèles.}}
\evidence{{artifacts/diversity_v3/summary.json}}
"""
        diversity_frame=rf"""
\begin{{frame}}[t]{{Complémentarité des quatre modèles}}
\aegissub{{Validation historique : 29 904 flux malveillants, dont {rf_fn} manqués par RF.}}
\begin{{columns}}[T,totalwidth=\textwidth]
\begin{{column}}{{0.69\textwidth}}
\aegispic{{D19_Complementarite_Erreurs.png}}{{\linewidth}}{{4.4cm}}
\end{{column}}
\begin{{column}}{{0.28\textwidth}}
\aegisstat{{{recovered}/{rf_fn}}}{{FN de RF signalés par au moins un autre modèle}}
\smallskip
\aegisstat{{{shared}}}{{FN communs aux quatre modèles}}
\smallskip
\footnotesize AE : 21 FN retrouvés, mais 47 156 FP au total.
\end{{column}}
\end{{columns}}
\aegistake{{Les erreurs diffèrent ; le stacking n'exploite qu'une partie de cette diversité (34 FN contre 25 pour RF).}}
\aegissource{{analyse des prédictions gelées sur la validation historique.}}
\note{{Les 23/25 représentent la réunion des détections des trois autres modèles, et non la performance du stacking ni un résultat de test indépendant. Les 8, 5 et 21 peuvent se recouvrir. Le stacking retrouve deux FN de RF mais en crée onze supplémentaires par rapport à RF.}}
\end{{frame}}
""".strip()
    (ROOT/"v3_selection.tex").write_text(selection,encoding="utf-8")
    rp.write_text(report_source,encoding="utf-8")
    # The original long deck is kept as an explanatory appendix.
    detailed=ROOT/"presentation_aegis_detaillee.tex"
    if not detailed.is_file():
        original=base_paths(pp.read_text(encoding="utf-8"))
        marker=r"\begin{frame}[t]{Conclusion : contributions et perspectives}"
        assert marker in original
        detailed.write_text(original.replace(marker,r"\input{v3_slides}"+"\n"+marker,1),encoding="utf-8")
    original=detailed.read_text(encoding="utf-8")
    frames_old=re.findall(r"\\begin\{frame\}.*?\\end\{frame\}",original,flags=re.S)
    initial_frame=r"""
\begin{frame}[t]{Benchmark initial : choix des architectures}
\aegissub{47 variables, 200 000 flux d'apprentissage et 345 229 de validation.}
\begin{center}\aegispic{D17_Benchmark_Initial.png}{0.99\linewidth}{4.75cm}\end{center}
\aegistake{RF et HGB : précision des arbres. MLP : frontière neuronale. AE : reconstruction du normal (2 FN, 172 FP contre 3 486 FP pour K-means).}
\note{Le graphique résume neuf candidats binaires sur les mêmes flux de validation. Les quatre architectures vertes sont étudiées pour la diversité des mécanismes. DBSCAN reste exploratoire, et les résultats ne constituent pas une preuve de complémentarité par erreur individuelle.}
\end{frame}
""".strip()
    selection_frame=r"""
\begin{frame}[t]{Sélection sur validation : 7 variables}
\aegissub{Comparaison des architectures après adaptation au contrat NIDS.}
\begin{center}\aegispic{D18_Selection_Stacking_NIDS.png}{0.98\linewidth}{4.75cm}\end{center}
\aegistake{RF donne le meilleur F1 de validation. L'hybride complet est un comparateur, pas un remplacement.}
\note{Le RF est la référence. L'autoencodeur et le MLP seuls perdent en performance avec les sept variables. Les arbres plus AE réduisent de quatre les faux positifs par rapport aux arbres seuls, avec le même nombre de faux négatifs.}
\end{frame}
""".strip()
    original=original.replace(frames_old[12],initial_frame,1).replace(frames_old[16],selection_frame,1)
    diversity_input=r"\input{v3_diversity}"
    if diversity_input not in original:
        original=original.replace(selection_frame,selection_frame+"\n"+diversity_input,1)
    (ROOT/"v3_diversity.tex").write_text(diversity_frame+"\n",encoding="utf-8")
    detailed.write_text(original,encoding="utf-8")
    preamble=original.split(r"\begin{document}",1)[0]+r"\begin{document}"+"\n"
    frames=re.findall(r"\\begin\{frame\}.*?\\end\{frame\}",original,flags=re.S)
    assert len(frames)==30, len(frames)
    added=re.findall(r"\\begin\{frame\}.*?\\end\{frame\}",slides,flags=re.S)
    assert len(added)==4
    # 16 slides with the measured diversity result, otherwise 15.
    ix=[0,1,4,12,9,14,17,19,22,25,28]
    selected=[frames[i] for i in ix]
    selected[1]=selected[1].replace(r"\begin{frame}[t]{Problématique}",r"\begin{frame}[t]{Problématique et objectif}")
    selected[1]=selected[1].replace(r"\end{block}",r"\end{block}"+"\n"+r"\small Objectif : comparer les modèles, expliquer leurs prédictions et tester leur intégration passive.",1)
    selected[10]=selected[10].replace(r"Test historique déjà consulté, rejeu de vecteurs hors ligne.",r"Test historique déjà consulté, rejeu hors ligne. Q-learning et glouton : 10/10 catégories, contre 6,46 en aléatoire.")
    selected[6]=r"""
\begin{frame}[t]{Sélection et test historique}
\aegissub{Le modèle de référence est choisi sur validation. Les seuils restent figés pour le test.}
\begin{columns}[T,totalwidth=\textwidth]
\begin{column}{0.60\textwidth}
\aegispic{D18_Selection_Stacking_NIDS.png}{\linewidth}{4.9cm}
\end{column}
\begin{column}{0.37\textwidth}
\aegishead{Test : 348 144 flux}
\aegisstat{99,8631\,\%}{F1 RF (59 FP, 26 FN)}
\smallskip
\aegisstat{99,8373\,\%}{F1 stacking (65 FP, 36 FN)}
\smallskip
\scriptsize GB recherche (47 variables) : F1 99,9903\,\%.
\end{column}
\end{columns}
\aegistake{RF reste le meilleur modèle NIDS ; l'ensemble permet de comparer les mécanismes de décision.}
\note{Le diagramme est la validation historique à sept variables ; les chiffres à droite viennent du test historique. Il ne faut pas confondre ces deux populations. L'hybride complet est évalué sur le même test déjà consulté, pas un deuxième test indépendant.}
\end{frame}
""".strip()
    closing=frames[-1].replace(r"\item Q-learning pour la couverture des tests.",r"\item Q-learning : couverture et triage."+"\n"+r"\item Robustesse et SOAR simulé.")
    if diversity_frame:selected.insert(7,diversity_frame)
    concise=preamble+"\n\n".join(selected)+"\n"+compact+"\n"+added[2]+"\n"+added[3]+"\n"+closing+"\n"+r"\end{document}"+"\n"
    assert concise.count(r"\begin{frame}")==15+bool(diversity_frame)
    pp.write_text(concise,encoding="utf-8")
    (ROOT/"v3_report.tex").write_text(report,encoding="utf-8")
    (ROOT/"v3_slides.tex").write_text(slides,encoding="utf-8")
    folders=[
        (ART/"report_build/AEGIS_Overleaf",[rp,ROOT/"v3_report.tex",ROOT/"v3_selection.tex"],"AEGIS_Overleaf.zip"),
        (ART/"presentation_build/AEGIS_Presentation",[pp,detailed,ROOT/"v3_slides.tex",ROOT/"v3_diversity.tex"],"AEGIS_Presentation_Overleaf.zip"),
    ]
    for folder,files,archive in folders:
        folder.mkdir(parents=True,exist_ok=True)
        for file in files:shutil.copy2(file,folder/file.name)
        safe_remove_duplicate(folder/"captures")
        with zipfile.ZipFile(folder.parent/archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for file in files:z.write(file,file.name)
            z.writestr("README.txt","Ajouter le dossier captures/ original du projet lors de l'import Overleaf. Compilation locale : les fichiers LaTeX utilisent automatiquement ../../../captures/.\n")
        print("Sources actualisées :",folder, "— ZIP sans duplication des captures")
    print("Robustesse :", "mesurée" if robust else "en attente")
    print("TensorFlow :", "mesuré" if tf else "en attente")


if __name__=="__main__":
    package()
