# Sourced by scripts/verify-blueprint.sh. Expects: BP ARCH DB DB_URL NAME OUT, and copy_tree/substitute/step.
case "$DB" in postgres) DB_VARIANT=db-postgres; TEST_DB_URL="pglite://memory" ;; *) DB_VARIANT=db-sqlite; TEST_DB_URL=":memory:" ;; esac

mkdir -p "$(dirname "$OUT")"
cd "$(dirname "$OUT")"
CI=1 npx -y @nestjs/cli@12 new "$(basename "$OUT")" --package-manager npm --skip-git --skip-install --skip-skills \
  --no-observe --no-interactive </dev/null
cd "$OUT"
# Replace the sample app and the e2e setup; remove the agent files Nest writes (the harness writes CLAUDE.md).
rm -rf src/app.* test vitest.config.e2e.ts AGENTS.md CLAUDE.md vitest.config.ts src/main.ts
copy_tree "$BP/common" "$OUT"
cat gitignore.append >> .gitignore
rm -f gitignore.append

npm install                              # .npmrc (from common/) works around the npm 10 peer-dependency crash
npm install drizzle-orm zod
if [ "$DB" = postgres ]; then npm install postgres; npm install -D @electric-sql/pglite; else npm install @libsql/client; fi
npm install -D drizzle-kit

copy_tree "$BP/$ARCH" "$OUT"
copy_tree "$BP/$DB_VARIANT" "$OUT"
[ "$DB" = postgres ] && copy_tree "$BP/docker" "$OUT"
copy_tree "$BP/ci" "$OUT"

npm pkg set scripts.lint="oxlint --type-aware src/" scripts.typecheck="tsc --noEmit" \
  scripts.format="prettier --write \"src/**/*.ts\"" scripts.format:check="prettier --check \"src/**/*.ts\"" \
  scripts.db:generate="drizzle-kit generate"
npm pkg delete scripts.test:e2e scripts.test:debug scripts.test:cov scripts.deploy
sed -i "s|{{TEST_DATABASE_URL}}|$TEST_DB_URL|g" vitest.setup.ts
substitute
npx drizzle-kit generate --name init

step install "npm install"
harness_and_verify
if [ "$DB" = postgres ]; then
  step db-up "docker compose up -d --wait db"
  trap 'cd "$OUT" && docker compose down -v >/dev/null 2>&1 || true' EXIT
fi
[ "${APP_ONLY:-0}" = 1 ] || step smoke "PORT=3999 setsid npm run start:prod >/tmp/nest-smoke.log 2>&1 & pid=\$!; trap 'kill -- -\$pid 2>/dev/null' EXIT;
  for i in \$(seq 1 30); do curl -sf localhost:3999/api/health && exit 0; sleep 1; done; cat /tmp/nest-smoke.log; exit 1"
