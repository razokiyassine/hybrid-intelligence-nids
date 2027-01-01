"""Original, reproducible explanatory figures for the AEGIS report.

No existing capture is modified.  These are conceptual diagrams, not measured
results; the measured results are in the original artifacts and captures.
"""
from pathlib import Path
import csv
from math import atan2, cos, sin, pi
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "captures"
OUT.mkdir(exist_ok=True)
W, H = 1800, 1000
INK, SECOND, LINE = "#17324d", "#45617a", "#b8c9d8"
BLUE, TEAL, VIOLET, ORANGE = "#125ca3", "#087d80", "#7146aa", "#a65c17"
PALE = {BLUE: "#e9f2ff", TEAL: "#e5f5f3", VIOLET: "#f1eafa", ORANGE: "#fff1df", INK: "#edf2f6"}
FONTS = Path("C:/Windows/Fonts")
def font(size, bold=False):
    names = ["arialbd.ttf" if bold else "arial.ttf", "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
    for name in names:
        for p in (FONTS / name, name):
            try: return ImageFont.truetype(str(p), size)
            except OSError: pass
    return ImageFont.load_default()

def canvas(title, subtitle):
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((0,0,W,15), fill=TEAL)
    d.text((65,55), title, font=font(52,True), fill=INK)
    d.text((67,123), subtitle, font=font(30), fill=SECOND)
    d.line((65,182,W-65,182), fill=LINE, width=3)
    d.line((65,H-66,W-65,H-66),fill=LINE,width=2)
    d.text((65,H-52),"AEGIS  •  Schéma de principe original  |  Projet IA et cybersécurité",font=font(23),fill=SECOND)
    return im,d

def center(d, x,y, txt, size=32, fill=INK, bold=False):
    d.multiline_text((x,y),txt,font=font(size,bold),fill=fill,anchor="mm",align="center",spacing=8)

def box(d, b, title, detail="", color=BLUE, size=34):
    x,y,X,Y=b
    d.rounded_rectangle(b,radius=21,fill=PALE[color],outline=color,width=3)
    if detail:
        center(d,(x+X)/2,y+47,title,size,color,True)
        center(d,(x+X)/2,(y+Y)/2+22,detail,27,INK)
    else: center(d,(x+X)/2,(y+Y)/2,title,size,color,True)

def arrow(d, points, color=SECOND, width=5):
    d.line(points, fill=color,width=width,joint="curve")
    (x,y),(X,Y)=points[-2:]; a=atan2(Y-y,X-x)
    d.polygon([(X,Y),(X-19*cos(a-.49),Y-19*sin(a-.49)),(X-19*cos(a+.49),Y-19*sin(a+.49))],fill=color)

def label(d,x,y,s,size=26,color=SECOND): center(d,x,y,s,size,color)

def save(im,name):
    im.save(OUT/name,dpi=(220,220))

# 1: laboratory architecture
im,d=canvas("Architecture AEGIS : entraînement et validation", "Deux niveaux complémentaires : données historiques et banc d'essai réseau isolé.")
box(d,(70,230,525,410),"Windows / Docker","Dataset → apprentissage\nValidation → modèles figés",BLUE)
box(d,(70,650,525,830),"Kali red-01","Plan Q-learning hors ligne\nTests réseau autorisés",ORANGE)
box(d,(680,230,1120,410),"Artefacts IA","RF + GB + MLP + AE\nMéta-modèle, seuils, hashes",VIOLET)
box(d,(680,650,1120,830),"Debian soc-01","PCAP → Suricata → EVE\n7 variables par flux",TEAL)
box(d,(1230,420,1730,660),"Analyse Blue Team","RF et stacking hybride\nContexte TCP / corrélation\nPreuves et décisions",TEAL)
arrow(d,[(525,320),(680,320)]); arrow(d,[(525,740),(680,740)],ORANGE)
label(d,603,700,"LAN",24,ORANGE)
arrow(d,[(900,410),(900,650)],VIOLET); label(d,1035,530,"Déploiement\nDocker",25,VIOLET)
arrow(d,[(1120,740),(1480,740),(1480,660)],TEAL)
arrow(d,[(1120,320),(1480,320),(1480,420)],VIOLET)
save(im,"D01_Architecture_IA_AEGIS.png")

# 2: data split
im,d=canvas("Préparation temporelle sans fuite de données", "Les étiquettes et identifiants servent à l'audit, jamais comme variables prédictives.")
box(d,(65,230,435,418),"Données brutes","2 365 424 flux\n10 familles",BLUE)
box(d,(515,230,945,418),"Nettoyage","14 815 doublons\n24 intervalles + 24 389\nflux inter-partitions",TEAL)
box(d,(1025,230,1735,418),"Contrat d'entrée","47 variables de recherche\n7 variables pour le candidat NIDS\nExclusion IP, timestamps, labels",VIOLET)
arrow(d,[(435,324),(515,324)]); arrow(d,[(945,324),(1025,324)])
label(d,900,482,"2 326 196 flux retenus — ordre chronologique",35,INK)
box(d,(65,565,1070,745),"Train  •  1 632 823","Ajustement des modèles / prétraitements",BLUE)
box(d,(1100,565,1390,745),"Validation","345 229 flux\nSeuils et sélection",TEAL,30)
box(d,(1420,565,1735,745),"Test","348 144 flux\nÉvaluation figée",VIOLET,30)
label(d,900,840,"Groupes 5-tuples disjoints entre partitions ; aucun réglage à partir du test final.",30)
save(im,"D02_Pipeline_Dataset.png")

# 3: supervised ensembles
im,d=canvas("Random Forest et Gradient Boosting", "Deux façons différentes de combiner plusieurs arbres de décision.")
label(d,460,224,"RANDOM FOREST  •  parallélisme",34,BLUE)
label(d,1340,224,"HISTOGRAM GRADIENT BOOSTING  •  séquence",31,VIOLET)
box(d,(65,290,855,395),"Échantillons bootstrap + sous-ensembles de variables",color=BLUE,size=29)
for x in (65,335,605):
    box(d,(x,465,x+250,595),"Arbre", "Gini / partition",BLUE,29)
    arrow(d,[(460,395),(460,430),(x+125,430),(x+125,465)],BLUE,4)
    arrow(d,[(x+125,595),(x+125,650),(460,650),(460,710)],BLUE,4)
box(d,(210,710,710,845),"Moyenne des scores","p_RF(attaque)",BLUE)
box(d,(970,290,1735,395),"Variables regroupées en histogrammes",color=VIOLET,size=31)
arrow(d,[(1353,395),(1353,428),(1082,428),(1082,465)],VIOLET)
for i,x in enumerate((970,1240,1510)):
    box(d,(x,465,x+225,595),f"Arbre {i+1}","Correction\nprogressive",VIOLET,29)
    if i<2: arrow(d,[(x+225,530),(x+270,530)],VIOLET)
arrow(d,[(1622,595),(1622,650),(1353,650),(1353,710)],VIOLET)
box(d,(1100,710,1605,845),"Somme additive","p_GB(attaque)",VIOLET)
d.line((902,220,902,875),fill=LINE,width=3)
save(im,"D03_RF_GradientBoosting.png")

# 4: MLP & AE layers represented by real layer sizes (not literal neurons)
im,d=canvas("Deep Learning : MLP et Autoencoder", "Architecture des réseaux dans le stacking NIDS à sept variables.")
label(d,900,226,"MLP supervisé — classification binaire",33,BLUE)
xs=[170,580,990,1400]; widths=[230,230,230,230]
for j,(x,sz,desc) in enumerate(zip(xs,[7,128,64,1],["Entrée x","ReLU + dropout","ReLU","Logit → sigmoïde"])):
    box(d,(x,278,x+230,450),str(sz),desc,BLUE,42)
    if j: arrow(d,[(xs[j-1]+230,364),(x,364)],BLUE)
label(d,900,490,"Apprentissage supervisé : BCEWithLogitsLoss pondérée",30,BLUE)
d.line((65,535,1735,535),fill=LINE,width=2)
label(d,900,575,"Autoencoder — reconstruction de flux normaux",33,TEAL)
xs=[85,440,795,1150,1505]
for j,(x,sz,desc) in enumerate(zip(xs,[7,64,16,64,7],["Entrée x","Encodeur","Code latent","Décodeur","Sortie x̂"])):
    box(d,(x,630,x+210,800),str(sz),desc,TEAL,42)
    if j: arrow(d,[(xs[j-1]+210,715),(x,715)],TEAL)
label(d,900,866,"Erreur MSE(x, x̂) → score d'anomalie ; ce score n'est pas une probabilité.",30,TEAL)
save(im,"D04_Reseaux_MLP_Autoencoder.png")

# 5: stack training separation
im,d=canvas("Stacking : apprendre à combiner sans fuite", "Le méta-modèle apprend sur des groupes distincts de ceux des modèles de base.")
box(d,(65,240,485,435),"Train base","500 000 flux\nAjuster RF, GB, MLP, AE",BLUE)
box(d,(65,580,485,775),"Train méta","150 000 flux\nGroupes disjoints",TEAL)
box(d,(620,240,1145,435),"4 modèles figés","RF, GB, MLP : scores\nAE : erreur de reconstruction",VIOLET)
box(d,(620,580,1145,775),"Matrice Z  (n × 4)","Scores calculés sur train méta\nÉtiquettes connues",VIOLET)
box(d,(1280,240,1735,435),"Validation","345 229 flux\nSélection + seuil",TEAL)
box(d,(1280,580,1735,775),"Méta-modèle","StandardScaler\nRégression logistique",BLUE)
arrow(d,[(485,337),(620,337)],BLUE); arrow(d,[(485,678),(620,678)],TEAL)
arrow(d,[(882,435),(882,580)],VIOLET); arrow(d,[(1145,678),(1280,678)],VIOLET)
arrow(d,[(1507,580),(1507,435)],TEAL)
label(d,900,860,"Test temporel distinct : modèles et seuils conservés, aucune réoptimisation.",30)
save(im,"D05_Stacking_Entrainement.png")

# 6: inference comparison
im,d=canvas("Inférence double : Random Forest et hybride", "Les deux décisions restent indépendantes et peuvent diverger.")
box(d,(60,405,375,585),"Flux réseau","Vecteur de 7 valeurs",TEAL)
for i,(name,desc,col) in enumerate([("Random Forest","p_RF",BLUE),("Gradient Boosting","p_GB",BLUE),("MLP","p_MLP",VIOLET),("Autoencoder","MSE",VIOLET)]):
    y=222+i*170
    box(d,(495,y,920,y+136),name,desc,col,32)
    arrow(d,[(375,495),(420,495),(420,y+68),(495,y+68)],col,4)
    arrow(d,[(920,y+68),(980,y+68),(980,590),(1070,590)],col,4)
box(d,(1070,495,1735,685),"StandardScaler + LogisticRegression","z = [p_RF, p_GB, p_MLP, MSE]\nScore hybride → seuil 0,184783",VIOLET,32)
box(d,(1070,222,1735,365),"RF seul : seuil 0,323287","Comparateur de référence",BLUE,32)
arrow(d,[(920,290),(1070,290)],BLUE,5)
box(d,(1070,770,1735,890),"Deux décisions binaires",color=TEAL,size=36)
arrow(d,[(1400,685),(1400,770)],VIOLET)
arrow(d,[(1735,293),(1770,293),(1770,830),(1735,830)],BLUE,4)
save(im,"D06_Stacking_Inference.png")

# 7: contextual AI windows
im,d=canvas("IA contextuelle : d'un flux à une fenêtre TCP", "La diversité des ports révèle un comportement que le flux isolé peut masquer.")
label(d,900,228,"Flux ordonnés par temps de début et paire source → destination",31,INK)
d.line((100,340,1680,340),fill=SECOND,width=4)
for j in range(21):
    x=120+j*73; d.ellipse((x-9,331,x+9,349),fill=BLUE)
for j,txt in enumerate(["t = 0 s","5 s","10 s","15 s"]): label(d,100+j*525,300,txt,24)
d.rounded_rectangle((100,385,1150,445),radius=15,outline=TEAL,fill=PALE[TEAL],width=3)
center(d,625,415,"Fenêtre A : 10 s",29,TEAL,True)
d.rounded_rectangle((625,460,1680,520),radius=15,outline=VIOLET,fill=PALE[VIOLET],width=3)
center(d,1152,490,"Fenêtre B : décalage de 5 s",29,VIOLET,True)
box(d,(65,585,675,850),"7 caractéristiques","Nombre de flux ; ports dst distincts\nPorts src distincts ; ratio ports/flux\nPaquets moyens aller / retour\nFraction des flux très courts",BLUE,31)
box(d,(765,585,1245,850),"Histogram Gradient Boosting","Binaire : normal / reconnaissance\nScore ≥ 0,921690",VIOLET,29)
box(d,(1335,585,1735,850),"Corroboration","Politique explicite :\n≥ 10 ports distincts\nMême fenêtre : ML ET règle",TEAL,30)
arrow(d,[(675,717),(765,717)]); arrow(d,[(1245,717),(1335,717)])
save(im,"D07_IA_Contextuelle.png")

# 8: Q-learning
im,d=canvas("Q-learning : planification de couverture", "L'agent apprend l'ordre des catégories du rejeu historique, sans exécuter d'attaque.")
box(d,(65,240,535,450),"État s","Masque de 10 bits\nCatégories déjà couvertes\n2¹⁰ = 1 024 états",BLUE)
box(d,(665,240,1135,450),"Action a","Sélection d'une catégorie\nCatalogue fixe de 10 classes",VIOLET)
box(d,(1265,240,1735,450),"Environnement","Mise à jour du masque\nNouvelle classe : +1\nDoublon : −1",TEAL)
arrow(d,[(535,345),(665,345)]); arrow(d,[(1135,345),(1265,345)])
box(d,(420,645,1380,815),"Mise à jour de Q(s,a)","Q ← Q + 0,2 [ r + 0,9 max Q(s′,a′) − Q ]\n4 000 épisodes ; ε de 0,90 à 0,05",ORANGE,36)
arrow(d,[(1500,450),(1500,730),(1380,730)],TEAL); label(d,1530,575,"r, s′",27)
arrow(d,[(420,730),(300,730),(300,450)],ORANGE); label(d,300,575,"Politique\nε-greedy",26,ORANGE)
label(d,900,880,"Objectif : couverture des familles ; aucune récompense liée au contournement du NIDS.",28)
save(im,"D08_Q_Learning_Couverture.png")

# 9: explainability
im,d=canvas("SHAP : interprétation des scores IA", "Les contributions décrivent le comportement du modèle, pas une causalité réseau.")
box(d,(60,280,500,500),"Modèles retenus","GB : 47 variables\nRF : 7 variables",BLUE)
box(d,(640,280,1160,500),"Tree SHAP","Valeur de référence\nContributions φᵢ par variable",VIOLET)
box(d,(1300,225,1735,445),"Global","Barres |φ| moyennes\nBeeswarm (distribution)",TEAL)
box(d,(1300,565,1735,785),"Local","Expliquer TP, TN, FP, FN\nContribution positive / négative",TEAL)
arrow(d,[(500,390),(640,390)]); arrow(d,[(1160,390),(1230,390),(1230,335),(1300,335)])
arrow(d,[(1160,390),(1230,390),(1230,675),(1300,675)])
box(d,(60,600,1160,785),"Échantillon d'explication","500 lignes de validation par modèle ; 250 normales / 250 attaques.\nLes erreurs sont examinées séparément.",INK,32)
label(d,900,870,"L'interprétation aide à vérifier les dépendances et à comprendre les erreurs.",30)
save(im,"D09_Explicabilite_SHAP.png")

# 10: final triage logic
im,d=canvas("Décision Blue Team : corroborer les observations", "Les scores statistiques et les alertes de signature sont conservés séparément.")
box(d,(65,235,530,415),"Score RF","Seuil du modèle figé",BLUE)
box(d,(665,235,1130,415),"Score hybride","Seuil du méta-modèle figé",VIOLET)
box(d,(1265,235,1735,415),"Contexte TCP","HGB ET politique même fenêtre",TEAL,32)
for x in (297,897,1500): arrow(d,[(x,415),(x,470),(900,470),(900,520)],SECOND,4)
box(d,(540,520,1260,655),"Signal candidat prioritaire ?",color=INK,size=34)
box(d,(65,755,515,895),"Alerte candidate","RF OU hybride OU contexte",ORANGE,31)
box(d,(675,755,1125,895),"À examiner","HGB ou règle seuls",VIOLET,31)
box(d,(1285,755,1735,895),"Normal","Aucun des trois signaux",TEAL,31)
arrow(d,[(900,655),(900,690),(290,690),(290,755)],ORANGE); label(d,345,725,"Oui",25,ORANGE)
arrow(d,[(900,655),(900,755)],VIOLET); label(d,990,715,"Partiel",25,VIOLET)
arrow(d,[(900,655),(900,690),(1510,690),(1510,755)],TEAL); label(d,1565,725,"Non",25,TEAL)
save(im,"D10_Triage_Contexte.png")

# 11: measured context test scores, from CSV rather than hard-coded claims.
with (ROOT/"artifacts/context_deployment/context_metrics.csv").open(encoding="utf-8") as f:
    data={r["model"]:r for r in csv.DictReader(f) if r["split"]=="test"}
im,d=canvas("Contexte TCP : comparaison historique", "Test de 169 912 fenêtres, dont 2 796 de reconnaissance. F1 de la classe reconnaissance (0 à 1).")
L,R=470,1435
for j in range(6):
    x=L+(R-L)*j/5
    d.line((x,260,x,810),fill=LINE,width=2); label(d,x,842,f"{j/5:.1f}".replace(".",","),26)
for i,(k,title,col) in enumerate([( "context_hgb","HGB appris",BLUE),("context_rule","Politique seule",ORANGE),("context_fusion","HGB OU politique",VIOLET)]):
    row=data[k]; y=310+i*175; v=float(row["f1_attack"])
    d.text((80,y+23),title,font=font(31,True),fill=col)
    d.rounded_rectangle((L,y,R,y+90),radius=14,fill="#edf2f6")
    d.rounded_rectangle((L,y,L+max(3,(R-L)*v),y+90),radius=min(14,max(1,int((R-L)*v/2))),fill=col)
    d.text((1470,y+7),f"{v:.6f}".replace(".",","),font=font(36,True),fill=col)
    d.text((1470,y+53),f"FP {row['fp']}  |  FN {row['fn']}",font=font(23),fill=SECOND)
label(d,900,907,"Fusion OU historique ≠ corroboration ET de la décision finale en laboratoire.",28,INK)
save(im,"D11_Contexte_Comparaison_Historique.png")

# 12: actual final controlled session decisions.
with (ROOT/"artifacts/final_lab_validation01/final_sessions.csv").open(encoding="utf-8") as f:
    rows=list(csv.DictReader(f))
im,d=canvas("Validation finale : deux sessions réseau", "Décisions réellement observées ; les résultats individuels restent distincts du triage de session.")
cols=[("RF","rf"),("Stacking","stack_hybrid"),("HGB","context_hgb"),("Politique","context_policy"),("Contexte ET","context_corroborated"),("Alerte finale","triage")]
for j,(title,_) in enumerate(cols): center(d,470+j*225,285,title,28,INK,True)
for i,row in enumerate(rows):
    y=365+i*205
    d.text((75,y+16),"HTTP normal" if row["scenario"]=="normal" else "Reconnaissance",font=font(31,True),fill=INK)
    d.text((75,y+60),f"{row['flows']} flux",font=font(27),fill=SECOND)
    for j,(title,k) in enumerate(cols):
        yes=row[k].lower()==("candidate_alert" if k=="triage" else "true")
        x=365+j*225; c=ORANGE if yes else TEAL
        box(d,(x,y,x+210,y+135),"OUI" if yes else "NON",color=c,size=34)
label(d,900,839,"HTTP : à examiner, sans alerte candidate  |  Reconnaissance : alerte candidate",30,INK)
label(d,900,886,"2 sessions seulement : aucune extrapolation de performance à la production.",27)
save(im,"D12_Validation_Sessions_Reseau.png")

print("12 diagrammes AEGIS générés dans", OUT)
