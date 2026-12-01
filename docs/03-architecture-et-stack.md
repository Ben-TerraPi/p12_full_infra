# 03 - Architecture et stack

## Décisions prises

| Sujet | Décision |
|---|---|
| Approche | **Hybride** : pipeline 100 % local en Docker Compose ; GCP uniquement pour l'API Google Maps. Le cloud complet est présenté comme **trajectoire cible**, pas exécuté en démo (coût et risque de démo non maîtrisés) |
| Stack | Version **légère** : Python, PostgreSQL, dbt-clean, Kestra, Grafana, Superset (4 conteneurs) |
| Restitution | **Superset** à la place de PowerBI. Justification : open source, conteneurisé, sans dépendance à Windows. La note dit « outil type PowerBI » ; l'email de Juliette cite PowerBI, donc à valider avec le cadre pédagogique |
| Monitoring | **Kestra** (état des exécutions) + **Grafana** sur une table de suivi `marts.suivi_pipeline` (volumétrie, statut, durée). Pas de Prometheus : la note demande de surveiller la volumétrie et l'état d'exécution, ce que cette combinaison couvre |
| Obligatoires | Slack (messages) et Google Maps (distances) |
| Option à garder en tête | Si l'entrepôt passe sur BigQuery, **Looker Studio** devient une option de restitution |

## Stack retenue

| Étape | Outil | Alternative écartée | Raison du choix |
|---|---|---|---|
| Base de données | PostgreSQL (Docker) | SQLite, DuckDB, BigQuery | Insertions « live », rôles et droits, aucun coût |
| Génération des données | Python + Faker + NumPy (graine fixe) | Fichiers statiques | Cohérence avec le RH, réutilisable en mode « live » |
| Distances | Google Maps (Geocoding + Distance Matrix ou Routes API) avec cache | OpenRouteService, OSRM | Imposé par la note ; quota gratuit **à vérifier dans la console GCP**, cache obligatoire |
| Transformation | dbt-clean (adaptateur Postgres) | PySpark + Delta Lake | SQL lisible, tests intégrés, recalcul d'historique par `--full-refresh` |
| Qualité | Soda Core **ou** Great Expectations (à trancher) + tests dbt | Tests maison | Cités dans la note de cadrage |
| Orchestration | Kestra | Airflow, Dagster | Déjà connu, bon support des paramètres de démo et du backfill |
| Notification | Listener Python sur `LISTEN/NOTIFY` de Postgres + webhook Slack | Polling périodique | Envoi quasi instantané, idempotence par `slack_envoye` |
| Monitoring | Kestra + Grafana sur table de suivi | Prometheus + exporter | Moins de services, même besoin couvert |
| Restitution | Apache Superset | PowerBI, Metabase, Looker Studio | Voir décisions ci-dessus |
| Conteneurs | Docker Compose | Installation locale | Démo reproductible en une commande |

### Extension optionnelle (si le temps le permet)

Architecture de l'exemple de la note : **Debezium + Redpanda** (CDC Postgres vers topic Kafka) consommé par le notifieur Slack, et Spark + Delta Lake à la place de dbt. À traiter comme bonus et à présenter dans la partie scalabilité.

## Schéma d'architecture

Code couleur par type d'action : bleu = ingestion, vert = transformation, orange = contrôle qualité, violet = notification, turquoise = restitution, jaune = orchestration et suivi, gris = stockage.

```mermaid
flowchart LR
  xlsx["Fichiers RH + Sport<br/>(xlsx)"]:::ingest
  gen["Générateur d'activités<br/>Strava-like"]:::ingest
  maps["Google Maps API<br/>+ cache"]:::ingest
  pg[("PostgreSQL<br/>raw / clean / marts")]:::store
  dbt["dbt-clean<br/>modèles + tests"]:::transform
  dq["Soda / Great Expectations"]:::control
  listener["Listener<br/>LISTEN/NOTIFY"]:::notify
  slack["Slack"]:::notify
  sup["Superset"]:::report
  kestra["Kestra<br/>orchestration"]:::orch
  graf["Grafana<br/>suivi du pipeline"]:::orch

  xlsx --> pg
  xlsx --> maps --> pg
  gen --> pg
  pg --> dbt --> pg
  pg --> dq --> pg
  pg --> listener --> slack
  pg --> sup
  pg --> graf
  kestra -.-> gen
  kestra -.-> maps
  kestra -.-> dbt
  kestra -.-> dq

  classDef ingest fill:#dbeafe,stroke:#2563eb,color:#111
  classDef transform fill:#dcfce7,stroke:#16a34a,color:#111
  classDef control fill:#ffedd5,stroke:#ea580c,color:#111
  classDef notify fill:#ede9fe,stroke:#7c3aed,color:#111
  classDef report fill:#ccfbf1,stroke:#0d9488,color:#111
  classDef orch fill:#fef9c3,stroke:#ca8a04,color:#111
  classDef store fill:#e5e7eb,stroke:#6b7280,color:#111
```

Pour la soutenance, refaire ce schéma dans draw.io (style synthétique, même code couleur).

## Flux principaux

1. **Chargement initial** : xlsx → `raw` → normalisation (adresses, sports) → `clean.dim_salarie`.
2. **Validation des trajets** : pour chaque salarié avec mode sportif, géocodage et distance via Google Maps (cache) → `clean.fact_trajet_valide`.
3. **Simulation** : le générateur insère l'historique de 12 mois dans `clean.fact_activite`.
4. **Transformation** : dbt calcule les éligibilités et les coûts dans `marts` à partir de `clean.config_parametres`.
5. **Qualité** : tests après chaque étape, rejets dans `clean.rejets`, résultats historisés.
6. **Notification** : toute insertion dans `fact_activite` déclenche un `NOTIFY` ; le listener publie sur Slack puis marque `slack_envoye`.
7. **Restitution et suivi** : Superset et Grafana lisent uniquement `marts`.

## Recalcul de l'historique

Un changement de paramètre (ex. taux de prime) passe par un flow Kestra avec un input, qui met à jour `clean.config_parametres` (avec `date_effet`) puis lance `dbt run --full-refresh` sur les modèles `marts`. Superset ne recalcule rien : il relit les tables mises à jour.

## Sécurité

Trois rôles PostgreSQL seulement :

| Rôle | Droits |
|---|---|
| `pipeline_rw` | Écriture sur `raw`, `clean`, `marts` (ingestion, générateur, dbt, notifieur) |
| `reporting_ro` | **Lecture seule sur `marts`** (Superset et Grafana) ; aucun accès à `raw` ni `clean` |
| `kestra` | Sa propre base de métadonnées |

- Données personnelles (nom, prénom, naissance, adresse) confinées à `raw` et à l'étape de géocodage ; absentes de `clean`, `marts` et des logs.
- Secrets dans `.env` (non versionné) ; `.gitignore` sur `data/raw/`.
- Les métadonnées de Superset sont dans un volume SQLite : suffisant pour un POC, à remplacer par PostgreSQL en production (point à mentionner à l'oral).

## Trajectoire cible (à présenter, non exécutée)

| Brique locale | Équivalent cloud |
|---|---|
| PostgreSQL | BigQuery (entrepôt), Cloud SQL pour l'opérationnel |
| dbt-clean Postgres | dbt-clean + adaptateur BigQuery |
| Kestra en conteneur | Kestra sur VM ou Cloud Run Jobs + Cloud Scheduler |
| LISTEN/NOTIFY | Pub/Sub ou Debezium + Redpanda |
| Superset | Superset sur VM / Cloud Run ou Looker Studio |
| `.env` | Secret Manager |

Points de vigilance : Cloud SQL facture tant que l'instance tourne ; alertes de budget sur le compte de facturation GCP ; vérifier les quotas gratuits actuels.

## Structure du dépôt

Les dossiers de code sont créés au fur et à mesure des phases.

```
.
├── .github/copilot-instructions.md
├── docs/
├── docker/                 # init PostgreSQL, Superset, Grafana
├── docker-compose.yml
├── .env.example
├── data/raw/               # xlsx réels (ignoré par Git)
├── ingestion/              # phases 1-2 : chargement xlsx, Google Maps + cache
├── generator/              # phase 3 : simulation Strava-like et mode live
├── dbt/                    # phase 4 : modèles et tests
├── notifier/               # phase 5 : PostgreSQL -> Slack
├── kestra/                 # phase 6 : flows
└── README.md
```
