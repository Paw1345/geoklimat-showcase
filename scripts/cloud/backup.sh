#!/bin/sh
# Daily on the cloud server (cron, see docs/CLOUD.md): dump into ./backups, keep 7 newest.
# The dump stays on the same server; it protects against mistakes, not against losing it.
set -eu
cd "$(dirname "$0")/../.."
docker compose -f compose.cloud.yaml --env-file .env.cloud exec -T db sh /scripts/backup.sh
ls -1t backups/geoklimat-*.dump | tail -n +8 | xargs -r rm --
