import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]

# Cache court : pour la démo, un changement doit apparaître en quelques secondes.
CACHE_CONFIG = {"CACHE_TYPE": "SimpleCache", "CACHE_DEFAULT_TIMEOUT": 10}
DATA_CACHE_CONFIG = CACHE_CONFIG
