#!/usr/bin/env bash
# Post-pull deploy: install deps, migrate, collectstatic, rebuild frontend, restart services.
# Usage: ./deploy.sh [--pull] [--skip-frontend] [--skip-backend]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
ENV_FILE="$BACKEND/.env.production"
SERVICES=(thimitech-portfolio thimitech-portfolio-celery-worker thimitech-portfolio-celery-beat)

PULL=0; SKIP_FE=0; SKIP_BE=0
for arg in "$@"; do
  case "$arg" in
    --pull) PULL=1 ;;
    --skip-frontend) SKIP_FE=1 ;;
    --skip-backend) SKIP_BE=1 ;;
    -h|--help) sed -n '2,3p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

step() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

if [ "$PULL" -eq 1 ]; then
  step "git pull"
  git -C "$ROOT" pull --ff-only
fi

if [ "$SKIP_BE" -eq 0 ]; then
  step "Backend: load production env"
  set -a; . "$ENV_FILE"; set +a

  cd "$BACKEND"
  step "Backend: install requirements"
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python .venv/bin/python -r requirements.txt
  else
    .venv/bin/pip install -r requirements.txt
  fi

  step "Backend: migrate"
  .venv/bin/python manage.py migrate --noinput

  step "Backend: collectstatic"
  .venv/bin/python manage.py collectstatic --noinput
fi

if [ "$SKIP_FE" -eq 0 ]; then
  step "Frontend: install + build"
  cd "$FRONTEND"
  if [ -f package-lock.json ]; then npm ci; else npm install; fi
  # build-only: type-check/lint run separately via npm scripts
  if npm run | grep -q 'build-only'; then npm run build-only; else npm run build; fi
fi

step "Restart services"
systemctl daemon-reload
systemctl restart "${SERVICES[@]}"
sleep 2

step "Service status"
failed=0
for s in "${SERVICES[@]}"; do
  if systemctl is-active --quiet "$s"; then
    echo "  ok      $s"
  else
    echo "  FAILED  $s  (journalctl -u $s -n 50)"; failed=1
  fi
done

[ "$failed" -eq 0 ] && step "Deploy complete" || { echo "Deploy finished with failures" >&2; exit 1; }
