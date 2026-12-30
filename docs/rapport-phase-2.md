# Rapport de validation : phase 2, validation des déplacements (Google Maps)

**Projet** : POC Avantages Sportifs (Sport Data Solution)
**Date** : 26 novembre 2026
**Statut** : validée, avec un point à confirmer (facturation GCP)

## 1. Objectif

Vérifier que le mode de déplacement déclaré par chaque salarié est plausible, en comparant la distance domicile-travail calculée par Google Maps aux seuils de la note de cadrage :

| Mode déclaré | Seuil |
|---|---|
| Marche/running | 15 km |
| Vélo/Trottinette/Autres | 25 km |

Adresse de l'entreprise : 1362 Av. des Platanes, 34970 Lattes.

## 2. Livrables

| Livrable | Rôle |
|---|---|
| `ingestion/calcul_routes.py` | Calcule les distances manquantes via la Routes API, puis valide chaque déclaration |
| `raw.route_cache` | Un appel conservé par adresse, destination et mode (dans `raw`, car il contient des adresses) |
| `clean.fact_trajet_valide` | Un statut par salarié, sans donnée personnelle |
| `clean.rejets` | Trajets incohérents (erreur) et non vérifiables (avertissement), sans reprendre l'adresse |

## 3. Résultats mesurés

| Indicateur | Valeur |
|---|---|
| Salariés traités | 161 |
| Non concernés (voiture, transports en commun) | 93 |
| Trajets vérifiés | 68 (54 à vélo ou trottinette, 14 à pied) |
| Appels API réussis / échecs | 68 / 0 |
| Statuts : valide / incohérent / non vérifiable | 68 / 0 / 0 |

Distances calculées :

| Mode | Trajets | Minimum | Moyenne | Maximum | Seuil |
|---|---|---|---|---|---|
| Vélo/Trottinette/Autres | 54 | 1,5 km | 8,4 km | 19,9 km | 25 km |
| Marche/running | 14 | 0,3 km | 2,1 km | 4,1 km | 15 km |

## 4. Contrôles réalisés

- `--dry-run` : 68 appels annoncés, aucune écriture en base.
- Exécution réelle : 68 appels réussis, 0 échec.
- Seuils en vigueur vérifiés dans `clean.config_parametres` (15 et 25 km, effectifs depuis 2000-01-01).
- Absence de faux négatif : les 4 salariés domiciliés dans le Gard déclarent tous la voiture, donc aucun n'avait à être contrôlé.
- Absence de donnée personnelle dans `clean` (ni adresse, ni nom).

Requêtes de vérification utilisées :

```sql
select statut, count(*) from clean.fact_trajet_valide group by 1;

select mode_google_maps, count(*), round(min(distance_km),1) as min_km,
       round(avg(distance_km),1) as moy_km, round(max(distance_km),1) as max_km,
       max(seuil_km) as seuil
from clean.fact_trajet_valide where statut <> 'non_concerne' group by 1;

select cle, valeur, date_effet from clean.config_parametres where cle like 'seuil%';
```

## 5. Décisions et hypothèses

- **Une seule API** : Routes API, avec les adresses en texte. La Geocoding API n'est pas nécessaire.
- **Cache dans `raw`** : les adresses sont des données personnelles ; `clean` n'en contient aucune.
- **Seuils paramétrables** : lus dans `clean.config_parametres`. Un changement de seuil recalcule les statuts sans nouvel appel.
- **Règle de statut** : « valide » si distance ≤ seuil, sinon « incohérent » ; « non vérifiable » si la distance n'a pas pu être obtenue.
- **Destination dans la clé du cache** : un changement d'adresse de l'entreprise invalide proprement les distances.
- **Garde-fous de coût** : `--dry-run` et `--max-calls` (300 par défaut).

## 6. Limites et points ouverts

| Point | Détail | Action |
|---|---|---|
| Seuil à pied très large | Le trajet à pied le plus long est de 4,1 km pour un seuil de 15 km : la règle détecterait très peu d'erreurs | La note autorise à faire évoluer la règle selon les résultats : à présenter comme conclusion du POC |
| Aucune erreur dans le jeu fourni | Les données sont cohérentes | Provoquer des cas pour la démo en abaissant un seuil dans `clean.config_parametres`, puis relancer le script |
| Coût réel non vérifié | Volume très inférieur au quota gratuit, mais non confirmé côté facturation | Vérifier dans la console GCP (*Facturation, Rapports*) que le coût est de 0 € |
| 18 adresses approximatives | Toutes valides ; la plus éloignée est à 19,9 km pour un seuil de 25 km | Une imprécision de quelques kilomètres ne change pas le statut |

## 7. Lien avec les questions de l'évaluateur

| Question | Éléments à mettre en avant |
|---|---|
| Qualité des flux de données | Règle métier testée sur chaque salarié, rejets tracés et sans donnée personnelle |
| Choix face aux défis techniques | Cache pour limiter appels et coût, rejeu sans doublon, garde-fou `--max-calls` |
| Scalabilité | Le coût croît avec le nombre d'adresses nouvelles, pas avec chaque exécution |
| Pertinence des outils | Routes API seule, restriction de la clé à cette API, quota gratuit largement suffisant |

## 8. Prochaine phase

Phase 3 : génération des activités sportives simulées (12 mois glissants) dans `clean.fact_activite`, avec un mode « live » pour ajouter une course en démonstration.
