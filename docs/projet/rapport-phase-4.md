# Rapport de validation : phase 4, transformation et tests de qualité (dbt)

**Projet** : POC Avantages Sportifs (Sport Data Solution)
**Date** : 1er décembre 2026
**Statut** : validée

## 1. Objectif

Calculer, à partir des données nettoyées, l'éligibilité de chaque salarié aux deux avantages, leur coût pour l'entreprise et la pratique sportive, dans des vues prêtes à être lues par la restitution. Documenter et automatiser les tests de cohérence et de fonctionnalité demandés par la note de cadrage.

## 2. Livrables

Dossier `dbt/` de **7 fichiers** (projet dbt-core avec l'adaptateur PostgreSQL), sans aucun secret : les identifiants viennent des variables d'environnement du fichier `.env`.

| Fichier | Rôle |
|---|---|
| `dbt_project.yml`, `profiles.yml` | Configuration du projet et connexion (schéma de sortie : `marts`) |
| `models/eligibilite_salarie.sql` | Une ligne par salarié : éligibilité et montant de la prime, nombre d'activités sur 12 mois, jours et coût des journées bien-être |
| `models/kpi_cout.sql` | Coût des deux avantages par BU, avec la part de la masse salariale et le taux de prime en vigueur |
| `models/kpi_activites_mensuelles.sql` | Pratique sportive par mois, BU et type d'activité |
| `models/schema.yml` | Déclaration des sources et tests génériques |
| `tests/regles_metier.sql` | Règles métier et de cohérence (une ligne renvoyée = une anomalie, avec le nom de la règle) |

Commande : `cd dbt` puis `dotenv -f ../.env run -- dbt build`.

## 3. Résultats mesurés

Build exécuté en local :

| Indicateur | Valeur |
|---|---|
| Modèles créés / tests exécutés | 3 vues / 18 tests |
| Résultat du build | **21 réussis, 0 avertissement, 0 erreur** |
| Durée du build | 37,6 secondes |

Indicateurs métier (confirmés en local par une requête sur `marts.kpi_cout`) :

| Indicateur | Valeur |
|---|---|
| Bénéficiaires de la prime | 68, soit 172 482,50 € au taux de 5 % |
| Bénéficiaires des journées bien-être | 77, soit 385 jours et 86 309,66 € |
| **Coût total des avantages** | **258 792,16 €**, soit 3,19 % de la masse salariale (8,12 M€) |

## 4. Contrôles réalisés

Tests exécutés à chaque build :

| Famille | Contrôles |
|---|---|
| Intégrité des sources | Identifiant salarié unique et non nul, salaire non nul, identifiants d'activité et de trajet uniques et non nuls |
| Relations | Chaque activité appartient à un salarié connu ; chaque salarié a un mode de déplacement présent dans le référentiel |
| Valeurs autorisées | Statut de trajet (`valide`, `incoherent`, `non_verifiable`, `non_concerne`), source des activités (`historique`, `live`) |
| Règles métier (`regles_metier`) | Distances non négatives, dates cohérentes et non futures ; type d'activité présent dans le référentiel des sports ; statut de trajet cohérent avec le seuil ; prime cohérente (un bénéficiaire a un trajet validé et un montant positif, les autres n'ont rien) ; coût des KPI égal à la somme des montants individuels |
| Résultats | Clés uniques et non nulles, montants et coûts non nuls |

Vérifications complémentaires faites sur l'environnement de test :

- **Détection d'anomalies** : une activité insérée pour un salarié inconnu avec un type inconnu fait échouer 2 tests (`regles_metier` et la relation vers les salariés) ; après nettoyage, tout repasse.
- **Droits** : le rôle de restitution lit les vues de `marts` mais n'a pas accès au schéma `clean`.
- **Démo 1 (changement de taux)** : passer le taux de 5 % à 7 % fait passer le coût de la prime de 172 482,50 € à 241 475,50 € immédiatement, sans relancer dbt, et le taux affiché dans `kpi_cout` suit.
- **Démo 2 (nouvelle activité)** : une activité insérée en mode `live` apparaît aussitôt dans `kpi_activites_mensuelles`, sans relancer dbt.

## 5. Décisions et hypothèses

- **Projet simple** : 3 modèles et 7 fichiers : l'éligibilité aux deux avantages est calculée dans un seul modèle par salarié, les tests personnalisés sont regroupés dans un fichier, et le schéma de sortie est fixé par le profil.
- **Vues plutôt que tables** : les résultats sont toujours à jour sans relance, ce qui rend les deux démos immédiates. Pour un gros volume, on passerait en tables ou en modèles incrémentaux (point de scalabilité).
- **Tests dbt plutôt que Soda ou Great Expectations** : un outil de moins, mêmes contrôles. La note les cite comme options sans les imposer ; à confirmer avec le cadre pédagogique, Soda pouvant s'ajouter en complément.
- **Éligibilité à la prime** : mode sportif déclaré **et** trajet validé par Google Maps (hypothèse à confirmer, question ouverte du plan de travail).
- **Éligibilité aux journées bien-être** : 15 activités ou plus sur les 12 derniers mois, comptés à partir de minuit à la date du jour.
- **Valorisation d'une journée** : salaire annuel brut divisé par 218 jours travaillés (hypothèse à valider).
- **Paramètres** : lus dans `clean.config_parametres` (dernière date d'effet inférieure ou égale à aujourd'hui) ; aucune valeur en dur dans les modèles.

## 6. Limites et points ouverts

| Point | Détail | Action |
|---|---|---|
| Vues sur gros volume | Chaque lecture recalcule les agrégats | Passer en tables ou incrémental si le volume croît (réponse à la question de scalabilité) |
| Pas d'historique des résultats de tests | Les résultats ne sont pas conservés en base | Prévu en phase 6 (suivi du pipeline) |

## 7. Lien avec les questions de l'évaluateur

| Question | Éléments à mettre en avant |
|---|---|
| Qualité des flux de données | 18 tests automatiques à chaque exécution, règles métier explicites, réconciliation entre détail et KPI, détection démontrée sur une donnée corrompue |
| Choix face aux défis techniques | Paramètres jamais en dur, recalcul instantané des indicateurs au changement de taux, droits limités au schéma `marts` |
| Scalabilité | Vues aujourd'hui ; tables ou modèles incrémentaux au-delà, puis entrepôt cloud (BigQuery) en trajectoire cible |
| Pertinence des outils | dbt : SQL lisible, tests intégrés, lignage des modèles ; justification du choix par rapport à Soda ou Great Expectations |

## 8. Prochaine phase

Phase 5 : notification Slack à chaque nouvelle activité `live` (écoute des notifications PostgreSQL, envoi par webhook, marquage `slack_envoye` pour éviter les doublons).
