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
bundle=''
cleanup() {
    if [ -n "$bundle" ]; then rm -f "$bundle"; fi
    docker rm -f "$name" >/dev/null 2>&1 || true
    docker compose -f compose.lab.yml exec -T api python -c 'from app.db import engine,RUNTIME; from app.db_login_probe import cleanup; assert RUNTIME.integrated_lab and RUNTIME.simulation; cleanup(engine)'
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
# A separate, offline issuer generates the signing key in memory. Only signed
# synthetic tokens and the public key leave its short-lived process.
bundle=$(mktemp)
docker run --rm -i --network none --read-only --cap-drop ALL \
    --security-opt no-new-privileges --entrypoint python aranya-api-candidate - <<'PY' > "$bundle"
import json,time,jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.department_token import ISSUER,AUDIENCE,KEY_ID
from app.db_login_probe import USERS,TENANTS
key=Ed25519PrivateKey.generate()
pub=key.public_key().public_bytes_raw()
now=int(time.time())
header={'kid':KEY_ID}
def claims(user,tenant):
    return dict(sub=user,org=tenant,role='FOREST_FIELD',iat=now,exp=now+300,iss=ISSUER,aud=AUDIENCE)
def sign(payload,key=key,headers=header):
    return jwt.encode(payload,key,algorithm='EdDSA',headers=headers)
base=claims(USERS[0],TENANTS[0])
invalid=dict(wrong_signature=sign(base,Ed25519PrivateKey.generate()),
    wrong_issuer=sign(dict(base,iss='wrong')),wrong_audience=sign(dict(base,aud='wrong')),
    expired=sign(dict(base,iat=now-301,exp=now-1)),
    excess_lifetime=sign(dict(base,exp=now+301)),
    wrong_kid=sign(base,headers={'kid':'wrong'}),
    hs256=jwt.encode(base,pub,algorithm='HS256',headers=header))
print(json.dumps(dict(public=pub.hex(),tokens=[sign(claims(u,t)) for u,t in zip(USERS,TENANTS)],invalid=invalid)))
PY
python3 - "$bundle" <<'PY'
import json,sys
b=json.load(open(sys.argv[1]))
for token in b['tokens']+list(b['invalid'].values()):
    print('::add-mask::'+token)
PY
ARANYA_SYNTHETIC_READ_VERIFY_KEY=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["public"])' "$bundle")
export ARANYA_SYNTHETIC_READ_VERIFY_KEY
for index in 0 1; do
    if [ "$index" = 0 ]; then role=aranya_read_a; password=$a; else role=aranya_read_b; password=$b; fi
    export ARANYA_REDUCED_READ_URL="postgresql+psycopg://$role:$password@db:5432/aranya_lab"
    echo "::add-mask::$ARANYA_REDUCED_READ_URL"
    docker run -d --name "$name" --network aranya-ci-lab_default --read-only \
        --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges \
        -e ARANYA_REDUCED_READ_URL -e ARANYA_SYNTHETIC_READ_VERIFY_KEY -e ARANYA_REDUCED_READ_FIXTURE=true \
        -e ARANYA_ENV=test -e ARANYA_SIMULATION=true \
        --entrypoint python aranya-api-candidate -m app.reduced_read_probe serve >/dev/null
    ready=0
    for i in $(seq 1 30); do
        if docker exec "$name" python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/health/ready",timeout=2).close()' >/dev/null 2>&1; then ready=1; break; fi
        sleep 1
    done
    test "$ready" = 1
    docker run --rm -i --network aranya-ci-lab_default --read-only --cap-drop ALL \
        --security-opt no-new-privileges -e ARANYA_SYNTHETIC_READ_VERIFY_KEY \
        -e ARANYA_REDUCED_READ_FIXTURE=true -e ARANYA_ENV=test -e ARANYA_SIMULATION=true \
        --entrypoint python aranya-api-candidate -m app.reduced_read_probe check "$index" < "$bundle"
    docker rm -f "$name" >/dev/null
done
