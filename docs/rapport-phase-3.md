# Rapport de validation : phase 3, génération des activités sportives

**Projet** : POC Avantages Sportifs (Sport Data Solution)
**Date** : 27 novembre 2026
**Statut** : validée

## 1. Objectif

Simuler des données « Strava-like » cohérentes avec les fichiers RH et sportifs : un historique de 12 mois de plusieurs milliers d'activités, stocké en base, et un mode « live » pour insérer une activité en démonstration (annonce Slack et mise à jour du reporting).

## 2. Livrables

| Livrable | Rôle |
|---|---|
| `generator/generate_activities.py` | Génère l'historique (`historique`) ou ajoute une activité qui vient de se terminer (`live`) |
| `clean.fact_activite` | Une ligne par activité : salarié, début, fin, durée calculée, type, distance, commentaire, source, statut Slack |

Commandes :

```
python -m generator.generate_activities                 # historique, 12 mois jusqu'à hier
python -m generator.generate_activities live            # activité aléatoire, maintenant
python -m generator.generate_activities live --employe <id> --type "Course à pied" --km 12
```

## 3. Résultats mesurés

| Indicateur | Valeur |
|---|---|
| Activités historiques | 3 299 |
| Salariés concernés | 95 (ceux qui ont un sport déclaré) |
| Fenêtre | 365 jours jusqu'au 26 novembre 2026, graine 42 |
| Activités par salarié (12 mois) | min 7, médiane 29, max 90 |
| Salariés avec au moins 15 activités | 77 sur 95 |
| Salariés sous le seuil de 15 activités | 18 |
| Activités `live` insérées pendant la validation | 1 |

Répartition par type d'activité :

| Type | Activités | Dont sans distance |
|---|---|---|
| Course à pied | 954 | 0 |
| Randonnée | 570 | 0 |
| Tennis | 282 | 282 |
| Voile | 268 | 268 |
| Natation | 221 | 0 |
| Judo | 177 | 177 |
| Rugby | 163 | 163 |
| Football | 132 | 132 |
| Triathlon | 111 | 0 |
| Badminton | 106 | 106 |
| Basketball | 82 | 82 |
| Escalade | 78 | 78 |
| Boxe | 76 | 76 |
| Équitation | 47 | 47 |
| Tennis de table | 32 | 32 |

Statut Slack après validation :

| Source | Lignes | Déjà annoncées (`slack_envoye`) |
|---|---|---|
| historique | 3 299 | 3 299 |
| live | 1 | 0 |

## 4. Contrôles réalisés

- Résultats **identiques** entre l'environnement de test et l'environnement local (3 299 activités, mêmes statistiques par salarié) : la génération est reproductible grâce à la graine fixe.
- Un rejeu de l'historique remplace les lignes sans doublon et ne touche pas aux lignes `live`.
- Aucune activité située dans le futur ; première activité le 26 novembre 2025, dernière le 25 novembre 2026 sur le jeu de test.
- Contraintes en base vérifiées : une fin antérieure au début est refusée, une distance négative aussi, une même activité (salarié, début, type) ne peut pas être dupliquée.
- Gestion des erreurs du mode `live` vérifiée : salarié inconnu ou sans sport (rencontré en local avec l'identifiant `43015`, voir section 6), type d'activité inconnu, distance demandée pour un sport sans distance.
- Le rôle de restitution (`reporting_ro`) n'a pas accès à la table (schéma `clean` fermé).
- Plausibilité par sport : distances et durées dans des plages réalistes (par exemple course à pied de 15 à 157 minutes, randonnée de 55 à 481 minutes), distance vide pour les sports sans distance pertinente.

## 5. Décisions et hypothèses

- **Qui génère** : seuls les 95 salariés avec un sport déclaré ; les 66 autres n'ont aucune activité.
- **Fréquence par salarié** : tirée d'une loi log-normale (médiane d'environ 30 activités par an, de 4 à 90), stable pour un même salarié. Elle produit volontairement des salariés sous le seuil de 15 pour que la démo des journées bien-être soit parlante.
- **Réalisme** : saisonnalité légère, davantage d'activités le week-end, horaires plausibles (tôt le matin ou en soirée en semaine), au plus une activité par jour et par salarié, niveau et vitesse stables d'un salarié.
- **Fenêtre** : 365 jours jusqu'à la veille (pas d'activité dans le futur).
- **Historique déjà « annoncé »** : `slack_envoye = true` pour les 3 299 lignes, afin que le notifieur de la phase 5 n'envoie pas des milliers de messages d'un coup. Seules les lignes `live` déclenchent une annonce.
- **Heures** : stockées en heure de Paris (conversion faite par PostgreSQL), sans dépendance supplémentaire sous Windows.
- **Pas de clé étrangère** vers `clean.dim_salarie` : cette table est vidée à chaque chargement des sources, ce qu'une clé étrangère empêcherait.
- **Seuil des 15 activités** : calculé sur les 12 derniers mois glissants (hypothèse du plan de travail, à confirmer).

## 6. Limites et points ouverts

| Point | Détail | Action |
|---|---|---|
| Données simulées | Distributions choisies par hypothèse, non calibrées sur des pratiques réelles | À annoncer clairement en soutenance ; la source réelle sera l'API Strava |
| Identifiant d'exemple absent | `43015`, cité dans la note de cadrage, n'est ni dans les fichiers RH ni parmi les salariés sportifs : le mode `live` refuse correctement de l'utiliser | Choisir un identifiant existant pour la démo (requête ci-dessous) |
| Ligne `live` laissée en base | L'activité 3300 est non annoncée (`slack_envoye = false`) | La supprimer ou la marquer envoyée avant la phase 5, sinon le notifieur pourrait l'annoncer |
| Variation selon la graine | Les chiffres (par exemple 77 salariés au-dessus du seuil) dépendent de la graine et de la fenêtre de dates | Garder la graine 42 pour la soutenance |
| 66 salariés sans sport | Aucune activité, donc non éligibles aux journées bien-être (question ouverte du plan de travail) | À confirmer |

Requête pour trouver un identifiant utilisable en démo :

```sql
select id_salarie, sport from clean.dim_salarie where sport = 'Course à pied' order by 1 limit 5;
```

Nettoyage de la ligne de test :

```sql
delete from clean.fact_activite where source = 'live';
```

## 7. Lien avec les questions de l'évaluateur

| Question | Éléments à mettre en avant |
|---|---|
| Choix face aux défis techniques | Reproductibilité (graine fixe), rejeu sans doublon, séparation historique et live, historique non annoncé pour éviter l'inondation Slack |
| Qualité des flux de données | Contraintes en base (dates cohérentes, distances positives, unicité), plausibilité par sport |
| Scalabilité | 3 300 lignes aujourd'hui ; l'insertion par lots et l'index (salarié, date) permettent de monter en volume ; en cible, ingestion de l'API Strava en continu |
| Pertinence des outils | Python standard sans dépendance supplémentaire, PostgreSQL pour les contraintes et les colonnes calculées |

## 8. Prochaine phase

Phase 4 (transformation avec dbt : éligibilités et coûts, tests de qualité) ou phase 5 (notification Slack des activités `live`).
