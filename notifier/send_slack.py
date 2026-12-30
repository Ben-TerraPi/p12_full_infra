"""Phase 5 : annonce sur Slack les activités sportives non encore annoncées.

Usage (depuis la racine du dépôt, venv activé) :
    python -m notifier.send_slack                 # envoie les activités non annoncées
    python -m notifier.send_slack --dry-run       # affiche les messages sans envoyer ni marquer
    python -m notifier.send_slack --max 50        # plafond d'envois par exécution (défaut : 20)

- Une activité est « à annoncer » tant que clean.fact_activite.slack_envoye est faux. L'historique
  est créé avec slack_envoye = true : seules les activités ajoutées en mode live sont annoncées.
- Chaque activité est traitée dans sa propre transaction : verrouillage de la ligne (SKIP LOCKED,
  donc deux exécutions simultanées ne s'envoient jamais la même activité), envoi, puis marquage.
  Si l'envoi échoue, la ligne reste non annoncée et sera reprise à la prochaine exécution.
  Garantie : au moins une fois (un plantage entre l'envoi et le marquage peut créer un doublon).
- Les noms servent uniquement à écrire le message : ils ne sont ni stockés ni affichés (sauf --dry-run).
- Conçu pour être lancé par un orchestrateur : code de sortie 1 si au moins un envoi a échoué.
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
RETRIES = 3
PAUSE_BETWEEN_MESSAGES_S = 1.0  # les webhooks Slack acceptent environ un message par seconde

# Plusieurs variantes par type d'activité : choisies avec l'identifiant de l'activité, donc
# reproductibles. Variables : {nom} {km} {duree} {de_sport}.
DISTANCE_TEMPLATES = {
    "Course à pied": [
        "Bravo {nom} ! Tu viens de courir {km} km en {duree} ! Quelle énergie ! 🔥🏅",
        "Bien joué {nom} ! {km} km de course en {duree}, on sent la forme ! 🏃💨",
        "Chapeau {nom} ! Tu viens de boucler {km} km en {duree} ! 🔥👟",
    ],
    "Randonnée": [
        "Magnifique {nom} ! Une randonnée de {km} km terminée en {duree} "
        "et un nouveau spot à découvrir ! 🌄",
        "Superbe sortie {nom} ! {km} km de randonnée en {duree} ! 🥾🌿",
    ],
    "Natation": [
        "Plouf ! {nom} vient de nager {km} km en {duree} ! 🏊💦",
        "Bravo {nom} ! {km} km dans l'eau en {duree} ! 🌊🏅",
    ],
    "Triathlon": [
        "Impressionnant {nom} ! Un triathlon de {km} km en {duree} ! 🏊🚴🏃🔥",
    ],
}
GENERIC_TEMPLATES = [
    "Bien joué {nom} ! Une séance {de_sport} de {duree} terminée ! 💪🔥",
    "Bravo {nom} ! Séance {de_sport} bouclée en {duree} ! 🏅✨",
]

CLAIM = """
SELECT a.id_activite, a.type_activite, a.distance_m, a.duree_s, a.commentaire,
       coalesce(r.prenom || ' ' || r.nom, 'Un collègue') AS nom
FROM clean.fact_activite a
LEFT JOIN raw.rh_salaries r USING (id_salarie)
WHERE NOT a.slack_envoye
ORDER BY a.date_fin, a.id_activite
LIMIT 1
FOR UPDATE OF a SKIP LOCKED
"""
PREVIEW = CLAIM.replace("LIMIT 1\nFOR UPDATE OF a SKIP LOCKED", "LIMIT %s")


def format_km(distance_m: int) -> str:
    """10879 -> '10,9' ; 10000 -> '10'."""
    text = f"{distance_m / 1000:.1f}".replace(".", ",")
    return text[:-2] if text.endswith(",0") else text


def format_duration(duration_s: int) -> str:
    """4617 -> '1 h 17' ; 2760 -> '46 min'."""
    minutes = round(duration_s / 60)
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60:02d}"


def de_sport(sport: str) -> str:
    name = sport.lower()
    return f"d'{name}" if name[0] in "aeéiouyh" else f"de {name}"


def build_message(activity_id, sport, distance_m, duration_s, comment, name) -> str:
    templates = DISTANCE_TEMPLATES.get(sport) if distance_m else None
    templates = templates or GENERIC_TEMPLATES
    text = templates[activity_id % len(templates)].format(
        nom=name,
        km=format_km(distance_m) if distance_m else "",
        duree=format_duration(duration_s),
        de_sport=de_sport(sport),
    )
    return f'{text} ("{comment}")' if comment else text


def post_to_slack(webhook_url: str, text: str) -> bool:
    """Envoie un message. Renvoie False en cas d'échec temporaire ; arrête le programme si le
    webhook est refusé (adresse invalide ou révoquée), pour ne pas répéter une erreur certaine."""
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps({"text": text}).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return response.status == 200
        except urllib.error.HTTPError as err:
            if err.code == 429 and attempt < RETRIES - 1:
                time.sleep(min(int(err.headers.get("Retry-After", "2")), 30))
                continue
            if err.code in (500, 502, 503, 504) and attempt < RETRIES - 1:
                time.sleep(2**attempt)
                continue
            if err.code in (400, 403, 404, 410):
                sys.exit(f"Webhook Slack refusé (HTTP {err.code}) : vérifie SLACK_WEBHOOK_URL dans .env")
            print(f"  Échec HTTP {err.code}", file=sys.stderr)
            return False
        except (urllib.error.URLError, TimeoutError) as err:
            if attempt < RETRIES - 1:
                time.sleep(2**attempt)
                continue
            print(f"  Échec réseau : {err}", file=sys.stderr)
            return False
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="affiche les messages sans envoyer")
    parser.add_argument("--max", type=int, default=20, help="plafond d'envois par exécution")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    webhook_url = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    if not webhook_url and not args.dry_run:
        sys.exit("SLACK_WEBHOOK_URL est vide dans .env")

    if args.dry_run:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(PREVIEW, (args.max,))
            rows = cur.fetchall()
        for activity_id, sport, distance_m, duration_s, comment, name in rows:
            print(build_message(activity_id, sport, distance_m, duration_s, comment, name))
        print(f"{len(rows)} message(s) affiché(s), rien n'a été envoyé ni marqué")
        return

    sent = failed = 0
    with db.connect() as conn:
        while sent + failed < args.max:
            with conn.transaction(), conn.cursor() as cur:
                cur.execute(CLAIM)
                row = cur.fetchone()
                if row is None:
                    break
                activity_id, sport, distance_m, duration_s, comment, name = row
                message = build_message(activity_id, sport, distance_m, duration_s, comment, name)
                if post_to_slack(webhook_url, message):
                    cur.execute(
                        "UPDATE clean.fact_activite SET slack_envoye = true, slack_envoye_le = now() "
                        "WHERE id_activite = %s",
                        (activity_id,),
                    )
                    sent += 1
                else:
                    failed += 1
                    break  # on s'arrête : la ligne reste non annoncée, prochaine exécution
            time.sleep(PAUSE_BETWEEN_MESSAGES_S)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM clean.fact_activite WHERE NOT slack_envoye")
            remaining = cur.fetchone()[0]

    print(f"Messages envoyés : {sent} | échecs : {failed} | activités restant à annoncer : {remaining}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
