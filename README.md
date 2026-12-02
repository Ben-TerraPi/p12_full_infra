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

## Workflow

![workflow](images/détail_projet.png)

On reçoit les données RH et sportives, on vérifie que les déclarations de déplacement sont crédibles, on simule des activités sportives, puis on calcule combien coûtent la prime et les journées bien-être. Chaque nouvelle activité est annoncée sur Slack et apparaît dans un tableau de bord.

Les quatre étapes du flux principal
- Collecter : on lit les deux fichiers Excel, on interroge Google Maps pour la distance domicile-travail, et un script Python simule les activités des 12 derniers mois.
- Stocker : tout va dans PostgreSQL, rangé en couches. raw contient les données brutes (et personnelles), clean les données nettoyées, marts les résultats prêts à lire.
- Transformer : dbt applique les règles métier en SQL pour savoir qui a droit à la prime et aux journées, et à quel coût.
- Restituer : Superset lit les résultats et les affiche.

Les trois fonctions en parallèle
- Notifier : dès qu'une activité est insérée, un petit programme envoie le message sur Slack.
- Contrôler : des tests vérifient les données (distances négatives, dates invalides, déclaration incohérente) et mettent les lignes douteuses de côté au lieu de les supprimer.
- Surveiller : Grafana montre si le pipeline tourne bien et combien de lignes il traite.

```mermaid
flowchart TD
    A["1. Ingestion sources<br/>(load_data.py)"] --> B["2. Validation trajets<br/>(calcul_routes.py)"]
    B --> C["3. Simulation activités<br/>(generate_activities.py)"]
    C --> D["4. Transformations & Tests<br/>(dbt build)"]
    D --> E["5. Notifications live<br/>(send_slack.py)"]
```

## Séquence de commande

1. Rechargement des tables sources et référentiels
python -m ingestion.load_data

2. Recalcul des trajets domicile-travail
python -m ingestion.calcul_routes

3. Régénération de l'historique d'activités
python -m generator.generate_activities

4. Recalcul des marts et passage des tests dbt
cd dbt
dotenv -f ../.env run -- dbt build
cd ..

