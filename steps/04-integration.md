# 04 — Déploiement passif Suricata et analyse contextuelle

## Réseau de laboratoire

Deux machines isolées, sans accès de tiers : Debian SOC (192.168.10.10/24, ens33), client Kali (192.168.10.20/24, eth1). Adapter les noms d'interfaces si nécessaire, mais les scripts de démonstration supposent ces adresses et ce sous-réseau privé. Les adresses d'administration sont propres à chaque installation ; aucune clé SSH n'est fournie.

## Export et entraînement du contexte (poste de travail)

Après l'étape 03 :

```powershell
docker compose run --rm deep train-context --prepared artifacts/prepared --out artifacts/context_deployment
```

Créer le dossier projet sur Debian avant transfert :

```bash
mkdir -p ~/aegis-ai-soc-v2/{scripts,artifacts,data,logs,config/suricata,data/suricata}
```

Depuis le poste de travail, remplacer USER@SOC_MGMT par le compte et l'adresse de gestion de **sa propre VM** :

```powershell
scp -r artifacts/nids_dual_deployment artifacts/context_deployment USER@SOC_MGMT:~/aegis-ai-soc-v2/
scp scripts/*.sh scripts/*.py USER@SOC_MGMT:~/aegis-ai-soc-v2/scripts/
```

Sur Debian (Docker et tcpdump installés) :

```bash
cd ~/aegis-ai-soc-v2/nids_dual_deployment
sudo docker build --network=host -t aegis-nids-dual:1 .
sudo docker run --rm --network none --cap-drop ALL aegis-nids-dual:1 --self-test
cd ~/aegis-ai-soc-v2
cp context_deployment/context_apply.py context_deployment/context_apply_v2.py
```

Le réseau de build est utilisé uniquement pour télécharger les dépendances. L'inférence a lieu dans un conteneur sans réseau. Le self-test compare les scores calculés à des vecteurs de référence et vérifie les empreintes ; 16 vecteurs historiques passés.

![Parité des modèles](../captures/C014_Hybrid_Deployment_Parity.png)

## Suricata

Le paquet APT était indisponible dans le laboratoire original. Nous avons choisi l'image communautaire jasonish/suricata 8.0 (version observée 8.0.9). Vérifier la provenance et le digest disponible ; les règles ET Open évoluent, donc le nombre d'alertes peut varier.

```bash
cd ~/aegis-ai-soc-v2
sudo docker pull jasonish/suricata:8.0
sudo docker run --rm -v "$PWD/config/suricata:/etc/suricata" jasonish/suricata:8.0 -V
sudo docker run --rm --network host \
  -v "$PWD/config/suricata:/etc/suricata" \
  -v "$PWD/data/suricata:/var/lib/suricata" \
  --entrypoint suricata-update jasonish/suricata:8.0 --no-reload
sudo docker run --rm --network none \
  -v "$PWD/config/suricata:/etc/suricata" \
  -v "$PWD/data/suricata:/var/lib/suricata" \
  -v "$PWD/logs:/var/log/suricata" \
  jasonish/suricata:8.0 -T -c /etc/suricata/suricata.yaml
```

## Contrat des variables

Les 47 variables de recherche ne sont pas toutes disponibles dans les événements de flux EVE. Les deux modèles réseau emploient le protocole, le port destination, les octets et paquets dans les deux directions, et la durée en millisecondes. Les IP servent à délimiter et regrouper les flux, pas d'entrée brute.

Le HGB contextuel est **un modèle distinct** qui agrège les connexions TCP par paire source/destination en fenêtres de 10 secondes décalées de 5 secondes. Sept statistiques agrégées : nombre de flux, diversité des ports source/destination, ratio ports destination / flux, moyennes de paquets entrant/sortant et fraction courte. Il apprend reconnaissance vs normal. Le score seul peut être insuffisant ; la règle de corroboration reste visible séparément.

![IA contextuelle](../captures/D07_IA_Contextuelle.png)

L'audit original sur un PCAP commun a validé 10/10 correspondances de compteurs et durées à 1 µs, avec octets Ethernet mais pas IP. Cela ne démontre pas l'identité avec l'exporteur historique. [Contrat complet](../docs/NIDS_FEATURE_CONTRACT.md).

![Schéma de contexte](../captures/D07_IA_Contextuelle.png)
