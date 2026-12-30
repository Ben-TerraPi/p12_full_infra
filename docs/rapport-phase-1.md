# Rapport de validation : phase 1, chargement des sources et référentiels

**Projet** : POC Avantages Sportifs (Sport Data Solution)
**Date** : 26 novembre 2026
**Statut** : validée, avec une vérification à confirmer (voir section 6)

## 1. Objectif

Charger les deux fichiers sources dans PostgreSQL, préparer les paramètres et les référentiels métier, construire une table salariés sans donnée personnelle, et repérer les anomalies de qualité dès l'entrée des données.

## 2. Livrables

| Livrable | Rôle |
|---|---|
| `ingestion/load_data.py` | Charge les xlsx, remplit les référentiels, construit `clean.dim_salarie`, enregistre les anomalies |
| `ingestion/clean_data.py` | Normalise les adresses (format « n° rue, CP ville », abréviations, anomalies) |
| `ingestion/config_db.py` | Connexion PostgreSQL avec le rôle `pipeline_rw`, partagée par les scripts |
| `ingestion/schema.sql` | Création des tables (sans effet si elles existent déjà) |
| `raw.rh_salaries`, `raw.sport_declare` | Copie brute des deux fichiers (seul endroit avec les données personnelles) |
| `raw.adresses_salaries` | Adresses normalisées pour le géocodage, avec indicateur d'approximation |
| `clean.config_parametres` | Paramètres métier datés (taux, seuils, nombre d'activités, nombre de jours, adresse de l'entreprise) |
| `clean.ref_sport`, `clean.ref_mode_deplacement` | Référentiels : sports vers types d'activité, modes de déplacement vers mode Google Maps et seuil |
| `clean.dim_salarie` | Table salariés sans nom, prénom, date de naissance ni adresse |
| `clean.rejets` | Anomalies détectées, avec sévérité, sans donnée personnelle |

## 3. Résultats mesurés

| Indicateur | Valeur |
|---|---|
| Salariés chargés (RH) | 161 |
| Lignes du fichier sportif | 161 (95 avec un sport, 66 sans) |
| Salariés dans `clean.dim_salarie` | 161, dont 95 avec un sport |
| Adresses avec anomalie | 19 (dont 18 approximatives) |
| Paramètres métier initialisés | 7 |
| Sports référencés | 16 libellés (15 sports + l'alias « Course à pied » pour la faute « Runing ») |
| Modes de déplacement référencés | 4 |

Anomalies d'adresses détectées (une adresse peut cumuler plusieurs anomalies) :

| Anomalie | Nombre |
|---|---|
| Numéro de rue manquant | 15 |
| Nom de rue tronqué (« Rue du N ») | 3 |
| Code postal manquant | 1 |
| Numéro suspect (« 199-97 ») | 1 |
| Virgule absente (corrigée automatiquement) | 1 |

Premier ordre de grandeur financier, d'après le déclaratif seul : **68 salariés éligibles à la prime** (marche/running et vélo/trottinette/autres), soit environ **172 500 €** à 5 %, pour une masse salariale de 8,12 M€ (environ 2,1 %). La phase 2 a ensuite confirmé que les 68 déclarations sont valides.

## 4. Contrôles réalisés

- Profilage préalable des fichiers : aucun doublon d'ID, aucune valeur manquante côté RH, aucun ID orphelin entre les deux fichiers, dates cohérentes.
- Normalisation testée sur les 161 adresses.
- Chargement rejoué deux fois sur une base de test : résultats identiques, aucun doublon.
- Contrôle d'accès : le rôle de restitution (`reporting_ro`) n'a accès ni à `raw` ni à `clean`.
- Aucune colonne de donnée personnelle (nom, prénom, naissance, adresse) dans le schéma `clean` (vérifié par requête sur `information_schema`).
- `clean.rejets` ne contient jamais d'adresse : seul le type d'anomalie est enregistré.

Contrôles appliqués à chaque chargement et enregistrés dans `clean.rejets` : salaire positif, embauche non future, mode de déplacement connu, salarié du fichier sportif présent dans le RH et inversement, sport connu, adresse complète.

## 5. Décisions et hypothèses

- **Trois schémas** : `raw` (brut et personnel), `clean` (paramètres, référentiels, données nettoyées, rejets), `marts` (résultats, créé mais pas encore alimenté).
- **Chargement rejouable** : les tables `raw` sont vidées puis rechargées dans une seule transaction (tout ou rien).
- **Paramètres jamais écrasés** : un rejeu n'écrit pas par-dessus une valeur modifiée, ce qui permettra la démo du changement de taux.
- **Clé primaire sur l'ID salarié** : un doublon dans les sources fait échouer le chargement au lieu d'être ignoré.
- **Faute de frappe « Runing »** : conservée comme libellé source et rattachée à « Course à pied » dans le référentiel.
- **Distance pertinente par sport** : course à pied, randonnée, natation et triathlon ont une distance ; les autres sports n'en ont pas (champ vide).
- **Adresses approximatives** : celles dont le numéro, le code postal ou le nom de rue est incomplet ou douteux sont signalées sans être « corrigées » à l'aveugle.
- **Jours travaillés par an** : 218, hypothèse provisoire pour valoriser une journée bien-être (voir questions ouvertes).

## 6. Limites et points ouverts

| Point | Détail | Action |
|---|---|---|
| Anomalie « NaN » corrigée | Une première version chargeait les 66 cellules vides du fichier sportif comme le texte « NaN », ce qui produisait 66 erreurs `sport_connu` | Après correction, la sortie ne doit plus contenir que 19 avertissements d'adresses. À confirmer : `select count(*) from raw.sport_declare where sport_declare = 'NaN'` doit renvoyer 0 |
| Rechargement complet | Pas d'historique des versions des fichiers sources | Acceptable pour un POC ; à mentionner comme limite |
| Normalisation par règles | Les noms de rue tronqués sont signalés, pas corrigés | Le calcul de distance de la phase 2 a montré que cela n'a pas d'impact sur les statuts |
| Hypothèse des 218 jours | Base de valorisation d'une journée bien-être | À valider (question ouverte du plan de travail) |
| Salariés sans sport (66) | Aucune activité ne sera générée pour eux, donc non éligibles aux journées bien-être | À confirmer (question ouverte du plan de travail) |

## 7. Lien avec les questions de l'évaluateur

| Question | Éléments à mettre en avant |
|---|---|
| Qualité des flux de données | Contrôles à l'entrée, rejets tracés avec sévérité, adresses douteuses signalées |
| Choix face aux défis techniques | Données RH sensibles confinées dans `raw`, rôles à droits limités, chargement rejouable et transactionnel |
| Pertinence des outils | PostgreSQL pour l'intégrité et les droits, scripts Python simples et lisibles |
| Scalabilité | Chargement par lots avec transaction unique ; pour un volume supérieur, passage à `COPY` et à des chargements incrémentaux |

## 8. Prochaine phase

Phase 2 : validation des déplacements avec Google Maps (réalisée, voir `rapport-phase-2.md`).
