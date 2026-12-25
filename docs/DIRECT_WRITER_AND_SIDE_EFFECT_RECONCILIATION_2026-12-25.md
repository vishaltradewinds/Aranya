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
