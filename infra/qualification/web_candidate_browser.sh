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
api_image=aranya-api-qualification
api_expected=''
case "${ARANYA_PAIR_WOLFI:-0}" in
    0) ;;
    1)
        test "${GITHUB_ACTIONS:-false}" = true
        read -r api_expected api_user < wolfi-qualification/image.txt
        test "$api_user" = 10001:10001
        api_image=aranya-api-wolfi-diagnostic
        test "$(docker image inspect --format '{{.Id}}' "$api_image")" = "$api_expected"
        export COMPOSE_PROJECT_NAME=aranya-wolfi-pair-ci
        ;;
    *) exit 1 ;;
esac
compose=(docker compose -f compose.lab.yml -f "$work/override.yml")
cleanup() {
    rc=$?
    trap - EXIT
    if [ -n "$cid" ]; then docker rm -f "$cid" >/dev/null 2>&1 || rc=1; fi
    "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || rc=1
    rm -rf "$work"
    exit "$rc"
}
trap cleanup EXIT
cat > "$work/override.yml" <<YAML
services:
  api:
    image: $api_image
    pull_policy: never
  migrate:
    image: $api_image
    pull_policy: never
YAML
if [ -n "$api_expected" ]; then
    cat > "$work/override.yml" <<YAML
services:
  api:
    image: $api_image
    pull_policy: never
    read_only: true
    tmpfs:
      - /tmp:rw,nosuid,nodev,size=64m
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
  migrate:
    image: $api_image
    pull_policy: never
    read_only: true
    tmpfs:
      - /tmp:rw,nosuid,nodev,size=64m
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
YAML
fi
# Match the ID and user recorded by the completed strict diagnostic scan.
read -r candidate user < qualification/web-openssl-image.txt
test "$user" = 65532:65532
test "$(docker image inspect --format '{{.Id}}' aranya-web-openssl-diagnostic)" = "$candidate"
test "$(docker image inspect --format '{{.Id}}' "$candidate")" = "$candidate"
"${compose[@]}" config --quiet
"${compose[@]}" up -d --wait --wait-timeout 120 db
"${compose[@]}" run --rm --no-deps migrate
"${compose[@]}" up -d --no-build --no-deps --wait --wait-timeout 120 api
api_cid=$("${compose[@]}" ps -q api)
test -n "$api_cid"
if [ -n "$api_expected" ]; then
    test "$(docker inspect --format '{{.Image}}' "$api_cid")" = "$api_expected"
    test "$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$api_cid")" = true
fi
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
if [ -n "$api_expected" ]; then
    test "$(docker inspect --format '{{.Image}}' "$api_cid")" = "$api_expected"
    test "$(docker inspect --format '{{.Image}}' "$cid")" = "$candidate"
    printf 'api %s\nweb %s\n' "$api_expected" "$candidate" > qualification/paired-image-identities.txt
    echo 'WOLFI_PATCHED_WEB_PAIRED_BROWSER_ACCEPTANCE_PASSED (synthetic; no release authority)'
fi
