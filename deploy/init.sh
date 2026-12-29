#!/bin/sh
set -eu
pw=$(cat /run/secrets/app_password)
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=pw="$pw" <<'SQL'
CREATE ROLE bloodjango LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'pw';
GRANT CONNECT ON DATABASE bloodjango TO bloodjango;
GRANT USAGE,CREATE ON SCHEMA public TO bloodjango;
SQL
