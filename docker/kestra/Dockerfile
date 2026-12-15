# Kestra + dépendances Python des scripts du projet.
# Les scripts s'exécutent dans ce conteneur (Process runner), le dépôt y est monté dans /workspace.
ARG KESTRA_VERSION=latest
FROM kestra/kestra:${KESTRA_VERSION}

USER root

RUN python3 -m pip install --no-cache-dir --break-system-packages \
    "psycopg[binary]" pandas openpyxl "python-dotenv[cli]" dbt-postgres

# Le runner Python de Kestra appelle "python" : on s'assure que la commande existe.
RUN command -v python >/dev/null || ln -s "$(command -v python3)" /usr/local/bin/python

# Échec visible dès la construction si un outil manque.
RUN python --version && dbt --version && dotenv --help > /dev/null
