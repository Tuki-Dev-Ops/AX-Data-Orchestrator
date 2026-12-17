#!/usr/bin/env bash
# First-boot only (docker-entrypoint-initdb.d). The role model itself lives in roles.psql (also run by `make db-roles`).
# The entrypoint ignores *.psql files, so roles.psql only runs from here.
set -euo pipefail
psql -X -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -f /docker-entrypoint-initdb.d/roles.psql
