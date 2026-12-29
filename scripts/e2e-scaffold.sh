#!/usr/bin/env bash
# End-to-end check of the real /scaffold skill: runs Claude Code headless, then verifies the result
# independently of what Claude reported. Costs API tokens (roughly $0.5 to $1.5 per run).
#
# Usage: scripts/e2e-scaffold.sh   (sets up the harness in a fresh create-next-app project)
# Needs: claude (logged in or ANTHROPIC_API_KEY), node, uv, python3. Optional env:
#   E2E_DIR=<dir>   work folder (default: a fresh temp dir)    E2E_BUDGET=<usd>  (default 4)
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=${E2E_DIR:-$(mktemp -d)}
BUDGET=${E2E_BUDGET:-4}
mkdir -p "$WORK"

fail() { echo "E2E FAIL: $*" >&2; exit 1; }

# Pre-approve exactly what a scaffold run needs; nothing destructive and no network tools.
ALLOWED=(
  "Bash(python3 *)" "Bash(uv *)" "Bash(npm *)" "Bash(npx *)" "Bash(node *)" "Bash(curl *)"
  "Bash(ls*)" "Bash(cat *)" "Bash(mkdir *)" "Bash(cp *)" "Bash(mv *)" "Bash(rm *)" "Bash(sed *)"
  "Bash(git status*)" "Bash(git diff*)" "Bash(diff *)" "Bash(docker compose *)" "Bash(kill *)" "Bash(pkill *)"
)

run_claude() { # run_claude <prompt> <log>
  ( cd "$PROJECT" && claude --plugin-dir "$ROOT" -p "$1" --permission-mode acceptEdits \
      --max-budget-usd "$BUDGET" --allowedTools "${ALLOWED[@]}" --output-format json </dev/null ) > "$2" || fail "claude exited non-zero, see $2"
  jq -e 'has("result")' "$2" >/dev/null || fail "no result in $2"
  echo "claude run: cost=$(jq -r .total_cost_usd "$2") turns=$(jq -r .num_turns "$2")"
}

check_lock() {
  local lock="$PROJECT/scaffold.lock.json"
  [ -f "$lock" ] || fail "scaffold.lock.json missing"
  jq -e '.lockVersion == 1 and .mode == "retrofit" and .verify.status == "passed"
      and (.verify.results | length > 0) and all(.verify.results[]; .exitCode == 0)' "$lock" >/dev/null \
    || { jq . "$lock"; fail "lock file does not record a passed verify"; }
}

check_harness() {
  for f in CLAUDE.md docs/architecture.md .claude/settings.json .claude/skills/check/SKILL.md .claude/skills/plan-feature/SKILL.md; do
    [ -f "$PROJECT/$f" ] || [ -f "$PROJECT/$f.scaffold-proposed" ] || fail "missing $f"
  done
  uv run -q --no-project --with pyyaml python "$ROOT/scripts/check_harness.py" "$PROJECT"
}

PROJECT="$WORK/e2e-retrofit"; rm -rf "$PROJECT"; mkdir -p "$WORK"
( cd "$WORK" && CI=1 npx -y create-next-app@16 e2e-retrofit --ts --tailwind --eslint --app --src-dir --import-alias "@/*" \
    --use-npm --disable-git --no-react-compiler --no-agents-md --no-agent-feedback --yes </dev/null >/dev/null 2>&1 )
printf '# Mine\n\nAlways use tabs.\n' > "$PROJECT/CLAUDE.md"
mkdir -p "$PROJECT/.claude" && echo '{"permissions":{"allow":["Bash(make *)"]},"model":"opus"}' > "$PROJECT/.claude/settings.json"
( cd "$PROJECT" && git init -q && git add -A && git -c user.email=e2e@example.com -c user.name=e2e commit -qm init )
run_claude "/slash-scaffold:scaffold harness=standard team=solo --yes" "$WORK/retrofit.json"
# The user's tracked files must be untouched, and the proposals must keep the user's settings.
[ -z "$(cd "$PROJECT" && git diff --name-only)" ] || fail "tracked files were modified: $(cd "$PROJECT" && git diff --name-only)"
[ "$(cat "$PROJECT/CLAUDE.md")" = "$(printf '# Mine\n\nAlways use tabs.')" ] || fail "CLAUDE.md changed"
[ -f "$PROJECT/.claude/rules/slash-scaffold.md" ] || fail ".claude/rules/slash-scaffold.md missing"
[ ! -e "$PROJECT/CLAUDE.md.scaffold-proposed" ] || fail "an existing project must not get a CLAUDE.md proposal"
jq -e '.model == "opus" and (.permissions.allow | index("Bash(make *)"))' "$PROJECT/.claude/settings.json.scaffold-proposed" >/dev/null \
  || fail "settings proposal lost the user's settings"
check_lock
check_harness

echo "E2E OK (work dir: $WORK)"
