#!/bin/sh
# Step 1 on the PC, inside the db container: copy the working database into a new scratch
# database cloud_copy_<time> without stored data files (ingestion_datasnapshot rows; the
# cloud worker downloads them again). The working database is only read. Prints the name.
set -eu
name="cloud_copy_$(date -u +%Y%m%d%H%M%S)"
createdb --username "$POSTGRES_USER" "$name"
pg_dump --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --format custom \
  --exclude-table-data=ingestion_datasnapshot \
  | pg_restore --username "$POSTGRES_USER" --dbname "$name" \
      --no-owner --no-privileges --exit-on-error
printf '%s\n' "$name"
