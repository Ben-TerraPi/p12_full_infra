"""Phase 1 : charge les deux fichiers xlsx dans PostgreSQL, prépare les paramètres et référentiels,
construit clean.dim_salarie et enregistre les anomalies dans clean.rejets.

Usage (depuis la racine du dépôt, venv activé) :
    python -m ingestion.load_data
    python -m ingestion.load_data --rh chemin/rh.xlsx --sport chemin/sport.xlsx

Idempotent : un rejeu recharge les sources et reconstruit les tables dérivées sans doublon.
Aucune donnée personnelle n'est affichée ni écrite dans clean.rejets.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

from ingestion import config_db
from ingestion.clean_data import normalize_address

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RH = ROOT / "data" / "raw" / "Donnees_RH.xlsx"
DEFAULT_SPORT = ROOT / "data" / "raw" / "Donnees_Sportive.xlsx"

RH_COLUMNS = {
    "ID salarié": "id_salarie",
    "Nom": "nom",
    "Prénom": "prenom",
    "Date de naissance": "date_naissance",
    "BU": "bu",
    "Date d'embauche": "date_embauche",
    "Salaire brut": "salaire_brut",
    "Type de contrat": "type_contrat",
    "Nombre de jours de CP": "jours_cp",
    "Adresse du domicile": "adresse_domicile",
    "Moyen de déplacement": "moyen_deplacement",
}
SPORT_COLUMNS = {"ID salarié": "id_salarie", "Pratique d'un sport": "sport_declare"}

# Paramètres métier : valeurs initiales, en vigueur depuis 2000-01-01.
# Un paramètre déjà présent n'est jamais écrasé (la démo change le taux directement en base).
CONFIG_DEFAULTS = [
    ("taux_prime", "0.05"),
    ("seuil_marche_running_km", "15"),
    ("seuil_velo_trottinette_km", "25"),
    ("min_activites_bien_etre", "15"),
    ("jours_bien_etre", "5"),
    ("jours_travailles_par_an", "218"),  # hypothèse à valider, voir docs/05-plan-de-travail.md
    ("adresse_entreprise", "1362 Av. des Platanes, 34970 Lattes"),
]
CONFIG_EFFECTIVE_DATE = "2000-01-01"

# (libellé du fichier, type d'activité normalisé, la distance a-t-elle un sens ?)
REF_SPORT = [
    ("Runing", "Course à pied", True),
    ("Course à pied", "Course à pied", True),
    ("Randonnée", "Randonnée", True),
    ("Natation", "Natation", True),
    ("Triathlon", "Triathlon", True),
    ("Tennis", "Tennis", False),
    ("Football", "Football", False),
    ("Rugby", "Rugby", False),
    ("Badminton", "Badminton", False),
    ("Voile", "Voile", False),
    ("Judo", "Judo", False),
    ("Boxe", "Boxe", False),
    ("Escalade", "Escalade", False),
    ("Équitation", "Équitation", False),
    ("Tennis de table", "Tennis de table", False),
    ("Basketball", "Basketball", False),
]

# (moyen déclaré, éligible à la prime, mode Google Maps, paramètre du seuil de distance)
REF_MODE = [
    ("Marche/running", True, "walking", "seuil_marche_running_km"),
    ("Vélo/Trottinette/Autres", True, "bicycling", "seuil_velo_trottinette_km"),
    ("Transports en commun", False, None, None),
    ("véhicule thermique/électrique", False, None, None),
]

REJECT_CHECKS = """
DELETE FROM clean.rejets WHERE etape = 'ingestion';

INSERT INTO clean.rejets (etape, table_source, cle, regle, severite, detail)
SELECT 'ingestion', 'raw.rh_salaries', id_salarie::text, 'salaire_positif', 'erreur',
       'salaire_brut doit être supérieur à 0'
FROM raw.rh_salaries WHERE salaire_brut IS NULL OR salaire_brut <= 0
UNION ALL
SELECT 'ingestion', 'raw.rh_salaries', id_salarie::text, 'embauche_pas_dans_le_futur', 'erreur',
       'date_embauche postérieure à aujourd''hui'
FROM raw.rh_salaries WHERE date_embauche > current_date
UNION ALL
SELECT 'ingestion', 'raw.rh_salaries', r.id_salarie::text, 'moyen_deplacement_connu', 'erreur',
       'valeur absente de clean.ref_mode_deplacement'
FROM raw.rh_salaries r
LEFT JOIN clean.ref_mode_deplacement m USING (moyen_deplacement)
WHERE m.moyen_deplacement IS NULL
UNION ALL
SELECT 'ingestion', 'raw.sport_declare', s.id_salarie::text, 'salarie_existe_dans_rh', 'erreur',
       'id_salarie absent du fichier RH'
FROM raw.sport_declare s
LEFT JOIN raw.rh_salaries r USING (id_salarie)
WHERE r.id_salarie IS NULL
UNION ALL
SELECT 'ingestion', 'raw.rh_salaries', r.id_salarie::text, 'salarie_present_dans_sport', 'avertissement',
       'id_salarie absent du fichier sportif'
FROM raw.rh_salaries r
LEFT JOIN raw.sport_declare s USING (id_salarie)
WHERE s.id_salarie IS NULL
UNION ALL
SELECT 'ingestion', 'raw.sport_declare', s.id_salarie::text, 'sport_connu', 'erreur',
       'sport absent de clean.ref_sport'
FROM raw.sport_declare s
LEFT JOIN clean.ref_sport rs USING (sport_declare)
WHERE s.sport_declare IS NOT NULL AND rs.sport_declare IS NULL
UNION ALL
SELECT 'ingestion', 'raw.adresses_salaries', id_salarie::text, 'adresse_complete',
       'avertissement',
       array_to_string(anomalies, ', ')
FROM raw.adresses_salaries WHERE cardinality(anomalies) > 0;
"""


def read_excel(path: Path, columns: dict[str, str]) -> list[dict]:
    """Lit un xlsx, renomme les colonnes et renvoie des lignes prêtes pour PostgreSQL."""
    if not path.exists():
        sys.exit(f"Fichier introuvable : {path}\nPlace les fichiers xlsx dans data/raw/ (ignoré par Git).")
    df = pd.read_excel(path)
    missing = set(columns) - set(df.columns)
    if missing:
        sys.exit(f"Colonnes manquantes dans {path.name} : {sorted(missing)}")
    df = df[list(columns)].rename(columns=columns)
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            df[col] = df[col].dt.date
    rows = []
    for record in df.astype(object).to_dict("records"):
        row = {k: (None if pd.isna(v) else v) for k, v in record.items()}  # cellule vide -> NULL
        for col in ("sport_declare", "moyen_deplacement"):  # espaces parasites éventuels
            if isinstance(row.get(col), str):
                row[col] = row[col].strip() or None
        rows.append(row)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--rh", type=Path, default=DEFAULT_RH)
    parser.add_argument("--sport", type=Path, default=DEFAULT_SPORT)
    args = parser.parse_args()

    rh_rows = read_excel(args.rh, RH_COLUMNS)
    sport_rows = read_excel(args.sport, SPORT_COLUMNS)
    address_rows = []
    for row in rh_rows:
        addr = normalize_address(row["adresse_domicile"])
        address_rows.append(
            {
                "id_salarie": row["id_salarie"],
                "adresse_normalisee": addr.normalisee,
                "adresse_approximative": addr.approximative,
                "anomalies": addr.anomalies,
            }
        )

    with config_db.connect() as conn, conn.cursor() as cur:  # une seule transaction : tout ou rien
        cur.execute((ROOT / "ingestion" / "schema.sql").read_text(encoding="utf-8"))

        cur.executemany(
            "INSERT INTO clean.config_parametres (cle, valeur, date_effet) VALUES (%s, %s, %s) "
            "ON CONFLICT (cle, date_effet) DO NOTHING",
            [(k, v, CONFIG_EFFECTIVE_DATE) for k, v in CONFIG_DEFAULTS],
        )
        cur.executemany(
            "INSERT INTO clean.ref_sport (sport_declare, type_activite, avec_distance) "
            "VALUES (%s, %s, %s) ON CONFLICT (sport_declare) DO UPDATE "
            "SET type_activite = EXCLUDED.type_activite, avec_distance = EXCLUDED.avec_distance",
            REF_SPORT,
        )
        cur.executemany(
            "INSERT INTO clean.ref_mode_deplacement VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (moyen_deplacement) DO UPDATE SET eligible_prime = EXCLUDED.eligible_prime, "
            "mode_google_maps = EXCLUDED.mode_google_maps, seuil_param = EXCLUDED.seuil_param",
            REF_MODE,
        )

        cur.execute("TRUNCATE raw.rh_salaries, raw.sport_declare, raw.adresses_salaries")
        cur.executemany(
            "INSERT INTO raw.rh_salaries (id_salarie, nom, prenom, date_naissance, bu, date_embauche, "
            "salaire_brut, type_contrat, jours_cp, adresse_domicile, moyen_deplacement) VALUES "
            "(%(id_salarie)s, %(nom)s, %(prenom)s, %(date_naissance)s, %(bu)s, %(date_embauche)s, "
            "%(salaire_brut)s, %(type_contrat)s, %(jours_cp)s, %(adresse_domicile)s, %(moyen_deplacement)s)",
            rh_rows,
        )
        cur.executemany(
            "INSERT INTO raw.sport_declare (id_salarie, sport_declare) "
            "VALUES (%(id_salarie)s, %(sport_declare)s)",
            sport_rows,
        )
        cur.executemany(
            "INSERT INTO raw.adresses_salaries (id_salarie, adresse_normalisee, adresse_approximative, "
            "anomalies) VALUES (%(id_salarie)s, %(adresse_normalisee)s, %(adresse_approximative)s, "
            "%(anomalies)s)",
            address_rows,
        )

        # Données nettoyées : aucune donnée personnelle (ni nom, ni naissance, ni adresse).
        cur.execute(
            """
            TRUNCATE clean.dim_salarie;
            INSERT INTO clean.dim_salarie (id_salarie, bu, salaire_brut, type_contrat, date_embauche,
                                           moyen_deplacement, id_sport, sport)
            SELECT r.id_salarie, r.bu, r.salaire_brut, r.type_contrat, r.date_embauche,
                   r.moyen_deplacement, rs.id_sport, rs.type_activite
            FROM raw.rh_salaries r
            LEFT JOIN raw.sport_declare s USING (id_salarie)
            LEFT JOIN clean.ref_sport rs ON rs.sport_declare = s.sport_declare
            """
        )
        cur.execute(REJECT_CHECKS)

        cur.execute(
            "SELECT (SELECT count(*) FROM raw.rh_salaries), (SELECT count(*) FROM raw.sport_declare), "
            "(SELECT count(*) FROM clean.dim_salarie WHERE sport IS NOT NULL), "
            "(SELECT count(*) FROM raw.adresses_salaries WHERE adresse_approximative)"
        )
        n_rh, n_sport, n_sportifs, n_approx = cur.fetchone()
        cur.execute(
            "SELECT severite, regle, count(*) FROM clean.rejets WHERE etape = 'ingestion' "
            "GROUP BY 1, 2 ORDER BY 1, 2"
        )
        rejets = cur.fetchall()

    print(f"raw.rh_salaries : {n_rh} lignes | raw.sport_declare : {n_sport} lignes")
    print(f"clean.dim_salarie : {n_rh} salariés dont {n_sportifs} avec un sport déclaré")
    print(f"Adresses approximatives (géocodage à confirmer) : {n_approx}")
    print("Anomalies enregistrées dans clean.rejets :")
    for severite, regle, n in rejets or [("-", "aucune", 0)]:
        print(f"  [{severite}] {regle} : {n}")


if __name__ == "__main__":
    main()