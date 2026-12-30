"""Phase 3 : simulation d'activités sportives « Strava-like » dans clean.fact_activite.

Usage (depuis la racine du dépôt, venv activé) :
    python -m generator.generate_activities                    # historique : 12 mois jusqu'à hier
    python -m generator.generate_activities historique --seed 7 --end-date 2026-11-25
    python -m generator.generate_activities live               # une activité aléatoire, maintenant
    python -m generator.generate_activities live --employe 43015 --type "Course à pied" --km 12

- historique : remplace les lignes source='historique' (rejouable, sans doublon, graine fixe).
  Elles sont créées avec slack_envoye = true : ce sont des données de départ, pas des événements
  à annoncer sur Slack. Les lignes source='live' ne sont jamais touchées.
- live : ajoute une activité qui vient de se terminer, avec slack_envoye = false (démo Slack).
- Seuls les salariés ayant un sport déclaré (clean.dim_salarie.sport) génèrent des activités.
- Aucune donnée personnelle : on ne manipule que l'identifiant du salarié.
"""

import argparse
import random
import statistics
import sys
from datetime import date, datetime, timedelta

from ingestion import config_db as db

DDL = """
CREATE TABLE IF NOT EXISTS clean.fact_activite (
    id_activite     bigserial PRIMARY KEY,
    id_salarie      integer     NOT NULL,
    date_debut      timestamptz NOT NULL,
    date_fin        timestamptz NOT NULL,
    duree_s         integer GENERATED ALWAYS AS
                    ((extract(epoch FROM (date_fin - date_debut)))::integer) STORED,
    type_activite   text        NOT NULL,
    distance_m      integer     CHECK (distance_m IS NULL OR distance_m >= 0),
    commentaire     text,
    source          text        NOT NULL DEFAULT 'historique'
                    CHECK (source IN ('historique', 'live')),
    slack_envoye    boolean     NOT NULL DEFAULT false,
    slack_envoye_le timestamptz,
    CHECK (date_fin > date_debut),
    UNIQUE (id_salarie, date_debut, type_activite)
);
CREATE INDEX IF NOT EXISTS idx_fact_activite_salarie_date
    ON clean.fact_activite (id_salarie, date_debut);
"""

# Sports avec distance : plage de distance (km) et plage de vitesse moyenne (km/h).
DISTANCE_SPORTS = {
    "Course à pied": {"km": (3.0, 21.0), "kmh": (8.5, 13.0)},
    "Randonnée": {"km": (5.0, 22.0), "kmh": (3.0, 4.8)},
    "Natation": {"km": (0.5, 3.0), "kmh": (1.8, 3.0)},
    "Triathlon": {"km": (12.0, 50.0), "kmh": (15.0, 24.0)},
}
# Sports sans distance pertinente : plage de durée (minutes).
DURATION_SPORTS = {
    "Tennis": (60, 120),
    "Football": (60, 100),
    "Rugby": (60, 110),
    "Badminton": (45, 90),
    "Voile": (120, 300),
    "Judo": (60, 120),
    "Boxe": (45, 90),
    "Escalade": (60, 180),
    "Équitation": (60, 120),
    "Tennis de table": (45, 90),
    "Basketball": (60, 100),
}
DEFAULT_DURATION = (45, 90)

COMMENT_RATE = 0.15
COMMENTS = {
    "Course à pied": [
        "Reprise du sport :)", "Belle sortie ce matin !", "Jambes lourdes aujourd'hui",
        "Nouveau record perso !", "Sortie tranquille au bord du Lez",
    ],
    "Randonnée": [
        "Randonnée de st Guilhem le desert, je vous la conseille c'est top",
        "Superbe vue au sommet", "Belle journée au grand air", "Un peu raide mais ça valait le coup",
    ],
    "Natation": ["Séance technique", "L'eau était parfaite", "Série de 10 x 100 m"],
    "Triathlon": ["Enchaînement vélo-course réussi", "Séance brique !", "Transition à améliorer"],
    "Tennis": ["Super match !", "Victoire en trois sets", "Match serré, belle revanche"],
    "Football": ["Belle victoire collective", "Match nul mais belle ambiance"],
    "Escalade": ["Nouvelle voie réussie", "Séance bloc au top"],
}
GENERIC_COMMENTS = ["Super séance !", "Bonne ambiance", "Content de ma séance", "Reprise en douceur"]

# Saisonnalité (janvier à décembre) et poids par jour de semaine (lundi à dimanche).
MONTH_WEIGHT = [0.7, 0.75, 0.9, 1.0, 1.1, 1.15, 1.1, 0.9, 1.1, 1.0, 0.8, 0.7]
WEEKDAY_WEIGHT = [1.0, 1.0, 1.0, 1.0, 1.0, 1.6, 1.5]


def duration_and_distance(rng, sport: str, profile: dict, km: float | None = None):
    """Renvoie (durée en secondes, distance en mètres ou None) plausibles pour un sport."""
    if sport in DISTANCE_SPORTS:
        spec = DISTANCE_SPORTS[sport]
        if km is None:
            lo, hi = spec["km"]
            km = rng.triangular(lo, hi, lo + 0.3 * (hi - lo)) * profile["distance_factor"]
        speed = profile["speed"].get(sport) or rng.uniform(*spec["kmh"])
        speed *= rng.uniform(0.92, 1.08)  # variation d'une sortie à l'autre
        return int(km / speed * 3600), round(km * 1000)
    lo, hi = DURATION_SPORTS.get(sport, DEFAULT_DURATION)
    return int(rng.uniform(lo, hi) * 60), None


def pick_comment(rng, sport: str) -> str | None:
    if rng.random() >= COMMENT_RATE:
        return None
    return rng.choice(COMMENTS.get(sport, GENERIC_COMMENTS))


def start_time(rng, day: date, weekend: bool) -> datetime:
    """Heure locale de début, plausible : tôt le matin ou en soirée en semaine."""
    if weekend:
        hour = rng.choice([8, 9, 10, 14, 15])
        return datetime(day.year, day.month, day.day, hour, 0) + timedelta(minutes=rng.randint(0, 89))
    if rng.random() < 0.4:
        base = datetime(day.year, day.month, day.day, 6, 45)
        return base + timedelta(minutes=rng.randint(0, 100))
    return datetime(day.year, day.month, day.day, 17, 45) + timedelta(minutes=rng.randint(0, 165))


def employee_profile(seed: int, id_salarie: int, sport: str) -> dict:
    """Profil stable d'un salarié : niveau, fréquence annuelle, vitesse habituelle."""
    rng = random.Random(f"{seed}-{id_salarie}-profil")
    per_year = round(min(90.0, max(4.0, rng.lognormvariate(3.4, 0.7))))  # médiane ~30, de 4 à 90
    profile = {"per_year": per_year, "distance_factor": rng.uniform(0.8, 1.25), "speed": {}}
    if sport in DISTANCE_SPORTS:
        profile["speed"][sport] = rng.uniform(*DISTANCE_SPORTS[sport]["kmh"])
    return profile


def historical_rows(seed: int, id_salarie: int, sport: str, end_date: date) -> list[tuple]:
    rng = random.Random(f"{seed}-{id_salarie}")
    profile = employee_profile(seed, id_salarie, sport)
    days = [end_date - timedelta(days=n) for n in range(1, 366)]  # 365 jours jusqu'à la veille
    weights = [MONTH_WEIGHT[d.month - 1] * WEEKDAY_WEIGHT[d.weekday()] for d in days]
    # tirage pondéré sans remise : au plus une activité par jour et par salarié
    ranked = sorted(zip(days, weights), key=lambda dw: rng.random() ** (1 / dw[1]), reverse=True)
    rows = []
    for day, _ in ranked[: profile["per_year"]]:
        duration_s, distance_m = duration_and_distance(rng, sport, profile)
        begin = start_time(rng, day, weekend=day.weekday() >= 5)
        end = begin + timedelta(seconds=duration_s)
        rows.append((id_salarie, begin, end, sport, distance_m, pick_comment(rng, sport)))
    return rows


def load_reference(cur):
    cur.execute("SELECT id_salarie, sport FROM clean.dim_salarie WHERE sport IS NOT NULL ORDER BY 1")
    employees = cur.fetchall()
    if not employees:
        sys.exit("Aucun salarié avec un sport dans clean.dim_salarie : lance d'abord load_data.py")
    cur.execute("SELECT DISTINCT type_activite, avec_distance FROM clean.ref_sport")
    has_distance = dict(cur.fetchall())
    return employees, has_distance


def run_historique(args) -> None:
    end_date = args.end_date or date.today()
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(DDL)
        employees, _ = load_reference(cur)
        rows = [
            row
            for id_salarie, sport in employees
            for row in historical_rows(args.seed, id_salarie, sport, end_date)
        ]
        cur.execute("DELETE FROM clean.fact_activite WHERE source = 'historique'")
        cur.executemany(
            "INSERT INTO clean.fact_activite (id_salarie, date_debut, date_fin, type_activite, "
            "distance_m, commentaire, source, slack_envoye) VALUES (%s, "
            "(%s::timestamp AT TIME ZONE 'Europe/Paris'), (%s::timestamp AT TIME ZONE 'Europe/Paris'), "
            "%s, %s, %s, 'historique', true) "
            "ON CONFLICT (id_salarie, date_debut, type_activite) DO NOTHING",
            rows,
        )
        cur.execute(
            "SELECT valeur::int FROM clean.config_parametres WHERE cle = 'min_activites_bien_etre' "
            "AND date_effet <= current_date ORDER BY date_effet DESC LIMIT 1"
        )
        threshold = (cur.fetchone() or (15,))[0]
        cur.execute(
            "SELECT id_salarie, count(*) FROM clean.fact_activite "
            "WHERE date_debut >= now() - interval '12 months' GROUP BY 1"
        )
        counts = [n for _, n in cur.fetchall()]
        cur.execute(
            "SELECT type_activite, count(*), count(*) FILTER (WHERE distance_m IS NULL) "
            "FROM clean.fact_activite WHERE source = 'historique' GROUP BY 1 ORDER BY 2 DESC"
        )
        by_type = cur.fetchall()

    print(f"clean.fact_activite : {len(rows)} activités historiques pour {len(employees)} salariés")
    print(f"Fenêtre : 365 jours jusqu'au {end_date - timedelta(days=1)} | graine : {args.seed}")
    print(
        f"Activités par salarié (12 mois) : min {min(counts)} | médiane {statistics.median(counts):.0f}"
        f" | max {max(counts)}"
    )
    n_eligible = sum(1 for n in counts if n >= threshold)
    print(f"Salariés avec au moins {threshold} activités : {n_eligible} / {len(employees)}")
    print("Par type d'activité (total, dont sans distance) :")
    for sport, total, no_distance in by_type:
        print(f"  {sport} : {total} ({no_distance})")


def run_live(args) -> None:
    rng = random.Random(args.seed) if args.seed is not None else random.Random()
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(DDL)
        employees, has_distance = load_reference(cur)
        sports = dict(employees)
        id_salarie = args.employe or rng.choice(sorted(sports))
        if id_salarie not in sports:
            sys.exit(f"Salarié {id_salarie} inconnu ou sans sport déclaré dans clean.dim_salarie")
        sport = args.type or sports[id_salarie]
        if sport not in has_distance:
            sys.exit(f"Type d'activité inconnu : {sport}. Types connus : {sorted(has_distance)}")
        if args.km is not None and not has_distance[sport]:
            sys.exit(f"{sport} n'a pas de distance pertinente : ne pas utiliser --km")

        profile = employee_profile(42, id_salarie, sports[id_salarie])  # même profil que l'historique par défaut
        duration_s, distance_m = duration_and_distance(rng, sport, profile, km=args.km)
        if args.minutes:
            duration_s = int(args.minutes * 60)
        comment = args.commentaire if args.commentaire is not None else pick_comment(rng, sport)

        cur.execute(
            "INSERT INTO clean.fact_activite (id_salarie, date_debut, date_fin, type_activite, "
            "distance_m, commentaire, source, slack_envoye) "
            "VALUES (%s, now() - make_interval(secs => %s), now(), %s, %s, %s, 'live', false) "
            "RETURNING id_activite",
            (id_salarie, duration_s, sport, distance_m, comment),
        )
        activity_id = cur.fetchone()[0]

    distance = f"{distance_m / 1000:.1f} km, " if distance_m is not None else ""
    print(f"Activité {activity_id} insérée : salarié {id_salarie}, {sport}, {distance}{duration_s // 60} min")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", nargs="?", choices=["historique", "live"], default="historique")
    parser.add_argument("--seed", type=int, default=None, help="graine (historique : 42 par défaut)")
    parser.add_argument("--end-date", type=date.fromisoformat, help="historique : date de fin (défaut : aujourd'hui)")
    parser.add_argument("--employe", type=int, help="live : identifiant du salarié")
    parser.add_argument("--type", help="live : type d'activité (défaut : le sport du salarié)")
    parser.add_argument("--km", type=float, help="live : distance en km")
    parser.add_argument("--minutes", type=float, help="live : durée en minutes")
    parser.add_argument("--commentaire", help="live : commentaire (défaut : aléatoire ou absent)")
    args = parser.parse_args()

    if args.command == "historique":
        args.seed = 42 if args.seed is None else args.seed
        run_historique(args)
    else:
        run_live(args)


if __name__ == "__main__":
    main()
