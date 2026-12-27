#!/usr/bin/env bash
# Exit 0 if every long-running service is healthy and the site answers. Use --quiet for scripts.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
QUIET=0; [ "${1:-}" = "--quiet" ] && QUIET=1
say() { [ "$QUIET" -eq 1 ] || echo "$@"; }
COMPOSE=(docker compose -f docker-compose.prod.yml --env-file .env)
rc=0
for svc in db redis api worker beat frontend caddy; do
  cid="$("${COMPOSE[@]}" ps -q "$svc" 2>/dev/null || true)"
  state="missing"
  [ -n "$cid" ] && state="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid")"
  say "$svc: $state"
  case "$state" in healthy|running) ;; *) rc=1 ;; esac
done
DOMAIN="$(grep -E '^DOMAIN=' .env | head -1 | cut -d= -f2- | sed 's/[[:space:]#].*//')"
if curl -fsS -m 10 "https://$DOMAIN/health" >/dev/null 2>&1; then say "https://$DOMAIN/health: ok"; else say "https://$DOMAIN/health: FAILED"; rc=1; fi
exit "$rc"
