# Orchestration Kestra : Persistance et Simulations de Démonstration

Ce document détaille l'interaction entre l'orchestrateur principal (`pipeline_complet.yml`) et les flows de démonstration (`changer_taux.yml`, `nouvelle_activite.yml`).

---

## 1. Schéma d'interaction et persistance des données

```mermaid
flowchart LR
    subgraph D["1. Simulation (Démo)"]
        D1["changer_taux (ex: 7 %)"]
        D2["nouvelle_activite (live)"]
    end

    subgraph P["2. Rejeu : pipeline_complet"]
        P1["charger_sources<br/><i>Préserve le taux (ON CONFLICT DO NOTHING)</i>"]
        P2["generer_historique<br/><i>Préserve les activités live</i>"]
        P3["dbt build<br/><i>Recalcule les modèles</i>"]
        P1 --> P2 --> P3
    end

    subgraph R["3. Restitution (marts)"]
        R1["kpi_cout : calculé avec taux à 7 %"]
        R2["kpi_activites : agrège historique + live"]
    end

    D1 -->|"Taux modifié"| P1
    D2 -->|"Lignes live"| P2
    P3 --> R1
    P3 --> R2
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