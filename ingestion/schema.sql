-- Tables de la phase 1. Exécuté à chaque lancement de load_sources.py (idempotent).

-- raw : copie des sources, seul endroit où se trouvent les données personnelles -------------
CREATE TABLE IF NOT EXISTS raw.rh_salaries (
    id_salarie        integer PRIMARY KEY,
    nom               text,
    prenom            text,
    date_naissance    date,
    bu                text,
    date_embauche     date,
    salaire_brut      integer,
    type_contrat      text,
    jours_cp          integer,
    adresse_domicile  text,
    moyen_deplacement text,
    charge_le         timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.sport_declare (
    id_salarie    integer PRIMARY KEY,
    sport_declare text,
    charge_le     timestamptz NOT NULL DEFAULT now()
);

-- Adresses normalisées pour le géocodage (phase 2) : données personnelles, donc dans raw.
CREATE TABLE IF NOT EXISTS raw.adresses_salaries (
    id_salarie           integer PRIMARY KEY,
    adresse_normalisee   text    NOT NULL,
    adresse_approximative boolean NOT NULL,
    anomalies            text[]  NOT NULL DEFAULT '{}'
);

-- clean : paramètres, référentiels, données nettoyées, rejets -------------------------------------
CREATE TABLE IF NOT EXISTS clean.config_parametres (
    cle        text NOT NULL,
    valeur     text NOT NULL,
    date_effet date NOT NULL,
    PRIMARY KEY (cle, date_effet)
);

CREATE TABLE IF NOT EXISTS clean.ref_sport (
    id_sport       serial PRIMARY KEY,
    sport_declare  text    NOT NULL UNIQUE,
    type_activite  text    NOT NULL,
    avec_distance  boolean NOT NULL
);

CREATE TABLE IF NOT EXISTS clean.ref_mode_deplacement (
    moyen_deplacement text PRIMARY KEY,
    eligible_prime    boolean NOT NULL,
    mode_google_maps  text,
    seuil_param       text
);

CREATE TABLE IF NOT EXISTS clean.dim_salarie (
    id_salarie        integer PRIMARY KEY,
    bu                text,
    salaire_brut      integer,
    type_contrat      text,
    date_embauche     date,
    moyen_deplacement text,
    id_sport          integer,
    sport             text
);

CREATE TABLE IF NOT EXISTS clean.rejets (
    id          bigserial PRIMARY KEY,
    etape       text NOT NULL,
    table_source text NOT NULL,
    cle         text,
    regle       text NOT NULL,
    severite    text NOT NULL CHECK (severite IN ('erreur', 'avertissement')),
    detail      text,
    detecte_le  timestamptz NOT NULL DEFAULT now()
);
