# Contrat de variables du candidat NIDS

Le Random Forest a sept variables a ete fige sur validation puis evalue sur le test temporel public. Le score sur Suricata reste provisoire tant que les conventions de mesure n'ont pas ete verifiees sur le banc d'essai. Le capteur est passif : aucun blocage, aucune execution offensive automatique.

| Variable NF-UNSW-NB15-v3 | Source EVE candidate | Condition |
| --- | --- | --- |
| PROTOCOL | proto TCP -> 6, UDP -> 17 | Seulement TCP et UDP au premier prototype. |
| L4_DST_PORT | dest_port | Port destination du flux, sens initial a verifier. |
| IN_BYTES | flow.bytes_toserver | Direction et couche de comptage a verifier ; hypothese, pas equivalence demontree. |
| OUT_BYTES | flow.bytes_toclient | Idem. |
| IN_PKTS | flow.pkts_toserver | Direction et segmentation du flux a verifier. |
| OUT_PKTS | flow.pkts_toclient | Idem. |
| FLOW_DURATION_MILLISECONDS | (flow.end - flow.start) * 1000 | Timestamps timezone-aware, unite milliseconde, pas d'utilisation du champ age entier. |

Source dataset : dictionnaire NetFlow_v3_Features.csv fourni dans l'archive officielle. Source Suricata : https://docs.suricata.io/en/suricata-6.0.20/output/eve/eve-json-output.html et https://docs.suricata.io/en/suricata-8.0.2/output/eve/eve-json-format.html.

## Validation

1. Verifier le SHA-256 du modele deploye et reproduire des scores de validation sur quelques vecteurs publics figes. Ce test controle la parite logicielle, pas le capteur.
2. Capturer uniquement un trafic TCP/UDP autorise sur le reseau de laboratoire et conserver le PCAP. Rejouer ce PCAP dans Suricata et extraire les evenements flow/alert EVE.
3. Comparer par flux les adresses/ports, timestamps, nombres de paquets et longueurs de paquets du PCAP avec les compteurs EVE. Examiner la direction et le niveau des octets (IP ou trame). Ne pas affirmer que le compteur est identique au NetFlow historique en l'absence de preuve.
4. Journaliser les flux hors perimetre, invalides ou incomplets ; aucun remplacement automatique par zero. Les flux EVE scores sont des observations apres la fin du flux, pas une prevention temps reel.
5. Etablir une verite terrain independante pour l'evaluation ulterieure. Une alerte Suricata et un score du modele ne sont pas des etiquettes de verite terrain. Ne pas retoucher les seuils a partir du test public.

## Mesures du PCAP de laboratoire (29/12/2026)
Compte rendu fourni par Yassine : 106 paquets Ethernet / IPv4 / TCP, 10 conversations HTTP connues normales. Le rejeu diagnostique (-k none, hors ligne uniquement) donne 10/10 correspondances PCAP/EVE des 5-tuples, compteurs directionnels de paquets et durees (a 1 microseconde). Les octets EVE correspondent exactement aux longueurs Ethernet dans les 10 cas, et non aux longueurs IP (0/10). Exemple 6/6 paquets : Ethernet 501/625, IP 417/541, EVE 501/625. Les conventions exactes de mesure du dataset historique restent non demontrees. L'adaptateur conserve la representation EVE existante sans modification silencieuse. ARP et ICMP ne sont pas couverts par le candidat TCP/UDP.
