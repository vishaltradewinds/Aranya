# Software foundation — managed runtime gate

Status: implementation on draft PR #2, not a release or deployment.

## Runtime contract
ARANYA_ENV selects development (default), test, staging or production. Managed staging and production require an explicit postgresql+psycopg connection URL with host and database, explicit HTTPS CORS origins and at least 32 bytes of signing-secret material. Secret entropy and secure injection are operator requirements, not established by length validation. Schema bootstrap is forbidden in managed modes. Staging requires the simulation configuration flag and production rejects that flag; this is configuration only, not proof of end-to-end simulated-record isolation. Development SQLite behavior is retained. An explicit managed environment is mandatory in a future deployment manifest.

Database readiness uses a read-only connectivity query and compares the installed Alembic revision set with the packaged expected heads. Managed startup fails on mismatch. /health/live reports process liveness; /health/ready returns 503 if the database or migration-revision gate fails, without exposing error details. Existing /health is retained for compatibility. Readiness currently covers database connectivity and migration version only; object storage, workers, RLS, PostGIS, schema drift and application workflow acceptance remain separate gates. The API image now includes Alembic scripts and configuration. No migration is executed automatically by the new gate.

## Verification
31 focused tests executed locally: 24 runtime configuration tests and 7 schema readiness tests. SQLite in-memory fixtures exercise Alembic version table checks; expected revision sets are mocked in these tests. All four test/module files were read back and their Git blob hashes match the local tested files. The changes to db.py, main.py and Dockerfile were read back but were not executed in a complete remote checkout. No native PostgreSQL, complete existing regression, API startup, live HTTP or Docker build has been run in this increment.

## Next gate
Audit the full existing migration graph and CI; add a disposable PostgreSQL/PostGIS acceptance environment, separate migration/runtime privileges, and authoritative scoped membership and evidence access. Then port wildfire domain contracts and the existing bounded planner, integrate the frontend, and build the full deployment topology. A staging Compose manifest must use explicit managed mode, isolated synthetic data and secrets. Do not launch the current legacy Compose as production. Repository is public; no secrets or real department records belong in it. No hosting provisioned or paid service purchased.
