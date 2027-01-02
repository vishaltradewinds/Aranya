#!/bin/sh
# Run an HTTP-enabled qualification probe outside the immutable API container.
# Share only the API network namespace so probes can use its loopback HTTP endpoint.
set -eu
module="${1:?module required}"
network_container="${2:-}"
if [ -z "$network_container" ]; then
    network_container=$(docker compose -f compose.lab.yml ps -q api)
fi
test -n "$network_container"
docker container inspect "$network_container" >/dev/null
test -n "${ARANYA_LAB_DB_PASSWORD:-}"
test -n "${ARANYA_LAB_JWT_SECRET:-}"
DATABASE_URL="postgresql+psycopg://aranya_lab:$ARANYA_LAB_DB_PASSWORD@db:5432/aranya_lab"
ARANYA_JWT_SECRET="$ARANYA_LAB_JWT_SECRET"
export DATABASE_URL ARANYA_JWT_SECRET
echo "::add-mask::$DATABASE_URL"
echo "::add-mask::$ARANYA_JWT_SECRET"
set --
if [ -n "${ARANYA_TESTCLIENT_CONTAINER_NAME:-}" ]; then
    set -- --name "$ARANYA_TESTCLIENT_CONTAINER_NAME"
fi
docker run --rm "$@" --network "container:$network_container" \
    -e DATABASE_URL -e ARANYA_JWT_SECRET \
    -e ARANYA_ENV=test \
    -e ARANYA_APPLICATION_DOMAIN=combined_lab \
    -e ARANYA_INTEGRATED_LAB=true \
    -e ARANYA_SIMULATION=true \
    -e ARANYA_ALLOW_CREATE_ALL=false \
    -e ARANYA_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000 \
    --entrypoint python aranya-paired-testclient-fixture -m "$module"
