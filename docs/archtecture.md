# Modèle de Données (Architecture Medallion)

Ce document présente le modèle entité-relation (ERD) du projet, structuré en trois couches : **RAW** (ingestion), **CLEAN** (normalisation et faits) et **MARTS** (vues métier dbt).

## Diagramme Entité-Relation

```mermaid
---
title: Architecture Data - Primes & Bien-être Salariés
---
erDiagram
    direction TB

    %% ==========================================
    %% COUCHE RAW (Ingestion brute)
    %% ==========================================
    raw_rh_salaries {
        int id_salarie PK
        text nom
        text prenom
        date date_naissance
        text bu
        date date_embauche
        int salaire_brut
        text type_contrat
        int jours_cp
        text adresse_domicile
        text moyen_deplacement
        timestamptz charge_le
    }

    raw_sport_declare {
        int id_salarie PK, FK
        text sport_declare
        timestamptz charge_le
    }

    raw_adresses_salaries {
        int id_salarie PK, FK
        text adresse_normalisee
        boolean adresse_approximative
        text_array anomalies
    }

    raw_route_cache {
        text adresse_normalisee PK
        text destination PK
        text mode PK
        int distance_m
        int duree_s
        text statut_api
        timestamptz appele_le
    }

    %% ==========================================
    %% COUCHE CLEAN (Modèle dimensionnel)
    %% ==========================================
    clean_dim_salarie {
        int id_salarie PK
        text bu
        int salaire_brut
        text type_contrat
        date date_embauche
        text moyen_deplacement FK
        int id_sport FK
        text sport
    }

    clean_ref_sport {
        int id_sport PK
        text sport_declare
        text type_activite
        boolean avec_distance
    }

    clean_ref_mode_deplacement {
        text moyen_deplacement PK
        boolean eligible_prime
        text mode_google_maps
        text seuil_param
    }

    clean_fact_trajet_valide {
        int id_salarie PK, FK
        text moyen_deplacement
        text mode_google_maps
        numeric distance_km
        numeric seuil_km
        text statut
        boolean adresse_approximative
        timestamptz calcule_le
    }

    clean_fact_activite {
        bigint id PK
        int id_salarie FK
        timestamptz date_debut
        timestamptz date_fin
        int duree_s
        text type_activite
        numeric distance_m
        text commentaire
        text source
        boolean slack_envoye
    }

    clean_config_parametres {
        text cle PK
        text valeur
        date date_effet PK
    }

    clean_rejets {
        bigint id PK
        text etape
        text table_source
        text cle
        text regle
        text severite
        text detail
        timestamptz detecte_le
    }

    %% ==========================================
    %% COUCHE MARTS (Vues dbt)
    %% ==========================================
    marts_eligibilite_salarie {
        int id_salarie PK
        text bu
        int salaire_brut
        boolean eligible_prime
        numeric montant_prime
        int nb_activites_12m
        boolean eligible_bien_etre
        int jours_bien_etre
        numeric cout_bien_etre
    }

    marts_kpi_cout {
        text bu PK
        int nb_salaries
        bigint masse_salariale
        int nb_beneficiaires_prime
        numeric cout_prime
        int nb_beneficiaires_bien_etre
        int jours_bien_etre
        numeric cout_jours
        numeric cout_total
        numeric part_masse_salariale_pct
        numeric taux_prime
    }

    marts_kpi_activites_mensuelles {
        date mois PK
        text bu PK
        text type_activite PK
        int nb_activites
        int nb_salaries_actifs
        numeric distance_km
        numeric duree_h
    }

    marts_suivi_pipeline {
        bigint id PK
        timestamptz enregistre_le
        text flow
        text execution_id
        text statut
        numeric duree_s
        int nb_salaries
        int nb_activites
        int nb_activites_live
        int nb_trajets_verifies
        int nb_rejets
        int nb_a_annoncer
    }

    %% ==========================================
    %% RELATIONS INTRA-COUCHES
    %% ==========================================
    raw_rh_salaries ||--o| raw_sport_declare : "1-à-1 ou 0"
    raw_rh_salaries ||--|| raw_adresses_salaries : "1-à-1"
    raw_adresses_salaries }o--|| raw_route_cache : "distance"

    clean_dim_salarie ||--o| clean_fact_trajet_valide : "extension 1-1 (outrigger)"
    clean_dim_salarie ||--o{ clean_fact_activite : "pratique"
    clean_dim_salarie }o--o| clean_ref_sport : "id_sport"
    clean_dim_salarie }o--|| clean_ref_mode_deplacement : "moyen_deplacement"
    clean_ref_mode_deplacement }o--|| clean_config_parametres : "seuil_param"

    %% ==========================================
    %% LIGNAGE INTER-COUCHES (Data Lineage)
    %% ==========================================
    raw_rh_salaries ||..|| clean_dim_salarie : "alimente"
    raw_route_cache }o..|| clean_fact_trajet_valide : "calcule"
    clean_dim_salarie ||..|| marts_eligibilite_salarie : "agrège"
    marts_eligibilite_salarie ||..|{ marts_kpi_cout : "agrège par BU"
    clean_fact_activite }o..|| marts_kpi_activites_mensuelles : "agrège par mois/BU"
    clean_dim_salarie ||..|{ marts_kpi_activites_mensuelles : "joint BU"
    clean_rejets }o..o| marts_suivi_pipeline : "volumétrie"
```

## Légende des couches

| Couche | Préfixe | Rôle |
| :--- | :--- | :--- |
| **Raw** | `raw_` | Données brutes issues des sources (RH, formulaires, cache API Google Maps). |
| **Clean** | `clean_` | Données nettoyées, normalisées et structurées en étoile (dimensions, faits, référentiels et rejets). |
| **Marts** | `marts_` | Modèles finaux exposés pour le reporting et le calcul des droits salariés et le monitoring (suivi_pipeline). |

### Caractéristiques de la table `marts.suivi_pipeline` :
- **Clé primaire** : `id bigserial PRIMARY KEY` (clé surrogate incrémentale).
- **Rôle** : Historisation des exécutions Kestra (`pipeline_complet`, `notifier_slack`, `changer_taux`).
- **Lecture** : Utilisée directement par le panneau Grafana via le rôle en lecture seule `reporting_ro`.

## Choix de modélisation et bonnes pratiques

1. **Dénormalisation de `dim_salarie` (Star Schema vs Flocon)** :
   - Les attributs `bu` et `type_contrat` sont conservés directement dans `clean.dim_salarie`. Créer des dimensions dédiées (`dim_bu`) relèverait d'un schéma en flocon injustifié au vu du faible nombre de modalités et de l'absence d'attributs hiérarchiques propres.
2. **Protection des PII (RGPD)** :
   - Les coordonnées postales (`adresse_domicile`, `adresse_normalisee`) restent strictement confinées dans `raw`.
   - `clean.fact_trajet_valide` n'expose que les métriques anonymisées (`distance_km`, `statut`).
3. **Intégrité référentielle en Data Warehouse ELT** :
   - Les tables dimensionnelles conservent des clés primaires naturelles ou techniques explicites.
   - L'intégrité entre faits et dimensions est contrôlée via les tests dbt (`relationships`) et la table d'audit `clean.rejets`, évitant ainsi les verrous de clés étrangères PostgreSQL lors des réinjections idempotentes.
