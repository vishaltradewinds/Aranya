# ARANYA process, CLI, transport and export execution inventory — 1 Jan 2027

## Scope and evidence boundary

This is a source-only inventory on the existing PR #3 branch. The recursive Git tree at the reviewed HEAD contained 560 tracked entries. The review inspected the process/deployment manifests, the principal API entrypoint and selected route/transport/CLI modules. It did not execute the repository's AST inventory utility, tests, builds, probes, workflows, containers, migrations, database queries, API requests, S3 operations, MQTT connections or browser automation.

This document is an evidence-bounded inventory, not a complete dynamic call graph. Line references below refer to the reviewed source snapshot and should be refreshed if files change.

## Repository process and deployment surfaces

| Surface | Source evidence | Classification and boundary |
|---|---|---|
| API image | Root `Dockerfile` starts `uvicorn app.main:app` on port 8000. | **REQUEST_UOW_REQUIRED** for protected HTTP paths. The image command does not establish a deployed service or its runtime environment. |
| Local development Compose | `docker-compose.yml` defines one API service, localhost port binding and readiness healthcheck; its own comment says local development convenience, not production topology. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL** as a developer topology description; it is not production deployment evidence. |
| Synthetic lab Compose | `compose.lab.yml` defines PostGIS 16, a migration service, API, frontend and optional MQTT profile. The API environment anchor and migration service both receive the same lab `DATABASE_URL`; the whole stack is explicitly test/combined-lab/simulation only. | Migration and API are separate process classes but the Compose file does not demonstrate separate database credentials. Lab only; not a production topology. |
| CI | `.github/workflows/ci.yml` is triggered by pushes to main and pull requests; it defines backend and frontend CI jobs. | Qualification automation only. Workflow source was read, not executed in this review. |
| Native runtime lab | `.github/workflows/lab-runtime.yml` is triggered by pull requests and manual dispatch; it builds the lab stack, runs migration/probe/browser acceptance steps and tears down disposable Compose resources. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; disposable synthetic lab workflow, not a deployed worker or production release process. |
| Artifact security qualification | `.github/workflows/artifact-security.yml` is triggered by pull requests and manual dispatch; it builds/scans candidate images and handles optional short-lived qualification artifact retention. | Qualification pipeline only. It is not a production deployment workflow. Some diagnostic jobs are explicitly continue-on-error; their status must not be confused with the strict selected qualification gate. |
| Refreshed frontend qualification | `.github/workflows/refreshed-distroless-frontend.yml` is triggered by pull requests and manual dispatch; builds and scans a frontend candidate. | Qualification only; no deploy target identified in this workflow. |
| Other conventional process manifests | The recursive tree did not surface conventional Procfile, Kubernetes manifest, systemd unit/timer, or Render Blueprint paths. | External Render/service settings, organization-level automation and out-of-repository schedulers remain **UNKNOWN**. Tree inspection cannot prove absence of external process definitions. |

No deployment was initiated. No production environment variables, service configuration, database, or deployment provider state was inspected.

## API and transaction entrypoints

| Source | Observed behavior | Classification |
|---|---|---|
| `backend/app/db.py` | Constructs module-level SQLAlchemy `engine` from `DATABASE_URL` and `SessionLocal=sessionmaker(...)`. | Shared connection factory. A request-scoped UoW must own the exact connection/transaction; importing this module does not provide ticketed context. |
| `backend/app/main.py` | Main FastAPI application registers commercial/Forest router families under runtime flags. Its ordinary lot/evidence/audit endpoints open route-local `SessionLocal()` sessions and call commit/refresh. A lot-create path performs `assert_current_commercial_identity(db.connection(), ...)` on that session. | **WRITER_BYPASS** pending migration to shared request UoW and verified DB ticket. Same-session identity locking is useful but is not ticket installation or RLS. |
| `backend/app/forest_context.py` | Context GET dependency resolves principal, then opens a separate `engine.connect()` for its scoped read. | **READ_ONLY_BYPASS**: separate connection, no request UoW/ticket. |
| `backend/app/deployment_dossier.py` | Router factory receives raw Engine; dossier create/review/export handlers open their own `engine.begin()` blocks. Engineering export is a JSON response model, not a streamed file response in the inspected handler. | Writers are **WRITER_BYPASS**; export is a **READ_ONLY_BYPASS** pending same-ticket read transaction. |
| `backend/app/department_dossier.py` | Synthetic qualification ASGI factory assembles Forest and dossier routers, uses current Forest principal dependency, and checks actor/route contract. It is explicitly not a production credential provisioner or network-facing deployment entry. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL** as an acceptance harness; underlying included routes still require request UoW treatment if used by the main API. |
| `backend/app/department_read.py` | Synthetic read qualification factory creates a read-only engine option, verifies a restricted read profile and assembles four GET routes. It is explicitly not a production entrypoint. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL** as a qualification harness; its reads do not establish a complete request-UoW implementation for the main API. |
| `backend/app/evidence_objects_api.py` | Upload endpoint owns `SessionLocal()`, reads a bounded upload (10 MB cap), commits a pending metadata record, performs S3 object write, then commits storage status; error paths persist failure/pending state. GET endpoint opens another local session. | **WRITER_BYPASS** for metadata phases; S3 is a separate object-store transaction/principal. The database and S3 operations are not atomic. Requires explicit idempotency, reconciliation, ticketed DB phases and object-prefix policy. |

## Export, download, streaming and bulk surfaces

- `backend/app/deployment_dossier.py` exposes an `engineering-export` GET route that builds a typed JSON response from a bounded database read. It uses its own `engine.begin()` in the inspected source; it is not a shared request UoW.
- `backend/app/department_dossier.py` declares the engineering-export routes for its synthetic acceptance application.
- `frontend/app/forest/lifecycle-export.ts` builds a CSV string in frontend code. Its source explicitly labels dates as planning targets, not verified service schedules. This is client-side serialization, not evidence of a server-side streaming/export worker or a verified schedule.
- The inspected export handlers did not use FastAPI `StreamingResponse`, `FileResponse`, or WebSocket. The inspected source set did not establish a COPY or bulk-loader path. **Repository-wide absence is not established**; a complete scan of every Python/TypeScript call site and dynamic route assembly remains open.
- Target contract: authorize and materialize a bounded immutable export under a short-lived ticketed read transaction; close the transaction before serving/download/stream. Define separate contracts for large exports, pagination, COPY/bulk, replicas and asynchronous generation. Never hold a tenant transaction open for an unbounded client download.

## CLI, subprocess, local edge and transport processes

| Source | Observed behavior | Classification |
|---|---|---|
| `backend/scripts/reconcile_evidence_objects.py` | Operator-invoked CLI. Default behavior is read-only; explicit `--apply` promotes only pending records after exact S3 HEAD metadata/hash/size match. It uses `SessionLocal()` and S3 credentials. Source explicitly says it is not scheduled/background. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; write-capable operator CLI needs separately approved narrow operator identity, dry-run/apply controls, dual control, audit receipt and ticketed DB transaction. |
| `backend/app/advisory_ledger.py` | Parent validates with a bounded verifier subprocess, then performs SQL using caller-supplied connection. | Parent inherits caller transaction; subprocess is a pure validator. Do not create an implicit worker identity. |
| `backend/app/advisory_verify_worker.py`, `commercial_verify_worker.py`, `lifecycle_verify_worker.py` | Inspected worker programs are bounded stdin/stdout validators with a `__main__` entrypoint; no DB/network/application credential path was found in the inspected code. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL** as pure subprocesses; they must remain credential-free. The name “worker” does not mean autonomous database worker. |
| `backend/app/advisory_tasks.py` | Module docstring says caller controls transaction; no external action, background runner or automatic retry. Functions receive a caller connection. | Caller-owned transaction; no queue/scheduler identity found in this module. |
| `backend/app/edge_outbox.py` | Local SQLite outbox uses explicit transaction/commit/rollback and is described as local synthetic delivery cache. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; local file permissions, integrity and replay are separate from canonical PostgreSQL authorization. |
| `backend/app/virtual_edge.py` | Synthetic Ed25519-signed frame sender with injected transport and CLI entrypoint; localhost HTTP transport uses bearer token. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; device signing key, API bearer and server DB ticket are three distinct trust boundaries. |
| `backend/app/mqtt_runtime.py` / `mqtt_link.py` | Optional Paho MQTT TLS client/bridge with CLI entrypoint and configured broker credentials/topics; source describes private TLS lab and no physical activation. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; broker account, TLS trust and topic ACL are distinct from DB ticket. No broker connection was made. |
| `backend/app/commercial_transition_runtime.py` | Synthetic adapter constructs a separate SQLAlchemy `NullPool` engine and `engine.begin()`, using fixed lab actor/login mappings and restricted routines. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL** for current synthetic lab path. It is not a general request UoW or approved production broker. |
| `backend/app/ai_gateway.py` | Local-first model-agnostic HTTP client with bounded timeout. | Separate model/provider process identity and data-purpose policy; a DB ticket does not authorize provider egress. |
| `backend/alembic/env.py` | Alembic obtains configured database URL and opens its migration connection/transaction. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; migration owner/credential must be distinct from runtime. Actual deployed credential separation is unknown. |

## Classification summary

- **REQUEST_UOW_REQUIRED:** protected HTTP routes and dependencies, including the main commercial and Forest API surface.
- **WRITER_BYPASS:** route-local ORM writers in `main.py`; evidence-object metadata upload/finalization; Engine-owned dossier writers; any other request writer not yet proven to use a shared ticketed UoW.
- **READ_ONLY_BYPASS:** Forest context read and Engine-owned dossier export/read paths.
- **OUT_OF_SCOPE_SEPARATE_PRINCIPAL:** Alembic, operator reconciliation CLI, pure verifier subprocesses, local SQLite edge outbox, virtual device sender, MQTT bridge, S3 workload, AI provider and synthetic qualification harnesses.
- **UNKNOWN:** external deployment configuration, all dynamic import/call edges, complete direct-driver inventory, all streaming/WebSocket/COPY/bulk/read-replica code paths, external cron/schedulers, object-store IAM/prefix policy and live database role/catalog state.

## Required closure evidence

1. Complete a reproducible source-wide inventory of every engine/session/driver creation, transaction/commit, direct SQL path and route dependency; record exact path/line and caller graph.
2. Enumerate every executable module, CLI, container command, workflow, external service process and scheduler; distinguish operator-only from autonomous jobs.
3. Complete export/download/stream/WebSocket/COPY/bulk/read-replica inventory across backend and frontend; define bounded artifact semantics.
4. Approve distinct runtime, broker/verifier, migration, operator, auditor, edge-device, MQTT and S3 principals and key custody.
5. Implement the request UoW and trusted DB ticket only after explicit approval; separately authorize disposable PostgreSQL validation.
6. Obtain independent production deployment, identity, field and statutory acceptance evidence. Source readiness is not operational authorization.

Status: PROCESS_AND_EXPORT_INVENTORY_PARTIAL — REQUEST_UOW_DESIGN_PROPOSED — API_WRITER_AND_READ_BYPASSES_REMAIN — OPERATOR_CLI_PRINCIPAL_UNAPPROVED — EXTERNAL_PROCESS_CONFIG_UNKNOWN — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD
