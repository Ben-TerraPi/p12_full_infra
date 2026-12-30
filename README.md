## Context

Ce projet a été réalisé dans le cadre du parcours de formation Data Engineer d'OpenClassrooms.

Titre du projet :

**Gérez un projet d'infrastructure**

# POC Avantages Sportifs : Sport Data Solution

Pipeline de données de bout en bout pour évaluer deux avantages proposés aux salariés qui pratiquent un sport : une prime sportive (5 % du salaire annuel brut pour les salariés qui viennent au bureau en mode actif) et 5 journées bien-être (au moins 15 activités sur 12 mois). Chaque nouvelle activité est annoncée automatiquement sur Slack.

## 1. Ce que fait le projet

1. **Charge** les données RH et sportives (fichiers Excel) dans PostgreSQL, normalise les adresses et signale les anomalies.
2. **Valide** chaque déclaration de mode de déplacement en calculant la distance domicile-travail avec l'API Google Maps (15 km maximum à pied, 25 km à vélo ou trottinette).
3. **Simule** des activités sportives de type Strava sur 12 mois, avec un mode « live » pour la démonstration.
4. **Transforme** les données avec dbt : éligibilité des salariés, coût des avantages, pratique sportive, avec 22 tests de qualité.
5. **Annonce** chaque nouvelle activité sur Slack, sans doublon.
6. **Orchestre** l'ensemble avec Kestra et **surveille** les exécutions avec Grafana, avec une alerte Slack en cas d'échec.
7. **Restitue** les indicateurs dans Superset.

## 2. Workflow

![workflow](images/workflow.png)

Le modèle de données, avec son diagramme entité-relation, est décrit dans [`docs/`](docs/) (fichier d'architecture), et le comportement des rejeux dans le document sur l'orchestration.

## 3. Démarrage

Prérequis : 

- Docker Desktop (ou Docker Engine) avec Docker Compose v2.
- Les deux fichiers sources `rh_salaries.xlsx` et `sport_declare.xlsx`, à placer dans `data/raw/` (dossier ignoré par Git : données RH sensibles).
- Un projet Google Cloud avec la **Routes API** activée et une clé API restreinte à cette API.
- Un espace Slack avec un **webhook entrant** (*Incoming Webhooks*) vers un canal dédié.
- Python 3.11 ou plus, uniquement pour lancer les scripts à la main en dehors de Kestra.

```bash
git clone <url-du-depot> && cd <dossier>
cp .env.example .env     # puis remplacer toutes les valeurs "change_me"
docker compose up -d --build
```

Le script d'initialisation de PostgreSQL ne s'exécute qu'à la création du volume : pour repartir de zéro, `docker compose down -v`.

Variables du fichier `.env` :

| Variable | Rôle |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Super-utilisateur et nom de la base (réservés à l'initialisation) |
| `PIPELINE_RW_PASSWORD` | Rôle d'écriture : ingestion, générateur, dbt, notifieur |
| `REPORTING_RO_PASSWORD` | Rôle de lecture seule sur `marts` : Superset et Grafana |
| `KESTRA_DB_PASSWORD` | Base de métadonnées de Kestra |
| `GRAFANA_ADMIN_PASSWORD`, `SUPERSET_ADMIN_PASSWORD`, `SUPERSET_SECRET_KEY` | Accès aux interfaces et clé secrète de Superset |
| `GOOGLE_MAPS_API_KEY` | Clé de la Routes API |
| `SLACK_WEBHOOK_URL` | Adresse du webhook Slack (secret) |

## 4. Services (accès local uniquement)

| Service | URL | Rôle |
|---|---|---|
| PostgreSQL | `localhost:5432` | Données : schémas `raw`, `clean`, `marts` |
| Kestra | http://localhost:8080 | Orchestration (compte administrateur à créer au premier accès) |
| Superset | http://localhost:8088 | Restitution (utilisateur `admin`, mot de passe `SUPERSET_ADMIN_PASSWORD`) |
| Grafana | http://localhost:3000 | Suivi du pipeline (utilisateur `admin`, mot de passe `GRAFANA_ADMIN_PASSWORD`) |

## 5. Mise en route de l'orchestration

1. Dans Kestra, pour chaque fichier de `kestra/flows/` : *Flows → Create*, coller le contenu, puis **Publish** (un flow créé dans l'interface est un brouillon tant qu'il n'est pas publié).
2. Lancer le flow **`pipeline_complet`** : chargement des sources, calcul des trajets, génération de l'historique, `dbt build`.
3. Activer si besoin le déclencheur de **`notifier_slack`** (toutes les minutes) : retirer la ligne `disabled: true` du flow, puis publier.

### Restitution et suivi

- **Superset** : *Settings → Database Connections → PostgreSQL*, adresse `postgresql+psycopg2://reporting_ro:<REPORTING_RO_PASSWORD>@postgres:5432/sport_poc` (l'hôte est `postgres`, pas `localhost`). Importer le tableau de bord exporté de `superset/` s'il est présent, ou créer les jeux de données `kpi_cout`, `eligibilite_salarie`, `kpi_activites_mensuelles` et `activites_live`.
- **Grafana** : *Dashboards → New → Import*, charger `monitoring/dashboard_suivi.json` (la source PostgreSQL est déjà configurée).

## 6. Règles métier et paramètres

| Avantage | Règle |
|---|---|
| Prime sportive | Mode de déplacement déclaré actif (`Marche/running` ou `Vélo/Trottinette/Autres`) **et** distance domicile-travail validée par Google Maps ; montant = salaire annuel brut × taux |
| Journées bien-être | Au moins 15 activités sur les 12 derniers mois glissants ; 5 jours valorisés au salaire annuel brut ÷ 218 |

Les paramètres sont dans la table `clean.config_parametres` : aucune valeur n'est écrite dans le code.

| Clé | Valeur initiale |
|---|---|
| `taux_prime` | 0,05 |
| `seuil_marche_running_km` | 15 |
| `seuil_velo_trottinette_km` | 25 |
| `min_activites_bien_etre` | 15 |
| `jours_bien_etre` | 5 |
| `jours_travailles_par_an` | 228 (moyenne) |
| `adresse_entreprise` | 1362 Av. des Platanes, 34970 Lattes |

## 7. Utilisation et démonstrations

| Flow Kestra | Rôle |
|---|---|
| `pipeline_complet` | Rejoue toute la chaîne ; conserve le taux modifié et les activités `live` |
| `changer_taux` | Saisie d'un pourcentage ; le coût de la prime est recalculé et visible aussitôt dans Superset |
| `nouvelle_activite` | Ajoute une activité `live` (champs facultatifs) et l'annonce sur Slack |
| `notifier_slack` | Annonce les activités non annoncées, toutes les minutes |

Valeurs de référence (taux de 5 %, historique régénéré) : prime de **172 482,50 €** (68 bénéficiaires), journées bien-être de **86 309,66 €** (77 bénéficiaires, 385 jours), coût total de **258 792,16 €**, soit 3,19 % de la masse salariale. Comme les 12 mois sont glissants, ces totaux évoluent avec la date : relancer `pipeline_complet` avant une démonstration régénère l'historique.

## 8. Qualité et suivi

- **Contraintes en base** : clés primaires, unicité, distances positives, fin après début, statuts autorisés.
- **Tests dbt** (à chaque `dbt build`) : unicité et non-nullité des clés, existence des salariés et des types d'activité, valeurs autorisées, règles métier (prime cohérente, statut de trajet cohérent avec le seuil, coût des KPI égal à la somme des détails).
- **Table `clean.rejets`** : anomalies détectées au chargement et à la validation des trajets (adresses incomplètes, trajets incohérents), sans donnée personnelle.
- **Suivi** : chaque exécution de flow est enregistrée dans `marts.suivi_pipeline` avec son statut, sa durée et la volumétrie ; une alerte Slack est envoyée au passage en échec, et un message au rétablissement.

## 9. Sécurité et données personnelles

- Nom, prénom, date de naissance et adresse restent dans `raw` ; `clean` et `marts` ne contiennent que l'identifiant du salarié (données pseudonymisées).
- Trois rôles PostgreSQL : écriture (`pipeline_rw`), lecture seule sur `marts` (`reporting_ro`), métadonnées de Kestra (`kestra`).
- Secrets dans `.env`, ignoré par Git ; le webhook Slack et la clé Google sont à traiter comme des secrets.
- Le nom du salarié apparaît dans les messages Slack, comme dans les exemples de la note ; il n'est ni stocké ni écrit dans les journaux.

## 10. Structure du dépôt

```
├── data/raw/          # fichiers Excel sources (ignorés par Git)
├── dbt/               # modèles de résultats et tests
├── docker/            # initialisation PostgreSQL, images Kestra et Superset, source de données Grafana
├── docs/              # architecture, orchestration, rapports de phase
├── generator/         # simulation d'activités (historique et live)
├── images/
├── ingestion/         # chargement, normalisation des adresses, distances Google Maps
├── kestra/flows/      # flows d'orchestration et de démonstration
├── monitoring/        # script de suivi et tableau de bord Grafana
├── notifier/          # envoi des messages Slack
├── superset/          # export du tableau de bord Superset
├── .env.example
├── .gitgnore
├── docker-compose.yml
├── README.md
└── reqirements.txt

```

