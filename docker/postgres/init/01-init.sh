#!/bin/bash
# Exécuté une seule fois, à la création du volume PostgreSQL.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v dbname="$POSTGRES_DB" \
  -v pipeline_pwd="$PIPELINE_RW_PASSWORD" \
  -v reporting_pwd="$REPORTING_RO_PASSWORD" \
  -v kestra_pwd="$KESTRA_DB_PASSWORD" <<'EOSQL'

-- 3 rôles : un qui écrit, un qui lit les résultats, un pour Kestra ---------------
CREATE ROLE pipeline_rw  LOGIN PASSWORD :'pipeline_pwd';
CREATE ROLE reporting_ro LOGIN PASSWORD :'reporting_pwd';
CREATE ROLE kestra       LOGIN PASSWORD :'kestra_pwd';

-- Base propre à Kestra (séparée des données métier) -------------------------------
CREATE DATABASE kestra OWNER kestra;

-- Base métier : aucun accès par défaut ---------------------------------------------
REVOKE ALL ON DATABASE :"dbname" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"dbname" TO pipeline_rw, reporting_ro;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- 3 schémas ---------------------------------------------------------------------------
CREATE SCHEMA raw    AUTHORIZATION pipeline_rw;  -- sources brutes, avec données personnelles
CREATE SCHEMA clean   AUTHORIZATION pipeline_rw;  -- paramètres, référentiels, données nettoyées, rejets
CREATE SCHEMA marts  AUTHORIZATION pipeline_rw;  -- résultats pour Superset et Grafana

-- La restitution ne lit que marts (jamais raw ni clean) ------------------------------------
GRANT USAGE ON SCHEMA marts TO reporting_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE pipeline_rw IN SCHEMA marts
  GRANT SELECT ON TABLES TO reporting_ro;

EOSQL
