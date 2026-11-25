# POC Avantages Sportifs : Sport Data Solution

Pipeline de données de bout en bout (ingestion, transformation, qualité, notification Slack, suivi, restitution) pour évaluer deux avantages salariés : une **prime sportive** (5 % du salaire annuel brut) et **5 journées bien-être**.

Projet académique

## Démarrage

Prérequis : Docker 

```bash
cp .env.example .env        # puis remplacer toutes les valeurs "change_me"
docker compose up -d --build
```

Le script d'initialisation de PostgreSQL ne s'exécute qu'à la création du volume : pour repartir de zéro, `docker compose down -v`.

## Services (accès local uniquement)

| Service | URL | Rôle |
|---|---|---|
| PostgreSQL | `localhost:5432` | Données : schémas `raw`, `clean`, `marts` |
| Kestra | http://localhost:8080 | Orchestration (compte administrateur à créer au premier accès) |
| Superset | http://localhost:8088 | Restitution (utilisateur `admin`, mot de passe `SUPERSET_ADMIN_PASSWORD`) |
| Grafana | http://localhost:3000 | Suivi du pipeline (utilisateur `admin`, mot de passe `GRAFANA_ADMIN_PASSWORD`) |

Connexion de Superset aux données (*Settings → Database Connections → PostgreSQL*) :

```
postgresql+psycopg2://reporting_ro:<REPORTING_RO_PASSWORD>@postgres:5432/sport_poc
```

La source PostgreSQL de Grafana est déjà configurée.

## Sécurité

- 3 rôles : `pipeline_rw` (écriture), `reporting_ro` (lecture seule sur `marts`), `kestra` (sa propre base).
- Données personnelles confinées au schéma `raw` ; jamais dans `clean`, `marts` ni les logs.
- Secrets dans `.env` (ignoré par Git) ; fichiers RH dans `data/raw/` (ignoré par Git).
