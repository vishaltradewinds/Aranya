# ARANYA transaction-boundary and execution-principal inventory

Date: 26 December 2026  
Repository: `vishaltradewinds/Aranya`  
Branch/PR: `cto/spatial-postgis-qualification` / #3  
Reviewed head before documentation: `150dfdd9b2293e16cce189ff6acbd8f6a0a27a06`  
Status: **SOURCE INVENTORY PARTIAL — NO TICKET INSTALLATION — VALIDATION DEFERRED — PRODUCTION HOLD**

## 1. Purpose and evidence boundary

This inventory maps inspected request, worker/CLI, raw-SQL and ORM execution paths to the proposed broker-issued database context ticket in `ARANYA_TRUSTED_TENANT_CONTEXT_ADR_2026-12-25.md`.

It is a source review, not a sound whole-program call graph. It does not prove deployed route registration, environment flags, actual database principals, transaction-pool behavior, live RLS, catalog state, object-store ACLs, or absence of uninspected workers. File/line references below refer to the source files at the reviewed branch head; no executable validation was performed.

Classification:
- **NOT_BOUND** — observed identity/authorization and protected SQL do not share one explicit transaction.
- **PARTIALLY_BOUND** — the SQL operation has a transaction, or an identity check occurs in its SQL transaction, but the complete verified identity → ticket → transaction → all SQL chain is not present.
- **READ_ONLY_BYPASS** — read-only SQL has no database-verified tenant context installation.
- **WRITER_BYPASS** — a write-capable path has no database-verified tenant context installation.
- **OUT_OF_SCOPE_SEPARATE_PRINCIPAL** — intentionally separate test/migration/storage/administrative execution class; still needs its own principal and authority contract.
- **UNKNOWN** — evidence is insufficient to classify safely.

These labels describe the proposed ADR contract, not a claim that a vulnerability has been exploited.

## 2. Shared database and authentication foundations

| Surface | Observed source behavior | Context-boundary assessment |
|---|---|---|
| `backend/app/db.py` | One module-level SQLAlchemy `engine`; `SessionLocal=sessionmaker(bind=engine,...)`. The same engine is injected into Forest router factories. | **NOT_BOUND** by default: no ticket installer or transaction-scoped context dependency is defined here. |
| `backend/app/auth.py` `current_principal` | Decodes the application bearer token and returns a `Principal`; commercial legacy HS256 path remains app-secret based. | **NOT_BOUND**: token decoding is not a DB-verified ticket, and does not bind a DB connection. |
| `backend/app/auth.py` `current_forest_principal` | Managed path loads trust snapshot, opens `SessionLocal()`, and passes that DB session to `verify_session(..., make_resolver(db))`; the session closes before returning the principal. Fallback decodes the legacy principal. | **NOT_BOUND**: managed canonical identity resolution is a pre-request DB snapshot on a separate session. The fallback is not a database trust anchor. |
| `backend/app/managed_identity_resolution.py` | Read-only canonical identity/epoch resolver; module documentation explicitly calls it a pre-request snapshot. | **NOT_BOUND**: no transaction ticket is issued or installed; revocation/currentness can change between resolution and protected SQL. |
| `backend/app/commercial_identity.py` | `active_commercial_principal` opens `engine.connect()` to check active membership, then returns principal. `require_active_permission` adds application permission check. | **NOT_BOUND**: dependency identity query and route handler's `SessionLocal` are separate connections/transactions. A permission check is not tenant context. |
| `backend/app/runtime_config.py` | Loads runtime flags and managed Forest issuer/key snapshot requirements. | **UNKNOWN** for deployed values; source configuration does not establish a live issuer, broker, key custody or route map. |
| `backend/app/main.py` | Lifespan calls release-authority gate, `init_db()`, and managed schema readiness check; routers are conditionally registered. | Startup is not an identity transaction boundary. Runtime flags/deployed route exposure were not queried. |

## 3. API route and SQL execution matrix

### 3.1 Commercial/economy API

| Entry point / modules | Principal and SQL path | Writes / side effects | Classification and required target |
|---|---|---|---|
| Lot, audit, evidence and lot-transition handlers in `main.py` | FastAPI permission dependency runs `active_commercial_principal` on a separate `engine.connect()`; handlers use `SessionLocal()`. `create_lot` additionally calls `assert_current_commercial_identity(db.connection(), principal, lock=True)` inside its writer session. | ORM inserts/updates plus audit rows; explicit `db.commit()`. Evidence verify creates a new immutable evidence record. | **PARTIALLY_BOUND** for `create_lot`'s in-session current-identity lock; **NOT_BOUND** for handlers without the same-transaction identity check. None installs a DB ticket. All handler SQL must move to one explicit session transaction with ticket installation before protected SQL. |
| `network_api.py` | Permission dependency resolves identity separately; each route opens its own `SessionLocal()`; network scopes are application queries. | Network and network-link ORM writes with commit. | **WRITER_BYPASS**; reads are **READ_ONLY_BYPASS**. Both endpoints of links are checked in source, but this is not RLS/context. |
| `journey_api.py` | Same dependency/session split; route-local `SessionLocal()`. | Journey create/advance ORM commits. | **WRITER_BYPASS** / **READ_ONLY_BYPASS**. |
| `work_api.py` | Same split; task, outcome, evidence and review handlers open route-local sessions; some operations delegate to restricted transition adapters. | Task/outcome/evidence/review writes and document receipts. | Ordinary ORM writer routes **WRITER_BYPASS**; read routes **READ_ONLY_BYPASS**. Delegated transition adapter is a distinct lab principal path below. |
| `transaction_api.py` | Same split; route-local `SessionLocal()`; some handover/acceptance operations call `execute_handover`. | Handover proposal/acceptance and settlement-related state paths. | Ordinary session writes **WRITER_BYPASS**; reads **READ_ONLY_BYPASS**. Delegated handover writer is separate lab-only principal path. |
| `evidence_objects_api.py` | Permission dependency plus route-local `SessionLocal()`; DB and S3 calls are separate systems. | Creates STORAGE_PENDING metadata, S3 put, then later DB finalization; exception recovery commits/rolls back. GET uses a new session. | **WRITER_BYPASS** for DB writes; **READ_ONLY_BYPASS** for reads. Each DB transaction needs its own ticket; S3 needs a separate workload identity/object-key authorization contract. A request ticket must not be treated as S3 credentials. |
| `ai_api.py` | Commercial principal dependency; local intent processing and configured AI gateway egress. | In-memory rate limiting; external HTTP egress may occur through AI gateway. | No database SQL in inspected route module. **OUT_OF_SCOPE_SEPARATE_PRINCIPAL** for AI provider egress; provider credential, data minimization and tenant-purpose contract remain separate. |
| `commercial_transition_runtime.py` | Lab-only actor mapping; constructs a separate SQLAlchemy engine with actor-specific credential and `NullPool`; `engine.begin()` wraps restricted SQL routine. Requires integrated lab, test environment, simulation and exact fixture binding. | Restricted transition/review/handover SQL routines. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL** for the synthetic qualification path; its explicit transaction is useful but not the production ticket design. It must not be enabled or generalized as a production credential pattern. |
| `commercial_receipt_read.py`, `commercial_work_authority.py`, evidence/packet helpers | Called by route handlers with an existing SQLAlchemy session/connection in inspected call sites. | Reads and canonical digest/packet construction; writes occur in caller. | **PARTIALLY_BOUND** only to caller session; they inherit the caller's missing ticket boundary. Helpers must not open hidden independent connections. Complete call-site inventory remains open. |

### 3.2 Forest API

All Forest route families use `Depends(current_forest_principal)`. The managed identity dependency resolves through a short-lived `SessionLocal()` before route execution; the route then opens its own connection. This breaks the end-to-end context chain even where the route itself uses an explicit transaction.

| Route family / source | SQL connection pattern | Read/write profile | Classification / target |
|---|---|---|---|
| Forest context `forest_context.py` | `engine.connect()`; no explicit `begin()` block in handler. | Scoped context SELECT. | **READ_ONLY_BYPASS**; principal snapshot and read connection differ. Use same ticketed transaction. |
| Wildfire observation `wildfire_observation.py` | `engine.begin()`. | History SELECT and observation INSERT. | **PARTIALLY_BOUND**: explicit SQL transaction, but identity resolution is outside it and no ticket is installed. |
| Signed telemetry `virtual_signed_intake.py` | `engine.begin()`. | Virtual key/grant checks, signed-event receipt and observation linkage. | **PARTIALLY_BOUND**; synthetic device lifecycle only. Same-transaction ticket and exact device/unit/action grant checks required. |
| Review queue/decision `wildfire_review.py` | `engine.begin()`. | Queue SELECTs and review decision INSERT. | **PARTIALLY_BOUND**; reviewer authorization is SQL-checked but principal resolution is separate. |
| Synthetic incident/response/closure/recovery/lifecycle `wildfire_incident.py`, `wildfire_response.py`, `wildfire_closure.py`, `wildfire_recovery.py`, `wildfire_lifecycle.py` | `engine.begin()` in each request. | Scoped authority/assignment checks and synthetic lifecycle INSERT/SELECT. | **PARTIALLY_BOUND**; transaction-local checks do not prove the authenticated principal in that transaction. Keep simulation-only; install context before all SQL. |
| Deployment dossier and dossier review `deployment_dossier.py`, `dossier_review.py` | `engine.begin()`. | Dossier INSERT, review-request UPDATE, queue/export SELECT, review INSERT. | **PARTIALLY_BOUND**; documentary only, not statutory approval. Ticket plus exact unit/reviewer grants needed. |
| Site design `site_design_api.py` | Router factory takes engine; earlier source review found preview-only handlers and no persistent application-table writes. | Preview/calculation. | **UNKNOWN / READ_ONLY_BYPASS** until all handler code is included in a complete call graph; no DB context may be assumed. |
| ASU set listing `asu_sets.py` | `engine.connect()`. | Scoped SELECT. | **READ_ONLY_BYPASS**; ASU membership is not tenure/jurisdiction/statutory authority. |
| Device provisioning `device_provisioning.py` | `engine.begin()`. | Virtual key/provision INSERT and test approve/revoke UPDATEs. | **PARTIALLY_BOUND**; virtual/simulation-only. Ticket must bind actor, organization, unit, set and exact action. |
| Gateway key/diagnostics `gateway_diagnostics.py` | `engine.begin()`. | Gateway key register/approve/revoke and diagnostic receipt writes. | **PARTIALLY_BOUND**; simulation-only virtual key records, not actual broker configuration. |
| Gateway workspace `gateway_workspace.py` | `engine.begin()`. | Scoped read projection and grant checks. | **PARTIALLY_BOUND**; read-only application path still lacks DB ticket. |
| Device health `device_health.py` | `engine.connect()`. | Scoped read projection. | **READ_ONLY_BYPASS**. |
| Measurement monitor `measurement_monitor.py` | `engine.begin()`. | Scoped signed-event and key/provision reads. | **PARTIALLY_BOUND**; transaction exists, context absent. |
| Equipment workspace `equipment_workspace.py` | `engine.begin()`. | Scoped grant/device/equipment reads. | **PARTIALLY_BOUND**; transaction exists, context absent. |
| Spatial workspace `spatial_workspace.py` | `engine.begin()`. | Synthetic spatial envelope/point and grant reads. | **PARTIALLY_BOUND**; context absent; coordinates remain synthetic and SRID 0. |
| Spatial assessment `spatial_assessment.py` | Most handlers use `engine.begin()`; task-history includes `engine.connect()` followed by a nested `c.begin()`. | Synthetic satellite-fixture write; assessment/task-history reads. | **PARTIALLY_BOUND** for explicit transactions; **READ_ONLY_BYPASS** for the independent connect/read path. No live satellite or authoritative boundary proof. |

**Forest family summary:** explicit `engine.begin()` is better transaction hygiene than implicit connection autobegin, but is not transaction-bound identity. All Forest handlers remain unqualified until ticket acquisition and installation occur on the exact connection/transaction used for their SQL. The current `current_forest_principal` dependency cannot satisfy this by itself.

## 4. CLI, workers, storage, migration and test execution classes

| Execution class | Observed source | Classification / target contract |
|---|---|---|
| Evidence reconciliation CLI `backend/scripts/reconcile_evidence_objects.py` | Operator-invoked argparse CLI; opens `SessionLocal()`, reads STORAGE_PENDING rows, calls S3 HEAD, and under `--apply` locks/re-reads and commits promotion. Module explicitly says it is not a background/scheduled worker. | **WRITER_BYPASS** relative to DB ticket; must become a separately authorized operator principal with narrow object scope and auditable approval, not reuse web user context. S3 HEAD needs storage workload credentials. Default dry-run is read-only; `--apply` is a write path. |
| Scheduled/background tasks | Inspected route modules and evidence reconciliation utility show no app-startup scheduler/background task for these workflows. | **UNKNOWN** repository-wide. No absence claim: complete repository scan/call graph was not executed. Any future worker must receive a distinct service principal, purpose/audience ticket and per-job transaction; never inherit a web request ticket. |
| MQTT transport / local AI gateway | Earlier source review identified standalone MQTT CLI with local config and broker publish/subscribe; AI gateway performs configured HTTP egress. Not invoked by the inspected API lifespan. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; broker/provider identity and topic/data scope need separate contracts. No network connection was made. |
| Alembic migrations | `backend/alembic/env.py` targets ORM metadata, while migration revisions also own hand-authored DDL/functions/triggers. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; migration role/owner separation is a required design, but actual credentials/role attributes and execution mode were not inspected. |
| Synthetic Forest identity execution probes/labs | `forest_identity_record_probe.py` uses explicit `engine.connect()` + `tx=c.begin()`; lifecycle lab executor requires integrated test runtime, PostgreSQL and an already-open transaction; restricted recorder uses fixture-only NOLOGIN roles/definers and test harness. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; disposable synthetic qualification path, not production API or ticket-broker implementation. Do not treat these fixture attestations as a deployed authority service. |
| Schema inventory / security probes | Source files include schema inventory and DB security probe utilities. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL / UNKNOWN** until each invocation and credential contract is reviewed. None were run in this tranche. |
| Exports / downloads / streaming / COPY / WebSocket | Inspected Forest dossier exports return bounded JSON through ordinary request handlers; transaction/work evidence endpoints return bounded response objects. No streaming/COPY/WebSocket route was identified in the reviewed route modules. | **UNKNOWN** repository-wide. Every export/stream/bulk/COPY/read-replica path must be enumerated and assigned a bounded transaction/ticket purpose; do not hold a web transaction open for an unbounded stream. |
| External S3 object operations | Evidence object API and reconciliation CLI use boto3 with environment-provided credentials. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; define object-store role, bucket/key prefix, encryption, retention and audit. DB ticket does not authorize S3. |
| Startup/readiness | `main.py` lifespan runs `init_db()` and optionally schema readiness; managed config gates checks. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL** for migration/readiness identity. No startup path was executed. |

## 5. Explicit transaction semantics observed

- `SessionLocal()` handlers generally call `db.commit()` on write paths; SQLAlchemy sessions begin transactions implicitly on first SQL. The source does not consistently show an explicit `with db.begin()` boundary around authentication, authorization and all handler SQL.
- Forest router families commonly use `with engine.begin() as c`, so each handler has an explicit connection transaction. The Forest identity dependency nevertheless uses a different `SessionLocal()` connection before the handler starts.
- Forest read handlers using `engine.connect()` rely on connection-level SQLAlchemy autobegin/close behavior; they do not install a trusted context.
- Commercial `active_commercial_principal` uses a separate `engine.connect()`; handler `SessionLocal()` is another connection. The `create_lot` handler's additional in-session identity lock is a partial exception, not a common contract.
- Restricted commercial transition adapter creates a new engine/connection with `NullPool` and `engine.begin()`, under a fixed synthetic lab role. It is not the same SQL transaction as the API's read/precondition session.
- Evidence upload spans at least two DB transaction phases and an S3 operation. It cannot be modeled as one distributed transaction; each DB phase needs fresh context and idempotent object authorization.
- No transaction-scoped ticket installer, private context relation, verifier function, or RLS policy exists in the reviewed source.

## 6. Required target mapping before implementation

1. **HTTP request:** authenticate upstream identity; obtain a narrowly scoped DB-audience ticket from the approved broker; acquire one approved connection; explicitly begin; install ticket; perform every protected read/write on that connection; commit/rollback; release. FastAPI dependencies must share the same request-scoped session/connection rather than opening hidden sessions.
2. **Commercial APIs:** consolidate `active_commercial_principal`, current identity/epoch resolution, resource authorization and handler SQL into the same transaction. Replace inconsistent session-per-handler boundaries with one explicit unit-of-work dependency.
3. **Forest APIs:** resolve the managed principal and ticket before the route's first protected SQL, but bind the ticket to the route's exact connection. Eliminate the separate `SessionLocal()` identity lookup followed by independent `engine.connect()/begin()` paths; all Forest route factories must accept the request-scoped unit of work, not a raw shared engine.
4. **Restricted writer adapters:** preserve least-privilege actor separation only if it remains an approved, non-web execution principal. Give each adapter a distinct audience/purpose and bind its ticket to its own transaction. Remove fixed synthetic actor bindings from any production candidate.
5. **Evidence object workflow:** issue a fresh DB ticket for each pending/finalization transaction; keep S3 authorization separate and prefix-scoped; define idempotency, orphan and stale-pending recovery. Do not pass a DB ticket to boto3.
6. **CLI/reconciliation:** use a separate operator identity, explicit dry-run/apply distinction, bounded object scope, dual-control/approval evidence for mutation, a separate DB transaction and an auditable command receipt. Never inherit an API request's principal or ticket.
7. **Workers/schedulers:** enumerate every entrypoint before implementation. Each job must authenticate as a service principal, receive a job-purpose ticket, install it per transaction and re-check job/resource grants. No global or process-local tenant context.
8. **Migrations/readiness/probes:** use distinct migration, readiness and disposable-test principals. These are not tenant request contexts and must never use the application runtime login.
9. **Exports/streams/bulk:** enumerate all routes and code paths. Use bounded ticketed query transactions and materialize an authorized immutable export artifact when long-running streaming would outlive the ticket. Define separate COPY/bulk and replica contracts.
10. **Fail closed:** reject any protected object access not mapped to a principal, context ticket, transaction and row/action grant. No fallback to app-side filters, caller-settable GUCs, legacy token claims or owner credentials.

## 7. Open questions and evidence still required

- Complete repository-wide source inventory including unmodified files, imported helper call graph, all `SessionLocal`, `engine.connect`, `engine.begin`, raw driver connections, async sessions, direct psycopg, background task, scheduler, CLI, export, stream, WebSocket, COPY, bulk and read-replica entrypoints. The existing AST inventory tool was inspected but deliberately not executed.
- Exact deployed router/feature flags, managed identity issuer and key custody; no deployed configuration or runtime route map was inspected.
- Actual pool/proxy mode, connection reset behavior, transaction isolation, cancellation/retry/deadlock behavior and backend PID/transaction-ID stability.
- Live/disposable catalog parity for roles, memberships, owner, SUPERUSER/BYPASSRLS, grants, default privileges, RLS policies, functions, triggers, views, partitions and extensions. No catalog was queried.
- Complete per-table read/write/action/grant mapping, including shared/polymorphic objects and cross-tenant reviewer/handover exceptions.
- S3 IAM/bucket policy, key-prefix isolation, retention/legal hold/erasure and reconciliation operator authorization.
- Independent approval of broker ownership, signing/verifier key custody, ticket schema, audience/purpose separation, revocation semantics and incident response.
- Explicit authorization for disposable PostgreSQL 16 security validation; no validation was authorized or run in this tranche.

## 8. Work performed and status

- Refreshed PR #3 and verified it remained open, draft, unmerged, base `cto/forest-conservation-reconciliation`, head `150dfdd9b2293e16cce189ff6acbd8f6a0a27a06`.
- Read the shared DB/auth foundation, managed identity resolver, application router registration/lifespan, commercial identity/session and restricted writer adapter, commercial API modules, Forest route-family modules, evidence reconciliation CLI and synthetic identity test harness source.
- Added this inventory as documentation only. No application source, migration, workflow or runtime configuration was changed.
- No tests, builds, typechecks, scanners, CI, migrations, DB/catalog queries, API probes, S3 calls, MQTT connections, browser automation, deployment, identity provisioning, procurement or field activation were performed.

**Status:** TRANSACTION_BOUNDARY_INVENTORY_PARTIAL — COMMERCIAL_REQUEST_PATHS_NOT_BOUND — FOREST_REQUEST_PATHS_PARTIALLY_BOUND — CLI_WRITER_REQUIRES_SEPARATE_OPERATOR_AUTHORITY — WORKER/STREAM/COPY_INVENTORY_OPEN — BROKER_UNAPPROVED — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD


## 9. Expanded execution-surface review — 26 Dec 2026

The full recursive Git tree at reviewed commit `ff5cab8aa828b2d29286b0f5ce6e3aeffcb76d20` contained 559 entries. A source-only inspection of the named Python modules below supplements the API inventory. The existing `backend/tools/source_execution_map.py` was inspected but deliberately not executed; it describes itself as a heuristic AST inventory aid, not a sound call graph. This remains a source review, not proof that every dynamic import or deployment entrypoint was found.

### Additional workers and subprocesses

| Surface | Verified source facts | Boundary |
|---|---|---|
| `advisory_verify_worker.py` + `advisory_ledger.py` | Advisory ledger passes bounded JSON to a child process via `subprocess.run`, isolated Python mode, `env={}`, timeout and output cap. Worker declares no application/DB/network/credential imports. Parent receives a digest receipt and performs scoped SQL using the caller-supplied connection. | Worker is a pure bounded verifier, not a DB principal or autonomous worker. Parent SQL remains within caller transaction; request caller must provide ticketed UoW. Separate-process execution is not an OS sandbox. |
| `advisory_tasks.py` | Module documentation states no autonomous worker, public API, external action, background runner or automatic retry; methods accept caller-supplied connection. | Caller-owned transaction; API invocation requires request UoW. Any future scheduler requires a distinct service principal and job-purpose ticket. |
| `commercial_verify_worker.py` | Standalone bounded stdin/stdout documentary packet verifier; no DB, application, network or credentials in inspected module. | Pure verifier, not an identity broker, approval authority or DB worker. Parent writer must use its own authorized UoW. |
| `lifecycle_verify_worker.py` | Standalone bounded synthetic wildfire-chain consistency verifier; no application, credential, DB or network imports. Explicitly does not prove provenance/statutory authority. | Pure verifier only; parent writer retains DB context and authority obligations. |
| Forest identity lab probes/executors | `forest_identity_record_probe.py` opens its own engine connection and explicit transaction, stages disposable synthetic fixtures and rolls back by default; fixture retention is an explicit argument. Lab executor requires caller-owned outer disposable transaction. Restricted record lab uses fixture roles/definer routines. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**. These are test/lab-only, must never be mounted or treated as a production broker/issuer. No probe was executed. |
| DB/PostGIS/advisory native probes | Modules create fixture data, use direct engine connections/transactions, test role/RLS/locks/PostGIS, and may perform HTTP probes. They require disposable integrated lab conditions in source. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; no execution authorized or performed. Must use disposable isolated DB and qualification credentials only. |
| Schema inventory | Read-only utility opens `engine.connect()` and inspects catalogs for policies, triggers, functions, extensions, grants, role attributes and default privileges. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; catalog inspection has not been run. A report is not tenant request context. |

### Edge, local cache and device transport

| Surface | Verified source facts | Boundary |
|---|---|---|
| `edge_outbox.py` | Local SQLite cache uses explicit `BEGIN IMMEDIATE`, commit/rollback, stores pending signed synthetic payloads and diagnostic delivery receipts; command-line entrypoint is present. | Separate local device/cache trust boundary, not PostgreSQL canonical state. Protect local file access and device keys; queue integrity/signature does not authorize server tenant access. |
| `virtual_edge.py` | Produces bounded synthetic signed frames and sends through an injected transport; localhost transport uses bearer token and HTTP request. | Device signature and API bearer are distinct identities. Canonical server intake must independently bind device key, org/unit/set, sequence/replay and actor/action inside ticketed DB transaction. |
| `mqtt_runtime.py` / `mqtt_link.py` | Optional Paho MQTT TLS transport; configured credentials, topic subscriptions/publications and a bridge loop; source describes private TLS lab and virtual adapter. | **OUT_OF_SCOPE_SEPARATE_PRINCIPAL**; broker account/topic ACL/TLS identity is independent from DB tenant ticket. No MQTT connection occurred. No physical activation. |
| `diagnostic_delivery.py` | Diagnostic-only packet/receipt validation; source says receipt matching alone is not transport authentication. | Transport authenticity and DB tenant context are separate. |
| `ai_gateway.py` | Local-first model-agnostic HTTP client (default local Ollama endpoint) with bounded timeout. | Separate model service identity and data-purpose policy; DB ticket does not authorize provider egress. |

### Additional design-relevant helper findings

- `commercial_task_evidence.py` receives the caller's ORM session, and its reviewer path calls `assert_current_commercial_identity(db.connection(), ...)` before grant queries on that same session. This is a valuable in-session current-identity lock, but it does not install a database-verified tenant ticket and depends on caller's session being the request UoW.
- `commercial_handover_packet.py`, `commercial_receipt_read.py` and related manifest/evidence helpers accept an existing ORM session. They should remain connection-neutral and inherit the request UoW; do not add hidden engine/session creation.
- `commercial_transition_runtime.py` remains an exception: its synthetic writer adapter constructs a separate `NullPool` engine, validates fixed lab role identity and executes a restricted SQL routine inside `engine.begin()`. It is not the API request UoW and must not become a production actor/password broker.
- `backend/alembic/env.py` uses a configured `DATABASE_URL` and explicit Alembic connection/transaction. It is a migration principal, not a tenant context; actual credential separation is unverified.
- `main.py` imports economy routers and registers them only when `RUNTIME.economy_enabled`; Forest routers only when `RUNTIME.forest_enabled`; simulation Forest route families are additionally gated to development/test plus simulation. These are source conditions only; deployed values and actual route exposure remain unknown.
- `main.py` also has ordinary lot/evidence/audit routes using route-local `SessionLocal()`; these must be migrated alongside the separate economy router modules, not overlooked.
- No evidence of FastAPI `BackgroundTasks`, streaming responses, WebSocket routes or a scheduler was found in the specifically inspected modules. Repository-wide absence is **not established**. The tree includes several `*_verify_worker.py` files, but the three inspected verifier modules are pure subprocess programs, not autonomous DB workers.

## 10. Expanded inventory status

The source map now explicitly includes the three pure verifier subprocesses, advisory caller-owned transaction functions, local SQLite outbox, virtual signed sender, optional MQTT lab bridge, DB/PostGIS/schema qualification probes, Alembic migration connection, helper functions receiving caller sessions and conditional route registration.

Still open: complete dynamic import/call-site proof; all direct engine/session/driver usage across every Python module; all script invocation and deployment manifests; all worker/container/scheduler process definitions; frontend-triggered export/download behavior; WebSocket/stream/COPY/bulk/read-replica inventory; S3 bucket/IAM policy; actual role and catalog state.

Status remains SOURCE_INVENTORY_PARTIAL — REQUEST_UOW_DESIGN_PROPOSED — BROKER_AND_KEY_CUSTODY_UNAPPROVED — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD.


## 11. Process, CLI, transport and export execution surfaces — 1 Jan 2027

Added `docs/ARANYA_PROCESS_AND_EXPORT_EXECUTION_INVENTORY_2027-01-01.md` with source paths, observed process contracts, classifications and closure evidence.

Key source findings:
- Root `Dockerfile` starts `uvicorn app.main:app`; `docker-compose.yml` is explicitly local single-service development convenience, not a production topology.
- `compose.lab.yml` is explicit test/combined-lab/simulation topology with PostGIS, migrate, API, web and optional MQTT. Its API and migration services share the lab `DATABASE_URL` environment anchor; this does not establish production credential separation.
- Tracked workflows found: CI (push-main/pull-request), isolated runtime lab (pull-request/manual), artifact-security qualification (pull-request/manual), and refreshed Distroless frontend qualification (pull-request/manual). No production deploy workflow was identified among these tracked workflows. External deployment settings remain unknown.
- `main.py` ordinary commercial/lot/evidence/audit handlers use route-local `SessionLocal()`; one lot path checks current commercial identity on the same ORM connection but does not install a DB ticket. This remains a request-writer bypass.
- `forest_context.py` uses an independent `engine.connect()` for context reads. `deployment_dossier.py` opens per-handler `engine.begin()` blocks, including a JSON engineering-export response. These remain read/write connection bypasses, not shared UoW.
- `evidence_objects_api.py` owns a local ORM session, persists pending metadata, performs an S3 write and finalizes metadata in separate commits. S3 and DB are not one atomic transaction; object-store principal/prefix policy and each DB phase need separate controls.
- `reconcile_evidence_objects.py` is explicitly operator-invoked, read-only by default and write-capable only with `--apply`; source says it is not scheduled/background. It needs a separately governed operator principal and dual-control contract.
- Three inspected `*_verify_worker.py` modules are bounded pure subprocess validators; advisory parent SQL uses caller-supplied connection. `advisory_tasks.py` explicitly has no autonomous runner, background runner or automatic retry.
- `edge_outbox.py` is a local SQLite cache; `virtual_edge.py` is a synthetic signed sender; `mqtt_runtime.py` is an optional private-lab Paho TLS bridge; each has a separate trust boundary and is not a canonical DB worker.
- `commercial_transition_runtime.py` uses a separate `NullPool` engine for a fixed synthetic writer mapping; this is not a general request UoW or approved production broker.
- `frontend/app/forest/lifecycle-export.ts` creates a CSV string client-side and labels dates as planning targets, not verified schedules. Inspected dossier engineering export is JSON. Streaming/file response/WebSocket/COPY/bulk absence is not established repository-wide.
- No conventional Procfile/Kubernetes/systemd/Render Blueprint process manifest appeared in the tracked tree inventory; external provider configuration and organization-level automation remain unknown.

The process/export inventory is still partial. No full dynamic call graph, repository-wide direct-driver proof, complete stream/COPY/bulk/read-replica scan, external scheduler inventory, S3 IAM proof or live role/catalog evidence is claimed. No code implementation or runtime validation was performed.

Status remains PROCESS_AND_EXPORT_INVENTORY_PARTIAL — REQUEST_UOW_DESIGN_PROPOSED — API_WRITER_AND_READ_BYPASSES_REMAIN — EXTERNAL_PROCESS_CONFIG_UNKNOWN — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD.
