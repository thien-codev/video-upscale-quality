#!/usr/bin/env bash
# Dump Postgres to /opt/upscale/backups/db-YYYY-MM-DD-HHMM.sql.gz and keep the newest 7.
# Cron (daily 03:15):  15 3 * * * /opt/upscale/app/scripts/deploy/backup.sh >> /var/log/upscale-backup.log 2>&1
# Uploads: the jobs_data volume holds temporary job files that are deleted after 24h
# (FILE_RETENTION_HOURS), so it is not backed up. Copy the backups folder off the server too
# (e.g. scp or rclone to storage you own); a backup on the same disk does not survive a lost server.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
BACKUP_DIR="${BACKUP_DIR:-/opt/upscale/backups}"
mkdir -p "$BACKUP_DIR"
# Read only the needed keys; never `source` .env (values contain spaces, <>, JSON)
envval() { grep -E "^$1=" .env | head -1 | cut -d= -f2- | sed -e 's/^["'"'"']//' -e 's/["'"'"']$//' || true; }
DB_USER="$(envval DB_USER)"; DB_NAME="$(envval DB_NAME)"
OUT="$BACKUP_DIR/db-$(date +%F-%H%M).sql.gz"
docker compose -f docker-compose.prod.yml --env-file .env exec -T db \
  pg_dump -U "${DB_USER:-upscale}" "${DB_NAME:-upscale}" | gzip > "$OUT.tmp"
mv "$OUT.tmp" "$OUT"
chmod 600 "$OUT"
# keep newest 7
ls -1t "$BACKUP_DIR"/db-*.sql.gz | tail -n +8 | xargs -r rm -f --
echo "$(date -Is) backup ok: $OUT ($(du -h "$OUT" | cut -f1))"
