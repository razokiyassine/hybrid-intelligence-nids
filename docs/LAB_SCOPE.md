# Périmètre du laboratoire futur (phase 6)

Cette fiche décrit les scénarios envisagés, pas des essais déjà exécutés.
Le professeur doit valider le périmètre et chaque nouveau scénario offensif.

## Isolation

- Réseau Docker interne, aucune route vers des systèmes tiers.
- Cibles dédiées au projet, comptes fictifs et données factices.
- Pas d'accès aux interfaces ou fichiers sensibles de l'hôte.
- Tests courts et bornés, logs horodatés, aucune persistance, propagation,
  exfiltration ni action destructive.
- Réponse SOAR simulée et validation de l'analyste.

## Scénarios envisagés (à valider)

| Identifiant | Description | Observations à mesurer |
|---|---|---|
| S00 | Activité normale sur services locaux | Débit, statut, temps de réponse |
| S01 | Reconnaissance d'un service local explicitement autorisé | Connexions, ports distincts, fréquence |
| S02 | Authentifications échouées sur des comptes de test | Journal d'authentification, fréquence |
| S03 | Rejeu de traces réseau documentées | Distribution de flux, catégories |
| S04 | Tests web sur une application de laboratoire dédiée | Journaux HTTP et événements applicatifs |

## Protocole d'évaluation

Les identifiants du scénario et les étiquettes sont conservés séparément de la
collecte de variables. Ils ne peuvent jamais être des entrées du modèle.
Les données finales du laboratoire sont enregistrées après l'entraînement et
ne servent pas à choisir le modèle ou le seuil. Rejouer plusieurs variantes
préapprouvées, inclure des périodes normales et mesurer rappel, faux positifs,
latence, support et matrice de confusion.

Un modèle public orienté flux ne peut pas nécessairement distinguer des
échecs de connexion dans un trafic chiffré. Pour ces scénarios, un détecteur
applicatif séparé peut être nécessaire, évalué sur un contrat de variables
adapté. Toute incompatibilité de schéma doit être explicitement signalée ;
jamais remplacer automatiquement des variables manquantes par des zéros.
