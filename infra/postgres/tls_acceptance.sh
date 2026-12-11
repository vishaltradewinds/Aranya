#!/bin/sh
# Separate disposable PostgreSQL TLS fixture, never modify the primary lab DB.
set -eu
umask 077
[ "${COMPOSE_PROJECT_NAME:-}" = aranya-ci-lab ] || exit 1
name=aranya-tls-probe
db=aranya_tls_fixture
network=aranya-ci-lab_default
if docker container inspect "$name" >/dev/null 2>&1; then exit 1; fi
work=$(mktemp -d)
created=0
cleanup() {
    if [ "$created" = 1 ]; then docker rm -fv "$name" >/dev/null; fi
    rm -rf "$work"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
for ca in ca wrong_ca; do
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=ARANYA synthetic $ca" \
      -keyout "$work/$ca.key" -out "$work/$ca.pem" >/dev/null 2>&1
done
openssl req -new -newkey rsa:2048 -nodes -subj "/CN=$name" \
    -keyout "$work/server.key" -out "$work/server.csr" >/dev/null 2>&1
printf 'subjectAltName=DNS:%s\nextendedKeyUsage=serverAuth\n' "$name" > "$work/ext"
openssl x509 -req -in "$work/server.csr" -CA "$work/ca.pem" -CAkey "$work/ca.key" \
    -CAcreateserial -days 1 -extfile "$work/ext" -out "$work/server.crt" >/dev/null 2>&1
POSTGRES_PASSWORD=$(openssl rand -hex 24)
export POSTGRES_PASSWORD
echo "::add-mask::$POSTGRES_PASSWORD"
docker run -d --name "$name" --network "$network" \
    -e POSTGRES_PASSWORD -e POSTGRES_USER="$db" -e POSTGRES_DB="$db" \
    postgis/postgis:16-3.5 >/dev/null
created=1
ready=0
for i in $(seq 1 60); do
    if docker exec "$name" pg_isready -h 127.0.0.1 -U "$db" -d "$db" >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
done
[ "$ready" = 1 ]
docker cp "$work/server.key" "$name:/tmp/aranya-server.key"
docker cp "$work/server.crt" "$name:/tmp/aranya-server.crt"
docker exec -u 0 "$name" sh -ec 'chown postgres:postgres /tmp/aranya-server.key /tmp/aranya-server.crt; chmod 600 /tmp/aranya-server.key; chmod 644 /tmp/aranya-server.crt'
docker exec "$name" psql -X -v ON_ERROR_STOP=1 -U "$db" -d "$db" \
    -c "ALTER SYSTEM SET ssl='on'" \
    -c "ALTER SYSTEM SET ssl_cert_file='/tmp/aranya-server.crt'" \
    -c "ALTER SYSTEM SET ssl_key_file='/tmp/aranya-server.key'" >/dev/null
docker exec -u postgres "$name" sh -ec 'printf "local all all trust\nhostssl all all all scram-sha-256\nhostnossl all all all reject\n" > "$PGDATA/pg_hba.conf"'
docker exec "$name" psql -X -v ON_ERROR_STOP=1 -U "$db" -d "$db" -c 'SELECT pg_reload_conf()' >/dev/null
ready=0
for i in $(seq 1 15); do
    if [ "$(docker exec "$name" psql -X -qAt -U "$db" -d "$db" -c 'SHOW ssl')" = on ]; then ready=1; break; fi
    sleep 1
done
[ "$ready" = 1 ]
ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$name")
python3 - "$work" "$ip" <<'PY' | docker compose -f compose.lab.yml exec -T api python -m app.db_tls_probe
import json, os, sys
from pathlib import Path
work=Path(sys.argv[1])
print(json.dumps(dict(password=os.environ['POSTGRES_PASSWORD'],ip=sys.argv[2],
                      ca=(work/'ca.pem').read_text(),wrong_ca=(work/'wrong_ca.pem').read_text())))
PY
