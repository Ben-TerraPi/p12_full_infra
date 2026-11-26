"""Phase 2 : distance domicile-travail via la Routes API de Google Maps, puis validation des
déclarations de déplacement (règle des seuils en km de clean.config_parametres).

Usage (depuis la racine du dépôt, venv activé) :
    python -m ingestion.calcul_routes --dry-run      # combien d'appels seraient nécessaires ?
    python -m ingestion.calcul_routes                 # calcule les distances manquantes et valide

Principes :
- Un appel API par (adresse, destination, mode) : le résultat est conservé dans raw.route_cache
  (contient des adresses, donc dans raw). Un rejeu ne rappelle jamais l'API pour une paire connue.
- clean.fact_trajet_valide est reconstruit à chaque lancement à partir du cache et des paramètres :
  changer un seuil ou le mode d'un salarié ne coûte aucun appel.
- Aucune adresse n'est affichée ni écrite hors de raw. La clé API est envoyée en en-tête, jamais dans l'URL.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

from ingestion import config_db as db

ROOT = Path(__file__).resolve().parents[1]
API_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
TRAVEL_MODES = {"walking": "WALK", "bicycling": "BICYCLE"}  # valeurs de clean.ref_mode_deplacement
RETRIES = 3

DDL = """
CREATE TABLE IF NOT EXISTS raw.route_cache (
    adresse_normalisee text NOT NULL,
    destination        text NOT NULL,
    mode               text NOT NULL,
    distance_m         integer,
    duree_s            integer,
    statut_api         text NOT NULL,   -- ok | aucun_itineraire | adresse_introuvable
    appele_le          timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (adresse_normalisee, destination, mode)
);

CREATE TABLE IF NOT EXISTS clean.fact_trajet_valide (
    id_salarie            integer PRIMARY KEY,
    moyen_deplacement     text,
    mode_google_maps      text,
    distance_km           numeric(8, 2),
    seuil_km              numeric(8, 2),
    statut                text NOT NULL
        CHECK (statut IN ('valide', 'incoherent', 'non_verifiable', 'non_concerne')),
    adresse_approximative boolean,
    calcule_le            timestamptz NOT NULL DEFAULT now()
);
"""

# Paramètres en vigueur aujourd'hui (dernière date d'effet <= aujourd'hui pour chaque clé).
CURRENT_PARAMS = """
SELECT DISTINCT ON (cle) cle, valeur
FROM clean.config_parametres
WHERE date_effet <= current_date
ORDER BY cle, date_effet DESC
"""

MISSING_ROUTES = """
SELECT DISTINCT a.adresse_normalisee, m.mode_google_maps
FROM clean.dim_salarie d
JOIN clean.ref_mode_deplacement m USING (moyen_deplacement)
JOIN raw.adresses_salaries a ON a.id_salarie = d.id_salarie
LEFT JOIN raw.route_cache rc
       ON rc.adresse_normalisee = a.adresse_normalisee
      AND rc.destination = %(destination)s
      AND rc.mode = m.mode_google_maps
WHERE m.mode_google_maps IS NOT NULL AND rc.adresse_normalisee IS NULL
ORDER BY 1, 2
"""

BUILD_TRAJETS = """
TRUNCATE clean.fact_trajet_valide;

INSERT INTO clean.fact_trajet_valide
    (id_salarie, moyen_deplacement, mode_google_maps, distance_km, seuil_km, statut,
     adresse_approximative)
WITH params AS (
    SELECT DISTINCT ON (cle) cle, valeur
    FROM clean.config_parametres
    WHERE date_effet <= current_date
    ORDER BY cle, date_effet DESC
)
SELECT d.id_salarie,
       d.moyen_deplacement,
       m.mode_google_maps,
       round(rc.distance_m / 1000.0, 2),
       p.valeur::numeric,
       CASE
           WHEN NOT m.eligible_prime THEN 'non_concerne'
           WHEN rc.distance_m IS NULL OR p.valeur IS NULL THEN 'non_verifiable'
           WHEN rc.distance_m / 1000.0 <= p.valeur::numeric THEN 'valide'
           ELSE 'incoherent'
       END,
       a.adresse_approximative
FROM clean.dim_salarie d
JOIN clean.ref_mode_deplacement m USING (moyen_deplacement)
LEFT JOIN raw.adresses_salaries a ON a.id_salarie = d.id_salarie
LEFT JOIN params dest ON dest.cle = 'adresse_entreprise'
LEFT JOIN raw.route_cache rc
       ON rc.adresse_normalisee = a.adresse_normalisee
      AND rc.destination = dest.valeur
      AND rc.mode = m.mode_google_maps
LEFT JOIN params p ON p.cle = m.seuil_param;

DELETE FROM clean.rejets WHERE etape = 'trajets';

INSERT INTO clean.rejets (etape, table_source, cle, regle, severite, detail)
SELECT 'trajets', 'clean.fact_trajet_valide', id_salarie::text, 'trajet_coherent', 'erreur',
       format('distance de %s km supérieure au seuil de %s km (mode %s)',
              distance_km, seuil_km, mode_google_maps)
FROM clean.fact_trajet_valide WHERE statut = 'incoherent'
UNION ALL
SELECT 'trajets', 'clean.fact_trajet_valide', id_salarie::text, 'distance_verifiable',
       'avertissement', 'distance non calculée (adresse introuvable, aucun itinéraire ou appel non fait)'
FROM clean.fact_trajet_valide WHERE statut = 'non_verifiable';
"""


def call_routes_api(api_key: str, origin: str, destination: str, mode: str):
    """Interroge la Routes API. Renvoie (statut_api, distance_m, duree_s), ou None en cas d'échec
    temporaire (rien n'est alors mis en cache). Arrête le programme si la clé est refusée."""
    body = json.dumps(
        {
            "origin": {"address": origin},
            "destination": {"address": destination},
            "travelMode": TRAVEL_MODES[mode],
            "units": "METRIC",
            "regionCode": "FR",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": "routes.distanceMeters,routes.duration",
        },
    )
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                routes = json.load(response).get("routes", [])
            if not routes:
                return "aucun_itineraire", None, None
            route = routes[0]
            return "ok", int(route["distanceMeters"]), int(route["duration"].rstrip("s"))
        except urllib.error.HTTPError as err:
            message = err.read().decode("utf-8", "replace")[:300]
            if err.code in (401, 403):
                sys.exit(
                    f"Erreur d'autorisation Google Routes API (HTTP {err.code}).\n"
                    f"Vérifie le projet Google Cloud, Routes API, les restrictions "
                    f"de la clé et la facturation.\n\n"
                    f"Détail Google :\n{message}"
                )
            if err.code == 404:
                return "adresse_introuvable", None, None
            if err.code in (429, 500, 502, 503, 504) and attempt < RETRIES - 1:
                time.sleep(2**attempt)
                continue
            print(f"  Échec HTTP {err.code} : {message}", file=sys.stderr)
            return None
        except (urllib.error.URLError, TimeoutError) as err:
            if attempt < RETRIES - 1:
                time.sleep(2**attempt)
                continue
            print(f"  Échec réseau : {err}", file=sys.stderr)
            return None
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="compte les appels sans les faire")
    parser.add_argument("--max-calls", type=int, default=300, help="garde-fou de coût (défaut : 300)")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    api_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not api_key and not args.dry_run:
        sys.exit("GOOGLE_MAPS_API_KEY est vide dans .env")

    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(DDL)
        cur.execute(CURRENT_PARAMS)
        params = dict(cur.fetchall())
        destination = params.get("adresse_entreprise")
        if not destination:
            sys.exit("Paramètre adresse_entreprise absent de clean.config_parametres")

        cur.execute(MISSING_ROUTES, {"destination": destination})
        todo = cur.fetchall()
        print(f"Appels API nécessaires (paires adresse/mode absentes du cache) : {len(todo)}")

        if args.dry_run:
            return
        if len(todo) > args.max_calls:
            sys.exit(f"{len(todo)} appels > --max-calls {args.max_calls} : relance avec une valeur plus haute.")

        done = failed = 0
        for origin, mode in todo:
            result = call_routes_api(api_key, origin, destination, mode)
            if result is None:
                failed += 1
                continue
            statut_api, distance_m, duree_s = result
            cur.execute(
                "INSERT INTO raw.route_cache "
                "(adresse_normalisee, destination, mode, distance_m, duree_s, statut_api) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (adresse_normalisee, destination, mode) DO UPDATE SET "
                "distance_m = EXCLUDED.distance_m, duree_s = EXCLUDED.duree_s, "
                "statut_api = EXCLUDED.statut_api, appele_le = now()",
                (origin, destination, mode, distance_m, duree_s, statut_api),
            )
            conn.commit()  # progression conservée si le script est interrompu
            done += 1
            time.sleep(0.1)

        cur.execute(BUILD_TRAJETS)
        cur.execute(
            "SELECT statut, count(*) FROM clean.fact_trajet_valide GROUP BY 1 ORDER BY 1"
        )
        summary = cur.fetchall()

    print(f"Appels réussis : {done} | échecs temporaires (à relancer) : {failed}")
    print("clean.fact_trajet_valide :")
    for statut, n in summary:
        print(f"  {statut} : {n}")


if __name__ == "__main__":
    main()
