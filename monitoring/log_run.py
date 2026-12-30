"""Phase 6 : suivi du pipeline. Enregistre l'état d'une exécution Kestra (réussie ou en échec) et la
volumétrie des tables dans marts.suivi_pipeline, lue par Grafana. Alerte Slack en cas d'échec.

Usage (appelé par les flows Kestra, voir kestra/flows) :
    python3 -m monitoring.log_run --flow pipeline_complet --execution <id> --state SUCCESS --start <date ISO>
    python3 -m monitoring.log_run --flow notifier_slack --execution <id> --state FAILED
    python3 -m monitoring.log_run --flow notifier_slack --execution <id> --state SUCCESS --quiet-success

- Alerte Slack uniquement au passage en échec (pas à chaque échec répété du même flow), et un message
  de rétablissement quand le flow refonctionne.
- --quiet-success : n'enregistre un succès que s'il suit un échec (ou une première exécution), pour les
  flows qui tournent toutes les minutes et rempliraient la table pour rien.
- Le suivi ne doit jamais faire échouer un flow : toute erreur d'alerte est affichée puis ignorée.
"""

import argparse
import json
import os
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from ingestion import config_db as db

ROOT = Path(__file__).resolve().parents[1]
KESTRA_URL = "http://localhost:8080/ui/main/executions"

DDL = """
CREATE TABLE IF NOT EXISTS marts.suivi_pipeline (
    id_suivi           bigserial PRIMARY KEY,
    enregistre_le      timestamptz NOT NULL DEFAULT now(),
    flow               text NOT NULL,
    execution_id       text,
    statut             text NOT NULL CHECK (statut IN ('SUCCESS', 'FAILED')),
    duree_s            numeric(10, 1),
    nb_salaries        integer,
    nb_activites       integer,
    nb_activites_live  integer,
    nb_trajets_verifies integer,
    nb_rejets          integer,
    nb_a_annoncer      integer
)
"""

VOLUMES = """
SELECT (SELECT count(*) FROM clean.dim_salarie),
       (SELECT count(*) FROM clean.fact_activite),
       (SELECT count(*) FROM clean.fact_activite WHERE source = 'live'),
       (SELECT count(*) FROM clean.fact_trajet_valide WHERE statut <> 'non_concerne'),
       (SELECT count(*) FROM clean.rejets),
       (SELECT count(*) FROM clean.fact_activite WHERE NOT slack_envoye)
"""


def duration_seconds(start: str | None) -> float | None:
    """Durée écoulée depuis la date de début fournie par Kestra (format ISO, par exemple ...Z)."""
    if not start:
        return None
    try:
        began = datetime.fromisoformat(start.strip().replace("Z", "+00:00"))
        if began.tzinfo is None:
            began = began.replace(tzinfo=UTC)
        return round((datetime.now(UTC) - began).total_seconds(), 1)
    except ValueError:
        return None


def alert_slack(text: str) -> None:
    webhook_url = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    if not webhook_url:
        print("Alerte non envoyée : SLACK_WEBHOOK_URL est vide")
        return
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps({"text": text}).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(request, timeout=15).close()
    except OSError as err:  # URLError, HTTPError et délais d'attente
        print(f"Alerte non envoyée : {err}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--flow", required=True)
    parser.add_argument("--execution", default=None)
    parser.add_argument("--state", required=True, choices=["SUCCESS", "FAILED"])
    parser.add_argument("--start", default=None, help="date de début de l'exécution (ISO)")
    parser.add_argument("--namespace", default="sport_poc")
    parser.add_argument("--quiet-success", action="store_true")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(DDL)
        cur.execute(
            "SELECT statut FROM marts.suivi_pipeline WHERE flow = %s ORDER BY id_suivi DESC LIMIT 1",
            (args.flow,),
        )
        row = cur.fetchone()
        previous = row[0] if row else None

        if args.state == "SUCCESS" and args.quiet_success and previous == "SUCCESS":
            print(f"{args.flow} : succès habituel, rien à enregistrer")
            return

        try:
            with conn.transaction():
                cur.execute(VOLUMES)
                volumes = cur.fetchone()
        except psycopg.Error as err:  # tables absentes lors d'un échec très précoce
            print(f"Volumétrie indisponible : {err.__class__.__name__}")
            volumes = (None,) * 6

        cur.execute(
            "INSERT INTO marts.suivi_pipeline (flow, execution_id, statut, duree_s, nb_salaries, "
            "nb_activites, nb_activites_live, nb_trajets_verifies, nb_rejets, nb_a_annoncer) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (args.flow, args.execution, args.state, duration_seconds(args.start), *volumes),
        )

    print(f"Suivi enregistré : {args.flow} {args.state}")
    link = f"{KESTRA_URL}/{args.namespace}/{args.flow}/{args.execution}" if args.execution else ""
    if args.state == "FAILED" and previous != "FAILED":
        alert_slack(f"⚠️ Le flow {args.flow} a échoué. {link}".strip())
    elif args.state == "SUCCESS" and previous == "FAILED":
        alert_slack(f"✅ Le flow {args.flow} fonctionne de nouveau.")


if __name__ == "__main__":
    main()
