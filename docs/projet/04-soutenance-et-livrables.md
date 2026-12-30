# 04 - Soutenance et livrables

## Livrables attendus

1. **Support de présentation** : architecture, pipeline de données, monitoring, qualité, avec **justification des choix**.
2. **Démonstration live** de la solution.
3. **Rapport de restitution** (Superset) avec les principaux indicateurs, et possibilité de **relancer l'historique des indicateurs** si une source ou le taux change.
4. **Dépôt GitHub** avec README détaillé.

## Format de la soutenance

- **15 minutes** : présentation du support (choix techniques) + démo live.
- **10 minutes** : discussion avec l'évaluateur.

### Découpage suggéré des 15 minutes

| Durée | Contenu |
|---|---|
| 1-2 min | Contexte, objectifs du POC, besoin métier |
| 4-5 min | Architecture, flux, choix d'outils justifiés, qualité et monitoring |
| 6-7 min | Démo live (2 scénarios ci-dessous) |
| 1 min | Résultats clés (coût estimé, éligibles) et trajectoire cloud |

## Démo live : deux scénarios imposés

### Démo 1 : changer le pourcentage de la prime

1. Montrer le dashboard avec le coût de la prime au taux actuel (5 %).
2. Lancer le flow Kestra avec un nouveau taux (ex. 7 %).
3. Le flow met à jour `clean.config_parametres`, relance dbt, rafraîchit les tables `marts`.
4. Rafraîchir Superset : le coût total change (afficher avant et après).

Prérequis : taux en table de configuration, recalcul rapide (quelques secondes), cache Superset court.

### Démo 2 : insérer une nouvelle course

1. Lancer une commande simple, par exemple `python -m generator.add_activity --employe 43015 --type "Course à pied" --km 12`.
2. L'insertion déclenche le message **dans Slack** (quasi immédiat).
3. Le **reporting** montre la nouvelle activité (compteur d'activités, éligibilité bien-être si un seuil est franchi).

Prérequis : listener `LISTEN/NOTIFY` actif, idempotence Slack, modèle dbt incrémental ou vues pour un rafraîchissement rapide.

### Plan B

Prévoir une vidéo ou des captures de la démo au cas où réseau, Slack ou API posent problème. Tester la démo de bout en bout depuis un état propre (`docker compose down -v && docker compose up`).

## Questions de l'évaluateur : préparation

| Question | Angle de réponse | Élément du projet à montrer |
|---|---|---|
| **Pertinence des outils** | Tableau « choix / alternative écartée / raison » (voir `03-architecture-et-stack.md`) | Slide de justification |
| **Choix de la solution face aux défis techniques** | Quota et coût Google Maps (cache), doublons Slack (idempotence), recalcul d'historique (table de config + `--full-refresh`), données RH sensibles (pseudonymisation, rôles) | Démos 1 et 2, schéma de sécurité |
| **Scalabilité** | Réponse honnête : quelques milliers de lignes aujourd'hui. Chiffrer : par exemple 10 000 salariés × 100 activités par an ≈ 1 M de lignes. Trajectoire : dbt incrémental, index et partitionnement, puis BigQuery, Pub/Sub ou Debezium + Redpanda, workers Kestra | Slide « version cible » |
| **Qualité des flux** | Contrôles à l'entrée et après transformation, règles métier (15 / 25 km), quarantaine des rejets, alertes Slack, historique des tests | Dashboard qualité (Superset) et suivi Grafana |

Point fort à mettre en avant : la **validation des déclarations de déplacement** (distance Google Maps contre mode déclaré), à la fois règle métier, test de qualité et valeur ajoutée pour l'entreprise.

## KPI du rapport (proposition)

- Coût de la prime (total, par BU), nombre de bénéficiaires, part de la masse salariale.
- Coût des journées bien-être et nombre de jours supplémentaires accordés.
- Coût total des avantages et scénarios selon le taux.
- Pratique sportive : activités par mois, par sport, par BU ; nombre de salariés au-dessus du seuil de 15 activités.
- Qualité : déclarations de déplacement incohérentes, adresses approximatives, lignes rejetées.
- Santé du pipeline : volumétrie par exécution, dernier succès, durée.

## Idées complémentaires (autorisées par Juliette)

- Simulation de scénarios de coût (taux, seuils) directement dans le dashboard.
- Détection et liste des déclarations de déplacement suspectes pour les RH.
- Classement ou statistiques d'émulation par BU (à manier avec prudence côté données personnelles).
