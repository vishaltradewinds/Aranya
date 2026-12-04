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
bundle=''
cleanup() {
    if [ -n "$bundle" ]; then rm -f "$bundle"; fi
    docker rm -f aranya-reduced-field aranya-reduced-reviewer >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
# Offline disposable issuer: never export the private key.
bundle=$(mktemp)
docker run --rm -i --network none --read-only --cap-drop ALL \
    --security-opt no-new-privileges --entrypoint python aranya-api-candidate - <<'PY' > "$bundle"
import json,time,jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.department_token import ISSUER,AUDIENCE,DOSSIER_AUDIENCE,KEY_ID
from app.restricted_runtime_probe import ORG,FIELD,REVIEWER
key=Ed25519PrivateKey.generate()
pub=key.public_key().public_bytes_raw()
now=int(time.time())
header={'kid':KEY_ID}
def claims(user,role):
    return dict(sub=user,org=ORG,role=role,iat=now,exp=now+300,iss=ISSUER,aud=DOSSIER_AUDIENCE)
def sign(payload,key=key,headers=header):
    return jwt.encode(payload,key,algorithm='EdDSA',headers=headers)
base=claims(FIELD,'FOREST_FIELD')
tokens=dict(field=sign(base),reviewer=sign(claims(REVIEWER,'FOREST_SUPERVISOR')),
    forged=sign(claims(REVIEWER,'FOREST_FIELD')),
    wrong_signature=sign(base,Ed25519PrivateKey.generate()),
    wrong_issuer=sign(dict(base,iss='wrong')),
    wrong_audience=sign(dict(base,aud=AUDIENCE)),
    expired=sign(dict(base,iat=now-301,exp=now-1)),
    excess_lifetime=sign(dict(base,exp=now+301)),
    wrong_kid=sign(base,headers={'kid':'wrong'}),
    hs256=jwt.encode(base,pub,algorithm='HS256',headers=header))
print(json.dumps(dict(public=pub.hex(),tokens=tokens)))
PY
python3 - "$bundle" <<'PY'
import json,sys
for token in json.load(open(sys.argv[1]))['tokens'].values():
    print('::add-mask::'+token)
PY
ARANYA_SYNTHETIC_DOSSIER_VERIFY_KEY=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["public"])' "$bundle")
export ARANYA_SYNTHETIC_DOSSIER_VERIFY_KEY
for actor in field reviewer; do
    if [ "$actor" = field ]; then role=aranya_probe_field; password=$a; else role=aranya_probe_reviewer; password=$b; fi
    export ARANYA_REDUCED_DOSSIER_URL="postgresql+psycopg://$role:$password@db:5432/aranya_lab"
    echo "::add-mask::$ARANYA_REDUCED_DOSSIER_URL"
    docker run -d --name "aranya-reduced-$actor" --network aranya-ci-lab_default --read-only \
        --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges \
        -e ARANYA_REDUCED_DOSSIER_URL -e ARANYA_SYNTHETIC_DOSSIER_VERIFY_KEY -e ARANYA_REDUCED_DOSSIER_FIXTURE=true \
        -e ARANYA_ENV=test -e ARANYA_SIMULATION=true \
        --entrypoint python aranya-api-candidate -m app.reduced_dossier_probe serve >/dev/null
done
# Separate client receives signed tokens, never signing key or DB credentials.
docker run --rm -i --network aranya-ci-lab_default --read-only --cap-drop ALL \
    --security-opt no-new-privileges -e ARANYA_SYNTHETIC_DOSSIER_VERIFY_KEY \
    -e ARANYA_REDUCED_DOSSIER_FIXTURE=true -e ARANYA_ENV=test -e ARANYA_SIMULATION=true \
    --entrypoint python aranya-api-candidate -m app.reduced_dossier_probe check < "$bundle"
# Actor roles and synthetic records are removed with the disposable CI DB volume.
