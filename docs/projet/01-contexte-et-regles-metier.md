# 01 - Contexte et règles métier

## Contexte

Projet académique : le rôle est celui d'un **data engineer chez Sport Data Solution**, start-up fictive qui développe des solutions de monitoring et d'analyse de performance pour sportifs amateurs et semi-professionnels. Les cofondateurs sont Alexandre (cyclisme sur route, groupe « les semis croustillants ») et Juliette (marathonienne), qui est la commanditaire du POC.

Juliette veut intégrer le sport dans la culture d'entreprise via des avantages pour les salariés pratiquant une activité physique régulière. Le **POC** doit :

1. Tester la faisabilité technique de la solution.
2. Déterminer les données à collecter pour évaluer l'activité physique des salariés.
3. Calculer l'impact financier des avantages pour l'entreprise.

Le pipeline couvre : création des données, extraction, transformation, chargement, tests de qualité et monitoring continu. Liberté totale sur les outils, mais la solution doit être **robuste, sécurisée et fonctionnelle**. Juliette autorise à ajouter toute fonctionnalité pertinente.

## Les deux avantages

### 1. Prime sportive

- **Montant** : 5 % du salaire annuel brut.
- **Condition** : venir au bureau en pratiquant une activité physique (vélo, trottinette, course à pied, marche, etc.) **la majorité du temps**.
- **Source de l'information** : déclaratif du salarié, colonne `Moyen de déplacement` du fichier RH.
- Valeurs éligibles : `Marche/running` et `Vélo/Trottinette/Autres`. Non éligibles : `véhicule thermique/électrique` et `Transports en commun`.

### 2. Journées bien-être

- **Quantité** : 5 journées par an.
- **Condition** : activité physique en dehors du travail, **au minimum 15 activités physiques dans l'année**.
- **Source** : à terme l'API Strava ; pour le POC, des données simulées « Strava-like » (le salarié déclarerait dans un Google Doc).

> Les paramètres (taux, seuils, nombre d'activités, nombre de jours) **ne sont pas fixes** et évolueront. Ils doivent être configurables, et l'historique des indicateurs doit pouvoir être recalculé quand un paramètre ou une source change.

## Validation des déclarations de déplacement

Pour chaque salarié, calculer avec l'**API Google Maps** la distance entre son domicile et l'entreprise, selon le mode déclaré, puis la comparer au seuil :

| Mode déclaré | Distance maximale |
|---|---|
| Marche/running | 15 km |
| Vélo/Trottinette/Autres | 25 km |

- **Adresse de l'entreprise** : 1362 Av. des Platanes, 34970 Lattes.
- Exemple : un salarié qui déclare venir en marchant mais habite à 50 km est probablement en erreur de déclaration (ou a déménagé). Les erreurs doivent **remonter** (table et reporting dédiés).
- Ces règles sont « à faire évoluer en fonction des résultats ».

## Génération des activités sportives (simulation Strava-like)

- Historique des **12 derniers mois** glissants, cohérent avec les fichiers RH et sportifs (un salarié ne génère que des activités de son sport déclaré).
- **Plusieurs milliers de lignes** attendues.
- Stockage dans une base de données pour pouvoir injecter des résultats « live » (démo Slack).

### Format d'un enregistrement

| Champ | Détail |
|---|---|
| `id` | Identifiant de l'activité |
| `id_salarie` | Identifiant du salarié |
| `date_debut` | Date et heure de début |
| `type` | Type d'activité (Course à pied, Randonnée, ...) |
| `distance_m` | Distance en mètres, **vide si non pertinent** (ex. escalade) |
| `date_fin` | Date et heure de fin |
| `commentaire` | Texte libre, souvent vide |

Note : le tableau d'exemple de la note de cadrage a une colonne « Temps écoulé (s) », alors que la liste des métadonnées attendues parle d'une date de fin. Stocker `date_debut` **et** `date_fin`, et en dériver `duree_s` (nécessaire pour les messages Slack du type « 10,8 km en 46 min »).

Exemples de la note (format source) :

| ID | ID salarié | Début | Type | Distance (m) | Temps (s) | Commentaire |
|---|---|---|---|---|---|---|
| 1 | 43015 | 09/12/2023 09:09 | Course à pied | 10879 | 4617 | |
| 2 | 43542 | 07/12/2023 17:31 | Course à pied | 1304 | 6993 | Reprise du sport :) |
| 5 | 35731 | 01/12/2023 17:06 | Randonnée | 10108 | 17546 | Randonnée de st Guilhem le desert, je vous la conseille c'est top |

## Messages Slack

Chaque activité crée automatiquement un message dans le channel Slack associé, pour l'émulation entre salariés. Exemples de la note :

- « Bravo Juliette Mendes ! Tu viens de courir 10,8 km en 46 min ! Quelle énergie ! 🔥🏅 »
- « Magnifique Laurence Morvan ! Une randonnée de 10 km terminée et un nouveau spot à découvrir ! 🌄 ("Randonnée de St Guilhem le désert, je vous la conseille c'est top") 🏕 »

Règles de rédaction à implémenter : verbe et formulation adaptés au type d'activité, distance en km avec virgule décimale et durée en minutes quand elles existent, commentaire repris entre guillemets s'il est présent, emojis.

## Tests de qualité demandés

À documenter, avec **Great Expectations ou Soda** : distances non négatives, dates valides, cohérence et fonctionnalité des flux (ex. règle 15 km / 25 km).

## Monitoring demandé

Surveiller la **volumétrie** et l'**état d'exécution** du pipeline.

## Restitution

Rapport avec les KPI principaux : **coût des solutions**, **nombre de jours supplémentaires**, **pratique sportive** (et tout KPI pertinent). La note cite PowerBI ; le choix retenu est Superset (voir `03-architecture-et-stack.md`).

## Contraintes

- Code sur un **repo GitHub** avec un **README détaillé**.
- Intégrité et protection des données (données RH sensibles).
- Liberté de choix technologique.
