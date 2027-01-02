# ARANYA P0-A source entrypoint and side-effect register — 1 January 2027

## Status and decision

**P0_A_SOURCE_SURFACE_RECONCILIATION — REPOSITORY_TREE_ENUMERATED — SELECTED_ENTRYPOINTS_REVIEWED — FULL_CALL_GRAPH_NOT_ESTABLISHED — EXECUTABLE_VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD.**

This register advances P0-A by reconciling the tracked source tree with the existing transaction-boundary, process/export, trust-foundation and frontend/backend inventories. It is not a claim that every function, dependency-injection path, dynamic import, runtime flag, external integration or deployed process has been exhaustively traced.

No code implementation, test, build, typecheck, AST scanner execution, CI run, migration, database/catalog query, API/browser probe, container operation, external service call or deployment was performed.

## 1. Snapshot and enumeration method

- Repository: `vishaltradewinds/Aranya`
- Branch: `cto/spatial-postgis-qualification`
- Reviewed commit: `257cb0f2a77aaddcd1ad273b7f4c3663d3dc4055`
- PR: #3, base `cto/forest-conservation-reconciliation`
- GitHub recursive tree: 564 entries, not truncated.
- Top-level tracked entries: `backend/` 364; `frontend/` 75; `infra/` 43; `docs/` 62; `.github/` 6; remaining root/config entries 14.
- Tracked Python files: 393. Tracked TypeScript/JavaScript-family files: 36. Workflow YAML files: 4. No standalone `.sql` file was present in this tree; schema changes are represented through Python Alembic revisions and application code.
- Test-path files: 135 (path-based count, not a count of tests or a test result).

These counts are a tracked-tree inventory only. They do not include untracked workstation files, generated artifacts, dependencies, GitHub-hosted secrets/settings, external service configuration, deployed images, live database objects or provider-side processes.

## 2. Repository source-surface map

| Surface | Tracked footprint | P0-A interpretation |
|---|---:|---|
| Backend Python | 364 entries under `backend/` (393 Python files repository-wide, including infra/tests) | Largest executable surface. Must distinguish production modules, labs/probes, tests, scripts, migrations and pure helpers. |
| Frontend | 75 entries | Browser-side auth/session handling, API calls, local persistence/export, service worker and UI route exposure are independent security and data-flow surfaces. |
| Infrastructure/qualification | 43 entries | Shell scripts, Dockerfiles, MQTT/Postgres configs and qualification helpers can perform privileged or external operations; not all are runtime application code. |
| GitHub workflows | 4 workflow files | CI and qualification workflows are not production deployment evidence. Workflow permissions, secrets, artifact handling and external actions need separate review. |
| Root deployment/config | Dockerfile, Compose files, Alembic config, ignore/version files | Container entrypoints and local/lab topologies do not prove the deployed Render or other provider configuration. |
| Alembic | root Alembic scaffold plus backend Alembic environment and revisions | Migration execution is a separate privileged principal and remains prohibited absent approval. |
| Documentation | 62 entries | Design/acceptance intent is not implementation evidence; conflicting or stale docs must be reconciled against source at the current head. |

## 3. Source execution and side-effect register

### 3.1 HTTP application and router assembly

| Entry point / family | Source evidence at reviewed head | P0-A disposition |
|---|---|---|
| `backend/app/main.py` | Constructs FastAPI app; startup invokes release-authority gate, DB initialization and managed schema readiness; registers routers conditionally using runtime flags. | Canonical HTTP assembly point. Exact deployed flags and external routing are unknown. |
| Main commercial lot/evidence/audit handlers | Route-local `SessionLocal()`; commits in handlers. Lot creation additionally locks/checks current commercial identity using its writer session connection. | **WRITER_BYPASS / PARTIAL SAME-SESSION CHECK**. No request ticket installation demonstrated. |
| `network_api.py`, `journey_api.py`, `work_api.py`, `transaction_api.py` | Permission dependencies plus route-owned sessions and handler commits. | **WRITER_BYPASS / READ_ONLY_BYPASS** pending one request-scoped transaction and DB-verified context. |
| `evidence_objects_api.py` | Metadata transaction, S3 write, metadata finalization transaction; bounded upload and separate GET session. | **MULTI_SYSTEM_SIDE_EFFECT**. Requires idempotency, separate S3 workload identity/prefix policy, reconciliation and ticketed DB phases. |
| `forest_context.py` | Principal dependency resolves identity; handler uses its own `engine.connect()`. | **READ_ONLY_BYPASS**. Identity resolution and protected read do not share a verified request transaction. |
| `wildfire_observation.py` | Router factory receives raw Engine; handler uses engine-owned transaction. | **PARTIALLY_BOUND** only at SQL transaction level; no verified context ticket shown. |
| Simulation-only Forest routers | Main app registers signed intake, review, incident, response, closure, recovery, lifecycle, dossier, site design, ASU, device, gateway, measurement, equipment and spatial families behind development/test + simulation gates. | **LAB_ONLY_BY_SOURCE_GATE**. Confirm no deployed flag combination exposes these paths; do not infer production qualification from their existence. |
| Economy and AI routes | AI route has separate provider-egress concern; economy router registration depends on runtime flag. | AI egress requires data-minimization/provider-purpose controls. Router inclusion is not a deployed route inventory. |

### 3.2 Database, migration and schema execution

| Surface | Source evidence | P0-A disposition |
|---|---|---|
| `backend/app/db.py` | Module-level SQLAlchemy Engine and `SessionLocal` from runtime DATABASE_URL. | Shared factory is not itself a request transaction/context boundary. |
| Alembic environments and revisions | `backend/alembic/env.py`, `backend/alembic/versions/0001_...` through `0033_...`; root Alembic scaffold also exists. | Separate migration principal. Prior source review found no migration-defined ENABLE/FORCE RLS or CREATE POLICY in revisions 0001–0033. No live catalog was queried; manually provisioned database policy remains unknown. |
| ORM metadata / handwritten DDL / triggers | Models, migration code and schema-readiness/security helpers represent overlapping schema authority. | Reconcile authoritative DDL, ORM metadata, trigger/function ownership and migration ownership before qualification. Append-only triggers are not tenant isolation. |
| DB probes and readiness | Modules include schema readiness, DB login/security/TLS and migration ownership probes. | Probe source exists; no probe was run. Probe credentials and deployment use must be separately classified. |
| Raw Engine router factories | Multiple Forest router factories accept Engine and open their own connection/transaction. | Refactor target: pass a request-scoped unit of work or connection provider, never a raw Engine to protected route handlers. |

### 3.3 Non-HTTP processes, operators and external systems

| Process / integration | Tracked source | Required principal boundary |
|---|---|---|
| Evidence reconciliation CLI | `backend/scripts/reconcile_evidence_objects.py` | Operator-invoked, read-only by default; explicit `--apply` is write-capable. Needs separate narrow operator identity, dry-run/apply controls, audit and ticketed DB transaction. |
| Alembic migration | `backend/alembic/`, `backend/alembic.ini` | Dedicated migration role; never reuse API runtime credentials. |
| Verifier subprocesses | advisory/commercial/lifecycle verifier modules and `infra/qualification/` verifier tools | Keep credential-free and bounded stdin/stdout; caller owns DB transaction. |
| Advisory ledger/tasks | `advisory_ledger.py`, `advisory_tasks.py` | Helpers accept caller connection; preserve caller-owned transaction and prohibit hidden connection creation. |
| Edge/local outbox | `edge_outbox.py`, `virtual_edge.py`, related edge adapters | Local/synthetic cache is not a trusted production edge identity or durable synchronization guarantee. |
| MQTT | `mqtt_*.py`, `infra/mqtt/*`, lab Compose | Separate broker/device credentials, topic ACLs, certificate lifecycle, replay and device-to-unit/action authorization. Lab configuration is not production transport qualification. |
| Object storage | `evidence_objects_api.py`, reconciliation CLI | S3 principal and object-prefix policy separate from request DB ticket; DB/object-store consistency is a saga/reconciliation problem, not an atomic transaction. |
| AI provider | `ai_gateway.py`, `ai_api.py` | Separate provider credential, tenant-purpose, minimization, retention and egress controls. |
| Device/protocol adapters | Modbus, ONVIF, battery/solar, sensor and OEM profile modules | Treat device/network access as a separate capability boundary; source profile presence does not establish physical device trust or field deployment. |
| Scheduled/background work | No production scheduler/queue process was established by the selected source review. | **UNKNOWN**, not “absent”. Inspect all dynamic scheduling/import paths and external schedulers before release. |

### 3.4 Frontend and browser-side execution

The tree contains 36 TypeScript/JavaScript-family files and 75 frontend entries. High-value surfaces include:

- `frontend/lib/aranya-api.ts` and `frontend/lib/aranya-contracts.ts`: API transport and client/server contract boundary.
- `frontend/app/*`: stakeholder route trees and role/domain presentation; UI hiding is not authorization.
- `frontend/app/forest/draft-backup.ts`: local draft persistence; browser storage is not an authoritative evidence ledger.
- `frontend/app/forest/lifecycle-export.ts`: client-side CSV serialization; planning targets must not be presented as verified service schedules.
- `frontend/public/sw.js`: service-worker caching/update behavior; authenticated or restricted data must not be accidentally cached/shared.
- `frontend/components/backend-capability-gate.tsx`: frontend capability gating; backend authorization remains authoritative.
- `frontend/scripts/*` and `frontend/tests/*`: build profile and browser qualification helpers; these were not executed.

The frontend requires a dedicated route-by-route and storage/network review. The present register does not claim that every fetch, browser storage operation, service-worker cache rule, token lifecycle, export or UI permission condition has been traced.

## 4. Existing scanner: coverage and false-confidence controls

`backend/tools/source_execution_map.py` was fetched and statically inspected, not executed.

What it does:
- Parses Python files with the Python AST.
- Recursively scans `backend/` and `infra/` for `*.py`.
- Records selected imports, selected leaf-name call signals, literal environment-key reads, route decorators, entrypoint guards and router include expressions.
- Emits JSON or a compact summary.

Material limitations:
1. It excludes frontend TypeScript/JavaScript, SQL (none tracked separately in this snapshot), shell, Dockerfiles, Compose, YAML workflows, TOML/INI, MQTT config, provider configuration and external systems.
2. It matches selected leaf function names, not semantic operations; aliases, wrappers, imported callables, callbacks and dynamic dispatch can be missed.
3. It does not construct an interprocedural call graph or resolve dependency injection, router factory return values, mounted router conditions or complete route registration.
4. It collects router mounts internally but does not include them in its returned per-file record.
5. It does not establish which code is reachable in a deployed runtime, nor the actual environment flag values.
6. It cannot prove transaction ownership, same-connection identity binding, role grants, RLS, object-store ACLs, provider scopes or external scheduler state.
7. It is a source aid, not a security proof. Running it is not required to understand these limits and was not authorized in this phase.

**Decision:** do not label the AST scanner output “complete inventory” or use its summary counts as a deployment-readiness gate.

## 5. P0-A remaining coverage ledger

| Work item | Current status | Closure evidence required |
|---|---|---|
| Tracked repository tree enumeration | **COMPLETE FOR COMMIT 257cb0f** | Refresh tree at any later head; retain counts and exclusions. |
| Main API entrypoint and selected transaction paths | **REVIEWED, NOT EXHAUSTIVE** | Every mounted router factory, endpoint and dependency chain mapped to exact SQL connection/transaction. |
| Backend Python call sites | **PARTIAL** | Static whole-tree classification of all 393 Python files, including helper call sites, imports, subprocesses, filesystem, DB, network, scheduler and provider operations. |
| Frontend TS/JS execution paths | **PARTIAL** | All 36 files classified; auth/token storage, fetch, service worker, browser persistence, export and dynamic route behavior traced. |
| Infra/workflow/config execution | **PARTIAL** | All 43 infra entries and 4 workflows plus root container/Compose/Alembic configs mapped to privilege, secrets, network and mutation capability. |
| Migration/schema authority | **PARTIAL** | Reconcile all revisions and root/backend Alembic config; establish intended role/ownership/RLS contract. Live catalog remains a separate approval-gated qualification step. |
| External providers and deployed topology | **UNKNOWN** | Approved read-only inventory of Render/service settings, DB role setup, S3, AI provider, MQTT, secrets, schedulers, DNS/ingress and network policy. |
| Complete dynamic reachability/call graph | **NOT ESTABLISHED** | Explicitly bounded architecture plus static call-site evidence and later approved validation; cannot be inferred from AST counts. |

P0-A must not be declared closed while backend Python, frontend, infra and external runtime coverage remain partial/unknown.

## 6. Required next sequence

1. **P0-A1 — Backend source classification:** classify every backend Python module by runtime class (HTTP, dependency, domain helper, migration, CLI, probe, lab, test, worker/verifier) and enumerate every DB/network/filesystem/subprocess/storage/scheduler side-effect site with caller and transaction owner.
2. **P0-A2 — Frontend source classification:** trace API transport, auth/session, browser storage, service worker, exports, route gates and all network calls.
3. **P0-A3 — Infrastructure/process classification:** map Dockerfiles, Compose, workflows, shell scripts, MQTT/Postgres config and qualification tooling to principals, secrets, networks and mutation rights.
4. **P0-A4 — External topology evidence:** prepare a read-only evidence request/checklist for provider-side settings and integrations. Do not inspect or mutate protected settings without explicit approval.
5. **P0-A5 — Reconcile inventory to P0-B/C/D:** only then finalize the request UoW, DB role/RLS, Forest authority, evidence-store and external-side-effect design decisions.
6. **Validation authorization remains separate:** no tests, builds, typechecks, CI, migrations, catalog probes, API/browser checks or external service probes until the engineering freeze and explicit validation approval.

## 7. Release disposition

- P0-A: **IN PROGRESS — REPOSITORY TREE ENUMERATED — SOURCE CLASSIFICATION PARTIAL**
- P0-B trusted request context/UoW: **DESIGN RECONCILIATION REQUIRED — IMPLEMENTATION NOT AUTHORIZED**
- P0-C DB object security and Forest authority: **OPEN**
- P0-D evidence and external side-effect controls: **OPEN**
- P0-E qualification: **PLAN ONLY — EXECUTION NOT AUTHORIZED**
- PR #3: retain open/draft/unmerged.
- Production: **HOLD / NO-GO**.

This register supersedes no prior design or acceptance authority. It is a current-head evidence index and explicit statement of what remains unproven.
