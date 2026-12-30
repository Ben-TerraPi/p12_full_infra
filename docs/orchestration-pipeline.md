# Orchestration Kestra : Persistance et Simulations de Démonstration

Ce document détaille l'interaction entre l'orchestrateur principal (`pipeline_complet.yml`) et les flows de démonstration (`changer_taux.yml`, `nouvelle_activite.yml`).

**Principe** : les flows de démonstration simulent une modification de la source (un paramètre qui change, une activité qui arrive). Le pipeline complet, relancé ensuite, **conserve** ces modifications et les prend en compte. Les vues de la couche `marts` lisent l'état courant de la base : les résultats reflètent une modification dès qu'elle est enregistrée, et le rejeu du pipeline la préserve et revalide l'ensemble.

---

## 1. Schéma d'interaction et persistance des données

```mermaid
flowchart LR
    subgraph D["1. Simulation (Démo)"]
        D1["changer_taux (ex: 7 %)"]
        D2["nouvelle_activite (live)"]
    end

    subgraph B["2. Base clean (source modifiée)"]
        B1[("clean.config_parametres")]
        B2[("clean.fact_activite")]
    end

    subgraph P["3. Rejeu : pipeline_complet"]
        P1["charger_sources<br/><i>Préserve le taux (ON CONFLICT DO NOTHING)</i>"]
        P2["generer_historique<br/><i>Remplace l'historique, préserve les activités live</i>"]
        P3["dbt build<br/><i>Recrée les vues et exécute les tests</i>"]
        P1 --> P2 --> P3
    end

    subgraph R["4. Restitution (marts : vues)"]
        R1["kpi_cout : calculé avec taux à 7 %"]
        R2["kpi_activites : agrège historique + live"]
    end

    D1 -->|"met à jour le taux"| B1
    D2 -->|"insère une ligne source = live"| B2
    P1 -.->|"n'écrase pas"| B1
    P2 -.->|"ne touche pas aux lignes live"| B2
    B1 -->|"lu en direct"| R1
    B2 -->|"lu en direct"| R2
    P3 -.->|"valide les résultats"| R
```

---

## 2. Comportement étape par étape lors du rejeu de `pipeline_complet`

Quand `pipeline_complet.yml` est relancé après avoir exécuté les flows de simulation :

### A. Gestion du taux de prime (`changer_taux.yml`)
1. **Simulation** : `changer_taux.yml` effectue un `INSERT ... ON CONFLICT (cle) DO UPDATE` dans `clean.config_parametres`. Le nouveau taux (ex. `0.07`) et sa date d'effet sont immédiatement enregistrés.
2. **Comportement dans `load_data.py`** : l'étape `charger_sources` insère les paramètres par défaut avec la clause `ON CONFLICT (cle) DO NOTHING`.
   * **Résultat** : la clé `taux_prime` n'est pas écrasée et conserve la valeur modifiée par la démo.
3. **Prise en compte dans les résultats** : `changer_taux` met à jour `clean.config_parametres`. Les modèles marts sont des vues PostgreSQL : ils lisent donc le taux courant à chaque requête et recalculent immédiatement les montants. Relancer `pipeline_complet` n’est pas obligatoire pour voir le nouveau taux. Relancer dbt permet surtout de recréer les vues et d’exécuter les tests. pipeline_complet conserve ce taux avec `ON CONFLICT DO NOTHING`.

### B. Gestion des activités en direct (`nouvelle_activite.yml`)
1. **Simulation** : `nouvelle_activite.yml` appelle `generator.generate_activities live`, qui insère une ligne dans `clean.fact_activite` avec la colonne `source = 'live'`. Le flow lance ensuite le notifieur, qui annonce l'activité sur Slack.
2. **Comportement dans `generate_activities.py historique`** : l'étape `generer_historique` purge et réinsère uniquement les lignes où :
   ```sql
   DELETE FROM clean.fact_activite WHERE source = 'historique';
   ```
   * **Résultat** : les lignes où `source = 'live'` ne sont ni supprimées ni modifiées, avec leur statut d'annonce Slack.
3. **Prise en compte dans les résultats** : les vues `marts.eligibilite_salarie`, `marts.kpi_activites_mensuelles` et `marts.activites_live` lisent l'ensemble de la table `clean.fact_activite`. Les activités `live` sont donc comptabilisées dans le seuil des 15 activités et dans les totaux mensuels **dès leur insertion** ; le rejeu du pipeline les conserve.

### C. Ce que le rejeu recharge réellement
- **`charger_sources`** vide puis recharge les tables brutes `raw.*` à partir des fichiers Excel, et reconstruit `clean.dim_salarie`. Les paramètres, les activités et le cache des distances ne sont pas touchés.
- **`calculer_trajets`** reconstruit `clean.fact_trajet_valide` à partir du cache `raw.route_cache` (clé : adresse, destination et mode) : aucun appel à Google Maps tant que les adresses et le mode ne changent pas.
- **`generer_historique`** régénère l'historique sur 365 jours jusqu'à la veille, avec une graine fixe. La fenêtre glisse avec la date : le coût des journées bien-être peut donc varier légèrement d'un jour à l'autre, et un rejeu juste avant une démonstration ramène les valeurs de référence.

---

## 3. Récapitulatif d'idempotence

| Donnée / Étape | Source modifiée par | Action de `pipeline_complet` | Statut après exécution |
| :--- | :--- | :--- | :--- |
| **Taux de prime** | `changer_taux.yml` | `ON CONFLICT DO NOTHING` | **Conservé** (dernière valeur démo) |
| **Activités live** | `nouvelle_activite.yml` | Ne touche qu'aux lignes `source = 'historique'` | **Conservées** et intégrées aux KPI |
| **Activités historique** | `pipeline_complet.yml` | Régénération 12 mois glissants (graine fixe) | **Remplacées sans doublon** |
| **Données RH et sport** | Fichiers Excel | Vidage puis rechargement complet de `raw.*`, reconstruction de `clean.dim_salarie` | **Rechargées** à l'identique de la source |
| **Trajets domicile-travail** | Fichiers Excel RH | Vérification via `raw.route_cache` | **Cache préservé**, 0 appel API externe |
| **Vues `marts`** | Toutes les sources | `dbt build` recrée les vues et lance les tests | **À jour en permanence** (les vues lisent la base en direct) |

---

## 4. Quand faut-il relancer `pipeline_complet` ?

| Situation | Relance nécessaire ? |
|---|---|
| Changement de taux (`changer_taux`) | Non pour voir le résultat (vues en direct). Oui pour revalider l'ensemble avec les tests |
| Nouvelle activité (`nouvelle_activite`) | Non pour la voir dans les KPI. Le flow lance lui-même l'annonce Slack |
| Fichiers Excel modifiés (nouvelle source RH) | **Oui** : seul le rechargement les prend en compte |
| Historique à rafraîchir (fenêtre glissante, avant une démonstration) | **Oui** |
| Échec d'une étape | Oui : chaque étape est rejouable sans doublon |

---

## 5. Réinitialisation complète (remise à zéro)

Pour revenir aux valeurs initiales d'usine avant une soutenance ou un test à blanc :

```sql
-- 1. Rétablir le taux initial à 5 %
UPDATE clean.config_parametres SET valeur = '0.05', date_effet = '2000-01-01' WHERE cle = 'taux_prime';

-- 2. Supprimer les activités injectées lors des démonstrations live
DELETE FROM clean.fact_activite WHERE source = 'live';
```
Les résultats de `marts` reviennent aussitôt aux valeurs initiales. Relancer ensuite le flow `pipeline_complet` depuis Kestra pour régénérer l'historique sur la fenêtre du jour et revalider l'ensemble.
