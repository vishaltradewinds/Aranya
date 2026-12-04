#!/bin/sh
# Uses the same temporary scoped-role fixture as db_login_probe.
# Run only after baseline acceptance in the disposable CI lab.
set -eu
[ "$COMPOSE_PROJECT_NAME" = aranya-ci-lab ] || exit 1
docker image inspect aranya-api-candidate >/dev/null
name=aranya-restricted-reduced
if docker container inspect "$name" >/dev/null 2>&1; then exit 1; fi
a=$(openssl rand -hex 32)
b=$(openssl rand -hex 32)
echo "::add-mask::$a"
echo "::add-mask::$b"
printf '{"aranya_read_a":"%s","aranya_read_b":"%s"}' "$a" "$b" |
docker compose -f compose.lab.yml exec -T api python -c 'import json,sys; from app.db import engine,RUNTIME; from app.db_login_probe import setup,ROLES; from app.schema_readiness import check_database; assert RUNTIME.integrated_lab and RUNTIME.simulation; check_database(engine,managed=True); p=json.load(sys.stdin); assert set(p)==set(ROLES) and all(len(x)==64 and all(c in "0123456789abcdef" for c in x) for x in p.values()); setup(engine,p)'
cleanup() {
    docker rm -f "$name" >/dev/null 2>&1 || true
    docker compose -f compose.lab.yml exec -T api python -c 'from app.db import engine,RUNTIME; from app.db_login_probe import cleanup; assert RUNTIME.integrated_lab and RUNTIME.simulation; cleanup(engine)'
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
export ARANYA_JWT_SECRET="$ARANYA_LAB_JWT_SECRET"
for index in 0 1; do
    if [ "$index" = 0 ]; then role=aranya_read_a; password=$a; else role=aranya_read_b; password=$b; fi
    export ARANYA_REDUCED_READ_URL="postgresql+psycopg://$role:$password@db:5432/aranya_lab"
    echo "::add-mask::$ARANYA_REDUCED_READ_URL"
    docker run -d --name "$name" --network aranya-ci-lab_default --read-only \
        --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges \
        -e ARANYA_REDUCED_READ_URL -e ARANYA_JWT_SECRET -e ARANYA_REDUCED_READ_FIXTURE=true \
        --entrypoint python aranya-api-candidate -m app.reduced_read_probe serve >/dev/null
    ready=0
    for i in $(seq 1 30); do
        if docker exec "$name" python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/health/ready",timeout=2).close()' >/dev/null 2>&1; then ready=1; break; fi
        sleep 1
    done
    test "$ready" = 1
    docker exec "$name" python -m app.reduced_read_probe check "$index"
    docker rm -f "$name" >/dev/null
done
