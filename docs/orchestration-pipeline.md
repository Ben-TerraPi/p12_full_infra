# Orchestration Kestra : Persistance et Simulations de Démonstration

Ce document détaille l'interaction entre l'orchestrateur principal (`pipeline_complet.yml`) et les flows de démonstration (`changer_taux.yml`, `nouvelle_activite.yml`).

---

## 1. Schéma d'interaction et persistance des données

```mermaid
flowchart TD
    subgraph Simulations["Flows de démonstration (Kestra)"]
        T["changer_taux.yml<br/>(ex: 5 % → 7 %)"]
        A["nouvelle_activite.yml<br/>(activité live)"]
    end

    subgraph Storage["Stockage PostgreSQL (clean)"]
        CP[("clean.config_parametres<br/>taux_prime: 0.07")]
        FA[("clean.fact_activite<br/>- historique (3 299 lignes)<br/>- live (nouvelles lignes)")]
    end

    subgraph Pipeline["pipeline_complet.yml (Orchestrateur)"]
        P1["1. charger_sources<br/>(ingestion.load_data)"]
        P2["2. calculer_trajets<br/>(ingestion.calcul_routes)"]
        P3["3. generer_historique<br/>(generator.generate_activities)"]
        P4["4. dbt_build<br/>(dbt build)"]
    end

    subgraph Marts["Couche Marts (Vues dbt / Superset)"]
        M1["marts.kpi_cout<br/>(recalculé avec taux_prime = 7 %)"]
        M2["marts.eligibilite_salarie<br/>& marts.kpi_activites_mensuelles<br/>(agrège historique + live)"]
    end

    %% Actions des flows de démo
    T -->|"UPSERT cle = 'taux_prime'"| CP
    A -->|"INSERT source = 'live'"| FA

    %% Exécution du pipeline complet
    P1 -->|"ON CONFLICT DO NOTHING<br/>(préserve taux modifié)"| CP
    P1 --> P2
    P2 --> P3
    P3 -->|"DELETE & INSERT<br/>WHERE source = 'historique'<br/>(laisse 'live' intact)"| FA
    P3 --> P4
    P4 -->|"Lit config_parametres"| CP
    P4 -->|"Lit fact_activite"| FA
    P4 --> M1
    P4 --> M2
```

---

## 2. Comportement étape par étape lors du rejeu de `pipeline_complet`

Quand `pipeline_complet.yml` est relancé après avoir exécuté les flows de simulation :

### A. Gestion du taux de prime (`changer_taux.yml`)
1. **Simulation** : `changer_taux.yml` effectue un `INSERT ... ON CONFLICT (cle) DO UPDATE` dans `clean.config_parametres`. Le nouveau taux (ex. `0.07`) et sa date d'effet sont immédiatement enregistrés.
2. **Comportement dans `load_data.py`** : l'étape `charger_sources` insère les paramètres par défaut avec la clause `ON CONFLICT (cle) DO NOTHING`.
   * **Résultat** : la clé `taux_prime` n'est pas écrasée et conserve la valeur modifiée par la démo.
3. **Prise en compte dans dbt** : `dbt build` régénère la vue `marts.kpi_cout` qui lit la dernière valeur en vigueur dans `clean.config_parametres`. Le coût total est donc calculé sur la base du nouveau taux.

### B. Gestion des activités en direct (`nouvelle_activite.yml`)
1. **Simulation** : `nouvelle_activite.yml` appelle `generator.generate_activities live`, qui insère une ligne dans `clean.fact_activite` avec la colonne `source = 'live'`.
2. **Comportement dans `generate_activities.py historique`** : l'étape `generer_historique` purge et réinsère uniquement les lignes où :
   ```sql
   DELETE FROM clean.fact_activite WHERE source = 'historique';
   ```
   * **Résultat** : les lignes où `source = 'live'` ne sont ni supprimées ni modifiées.
3. **Prise en compte dans dbt** : les modèles `marts.eligibilite_salarie` et `marts.kpi_activites_mensuelles` agrègent l'ensemble de la table `clean.fact_activite`. Les activités `live` sont immédiatement comptabilisées dans le seuil des 15 activités et les totaux mensuels.

---

## 3. Récapitulatif d'idempotence

| Donnée / Étape | Source modifiée par | Action de `pipeline_complet` | Statut après exécution |
| :--- | :--- | :--- | :--- |
| **Taux de prime** | `changer_taux.yml` | `ON CONFLICT DO NOTHING` | **Conservé** (dernière valeur démo) |
| **Activités live** | `nouvelle_activite.yml` | Ne touche qu'aux lignes `source = 'historique'` | **Conservées** et intégrées aux KPI |
| **Activités historique** | `pipeline_complet.yml` | Régénération 12 mois glissants (graine fixe) | **Remplacées sans doublon** |
| **Trajets domicile-travail** | Fichiers Excel RH | Vérification via `raw.route_cache` | **Cache préservé**, 0 appel API externe |

---

## 4. Réinitialisation complète (remise à zéro)

Pour revenir aux valeurs initiales d'usine avant une soutenance ou un test à blanc :

```sql
-- 1. Rétablir le taux initial à 5 %
UPDATE clean.config_parametres SET valeur = '0.05', date_effet = '2000-01-01' WHERE cle = 'taux_prime';

-- 2. Supprimer les activités injectées lors des démonstrations live
DELETE FROM clean.fact_activite WHERE source = 'live';
```
Puis relancer simplement le flow `pipeline_complet` depuis Kestra.