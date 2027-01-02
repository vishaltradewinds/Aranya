# ARANYA — Source Reconciliation and Engineering Freeze Assessment
Date: 24 December 2026
Repository: `vishaltradewinds/Aranya`
Working branch: `cto/spatial-postgis-qualification`
PR: #3 — draft, open, unmerged
Reviewed code head: `0b68ac446f1511bb6d366393cbb7b8584cd423a5`
PR base: `cto/forest-conservation-reconciliation` (preserved; not retargeted)

## Decision

**ENGINEERING FREEZE NOT CLEARED. PRODUCTION HOLD. VALIDATION DEFERRED.**

This report records a bounded source-only reconciliation pass. It does not claim repository-wide completion, runtime validation, production readiness, institutional acceptance, statutory authority, or physical/field readiness. Source work may continue only on the existing branch and PR. No test, build, typecheck, lint, OpenAPI guard, CI, app startup, API/runtime request, database query, migration, Docker build, browser automation, deployment, identity provisioning, procurement, or field operation was performed in this pass.

## Repository and scope facts

- The branch tree contains 522 tracked paths and 202 Python modules directly under `backend/app/`.
- The prior module inventory document described 201 modules at its recorded tree. The current branch tree now contains 202; this is a path-count delta, not proof that one specific module is new or that all modules have been reviewed.
- This pass inspected application registration in `backend/app/main.py`, the shared API transport and frontend route builders, the Forest/Economy frontend consumers, and a bounded set of active route modules. It did not read every backend module, script, workflow, test, migration, or external operator entrypoint.
- The current PR base is `cto/forest-conservation-reconciliation`, not `main`. No retargeting was made.

## Confirmed route registration boundaries

From source in `backend/app/main.py`:

1. Economy AI, network, journey, work, transaction and evidence-object routers are mounted only when `RUNTIME.economy_enabled`.
2. Forest context and observation routers are mounted only when `RUNTIME.forest_enabled`.
3. Advanced Forest routers (review, synthetic incident/response/closure/recovery/lifecycle, dossier, site design, dossier review, ASU sets, device provisioning, gateway diagnostics/workspace, device health, measurement, equipment workspace, spatial workspace and spatial assessment) are mounted only when Forest is enabled, the environment is development/test, and simulation is true.
4. Forest identity fixture administration and reviewer-grant administration are not mounted by the normal application. Credential challenge/exchange and identity administration capabilities remain unavailable in the normal application.
5. The capabilities endpoint describes route registration, not user permissions, tenant/jurisdiction grants, statutory delegation, physical activation, or approval authority.

The advanced Forest endpoints must remain explicitly labelled synthetic/qualification-only. A page rendering or frontend compile cannot establish that a route is mounted in a given runtime profile or that the caller is authorized.

## Frontend/backend response-contract reconciliation

### Forest: remaining untyped JSON response surfaces

The bounded route inspection found these registered development/test simulation routes without explicit FastAPI `response_model` declarations:

| Module | Routes needing explicit response contracts |
|---|---|
| `wildfire_incident.py` | Open synthetic incident |
| `wildfire_response.py` | Assign synthetic response; record synthetic execution |
| `wildfire_closure.py` | Close synthetic incident |
| `wildfire_recovery.py` | Record synthetic recovery assessment |
| `asu_sets.py` | ASU set listing |
| `device_provisioning.py` | Device credential creation; approve-test; revoke-test |
| `gateway_diagnostics.py` | Gateway credential creation; approve-test; revoke-test; diagnostics receipt |
| `spatial_assessment.py` | Satellite fixture submission |

The existing OpenAPI drift guard covers numerous Forest read models, dossier receipts, lifecycle/measurement projections, previews and capability schemas. The source inspection above identifies additional action/list surfaces that must be reconciled with their frontend consumers and added to the guard before declaring full Forest endpoint alignment.

Binary evidence-download routes in `work_api.py` and `transaction_api.py` intentionally return byte streams. They should have explicit media/header/content-integrity acceptance contracts, not be incorrectly forced into JSON response models.

### Economy: remaining response-contract gaps

| Module | Routes needing explicit contracts or deliberate exception records |
|---|---|
| `ai_api.py` | AI health; commercial session; advisory intent-understanding response |
| `network_api.py` | Network create/list/read/link/matches |
| `transaction_api.py` | Settlement creation and settlement acceptance |
| `main.py` | Health endpoints; audit read; lot evidence create/list; evidence verification |
| `evidence_objects_api.py` | Evidence-object upload and metadata read |

`ai_api.py` session currently returns a direct `JSONResponse` to preserve no-store/nosniff headers; if converted to a response-model route, retain those headers through an injected `Response` and return a validated data object. Do not remove cache/security headers to satisfy schema checks.

Network and settlement routes were found in the backend but were not identified as current consumers in the inspected frontend route-builder/workspace paths. They still require an explicit classification as supported backend-only APIs, future UI surfaces, or intentionally unavailable capabilities. Do not add a UI merely to make the inventory appear complete.

### Frontend transport and runtime decoding

- `frontend/lib/aranya-api.ts` has a 20-second default JSON request deadline, caller abort composition, timer/listener cleanup, and a 1–120 second bounded override.
- `apiJson<T>` still uses a TypeScript assertion after `response.json()`; it does not universally decode/validate every payload at runtime.
- The raw `apiFetch` helper bounds the request through response headers; streamed/binary body consumers remain responsible for their body lifecycle and should supply cancellation where appropriate.
- The capabilities response has a manual runtime validator; other response contracts are not universally runtime-decoded.
- Frontend consumers contain endpoint-specific checks, but these are not a substitute for consistent shared runtime decoders and backend response schemas.

## Bootstrap and execution-boundary findings

### Import-time database initialization

`backend/app/main.py` calls `init_db()` in the lifespan and again at module import. The OpenAPI source checker currently neutralizes the imported `db.init_db` reference before importing `app.main`. This workaround documents a lifecycle side effect; it does not remove the underlying side effect.

Remediation must be preceded by a complete import/entrypoint/call-site map. Refactor to an explicit application factory/startup boundary only after deployment entrypoints, tests, CLI commands, worker imports and migration tooling are reconciled. Do not simply delete initialization or change production startup semantics without that review.

### Evidence object durability and idempotency

`backend/app/evidence_objects_api.py` reads a bounded upload, checks lot scope, performs S3-compatible `put_object`, then inserts/commits the metadata row. A successful object write followed by a failed database commit can orphan an object; retries create a new random object ID and can duplicate content. When storage credentials are absent, the route records an `evidence://` URI with `RECEIVED` status, which must not be represented as durable object storage.

Required design: client/request idempotency key; durable database intent/outbox; deterministic or persisted object key; staging/quarantine; checksum verification; explicit promotion state; retry/reconciliation worker; compensating cleanup; retention/deletion policy; and tenant/object authorization. Do not claim cross-system atomicity. No storage operation was performed.

### Direct writers and tenant boundary

The earlier module and tenant-isolation inventories remain useful starting documents, not a complete writer/privilege audit. The current bounded route review confirms application-level scope checks in several handlers, but does not establish database-enforced tenant isolation.

Still required:
- Trace all 202 backend modules, scripts, CLI entrypoints, CI workflows, tests, workers, scheduled commands and external operator tooling for ORM writes, raw SQL, subprocess/network/object-store activity, filesystem mutation, credential reads, destructive fixture cleanup and worker scheduling.
- Reconcile SQLAlchemy metadata and the full Alembic chain, including tables, partitions, views, sequences, functions, triggers, policies, grants, owners and extensions.
- Resolve the database-authenticated tenant context design. Caller-writable custom GUCs and application-only scope checks are not equivalent to database-enforced tenant isolation.
- Reconcile composite ownership constraints across parent/child and evidence/task/organization relationships before any RLS or integrity migration.
- Keep identity epoch/revocation revalidation bound to protected write transactions; role labels and route dependencies alone are not sufficient.
- Review every lab/probe/native/browser/acceptance module by import reachability, entrypoint and environment gate, not by filename alone.

## Consolidated outstanding blockers

1. Forest synthetic write/list response models and corresponding frontend contracts/guard coverage listed above.
2. Economy AI/network/settlement/legacy/evidence-object response contracts and API classification.
3. Universal frontend runtime decoding and explicit binary-stream lifecycle contracts.
4. Import-time `init_db()` side effect and complete import/entrypoint impact map.
5. Complete direct-writer and destructive-effect inventory across modules, scripts, workflows and operator paths.
6. Database-authenticated tenant context decision; RLS/GRANT/role and composite ownership design.
7. Evidence-object idempotency/outbox/compensation design.
8. Device-key and dossier transition/append-only database enforcement gaps already recorded in the tenant-isolation architecture.
9. Gateway read-grant semantics and measurement-read authority reconciliation.
10. Exact pinned Node APK package availability remains an external qualification blocker; do not silently downgrade or substitute unverified package versions.
11. Retained API readiness/container diagnostics and the separate Node 22 upstream-binary qualification path remain unverified.
12. Official MP Forest boundary/CRS, departmental identity, legal delegation, institutional agreements and field acceptance remain unverified.

## Engineering freeze exit criteria

Freeze can be requested only after all of the following are documented:

- Every frontend-consumed API route is mapped to exact runtime registration condition, request/query schema, response schema, pagination, error behavior, identity/scope enforcement and authority boundary.
- Every backend-only route is explicitly classified and owned.
- All JSON routes have explicit response contracts or a reviewed, documented exception; binary streams have explicit integrity and cancellation contracts.
- The OpenAPI drift guard covers the full agreed frontend route inventory and nested contracts.
- Frontend runtime decoders are implemented for all security- and workflow-critical responses, or residual typed-only contracts are explicitly accepted with risk owners.
- Import/entrypoint and direct-writer inventories are complete enough to safely authorize validation.
- Tenant/database and evidence-object design decisions are resolved and implementation risks are documented.
- Exact validation commands, isolated fixtures, PostgreSQL version/replay plan, no-production-side-effect controls and acceptance evidence are reviewed.
- The user explicitly authorizes the validation phase.

## Actions not taken in this pass

- No tests, typecheck, lint, build, OpenAPI guard execution, CI workflow, app startup, API request, browser automation or runtime probe.
- No database connection/query, migration, schema replay, RLS/GRANT/role change or production configuration change.
- No object-store, MQTT, external provider, device, gateway or field operation.
- No identity provisioning, grant mutation, procurement, merge, deployment or PR retargeting.

**Status:** `SOURCE_RECONCILIATION_BOUNDED_PASS_COMPLETE — ADDITIONAL_RESPONSE_CONTRACT_GAPS_FOUND — DIRECT_WRITER_INVENTORY_INCOMPLETE — ENGINEERING_FREEZE_NOT_CLEARED — VALIDATION_DEFERRED — PRODUCTION_HOLD`


## Source-only engineering continuation — 24 Dec 2026

- Added explicit Pydantic response models for AI health, commercial identity session, intent interpretation and advisory response, including a named mutation-scope object. The session route now uses FastAPI response validation while retaining its `Cache-Control: no-store` and `X-Content-Type-Options: nosniff` headers.
- Added explicit response models for network create/list/read/link/matches endpoints. Network match results now have a named nested response contract.
- Added corresponding TypeScript wire contracts and extended `check_frontend_openapi.py` to compare the AI/network endpoint response schemas and nested model fields against the frontend contracts.
- Removed the module-import-time `init_db()` call from `backend/app/main.py`. Database initialization remains in the ASGI lifespan only. Removed the OpenAPI checker’s monkeypatch workaround; importing the app to generate OpenAPI should no longer invoke database initialization.
- These are source changes only. No tests, builds, CI, migrations, runtime probes, browser automation, production DB/config changes, identity provisioning, merge or deployment were run or authorized. Validation is intentionally deferred at the user's direction.
- This does not complete the full platform engineering audit or clear the engineering freeze. Direct-writer/destructive-effect inventory, tenant/database enforcement, evidence storage durability/idempotency, all remaining response-contract gaps, and external institutional/field/legal acceptance remain open gates.

- Added a typed metadata response model for evidence-object upload and metadata-read endpoints, plus a matching TypeScript contract and OpenAPI guard. The contract intentionally covers metadata only; it does not claim that an object with `RECEIVED` status has durable object-store backing.

- Corrected the evidence-object upload lifecycle: durable object-store configuration is now mandatory; a metadata row is committed as `STORAGE_PENDING` before the S3 write; only a successful object write allows transition to `STORED`; storage failure is recorded as `STORAGE_FAILED` and returns HTTP 503. If the object write succeeds but final metadata commit fails, the endpoint returns 503 and leaves a visible pending record for reconciliation rather than claiming acceptance. The S3 object metadata includes the SHA-256 and evidence-object ID.
- Extended the source contract guard to check the evidence lifecycle ordering and reject the prior synthetic `RECEIVED`/ `evidence://` success path.
- Residual engineering requirement: an operator-controlled reconciler is still needed for stale `STORAGE_PENDING` rows and unreferenced S3 objects; upload idempotency/replay protection and retention/deletion policy are not yet implemented. No background worker or schedule was introduced.
- No tests/builds/CI/migrations/runtime probes were run. This is source-only and awaits later validation.

- Expanded the read-only Python execution-surface inventory utility from `backend/app` alone to the repository's `backend` and `infra` Python trees, including scripts, tests, tools and migration modules. Expanded database write-signal recognition to include ORM add/merge/delete/flush/bulk operations and schema create/drop calls. The tool remains AST-only and does not import or execute scanned modules. It has deliberately not been run; inventory completeness and parse coverage are unverified until the later validation phase.

- Evidence-object metadata reads now return HTTP 409 while storage is pending and HTTP 410 for any non-`STORED` state. The S3 URI is not disclosed as an available object until the durable object-store write and metadata finalization both complete. Added a source-level guard for this read-state rule. This does not add the pending-object reconciliation worker or idempotency.

- Added explicit response models and frontend wire contracts for the synthetic ASU-set inventory and satellite-fixture receipt. Extended the OpenAPI checker to compare both endpoint response models and field sets. These contracts preserve the synthetic-only and non-authoritative flags; no real satellite-source verification or operational activation is implied.

- Continued the source-only frontend/backend contract pass with typed ASU-set inventory and satellite-fixture receipt responses, matching TypeScript contracts, and OpenAPI field-set guards. The synthetic/non-authoritative response flags are explicit.
- Updated the execution-surface inventory utility to scan both `backend/` and `infra/` Python sources and recognise more ORM mutation and schema-operation calls. It remains unexecuted pending the user's test-later instruction; no inventory count or parse-success claim is made.
- Remaining API contract gaps still include device-provisioning and gateway key/diagnostic lifecycle receipts, plus a complete pass over all mounted and conditionally mounted routers. Do not infer that the response-contract work is complete.


## Source-only engineering continuation — device and gateway receipt contracts

- Added strict Pydantic response models to the three synthetic device provisioning lifecycle routes (registration, independent approve-test, revoke-test). The model fields are derived from the route's joined key/provision-record projection and preserve the existing simulated=true and physical_activation_authorized=false boundaries.
- Added strict Pydantic response models to the gateway credential lifecycle routes (registration, independent approve-test, revoke-test) and signed diagnostic receipt ingestion. Gateway key fields are grounded in the gateway table definition; receipt fields are grounded in the exact diagnostic insert/read projection. Timestamp fields remain strings because the migration stores these timestamps as String(40).
- Added corresponding frontend TypeScript wire contracts and extended the source OpenAPI drift guard to compare all seven endpoint response schemas and their top-level field sets. The contract declarations are source-only and have not been executed or typechecked.
- No frontend feature or UI was added: these lifecycle actions remain qualification-only backend surfaces. The workspace read model remains distinct from mutation receipts.
- This closes the previously listed device-provisioning and gateway-diagnostics response-model gap at source level only. It does not establish tenant/database enforcement, independent authority readiness, operational gateway health, physical device acceptance, or production authorization.
- Remaining response-contract work still includes the synthetic wildfire incident/response/closure/recovery routes and the full audit of mounted/conditional router surfaces; economy settlement and legacy audit/lot-evidence routes also require explicit contracts or documented backend-only exceptions. Universal runtime decoding and binary evidence-stream lifecycle contracts remain open.
- PR #3 remains open/draft/unmerged on branch cto/spatial-postgis-qualification, base cto/forest-conservation-reconciliation. No tests, typechecks, builds, OpenAPI guard, CI, migration, runtime/database probe, browser automation, deployment, identity provisioning, or field operation was performed. Validation remains deferred.


## Source-only engineering continuation — synthetic wildfire lifecycle receipts

- Added explicit strict Pydantic response models to synthetic incident opening, response assignment, exercise execution, incident closure, and post-closure recovery-assessment routes.
- Response fields were derived from the exact row projections returned by each route. Timestamp fields remain strings to match the source persistence representation. Literal response flags preserve the distinction between synthetic exercise records and operational incidents, dispatch authority, verified fire suppression, or verified ecological recovery.
- Added matching TypeScript wire contracts and extended the OpenAPI source drift guard to check all five lifecycle receipt endpoints and their response field sets, in addition to the seven device/gateway lifecycle endpoints.
- These endpoints remain mounted only in the Forest development/test simulation profile. Typed responses do not change their authorization model or make them production-operational.
- This source batch closes the five previously identified synthetic wildfire lifecycle receipt-model gaps. The remaining response-contract review still includes full mounted/conditional router reconciliation, economy settlement and legacy audit/lot-evidence APIs, and explicit treatment of binary evidence streams. Frontend runtime decoding remains incomplete.
- No tests, typechecks, builds, OpenAPI guard execution, CI, migration, runtime/database probe, browser automation, deployment, identity provisioning, procurement, or field operation was performed. Validation remains deferred by instruction; engineering freeze and production release remain on HOLD.

- Follow-up source review caught and corrected an incomplete insertion in the OpenAPI drift guard: the five wildfire lifecycle response bindings are now explicitly enumerated and field-checked alongside the seven device/gateway bindings. The guard output count also includes the ASU/satellite and device/gateway contract groups. This correction is source-reviewed only; the guard remains unexecuted.


## Source-only engineering continuation — root, legacy, telemetry and settlement contracts

- Added strict response models for live/ready/service health, lot audit history, legacy lot-evidence create/list, and legacy evidence documentary-verification routes. These models reflect the current root route projections; health readiness still reports only its existing readiness check and is not a complete deployment acceptance signal.
- Added corresponding frontend TypeScript contracts and drift-guard field checks for these seven response shapes.
- Added a strict signed virtual-telemetry receipt model for the fixture-only intake route, including its duplicate replay HTTP 200 response and first-acceptance HTTP 201 response. The receipt explicitly remains simulated and distinguishes observation-only from telemetry-only records.
- Settlement creation and acceptance remain deliberately blocked. Their OpenAPI responses now explicitly describe the current 409/404 error bodies; no settlement record, payment, or financial authority was introduced. Matching frontend error contract and drift guard were added.
- Source route scan across the primary mounted domain routers found that remaining untyped JSON route surfaces are now concentrated in explicitly binary evidence downloads and non-JSON/static infrastructure responses; those are excluded from JSON response models pending explicit content-type, range, integrity, and cancellation contract work. Conditional routers and every app module are not yet fully reconciled, so this is not a claim of a complete repository-wide route inventory.
- No tests, typechecks, builds, OpenAPI guard execution, CI, migration, runtime/database probe, browser automation, deployment, identity provisioning, procurement, or field operation was performed. Validation remains deferred; engineering freeze and production release remain on HOLD.


## Source-only engineering continuation — route ownership and tenant-boundary reconciliation

- The root/legacy, signed telemetry, and settlement response contracts are now represented in source, with corresponding TypeScript contracts and OpenAPI drift-guard coverage. The signed telemetry response explicitly supports both 201 initial intake and 200 exact replay. Settlement remains blocked with documented 409/404 responses.
- Extended the AST-only source execution inventory so each discovered database/network/filesystem/object-storage/subprocess/scheduling side-effect call is attributed to its enclosing function, and route records include handler name, declared response model, and status code. This improves route-to-side-effect reconciliation without importing or executing application modules. It remains a heuristic inventory, not a sound call graph; it has not been run.
- Tenant scope is currently enforced primarily in application code: commercial identity is revalidated against current user/organization/role state; lot, journey, task, and handover objects are joined to explicit scope records; write paths use row locks on PostgreSQL; review requires an explicit independent reviewer grant. These controls are valuable but are not equivalent to database-enforced tenant isolation.
- The existing disposable PostgreSQL security probe defines RLS policies for only six tables (organizations, forest_units, virtual_device_keys, wildfire_observations, virtual_signed_events, wildfire_review_decisions). Its module explicitly states it is a rollback-only lab proof, not runtime RLS installation or a release migration. It refuses to overwrite existing RLS/policies and rolls back its synthetic setup. It therefore cannot support a claim that the whole schema is RLS-protected.
- Managed schema readiness checks migration heads and a restricted direct-login role profile, including no superuser/BYPASSRLS/role membership/ownership/create privileges when that stricter gate is requested. It explicitly does not perform a complete RLS audit. The read-only schema inventory can collect relation ownership, RLS flags, policies, grants, role memberships, triggers, functions, extensions, and default privileges, but it has not been run against a live database in this pass.
- No blanket RLS migration or grant change was introduced: doing so without a complete table-by-table ownership map and query/policy coverage would risk breaking legitimate application access or create false isolation assurances. Required next: reconcile every ORM/Alembic table and view to a tenant owner or documented global/system class; map all read/write query paths and indirect evidence parent scopes; design FORCE RLS/owner/BYPASSRLS/GRANT policy per role; then qualify on disposable PostgreSQL before any release migration is considered.
- Route inventory remains partial at repository level. Binary evidence streaming routes need explicit media type, content disposition, content length/range, integrity, and cancellation semantics; conditionally mounted router families and modules not mounted by the current runtime profile still need separate disposition. Do not infer that a Python route decorator is live in production.
- No tests, typechecks, builds, OpenAPI guard execution, CI, migrations, runtime/database probes, browser automation, deployment, identity provisioning, procurement, or field operation was performed. Validation remains deferred; engineering freeze and production release remain on HOLD.

- Binary evidence download routes now have explicit OpenAPI response documentation for `application/octet-stream` binary payloads and the headers already emitted by the handlers (`Content-Disposition`, `X-Content-Type-Options`, `Cache-Control`, and generated `Content-Length`). The drift guard checks both task-evidence and handover-evidence download contracts. No range/resume support is claimed or added; cancellation behavior remains framework-level and requires runtime qualification.


## Source-only engineering continuation — conditional router exposure inventory

- Extended the AST-only source inventory to record each `app.include_router(...)` call, the router/factory expression, and the enclosing conditional expressions. This makes runtime exposure conditions visible without importing FastAPI application modules or evaluating environment flags.
- The current `main.py` source declares six economy routers under `RUNTIME.economy_enabled`; two forest routers under `RUNTIME.forest_enabled`; and nineteen additional forest simulation routers only when forest is enabled, environment is `development` or `test`, and simulation mode is enabled. The economy legacy routes are attached to a local `APIRouter` and their decorators are separately in `main.py`; they are not counted as `include_router` calls. This is source declaration only; actual deployment environment values and generated OpenAPI remain unverified.
- The scanner records router factory expressions and condition stacks but does not resolve imported symbols, evaluate flags, expand nested router prefixes, or prove the final runtime route table. It remains a source heuristic and has not been executed.
- Database ownership classification remains a blocker. Existing commercial scopes and current-identity checks establish application-level scoping for selected commercial routes; forest context and review grants establish selected forest scopes. The schema inventory is designed to collect actual table ownership, RLS flags/policies, grants, role membership, triggers and functions, but no live catalog inventory was executed. Do not apply blanket RLS or infer that all ORM/Alembic tables are tenant-protected.
- Next engineering work: create a full source-based table/route scope crosswalk from ORM metadata, migrations, and query joins; label global, organization-scoped, object-scoped, and unclassified entities with evidence; then define per-role database policy requirements. Live database qualification remains deferred.
- No tests, builds, typechecks, scanner execution, OpenAPI guard execution, CI, migrations, runtime/database probes, browser automation, deployment, identity provisioning, procurement, or field operation was performed. Engineering freeze and production release remain on HOLD.


## Source-only engineering continuation — tenant scope crosswalk

- Added `docs/TENANT_SCOPE_SOURCE_CROSSWALK_2026-12-24.md`, a source-derived crosswalk covering the current commercial/platform ORM tables, commercial identity tables, commercial review-grant lifecycle tables, and forest identity metadata. Each table is classified as organization-scoped, object-scoped, user-scoped, shared/global, indirect/weakly scoped, or explicitly caveated where scope is inherited through a parent relation.
- The crosswalk records evidence from actual model columns, foreign keys, and selected authorization query helpers. It highlights weakly scoped legacy evidence/audit records, nullable-organization shared networks, network-link dual-endpoint checks, and forest statutory-jurisdiction separation as unresolved policy requirements.
- This crosswalk is intentionally not represented as complete: Alembic-only tables, views, materialized views, operational forest/GIS tables, and trigger/function effects still require catalog-to-migration reconciliation. It does not authorize a generic RLS migration.
- Source-only work remains unvalidated. No tests, builds, typechecks, scanner/OpenAPI guard execution, CI, migrations, runtime/database probes, deployment, identity provisioning, procurement, or field activation were performed. Production remains HOLD.


## Source-only engineering continuation — manual evidence-object reconciliation

- Added an operator-invoked, dry-run-first reconciliation utility for the narrow S3-success/PostgreSQL-finalization-failure case. It considers only `STORAGE_PENDING` rows, requires exact canonical bucket/key binding, checks object ID and SHA-256 metadata plus Content-Length, and promotes a row only under a row lock after re-reading its pending state.
- The utility never deletes or overwrites objects, creates metadata, promotes mismatches, or changes `STORAGE_FAILED` rows. Default invocation is read-only; `--apply` is an explicit operator action. No worker, scheduler, startup hook, or deployment task was added.
- Added `docs/EVIDENCE_OBJECT_RECONCILIATION_RUNBOOK.md` with operator sequence, limitations and validation prerequisites. This closes the absence of a controlled reconciliation mechanism at source level, but not upload idempotency, stale-pending failure policy, orphan-object handling, retention/legal hold/erasure, or cross-system transaction semantics.
- The utility was not executed. No tests, builds, typechecks, CI, migrations, runtime/database probes, object-store calls, browser automation, deployment, identity provisioning, procurement, or field activation were performed. Production remains HOLD.


## Source-only engineering continuation — deployment packaging and safe local compose

- Reviewed the selected Wolfi API image path, retained Debian comparison stage, frontend candidate Dockerfiles, lab-only multi-service Compose topology, default single-service Compose file, Python dependency declaration, and CI/security workflow definitions. No image was built and no workflow was run.
- The default single-service Compose file previously published the API on all host interfaces despite being only a local convenience service. It now binds to `127.0.0.1:8000` and has an explicit `/health/ready` container healthcheck. The file is labeled local single-service development convenience, not production topology.
- The dedicated `compose.lab.yml` remains explicitly test/simulation-only, uses PostgreSQL 16/PostGIS, waits for authenticated database readiness and migration completion before API startup, binds API/web ports to localhost, and exposes MQTT only under its opt-in profile. It must not be repurposed as a production topology.
- Production deployment remains unqualified: there is no approved production orchestration/topology, no live secret/configuration evidence, no verified external database/object-store connectivity, no end-to-end readiness probe, and no signed release candidate evidence in this source-only pass. Container base/package lock files and workflows are source declarations, not evidence that a specific image was built, scanned, signed, retained, or promoted.
- Hardened the manual evidence reconciliation utility so `--apply` refuses non-PostgreSQL dialects, preserving the required row-lock semantics. Default dry-run remains read-only.
- No tests, builds, typechecks, scanner/OpenAPI guard execution, CI, migrations, runtime/database probes, object-store calls, browser automation, image build/scan/signing, deployment, identity provisioning, procurement, or field activation were performed. Engineering freeze and production release remain on HOLD.


## Source-only continuation — Alembic table inventory and network endpoint scope

- Re-fetched PR #3 and the current branch tree before continuing. PR #3 remains open/draft/unmerged on `cto/spatial-postgis-qualification`; its base remains `cto/forest-conservation-reconciliation`. No retargeting or branch creation occurred.
- Read the checked-in Alembic revision chain through 0033 and added a source-derived table-addition inventory to `docs/TENANT_SCOPE_SOURCE_CROSSWALK_2026-12-24.md`. It explicitly records the frozen 0001 baseline; Forest context, observation, device, spatial, satellite, gateway, advisory and incident grant additions; commercial scope/evidence/handover additions; and commercial/forest identity lifecycle tables. The inventory distinguishes revisions that alter existing objects from revisions that declare new tables.
- The inventory highlights that `backend/alembic/env.py` points Alembic at `Base.metadata`, while the migration chain also owns frozen definitions, hand-authored DDL, composite foreign keys, PostgreSQL functions and triggers. ORM metadata alone is not a complete physical-schema inventory. No claim is made about a live database's applied revision or catalog parity.
- Reconciled the previously open network-link endpoint question against `backend/app/network_api.py`: both source and target are resolved through `scoped_network` for the caller's current organization and active state; self-links are rejected; evidence binding remains explicitly unavailable. This is source-level application enforcement only. Nullable-organization shared-network semantics and database-enforced isolation remain unresolved.
- No code/runtime behavior was changed in this batch; documentation only. No tests, builds, typechecks, scanner/OpenAPI guard execution, CI, migrations, database/catalog queries, runtime probes, browser automation, object-store calls, deployment, identity provisioning or field activation were performed. Engineering freeze and production release remain HOLD.


## 25 Dec 2026 — Direct-writer and side-effect reconciliation tranche

- Added `docs/DIRECT_WRITER_AND_SIDE_EFFECT_RECONCILIATION_2026-12-25.md`.
- Refreshed the branch tree (371 Python files under backend/ and infra/) and manually inspected the application lifespan/route-registration boundary, database engine/session construction, lot/economy writes, S3 evidence upload/finalization, operator reconciliation CLI, network API, transaction API, MQTT lab adapter and local Ollama gateway.
- Confirmed the evidence upload is a two-system workflow: pending DB commit, S3 put, then stored-state commit; the existing operator utility covers only exact-object recovery after S3 success/DB finalization failure. Idempotency, orphan handling, retention and stale-state policy remain open.
- Confirmed MQTT transport is an explicit standalone CLI, not shown as an app-startup scheduler in the inspected module; it reads local config and can connect/publish/subscribe to a broker. AI gateway performs configured HTTP egress.
- Confirmed runtime router registration is feature-flag/environment conditional in source; no deployed route matrix or production flags were verified.
- The existing AST execution-surface scanner was inspected but not executed. Manual review is deliberately partial and does not claim an exhaustive writer inventory or sound call graph.
- No tests, typechecks, builds, scanner execution, OpenAPI guard, CI, migrations, DB/API probes, S3 calls, MQTT connections, deployment, identity provisioning, procurement or field activation were performed.
- PR #3 remains open/draft/unmerged on `cto/spatial-postgis-qualification`, base `cto/forest-conservation-reconciliation`; production remains HOLD.

Status: DIRECT_WRITER_INVENTORY_PARTIAL — SOURCE_REVIEW_ONLY — ENGINEERING_OPEN — VALIDATION_DEFERRED — PRODUCTION_HOLD


## 25 Dec 2026 — Startup and Forest route reconciliation tranche

- Re-read the current PR head and manually inspected `main.py`, `db.py`, `runtime_config.py`, `auth.py`, `forest_context.py`, `wildfire_observation.py`, and route surfaces for AI, network, journey, work, transaction and evidence objects.
- Confirmed `init_db()` only invokes `Base.metadata.create_all(engine)` for eligible local/non-managed conditions; managed/integrated-lab configurations skip it. The application lifespan performs release-authority gating and conditionally invokes database readiness checks. No startup or readiness path was executed.
- Documented conditional route registration for economy, forest and development/test simulation domains. Source-level route registration is not evidence of live deployed route availability.
- Mapped Forest context reads to forest units, organizations, context grants and users. Mapped synthetic wildfire observation reads/writes to observation grants, context grants, forest units, organizations, users and wildfire observations. The observation writer uses a conflict-safe scoped client event key and returns an explicit synthetic observation-only receipt; it does not create a confirmed incident.
- Extended the direct-writer document with a partial route-to-table matrix for lot/evidence, network, journey, work, handover/settlement and Forest observation paths. The complete helper/query/table and RLS crosswalk remains open.
- No tests, builds, scanner execution, OpenAPI guard, CI, migrations, database/API probes, S3 calls, MQTT connections, deployment, identity provisioning, procurement or field activation were performed. PR remains draft/open/unmerged; production remains HOLD.

Status: STARTUP_AND_FOREST_ROUTE_REVIEW_PARTIAL — ROUTE/TABLE_MATRIX_PARTIAL — SOURCE_REVIEW_ONLY — VALIDATION_DEFERRED — PRODUCTION_HOLD


## 25 Dec 2026 — Synthetic Forest route-family reconciliation tranche

- Re-read the PR branch's `main.py`, `auth.py`, `runtime_config.py` and `forest_rbac.py`, then manually reviewed the Forest simulation router factories for signed telemetry, review, synthetic incident/response/closure/recovery/lifecycle, dossiers, site design, ASU sets, device provisioning, gateway diagnostics/workspaces, device health, measurement, equipment and spatial assessment.
- Recorded conditional exposure: these Forest simulation router factories are registered only for Forest-enabled development/test runtimes with simulation enabled. Runtime source rejects managed combined-lab mode; production simulation is forbidden and production release authority remains held. No runtime config or deployed route table was inspected.
- Mapped synthetic lifecycle writes and authority joins to the review/incident/response/closure/recovery grants, context grants, observations, review decisions and synthetic lifecycle records. Mapped signed telemetry to virtual device keys/provision records, signed event sequence receipts and observation linkage. Identified conflict keys and PostgreSQL row-lock boundaries from source; no live constraint/catalog check was performed.
- Mapped dossier, review, virtual device/gateway, diagnostic and spatial route families to their source tables and documented the limits: documentary dossier ≠ statutory approval; virtual key lifecycle ≠ physical activation; synthetic spatial fixtures ≠ authoritative forest/cadastral boundaries; lifecycle receipts ≠ operational incident command.
- Confirmed Forest RBAC is default-deny for unknown actions and has no permission for `device:activate` or `statutory:approve`. This is a code-level policy declaration, not evidence of DB-enforced RLS or a statutory delegation.
- No tests, builds, scanner execution, OpenAPI guard, CI, migrations, database/API probes, S3/MQTT calls, deployment, identity provisioning, procurement or field activation were performed. PR remains draft/open/unmerged; production remains HOLD.

Status: SYNTHETIC_FOREST_ROUTE_FAMILIES_MAPPED_PARTIALLY — SOURCE_REVIEW_ONLY — ROUTE/TABLE_MATRIX_PARTIAL — VALIDATION_DEFERRED — PRODUCTION_HOLD


## 25 Dec 2026 — Database trust-boundary migration review (source-only)

- Refreshed PR #3 at head `f0c929140c1dcf2565a785af25f130bd599bede1` and manually reviewed all 33 checked-in Alembic revisions (0001–0033), the Alembic environment, runtime DB configuration, lab Compose topology and existing database security notes.
- The migration chain declares scoped composite foreign keys/checks and many append-only/constrained-transition trigger guards. Later reviewer/identity migrations revoke PUBLIC privileges on selected tables/functions. These are useful integrity controls, but they do not implement row-level tenant isolation.
- No `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, `CREATE POLICY`, role creation/alteration, owner transfer, `BYPASSRLS` assignment, or named runtime-role GRANT contract was found in the reviewed migration chain. No `SECURITY DEFINER` function declaration was found. Earlier trigger guard functions do not all explicitly revoke PUBLIC execute; later identity/reviewer guards do.
- Lab Compose passes the same `DATABASE_URL` credential to migration and API services. The source does not establish separate migration/runtime principals. Production database role attributes and actual applied policies remain unknown because no catalog was queried.
- Consequence: the current evidence supports **application-level scope checks plus selected relational/trigger integrity**, not a claim of database-enforced tenant isolation or least-privilege runtime access. Do not add generic RLS until table/view/function ownership, cross-tenant/shared workflows, actor predicates, trigger dependencies and actual runtime role attributes are reconciled.
- Full migration-to-object crosswalk, findings and next gates are recorded in `docs/DIRECT_WRITER_AND_SIDE_EFFECT_RECONCILIATION_2026-12-25.md`.
- Source-only review only. No tests/builds/scanners/CI/migrations/catalog queries/API probes/deployment/identity provisioning/procurement/field activation. PR remains draft/open/unmerged; production remains HOLD.

Status: MIGRATION_SOURCE_REVIEW_PARTIAL — NO_MIGRATION_DEFINED_RLS — ROLE_OWNERSHIP_CONTRACT_UNVERIFIED — VALIDATION_DEFERRED — PRODUCTION_HOLD


## 25 Dec 2026 — Object-level database security target specification

Added `docs/ARANYA_DATABASE_OBJECT_LEVEL_SECURITY_SPEC_2026-12-25.md` as a design-only deliverable. It classifies the 73 named tables from the existing ORM/migration inventory into tenant-root, direct-tenant, parent-derived, explicit cross-tenant grant, polymorphic/shared and restricted identity/audit categories; gives a per-table candidate policy basis and unresolved source/catalog work; and defines target migration/runtime/broker/DBA/auditor principals plus special handling for views, partitions, sequences, functions, triggers, extensions, schemas and object storage.

This is a policy target matrix, not executable SQL or evidence of deployed enforcement. In particular, it does not decide the trusted tenant-context mechanism, does not add RLS, and does not resolve the live catalog. Known direct-writer gaps remain: device key/provision transitions, dossier immutability, synthetic spatial containment/immutability and gateway read-grant semantics. Complete caller inventory and catalog reconciliation remain open.

No tests/builds/CI/migrations/catalog queries/API probes/deployment/identity provisioning/procurement/field activation were performed. PR #3 remains draft/open/unmerged; production HOLD.

Status: OBJECT_LEVEL_POLICY_TARGET_MATRIX_DRAFT — LIVE_CATALOG_PARITY_UNVERIFIED — TRUSTED_TENANT_CONTEXT_UNDECIDED — RLS_NOT_IMPLEMENTED — VALIDATION_DEFERRED — PRODUCTION_HOLD


## 25 Dec 2026 — Trusted tenant-context architecture and threat model

Added `docs/ARANYA_TRUSTED_TENANT_CONTEXT_ADR_2026-12-25.md` as a design-only architecture decision record.

**Proposed target:** a separately governed identity/context broker verifies the upstream managed identity and resolves current canonical identity/epoch, then issues a short-lived, DB-audience context ticket. PostgreSQL verifies the ticket using a private verifier secret unavailable to the application runtime role and binds the verified subject/org/domain/epoch to one explicit transaction through a narrowly exposed verifier function and private context relation. RLS policy helpers must independently re-check current identity/epoch and exact row/action/unit/reviewer grants. Tenant context is not permission.

**Repository-specific finding:** the inspected managed identity resolver explicitly performs pre-request account resolution. The Forest auth dependency resolves through SessionLocal, while the Forest context route subsequently opens its own engine.connect() connection. The current code therefore does not bind identity resolution and protected SQL to one transaction. The legacy commercial HS256 secret is application-held and is not a database trust anchor. The ADR requires a repository-wide transaction-boundary inventory/refactor; a single-route retrofit is insufficient.

**Threats covered:** forged and replayed tickets, app compromise, stale membership/epoch/grants, pool reuse, rollback/savepoints, retries/cancellation, background/async work, direct SQL, SECURITY DEFINER ownership/search_path/ACL, object-owner/BYPASSRLS paths, cross-tenant reviewer exceptions, and false inference of statutory authority. The ADR rejects caller-settable GUCs, app-held shared HMAC keys and direct trust in unverified API claims. A per-tenant login-role model remains a possible high-assurance option, not the default.

This is a proposed design only. Broker ownership and key custody are unapproved; no broker, ticket, private table, function, RLS policy, role, migration or runtime behavior was implemented. No tests/builds/CI/migrations/catalog queries/API probes/deployment/identity provisioning/procurement/field activation were performed. Disposable PostgreSQL 16 qualification remains deferred until explicitly authorized. Independent architecture, key-custody, migration and security review remain mandatory.

Status: TRUSTED_CONTEXT_TARGET_PROPOSED — BROKER_AND_KEY_CUSTODY_UNAPPROVED — TRANSACTION_BINDING_NOT_IMPLEMENTED — RLS_NOT_IMPLEMENTED — LIVE_CATALOG_UNVERIFIED — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD


## 26 Dec 2026 — Transaction-boundary and execution-principal inventory

- Added `docs/ARANYA_TRANSACTION_BOUNDARY_EXECUTION_INVENTORY_2026-12-26.md` after refreshing PR #3 at head `150dfdd9b2293e16cce189ff6acbd8f6a0a27a06`.
- Mapped the shared SQLAlchemy engine/session factory, application token dependencies, managed Forest identity resolver, commercial identity dependency, commercial API modules, Forest router families, restricted synthetic writer adapter, evidence-object S3 workflow, operator reconciliation CLI, migration/readiness class and synthetic identity lab harness to the proposed broker-issued ticket and same-transaction contract.
- Key source finding: managed Forest identity resolution uses a short-lived `SessionLocal()` before the route, while Forest route handlers then open their own `engine.begin()` or `engine.connect()`. Commercial active-identity dependencies similarly use a separate `engine.connect()` before route-local `SessionLocal()`. Thus neither family has a complete identity → database-verified ticket → protected SQL transaction chain.
- Forest route transactions are generally explicit but **PARTIALLY_BOUND**, not ticket-bound. Forest context, ASU and device-health reads use independent `engine.connect()` paths and remain **READ_ONLY_BYPASS**. Commercial ORM writers, network/journey/work/transaction/evidence-object writes remain **WRITER_BYPASS** absent a database ticket. `create_lot` has an additional same-session current-identity lock, but does not establish the missing common ticket boundary.
- The restricted commercial transition adapter opens a distinct `NullPool` engine and explicit transaction under fixed synthetic lab actors; it is a separate test principal, not a production pattern. The evidence reconciliation CLI is a write-capable operator path using `SessionLocal()` plus S3 HEAD and requires a separately approved operator principal/dual-control contract. Evidence S3 operations need separate workload credentials and object-prefix policy.
- The inventory explicitly leaves repository-wide worker/scheduler, stream/WebSocket/COPY/bulk/read-replica and helper call-graph completeness **UNKNOWN**. The existing AST source inventory utility was inspected but not executed; no exhaustive absence claim is made.
- Required next step is architecture/source review of the request-scoped unit-of-work refactor and complete entrypoint inventory, then independent approval of broker/key custody and disposable PostgreSQL 16 validation. No implementation should start until these gates and explicit validation authorization are satisfied.
- Documentation only. No tests, builds, typechecks, scanners, CI, migrations, database/catalog queries, API probes, S3 calls, MQTT connections, browser automation, deployment, identity provisioning, procurement or field activation were performed.

Status: TRANSACTION_BOUNDARY_INVENTORY_PARTIAL — COMMERCIAL_REQUEST_PATHS_NOT_BOUND — FOREST_REQUEST_PATHS_PARTIALLY_BOUND — CLI_WRITER_REQUIRES_SEPARATE_OPERATOR_AUTHORITY — WORKER/STREAM/COPY_INVENTORY_OPEN — BROKER_UNAPPROVED — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD


## 26 Dec 2026 — Expanded execution surfaces and request-scoped UoW design

- Added `docs/ARANYA_REQUEST_SCOPED_UNIT_OF_WORK_DESIGN_2026-12-26.md`. It proposes one request-scoped SQLAlchemy session, one connection and one explicit transaction for every protected HTTP request; a broker-issued database-audience ticket must be installed on that exact connection before any protected SQL. All route dependencies and helpers share the same UoW. No raw Engine is exposed to request handlers.
- The proposal separates candidate bearer authentication, trusted broker identity/epoch resolution, database ticket verification, tenant RLS and resource/action/unit/reviewer/statutory grants. Tenant context is not permission; caller-settable GUCs and JWT tenant claims are not trusted database context.
- Commercial routes/helpers, Forest router factories, local edge, device signatures, MQTT, S3, AI egress, migrations, schema probes, CLI and worker classes each receive an explicit target execution-principal contract. Streaming/export should use bounded ticketed reads and immutable materialized artifacts rather than holding DB transactions open.
- Expanded the source inventory with `advisory_verify_worker.py`, `commercial_verify_worker.py`, `lifecycle_verify_worker.py`, advisory caller-owned transaction modules, `edge_outbox.py` SQLite cache, virtual signed sender, MQTT TLS lab bridge, diagnostic delivery, DB/PostGIS/schema probes, Alembic connection and session-accepting commercial helpers.
- Confirmed the three named verifier worker programs are bounded pure subprocess verifiers with no DB/network/application credentials in inspected source; advisory parent performs SQL using its caller-supplied connection. They are not autonomous DB workers or authority brokers. The local SQLite outbox has explicit local transactions but is not canonical server state. MQTT is a separate private-lab transport principal.
- Source route registration is conditional on runtime economy/Forest flags; simulation route families are further gated to development/test and simulation. Actual deployed flags and routes remain unknown.
- The source inventory utility `backend/tools/source_execution_map.py` was inspected but not executed. No complete dynamic call graph or repository-wide proof of absence of schedulers, streaming, COPY, WebSockets, bulk or read replicas is claimed.
- No implementation was performed. No code, migrations, workflows, runtime config, tests, builds, typechecks, scanners, DB/catalog queries, API probes, S3/MQTT connections, deployment, identity provisioning, procurement or field activation occurred.
- Next gate: independent approval of broker/key custody, ticket schema and principal model; complete remaining execution-surface inventory; then explicit authorization for implementation and separately for disposable PostgreSQL 16 validation.

Status: REQUEST_UOW_DESIGN_PROPOSED — SOURCE_INVENTORY_PARTIAL — NO_APPLICATION_IMPLEMENTATION — BROKER_AND_KEY_CUSTODY_UNAPPROVED — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD


## 1 Jan 2027 — Process, CLI, transport and export inventory

- Added `docs/ARANYA_PROCESS_AND_EXPORT_EXECUTION_INVENTORY_2027-01-01.md` and extended `docs/ARANYA_TRANSACTION_BOUNDARY_EXECUTION_INVENTORY_2026-12-26.md` with process, CLI, export and transport source findings.
- Refreshed PR #3 and confirmed it remained open, draft and unmerged at the reviewed branch head before this documentation batch. The recursive tracked tree contained 560 entries; review remained source-only and evidence-bounded.
- Root Dockerfile exposes the API through Uvicorn. Local Compose is explicitly development-only; lab Compose is explicitly test/combined-lab/simulation-only and shares the lab DATABASE_URL environment anchor between API and migration services. This is not proof of production topology or credentials.
- Tracked workflows comprise CI, isolated runtime lab, artifact-security qualification and refreshed frontend qualification. No production deployment workflow was identified among these tracked files. External provider/service configuration remains unknown.
- Request paths still include route-local SessionLocal writers in main.py, separate Engine-owned Forest context reads and dossier transaction blocks, plus evidence-object metadata/S3 multi-phase writes. These remain request UoW bypasses; the same-session commercial identity lock does not install a trusted DB ticket.
- The operator evidence reconciliation CLI is read-only by default and has explicit --apply write mode; it is not a scheduled worker in source. Pure verifier subprocesses, advisory caller-owned transactions, SQLite edge outbox, virtual sender, MQTT bridge, synthetic commercial NullPool adapter, S3 workload and AI gateway remain separate execution/principal classes.
- Dossier engineering export is a typed JSON response; the inspected frontend lifecycle export creates CSV client-side and explicitly marks dates as planning targets, not verified service schedules. Repository-wide streaming/FileResponse/WebSocket/COPY/bulk absence is not established.
- No conventional Procfile/Kubernetes/systemd/Render Blueprint process manifest appeared in the tracked tree; external deployment settings, organization-level schedulers and actual live service configuration are unknown.
- No application implementation, tests, builds, typechecks, scanners, CI, migrations, database/catalog queries, API/browser probes, S3/MQTT operations, deployment, identity provisioning, procurement or field activation were performed.

Status: PROCESS_AND_EXPORT_INVENTORY_PARTIAL — REQUEST_UOW_DESIGN_PROPOSED — API_WRITER_AND_READ_BYPASSES_REMAIN — BROKER_AND_KEY_CUSTODY_UNAPPROVED — EXTERNAL_PROCESS_CONFIG_UNKNOWN — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD


## 1 Jan 2027 — Repository audit against ARANYA's ultimate mission

- Added `docs/ARANYA_MISSION_ALIGNMENT_REPOSITORY_AUDIT_2027-01-01.md` as a source-level traceability audit against the canonical product mission and the Forest Department digital-nervous-system vision.
- The audit clarifies the canonical product mission: intelligent forest, biodiversity and nature-based economy infrastructure (“Preserve. Protect. Regenerate. Empower.”), delivered as one product with two independently governed domains. The Forest Department domain is the digital nervous system and departmental flagship; the nature-based economy is the complementary network-to-network domain. The two-domain boundary is not permission to share identities, data or statutory authority.
- Mission definition and architecture are strong. The repo contains a substantial synthetic wildfire lifecycle, virtual ASU/equipment, spatial assessment, dossier, evidence, role/grant and economy workflow foundation. These are not equivalent to a live institutional system.
- Advanced Forest routers are registered only in development/test simulation. Spatial workspace is a local synthetic grid, not geographic truth. Signed telemetry, device health, equipment and recovery views are synthetic; no physical activation or real operational dispatch is established.
- The statutory policy module explicitly states it is synthetic-only and not an authorization service. F01–F14 applicability remains subject to competent site/activity-specific review.
- Transaction-boundary blockers remain systemic: route-local ORM sessions and independent Engine transactions, no implemented request-scoped UoW/trusted DB ticket, and prior reviewed migration chain without migration-defined RLS or complete least-privilege role contract. Evidence-object database/S3 phases are separate transactions and need independent custody controls.
- Authenticated offline synchronization, real authoritative GIS/source integration, department identity/delegation lifecycle, full bilingual/accessibility acceptance, production deployment/security/DR and independently measured ecological outcomes remain unproven or deferred.
- Recommendation: do not expand horizontally across the prospective departmental portfolio yet. Close P0 institutional identity/authority/data/security/domain-isolation foundations, complete one end-to-end synthetic wildfire flagship with independently verifiable evidence, then qualify institutional integrations and outcomes before expanding biodiversity/other departmental applications. Harden the economy domain separately before real onboarding or transactions.
- Source-only review; no tests, builds, CI, migrations, database/catalog queries, API/browser probes, live integrations, deployment, identity provisioning, procurement or field activation were performed.

Status: MISSION_ALIGNMENT_AUDIT_COMPLETE_SOURCE_LEVEL — MISSION_ALIGNED_ARCHITECTURE — SYNTHETIC_CAPABILITIES_PARTIAL — TRUSTED_AUTHORITY_AND_DATA_FOUNDATION_INCOMPLETE — PRODUCTION_NOT_QUALIFIED — FIELD_AND_OUTCOME_EVIDENCE_ABSENT — PRODUCTION_HOLD
