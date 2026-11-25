"""Connexion PostgreSQL partagée par tous les scripts Python (rôle pipeline_rw)."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def connect() -> psycopg.Connection:
    """Ouvre une connexion avec le rôle d'écriture, d'après le fichier .env à la racine."""
    load_dotenv(ROOT / ".env")
    return psycopg.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", "5432")),
        dbname=os.environ["POSTGRES_DB"],
        user="pipeline_rw",
        password=os.environ["PIPELINE_RW_PASSWORD"],
    )