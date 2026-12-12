# Sourced by scripts/verify-blueprint.sh. Expects: BP ARCH DB DB_URL NAME OUT, and copy_tree/substitute/step.
# There is no database in this blueprint (DB is always "none"): tasks live in localStorage.
mkdir -p "$(dirname "$OUT")"
cd "$(dirname "$OUT")"
CI=1 npx -y create-vite@9 "$(basename "$OUT")" --template react-ts --no-interactive --no-immediate </dev/null
cd "$OUT"
# Replace the sample app; keep index.html, the favicon, tsconfig files and .oxlintrc.json from the template.
rm -rf README.md src/App.tsx src/App.css src/index.css src/main.tsx src/assets public/icons.svg
sed -i "s|<title>.*</title>|<title>$NAME</title>|" index.html

npm install zod
npm install -D vitest jsdom @testing-library/react @testing-library/jest-dom @testing-library/user-event prettier

copy_tree "$BP/common" "$OUT"
copy_tree "$BP/$ARCH" "$OUT"
copy_tree "$BP/ci" "$OUT"
cat gitignore.append >> .gitignore && rm gitignore.append

npm pkg set scripts.typecheck="tsc -b" scripts.test="vitest run" scripts.test:watch="vitest" \
  scripts.format="prettier --write \"src/**/*.{ts,tsx,css}\"" scripts.format:check="prettier --check \"src/**/*.{ts,tsx,css}\""
substitute

step install "npm install"
harness_and_verify
[ "${APP_ONLY:-0}" = 1 ] || step smoke "setsid npx vite preview --port 3999 --strictPort >/tmp/vite-smoke.log 2>&1 & pid=\$!; trap 'kill -- -\$pid 2>/dev/null' EXIT;
  for i in \$(seq 1 30); do curl -sf localhost:3999/health.json && exit 0; sleep 1; done; cat /tmp/vite-smoke.log; exit 1"
