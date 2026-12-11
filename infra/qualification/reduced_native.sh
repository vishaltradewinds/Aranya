#!/bin/sh
# Read-path qualification only; requires an already seeded disposable CI lab.
set -eu
[ "$COMPOSE_PROJECT_NAME" = aranya-ci-lab ] || exit 1
api=$(docker compose -f compose.lab.yml ps -q api)
test -n "$api"
image=$(docker inspect --format '{{.Image}}' "$api")
docker tag "$image" aranya-api-qualification
docker build --network none -t aranya-api-candidate -f infra/qualification/Dockerfile.api-reduced .
name=aranya-reduced-native
if docker container inspect "$name" >/dev/null 2>&1; then exit 1; fi
export DATABASE_URL="postgresql+psycopg://aranya_lab:$ARANYA_LAB_DB_PASSWORD@db:5432/aranya_lab"
export ARANYA_JWT_SECRET="$ARANYA_LAB_JWT_SECRET"
docker run -d --name "$name" --network aranya-ci-lab_default --read-only \
    --tmpfs /tmp:rw,nosuid,nodev,size=64m --cap-drop ALL --security-opt no-new-privileges \
    -e DATABASE_URL -e ARANYA_JWT_SECRET -e ARANYA_ENV=test \
    -e ARANYA_INTEGRATED_LAB=true -e ARANYA_SIMULATION=true -e ARANYA_ALLOW_CREATE_ALL=false \
    aranya-api-candidate >/dev/null
trap 'docker rm -f "$name" >/dev/null' EXIT
ready=0
for i in $(seq 1 30); do
    if docker exec "$name" python -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8000/health/ready",timeout=2).close()' >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
done
test "$ready" = 1
docker exec -i "$name" python - <<'PY'
import importlib.util,json,os
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
from urllib.error import HTTPError
from app.auth import Principal,Role,issue_token
from app.db import RUNTIME
assert os.getuid()==10001 and RUNTIME.integrated_lab and RUNTIME.simulation
assert all(importlib.util.find_spec(n) is None for n in ('pip','setuptools','wheel','ensurepip'))
assert not os.access('/app',os.W_OK)
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
opener=build_opener(ProxyHandler({}),NoRedirect())
def get(host,path,token=None):
    req=Request(host+path,headers={'Authorization':'Bearer '+token} if token else {})
    try:
        with opener.open(req,timeout=5) as r: return r.status,json.loads(r.read(524288))
    except HTTPError as e: return e.code,json.loads(e.read(524288))
hosts=('http://api:8000','http://127.0.0.1:8000')
base='/api/v1/forest/units/synthetic-beat'
cases=[('/health/ready',None,200),(base+'/context',None,401)]
for user,role in [('field',Role.FOREST_FIELD),('it',Role.FOREST_IT),('reviewer',Role.FOREST_SUPERVISOR)]:
    token=issue_token(Principal(user,'synthetic-lab',role),expires_minutes=5)
    cases.extend([(base+'/context',token,200),('/api/v1/forest/units/absent-beat/context',token,404)])
for path,token,status in cases:
    original,candidate=[get(h,path,token) for h in hosts]
    if original!=candidate or candidate[0]!=status:
        raise RuntimeError('Reduced runtime read parity failed')
print(json.dumps(dict(read_parity_checks=len(cases),synthetic=True,read_only_container=True,
                      database_profile='DISPOSABLE_LAB_OWNER',release_authorized=False)))
PY
