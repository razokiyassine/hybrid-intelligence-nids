# 05 — Validation en laboratoire : trafic réel et analyse passive

Se limiter au réseau et aux machines autorisés de l'étape 04. Une reconnaissance de services ne constitue pas une exploitation réussie. Aucun trafic généré par l'IA ; les contrôles sont manuels. Suricata traite les PCAP hors ligne. Pour reproduire les chiffres, distinguer une session normale et une session de reconnaissance, sans mélanger les captures.

## A. Validation finale sur deux sessions

**Debian, terminal serveur :**

```bash
cd ~/aegis-ai-soc-v2
mkdir -p data/http_test
printf 'Normal traffic test\n' > data/http_test/health.txt
python3 -m http.server 18082 --bind 192.168.10.10 --directory "$PWD/data/http_test"
```

**Debian, second terminal :** capture bornée des communications de test.

```bash
cd ~/aegis-ai-soc-v2
test ! -e data/final_normal.pcap && sudo timeout 60 tcpdump -i ens33 -nn -s 0 -w data/final_normal.pcap 'host 192.168.10.20 and host 192.168.10.10 and tcp port 18082'
```

Pendant la capture, sur le client Kali :

```bash
for i in $(seq 1 12); do
  curl -fsS http://192.168.10.10:18082/health.txt
  sleep 1
done
```

Arrêter la capture après l'activité. Pour la reconnaissance autorisée, ouvrir la seconde capture sur Debian :

```bash
test ! -e data/final_recon.pcap && sudo timeout 60 tcpdump -i ens33 -nn -s 0 -w data/final_recon.pcap 'host 192.168.10.20 and host 192.168.10.10 and tcp portrange 18080-18100'
```

Depuis le client du laboratoire, la capture de référence correspond à une reconnaissance TCP limitée aux ports 18080–18100 de la seule VM SOC, 21 ports (dont HTTP 18082 ouvert). Utiliser exclusivement ce test autorisé, sans exploitation. La synthèse ci-dessous présente les deux sessions; la trace individuelle originale reste locale.

```bash
nmap -sT -Pn -n -p 18080-18100 --max-rate 10 192.168.10.10
```

![Synthèse des sessions](../captures/D12_Validation_Sessions_Reseau.png)

Après la capture : Debian, terminal analyse.

```bash
cd ~/aegis-ai-soc-v2
bash scripts/final_validate.sh
cat artifacts/final_lab_validation01/final_sessions.csv
```

Le script effectue le décodage Suricata, l'inférence RF/stacking et le contexte, puis produit le CSV/JSON des sessions. Il suppose que les dossiers de sortie n'existent pas. Le mode `-k none` est réservé au rejeu diagnostique de ces captures de laboratoire avec offload possible ; pas une recommandation de désactivation en production.

![Validation finale](../captures/D12_Validation_Sessions_Reseau.png)

## B. Suite multi-protocole indépendante

Arrêter le serveur HTTP simple. Dans un terminal Debian :

```bash
cd ~/aegis-ai-soc-v2
python3 scripts/lab_fixture.py
```

Ce service fictif accepte seulement le client du laboratoire, ne stocke aucun compte, et répond sur TCP 18082 / UDP 15353.

Pour chaque cas ci-dessous, lancer dans le second terminal Debian `bash scripts/capture_case.sh NOM_DU_CAS`, puis effectuer le contrôle correspondant sur le client avant la fin de la fenêtre de capture de 25 secondes. Les fichiers ne doivent pas déjà exister. HTTP_OK et TCP_RECON peuvent aussi réutiliser les deux captures de A (copier sous `data/live_cases/HTTP_OK.pcap` et `TCP_RECON.pcap`, sans les présenter comme de nouveaux tests).

| Cas | Contrôle sur le client | Résultat attendu protocolaire |
|---|---|---|
| HTTP_OK | curl sur /health.txt, trafic légitime | HTTP 200 |
| HTTP_MISSING | curl sur /missing | HTTP 404 |
| ACCESS_DENIED | curl sur /restricted | HTTP 403, refus fictif |
| AUTH_DENIED | POST vide sur /login (aucun mot de passe) | HTTP 401, refus fictif |
| DNS_OK | dig @192.168.10.10 -p 15353 health.aegis.test A +noedns | NOERROR |
| DNS_NX | dig @192.168.10.10 -p 15353 missing.aegis.test A +noedns | NXDOMAIN |
| TCP_CLOSED | connexion unique au port fermé 18081 | connexion refusée |
| TCP_RECON | reconnaissance autorisée décrite en A | ports distincts |

Les URLs HTTP sont limitées à `http://192.168.10.10:18082`. Pas de bruteforce, de charge malveillante ni de compte réel.

Après les huit captures :

```bash
bash scripts/suite_validate.sh
sudo python3 scripts/app_evidence.py --out artifacts/app_evidence01
cat artifacts/live_suite01/suite_summary.csv
```

![Synthèse des contrôles HTTP/DNS](../captures/C030_Application_Layer_Security_Evidence.png)

![Résultats multi-scénarios](../captures/C031_AEGIS_AI_SOC_Final_Dashboard.png)

Les six preuves de réponse protocolaire HTTP/DNS correspondent aux codes attendus. Aucun modèle de flux n'a signalé ces contrôles ni la reconnaissance : l'alerte candidate de reconnaissance provient du contexte corroboré. Le contexte est TCP uniquement, donc non applicable au DNS UDP. Voir les [preuves applicatives](../results/app_evidence01/app_evidence.json).

## C. Récupération vers le poste de travail

Depuis le poste de travail (remplacer USER@SOC_MGMT) :

```powershell
scp -r USER@SOC_MGMT:~/aegis-ai-soc-v2/artifacts/final_lab_validation01 artifacts/
scp -r USER@SOC_MGMT:~/aegis-ai-soc-v2/artifacts/live_suite01 artifacts/
scp -r USER@SOC_MGMT:~/aegis-ai-soc-v2/artifacts/app_evidence01 artifacts/
```

Conserver les PCAP bruts dans le laboratoire et hors Git ; garder les résultats agrégés et les captures d'écran utiles. Les volumes montés et les journaux sont propres à chaque exécution.
