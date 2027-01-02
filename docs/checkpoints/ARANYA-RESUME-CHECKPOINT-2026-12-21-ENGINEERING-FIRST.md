# ARANYA engineering-first resume checkpoint — 21 December 2026

## Governance and repository state

- Repository: vishaltradewinds/Aranya
- Pull request: #3 — https://github.com/vishaltradewinds/Aranya/pull/3
- Branch: cto/spatial-postgis-qualification
- Latest commit in this increment: 80c7a72b3ed1a7ec08053b131dd8816f8c18f9b2
- PR remains open, draft and unmerged; production remains HOLD.
- User instruction: complete platform engineering first; tests and consolidated validation later.
- Continue only on this existing PR branch. No new branch/workspace, merge, deployment, production DB mutation, identity provisioning, staging configuration, procurement or field activity without explicit approval.

## Engineering changes in this increment

1. Added backend/app/schema_inventory.py as read-only engineering instrumentation. It inventories SQLAlchemy metadata, visible database tables/columns/constraints/indexes, Alembic revisions, PostgreSQL schemas, views, materialized views, sequences, relation owners/RLS flags, policies, triggers, functions, extensions, table grants and role memberships. It does not issue DDL/DML and does not infer tenant ownership.
2. Expanded the tenant-isolation architecture document with source-level ORM findings:
   - one module-level SQLAlchemy engine and SessionLocal from one DATABASE_URL;
   - lots has producer_id but no organization_id; journeys has stakeholder_id but no organization_id;
   - audit_events.entity_id, evidence.entity_id and evidence_objects.entity_id are generic references without a declared FK to one canonical parent;
   - several actor/assignment/custody/party/payment fields are strings without user FKs;
   - selected evidence_id references lack declared ORM foreign keys;
   - commercial scope and grant tables are distinct canonical ownership and sharing structures.
3. Expanded the inventory utility's catalog scope; no execution or validation of the utility has occurred.
4. Documented that the current spatial UI/backend remains a synthetic local-grid system using SRID 0 synthetic coordinates, not authoritative geography, surveyed boundaries, field GNSS, or operational acceptance.

## Current engineering status

- DB-04 catalog inventory: instrumentation added; not run. Complete catalog, all migration parity, default privileges, column grants, full object ownership and all schema objects still need evidence.
- Tenant ownership: source gaps identified; canonical lot/journey ownership and polymorphic audit/evidence references still need resolution.
- Tenant trust boundary: decision remains open. Caller-writable GUC-only authorization is rejected. No tenant broker, tenant-bound login lifecycle, signed database-verifiable context, persistent RLS policies, tenant-specific credentials or runtime grants have been implemented.
- Forest identity: the existing managed verifier and synthetic transaction-bound dual-consent executor remain bounded lab/source implementations. No production authorization service, institutional administrator pair, real authority evidence, or live key custody.
- Spatial: synthetic local-grid and PostGIS containment source exists; no authoritative CRS, field boundary provenance, surveyed asset geometry or field acceptance.
- Database roles/RLS: no persistent role/RLS migration or live Neon catalog evidence.
- Production/staging: HOLD.

## Test and validation gate

No tests, test suites, workflows, migration replays, PostgreSQL probes, inventory commands, or consolidated validation were started in this increment. Do not report prior-head results as current-head results. Testing remains deferred until engineering freeze.

## Next engineering sequence

1. Complete source and migration inventory for every schema object and reconcile ORM, Alembic revisions, raw SQL, triggers, functions, views, partitions, grants and role ownership.
2. Resolve canonical ownership for lots, journeys, audit/evidence references, actor identifiers, handover sender/recipient semantics and exact cross-tenant review grants.
3. Threat-model and select the database-authenticated tenant context mechanism. It must resist arbitrary caller-supplied GUC values and must bind tenant, actor, domain, role, epoch, expiry and revocation semantics.
4. Design and implement tenant isolation and least-privilege roles in disposable lab-only migrations after the schema inventory and trust boundary are settled.
5. Complete transaction-bound production identity authorization design separately from the existing synthetic fixture executor.
6. Complete spatial governance architecture and source integration without promoting synthetic geometry to field evidence.
7. Freeze engineering only after all source changes and documentation are complete; then run consolidated validation once on the frozen exact head.

Checkpoint status: ENGINEERING_OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Follow-on engineering increment — catalog coverage (21 Dec 2026)

- Expanded `backend/app/schema_inventory.py` to capture partition metadata, PostgreSQL role security attributes, column-level grants and schema-scoped default privileges.
- Corrected ORM/catalog parity comparison to use exact schema-qualified names instead of stripping schemas and risking false matches across schemas.
- Anchored Alembic configuration discovery at the backend directory with a working-directory fallback.
- Updated `docs/TENANT_ISOLATION_ARCHITECTURE_2026-12-21.md` with the exact scope and limitations of the new instrumentation and the unresolved canonical-ownership decisions.
- This was a source/documentation change only. The inventory utility was not executed. No tests, workflows, migration replays, database probes or consolidated validation were started.
- No tenant context mechanism, persistent RLS, role/grant migration, tenant credential lifecycle or production authorization service is claimed.
- PR #3 remains open/draft/unmerged; production remains HOLD.

Current status: ENGINEERING_OPEN — CATALOG INSTRUMENTATION EXPANDED — TRUSTED TENANT CONTEXT UNRESOLVED — TESTS_DEFERRED — PRODUCTION_HOLD


## Further source engineering increment — canonical ownership and catalog parity

- Fixed default-schema normalization in `backend/app/schema_inventory.py`: PostgreSQL's default schema is represented consistently with unqualified SQLAlchemy metadata, while non-default schemas remain schema-qualified. This prevents false ORM/catalog mismatch reports for the default schema.
- Reviewed existing lot, journey, task, outcome/evidence and handover scope guards in `commercial_lot_authority.py`, `commercial_work_authority.py`, `journey_api.py`, `work_api.py` and `transaction_api.py`.
- Confirmed current application ownership paths: lot and journey ownership is explicitly mapped through commercial scope tables; tasks derive scope through journeys; handovers bind organisation, sender, recipient, task and journey. These are application guards, not persistent DB isolation.
- Documented a composite-constraint design direction without adding duplicate tenant columns or assuming legacy producer/stakeholder strings are authoritative tenant mappings.
- No tests, workflows, inventory execution, migration replay, database probes or DB changes were initiated.
- Current head advanced through source/documentation commits; PR #3 remains draft/unmerged and production remains HOLD.

Status: ENGINEERING_OPEN — APPLICATION OWNERSHIP PATHS DOCUMENTED — DATABASE INTEGRITY/RLS NOT IMPLEMENTED — TESTS_DEFERRED — PRODUCTION_HOLD


## Further engineering increment — commercial schema ownership matrix (21 Dec 2026)

- Reviewed the current `backend/app/db.py` ORM definitions; Alembic revision `0001_aranya_initial.py`; commercial revisions `0024`–`0033`; and the current `journey_api.py`, `work_api.py`, `transaction_api.py`, `commercial_lot_authority.py`, and `commercial_work_authority.py` source.
- Confirmed source-level cross-column integrity gaps that must be addressed before RLS: owner and organization are independent FKs in lot/journey scopes; reviewer and reviewer organization are independent; task evidence owner/org/task are independent; outcome manifest/review outcome-task-evidence relationships are not fully composite; handover scope task/journey/org/sender/recipient are independently referenced; acknowledgement recipient is not DB-bound to the handover scope recipient.
- Confirmed generic audit/evidence entity identifiers remain polymorphic strings without typed parent FKs. `lots.producer_id` and `journeys.stakeholder_id` are strings rather than typed user FKs; `work_tasks.assigned_to`, settlement payer/payee, and other party identifiers still need explicit identity semantics.
- Documented observed atomic API write paths and separated their application transaction guarantees from database-enforced referential guarantees. The review is bounded and is not an exhaustive enumeration of every raw SQL, worker, probe or direct DB write path.
- Added constraint design candidates (user/org composite keys, scope ownership, task/evidence/outcome linkage, handover party/packet acknowledgement linkage, and typed polymorphic parents). No migration or constraint was implemented because complete source and migration reconciliation remains open.
- The branch tree contains revisions `0001`–`0033`; only the initial revision and commercial revisions `0024`–`0033` were inspected in this increment. Revisions `0002`–`0023`, all trigger/function semantics, complete raw SQL write inventory and live/disposable catalog parity remain outstanding.
- No tests, workflows, migration replays, inventory execution, PostgreSQL probes, DDL/DML, database role/RLS changes or production changes were initiated.
- Documentation commit: `72746dcf64bb5d1c5de425afd66b5e0bbd3af7aa`.
- PR #3 remains open/draft/unmerged; production remains HOLD.

Current status: ENGINEERING_OPEN — COMMERCIAL OWNERSHIP MATRIX DOCUMENTED — COMPOSITE DB INTEGRITY NOT IMPLEMENTED — RAW WRITE/MIGRATION RECONCILIATION INCOMPLETE — TESTS_DEFERRED — PRODUCTION_HOLD


## Further engineering increment — forest hierarchy and spatial evidence boundary (21 Dec 2026)

- Reviewed Alembic revisions `0002`, `0003`, `0008`, `0012`, and `0019`–`0023`, plus `forest_context.py`, `forest_rbac.py`, `spatial_workspace.py`, `spatial_assessment.py` and `statutory_policy.py`.
- Confirmed `forest_units` is an organization-scoped parent tree with a composite parent FK and self-parent check; context grants and subsequent workflow grants bind users to organization/unit tuples.
- Confirmed wildfire lifecycle records use composite source/actor/evidence bindings and synthetic-only checks. ASU set and spatial grant relationships are also composite and scoped.
- Confirmed spatial envelopes and points are integer local-grid fixtures; PostGIS containment uses SRID 0. This is not authoritative geography, surveyed geometry, official forest boundaries, geodesic analysis or field acceptance.
- Confirmed `forest_units.kind` remains a free string in the inspected migration; the schema does not establish the official MP division/range/sub-range/beat taxonomy, statutory reserve overlays or competent authority. The pure statutory readiness policy is explicitly synthetic/advisory, and the RBAC map grants no role to `statutory:approve`.
- Added explicit architecture separation for administrative jurisdiction, infrastructure/asset location and statutory decision authority; defined required provenance for future authoritative GIS and statutory authority records. No jurisdiction tables, boundary data, authority grants or field records were added.
- Documentation commit: `1a458217b53d1aba463155cee8b1bc3b73f0bf55`.
- Commercial ownership matrix documentation commit: `72746dcf64bb5d1c5de425afd66b5e0bbd3af7aa`.
- No tests, workflows, migration replays, inventory execution, PostgreSQL probes, DDL/DML or production changes were initiated. PR #3 remains draft/unmerged; production remains HOLD.

Current status: ENGINEERING_OPEN — COMMERCIAL OWNERSHIP MATRIX DOCUMENTED — FOREST JURISDICTION/GIS AUTHORITY BOUNDARY DOCUMENTED — SOURCE/MIGRATION RECONCILIATION INCOMPLETE — TESTS_DEFERRED — PRODUCTION_HOLD


## Further engineering increment — database tenant-context trust boundary (21 Dec 2026)

- Reviewed `db.py`, `auth.py`, `managed_identity_token.py`, `managed_identity_resolution.py`, `db_security_probe.py`, `db_login_probe.py` and `runtime_config.py`.
- Confirmed runtime currently has one process-global SQLAlchemy engine/session factory; no tenant-specific connection routing or authenticated database tenant identity is implemented.
- Managed identity verifies EdDSA token claims and resolves current canonical identity in application code, but this does not bind the PostgreSQL session to the tenant.
- Reaffirmed caller-writable GUC-only tenant authorization is rejected.
- Distinguished the source-only synthetic rollback RLS probe and temporary direct-login experiment from production runtime isolation. Neither probe was run in this increment; no live roles, policies or database login separation are claimed.
- Documented the option trade-off: tenant-bound login plus connection broker is a viable lab candidate but needs credential/pool lifecycle and fail-closed routing design; signed context requires an independently verifiable database-side cryptographic primitive and key custody not yet established. No mechanism was selected.
- Added threat-model acceptance requirements for SQL injection/application compromise, pool reuse, workers, privileged operators, cross-tenant grants, revocation, BYPASSRLS, FORCE RLS and fail-closed behavior.
- Documentation commit: `efd2b3362fea7556be4044a27691ee1cef65e54a`.
- No tests, workflows, migration replays, inventory execution, PostgreSQL probes, DDL/DML, persistent roles/RLS, tenant credentials, or production changes were initiated. PR #3 remains draft/unmerged; production remains HOLD.

Current status: ENGINEERING_OPEN — COMMERCIAL OWNERSHIP MATRIX DOCUMENTED — FOREST JURISDICTION/GIS AUTHORITY BOUNDARY DOCUMENTED — DB TENANT TRUST MECHANISM UNDECIDED — SOURCE/MIGRATION RECONCILIATION INCOMPLETE — TESTS_DEFERRED — PRODUCTION_HOLD


## Further engineering increment — complete migration-chain review and raw write-path inventory (21 Dec 2026)

- Inspected all 33 Alembic revision files `0001`–`0033` at source level. No migration was replayed and no live catalog was queried.
- Reconciled the forest migration families: organization/unit context; device and telemetry; synthetic spatial; satellite/gateway fixtures; advisory simulation; synthetic wildfire incident lifecycle; commercial ownership/evidence/handover; and forest identity/consent.
- Identified migration 0009's temporary receipt backup/data transformation; migrations 0013–0018's raw SQL trigger/function DDL; dialect differences between PostgreSQL and SQLite evidence guards; and the need for catalog inventory of functions/triggers/privileges in addition to tables/columns/FKs.
- Classified principal direct-SQL write paths in wildfire observation/review/incident/response/closure/recovery, device provisioning, gateway diagnostics, advisory simulation ledger/tasks, and deployment dossier/review. Also reviewed ORM paths for commercial lots, networks, evidence objects and handovers.
- Identified a non-atomic external object-store/database write boundary in `evidence_objects_api.py`: object storage occurs before database commit, so a later DB failure can orphan an object. A future outbox/compensation lifecycle is required; not changed here.
- Identified that network link same-organization enforcement is application-level and its optional evidence binding is currently rejected by API; the database does not independently enforce a typed evidence link.
- Updated architecture document with the complete revision-family map, raw SQL/ORM write-path table, evidence-control distinctions and remaining reconciliation steps.
- Documentation commit: `2d31db0aaa3d69fa8a9cae0cee9213e3a3a14c38`.
- Still outstanding: exhaustive call-site mapping across all 201 backend application Python modules (including probes/labs/workers/adapters), complete ORM-to-revision parity, party identifier semantics, all external side effects, and route-mount/production reachability classification.
- No tests, workflows, migration replays, inventory execution, PostgreSQL probes, DDL/DML, role/RLS changes, object-store operations or production changes were initiated. PR #3 remains draft/unmerged; production remains HOLD.

Current status: ENGINEERING_OPEN — ALL 33 MIGRATION FILES SOURCE-REVIEWED — PRINCIPAL RAW WRITE PATHS CLASSIFIED — EXHAUSTIVE MODULE/CALL-SITE INVENTORY OPEN — DB INTEGRITY/RLS NOT IMPLEMENTED — TESTS_DEFERRED — PRODUCTION_HOLD


## Further engineering increment — route exposure and bootstrap lifecycle review (21 Dec 2026)

- Reviewed `main.py`, `runtime_config.py` and `db.py` for runtime profiles, route registration, release gate and schema initialization.
- Confirmed synthetic wildfire/dossier/device/gateway/spatial routers are registered only for development/test with forest enabled and simulation true. They are not registered by the reviewed source in staging/production profiles.
- Confirmed economy routers and forest context/observation routers are independently selected by application domain flags. Managed runtime forbids `combined_lab`; staging requires simulation and production forbids simulation.
- Confirmed production startup is intentionally blocked by `require_release_authority` at import and lifespan. This is a release HOLD, not a production readiness result.
- Confirmed one global SQLAlchemy engine/session factory remains. `init_db()` is called at module import and lifespan; its guard prevents managed PostgreSQL `create_all`, but import-time initialization remains an application lifecycle concern.
- Documented explicit route allowlisting, import-safe app factory/lifespan, and runtime-profile route qualification requirements. No route/bootstrap code was modified and no application was started.
- Architecture documentation commit: `278b595ec703a77e5ec8e54f5790faaf41377d74`.
- No tests, workflows, migration replays, inventory execution, PostgreSQL probes, DDL/DML, runtime route enumeration or production changes were initiated. PR #3 remains draft/unmerged; production remains HOLD.

Current status: ENGINEERING_OPEN — ALL 33 MIGRATION FILES SOURCE-REVIEWED — PRINCIPAL RAW WRITE PATHS CLASSIFIED — ROUTE/BOOTSTRAP BOUNDARIES DOCUMENTED — EXHAUSTIVE MODULE/CALL-SITE INVENTORY OPEN — DB INTEGRITY/RLS NOT IMPLEMENTED — TESTS_DEFERRED — PRODUCTION_HOLD


## Backend package inventory and targeted side-effect review — 21 December 2026

- Added `docs/BACKEND_MODULE_INVENTORY_2026-12-21.md`, covering all 201 Python paths directly under `backend/app/` at source tree head `76ec9c39e3627c8e5d6c07103462100fc2b043f3`. The labels are filename-based review queues only; full line-by-line source and caller tracing remains open.
- Targeted source review found the evidence-object S3-before-DB-commit orphan/retry gap and import-time `init_db()` call in `main.py`; remediation is intentionally deferred until idempotency, outbox, compensation, entrypoints and deployment lifecycle are fully designed.
- Reviewed commercial API/auth paths and synthetic edge/MQTT entrypoints. Application-level scoping and current identity checks do not create a DB-authenticated tenant boundary. Local SQLite outbox and MQTT CLI are synthetic transport components, not proof of production workers or physical integration.
- New inventory/documentation commits: `d47a12127b894824682906939e38acf708f71d54` (module inventory), followed by the architecture and checkpoint updates in this commit chain.
- No tests, workflows, app startup, migration replay, inventory execution, database probe, external storage/MQTT operation, merge or deployment was performed. Tests remain deferred; PR #3 stays draft/open/unmerged; production remains HOLD.

Status: ENGINEERING_OPEN — 201 BACKEND PACKAGE PATHS INVENTORIED — TARGETED SIDE-EFFECT GAPS RECORDED — EXHAUSTIVE CALL-SITE AND ORM/ALEMBIC RECONCILIATION OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## ORM/Alembic source reconciliation increment — 21 December 2026

- Read `backend/app/db.py` and compared conventional ORM definitions plus dynamic metadata registrations with frozen revision `0001`, commercial revisions `0024`–`0031`, and forest identity revisions `0032`–`0033` at source level.
- Documented 24 conventional ORM table classes, dynamic commercial identity/review-grant/documentary-link metadata, and dynamic forest identity/consent metadata. Forest operational/context/wildfire/spatial/device/advisory schema from revisions `0002`–`0023` is migration-owned and is not fully represented by `Base.metadata`.
- Identified default semantics requiring explicit classification: several Python-side ORM defaults are not database server defaults in frozen revision `0001`. Do not convert them without raw-SQL writer and caller compatibility review.
- Documented dual definitions between application metadata helpers and independent frozen migration definitions, plus the broader schema object classes that `Base.metadata` cannot capture (functions, triggers, privileges, RLS, partitions, extensions and migration-only relations).
- Architecture update commit: `8cd5fd218e455176dfd62a9750ea23cfac2594c7`. Source-only review; no Alembic import/replay, metadata comparison script, DB connection/catalog query, test, workflow, app startup or schema change.

Status: ENGINEERING_OPEN — 201 BACKEND PACKAGE PATHS INVENTORIED — CORE/COMMERCIAL/IDENTITY ORM-TO-MIGRATION SOURCE RECONCILIATION DOCUMENTED — AUTOMATED PARITY AND FULL OBJECT LEDGER OPEN — EXHAUSTIVE MODULE/CALL-SITE REVIEW OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Alembic configuration and migration-entrypoint review — 21 December 2026

- Read `backend/alembic.ini`, `backend/alembic/env.py`, `backend/app/db.py`, `backend/app/main.py`, backend package metadata, backend CI workflow and the API container build/entrypoint.
- Confirmed Alembic uses `%(here)s/alembic` and `%(here)s` for stable script/import paths; `target_metadata` is the partial `Base.metadata` imported from `app.db`; no include/exclude object filters or schema filters are configured.
- Offline migration mode still imports `app.db`, which loads runtime configuration and constructs a global engine/session factory. Online mode accepts a caller-supplied connection, but otherwise creates its own NullPool engine/connection.
- Confirmed the API container starts `uvicorn app.main:app`; `main.py` calls `init_db()` at import and in lifespan. Managed runtime forbids `create_all`, but local/test import may still trigger schema bootstrap. This reinforces the need for an explicit, side-effect-free metadata declaration surface and app factory, after entrypoint contracts are fully mapped.
- Confirmed Alembic metadata is incomplete by design: forest operational schema and migration-only functions/triggers/privileges/policies are outside `Base.metadata`. Autogeneration must not treat absent ORM objects as safe drops or a complete schema diff.
- Reviewed CI invocation and identified three worker-named modules, but did not infer deployed workers or scheduler activity from filenames. Actual import graph, process/scheduler manifests and all CLI entrypoints remain to be traced.
- Architecture section 20 records configuration, side-effect boundaries, autogeneration risks and required future design controls.
- No Alembic import/invocation, metadata extraction, autogeneration, test, workflow, app startup, migration replay, DB connection/catalog query, or runtime change was performed.

Status: ENGINEERING_OPEN — ALEMBIC CONFIGURATION SOURCE-REVIEWED — PARTIAL METADATA/AUTOGENERATION LIMITS DOCUMENTED — IMPORT-TIME ENGINE/BOOTSTRAP COUPLING CONFIRMED — FULL ENTRYPOINT/WORKER CALLER TRACE OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


### Container topology and worker source review — 21 December 2026

- Read root `Dockerfile`, `docker-compose.yml`, local `compose.lab.yml`, and all three worker-named verifier modules.
- Default Compose and both API Docker stages launch only the FastAPI/Uvicorn API; no resident worker/scheduler/migration service is declared there. The explicitly local simulation Compose defines a one-shot `alembic upgrade head` migration service, PostGIS database, API, web and optional MQTT service. This is not production deployment evidence.
- Advisory, commercial and lifecycle worker modules are bounded stdin/stdout verifiers with no application DB/runtime or network imports. Their contracts are synthetic/documentary and explicitly do not verify provenance, statutory authority, or production authorization. A separate process is not an OS sandbox or independent identity.
- Actual caller/subprocess tracing, process resource/time limits, environment/credential inheritance and external scheduler topology remain open. No worker was executed and no process, container, broker or database was started.


### Worker, subprocess and MQTT caller trace — 21 December 2026

- Traced `lifecycle_verify_worker.py` to `infra/qualification/lifecycle_verifier.py` and the PR-triggered `lab-runtime.yml` networkless verifier step. It consumes synthetic packets and runs in a no-network, read-only, UID 10002, capability-dropped, resource-limited container without app credentials. CI host/Docker daemon remain the trust root.
- Traced `commercial_verify_worker.py` to `infra/qualification/commercial_verifier.py` and the PR-triggered networkless commercial verifier step. Snapshot extraction is repeatable-read/read-only and fixed to synthetic identities. The verifier container is networkless/read-only and credentialless. Separately, the optional field-preparation fixture receives DB/JWT credentials and shares the API network namespace; it is not the verifier container.
- No caller was found for `advisory_verify_worker.py` in the reviewed workflow/harness paths. Its active/dead-code status remains unresolved pending exhaustive repository reference tracing.
- Traced CI MQTT journey: `lab_demo.py --mqtt` -> `mqtt_acceptance.py` -> local temporary Mosquitto broker + forked bridge + `mqtt_runtime` helpers. The harness requires disposable test Postgres and root in its fixture container; seeds synthetic records, writes a temporary SQLite queue, uses loopback HTTP and ephemeral TLS/password/ACL files, and cleans up child/broker processes.
- `mqtt_runtime.py` CLI can read config/env credentials and perform broker network I/O/continuous bridge or queue drain when explicitly invoked; no default deployment service launches it. `edge_outbox.py` CLI creates a persistent local SQLite queue and can drain it to the lab HTTP API; no reviewed workflow/default service invokes the CLI.
- `lab-runtime.yml` runs on every PR and manual dispatch; `ci.yml` runs on main pushes and PRs. These workflow definitions are source evidence only; no workflow or test was dispatched/executed during this increment.
- Added architecture section 21 with caller chain, subprocess boundaries, credential distinctions, simulation limits and remaining repository-wide static call graph tasks.
- No CLI, Docker command, broker, subprocess, API request, DB query, fixture seed, migration, test or workflow was executed.

Status: ENGINEERING_OPEN — CALLER TRACE PARTIAL — ADVISORY WORKER UNRESOLVED — FULL MODULE REFERENCE GRAPH OPEN — TESTS_DEFERRED — PRODUCTION_HOLD

### Backend module-to-runtime execution surface — 21 December 2026

- Reconfirmed 201 Python files directly under backend/app/ at the current branch tree. This does not include nested packages or scripts outside that directory.
- Added backend/tools/source_execution_map.py: read-only AST parser for imports, route decorators, __main__ guards, literal environment lookups and selected database/subprocess/network/filesystem/object-storage/scheduling signals. It never imports or executes application modules. It was not run; output is triage, not a complete call graph or security proof.
- Source-reviewed high-risk application/identity modules (main.py, auth.py, runtime_config.py, db.py, forest context/RBAC), commercial router/write modules (evidence, network, journey, work, transaction), forest raw-SQL route modules (wildfire observation/review, device provisioning, gateway diagnostics, measurement), edge/sensor adapters and CLIs, and the spatial PostGIS fixture probe.
- Confirmed commercial route writes remain application-scoped ORM flows; evidence object API performs S3 put_object before metadata commit; forest routes use migration-owned raw SQL and synthetic/test action gates; Modbus/register/FSi adapters are parsers without direct serial/network hardware I/O; MQTT/outbox CLIs can perform network or local queue side effects when invoked; spatial probe connects to DB, inserts/deletes synthetic fixture rows and calls loopback HTTP when explicitly run.
- Pure helpers such as state transition, regulatory rule evaluation, provenance-chain shape checks and intent parsing are not authoritative legal, provenance or statutory decisions.
- Added architecture section 22 with module groups, route reachability caveats, side-effect boundaries and remaining full-audit work.
- No tests/workflows/startup/probe/CLI/Docker/DB/object-store/MQTT operation or field activity was executed. No runtime changes or schema migrations were made.

Status: ENGINEERING_OPEN — HIGH-RISK SOURCE REVIEW PARTIAL — AST INVENTORY UTILITY ADDED, NOT EXECUTED — FULL 201-MODULE AND NESTED-PACKAGE AUDIT OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


### Advisory, engineering-planning and institutional fixture source review — 21 December 2026

- Extended the source review to advisory ledger/task lifecycle and verifier, ASU inventory, site-design API and snapshot export, hierarchy/site BOM, OEM qualification/interoperability, asset commissioning/lifecycle declarations, institutional source fixtures, ecological research fixtures, preparedness planning, and specialist triage.
- Corrected the prior advisory worker status: `advisory_verify_worker.py` is directly launched by `advisory_ledger.py` as a bounded isolated Python child with empty environment; it is not an orphan. The advisory ledger/task functions themselves have no public route identified in the inspected files; complete caller/entrypoint reachability remains open.
- Advisory task transitions are transaction-bound, actor/run scoped, append-only simulation events with bounded attempts and hashed leases; completion requires a verified advisory receipt. No scheduler, autonomous runner, automatic retry loop or external operational action was found in these modules.
- Site design/preparedness/ecology previews are simulation-gated, scoped and non-persistent; preparedness concurrency is process-local. Site/BOM outputs are planning calculations, not surveyed engineering, field coverage, procurement or deployment authority.
- OEM qualification, commissioning and lifecycle objects bind declarations/evidence references to candidate quantities and immutable digests, but do not fetch/verify document bytes, vendor certification, physical identity, installation, calibration, warranty or independent acceptance. Status remains HOLD_UNVERIFIED; procurement and physical activation remain zero/false.
- OEM interoperability profiles are a closed offline fixture registry. Institutional source catalog and publisher namespaces are fictional fixture references; no official endpoint, live authentication, DB persistence, durable custody, authority or writeback is implemented. Ecological fixtures remain research-only with no approved method/credit eligibility.
- Preparedness planning is deterministic bounded scenario optimization over declared synthetic resources; it does not dispatch or predict fire. Optional specialist model assistance sends only review-code vocabulary to a fixed loopback Ollama endpoint; it is not a managed/production AI service.
- Added architecture section 23 with source boundaries and remaining call graph tasks. No tests, workflows, startup, CLI, subprocess, local model endpoint, DB/migration, object storage, MQTT, filesystem mutation or field activity was executed.
- Documentation commit: `45b2c53ff0cb504e3f419e0a9175c4c222a0b256`.

Status: ENGINEERING_OPEN — SOURCE REVIEW EXPANDED — ADVISORY WORKER DIRECT CALLER IDENTIFIED — FULL ROUTE/CALLER/ENVIRONMENT/FRONTEND GRAPH OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


### Frontend/API/build boundary source review — 21 December 2026

- Inspected the forest workspace API helper and action flows, equipment/planning/ecology/preparedness/commissioning/lifecycle/readiness components, encrypted draft backup, service worker, package scripts, build-profile enforcement, CI workflow and selected API/frontend Dockerfiles.
- The browser API helper allows HTTPS or loopback HTTP only, rejects URL credentials/query/fragment/non-root paths, sends bearer auth with no-store, redirect-error and credentials-omit behavior. The token is held in React session state and the entry field is cleared after context connection; no persistent browser storage use was found in the inspected path.
- Manual observation drafts are synthetic/session-only. Explicit backup uses PBKDF2-SHA256 (600,000 iterations) and AES-256-GCM, binds to browser/API origins and server scope digest, rechecks scope around restore, and never auto-submits restored drafts. Service worker caches only neutral root/manifest and excludes authenticated/API responses.
- Readiness UI joins separately authorized snapshots by canonical set ID, reports partial scope and treats missing rows as unknown. Frontend response checks are defense-in-depth only; backend remains the authority.
- Managed frontend builds fail closed pending independent domain/identity qualification; the inspected frontend candidate Dockerfile builds with explicit lab profile/loopback API. Root API Dockerfile defaults to immutable Wolfi/evidence-locked OS package runtime, non-root UID 10001; source alone does not prove deployment.
- CI workflow definitions include tests and lab build, but none were run in this increment. No browser, service worker, npm, Docker, API or deployment activity occurred.
- Added architecture section 24 with frontend/API/build boundaries and remaining frontend/environment mapping work. Documentation commit: `c6069555d3b36f79dd8ada9fedd3ad665e432acd`.

Status: ENGINEERING_OPEN — BACKEND SOURCE AUDIT PARTIAL — FRONTEND CORE SOURCE REVIEWED — COMPLETE ROUTE/CALLER/ENVIRONMENT MAP OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


### Economy and administration frontend review — 21 December 2026

- Inspected economy workspace, stakeholder administration, reviewer-grant component, forest identity administration, spatial, gateway, specialist and OEM qualification UI components.
- Economy evidence download is bounded and SHA-256 checked against packet manifests; handover acknowledgement is recipient/packet/evidence bound and client mutation controls require a scoped, expiring server capability. Backend authorization remains mandatory; UI checks are not security boundaries.
- Stakeholder and reviewer-grant administration pages are explicitly lab/read-only qualification surfaces, with production authorization false and separate request/approval/execution/receipt steps. Forest identity admin uses fixed synthetic IDs and a fixture endpoint explicitly not mounted in the normal application; it cannot execute identity changes.
- Spatial UI is local-grid schematic only. Gateway/equipment/specialist/OEM forms explicitly retain synthetic, unverified, non-operational boundaries.
- Added architecture section 25 with UI/API evidence boundaries and route-matrix follow-up. No browser, npm, API, local model, DB, migration, workflow or deployment activity was executed.
- Documentation commit: `0e2ffc414f07399aad5c5e98e48a0832bded399b`.

Status: ENGINEERING_OPEN — BACKEND SOURCE AUDIT PARTIAL — FRONTEND CORE + ECONOMY/ADMIN SAMPLES REVIEWED — FULL FRONTEND/BACKEND ROUTE MATRIX OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


### Frontend-to-backend route/authority crosswalk — 21 December 2026

- Re-read current branch `main.py`, runtime configuration, authentication, forest context and observation routers, commercial AI/network/journey/work/transaction/evidence-object routers, and the forest/economy workspace and administration pages.
- Confirmed registration gates: economy routers require `economy_enabled`; forest context/observation require `forest_enabled`; additional wildfire lifecycle, dossier, ASU, device, gateway, measurement, equipment and spatial routers require forest-enabled development/test plus simulation. Production startup remains rejected by `require_release_authority`.
- Recorded initial frontend-to-backend path ownership and authority crosswalk in architecture section 26. Commercial routes use permission dependencies and scoped application checks; journey and scope are transactional; task/evidence/review and handover/acceptance routes enforce parent/packet/recipient checks in source.
- Confirmed the forest identity administration page calls fixed synthetic `/fixture/forest/administration/*` paths and is not mounted in normal application. Economy identity administration says the production administration service is not enabled; reviewer-grant UI is gated by the credential-lab frontend flag and lab-only contracts.
- Confirmed frontend helpers use bearer authorization with no-store, redirect-error and credentials-omit. Client-side capability gates are not server authority.
- The matrix remains partial: all individual forest component endpoints, identity qualification routes and every simulation router declaration still need a complete crosswalk. No runtime route enumeration or environment inspection occurred.
- No tests, workflows, app startup, browser/API calls, database operations, migrations, Docker builds or deployment were executed.
- Architecture section 26 committed as `78165de37f07c304872b61124ba8331a74f88ec1`.

Status: ENGINEERING_OPEN — INITIAL FRONTEND/BACKEND ROUTE CROSSWALK RECORDED — FOREST/IDENTITY ROUTE ENUMERATION OPEN — BACKEND MODULE AUDIT PARTIAL — TESTS_DEFERRED — PRODUCTION_HOLD


### Forest component endpoint and identity qualification crosswalk — 21 December 2026

- Inspected forest workspace endpoint call sites in `frontend/app/forest/page.tsx` and corresponding route factories for lifecycle, device health, equipment, spatial, gateway, dossier, review, planning, preparedness, ecology, specialist assessment, ASU, device/gateway test provisioning and measurement.
- Mapped concrete API families to backend route factories and source-visible gates. Most advanced forest lifecycle, device, gateway, spatial, dossier, planning and specialist endpoints are registered only in forest-enabled development/test with simulation true; they require forest principal and action-specific role checks.
- Forest context and wildfire observation routes have the broader forest-domain registration gate; their own principal/context and simulation semantics remain relevant.
- Inspected identity administration and reviewer-grant endpoints. The reviewer-grant HTTP router is instantiated in a dedicated qualification harness and is not mounted by normal `main.py`; forest identity fixture installer is likewise separate. Economy identity read profile is conditionally installed only when epoch read key is configured, and the full production administration lifecycle is not established.
- Added architecture section 27 with endpoint ownership, route/role gates and explicit qualification-vs-normal-app mount distinctions. Commit: `816136b7cfaae63f28050472f960c16e41072e47`.
- This is not a handler-by-handler SQL/transaction authorization audit. No tests, app startup, browser/API calls, DB operations, migrations, workflows or deployment were performed.

Status: FOREST UI ENDPOINT CROSSWALK — SOURCE MAPPED; IDENTITY/REVIEWER LAB MOUNT BOUNDARIES — SOURCE MAPPED; HANDLER-LEVEL AUTHORIZATION/SQL AUDIT — OPEN; BACKEND MODULE AUDIT PARTIAL — TESTS_DEFERRED — PRODUCTION_HOLD.


## Handler-level forest authorization audit — 21 December 2026

- Source-reviewed `forest_context.py`, `wildfire_observation.py`, `wildfire_review.py`, `wildfire_lifecycle.py`, shared forest auth/RBAC, synthetic incident/response/closure/recovery helpers, and related migration definitions.
- Confirmed active org/unit/user/role/action-grant predicates, transaction-scoped locks for write authority, observation replay protection and digest checks, independent review, actor separation through synthetic lifecycle stages, and immutable synthetic records.
- Identified a production blocker: managed identity/epoch/proof is resolved in a separate pre-request session; handlers recheck active user/role/grants but do not revalidate identity epoch/proof in the same write transaction. Revocation ordering and transaction-bound identity authorization remain open.
- Identified schema integrity gap: grant tables do not uniformly use composite FKs proving grant user belongs to the stated organization. The reviewed handlers join users on both ID and organization, but application predicates do not establish universal DB tenant isolation.
- No RLS/schema changes made. Continue the exhaustive writer/handler audit before selecting a DB tenant boundary.
- Architecture detail recorded in `docs/TENANT_ISOLATION_ARCHITECTURE_2026-12-21.md`, section “Handler-level forest authorization and SQL audit”.
- No tests, workflows, app startup, API/browser calls, database operations, migration replay, scanner, Docker build, runtime validation or deployment performed.

Status: ENGINEERING_OPEN — CORE FOREST HANDLER SOURCE AUDIT RECORDED — TRANSACTION-BOUND IDENTITY EPOCH VALIDATION OPEN — GRANT COMPOSITE INTEGRITY OPEN — REMAINING HANDLER AUDIT OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Device, gateway and measurement handler audit — 21 December 2026

- Source-reviewed `device_provisioning.py`, `gateway_diagnostics.py`, `measurement_monitor.py`, ASU scope, forest RBAC, signed intake and migrations `0004`, `0008`–`0011`, `0015`, `0016`.
- Confirmed simulation/action gates, active organization/unit/user/set/context grant predicates, transactional authority locks, independent approval, digest binding, Ed25519 diagnostic verification and idempotent key/run/sequence receipts.
- Device provisioning migration does not provide the same immutable transition triggers as gateway migration. Application state-machine checks do not prove DB-enforced provisioning history.
- Measurement reads can retain historical receipts after key revocation; response marks credential inactive. Explicit historical-read/retention policy is required. The handler uses ASU-set/context grants and measurement RBAC, not the separate gateway read-grant table.
- Actor columns in device/gateway records are not uniformly composite-bound to organization/user at schema level. Application joins/grants do not establish universal DB tenant isolation.
- Architecture findings recorded in section “Handler-level device, gateway and measurement authorization audit”.
- No schema/RLS/trigger changes, tests, workflows, app startup, API/browser calls, database operations, migrations, scanners, Docker builds, runtime validation or deployments performed.

Status: ENGINEERING_OPEN — DEVICE/GATEWAY/MEASUREMENT HANDLER SOURCE AUDIT RECORDED — PROVISIONING DB TRANSITION GUARD OPEN — HISTORICAL READ POLICY OPEN — READ-GRANT RECONCILIATION OPEN — IDENTITY EPOCH TRANSACTION BINDING OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Spatial, dossier, site-design and equipment audit — 21 December 2026

- Source-reviewed spatial workspace/assessment, dossier intake/review, site-design/preparedness/ecology previews, equipment workspace, FSI fixture storage, advisory task history and migrations `0006`–`0008`, `0012`, `0014`, `0017`, `0018`.
- Confirmed scoped simulation-only spatial and dossier grants, digest-bound dossier idempotency, independent reviewer separation, FSI fixture content hashing/append-only guards, bounded signed-evidence assembly, actor-scoped immutable advisory task/run history, and non-persistent planning/research previews.
- Open schema gaps: synthetic spatial point containment is checked by handlers but not enforced against envelope by DB constraints; spatial envelope/point rows lack immutability guards; dossier payload and review history lack DB append-only triggers.
- Corrected `backend/app/equipment_workspace.py`: `can_measure` now requires approved + active + non-revoked device key, rather than approval alone. This is a UI projection correction; endpoint mutations continue to reauthorize and historical evidence semantics remain separate.
- Architecture findings recorded in “Spatial, dossier, site-design and equipment handler audit”.
- No tests, workflows, startup, browser/API calls, database operations, migration replay, scanner, Docker build, runtime validation, field activity or deployment performed.

Status: ENGINEERING_OPEN — SPATIAL/DOSSIER/PLANNING/EQUIPMENT SOURCE AUDIT RECORDED — EQUIPMENT CAPABILITY PROJECTION CORRECTED, NOT TESTED — SPATIAL DB INTEGRITY/IMMUTABILITY OPEN — DOSSIER APPEND-ONLY HISTORY OPEN — IDENTITY/TENANT BOUNDARY OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Repository-wide surface reconciliation — increment 1 — 21 December 2026

- Recursive Git tree source inventory: 512 blobs, no truncation; 353 backend paths including 33 active Alembic revisions; approximately 200 top-level backend app Python modules; 57 frontend paths; four GitHub workflows.
- Identified separate root legacy Alembic tree and active packaged `backend/alembic/`; runtime/package/Docker paths point to backend tree. Do not remove root tree until all external/tool references are reconciled.
- Reviewed app bootstrap/domain router gates, runtime config, readiness, packaging, root API Dockerfile, lab Compose, workflow command surfaces, frontend API helpers and build profile.
- Confirmed duplicate import-time/lifespan `init_db()` calls remain in `main.py`; department read/dossier projection modules are not registered by the normal router list and are simulation/login gated.
- Sampled remaining backend side-effect families: S3 evidence upload before DB commit; local SQLite edge outbox and optional HTTP drain; CLI MQTT TLS broker/publish/bridge; synthetic lab seeding; local Mosquitto acceptance fixture; protocol/OEM/asset helpers. No such operations were executed.
- Frontend forest/economy fetch helpers use bearer tokens, no-store, redirect:error and credentials:omit. Build-time public API/credential-lab flags are not authorization. Session storage and service-worker cache behavior remain to inspect.
- Source-declared runtime/lab/storage/MQTT/frontend environment names recorded in architecture. This is not a live environment or secret-manager inventory.
- Deployment source inventory found API-only root Compose and explicit local simulation Compose; no Kubernetes/Helm/Terraform/Render/Vercel/systemd manifest in the repository tree. External deployment config not ruled out.
- Workflow source reviewed at command-surface level only. No workflow, test, scanner, build, startup, DB operation, migration, broker, edge CLI, object-store operation, browser/API call, deployment or field activity performed.
- Full module-by-module writer map and session/service-worker/infra-script reconciliation remain open.

Architecture record: “Repository-wide surface reconciliation — increment 1”.

Status: ENGINEERING_OPEN — STRUCTURAL INVENTORY RECORDED, NOT FULL SOURCE AUDIT — FULL WRITER/SESSION/ENV/INFRA RECONCILIATION OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Backend writer, caller and authority reconciliation — increment 2 — 21 December 2026

- Source-reviewed identity lifecycle/fixture modules, managed identity token/resolution, evidence persistence/advisory helpers, asset lifecycle/commissioning, OEM interoperability/qualification, sensor/register/Modbus/FSI adapters, edge outbox, MQTT runtime and virtual-edge CLI.
- Confirmed normal app bootstrap does not mount forest identity fixture admin, commercial identity write-lab or cross-org reviewer-grant HTTP lab. Commercial/forest identity code spans deterministic lifecycle policy, isolated SQLite/PostgreSQL fixture harnesses, stored routines and candidate consent metadata. None is production identity administration.
- Managed token verification resolves current account before request and explicitly does not replace transaction-bound authorization. Identity epoch/proof transaction binding remains open.
- Evidence upload is a cross-system S3 + SQL write without atomic transaction or demonstrated idempotency. Evidence in-memory helper and advisory evaluator do not persist evidence.
- Asset/OEM commissioning/lifecycle are unverified declarations; offline OEM, FSI and register decoders use synthetic fixtures. No physical asset installation, calibration, independent acceptance or statutory approval is verified.
- Edge outbox persists locally in SQLite and can drain over localhost; MQTT/virtual-edge modules have CLI network side effects but are not mounted/default-managed services. Temporary Mosquitto/lab seeding tools are destructive-capable fixtures.
- Added a source-level writer-to-owner matrix and remaining reconciliation list to architecture record.
- No code/schema change. No tests/workflows, DB/migrations, app startup, API/browser, object-store/MQTT/process fixture, scanner/build, deployment or field action performed.

Status: ENGINEERING_OPEN — TARGETED BACKEND WRITER/AUTHORITY MATRIX RECORDED — FULL MODULE IMPORT/CALLER AND SQL/MIGRATION OWNERSHIP AUDIT OPEN — EVIDENCE OBJECT CROSS-STORE ATOMICITY OPEN — IDENTITY TRANSACTION BINDING OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Frontend session, authentication, service-worker and action reconciliation — increment 3 — 21 December 2026

- Reviewed all 18 frontend app TSX files, root layout/home, manifest/service-worker source, Next config/build profile and encrypted draft backup helper.
- No localStorage/sessionStorage/IndexedDB/cookie usage or service-worker registration found in checked-in app TSX. Bearer credentials remain in React memory; fetches use no-store, redirect:error, credentials:omit and constrained HTTPS/loopback API origins.
- Service-worker source exists but is not registered by the app. Its code caches only public root/manifest and excludes Authorization/API/workspace data.
- Forest manual drafts remain in memory, with explicit PBKDF2-SHA256/AES-256-GCM encrypted export/import. Restore requires fresh server scope checks and never auto-submits. Main forest session has no client-side expiry timer; backend token checks remain authoritative.
- Economy identity/session tokens remain in memory; epoch read-only profiles have expiry timers, ordinary commercial sessions do not. UI action requests use abort controllers and explicit recovery rather than automatic retries.
- Forest and economy identity/reviewer administration screens use isolated fixture endpoints/labs that are not mounted in main.py. Build flags only reveal qualification UI; they do not install routes or grant backend authority.
- Managed frontend build remains intentionally blocked by lab-only build authorization. Backend domain gating remains authoritative.
- Added frontend-to-backend route/authority matrix, session/cache findings and freeze checklist to architecture record.
- No code/config/schema change; no tests/builds/workflows, DB/migrations, app startup, browser/API, storage, MQTT, Docker, deployment or field activity performed.

Status: ENGINEERING_OPEN — FRONTEND SESSION/STORAGE SOURCE AUDIT RECORDED — SERVICE WORKER NOT REGISTERED IN APP — IDENTITY ADMIN UI FIXTURE-ONLY — FOREST CLIENT EXPIRY UX GAP — MANAGED FRONTEND BUILD HOLD — ACTION/ROUTE MATRIX PARTIAL — TESTS_DEFERRED — PRODUCTION_HOLD


## Resume checkpoint — 22 December 2026 — frontend route and writer reconciliation

- Repository `vishaltradewinds/Aranya`; existing branch `cto/spatial-postgis-qualification`; PR #3 open/draft/unmerged; production HOLD.
- Latest starting head before this documentation increment: `d294d35163621796b575a5b10a0df35597026c0b`.
- Completed source-only mapping of forest parent workspace calls and child-panel callbacks. Equipment, gateway, spatial, specialist, planning, preparedness, ecology, qualification, commissioning, lifecycle-editor and readiness are callback-driven or local projection/editor components; the parent `frontend/app/forest/page.tsx` owns route calls.
- Recorded exact forest GET/POST endpoint/action contracts for context, device health, equipment/gateway/spatial workspaces, observations/review, lifecycle actions, dossiers/review/export, site design/preparedness/ecology, specialist assessment/history, device provisioning, gateway registration/approval/revocation and measurement history.
- Confirmed advanced forest routes are mounted only with forest domain enabled + development/test environment + simulation true. Forest context/observation routes have broader forest-domain registration, with their own simulation and authorization semantics. Economy routers require economy domain enabled.
- UI capability flags (`can_register`, `can_measure`, `can_approve`, `can_revoke`) are presentation hints; backend routes reauthorize bearer principal, scope and action grants.
- Identified backend-only routes with no current child-panel affordance: gateway diagnostic ingestion and satellite fixture import. ASU-set list route is not directly called by the current workspace.
- Identified list completeness gap: several forest queues/workspaces report `has_more` or truncation without a continuation UI; measurement history has explicit cursor pagination. This must not be represented as a complete inventory.
- Reconciled reviewed raw-SQL writer families with migrations 0001–0033: device provisioning 0010 lacks DB transition/immutability guards for provisioning records and device active state; spatial 0012 lacks DB envelope containment and immutability; dossier 0006–0007 lacks append-only payload/review guards; gateway 0016 read grants are not consumed by the reviewed measurement route; commercial composite ownership gaps remain; evidence object storage remains cross-system non-atomic; edge outbox remains local SQLite.
- Added full findings and an engineering-freeze list to `docs/TENANT_ISOLATION_ARCHITECTURE_2026-12-21.md`, section “Frontend child-panel action-to-route and backend writer/migration reconciliation — increment 4”.
- No source code, schema, migration, route, workflow, configuration or runtime behavior changed. No tests/builds/workflows, migration replay, DB probe, app startup, browser/API call, object storage, MQTT, process fixture, scanner, Docker build, deployment, procurement or field activity performed.
- Important: this is a route-owned writer reconciliation, not yet exhaustive across all scripts/workflows/probes/external operators and not a live DB privileges/RLS snapshot.

### Next engineering actions
1. Complete path-by-path inventory of every remaining backend module, script, workflow and probe that writes SQL, files, object storage, network or subprocess state; classify production route, fixture, CLI, CI-only, legacy or orphan.
2. Reconcile every such writer with migration constraints/triggers and exact DB role/GRANT/REVOKE/RLS assumptions; specifically close device, spatial and dossier DB-guard gaps and gateway read-grant ambiguity in design before coding.
3. Finish workflow permissions, artifact custody/retention, environment/secret ownership and root legacy Alembic reference audit.
4. Produce engineering-freeze checklist with all unresolved blockers and a separate validation plan. Do not run tests or validation before engineering freeze and explicit authorization.

Hard controls remain unchanged: continue only on this existing branch/PR; do not merge/deploy or mutate production/staging; do not run tests, workflows, builds, migrations/replays, DB probes, app startup, browser/API checks, Docker builds, runtime probes, procurement or field actions before engineering freeze and explicit authorization. Preserve intended/source-implemented/synthetic-only/verified-live/official/field evidence labels.


## Frontend command dashboard implementation — 22 Dec 2026

- Updated `frontend/app/forest/page.tsx` and `frontend/app/forest/workspace.module.css` to present the existing Forest Department workspace as an authenticated Forest Operations Centre command dashboard.
- Added a clear qualification-environment header, section navigation, authorized-unit context bar, command overview metrics, production HOLD / physical readiness / statutory-authority indicators, and workspace shortcut links.
- Dashboard metrics are derived only from already-authorized, in-memory snapshots: visible sensor credentials, equipment sets, spatial records and gateway sets. Missing snapshots display an em dash with an unavailable/not-granted explanation; no zero-count inference or fabricated live telemetry is introduced.
- Added section anchors for readiness, wildfire, equipment, spatial, gateway and dossiers. Existing backend calls, bearer-token handling, route contracts, RBAC checks and mutation handlers were not changed.
- Preserved explicit synthetic/qualification labeling and the distinction between registry/receipt evidence and physical inventory, health, field readiness or statutory authority.
- Source-only implementation. No tests, typecheck, lint, build, workflow, browser, API, database, migration, runtime, Docker, deployment or field operation was run. Visual rendering and responsive behavior remain unverified pending the post-engineering validation phase.
- Production remains HOLD; PR #3 remains draft/open/unmerged.


## Stakeholder directory expansion — 22 Dec 2026

- Updated `frontend/app/forest/page.tsx` and `frontend/app/forest/workspace.module.css` to add a persistent stakeholder directory on the Forest Operations Centre page, visible whether or not a user is connected to a qualification workspace.
- Added 18 stakeholder groups, each with participants, responsibilities, ARANYA platform touchpoints and an explicit authority/evidence boundary. Groups cover department leadership and territorial administration, frontline staff, wildfire control, protected-area management, GIS/remote sensing, ICT/equipment, statutory authorities, district/disaster partners, communities, research, civil society, vendors, independent verifiers, finance/procurement/funders, citizens and central/cross-government institutions.
- Clearly labels the directory as a proposed operating-model map; it is not a verified government organogram, named-person directory, statutory delegation, signed partnership or live integration. Access, jurisdiction, roles and agreements require authoritative verification.
- No backend route, API, identity, RBAC, database or runtime behavior changed. No tests, typecheck, lint, build, workflow, browser/API checks, migrations, DB probes, app startup, Docker, deployment or field activity were performed. Visual acceptance remains pending.
- PR #3 remains open/draft/unmerged; production remains HOLD.

Status: ENGINEERING_OPEN — STAKEHOLDER DIRECTORY SOURCE-IMPLEMENTED — VISUAL_ACCEPTANCE_PENDING — TESTS_DEFERRED — PRODUCTION_HOLD


## Stakeholder-to-RBAC and data-access matrix — 22 Dec 2026

- Added an 18-group stakeholder authorization matrix to the Forest Operations Centre page. Each group now has target jurisdiction/data scope, proposed RBAC profile, identity proof, approval separation, information sensitivity and audit evidence.
- Added cross-cutting rules for authoritative jurisdiction, documented delegation, verified human/workload identity, transaction-time authorization, incompatible actor separation, field-level information classification, tamper-evident audit and default-deny/revocation.
- Permission labels are proposed design vocabulary, not proof of deployed roles or live grants. Reconcile with actual route dependencies, database roles/RLS and migration constraints before provisioning.
- Preserved blockers: transaction-bound identity epoch/revocation, trusted DB tenant context, DB role/GRANT/RLS coverage, direct-writer/migration reconciliation, dossier/review immutability and fixture credential isolation.
- Updated frontend, CSS, architecture and checkpoint only. No identities, grants, external integrations, DB permissions or production configuration changed. No tests, build, browser, API, DB probe, migration, runtime, Docker, workflow or deployment was run.
- PR #3 remains open/draft/unmerged; production remains HOLD; visual acceptance pending.

Status: ENGINEERING_OPEN — STAKEHOLDER_RBAC_MATRIX_SOURCE_IMPLEMENTED — ACCESS_CONTROL_GAPS_OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Frontend–backend alignment inventory — 22 Dec 2026

- User directive: align the complete frontend to the backend.
- Created `docs/FRONTEND_BACKEND_ALIGNMENT_2026-12-22.md` (commit `4576c744a10cd2f371a2ccf9364bce2b0825bbcd`) as the baseline route/capability/contract alignment register.
- Inspected the complete current frontend app route/component inventory and the normal backend application registration plus the route modules serving the forest and economy screens.
- Confirmed runtime registration boundaries: economy routers only when economy-enabled; forest context/observation only when forest-enabled; advanced forest routes only in development/test with simulation; commercial epoch read-profile is a dependency override and not an identity admin router.
- Confirmed administration integration gaps: forest identity UI targets `/fixture/forest/administration`, whose backend is explicitly an unmounted isolated fixture app; economy identity request and credential challenge/exchange calls are not registered in normal `main.py`; reviewer-grant UI targets an isolated lab router not mounted by normal `main.py`. The public `NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB` flag is presentation-only and cannot grant or mount backend capability.
- Mapped forest UI to context, observations/review, synthetic lifecycle, dossier/review, site design/preparedness/ecology, ASU/device/gateway/measurement, spatial and specialist routes. Mapped economy UI to AI, journeys, work, evidence objects and handovers. Classified backend network, lots/audit/legacy evidence and settlement surfaces without complete matching UI as backend-only pending product/domain governance.
- Recorded 12 prioritized alignment gaps, including route registration truth, API contract drift, backend-authored capability discovery, RBAC presentation-vs-enforcement, evidence durability semantics and incomplete economy domain coverage.
- This is source inventory and architecture work only. No application source code was changed by this register; no tests, build, browser automation, workflow, migration, database probe, runtime/API probe, Docker build, identity/grant/config mutation or deployment was run.
- Branch/PR verified after commit: head `4576c744a10cd2f371a2ccf9364bce2b0825bbcd`; PR #3 open/draft/unmerged, base `cto/forest-conservation-reconciliation`. Production remains HOLD.

### Next authorized engineering action

Implement the alignment foundation without exposing lab/fixture routes: define a backend-authored runtime capability/route contract, add a typed frontend API client and shared contracts, then correct the three unmounted administration surfaces and credential challenge/exchange to render unavailable unless an explicit isolated-lab capability is returned. Continue route-by-route contract reconciliation for all remaining Forest and Economy features. Do not run tests/build/browser/runtime/DB validation until engineering freeze and explicit authorization.

Status: FRONTEND_BACKEND_ALIGNMENT_INVENTORY_SOURCE_RECORDED — IMPLEMENTATION_PENDING — TESTS_DEFERRED — PRODUCTION_HOLD


## Frontend–backend alignment implementation phase 1 — 22 Dec 2026

User said "do it" to the next alignment engineering action. Implemented the capability-discovery and safe-routing foundation on the existing branch:

- Added `backend/app/platform_capabilities.py` and `GET /api/v1/platform/capabilities` in `backend/app/main.py`. Contract `ARANYA-CAPABILITIES/1` derives feature availability from actual registered FastAPI route paths and runtime domain/simulation conditions. It is informational metadata only; it does not authorize users or change router registration.
- Added `frontend/lib/aranya-api.ts`: shared origin validation, fetch transport, error normalization, capability schema validation and named route builders.
- Added `frontend/components/backend-capability-gate.tsx` and Forest/Economy layouts. Forest and Economy routes fail closed if their backend route groups are unavailable. Separate Forest identity and Economy identity administration layouts block fixture/lab-only surfaces before their page components mount.
- Credential challenge/exchange panel now also requires an explicit backend capability; the public `NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB` flag cannot enable it by itself.
- Forest Operations Centre now reads the backend capability document before refresh and skips advanced workspace requests when the development/test simulation route group is not registered. Field observation reads remain separately handled.
- Migrated primary Forest/Economy API transport and administration/reviewer-grant helper transport to the shared API client. Added named common route builders for Forest and Economy.
- Updated `docs/FRONTEND_BACKEND_ALIGNMENT_2026-12-22.md` with implementation state and remaining phase-2 work.

Key source commits in this phase (all on `cto/spatial-postgis-qualification`):
- Capability contract: `d5514a7f5ae2df45ef01a5423ea173fccc1c603f`
- Backend route: `f8c023cc4aaaf7c897f5a4fb172ec3e98a98c26c`
- Shared API client: `a15e20daf6a88a63fcd9c251f9635480cda2cdc0`
- Capability gates/layouts: `fbc76daf890df608c0afe8d911bed9bdd7b34987`, `48bd87467805f3c25359ebfb0c2450322be8f2e3`, `df6e5f5c6a8c13cc3e688f56c3977fde61f84dd1`, `2af40c5b840485c5f51af1ed28e03f20adfe5e95`, `63bd9c7cd93dea1c6c9576d3f7c7029a8bf61c28`
- Shared transport migration and route builders: `42ce88c6cb6f596c2c610ea7a97c8d87ccc19566`, `311d56da19cea59026ac4ff89eb8f917a13e0142`, `798ce00ee7f7b7feda6e04a89633837fecfb96df`, `12c81ec66b04c6fa0085de9e03776e99b572e803`, `f7bb109df630a8782b113a3f8d3a5f472266064b`, `f394f8b965876c249c5fca7e0d58c754edf36ad3`, `2af71803dfd9233e8159d05918bed9c234420083`, `25793736cda5343666bf250a1eaa22c587be56da`, `7e2c97214d2bfd6a593f953c1ba0776b038a9bf9`, `c72256a75df063166f65ff51ef3451633755ccf7`, `ffd69f57d1ca50431edc6417072be5966a413e0e`, `06eb942bb2b828d2709593236fbf2b07943e9cf1`, `45dc8775cbfe88446b6af3a2fe4271af9a1dbd9a`
- Alignment register: `096c5252c6a23b4c07a3b7719af3ea21463d1d1d`

Remaining phase 2: complete request/response contracts against backend Pydantic models; finish route builders and eliminate remaining literals; per-panel capability states and all action contract alignment; error/pagination/idempotency/digest/upload durability/revocation/recovery semantics; keep unmounted identity/reviewer administration blocked until separate governed backend services exist. Backend network, lot/audit/legacy evidence and settlement APIs remain backend-only pending domain governance.

No tests, typecheck, lint, build, browser, workflow, API/runtime probe, database query, migration, Docker build, deployment, identity provisioning or production configuration change was run. This is source implementation only; capability route behavior, UI type correctness and visual behavior remain unverified. Production HOLD.

Branch head at checkpoint write will be refreshed and verified after commit; PR #3 must remain open/draft/unmerged.


## Frontend–backend alignment phase 2 — route builders and core wire contracts — 22 Dec 2026

User's directive remains: align the complete ARANYA frontend to the backend. Phase 2 extended the capability-gated foundation:

- Expanded `frontend/lib/aranya-api.ts` with named Forest/Economy route builders for all current primary screen operations, including observations/review, synthetic incident lifecycle, dossiers, site design/preparedness/ecology, ASU device/gateway lifecycle and measurements, spatial assessment/history, journeys, work tasks, evidence, independent review and handovers.
- Primary Forest and Economy pages now use named route builders rather than inline endpoint concatenation. Equipment and gateway panels now receive the authorized unit and use canonical route builders.
- Added `frontend/lib/aranya-contracts.ts` shared wire types for Economy journey/task/evidence/review/handover flows; Forest context/observation/review/dossier/lifecycle; site design/preparedness/ecology; and device/gateway provisioning actions.
- Replaced Economy local type declarations with shared contracts and added request-level `satisfies` checks for core writes.
- Replaced Forest context/dossier/observation/history/reviewed-candidate types with shared contracts; added typed observation, review, dossier, lifecycle and planning request payloads.
- Offline draft backup now shares the exact observation submission kind union with the API contract. Planning's SiteDesign request explicitly enumerates all fields, models backend strict equipment line schema, and validates integer counts and reuse bounds. Preparedness/ecology profile/fixture enums are narrowed to backend enums.
- Forest refresh now makes initial route decisions from the newly fetched capability document. Advanced Forest panels and field observation retry actions are hidden/disabled when their route groups are not registered.
- Added typed device/gateway registration and approval/revocation request contracts; their child panels use the canonical path builders.
- Updated `docs/FRONTEND_BACKEND_ALIGNMENT_2026-12-22.md` with phase 2 and remaining contract work.

Phase 2 notable commits include:
- Route builder families: `59bd5a616f98b0c5edc539cc4e8c4854417135cb`, `36b34edbf7e7eb65be7fc388a3aeacb556667559`, `d52057af577e519dcc434d6f1e1bf6333e5dd8a6`
- Economy request/response contract alignment: `623c9f5bd70e0a62972d1884ab0cf0124e98e846`, `013011bb5e1d3eb5c6c9026abd31845ff1e0cb95`, `f9ffefbf217d7874c0219fe2e7ddb2f2285a6fec`
- Forest request/response contract alignment: `f85c70f042fa523010e6e24a20cc94b48105af65`, `bba6c34ecd869a8b0beb882a08d2085ef3a1d290`, `c4db23423693921c52b9be23c0e0deec92977c2a`
- Site design/preparedness/ecology request alignment: `61f055352d5991bfdb65c1c4cdbd096a272082df`, `9f5d1c8511348d7b621e0a3f18b1bf40e20ad5a3`, `74a12c6a9bab5884699626f94617ee47fc41e5b2`, `45eaebea18c188a5857fba304ca1b8b5c696036d`
- Device/gateway contracts and panels: `c041cb702897bc47a54bb79ab3a15fc81903728e`, `de45972c508a8e7189966735d8e19cb7c3f42c2e`, `7be0d6cda479c749a8b51aa837a13b495f5d0105`
- Capability route-family hardening: `a7d4d0cdd462d3f8e5829fc66f9e76b17492205c`, `1d0efd51f04e1e3812f7cdf19f827aeb0ff8e1be`
- Phase 2 register update: `5b87c004728563ec8d66e2b7363d35ab0b6acf4a`

Remaining work: field-by-field response contract reconciliation for complex equipment, gateway, spatial, device-health, lifecycle, dossier-export and specialist responses; nested commissioning/qualification payloads; OpenAPI-driven drift prevention; explicit backend-only classification for networks, lots/audit/legacy evidence and settlements. Identity administration, credential challenge/exchange and reviewer-grant screens remain intentionally blocked pending separate governed backend services.

No typecheck, lint, tests, build, browser, workflow, API/runtime probe, DB query, migration, Docker build, deployment, identity provisioning or production config change was run. Route behavior, TypeScript assignability and visual behavior remain unverified. Production HOLD; PR #3 remains open/draft/unmerged.

Status: PHASE_2_ROUTE_AND_CORE_WIRE_CONTRACT_ALIGNMENT_SOURCE_IMPLEMENTED — COMPLEX_RESPONSE_CONTRACT_RECONCILIATION_OPEN — VALIDATION_DEFERRED — PRODUCTION_HOLD


## Frontend–backend alignment phase 3 — complex Forest read models and nested dossier declarations — 22 Dec 2026

- Added shared wire response types for device health/continuity, equipment workspace, gateway workspace and diagnostic receipts, signed measurement pages/frames, spatial workspace, synthetic lifecycle, specialist assessment/triage, advisory task history, dossier queues and verified engineering export.
- Updated Equipment/Gateway/Spatial/Readiness/Specialist and Forest Operations Centre components to use shared response contracts. Specialist assessment/history callbacks are now typed, and history validation checks the source backend's lease, algorithm and digest fields before displaying a summary.
- Added strict nested request contracts for OEM qualification, per-asset commissioning and candidate lifecycle planning, based on `oem_qualification.py`, `asset_commissioning.py` and `asset_lifecycle.py`. Qualification, commissioning and lifecycle editor components now use these shared contracts.
- Tightened the dossier draft wire contract so engineering, qualification, commissioning and lifecycle subdocuments are typed rather than arbitrary objects. Added shared verified engineering export envelope.
- Added dedicated dossier and wildfire review queue response contracts.
- Updated the alignment register with phase 3, remaining response contract gaps and validation boundary.

Still open: site-design calculation, preparedness/ecology preview, offline OEM catalog, full nested specialist scientific evidence, qualification/commissioning/lifecycle snapshot responses and diagnostic snapshot contracts; full backend-only API disposition; OpenAPI-driven drift prevention.

No tests, typecheck, lint, build, browser, workflow, API/runtime probe, DB query, migration, Docker build, deployment, identity provisioning or production config change was run. JSX/TypeScript correctness and runtime behavior remain unverified. Production HOLD.

Status: PHASE_3_COMPLEX_FOREST_CONTRACT_SOURCE_IMPLEMENTED — PREVIEW_AND_SNAPSHOT_CONTRACT_RECONCILIATION_OPEN — OPENAPI_DRIFT_GUARD_PENDING — VALIDATION_DEFERRED — PRODUCTION_HOLD


## Implementation phase 4 — preview, OEM catalogue and immutable snapshot contracts — 22 Dec 2026

- Added shared TypeScript response contracts reconciled against `backend/app/site_design_api.py`, `hierarchy_bom.py`, `oem_interoperability.py`, `preparedness_wildfire_planner.py`, `preparedness_combinatorial.py`, `ecological_research.py`, `oem_qualification.py`, `asset_commissioning.py`, `asset_lifecycle.py` and `dossier_diagnostics.py`.
- Site-design response now declares the complete equipment rows, nullable calculations, telemetry/video capacity fields, cost exclusions, and explicit planning-only/zero-authorization states. Peak link capacity and peak power are literal null because the backend does not calculate them.
- Offline OEM catalogue is now a closed shared contract with profile identity, interface/source revision, component-only marker, synthetic evidence basis and physical-acceptance false state.
- Preparedness response now models the solver's feasible/infeasible states, selected portfolio, costs, weighted coverage, conservation exclusions, scenario readiness assignments and per-scenario coverage. No dispatch, operational or procurement authority is represented.
- Ecology response now models soil-stock and flux review variants, method HOLD, source/content digests, interval coverage and explicit non-verification/credit/transfer boundaries.
- Replaced component-local response declarations in planning, preparedness and ecology with shared contracts; qualification editor consumes the shared offline OEM catalogue.
- Replaced opaque `Record<string, unknown>` snapshot fields in the engineering export contract with the qualification, diagnostics, lifecycle and commissioning snapshot contracts. Design snapshot result now uses the detailed site-design result shape.
- Backend-only surface classification from `main.py` registration and route ownership:
  - Network graph/API (`network_api.py`): backend-only; no complete stakeholder workflow/UI contract currently approved.
  - Lot and legacy audit/evidence routes in `main.py`: backend-only pending canonical domain ownership, evidence custody semantics and an end-to-end governed workflow; do not generate CRUD screens from route presence.
  - Transaction API (`transaction_api.py`): backend-only; settlement/transaction state machine and authority controls need a separate product contract before UI exposure.
  - AI gateway/API: backend service surface, not a user-authoritative decision workflow; no direct operational decision UI.
  - Journey/work/evidence-object/handover flows remain the deliberately supported Economy UI surface through their existing shared contracts and route builders.
  - Forest identity administration, commercial identity administration, credential exchange and reviewer grants remain unavailable in the normal runtime; isolated lab modules do not count as production router availability.
- Specialist evidence is now represented by shared nested contracts for the bounded evidence receipts, measurements, observation review state, deterministic inventory/quality/review workers, orchestration digests, scientific channel inventory and temporal cross-role review pairs. All model/scientific authority fields remain literal false/null and the method remains HOLD. The optional satellite-comparison extension remains opaque pending its own field-level source crosswalk.
- No OpenAPI-driven TypeScript generation/drift guard is installed yet. The shared contracts remain source-maintained and require a final mechanically checked source-to-schema pass before engineering freeze.

### Phase 4 source-only boundary

- GitHub source inspection and source/document commits only. No typecheck, lint, test, build, browser automation, workflow, API/runtime probe, database query, migration, Docker build, deployment, identity provisioning or production configuration change was run.
- The new response contracts and JSX/TypeScript changes remain unverified by the deferred validation phase.
- PR #3 remains open/draft/unmerged; production remains HOLD.

Status: PHASE_4_PREVIEW_AND_SNAPSHOT_RESPONSE_CONTRACTS_SOURCE_IMPLEMENTED — SPECIALIST_SCIENTIFIC_NESTED_CONTRACT_OPEN — BACKEND_ONLY_SURFACE_CLASSIFIED — OPENAPI_DRIFT_GUARD_PENDING — VALIDATION_DEFERRED — PRODUCTION_HOLD


## Implementation phase 5 — nested specialist and scientific evidence contracts — 22 Dec 2026

- Reconciled `backend/app/evidence_evaluation.py`, `specialist_triage.py`, `sensor_measurement.py` and `spatial_assessment.py` with the frontend spatial assessment response.
- Added typed evidence receipt, measurement channel, observation review, deterministic inventory, quality and review worker, orchestration trace, scientific channel inventory and temporal review-pair contracts.
- Replaced the previously generic spatial assessment evidence/scientific/advisory fields with those explicit nested contracts.
- Completed the ecological result contract for soil and flux variants, including basis, interval bounds, unit/sign, missing/rejected count and observed vs complete-period integral fields.
- Kept satellite comparison opaque; it is an optional fixture-specific extension with a separate comparison and location-review contract and must not be inferred from the general scientific input contract.
- Source-only structural inspection found 105 exported contract types and no duplicate exported type names at the inspected revision. This is not a TypeScript compile or validation pass.

### Phase 5 boundary and remaining engineering gate

- No tests, typecheck, lint, build, browser automation, workflows, API/runtime probes, database queries, migrations, Docker builds, deployments, identity provisioning or production configuration changes were run.
- OpenAPI/schema-driven contract generation or a source-to-schema drift guard remains unimplemented. It is the remaining engineering item before a source freeze; after that, validation should be a separate final phase and must be explicitly authorized.
- PR #3 remains open/draft/unmerged; production remains HOLD.

Status: PHASE_5_SPECIALIST_AND_SCIENTIFIC_NESTED_CONTRACTS_SOURCE_IMPLEMENTED — OPENAPI_DRIFT_GUARD_PENDING — ENGINEERING_FREEZE_PENDING — VALIDATION_DEFERRED — PRODUCTION_HOLD


## Implementation phase 6 — OpenAPI-driven route and request-schema drift guard — 22 Dec 2026

- Added `backend/scripts/check_frontend_openapi.py`.
- The script imports the FastAPI application under a pinned isolated test profile, disables the legacy module-import `init_db` reference before importing `app.main`, does not enter the application lifespan, and does not invoke endpoints or open a database connection.
- It reads the complete frontend `apiPaths` builder inventory and checks each builder's path pattern against the actual registered FastAPI OpenAPI path set. Closed action unions and optional route variants are expanded explicitly; dynamic parameter names are normalized without weakening path-segment matching.
- The two credential challenge/exchange builders are explicitly classified as intentionally unmounted and remain capability-gated; they are not treated as available API operations.
- It checks request-body component identity and exact top-level TypeScript field sets for `SiteDesignRequest`, `PreparednessPreviewRequest`, and `EcologyPreviewRequest`; it also checks nested `SiteDesignLoadLine` fields against the OpenAPI `LoadLine` component.
- Added the guard to backend CI immediately after qualified runtime installation and dependency consistency checks.
- This is an executable source contract guard, not a completed end-to-end response-schema generator. Most backend read/preview handlers return dictionaries without FastAPI `response_model` declarations. Their TypeScript response contracts remain manually reconciled to source and are not yet mechanically compared field-for-field against OpenAPI. Do not claim complete response-schema drift protection.
- The guard itself has not been executed in this engineering-first phase. CI integration is source-implemented only; no test/build/workflow run was triggered.

### Phase 6 boundary

- No tests, typecheck, lint, build, browser automation, workflows, API/runtime probes, database queries, migrations, Docker builds, deployments, identity provisioning or production configuration changes were run.
- PR #3 remains open/draft/unmerged; production remains HOLD.

Status: PHASE_6_OPENAPI_ROUTE_AND_SELECTED_REQUEST_SCHEMA_GUARD_SOURCE_IMPLEMENTED — RESPONSE_SCHEMA_AUTOMATION_PARTIAL — SOURCE_REVIEW_PENDING — VALIDATION_DEFERRED — PRODUCTION_HOLD


## Implementation phase 7 — Forest read-response schema enforcement — 22 Dec 2026

- Added explicit FastAPI response models to the forest-context endpoint and synthetic wildfire observation/review endpoints:
  - Forest context.
  - Observation history and observation submission receipt.
  - Independent review queue and reviewed synthetic candidates.
  - Synthetic review receipt.
- Aligned frontend response contracts with the authoritative response fields, including the observation receipt's server-issued `received_at` timestamp and the review queue's eligible observation-kind union.
- Extended `check_frontend_openapi.py` to compare these six endpoint response component references and exact top-level TypeScript field sets. It also checks nested observation-history, review-queue and reviewed-candidate item fields.
- This adds mechanical response drift coverage for these named routes only. Other read models and dictionary-returning endpoints remain source-maintained until their response contracts are reconciled; complete frontend/backend response alignment is not yet established.
- No tests, typecheck, lint, build, browser automation, workflow, API/runtime probe, database query, migration, Docker build, deployment, identity provisioning or production configuration change was run.

Status: PHASE_7_FOREST_RESPONSE_MODELS_AND_SELECTED_RESPONSE_DRIFT_GUARD_SOURCE_IMPLEMENTED — REMAINING_RESPONSE_SURFACES_SOURCE_RECONCILIATION_PENDING — SOURCE_REVIEW_PENDING — VALIDATION_DEFERRED — PRODUCTION_HOLD


## Implementation phase 8 — Economy journey/task response alignment — 22 Dec 2026

- Added explicit FastAPI response models for journey detail/create/advance, journey discovery pages, task detail/create/state, and task discovery pages.
- Converted journey/task discovery handlers from pre-serialized `JSONResponse` objects to typed dictionaries while preserving `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`; this allows FastAPI response-model validation to run rather than bypassing it.
- Aligned frontend journey/task detail contracts to the complete backend response fields and added distinct list-item/page contracts for discovery responses.
- Updated the Economy UI to consume the exact journey and task list-item contracts rather than treating discovery rows as full detail records.
- Extended the OpenAPI drift guard to compare these eight endpoint response schemas and both nested page-item field sets.
- The response guard now covers selected high-use Forest and Economy read/write surfaces. Evidence, outcome/review, handover/receipt, dossier, equipment/gateway, spatial, preparedness/ecology, and several other routes still require source reconciliation and explicit response models where justified.
- No tests, typecheck, lint, build, browser automation, workflow, API/runtime probe, database query, migration, Docker build, deployment, identity provisioning or production configuration change was run.

Status: PHASE_8_CORE_ECONOMY_RESPONSE_MODELS_AND_UI_LIST_ALIGNMENT_SOURCE_IMPLEMENTED — REMAINING_RESPONSE_SURFACES_SOURCE_RECONCILIATION_PENDING — SOURCE_REVIEW_PENDING — VALIDATION_DEFERRED — PRODUCTION_HOLD


## Implementation phase 9 — Economy task recovery response enforcement — 22 Dec 2026

- Added explicit response models for task recovery and its nested evidence, outcome-claim and handover-proposal records.
- Converted the recovery handler from a pre-serialized `JSONResponse` to a typed dictionary while preserving no-store and nosniff headers, allowing response-model validation.
- Extended the OpenAPI guard to compare the recovery envelope and all three nested frontend contracts, including nullable nested object references.
- The selected response drift guard now covers core Forest context/observation/review routes, Economy journey/task CRUD and discovery, and task recovery. This is meaningful but not exhaustive; the remaining Economy evidence, outcome/review, handover/receipt and other platform read models still require reconciliation.
- No tests, typecheck, lint, build, browser automation, workflow, API/runtime probe, database query, migration, Docker build, deployment, identity provisioning or production configuration change was run.

Status: PHASE_9_TASK_RECOVERY_RESPONSE_MODEL_AND_NESTED_CONTRACT_GUARD_SOURCE_IMPLEMENTED — REMAINING_RESPONSE_SURFACES_SOURCE_RECONCILIATION_PENDING — SOURCE_REVIEW_PENDING — VALIDATION_DEFERRED — PRODUCTION_HOLD


## Implementation phase 10 — Independent review assignment discovery alignment — 22 Dec 2026

- Added explicit backend response models for the compliance review-assignment page and its item rows.
- Converted the review-assignment list handler to return a typed dictionary and preserve no-store/nosniff headers, enabling FastAPI response-model validation.
- Added the matching frontend page contract and updated the Economy reviewer workspace to consume it.
- Extended the OpenAPI drift guard to compare the review-assignment response envelope and nested row fields.
- Remaining work includes outcome creation/review/receipt contracts, evidence capture/read contracts, handover packet/receipt contracts, and the remaining Forest dossier/equipment/gateway/spatial/scientific read models. Source alignment is still partial.
- No tests, typecheck, lint, build, browser automation, workflow, API/runtime probe, database query, migration, Docker build, deployment, identity provisioning or production configuration change was run.

Status: PHASE_10_REVIEW_ASSIGNMENT_RESPONSE_AND_UI_ALIGNMENT_SOURCE_IMPLEMENTED — REMAINING_RESPONSE_SURFACES_SOURCE_RECONCILIATION_PENDING — SOURCE_REVIEW_PENDING — VALIDATION_DEFERRED — PRODUCTION_HOLD


## Implementation phase 11 — Economy evidence and outcome response alignment — 22 Dec 2026

- Added strict backend response models for task evidence capture, outcome claim creation, documentary-review inspection, and documentary-review submission receipts.
- The nested version-2 review manifest now has explicit item contracts and preserves its task, organization, owner, required-type and evidence-digest fields.
- Updated the shared frontend contracts to distinguish the compact recovery outcome projection from the complete outcome-claim creation response; expanded the documentary-review inspection contract to include its evidence binding and nullable manifest digest.
- Extended the OpenAPI drift guard across all four endpoint response schemas and the nested review-manifest/item contracts.
- Binary evidence download remains a byte-stream response and is not represented as JSON. Documentary receipt retrieval still uses the historical receipt reader's pre-serialized response and needs a separately reviewed header-preserving response-model integration.
- Handover packet/acceptance routes and the remaining Forest read models are still pending source reconciliation. Full alignment is not yet complete.
- No tests, typecheck, lint, build, browser automation, workflow, API/runtime probe, database query, migration, Docker build, deployment, identity provisioning or production configuration change was run.

Status: PHASE_11_EVIDENCE_AND_OUTCOME_RESPONSE_MODELS_SOURCE_IMPLEMENTED — RECEIPT_AND_HANDOVER_RESPONSE_SURFACES_PENDING — FOREST_RESPONSE_RECONCILIATION_PENDING — VALIDATION_DEFERRED — PRODUCTION_HOLD

## 24 Dec 2026 — Continued source alignment

- Added FastAPI response models for synthetic deployment dossier listing, creation, review receipt and engineering export. The dossier payload remains an opaque JSON object at the API boundary; the engineering export has explicit scope, digest, qualification/diagnostics/lifecycle/commissioning and HOLD fields.
- Added explicit response models for spatial evidence assessment and actor-scoped advisory task history, including the no-incident/no-physical-activation boundary and task event receipt fields. Lease secrets remain excluded by the existing read-history projection.
- Added explicit response models for site-design, preparedness and ecology preview endpoints. Preview outputs remain non-persistent and retain zero-procurement / no-activation controls.
- Extended the OpenAPI drift guard to check dossier GET/POST/export/review receipts, spatial assessment and task history, and all three planning/scientific preview response schemas against the frontend contracts.
- Tightened frontend dossier receipt/export and nullable satellite comparison types to reflect the backend response envelopes.
- Source review identified and removed an accidental duplicate spatial assessment response-model declaration before continuing. The response models and OpenAPI guard have not been executed or runtime-validated.
- Remaining engineering scope is to reconcile any other frontend-consumed Forest endpoints without explicit response models, inspect the complete response contract map for drift, and then freeze implementation. Validation remains deferred. PR #3 open/draft/unmerged; production HOLD.

## 24 Dec 2026 — Forest read-model continuation

- Added explicit response models for the actor-scoped synthetic incident lifecycle projection and the signed measurement page, including nested measurement/diagnostic frame envelopes and non-activation flags.
- Aligned the independent dossier-review queue with the field dossier receipt envelope by returning the same digest-checked receipt projection, including `created_at`, draft phase and synthetic/physical-activation flags. Added typed review decision receipts and engineering-export responses.
- Extended the OpenAPI guard to cover lifecycle, measurement, independent dossier-review queue/export and decision receipt schemas, including nested lifecycle and measurement frame contracts.
- Frontend dossier review receipt contract is now explicit. Field and review dossier queues share one consistent response shape rather than relying on optional/missing fields.
- The remaining pass is a final source-only inventory of frontend-consumed routes and response contracts, followed by an implementation freeze. No validation has been run; do not interpret response-model registration as runtime verification.

## 24 Dec 2026 — Frontend-consumed Forest route coverage

- Added response models for the synthetic incident lifecycle projection and signed measurement page, with nested event/frame response schemas and explicit non-operational boundaries.
- Reconciled the independent dossier-review queue with the field dossier receipt shape. The review queue now includes the canonical creation timestamp and the same digest-checked draft/synthetic receipt projection, avoiding frontend reliance on absent optional fields.
- Added an explicit independent dossier decision receipt model and typed frontend contract; dossier-review queue, engineering export and decision receipt are included in the OpenAPI drift guard.
- The Forest UI's currently consumed read surfaces now have explicit backend response models for context, observations/review queues, lifecycle, device health, equipment, measurements, gateway, spatial workspace/assessment/task history, dossier queues/exports, and planning/scientific previews. This is a source-level coverage inventory, not a claim that every internal or unconsumed backend route has been typed.
- Validation remains deferred. No OpenAPI guard execution, test/build/typecheck/lint, browser/runtime request, DB query, or CI was run.
