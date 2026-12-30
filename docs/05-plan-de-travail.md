# 05 - Plan de travail

Ce fichier est un **suivi vivant** : cocher les cases au fil de l'avancement et mettre à jour les questions ouvertes.

## Ordre de travail proposé

### Phase 0 : socle
- [x] Stack Docker (PostgreSQL, Kestra, Superset, Grafana), 3 schémas (`raw`, `clean`, `marts`) et 3 rôles
- [x] `docker compose up` validé en local
- [x] Créer le dépôt GitHub et pousser

### Phase 1 : données de référence et ingestion
- [x] Charger les deux xlsx dans `raw` (`python -m ingestion.load_data`, rejouable)
- [x] Normalisation des adresses (`ingestion/clean_data.py`) et table `raw.adresses_salaries`
- [x] Tables `clean.ref_sport` et `clean.ref_mode_deplacement`
- [x] `clean.config_parametres` avec valeurs initiales et `date_effet`
- [x] `clean.dim_salarie` sans données personnelles
- [x] Contrôles de qualité des sources dans `clean.rejets` (19 avertissements d'adresses sur les données fournies)
- [x] Lancement validé en local avec tes fichiers xlsx

### Phase 2 : validation des trajets (Google Maps)
- [x] Clé API GCP, restriction de la clé, alerte de budget
- [x] Géocodage + distance par mode, avec `clean.geocode_cache`
- [x] `clean.fact_trajet_valide` et règle 15 / 25 km
- [x] Gestion des adresses approximatives et des échecs d'API (retry, statut `non_verifiable`)

### Phase 3 : génération des activités
- [x] Générateur 12 mois glissants, graine fixe, plusieurs milliers de lignes
- [x] Mode « live » (ajout d'une activité)
- [x] Chargement dans `clean.fact_activite`

### Phase 4 : transformation et qualité
- [x] Modèles dbt : éligibilité prime, éligibilité bien-être, KPI de coût
- [x] Tests dbt + Soda ou Great Expectations ; `clean.rejets` et `clean.resultats_tests`
- [x] Recalcul d'historique (`--full-refresh`) piloté par la config

### Phase 5 : Slack
- [x] Webhook ou app Slack (workspace gratuit), channel dédié
- [x] Générateur de messages par type d'activité, emojis, commentaire
- [x] Script `notifier/send_slack.py`, champ `slack_envoye`, verrouillage SKIP LOCKED et idempotence

### Phase 6 : orchestration et monitoring
- [x] Flows Kestra : chargement initial, validation des trajets, génération, dbt, qualité, changement de paramètre (input)
- [x] Table `marts.suivi_pipeline` alimentée par les flows ; dashboard Grafana (volumétrie, statut, durée) ; alerte Slack en cas d'échec

### Phase 7 : restitution
- [x] Connexion Superset (rôle lecture seule), datasets sur `marts`
- [x] Dashboards : coûts, jours supplémentaires, pratique sportive, qualité
- [x] Cache court pour la démo

### Phase 8 : livrables
- [ ] README détaillé (installation, lancement, schémas, choix)
- [ ] Support de soutenance, schéma draw.io, slide « trajectoire cloud »
- [ ] Répétition des deux démos, plan B (vidéo)

## Questions ouvertes et hypothèses à valider

| # | Sujet | Hypothèse actuelle | À confirmer |
|---|---|---|---|
| 1 | Éligibilité prime | Mode sportif déclaré **et** trajet validé par la distance ; un trajet incohérent est exclu et remonté | Avec l'énoncé et le cadre pédagogique |
| 2 | Éligibilité bien-être | 15 activités minimum sur les **12 derniers mois glissants** | Année civile ou fenêtre glissante ? |
| 3 | Coût des journées bien-être | `salaire_brut / 218` par jour, 5 jours par bénéficiaire | Base de jours travaillés, ou autre méthode de valorisation |
| 4 | Journées bien-être et prime cumulables | Oui, indépendantes | Précision éventuelle de l'énoncé |
| 5 | Outil de qualité | Soda Core ou Great Expectations, à trancher selon la facilité d'intégration avec Postgres et Kestra | Choix à faire en phase 4 |
| 6 | Restitution | Superset au lieu de PowerBI | Accord de l'évaluateur |
| 7 | Quotas Google Maps | Quota gratuit suffisant avec cache pour 161 salariés | À vérifier dans la console GCP |
| 8 | Modes de déplacement Maps | `Marche/running` → `walking`, `Vélo/Trottinette/Autres` → `bicycling` | Cohérence avec les seuils |
| 9 | Salariés sans sport déclaré (66) | Aucune activité générée, donc non éligibles aux journées bien-être | Faut-il en simuler quelques-uns ? |
| 10 | CDD et ancienneté | Tous éligibles, pas de prorata | Règle de la note silencieuse |
