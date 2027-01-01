#!/bin/sh
# Step 3 on the PC, inside the db container, after `sanitize_cloud_copy --apply` passed:
# re-check the copy, dump it to /tmp/<name>.dump and drop the scratch database.
set -eu
umask 077
name="$1"
case "$name" in cloud_copy_*) ;; *) echo "not a cloud copy: $name" >&2; exit 2 ;; esac
q() { psql --username "$POSTGRES_USER" --dbname "$name" -tAX -v ON_ERROR_STOP=1 -c "$1"; }
left=$(q "SELECT (SELECT count(*) FROM django_session)
  + (SELECT count(*) FROM django_admin_log)
  + (SELECT count(*) FROM auth_user WHERE is_active OR is_staff OR is_superuser
       OR email <> '' OR password NOT LIKE '!%' OR username <> 'autor-' || id)
  + (SELECT count(*) FROM ingestion_alertpreference)
  + (SELECT count(*) FROM ingestion_notification)
  + (SELECT count(*) FROM ingestion_threadwatch)")
if [ "$left" != "0" ]; then echo "account data left ($left rows); run sanitize_cloud_copy --apply" >&2; exit 1; fi
pg_dump --username "$POSTGRES_USER" --dbname "$name" --format custom --no-owner \
  --no-privileges --file "/tmp/$name.dump"
dropdb --username "$POSTGRES_USER" "$name"
printf '/tmp/%s.dump\n' "$name"
