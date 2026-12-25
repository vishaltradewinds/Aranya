# ARANYA direct-writer and side-effect reconciliation — 25 December 2026

Status: **source-review tranche; incomplete; no runtime or database execution**.

## Scope and evidence boundary

- Repository tree was refreshed at branch `cto/spatial-postgis-qualification`; the tree contained 371 Python files under `backend/` and `infra/`.
- The existing `backend/tools/source_execution_map.py` was inspected as source, not executed. Its own contract is AST-only and heuristic: it can miss aliases, indirect calls, dynamic dispatch, SQL embedded in strings, non-Python code and external platform behavior; generic method names can also create false positives.
- This tranche manually inspected `backend/app/main.py`, `db.py`, `evidence_objects_api.py`, `network_api.py`, `commercial_lot_authority.py`, `commercial_work_authority.py`, `transaction_api.py`, `forest_context.py`, `mqtt_runtime.py`, `ai_gateway.py`, and `backend/scripts/reconcile_evidence_objects.py`.
- This is not a complete call graph, exhaustive writer inventory, live deployment route map, database catalog result, or security certification. No tests, typechecks, builds, scanner execution, OpenAPI execution, CI, migrations, database/API probes, object-store requests, MQTT connections, deployment or field operations were performed.

## Confirmed side-effect and writer surfaces

| Surface | Confirmed source behavior | Boundary / required follow-up |
|---|---|---|
| Database engine and session | `backend/app/db.py` creates a SQLAlchemy engine and `SessionLocal` at module import using runtime configuration. | Import-time engine construction is not proof of a database connection. Enumerate every import path and every DB session/write call before classifying startup side effects. |
| Application lifespan | `backend/app/main.py` lifespan calls `require_release_authority(RUNTIME)`, then `init_db()`, and conditionally `check_database(...)` when migrations are required. | Startup can invoke database initialization/readiness behavior. Exact effects depend on `init_db`, runtime profile and DB dialect; inspect and qualify separately. |
| Commercial/Forest route registration | Economy routers are registered only when `RUNTIME.economy_enabled`; Forest context/observation routers only when `RUNTIME.forest_enabled`; additional wildfire/simulation routers only when Forest is enabled, environment is development/test, and simulation is enabled. | Source declarations do not establish actual deployed flags or live route availability. Preserve environment-specific route matrix and verify only in an authorized later validation phase. |
| Lot/economy writes | `main.py` includes lot evidence verification and lot transition handlers that mutate ORM records, append transition/audit records and call `db.commit()`. | The selected lot helper resolves explicit commercial lot scope and revalidates identity, but the complete API/worker/raw-SQL writer set and database-enforced tenant policy remain open. |
| Evidence object upload | `evidence_objects_api.py` first inserts `STORAGE_PENDING` metadata and commits; then performs S3 `put_object`; then commits `STORED`. On S3 failure it attempts to persist `STORAGE_FAILED`; if final metadata commit fails after object upload, it reports pending finalization. | This is a cross-system non-atomic workflow. Existing reconciliation covers one S3-success/DB-finalization-failure case only. Still open: request idempotency, duplicate retries, object overwrite prevention/versioning, orphan objects, stale pending/failed policy, retention/legal hold/erasure, and authorization for every object read path. |
| Evidence reconciliation utility | `backend/scripts/reconcile_evidence_objects.py` is operator-invoked. Default mode reads pending rows and performs S3 HEAD checks; `--apply` requires PostgreSQL, row-locks a still-pending row, and promotes only exact bucket/key/object-id/digest/size matches. | Even dry-run performs external S3 reads. It is not a background worker and must not be scheduled implicitly. Apply mode remains an explicit operator action, not run in this tranche. |
| Network API | `network_api.py` performs scoped DB reads/writes; link creation resolves both source and target through `scoped_network`, rejects self-links and currently leaves evidence binding unavailable. | Application scope check is not RLS. Nullable-organization shared-network semantics, all direct DB paths and DB-enforced endpoint constraints remain unresolved. |
| Handover/transaction API | `transaction_api.py` imports the canonical transition runtime, scoped task/party helpers, evidence manifest builder and packet validator; it is a transaction-oriented mutation surface. | Every handler and helper must be mapped to exact tables, lock order, commit/rollback boundary, replay/idempotency behavior and independent authority checks. Settlement/payment authority is not inferred. |
| MQTT adapter | `mqtt_runtime.py` is a standalone CLI with explicit `acl`, `bridge`, and `drain` actions. It reads a local JSON config, uses TLS MQTT connect/subscribe/publish, can forward to a localhost API, and drains an explicitly scoped outbox. | No app startup scheduler was found in this inspected module. Broker credentials, ACL deployment, queue durability, replay and physical-device activation remain separately gated; this lab adapter is not field acceptance. |
| AI gateway | `ai_gateway.py` issues an HTTP request to the configured Ollama base URL and bounds response size/time. | Network egress and destination allowlisting/SSRF controls must be reviewed against runtime config. AI output is not an authority or operational command. |

## Writer and trust-boundary decisions

1. Do not treat application-level `scoped_*` checks as database-enforced tenant isolation.
2. Do not install blanket RLS based on this partial review. Finish table-to-owner/jurisdiction classification, route/query-to-table mapping, trigger/function/security-definer review, role ownership/BYPASSRLS analysis, and cross-tenant reviewer/share workflows first.
3. Treat all object storage writes and database commits as separate failure domains. Require stable idempotency keys and a formally specified state machine before production qualification.
4. Distinguish operator-invoked scripts, standalone adapters, application startup hooks, HTTP handlers, test/probe modules and CI workflows. Their presence in source does not mean they are deployed or scheduled.
5. Keep synthetic MQTT, spatial, wildfire and identity lab pathways distinct from production field activation and statutory authority.

## Next source-only work sequence

1. Inspect `init_db`, every imported router factory and the full set of registered route handlers; build a route-to-helper-to-table matrix.
2. Reconcile all 371 Python files and non-Python entrypoints with the AST heuristic, then manually disposition every candidate side-effect call (including subprocess, filesystem, network, object storage, SQL, scheduler, queue and messaging).
3. Enumerate all direct ORM writes, raw SQL writes, migration DDL, triggers/functions, CLI tools and worker entrypoints; record transaction and idempotency boundaries.
4. Extend the table-scope crosswalk to every Alembic-only Forest/GIS/operational table and every indirect evidence/audit parent.
5. Only after source freeze, seek explicit authorization for isolated validation. Live DB, production configuration, deployment, procurement and field activation remain separate approvals.

## Current status

**WRITER_INVENTORY_PARTIAL — MANUAL_SOURCE_REVIEW_ONLY — FULL_ROUTE/HELPER/TABLE_CROSSWALK_OPEN — RLS_DESIGN_BLOCKED_PENDING_COMPLETE_OWNERSHIP — TESTS_DEFERRED — PRODUCTION_HOLD**


## Source-only continuation — startup, forest context and observation routes (25 Dec 2026)

### Startup and schema ownership

- `backend/app/db.py` constructs the SQLAlchemy engine and session factory at module import from `RUNTIME.database_url`. This establishes engine construction, not a successful database connection.
- `init_db()` returns without schema creation when `RUNTIME.requires_migrations` is true. Otherwise it returns for non-SQLite URLs unless `RUNTIME.allow_create_all` is true; only then does it call `Base.metadata.create_all(engine)`. The source therefore confines implicit ORM bootstrap to local/development-style conditions; it does not establish the schema or migration revision of any running database.
- The FastAPI lifespan calls `require_release_authority(RUNTIME)`, then `init_db()`, then conditionally calls `check_database(...)` when migrations are required. Separately, `/health/ready` calls `check_database` on request using runtime-derived flags. These are application startup/readiness paths; neither was executed in this tranche.
- `Base.metadata` is assembled from ORM declarations plus registered commercial identity, review-grant, documentary-link and forest identity/consent metadata. The earlier Alembic reconciliation remains authoritative for the warning that metadata is not a complete physical-schema inventory: frozen migrations, hand-authored DDL, PostgreSQL functions/triggers and Alembic-only tables still require reconciliation.

### Route registration and access boundary

- `main.py` registers commercial/economy routers (AI, network, journey, work, transaction, evidence objects, and the inline lot/evidence/audit handlers) only when `RUNTIME.economy_enabled` is true.
- Forest context and observation routers are registered when `RUNTIME.forest_enabled` is true. Additional signed-intake, wildfire lifecycle/review/incident/response/closure/recovery, dossier, ASU, device, gateway, measurement, equipment and spatial routers are registered only when Forest is enabled, environment is development/test, and simulation is enabled.
- The observation router itself is registered for a Forest-enabled runtime even when simulation is false; its handlers reject requests when the router's simulation argument is false. Route registration is therefore not equivalent to successful handler eligibility. No deployed environment flags or live route table were checked.
- The managed forest identity path is selected when runtime is staging/production or managed forest issuer/key configuration is present. It requires issuer and key material, validates a trust snapshot, and resolves the session through database-backed identity resolution. Exceptions fail closed. Outside that path, forest principals use the legacy token decoder. This source distinction does not qualify institutional identity authority or provisioning.

### Forest context and synthetic observation crosswalk

| Route / surface | Tables / side effects visible in source | Application authorization | Boundary / unresolved work |
|---|---|---|---|
| `GET /api/v1/forest/units/{unit_id}/context` | Read-only raw SQL joining `forest_units`, `organizations`, `forest_context_grants`, and `users`. | `current_forest_principal`; explicit forest-context permission; exact organization, user, role, active unit, active grant, active user and Forest Department organization predicates. | Source-level read scoping only. Verify migration constraints, indexes, RLS and all other readers before declaring DB-enforced isolation. |
| `GET /api/v1/wildfire/units/{unit_id}/observations` | Read-only raw SQL from `wildfire_observations`; validates authority against `forest_observation_grants`, `forest_context_grants`, `forest_units`, `organizations`, and `users`. | Forest principal; simulation must be enabled; role must permit observation submission; exact org/unit/actor and active grants/records. Returns own simulated observations only, bounded to 100 plus a has-more indicator. | Synthetic history only; no confirmed incident. Inspect database constraints, retention, RLS and all other observation readers/writers. |
| `POST /api/v1/wildfire/units/{unit_id}/observations` | Raw SQL insert into `wildfire_observations`; transaction-scoped authority read and insert; unique conflict target is organization/unit/submitter/client-event. | Forest principal; simulation enabled; role permit; reserved `signed:` event prefix rejected; active authority and context grant checked under row-share locks on PostgreSQL. | Idempotent retry returns the existing row only when the canonical payload digest matches; mismatched reuse returns conflict. The payload is explicitly simulated and response is `OBSERVATION_ONLY`. This is not incident creation, dispatch, sensor truth or field acceptance. |

### Route-to-table writer matrix — current reviewed subset

| Route family | Main tables / helpers visible in inspected source | Write and transaction boundary | Authorization / unresolved boundary |
|---|---|---|---|
| Lot create / evidence / verification / transition | `lots`, `commercial_lot_scope`, `evidence`, `lot_transitions`, `audit_events`; `assert_current_commercial_identity`, `scoped_lot` | ORM add/flush/commit; lot transitions append transition and audit rows in same DB transaction. | Permission dependency plus commercial identity/scope checks. Need full query/table and DB policy crosswalk; application helper is not RLS. |
| Network | `networks`, `network_links`; `scoped_network` | Create/link use ORM commit. | Current org/active scope for both link endpoints; self-link rejected. Nullable-org shared network and database-enforced ownership unresolved. |
| Journey | `journeys`, `commercial_journey_scope`; `scoped_journey` | Create inserts journey and scope before commit; advance mutates journey and commits. | Active commercial permission and owner/org scope. Need concurrency/version/replay and DB-policy review. |
| Work tasks / outcomes / evidence / review | `work_tasks`, `work_outcomes`, `evidence_objects`, `commercial_task_evidence`, `commercial_outcome_manifests`, `commercial_outcome_reviews`; `scoped_journey`, `scoped_task`, `scoped_network` | ORM writes and commits; task evidence capture writes metadata and payload linkage in DB. | Permission and task/journey scope checks. File/object persistence and exact read authorization require full handler-level review; reviewer grants and authority linkage need DB-level reconciliation. |
| Handover / settlement | `handovers`, `commercial_handover_scope`, `commercial_handover_packets`, `commercial_handover_acknowledgements`, `settlements`; `scoped_task`, `active_party`, `recipient_handover` | Handover creation and acceptance mutate ORM records and commit; packet/ack records are persisted. Settlement endpoints currently return explicit non-operation responses in inspected source. | Distinct sender/recipient and recipient checks are present in application logic. No payment/settlement execution authority is established. Need lock/replay and complete foreign-key/policy mapping. |
| Forest context / observation | Tables listed above | Context is SELECT-only. Observation insert is a single SQL transaction with conflict-safe key. | Separate forest identity/RBAC path; synthetic-only observation semantics. Need full trigger/function and RLS review. |

### Decisions and remaining work

1. Keep the commercial and Forest authorization planes distinct. Do not use commercial organization ownership as a substitute for Forest jurisdiction/context grants.
2. Do not interpret the synthetic observation endpoint as a wildfire incident, emergency dispatch, or operational telemetry feed. Incident and response routers remain separately gated and require their own source and authority review.
3. Treat `create_all` as a local bootstrap convenience only. Managed schema ownership remains Alembic/migration-controlled; do not infer deployed schema state from ORM metadata.
4. The matrix above is a reviewed subset, not a complete route inventory. Continue with every handler in `main.py` and each registered router factory, then reconcile indirect helper queries, migrations, triggers/functions, CLI/worker paths and all Alembic-only tables.
5. Do not design or enable blanket RLS until table ownership/jurisdiction, shared access, reviewer workflows, foreign-key relationships, trigger/function security and database role attributes are mapped.

**Updated status:** STARTUP_AND_FOREST_ROUTE_REVIEW_PARTIAL — ROUTE/TABLE MATRIX_PARTIAL — MANUAL_SOURCE_REVIEW_ONLY — RLS_DESIGN_BLOCKED_PENDING_COMPLETE_OWNERSHIP — TESTS_DEFERRED — PRODUCTION_HOLD
