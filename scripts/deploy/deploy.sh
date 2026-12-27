#!/usr/bin/env bash
# Update and (re)start the stack. Run from anywhere: bash scripts/deploy/deploy.sh [git-ref]
# With no argument it pulls the current branch. Pass a commit/tag to deploy or roll back to it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
[ -f .env ] || { echo "Missing $ROOT/.env (copy .env.production.example and fill it)"; exit 1; }
COMPOSE=(docker compose -f docker-compose.prod.yml --env-file .env)

PREV="$(git rev-parse --short HEAD)"
if [ $# -ge 1 ]; then
  git fetch --all --tags
  git checkout "$1"
else
  git pull --ff-only
fi
NEW="$(git rev-parse --short HEAD)"
echo "Deploying $PREV -> $NEW"
echo "$PREV" > .previous-deploy

export APP_TAG="$NEW"
"${COMPOSE[@]}" build
"${COMPOSE[@]}" up -d --remove-orphans

echo "Waiting for health (up to 5 minutes)..."
for i in $(seq 1 60); do
  if bash "$ROOT/scripts/deploy/healthcheck.sh" --quiet; then
    "${COMPOSE[@]}" ps
    echo "OK. Deployed $NEW. To roll back: bash scripts/deploy/deploy.sh $PREV"
    exit 0
  fi
  sleep 5
done
"${COMPOSE[@]}" ps
echo "NOT healthy after 5 minutes. Logs: docker compose -f docker-compose.prod.yml logs --tail 100"
echo "Roll back with: bash scripts/deploy/deploy.sh $PREV"
exit 1
