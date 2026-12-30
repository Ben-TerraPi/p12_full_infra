# Rapport de validation : phase 5, notification Slack des activités

**Projet** : POC Avantages Sportifs (Sport Data Solution)
**Date** : 2 décembre 2026
**Statut** : validée, avec le lancement par Kestra reporté à la phase 6

## 1. Objectif

Annoncer automatiquement chaque nouvelle activité sportive dans le canal Slack de l'entreprise, avec un message encourageant du type de ceux de la note de cadrage, sans jamais annoncer deux fois la même activité.

## 2. Livrables

| Livrable | Rôle |
|---|---|
| `notifier/send_slack.py` | Lit les activités non annoncées, écrit le message, l'envoie par webhook Slack, puis marque l'activité comme annoncée |
| `SLACK_WEBHOOK_URL` (fichier `.env`) | Adresse du webhook du canal (secret, non versionné) |

Commandes :

```
python -m notifier.send_slack --dry-run     # affiche les messages sans envoyer ni marquer
python -m notifier.send_slack               # envoie (plafond de 20 par exécution, option --max)
```

## 3. Résultats mesurés

Validation en local avec le vrai webhook :

| Étape | Résultat |
|---|---|
| Exécution sans activité à annoncer | `0 envoyés, 0 échec, 0 restant` : comportement attendu, car l'historique est déjà marqué comme annoncé |
| Activité de démonstration insérée en mode `live` | Activité 3300, salarié 18941, course à pied, 10,8 km, 46 min, avec commentaire |
| `--dry-run` | Message affiché, rien d'envoyé ni marqué |
| Envoi réel | `1 envoyé, 0 échec, 0 restant à annoncer` |
| Réception dans Slack | **Message reçu dans le canal** : « Bravo [prénom nom] ! Tu viens de courir 10,8 km en 46 min ! Quelle énergie ! ("Reprise du sport :)") » |

## 4. Contrôles réalisés

Tests exécutés sur l'environnement de test avec un faux serveur Slack :

| Scénario | Résultat |
|---|---|
| 4 activités de types variés (course, randonnée, judo, équitation) | 4 messages reçus, chacun marqué envoyé avec l'heure d'envoi |
| Rejeu après envoi | Aucun nouveau message |
| Panne de Slack (HTTP 500) | Aucun marquage, code de sortie 1, puis reprise correcte à l'exécution suivante |
| Webhook révoqué (HTTP 404) | Arrêt net avec un message explicite, aucun marquage |
| Plafond `--max 2` sur 3 activités | 2 envoyées, 1 reprise à l'exécution suivante |
| Deux exécutions simultanées sur 6 activités | 6 messages reçus, tous distincts : aucun doublon |
| Salarié absent du fichier RH | Message envoyé avec « Un collègue » à la place du nom |

Contrôle de sécurité : les noms servent uniquement à écrire le message ; ils ne sont ni stockés ni écrits dans les journaux (seule l'option `--dry-run` les affiche dans le terminal).

## 5. Décisions et hypothèses

- **Seules les activités `live` sont annoncées** : l'historique de 3 299 activités est créé déjà marqué comme annoncé, pour ne pas inonder le canal.
- **Une transaction par activité** : la ligne est verrouillée (`SKIP LOCKED`), le message envoyé, puis l'activité marquée. Deux exécutions simultanées ne peuvent pas envoyer la même activité.
- **Garantie « au moins une fois »** : si le programme plante entre l'envoi et le marquage, un doublon est possible. Pour un canal d'émulation, c'est acceptable.
- **Messages variés** : plusieurs formulations par type d'activité (course, randonnée, natation, triathlon, modèle générique pour les autres sports), choisies avec l'identifiant de l'activité, donc reproductibles.
- **Pause d'une seconde entre messages** et **plafond de 20 envois** par exécution : les webhooks Slack acceptent environ un message par seconde.
- **Code de sortie 1 en cas d'échec** : l'orchestrateur peut ainsi détecter l'échec de la tâche.
- **Lancement par Kestra** : choix d'un script Python lancé par Kestra ; le flow sera construit en phase 6, avec celui des autres scripts, car ils partagent le même mécanisme d'exécution.

## 6. Limites et points ouverts

| Point | Détail | Action |
|---|---|---|
| Délai d'annonce | Avec un lancement périodique par Kestra, l'annonce n'est pas instantanée | Choisir la fréquence en phase 6 ; pour de l'instantané, écoute des notifications PostgreSQL (`LISTEN/NOTIFY`) |
| Doublon possible en cas de plantage | Garantie « au moins une fois » | Acceptable pour le POC ; à mentionner |
| Données personnelles | Le nom apparaît dans le message Slack, comme dans les exemples de la note | Sur de vraies données, recueillir le consentement des salariés |
| Secret du webhook | Quiconque connaît l'adresse peut publier dans le canal | Garder `SLACK_WEBHOOK_URL` dans `.env` (non versionné), la régénérer si elle fuite |
| Ligne `live` de test | L'activité 3300 est restée en base | Supprimer les lignes `live` avant la phase suivante et avant la soutenance |

## 7. Lien avec les questions de l'évaluateur

| Question | Éléments à mettre en avant |
|---|---|
| Qualité des flux de données | Aucun doublon grâce au verrouillage et au marquage, reprise automatique après une panne, échec visible par le code de sortie |
| Choix face aux défis techniques | Limites de débit de Slack (pause, plafond), webhook révoqué détecté sans boucle d'erreurs, exécutions simultanées sans conflit |
| Scalabilité | Traitement par lots plafonnés aujourd'hui ; en cible, flux en continu (Pub/Sub, ou Debezium avec Redpanda comme dans l'exemple de la note) |
| Pertinence des outils | Script Python sans dépendance supplémentaire, orchestré par Kestra, webhook Slack sans application à héberger |

## 8. Prochaine phase

Phase 6 : orchestration avec Kestra (flows pour l'ingestion, le calcul des trajets, la génération, dbt et le notifieur, avec un flow de changement de paramètre pour la démonstration) et suivi du pipeline (volumétrie et état d'exécution dans Grafana).
