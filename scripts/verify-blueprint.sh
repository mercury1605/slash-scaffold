#!/usr/bin/env bash
# Deterministic, LLM-free check of a blueprint's reference files.
# Renders a blueprint the way /scaffold would (native init + files) into a fresh folder,
# then runs the blueprint's Verify commands. Used locally and in CI.
#
# Usage: scripts/verify-blueprint.sh <stack> <architecture> [database] [out-dir]
#   stack:        fastapi | nextjs-fullstack | nestjs-api | react-spa
#                 | fastapi+react-spa | nestjs-api+react-spa (monorepo, sqlite only)
#   architecture: modular-monolith | layered
#   database:     sqlite (default) | none | postgres
# Environment: HARNESS_LEVEL=minimal|standard|full (default full), TEAM=1|0 (default 1),
#   ROLES=none|review (default review; ignored at the minimal level)
#   APP_ONLY=1 builds one app of a monorepo: no harness, only the blueprint's verify commands.
set -euo pipefail

STACK=${1:?stack}
ARCH=${2:?architecture}
DB=${3:-sqlite}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BP="$ROOT/skills/scaffold/blueprints/$STACK"
NAME="demo-${STACK}-${ARCH}"
OUT=${4:-$(mktemp -d)/$NAME}

API=""
if [[ "$STACK" == *+react-spa ]]; then
  API=${STACK%+react-spa}
  [ "$DB" = sqlite ] || { echo "the monorepo layout uses sqlite only" >&2; exit 2; }
  BP="$ROOT/skills/scaffold/blueprints/$API"
fi
[ -d "$BP/$ARCH" ] || { echo "unknown stack/architecture: $STACK/$ARCH" >&2; exit 2; }
rm -rf "$OUT"; mkdir -p "$(dirname "$OUT")"

copy_tree() { # copy_tree <src> <dst>: copy files, refusing to overwrite (same rule as retrofit)
  (cd "$1" && find . -type f) | while read -r f; do
    dst="$2/${f#./}"
    case "$dst" in
      */gitignore) dst="${dst%gitignore}.gitignore" ;;
      */dockerignore) dst="${dst%dockerignore}.dockerignore" ;;
    esac
    mkdir -p "$(dirname "$dst")"
    cp "$1/$f" "$dst"
  done
}

substitute() { # substitute placeholders in text files
  find "$OUT" -type f \( -name '*.py' -o -name '*.ts' -o -name '*.tsx' -o -name '*.md' -o -name '*.json' \
    -o -name '*.toml' -o -name '.env.example' -o -name '*.yml' \) -not -path '*/node_modules/*' -not -path '*/.venv/*' \
    -print0 | xargs -0 sed -i "s|{{PROJECT_NAME}}|$NAME|g; s|{{DEFAULT_DATABASE_URL}}|$DB_URL|g"
}

step() { echo; echo "=== $1: $2"; local t0=$SECONDS; bash -c "$2" </dev/null; echo "--- $1 passed in $((SECONDS - t0))s"; }

# Render the AI harness exactly as /scaffold does, check its structure, then run the verify
# commands it lists, so CLAUDE.md, /verify and settings.json are tested together with the code.
harness_and_verify() {
  if [ "${APP_ONLY:-0}" = 1 ]; then verify_steps "$BP/harness.json"; return; fi
  local team_flag=""; [ "${TEAM:-1}" = 1 ] && team_flag="--team"
  python3 "$ROOT/skills/scaffold/scripts/render_harness.py" --blueprint-dir "$BP" --arch "$ARCH" --db "$DB" \
    --level "${HARNESS_LEVEL:-full}" $team_flag $(roles_flag) --name "$NAME" --out "$OUT"
  uv run -q --no-project --with pyyaml python "$ROOT/scripts/check_harness.py" "$OUT"
  verify_steps "$BP/harness.json"
}

roles_flag() { [ "${HARNESS_LEVEL:-full}" = minimal ] || echo "--roles ${ROLES:-review}"; }

# Run every verify command of a harness.json (or a {"verify": [...]} file), in order.
verify_steps() {
  while IFS=$'\t' read -r name cmd; do step "$name" "$cmd"; done < <(python3 -c '
import json, sys
for s in json.load(open(sys.argv[1]))["verify"]: print(s["name"] + "\t" + s["run"])' "$1" | tr -d '\r')
}

# Both apps built and verified alone, then the root harness and its prefixed commands, then the contract.
monorepo() {
  local self="$ROOT/scripts/verify-blueprint.sh" web="$ROOT/skills/scaffold/blueprints/react-spa"
  APP_ONLY=1 bash "$self" "$API" "$ARCH" sqlite "$OUT/apps/api"
  APP_ONLY=1 bash "$self" react-spa "$ARCH" none "$OUT/apps/web"
  rm -rf "$OUT"/apps/*/.github
  cd "$OUT"
  local apps=(--app "api=$BP" --app "web=$web")
  python3 "$ROOT/skills/scaffold/scripts/render_harness.py" "${apps[@]}" --arch "$ARCH" --ci \
    --level "${HARNESS_LEVEL:-full}" --team $(roles_flag) --name "$NAME" --out "$OUT"
  uv run -q --no-project --with pyyaml python "$ROOT/scripts/check_harness.py" "$OUT"
  uv run -q --no-project --with pyyaml python -c 'import sys, yaml; yaml.safe_load(open(sys.argv[1]))' \
    .github/workflows/ci.yml
  python3 -c '
import json, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
import render_harness as r
print(json.dumps(r.compose({"api": Path(sys.argv[2]), "web": Path(sys.argv[3])}, sys.argv[4])))' \
    "$ROOT/skills/scaffold/scripts" "$BP" "$web" "$ARCH" > "$OUT/.composed.json"
  verify_steps "$OUT/.composed.json"
  rm "$OUT/.composed.json"
  local start="uv --directory apps/api run fastapi run app/main.py --port 3998"
  [ "$API" = nestjs-api ] && start="npm --prefix apps/api run start:prod"
  step contract "PORT=3998 python3 $ROOT/scripts/check_contract.py http://localhost:3998 -- $start"
}

if [ -n "$API" ]; then
  monorepo
  echo; echo "All verify steps passed for $STACK/$ARCH/$DB in $OUT"
  exit 0
fi

case "$STACK" in
  fastapi)
    case "$DB" in
      sqlite) DB_URL="sqlite:///./app.db" ;;
      none) DB_URL="sqlite://" ;;
      postgres) DB_URL="postgresql+psycopg://app:app@localhost:5432/app" ;;
    esac
    mkdir -p "$OUT" && cd "$OUT"
    uv init --bare --name "$NAME" --python 3.12 --no-workspace
    uv add "fastapi[standard]" sqlmodel pydantic-settings
    [ "$DB" = postgres ] && uv add "psycopg[binary]"
    uv add --dev pytest ruff mypy
    copy_tree "$BP/common" "$OUT"
    copy_tree "$BP/$ARCH" "$OUT"
    [ "$DB" = postgres ] && copy_tree "$BP/docker" "$OUT"
    copy_tree "$BP/ci" "$OUT"
    cat pyproject.tools.toml >> pyproject.toml && rm pyproject.tools.toml
    substitute
    step install "uv sync"
    harness_and_verify
    SMOKE_DB="sqlite://"
    if [ "$DB" = postgres ]; then
      step db-up "docker compose up -d --wait db"
      trap 'cd "$OUT" && docker compose down -v >/dev/null 2>&1 || true' EXIT
      SMOKE_DB="$DB_URL"
    fi
    step smoke "DATABASE_URL=$SMOKE_DB uv run python -c \"
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as c:
    r = c.get('/api/health'); assert r.status_code == 200 and r.json()['status'] == 'ok', r.text
print('health ok')\""
    ;;
  nextjs-fullstack|nestjs-api|react-spa)
    case "$DB" in
      sqlite) DB_URL="file:./dev.db" ;;
      none) DB_URL=":memory:" ;;
      postgres) DB_URL="postgres://app:app@localhost:5432/app" ;;
    esac
    source "$BP/render.sh"
    ;;
  *) echo "unknown stack: $STACK" >&2; exit 2 ;;
esac

echo; echo "All verify steps passed for $STACK/$ARCH/$DB in $OUT"
