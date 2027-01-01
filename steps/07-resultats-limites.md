# 07 — Résultats, problèmes rencontrés et solutions

## Comparaison scientifique

| Question | Observation | Décision |
|---|---|---|
| Meilleur modèle historique complet ? | HGB 47 variables : F1 99,9903 % | Référence recherche, pas intégrée telle quelle à EVE |
| Modèle à sept variables ? | RF F1 99,8631 %, hybride 99,8373 % | Conserver RF comme référence et hybride comme comparateur |
| Complémentarité ? | 23/25 erreurs RF signalées par au moins un autre modèle en validation | Diversité réelle, mais poids du méta-modèle ne garantissent pas le gain |
| Classification des familles ? | RF enrichi, accuracy 96,57 %, F1 macro 54,83 % | Les classes rares restent difficiles |
| Réseau réel ? | RF et stacking seuls : 0 des 21 flux du scan | Analyse comportementale de session nécessaire |
| HGB contexte seul ? | Les deux sessions sont signalées | Corroboration pour séparer revue et alerte candidate |
| Q-learning couverture ? | 10/10, égal à la stratégie gloutonne | Démonstration de RL, pas supériorité sur l'heuristique |
| Q-learning triage ? | Moins d'incidents ignorés, plus d'analyses, utilité moyenne légèrement inférieure | Présenter le compromis et maintenir validation humaine |

FP = faux positifs, FN = faux négatifs. F1 = moyenne harmonique précision/rappel. Les unités de mesure des flux et fenêtres ne sont pas interchangeables.

![Comparaison finale](../captures/dual_test_comparison.png)

## Difficultés techniques réelles et décisions

| Problème | Diagnostic | Solution / limite |
|---|---|---|
| Dataset très déséquilibré | Environ 94,6 % de normal avant nettoyage | F1 attaque, rappel, FP/FN, F1 macro ; conserver la prévalence temporelle |
| Fuite potentielle de données | Doublons, groupes et intervalles traversant partitions | Purge avant entraînement, exclusion des identifiants et timestamps absolus ; risque de raccourcis historiques restant |
| 47 variables indisponibles dans EVE | Contrat différent du dataset | Réentraîner sept variables, ne pas remplir arbitrairement les 40 manquantes |
| Docker Desktop non disponible | Daemon / pipe Linux absent | Démarrer le moteur avant build, vérifier version |
| Digest de base tronqué | Build Debian invalid checksum digest length | Utiliser digest complet de l'image ; ne pas enlever la vérification sans raison |
| DNS indisponible pendant installation pip dans conteneur | Résolution échoue, hôte fonctionnel | Build temporaire avec réseau hôte sur labo ; inférence sans réseau |
| Paquet Suricata absent de Debian | APT sans candidat | Image Suricata, règles ET Open, test de configuration |
| HTTP 404 et zéro paquet capturé | Mauvais répertoire de service et route vers autre interface | Chemin absolu, adresse de réseau privé correctes, capture simultanée avec le client |
| Suricata signale HTTP normal | Événements checksum et bannière ; offload probable | Audit des signatures, rejeu diagnostique distinct, conserver les événements bruts sans les assimiler à des attaques |
| Écart octets NetFlow/EVE | PCAP correspond aux octets Ethernet, non IP | Audit compteur/durée, mapping provisoire, aucune généralisation abusive |
| Scan non signalé par RF/stacking | Flux unitaires ne contiennent pas le comportement temporel global | Agrégation TCP, HGB contextuel puis règle de corroboration ; deuxième capture de validation |
| HGB contextuel signale aussi HTTP normal | Score élevé sur les deux sessions | Revue si score isolé, alerte candidate si corroboration ; faible nombre de sessions |
| DNS sur port non standard | Pas de métadonnées DNS EVE dans ce test | Vérifier le code dans l'en-tête de réponse PCAP, pas une détection IA |
| Robustesse temporelle | Augmentation n'améliore pas globalement le modèle | Garder la référence gelée, contrôle de domaine en abstention |

![Synthèse : échec des modèles de flux](../captures/D12_Validation_Sessions_Reseau.png)

![Comparaison contextuelle](../captures/D12_Validation_Sessions_Reseau.png)

## Limites et travaux futurs

- Validation externe sur un autre dataset et un autre exporteur avec contrat compatible ; NF-ToN-IoT-v3 n'est pas revendiqué comme expérimentation terminée.
- Validation de l'équivalence des variables et collecte de sessions représentatives plus nombreuses, avec labels indépendants.
- Mesure du débit de bout en bout et des alertes en conditions réelles. Aucun chiffre historique ne démontre une performance temps réel.
- Fenêtres chevauchantes et politique de corroboration ajoutée après un cas de développement : répéter sur davantage de sessions indépendantes.
- Pas d'IPS, pas de réentraînement adaptatif en production, pas de preuve d'exploitation de service, pas d'attaque réelle de toutes les familles du corpus.
- Les comparaisons ajoutées après le premier test indépendant sont indiquées comme supplémentaires, non comme validation indépendante d'une nouvelle sélection.
- Les résultats du RL sont simulés, ne représentent pas les performances d'un SOC opérationnel.

## Livrables et traçabilité

Les CSV et JSON conservés dans [results](../results/README.md) permettent de vérifier les valeurs sans entraîner à nouveau. Les PDF originaux et leurs sources LaTeX restent locaux en attente de validation de leur diffusion. Les résultats agrégés et les étapes publiées documentent l’expérience.

Ce dépôt est une reproduction documentée d'un prototype académique : les faiblesses sont utiles à l'évaluation, et les éventuelles améliorations futures doivent faire l'objet de nouveaux tests, sans modifier les preuves historiques.
