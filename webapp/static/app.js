"use strict";
const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? "—").replace(/[&<>"']/g, x=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[x]));
const pct = (n,d=2) => n===null||n===undefined||n==="" ? "—" : (100*Number(n)).toFixed(d)+" %";
const num = (n,d=3) => Number.isFinite(Number(n)) ? Number(n).toFixed(d) : "—";
const fmt = (n) => Number(n).toLocaleString("fr-FR");
const image = (name) => S.evidence.includes(name) ? '<img class="chart" src="/evidence/'+encodeURIComponent(name)+'" alt="'+esc(name)+'">' : "";
const tag = (v,klass="") => '<span class="tag '+esc(klass)+'">'+esc(v)+'</span>';
const stat = (v,label) => '<div class="stat"><strong>'+esc(v)+'</strong><small>'+esc(label)+'</small></div>';
const empty = (txt) => '<div class="empty">'+esc(txt)+'</div>';
function table(headers, rows) {
  return '<div class="table-wrap"><table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map((x,i)=>'<td class="'+(i===0?"":"num")+'">'+esc(x)+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
}
let S, page="cases", selected="TCP_RECON", filter="all", flowIndex=0, workload=0;
const titles={cases:"Investigation",audit:"Journal des décisions",models:"Comparaison des modèles",rl:"Agent de triage",robust:"Robustesse & Keras",red:"Couverture Red Team",evidence:"Bibliothèque de preuves"};
const intro=(title,sub)=>'<div class="page-title"><div><div class="eyebrow">AEGIS Decision Lab</div><h1>'+esc(title)+'</h1><p>'+esc(sub)+'</p></div></div>';
async function refresh(){
  const r=await fetch("/api/state"); if(!r.ok)throw new Error("Lecture des résultats impossible");
  S=await r.json(); render();
}
function render(){
  $("#section-title").textContent=titles[page];
  document.querySelectorAll("#nav button").forEach(x=>x.classList.toggle("active",x.dataset.page===page));
  const views={cases:renderCases,audit:renderAudit,models:renderModels,rl:renderRL,robust:renderRobust,red:renderRed,evidence:renderEvidence};
  $("#content").innerHTML=views[page]();
  bind();
}
function renderCases(){
  const c=S.cases.find(x=>x.id===selected)||S.cases[0];
  if(!c)return intro("Dossiers d'investigation","Preuves réseau et décisions humaines")+empty("Aucune suite de laboratoire importée.");
  const cases=S.cases.filter(x=>filter==="all"||x.priority===filter);
  const order=[...cases].sort((a,b)=>a.priority.localeCompare(b.priority));
  const list=order.map(x=>'<button class="case '+(x.id===c.id?"chosen":"")+'" data-case="'+esc(x.id)+'">'+tag(x.priority,x.priority)+'<strong>'+esc(x.title)+'</strong><small>'+fmt(x.flows)+' flux · '+esc(x.id)+'</small></button>').join("");
  const p=c.predictions[flowIndex]||c.predictions[0], scores=p?.scores||{};
  const status=c.candidate?"Alerte candidate":c.review?"Revue seulement":"Aucune alerte candidate";
  const scoreRows=[["RF","rf"],["Gradient Boosting","gb"],["MLP","mlp"],["Autoencoder (erreur)","ae"],["Stacking hybride","stack_hybrid"]].map(([label,k])=>{
    const v=Number(scores[k]??0),t=c.thresholds[k],ratio=Math.max(0,Math.min(100,100*v));
    return '<div class="score"><span>'+esc(label)+'</span><div class="score-track"><div class="score-fill" style="width:'+ratio+'%"></div>'+(t!==undefined?'<i class="score-threshold" style="left:'+Math.max(0,Math.min(100,100*t))+'%"></i>':'')+'</div><span class="score-value">'+num(v,6)+'</span></div>';
  }).join("");
  const ctx=c.context;
  const context=ctx?'<div class="stats">'+stat(num(ctx.max_context_score),"Score max. HGB")+stat(ctx.max_distinct_dst_ports,"Ports distincts max.")+stat(ctx.session_review?.context_policy?"Oui":"Non","Corroboration règle")+'</div>':'<p class="muted small">Analyse contextuelle TCP non disponible pour ce scénario.</p>';
  const play=S.playbooks[c.playbook];
  const qvals=S.triage?.q_table?.[9*c.severity+3*c.confidence+workload]||[];
  const qActions=["ignorer","analyser","escalader"];
  const best=qvals.length?qActions[qvals.indexOf(Math.max(...qvals))]:"indisponible";
  const rlControl='<label for="workload">Charge de travail simulée</label><select id="workload" aria-label="Charge de travail">'+["Faible","Moyenne","Élevée"].map((x,i)=>'<option value="'+i+'" '+(workload===i?"selected":"")+'>'+x+'</option>').join("")+'</select><div class="notice">Conseil RL : <strong>'+esc(best)+'</strong><br><span class="small">État ('+c.severity+', '+c.confidence+', '+workload+'). Valeurs Q : '+qvals.map((v,i)=>qActions[i]+' '+num(v)).join(" / ")+'. Politique synthétique, décision réservée à l’analyste.</span></div>';
  const panel=play?'<h2>'+esc(c.playbook)+' · '+esc(play.title)+'</h2><ol class="steps">'+play.steps.map(x=>'<li>'+esc(x)+'</li>').join("")+'</ol>'+rlControl+'<form id="decision-form"><div class="form-row"><label for="analyst">Analyste</label><input id="analyst" maxlength="80" required placeholder="Nom de l’analyste"><label for="note">Justification</label><textarea id="note" maxlength="500" required placeholder="Motif de la décision"></textarea></div><div class="actions"><button type="submit" class="primary" value="approved">Approuver la simulation</button><button type="submit" class="danger" value="rejected">Refuser</button></div></form>':'<h2>Réponse</h2>'+empty("Contrôle sans candidat : aucun playbook proposé.");
  return intro("Dossiers & triage","Comparer les cinq scores, examiner le contexte et décider d’une réponse simulée.")
    +'<div class="case-layout"><aside class="panel case-list"><h2>File d’investigation</h2><select id="filter" class="filter" aria-label="Priorité"><option value="all">Tous les dossiers</option>'+["P1","P2","P3","P4"].map(x=>'<option value="'+x+'" '+(filter===x?"selected":"")+'>'+x+'</option>').join("")+'</select>'+list+'</aside><div><article class="panel"><div class="detail-head"><div><span class="eyebrow">'+esc(c.id)+' · '+esc(c.role)+'</span><h2>'+esc(c.title)+'</h2><span class="muted small">'+esc(c.source)+'</span></div>'+tag(status,c.priority)+'</div><div class="stats">'+stat(c.flows,"Flux capturés")+stat(c.rf_flags+" / "+c.hybrid_flags,"Alertes RF / Stacking")+stat(c.raw_suricata,"Flux avec signature brute")+'</div><div class="notice '+(c.review?"amber":"")+'">'+esc(c.reason)+'</div><div class="two-col"><div><div class="section-title"><h2>Scores du flux</h2></div><select id="flow" aria-label="Flux réseau">'+c.predictions.map((x,i)=>'<option value="'+i+'" '+(flowIndex===i?"selected":"")+'>'+esc(x.src_ip)+' → '+esc(x.dest_ip)+':'+esc(x.features?.L4_DST_PORT)+' · '+esc(x.flow_id)+'</option>').join("")+'</select>'+ (c.predictions.length ? scoreRows : empty('Archive publique : détails individuels non publiés.'))+'<p class="muted small">Traits bruns : seuils RF / stacking. L’erreur AE n’est pas une probabilité.</p></div><div><h2>Lecture comportementale</h2>'+context+'<p class="small muted">Les signatures brutes, dont les checksums, ne suffisent pas à confirmer une attaque.</p><h3>Variables du flux</h3>'+table(["Variable","Valeur"],Object.entries(p?.features||{}).map(([k,v])=>[k,num(v,Number.isInteger(v)?0:3)]))+'</div></div></article><div class="section panel">'+panel+'</div></div></div>';
}
function renderModels(){
  const hist=S.historical.filter(x=>x.split==="test"), ctx=S.context.filter(x=>x.split==="test");
  const initial=S.selection?.initial||[], nids=S.selection?.nids||[];
  const diversity=S.diversity?.rf_relative||[];
  const benchmark=initial.length?'<div class="panel"><h2>Benchmark initial · 47 variables</h2><p class="small muted">345 229 flux de validation. Les quatre architectures vertes sont étudiées dans le stacking. DBSCAN est une exploration de clusters, pas un classifieur évalué par F1.</p>'+image("D17_Benchmark_Initial.png")+table(["Modèle","F1 attaque","Rappel","FP","FN"],initial.map(x=>[x.model,pct(x.f1_attack,3),pct(x.recall_attack,3),x.fp,x.fn]))+'</div><div class="section panel"><h2>Choix de l’ensemble · 7 variables</h2>'+image("D18_Selection_Stacking_NIDS.png")+'<div class="notice">RF = référence retenue. GB corrige successivement les erreurs des arbres ; MLP représente une frontière neuronale ; AE fournit une erreur de reconstruction. La diversité des architectures ne prouve pas un gain de performance.</div>'+(diversity.length?table(["Modèle","FN RF retrouvés","FN communs","FP RF non signalés"],diversity.map(x=>[x.model,x.rf_misses_flagged_by_model,x.common_misses,x.rf_false_alerts_not_flagged_by_model])):"")+'</div>':'';
  return intro("Comparaison des modèles","Benchmark, validation et test historique : les seuils restent ceux de validation.")+benchmark
  +'<div class="section panel"><h2>Test historique · 7 variables NIDS</h2>'+table(["Modèle","F1 attaque","Rappel","FP","FN"],hist.map(x=>[x.model,pct(x.f1_attack,4),pct(x.recall_attack,4),x.fp,x.fn]))+'<div class="notice">Le RF reste légèrement meilleur sur ce test. Le stacking constitue le comparateur expérimental à quatre modèles.</div>'+image("dual_test_comparison.png")+'</div><div class="section model-grid"><div class="panel"><h2>Fenêtres contextuelles</h2>'+table(["Modèle","F1","Rappel","FP","FN"],ctx.map(x=>[x.model,pct(x.f1_attack),pct(x.recall_attack),x.fp,x.fn]))+image("D11_Contexte_Comparaison_Historique.png")+'</div><div class="panel"><h2>Explicabilité SHAP · RF</h2>'+image("nids_shap_bar.png")+'<p class="small muted">Importance moyenne des variables sur l’échantillon d’explication.</p></div></div><div class="section panel"><h2>Architecture de stacking</h2>'+image("D06_Stacking_Inference.png")+'</div>';
}
function renderRL(){
  const r=S.triage;
  return intro("Agent de triage","Évaluation indépendante dans un environnement synthétique à 27 états et trois actions.")
    +(r?'<div class="panel"><div class="stats">'+stat(r.states,"États")+stat(fmt(r.train_episodes),"Épisodes entraînement")+stat(fmt(r.test_episodes*r.steps_per_episode),"Décisions test par politique")+'</div>'+table(["Politique","Récompense/action","Incidents ignorés","Taux ignoré","Escalade bénigne"],r.metrics.map(x=>[x.policy,num(x.mean_reward),x.ignored_incidents,pct(x.ignored_incident_rate),pct(x.benign_escalation_rate)]))+image("D13_Triage_Q_Learning.png")+'<div class="notice">Compromis : Q-learning ignore moins d’incidents que la règle, avec une charge d’analyse plus élevée. Récompenses et événements simulés.</div></div>':empty("Entraînement non exécuté."));
}
function renderRobust(){
  const r=S.robustness,t=S.tensorflow;
  const robust=r?table(["Modèle","Scénario","F1","Rappel","FP","FN"],r.metrics.map(x=>[x.model,x.scenario,pct(x.f1_attack,3),pct(x.recall_attack,3),x.fp,x.fn]))+'<p>Contrôle d’intégrité : '+fmt(r.guard.injected_rejected)+' / '+fmt(r.guard.injected)+' valeurs invalides rejetées. Abstention ≠ détection.</p>'+image("D15_Robustesse.png"):empty("Expérience préparée. Résultats indisponibles tant que l’entraînement n’a pas terminé.");
  const tf=t?'<div class="stats">'+stat(pct(t.metrics.f1_attack,3),"F1 attaque")+stat(pct(t.metrics.recall_attack,3),"Rappel")+stat(t.epochs,"Époques")+'</div><p>Architecture : '+esc(t.architecture.join(" → "))+' · TensorFlow '+esc(t.version)+'</p>'+image("D16_TensorFlow.png"):empty("Mini MLP Keras préparé. Mesures non encore importées.");
  return intro("Robustesse & second framework","Tests hors ligne de précision des mesures et d’intégrité, sans génération de trafic.")+'<div class="panel"><h2>Contrôle vs augmentation robuste</h2>'+robust+'</div><div class="section panel"><h2>Mini MLP TensorFlow / Keras</h2>'+tf+'</div>';
}
function renderRed(){
  return intro("Couverture Red Team","Planification IA sur dix catégories historiques. Le rejeu des données ne constitue pas une attaque réseau.")
    +'<div class="panel"><h2>Planification de couverture</h2>'+table(["Politique","Catégories moyennes","Couverture complète"],S.planner.map(x=>[x.policy,num(x.mean_categories,2),pct(x.full_coverage_rate)]))+image("q_learning_curve.png")+'</div><div class="section panel"><h2>Rejeu historique par famille</h2>'+table(["Famille","Modèle","Flux","Signalés","Taux"],S.red.map(x=>[x.scenario,x.model,x.flows,x.flagged,pct(x.flag_rate)]))+'<p class="muted small">Échantillon historique distinct du test réseau. La classe bénigne est un contrôle.</p></div>';
}
function renderAudit(){
  const entries=[...S.audit].reverse(), demos=S.simulation?.records||[];
  function item(x, demo){return '<div class="audit-item">'+tag(demo?"DEMO FICTIVE":"DÉCISION UTILISATEUR")+' <span class="small muted">'+esc(x.timestamp)+'</span><strong>'+esc(x.ticket)+' · '+esc(x.case)+' · '+esc(x.playbook)+'</strong><span>'+esc(x.analyst)+' · '+esc(x.human_decision)+' · '+esc(x.human_justification)+'</span><details><summary>Trace du raisonnement et résultat simulé</summary><pre>'+esc(JSON.stringify(x,null,2))+'</pre></details></div>';}
  return intro("Journal des décisions","Les approbations humaines sont conservées séparément des démonstrations fictives.")+'<div class="panel"><div class="section-title"><h2>Décisions de cette interface</h2>'+tag(entries.length+" entrées")+'</div>'+(entries.map(x=>item(x,false)).join("")||empty("Aucune décision utilisateur. Ouvrez un dossier et choisissez une réponse."))+'</div><div class="section panel"><h2>Deux playbooks : démonstrations fictives</h2>'+demos.map(x=>item(x,true)).join("")+'</div>';
}
function renderEvidence(){
  return intro("Bibliothèque de preuves","Captures et diagrammes originaux du projet, sans duplication.")+'<div class="panel"><input id="evidence-search" placeholder="Filtrer les fichiers (SHAP, D13, RF, etc.)" aria-label="Filtrer les preuves"><div id="gallery" class="section evidence-grid">'+gallery("")+'</div></div>';
}
function gallery(q){return S.evidence.filter(x=>x.toLowerCase().includes(q.toLowerCase())).map(x=>'<button class="evidence-thumb" data-image="'+esc(x)+'"><img loading="lazy" src="/evidence/'+encodeURIComponent(x)+'" alt="'+esc(x)+'"><span>'+esc(x)+'</span></button>').join("");}
function toast(message){const t=$("#toast");t.textContent=message;t.classList.add("visible");setTimeout(()=>t.classList.remove("visible"),4500);}
function bind(){
  document.querySelectorAll("[data-case]").forEach(b=>b.onclick=()=>{selected=b.dataset.case;flowIndex=0;workload=0;render();});
  if($("#filter"))$("#filter").onchange=e=>{filter=e.target.value;render();};
  if($("#workload"))$("#workload").onchange=e=>{workload=Number(e.target.value);render();};
  if($("#flow"))$("#flow").onchange=e=>{flowIndex=Number(e.target.value);render();};
  if($("#evidence-search"))$("#evidence-search").oninput=e=>{$("#gallery").innerHTML=gallery(e.target.value);};
  if($("#decision-form"))$("#decision-form").onsubmit=async e=>{
    e.preventDefault();
    const btn=e.submitter; if(!btn)return;
    const payload={case:selected,decision:btn.value,workload,analyst:$("#analyst").value,note:$("#note").value};
    btn.disabled=true;
    try{
      const r=await fetch("/api/decision",{method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":$('meta[name="csrf-token"]').content},body:JSON.stringify(payload)});
      const result=await r.json(); if(!r.ok)throw new Error(result.error||"Décision refusée");
      await refresh(); toast("Décision enregistrée : "+result.ticket+" · simulation");
    }catch(err){toast(err.message);btn.disabled=false;}
  };
}
$("#nav").addEventListener("click", e=>{const b=e.target.closest("[data-page]");if(b&&S){page=b.dataset.page;render();}});
$("#content").addEventListener("click",e=>{const b=e.target.closest("[data-image]");if(b){$("#image-full").src="/evidence/"+encodeURIComponent(b.dataset.image);$("#image-dialog").showModal();}});
$("#close-image").onclick=()=>$("#image-dialog").close();
refresh().catch(e=>{$("#content").textContent=e.message;});
