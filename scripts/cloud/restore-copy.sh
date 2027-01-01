#!/bin/sh
# On the cloud server, inside the db container: load the sanitized copy into an EMPTY
# working database (first start only). Refuses when the database already has tables.
set -eu
test -f "$1"
tables=$(psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -tAX -c \
  "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
if [ "$tables" != "0" ]; then echo "database $POSTGRES_DB is not empty; nothing restored" >&2; exit 1; fi
pg_restore --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --no-owner --no-privileges \
  --exit-on-error "$1"
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -tAX \
  -c "SELECT 'migrations: ' || count(*) FROM django_migrations" \
  -c "SELECT 'items: ' || count(*) FROM ingestion_item"
