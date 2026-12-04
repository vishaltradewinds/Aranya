#!/bin/sh
# Existing actor fixture is installed by restricted_runtime_probe immediately before this step.
# Never use against a managed or production database.
set -eu
[ "$COMPOSE_PROJECT_NAME" = aranya-ci-lab ] || exit 1
docker image inspect aranya-api-candidate >/dev/null
for name in aranya-reduced-field aranya-reduced-reviewer; do
    if docker container inspect "$name" >/dev/null 2>&1; then exit 1; fi
done
a=$(openssl rand -hex 24)
b=$(openssl rand -hex 24)
echo "::add-mask::$a"
echo "::add-mask::$b"
printf '{"aranya_probe_field":"%s","aranya_probe_reviewer":"%s"}' "$a" "$b" |
docker compose -f compose.lab.yml exec -T api python -c '
import json,sys
from app.db import engine,RUNTIME
from app.db_security_probe import identity,require,scalar
from app.restricted_runtime_probe import ACTOR_LOGINS
require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Lab required")
p=json.load(sys.stdin)
require(set(p)==set(ACTOR_LOGINS) and all(len(x)==48 and all(c in "0123456789abcdef" for c in x) for x in p.values()),"Invalid disposable credential")
try:
    with engine.begin() as c:
        identity(c)
        for login,password in p.items():
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r AND rolcanlogin AND NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)",{"r":login})==1,"Expected restricted login")
            c.exec_driver_sql("ALTER ROLE "+login+" PASSWORD "+chr(39)+password+chr(39))
except Exception:
    raise RuntimeError("Disposable actor credential preparation failed") from None
'
cleanup() {
    docker rm -f aranya-reduced-field aranya-reduced-reviewer >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
export ARANYA_JWT_SECRET="$ARANYA_LAB_JWT_SECRET"
for actor in field reviewer; do
    if [ "$actor" = field ]; then role=aranya_probe_field; password=$a; else role=aranya_probe_reviewer; password=$b; fi
    export ARANYA_REDUCED_DOSSIER_URL="postgresql+psycopg://$role:$password@db:5432/aranya_lab"
    echo "::add-mask::$ARANYA_REDUCED_DOSSIER_URL"
    docker run -d --name "aranya-reduced-$actor" --network aranya-ci-lab_default --read-only \
        --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges \
        -e ARANYA_REDUCED_DOSSIER_URL -e ARANYA_JWT_SECRET -e ARANYA_REDUCED_DOSSIER_FIXTURE=true \
        --entrypoint python aranya-api-candidate -m app.reduced_dossier_probe serve >/dev/null
done
# Separate short-lived client, with signing secret but no database URL.
docker run --rm --network aranya-ci-lab_default --read-only --cap-drop ALL \
    --security-opt no-new-privileges -e ARANYA_JWT_SECRET \
    --entrypoint python aranya-api-candidate -m app.reduced_dossier_probe check
# Actor roles and synthetic records are removed with the disposable CI DB volume.
