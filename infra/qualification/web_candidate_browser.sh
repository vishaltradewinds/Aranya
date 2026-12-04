#!/bin/bash
# Synthetic qualification only; no persistent environment or image promotion.
set -euo pipefail
test -n "$RUNNER_TEMP"
test -d qualification
work=$(mktemp -d "$RUNNER_TEMP/aranya-patched-browser.XXXXXX")
cid=''
export ARANYA_LAB_DB_PASSWORD=$(openssl rand -hex 32)
export ARANYA_LAB_JWT_SECRET=$(openssl rand -hex 32)
echo "::add-mask::$ARANYA_LAB_DB_PASSWORD"
echo "::add-mask::$ARANYA_LAB_JWT_SECRET"
compose=(docker compose -f compose.lab.yml -f "$work/override.yml")
cleanup() {
    if [ -n "$cid" ]; then docker rm -f "$cid" >/dev/null 2>&1 || true; fi
    "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
    rm -rf "$work"
}
trap cleanup EXIT
cat > "$work/override.yml" <<'YAML'
services:
  api:
    image: aranya-api-qualification
    pull_policy: never
  migrate:
    image: aranya-api-qualification
    pull_policy: never
YAML
# Match the ID and user recorded by the completed strict diagnostic scan.
read -r candidate user < qualification/web-openssl-image.txt
test "$user" = 65532:65532
test "$(docker image inspect --format '{{.Id}}' aranya-web-openssl-diagnostic)" = "$candidate"
test "$(docker image inspect --format '{{.Id}}' "$candidate")" = "$candidate"
"${compose[@]}" config --quiet
"${compose[@]}" up -d --wait --wait-timeout 120 db
"${compose[@]}" run --rm --no-deps migrate
"${compose[@]}" up -d --no-build --no-deps --wait --wait-timeout 120 api
"${compose[@]}" exec -T api python -m app.lab_demo
# Loopback exposure, no access to the lab DB network; browser uses the
# already qualified loopback API URL embedded in the built application.
cid=$(docker run -d --cap-drop ALL --security-opt no-new-privileges -p 127.0.0.1:3000:3000 "$candidate")
test "$(docker inspect --format '{{.Image}}' "$cid")" = "$candidate"
ready=0
for i in $(seq 1 30); do
    if curl -fsS http://127.0.0.1:3000/forest -o /dev/null; then ready=1; break; fi
    sleep 1
done
test "$ready" = 1
python -m venv "$work/browser"
"$work/browser/bin/python" -m pip install playwright==1.51.0
"$work/browser/bin/python" -m playwright install --with-deps chromium
"$work/browser/bin/python" frontend/tests/patched_candidate_browser.py | tee qualification/web-openssl-browser.txt
printf '%s\n' "$candidate" > qualification/web-openssl-browser-image.txt
