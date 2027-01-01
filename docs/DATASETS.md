# Sources et contrat de données

| Source | Lien officiel | Rôle |
|---|---|---|
| NF-UNSW-NB15-v3 | https://rdm.uq.edu.au/files/abd2f5d8-e268-4ff0-84fb-f2f7b3ca3e8f | Principal |
| NF-ToN-IoT-v3 | https://rdm.uq.edu.au/files/343e2e8c-6e6e-4a0c-813d-a46acea1b7f4 | Externe, à intégrer |
| Catalogue des datasets | https://staff.itee.uq.edu.au/marius/NIDS_datasets/ | Distribution et références |

NF-UNSW-NB15-v3 contient environ 2,36 millions de flux. NF3 possède un format
commun de 53 variables, avec timestamps de début/fin et statistiques temporelles.
Les colonnes d'identification et étiquettes ne sont pas des entrées du modèle.
Le contrat de caractéristiques est explicite dans `aegis/schema.py`.

L'étiquette `Label` identifie normal/attaque et `Attack` indique la famille.
Les identifiants de flux et adresses servent exclusivement au découpage et à
l'audit. `FLOW_START_MILLISECONDS` et `FLOW_END_MILLISECONDS` servent à la
chronologie ; aucun timestamp absolu n'est fourni au modèle.

Les données d'un autre dataset ou du laboratoire ne seront évaluées avec un
modèle que si les caractéristiques, unités et sémantiques correspondent au
contrat réellement entraîné. Zeek et nProbe ne sont pas supposés interchangeables.

Citer l'article original et respecter les licences académiques de chaque source.
Ne pas redistribuer les données brutes dans le dépôt GitHub.
