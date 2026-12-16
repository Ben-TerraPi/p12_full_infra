# Rapport de validation : phase 6, orchestration (Kestra) et suivi du pipeline

**Projet** : POC Avantages Sportifs (Sport Data Solution)
**Date** : 16 décembre 2026
**Statut** : validée, avec un point à confirmer (déclencheur du notifieur)

## 1. Objectif

Orchestrer l'ensemble du pipeline avec Kestra (relancer chaque étape, ou la chaîne complète, sans ligne de commande), préparer les deux démonstrations de la soutenance, et surveiller la volumétrie et l'état d'exécution avec une alerte en cas d'échec, comme le demande la note de cadrage.

## 2. Livrables

| Livrable | Rôle |
|---|---|
| `docker/kestra/Dockerfile` | Image Kestra avec les dépendances Python des scripts (psycopg, pandas, openpyxl, python-dotenv, dbt) |
| `docker-compose.yml` (service `kestra`) | Construction de cette image et montage du dépôt dans `/workspace` |
| `kestra/flows/pipeline_complet.yml` | Chargement des sources, calcul des trajets, génération de l'historique, `dbt build` |
| `kestra/flows/changer_taux.yml` | Démonstration 1 : saisie d'un pourcentage, mise à jour du paramètre, coût avant et après dans les logs |
| `kestra/flows/nouvelle_activite.yml` | Démonstration 2 : ajout d'une activité puis annonce immédiate sur Slack |
| `kestra/flows/notifier_slack.yml` | Annonce des activités non annoncées, déclenchement toutes les minutes (désactivé par défaut) |
| `monitoring/log_run.py` | Enregistre l'état de chaque exécution et la volumétrie ; alerte Slack en cas d'échec |
| `marts.suivi_pipeline` | Table de suivi (flow, statut, durée, volumétrie) créée par `log_run.py` |
| `monitoring/dashboard_suivi.json` | Tableau de bord Grafana « Suivi du pipeline » (5 panneaux) |

## 3. Résultats mesurés

Exécutions réalisées en local dans Kestra :

| Flow | Résultat |
|---|---|
| `changer_taux` | Taux de 5 % à 7 % : prime de 172 482,50 € à 241 475,50 € (68 bénéficiaires), affichée avant et après dans les logs ; durée 2 s |
| `pipeline_complet` | **4 tâches sur 4 réussies** : chargement des sources (161 salariés, 95 avec un sport), trajets (0 appel Google grâce au cache, 68 valides, 93 non concernés), historique régénéré, `dbt build` réussi ; durée mesurée par le suivi : 17 s |
| `nouvelle_activite` | Activité 6600 insérée (course à pied, 9,6 km, 50 min), puis message Slack envoyé (`1 envoyé, 0 échec`) |
| `notifier_slack` | Exécution réussie, enregistrée dans le suivi |

Test du suivi et de l'alerte (flow `changer_taux`, taux invalide de 150 %) :

| Étape | Résultat constaté |
|---|---|
| Échec volontaire | Message Slack d'alerte reçu, avec le lien vers l'exécution dans Kestra |
| Retour au succès (taux de 5 %) | Message Slack de rétablissement reçu |
| Tableau de bord Grafana | « Dernière exécution de chaque flow » affiche `changer_taux`, `notifier_slack` et `pipeline_complet` en « Réussie » ; « Échecs sur 7 jours » vaut 1 ; « Activités en attente d'annonce Slack » vaut 0 |

## 4. Contrôles réalisés

- Test de bout en bout dans Kestra de `changer_taux`, `pipeline_complet` et `nouvelle_activite`, qui réussissent.
- Alerte Slack d'échec et de rétablissement reçues, avec un seul message d'échec pour un échec répété (déduplication).
- Tableau de bord alimenté par le suivi, avec la source PostgreSQL en lecture seule (rôle de restitution).
- Vérifications faites sur l'environnement de test avec un faux serveur Slack : déduplication des alertes, succès silencieux du notifieur (aucune ligne ajoutée tant que rien ne change), durée calculée depuis une date ISO, date invalide sans plantage, Slack en panne sans échec du suivi, volumétrie identique à la base.
- Chaîne de connexion validée dans le conteneur : la base est jointe sous le nom `postgres` (variable `PGHOST` du flow) et dbt est lancé avec l'option `--no-override`, sans laquelle le fichier `.env` écraserait cette variable.

## 5. Décisions et hypothèses

- **Exécution dans le conteneur Kestra (Process runner)** : image personnalisée et dépôt monté, sans socket Docker. Plus simple et sans accès privilégié à la machine hôte ; l'isolation par tâche (Docker runner) reste la trajectoire de production.
- **Suivi par tâches explicites** (tâche finale de succès et bloc `errors`) plutôt que par un déclencheur sur les autres flows : plus lisible, et indépendant de la version de Kestra.
- **Alerte au passage en échec seulement**, pas à chaque échec répété, avec un message au rétablissement.
- **Succès silencieux pour le notifieur** (flow qui tourne chaque minute) : seul un succès qui suit un échec est enregistré.
- **Démonstration du taux sans relancer dbt** : les vues lisent le paramètre en direct, donc le nouveau coût est visible immédiatement dans Superset.
- **Flows publiés dans l'interface** : dans cette version de Kestra, un flow créé dans l'interface est un brouillon et doit être publié avant exécution.
- **Notifieur toutes les minutes** : annonce quasi immédiate (au plus une minute de délai) ; déclencheur désactivé par défaut, à activer pour la démonstration.

## 6. Limites et points ouverts

| Point | Détail | Action |
|---|---|---|
| Totaux qui dérivent avec le temps | L'éligibilité aux journées bien-être compte les 12 derniers mois glissants : sur l'historique généré plus tôt, le coût total est passé de 262 751,30 € à 260 562,08 € | Relancer `pipeline_complet` juste avant la soutenance pour retrouver 262 751,30 € |
| Pas d'isolation par tâche | Le Process runner exécute les scripts dans le conteneur Kestra ; le dépôt, `.env` compris, y est monté | Acceptable pour un POC local ; en production, Docker runner et secrets Kestra |
| Tableau de bord importé à la main | Il n'est pas provisionné automatiquement par Docker Compose | À mentionner ; le fichier JSON est dans le dépôt pour le réimporter |
| Alertes Slack uniquement | Pas de courriel ni d'astreinte | Suffisant pour le périmètre du POC |
| dbt en version bêta | `dbt-core 1.13.0b1` est installé | Figer les versions dans `requirements.txt` et dans le Dockerfile avant la soutenance |

## 7. Lien avec les questions de l'évaluateur

| Question | Éléments à mettre en avant |
|---|---|
| Qualité des flux de données | Tests dbt à chaque exécution, échecs détectés et alertés dans Slack, volumétrie suivie après chaque exécution |
| Choix face aux défis techniques | Recalcul instantané au changement de paramètre, annonce Slack sans doublon, alertes sans répétition, reprise après panne |
| Scalabilité | Flows indépendants et rejouables, cache des appels Google Maps ; en cible, Docker runner, workers Kestra supplémentaires et entrepôt cloud |
| Pertinence des outils | Kestra : paramètres de démonstration, suivi des exécutions, relance ; Grafana : suivi, avec la base comme seule source de vérité |

## 8. Prochaine phase

Phase 7 : restitution dans Superset (coûts des avantages, nombre de jours supplémentaires, pratique sportive), puis phase 8 : README, support de présentation et répétition de la démonstration.
