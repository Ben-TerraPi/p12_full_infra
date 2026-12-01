# 02 - Données et qualité

## Fichiers sources (non versionnés)

Les deux fichiers xlsx contiennent des données RH sensibles : ils vont dans `data/raw/` **ignoré par Git** (`.gitignore`). Un jeu d'exemple anonymisé peut être versionné dans `data/sample/`.

### `Données_RH.xlsx` (161 lignes, feuille « Feuille 1 »)

| Colonne source | Colonne cible (snake_case) | Type | Remarque |
|---|---|---|---|
| ID salarié | `id_salarie` | entier | Clé unique, sans doublon |
| Nom | `nom` | texte | Donnée personnelle |
| Prénom | `prenom` | texte | Donnée personnelle |
| Date de naissance | `date_naissance` | date | Donnée personnelle |
| BU | `bu` | texte | Finance 42, Support 35, Ventes 33, R&D 26, Marketing 25 |
| Date d'embauche | `date_embauche` | date | De 2020-03-31 à 2025-03-24 |
| Salaire brut | `salaire_brut` | entier | Annuel, de 25 570 à 74 990 (moyenne ≈ 50 400) |
| Type de contrat | `type_contrat` | texte | CDI 149, CDD 12 |
| Nombre de jours de CP | `jours_cp` | entier | De 25 à 29 |
| Adresse du domicile | `adresse_domicile` | texte | Voir anomalies ; donnée personnelle |
| Moyen de déplacement | `moyen_deplacement` | texte | 4 valeurs, voir ci-dessous |

Valeurs de `moyen_deplacement` : `véhicule thermique/électrique` (73), `Vélo/Trottinette/Autres` (54), `Transports en commun` (20), `Marche/running` (14).

### `Données_Sportive.xlsx` (161 lignes)

| Colonne source | Colonne cible | Remarque |
|---|---|---|
| ID salarié | `id_salarie` | Correspondance 1 pour 1 avec le fichier RH |
| Pratique d'un sport | `sport_declare` | 95 renseignés, **66 vides** (pas de sport déclaré) |

Sports déclarés : Runing 18 (faute de frappe), Randonnée 16, Tennis 11, Natation 8, Football 6, Rugby 6, Badminton 5, Voile 5, Judo 4, Boxe 4, Escalade 3, Triathlon 3, Équitation 2, Tennis de table 2, Basketball 2.

## Constats de profilage

- Aucun doublon d'ID, aucune valeur manquante dans le fichier RH, aucun ID orphelin entre les deux fichiers.
- Aucune date d'embauche dans le futur ; âge minimum à l'embauche 18,7 ans.
- Le sport déclaré est indépendant du moyen de déplacement (un salarié venant en voiture peut être sportif).
- **Éligibilité prime d'après le déclaratif seul** : 68 salariés (`Marche/running` + `Vélo/Trottinette/Autres`), soit environ 172 000 € à 5 % pour une masse salariale d'environ 8,1 M€. Ce chiffre diminuera après validation par distance.

## Anomalies à traiter

| Anomalie | Exemples | Traitement |
|---|---|---|
| 19 adresses avec anomalie (dont 18 approximatives) | « Av. de La Mer, 34470 Pérols » (numéro manquant) ; « Av. de la Mer, Montpellier » (code postal manquant) ; « 455 route de mendes 34000 Montpellier » (virgule absente) ; « 199-97 Av. du Pichagret, ... » (numéro suspect), « Rue du N » (nom de rue tronqué) | Fait en phase 1 (`ingestion/clean_data.py`) : format « n° rue, CP ville », abréviations développées (Av., Pl., Bd, Ctre), indicateur `adresse_approximative`, avertissement dans `clean.rejets` sans reprendre l'adresse |
| 5 adresses dans le Gard (codes postaux 30xxx : Nîmes, Vauvert, Codognan) | « 100 Av. de la Gare, 30900 Nîmes » | Cas naturels pour montrer le rejet de la règle 15 km / 25 km si le mode déclaré est sportif |
| Faute de frappe « Runing » | 18 salariés | Table `clean.ref_sport` : « Runing » vers « Course à pied » |
| Libellés de sport différents des types d'activité | « Tennis », « Judo », ... | `clean.ref_sport` avec colonnes `sport_declare`, `type_activite`, `avec_distance` |

## Modèle de données (proposition)

Trois schémas PostgreSQL : `raw` → `clean` → `marts`.

| Schéma | Rôle | Accès |
|---|---|---|
| `raw` | Copie brute des xlsx, **seul endroit avec les données personnelles** | `pipeline_rw` uniquement |
| `clean` | Paramètres, référentiels, données nettoyées, rejets de qualité | `pipeline_rw` uniquement |
| `marts` | Résultats prêts à lire (éligibilités, coûts, qualité, suivi du pipeline) | `pipeline_rw` écrit, `reporting_ro` lit |

### `raw`
- `rh_salaries`, `sport_declare` : copie des xlsx, avec `charge_le` (horodatage d'ingestion).
- `adresses_salaries(id_salarie, adresse_normalisee, adresse_approximative, anomalies)` : adresses prêtes pour le géocodage (donnée personnelle, donc dans `raw`).

### `clean`
- **Paramètres** : `config_parametres(cle, valeur, date_effet)` avec `taux_prime = 0.05`, `seuil_marche_running_km = 15`, `seuil_velo_trottinette_km = 25`, `min_activites_bien_etre = 15`, `jours_bien_etre = 5`, `adresse_entreprise`. Hypothèse à valider pour valoriser une journée : `jours_travailles_par_an = 218` (coût d'une journée = `salaire_brut / jours_travailles_par_an`).
- **Référentiels** :
  - `ref_sport(sport_declare, type_activite, avec_distance)`.
  - `ref_mode_deplacement(moyen_deplacement, eligible_prime, mode_google_maps, seuil_param)` : par exemple `Marche/running` → `walking`, `Vélo/Trottinette/Autres` → `bicycling`.
- **Données nettoyées** :
  - `dim_salarie(id_salarie, bu, salaire_brut, type_contrat, date_embauche, moyen_deplacement, sport)` (`sport` = type d'activité normalisé, vide si aucun sport déclaré) : sans nom, prénom, naissance ni adresse.
  - `fact_activite(id, id_salarie, date_debut, date_fin, duree_s, type_activite, distance_m, commentaire, slack_envoye, slack_envoye_le)`.
  - `geocode_cache(adresse_normalisee, mode, lat, lng, distance_m, duree_s, appele_le)`.
  - `fact_trajet_valide(id_salarie, moyen_deplacement, distance_km, seuil_km, statut, adresse_approximative)` avec `statut` dans {`valide`, `incoherent`, `non_verifiable`, `non_concerne`}.
- **Qualité** : `rejets(etape, table_source, cle, regle, severite, detail, detecte_le)` (`severite` : `erreur` ou `avertissement` ; `detail` ne contient jamais de donnée personnelle) et `resultats_tests(test, statut, nb_lignes, execute_le)`.

### `marts`
- `eligibilite_prime(id_salarie, eligible, montant_prime)` : éligible si mode sportif déclaré **et** trajet valide (hypothèse à confirmer, voir `05-plan-de-travail.md`).
- `eligibilite_bien_etre(id_salarie, nb_activites_12m, eligible, jours_accordes, cout_jours)`.
- `kpi_cout`, `kpi_pratique_sportive` : coûts et pratique par BU et au global.
- `qualite_rejets`, `qualite_tests` : vues sur `clean.rejets` et `clean.resultats_tests` pour Superset.
- `suivi_pipeline(execution, etape, statut, lignes_traitees, duree_s, execute_le)` : alimenté par les flows, lu par Grafana.

## Génération des activités : cadrage

- Fenêtre : 12 mois glissants jusqu'à la date du jour (paramètre `--end-date`), graine fixe (`--seed`).
- Population : les 95 salariés avec un sport déclaré. Fréquence très variable (environ 5 à 80 activités par an) pour que certains passent le seuil de 15 et d'autres non, avec une saisonnalité légère. Objectif : **plusieurs milliers de lignes**.
- Distance et durée plausibles par sport (ordres de grandeur à ajuster) ; `distance_m` **vide** pour les sports sans distance pertinente (escalade, boxe, judo, ...).
- Commentaire présent sur environ 10 à 20 % des activités.
- Un mode « live » insère de nouvelles activités une par une (démo Slack).

## Règles de tests de qualité (à implémenter)

| Niveau | Règle |
|---|---|
| Source RH | `id_salarie` unique et non nul ; `salaire_brut > 0` ; `date_embauche <= aujourd'hui` ; `moyen_deplacement` dans la liste connue |
| Source sport | tout `id_salarie` existe dans le RH ; sport dans `ref_sport` après normalisation |
| Adresses | format attendu, sinon avertissement `adresse_approximative` |
| Activités | `distance_m >= 0` ou nulle ; `date_fin > date_debut` ; dates dans la fenêtre et non futures ; `id_salarie` connu ; pas de doublon sur (`id_salarie`, `date_debut`, `type_activite`) |
| Trajets | distance calculée non nulle ; écart au seuil (règle 15 / 25 km) ; statut renseigné |
| Fraîcheur et volumétrie | nombre de lignes attendu par exécution, écarts anormaux signalés |
