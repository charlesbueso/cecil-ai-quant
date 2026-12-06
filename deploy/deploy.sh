#!/usr/bin/env bash
# One-command deploy of Cecil to the Pi Zero ("cecil") with health check and rollback.
#
#   deploy/deploy.sh             checks + build + ship backend and web/out + health check
#   deploy/deploy.sh --fast      skip local checks (tests, lint, build): ship what's there
#
# What it does on the Zero:
#   1. Snapshots the database and the current code into ~/cecil-releases/<stamp>/
#   2. Unpacks the new code, reinstalls the package, restarts cecil.service
#   3. Waits for /api/health and the web index; if either fails it restores the old code
#      (and the database, if the new code changed its schema) and restarts again.
# The last 8 releases are kept. Vercel serves the public site separately (vercel deploy --prod).
set -euo pipefail

HOST="${CECIL_HOST:-cecil}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FAST=0
[[ "${1:-}" == "--fast" ]] && FAST=1

say() { printf '\033[1m▸ %s\033[0m\n' "$*"; }

cd "$ROOT"
SHA="$(git rev-parse --short HEAD)$(git diff --quiet HEAD || echo '+dirty')"

if [[ $FAST == 0 ]]; then
  say "Lint + tests (backend)"
  PY="backend/.venv/Scripts/python"; [[ -x $PY ]] || PY="backend/.venv/bin/python"
  (cd backend && "../$PY" -m ruff check cecil tests && "../$PY" -m pytest -q)
  say "Typecheck + lint + build (web)"
  (cd web && npx tsc --noEmit && npx eslint src && npm run build --silent)
fi
[[ -f web/out/index.html ]] || { echo "web/out is missing: run npm run build in web/"; exit 1; }

say "Shipping $SHA to $HOST"
tar --exclude='.venv' --exclude='__pycache__' --exclude='*.pyc' --exclude='.pytest_cache' \
    --exclude='.ruff_cache' --exclude='.coverage' -czf - backend web/out deploy \
  | ssh -o BatchMode=yes "$HOST" 'mkdir -p ~/cecil-releases && cat > ~/cecil-releases/incoming.tgz'

ssh -o BatchMode=yes "$HOST" SHA="$SHA" bash -s <<'REMOTE'
set -euo pipefail
export CECIL_DATA_DIR="$HOME/cecil-data"
APP="$HOME/cecil"; REL="$HOME/cecil-releases"; PY="$APP/.venv/bin/python"
STAMP="$(date +%Y%m%d-%H%M%S)"; SNAP="$REL/$STAMP"
mkdir -p "$SNAP"

migrations() {
  "$PY" - <<'PY'
import os, sqlite3
c = sqlite3.connect(os.path.join(os.environ["CECIL_DATA_DIR"], "cecil.sqlite3"))
print(c.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0])
PY
}

restarts() { systemctl show -p NRestarts --value cecil 2>/dev/null || echo 0; }

healthy() {
  # Up to 90 s for a slow start, but a crash loop (3 restarts) fails fast to cut downtime.
  local r0; r0="$(restarts)"
  for _ in $(seq 1 45); do
    if curl -fsS -m 3 http://127.0.0.1:8000/api/health >/dev/null 2>&1 \
       && curl -fsS -m 3 -o /dev/null http://127.0.0.1:8000/ 2>/dev/null; then
      return 0
    fi
    if (( $(restarts) - r0 >= 3 )); then
      echo "  crash loop detected"
      return 1
    fi
    sleep 2
  done
  return 1
}

echo "  snapshot → $SNAP"
"$PY" -c "import sys; from pathlib import Path; from cecil import db; db.backup_to(Path(sys.argv[1]))" \
  "$SNAP/cecil.sqlite3"
tar -czf "$SNAP/code.tgz" -C "$APP" backend web/out
cp "$APP/backend/pyproject.toml" "$SNAP/pyproject.toml"
cp /etc/systemd/system/cecil.service "$SNAP/cecil.service"
cat "$APP/RELEASE" > "$SNAP/RELEASE" 2>/dev/null || echo unknown > "$SNAP/RELEASE"
BEFORE="$(migrations)"

echo "  unpack + install"
rm -rf "$APP/backend" "$APP/web/out"
tar -xzf "$REL/incoming.tgz" -C "$APP"
# Editable install: code changes need no pip, only dependency changes do (pip is slow on the Zero).
DEPS_CHANGED=0
if cmp -s "$APP/backend/pyproject.toml" "$SNAP/pyproject.toml"; then
  echo "  dependencies unchanged — skipping pip"
else
  DEPS_CHANGED=1
  "$APP/.venv/bin/pip" install -q --prefer-binary -e "$APP/backend"
fi
echo "$SHA $(date -Is)" > "$APP/RELEASE"
if ! cmp -s "$APP/deploy/cecil.service" /etc/systemd/system/cecil.service; then
  echo "  service unit changed — installing"
  sudo -n cp "$APP/deploy/cecil.service" /etc/systemd/system/cecil.service
  sudo -n systemctl daemon-reload
fi

sudo -n systemctl restart cecil
if healthy; then
  echo "  ✓ healthy: $SHA (migrations $BEFORE → $(migrations))"
  rm -f "$REL/incoming.tgz"
  ls -1d "$REL"/2* 2>/dev/null | head -n -8 | xargs -r rm -rf
  exit 0
fi

echo "  ✗ health check failed — rolling back to $(cat "$SNAP/RELEASE")"
sudo -n journalctl -u cecil -n 30 --no-pager || true
sudo -n systemctl stop cecil
rm -rf "$APP/backend" "$APP/web/out"
tar -xzf "$SNAP/code.tgz" -C "$APP"
if [[ $DEPS_CHANGED == 1 ]]; then
  "$APP/.venv/bin/pip" install -q --prefer-binary -e "$APP/backend"
fi
cp "$SNAP/RELEASE" "$APP/RELEASE"
rm -f "$REL/incoming.tgz"
if ! cmp -s "$SNAP/cecil.service" /etc/systemd/system/cecil.service; then
  sudo -n cp "$SNAP/cecil.service" /etc/systemd/system/cecil.service
  sudo -n systemctl daemon-reload
fi
if [[ "$(migrations 2>/dev/null || echo x)" != "$BEFORE" ]]; then
  echo "  schema changed — restoring the database snapshot"
  rm -f "$CECIL_DATA_DIR/cecil.sqlite3-wal" "$CECIL_DATA_DIR/cecil.sqlite3-shm"
  cp "$SNAP/cecil.sqlite3" "$CECIL_DATA_DIR/cecil.sqlite3"
fi
sudo -n systemctl start cecil
healthy && echo "  rollback is healthy" || echo "  ROLLBACK ALSO UNHEALTHY — check journalctl -u cecil"
exit 1
REMOTE

say "Public check"
curl -fsS -m 10 https://cecil.carlosbuesojr.com/api/health && echo
