# ARANYA integrated local simulation runtime

Status: configuration and acceptance inputs; not a production release.
The existing Compose entry point is unchanged. Use `compose.lab.yml` explicitly.
It defines a private project database (PostgreSQL 16/PostGIS), a one-shot migration
service, an API that requires the exact Alembic head, and the Next.js frontend.
Only API, web, and the optional broker have host ports, all bound to loopback.
No real datasets, government systems, or external AI providers are required.

## Local usage
Prerequisites: Docker Engine with Compose v2, enough RAM/disk for the images,
Python for the host edge process, and a private shell. From the repository root:

```sh
export ARANYA_LAB_DB_PASSWORD=$(openssl rand -hex 24)
export ARANYA_LAB_JWT_SECRET=$(openssl rand -hex 32)
docker compose -f compose.lab.yml config --quiet
docker compose -f compose.lab.yml up --build -d
```

Preserve the same private lab database password between runs of an existing
volume. Do not commit secrets or run against an external database. Use a private
secret store for subsequent sessions; the environment values may be visible to
local Docker administrators. Check API readiness at http://127.0.0.1:8000/health/ready
and the forest workspace at http://127.0.0.1:3000/forest. Empty schema does not
supply user identities, direct grants, ASU sets or device approvals; these still
require a controlled synthetic fixture bootstrap and scoped test credentials.

## One-shot synthetic acceptance journey
Run only on a newly migrated, disposable lab database with an empty identity and
evidence store:

```sh
docker compose -f compose.lab.yml exec -T api python -m app.lab_demo
```

The runner checks the exact test-mode configuration, migration head and database
identity. It seeds one fictional beat and ASU, three test identities and direct
grants. Device registration and independent supervisory approval use the existing
API, not direct active-key inserts. It exercises six signed receipts, five
idempotent replays, four numeric measurements and three independent reviews.
Ephemeral credentials remain in process memory; only aggregate results are printed.
This is a one-shot acceptance runner, not a reusable operator login or persistent
edge installation. The key material is discarded after the run, so approved
fixture credentials must not be reused for new telemetry. If the run fails after
seeding, retain the disposable database for diagnosis; the runner refuses to
overwrite it. Recreate a fresh disposable lab explicitly for another clean run.

Revision 0012 was corrected before release to avoid PostgreSQL reserved system
column names. Existing disposable SQLite schemas made from the earlier draft
require a clean rebuild; do not apply the revised migration to an existing
non-disposable database without a reviewed reconciliation migration.
Stop with `docker compose -f compose.lab.yml down`; do not remove persistent
volumes unless explicitly discarding this disposable lab. Never apply these
commands to production.

## Native MQTT acceptance (disposable CI only)
The CI acceptance journey now selects `python -m app.lab_demo --mqtt` in a fresh,
explicit test-mode container. It installs Mosquitto, OpenSSL and Paho only in
that disposable container. The harness generates temporary passwords and a
one-day local TLS certificate, starts a loopback-only broker with exact device
ACLs, and requires four negative probes (anonymous login, bad password,
cross-device telemetry write, device receipt spoofing). It waits for the bridge
subscriptions before sending the existing signed outbox records through the
real broker, then exercises the same canonical API and independent review.
The private broker runs as the mosquitto user; the test harness requires a root
Linux container to prepare its private files. Ephemeral passwords are passed
to the local password utility and could be inspected by local administrators
during generation; do not use production secrets. Broker and bridge are cleaned
up after the run. This is not a deployment of the optional Compose MQTT service,
nor proof of real radio links, broker read isolation, or production key lifecycle.
A native CI success is required before claiming network acceptance.

## Optional MQTT profile
The profile is disabled by default. Prepare the private TLS certificate/key,
password file and exact-topic ACL described in `MQTT_LAB_INTEGRATION.md` outside
the repository. Set `ARANYA_LAB_MQTT_DIR` to that directory and ensure the broker
process can read the mounted files; do not loosen key permissions broadly.
The certificate must match the host name used by the client. Start the optional
broker with `docker compose -f compose.lab.yml --profile mqtt up -d mqtt`.
The existing edge outbox and MQTT bridge are host-side processes, not yet
managed Compose services. Run them with the explicit synthetic binding and
operator credentials after controlled fixture bootstrap. Broker acknowledgement
is never a canonical API receipt.

## Acceptance and limitations
The CI job uses generated, disposable secrets; builds the images, runs the
migration chain twice, checks the schema head and a native PostGIS containment
query, checks the API and the forest page, executes the one-shot synthetic acceptance
journey, and removes only its disposable
project resources. Passing this job would establish basic container startup,
not runtime least privilege, tenant isolation, complete browser workflows,
actual broker TLS/ACL enforcement, sensor calibration or field deployment.
Image tags and npm dependencies are not yet fully digest/lockfile pinned.
The initial Alembic revision still uses mutable ORM metadata; freezing that
baseline and testing upgrade from populated historical schemas are release gates.
