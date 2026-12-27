# Restore the database from a backup

Restoring REPLACES current data. Make a fresh backup first (`bash scripts/deploy/backup.sh`) if the database still works.

```bash
cd /opt/upscale/app
COMPOSE="docker compose -f docker-compose.prod.yml --env-file .env"
set -a; . ./.env; set +a
ls -lt /opt/upscale/backups                      # pick a file
FILE=/opt/upscale/backups/db-2026-01-01-0315.sql.gz

$COMPOSE stop api worker beat                    # stop writers
$COMPOSE exec -T db psql -U "$DB_USER" -d postgres -c "DROP DATABASE IF EXISTS ${DB_NAME}_old;"
$COMPOSE exec -T db psql -U "$DB_USER" -d postgres -c "ALTER DATABASE $DB_NAME RENAME TO ${DB_NAME}_old;"
$COMPOSE exec -T db psql -U "$DB_USER" -d postgres -c "CREATE DATABASE $DB_NAME;"
gunzip -c "$FILE" | $COMPOSE exec -T db psql -U "$DB_USER" -d "$DB_NAME"
$COMPOSE up -d                                   # migrations run again, services restart
bash scripts/deploy/healthcheck.sh
```

If it looks right, drop the old copy: `$COMPOSE exec -T db psql -U "$DB_USER" -d postgres -c "DROP DATABASE ${DB_NAME}_old;"`.
If the restore failed, swap back by renaming `${DB_NAME}_old` to `$DB_NAME` the same way.
