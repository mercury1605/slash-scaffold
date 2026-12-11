#!/usr/bin/env bash
# Deterministic, LLM-free check of a blueprint's reference files.
# Renders a blueprint the way /scaffold would (native init + files) into a fresh folder,
# then runs the blueprint's Verify commands. Used locally and in CI.
#
# Usage: scripts/verify-blueprint.sh <stack> <architecture> [database] [out-dir]
#   stack:        fastapi | nextjs-fullstack | nestjs-api | react-spa
#   architecture: modular-monolith | layered
#   database:     sqlite (default) | none | postgres
# Environment: HARNESS_LEVEL=minimal|standard|full (default full), TEAM=1|0 (default 1)
set -euo pipefail

STACK=${1:?stack}
ARCH=${2:?architecture}
DB=${3:-sqlite}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BP="$ROOT/skills/scaffold/blueprints/$STACK"
NAME="demo-${STACK}-${ARCH}"
OUT=${4:-$(mktemp -d)/$NAME}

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
  local team_flag=""; [ "${TEAM:-1}" = 1 ] && team_flag="--team"
  python3 "$ROOT/skills/scaffold/scripts/render_harness.py" --blueprint-dir "$BP" --arch "$ARCH" --db "$DB" \
    --level "${HARNESS_LEVEL:-full}" $team_flag --name "$NAME" --out "$OUT"
  uv run -q --no-project --with pyyaml python "$ROOT/scripts/check_harness.py" "$OUT"
  while IFS=$'\t' read -r name cmd; do step "$name" "$cmd"; done < <(python3 -c '
import json, sys
for s in json.load(open(sys.argv[1]))["verify"]: print(s["name"] + "\t" + s["run"])' "$BP/harness.json")
}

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
