# Résultats historiques archivés

Instantané des fichiers CSV/JSON mesurés pendant le projet. Le contenu n'est pas recalculé pour la publication. Les champs et noms d'origine ont été conservés, y compris les seuils et empreintes de modèles. Les résultats agrégés des scénarios sont inclus pour le visualiseur. Les prédictions individuelles, fenêtres horodatées et détails IP ne sont pas distribués. Aucune source brute, aucun poids de modèle et aucun PCAP ne sont publiés.

- [Préparation : manifeste](prepared/manifest.json)
- [Benchmark initial](benchmark_validation/binary_metrics.csv), [avancé](advanced_validation/binary_metrics.csv), [deep](deep_validation/binary_metrics.csv)
- [Ensemble recherche](ensemble_full/binary_metrics.csv), [ensemble NIDS](ensemble_nids/binary_metrics.csv)
- [Test final](final_test/binary_metrics.csv), [comparaison duale](nids_dual_deployment/comparison_metrics.csv), [diversité](diversity_v3/rf_relative.csv)
- [Contexte historique](context_deployment/context_metrics.csv)
- [Sessions finales](final_lab_validation01/final_sessions.csv), [suite laboratoire](live_suite01/suite_summary.csv), [preuves protocolaires](app_evidence01/app_evidence.json)
- [Couverture RL](red_audit/planner_comparison.csv), [rejeu](red_audit/replay_comparison.csv)
- [Robustesse](robustness_v3/metrics.csv), [Keras](tensorflow_v3/summary.json), [triage RL](triage_v3/metrics.csv)

Les métadonnées de bundle ne sont pas des modèles utilisables seuls. Les scripts d'entraînement recréent les poids, signatures d'intégrité et bundles. Pour afficher ces preuves dans le visualiseur, utiliser `python scripts/restore_evidence.py` dans un clone de consultation distinct. Ne pas restaurer dans un clone réservé à un nouvel entraînement.
