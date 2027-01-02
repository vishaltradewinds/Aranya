# ARANYA P0 trust-foundation architecture closure — 1 Jan 2027

## 1. Executive disposition

This document reconciles the current PR #3 source tree and existing trust-boundary artifacts into one P0 architecture closure record. It does not authorize runtime changes.

**Disposition: DESIGN RECONCILIATION COMPLETE FOR THE INSPECTED SURFACES; SOURCE INVENTORY STILL PARTIAL; ARCHITECTURE DECISIONS OPEN; IMPLEMENTATION NOT AUTHORIZED; VALIDATION NOT AUTHORIZED; PRODUCTION HOLD.**

The repository has useful prior design assets:
- `docs/ARANYA_REQUEST_SCOPED_UNIT_OF_WORK_DESIGN_2026-12-26.md`
- `docs/ARANYA_TRUSTED_TENANT_CONTEXT_ADR_2026-12-25.md`
- `docs/ARANYA_DATABASE_OBJECT_LEVEL_SECURITY_SPEC_2026-12-25.md`
- `docs/ARANYA_TRANSACTION_BOUNDARY_EXECUTION_INVENTORY_2026-12-26.md`
- `docs/DIRECT_WRITER_AND_SIDE_EFFECT_RECONCILIATION_2026-12-25.md`
- `docs/ARANYA_PROCESS_AND_EXPORT_EXECUTION_INVENTORY_2027-01-01.md`
- `docs/FOREST_AUTHORITY_FOUNDATION.md`
- `docs/EVIDENCE_OBJECT_RECONCILIATION_RUNBOOK.md)

The latest PR head at review start was `72b5da80487d65d59cdddfe600df90c7f6de7425`; PR #3 was open, draft, unmerged, based on `cto/forest-conservation-reconciliation`. The recursive tree contained 535 blob entries (535 files; directory entries are additional). This count is a point-in-time tree observation, not a code-coverage metric.

## 2. Mission constraint

ARANYA is intelligent forest, biodiversity and nature-based economy infrastructure. The Forest Department domain is the institutional digital nervous system. The nature-based-economy domain is complementary. They share software foundations, not implicit identity, permissions, protected data, statutory authority or release trust.

P0 is the trust foundation that makes this mission institutionally safe:
1. a request's authenticated identity and current authority;
2. a narrowly scoped tenant/domain context independently verified by PostgreSQL;
3. one explicit transaction containing context installation, protected reads/writes and audit receipts;
4. least-privilege database ownership and grants;
5. evidence custody and external side-effect boundaries;
6. independently controlled non-HTTP execution principals.

No AI, role label, UI control, device signature, dossier, synthetic receipt or software workflow can create statutory authority or operational approval.

## 3. Evidence and limitations

### Inspected current artifacts and source

- Latest PR metadata and draft/open/unmerged state.
- Recursive repository tree at the PR head.
- Main API registration and route-local database behavior in `backend/app/main.py`.
- The existing source-only AST inventory helper `backend/tools/source_execution_map.py` (read, not executed).
- Shared database setup `backend/app/db.py`.
- Existing transaction-boundary inventory, UoW design, trusted-context ADR, object-level security specification, direct-writer reconciliation and process/export inventory.
- The 33-revision Alembic chain's prior source-only review, including `backend/alembic/env.py` and revisions 0001–0033, as recorded in the existing migration trust-boundary review.
- Forest authority and evidence-object reconciliation documents.

### Explicit limitations

No repository code was checked out or executed in this tranche. No AST inventory script, test, build, typecheck, scanner, CI workflow, migration, database/catalog query, API request, S3 operation, MQTT connection, browser automation, deployment or external process inspection was performed. No live runtime configuration, DB credentials, roles, RLS state, object-store IAM or institutional identity provider was inspected.

The existing documents were written at earlier source heads and explicitly classify their inventories as partial. This closure record carries those limitations forward; it does not silently upgrade their evidence status.

## 4. Reconciled source findings

### 4.1 Request entrypoints and database access

| Surface | Current source pattern recorded by inspection | P0 disposition |
|---|---|---|
| Shared engine/session `backend/app/db.py` | Module-level SQLAlchemy engine and `SessionLocal`; raw Engine is passed into Forest router factories. | No request-scoped verified context installer is established at this boundary. |
| Main commercial lot/audit/evidence/transition routes `backend/app/main.py` | Route-local `SessionLocal()`; commits occur in handlers. Lot creation additionally locks current commercial identity on its own session connection. | Same-session lock is a useful partial control, not a ticketed UoW. All handlers require migration. |
| Commercial/economy modules `network_api.py`, `journey_api.py`, `work_api.py`, `transaction_api.py` | Permission/identity dependency and route-owned session are separate; route handlers own commits. | Read/write bypasses relative to the proposed DB context ticket. |
| Forest context `forest_context.py` | Principal resolved before handler; handler uses separate `engine.connect()`. | Read-only bypass; must use the same ticketed request transaction. |
| Forest observation and synthetic lifecycle families | Router factories receive raw Engine; handlers use `engine.begin()` or `engine.connect()`. Identity resolution occurs in a separate dependency session. | Explicit transaction alone does not bind identity. Every read and write needs ticket installation on its exact connection. |
| Forest dossier/review, ASU, device/gateway, measurement, equipment and spatial families | Engine-owned route transactions; many are development/test/simulation-only. | Request UoW required if exposed; synthetic-only semantics remain independent and must not be promoted. |
| Evidence object API | Pending metadata transaction, S3 object write, later metadata finalization transaction; separate DB sessions. | Distributed side effect; each DB phase needs a fresh authorized UoW. S3 needs separate workload identity, prefix policy and idempotent reconciliation. |
| Helpers receiving caller Session/Connection | Selected commercial evidence/packet/advisory helpers inherit caller transaction. | Preserve connection-neutral helper design; no hidden Engine/session creation; no helper-owned commit. |
| Restricted commercial transition adapter | Separate `NullPool` Engine and fixed synthetic actor mapping under lab gates. | Keep separate, synthetic-only principal class; not a production broker or generic request UoW. |

**Key architectural defect:** identity resolution and protected SQL are not consistently performed on the same verified database transaction. A dependency that returns a valid application principal does not install a database-verifiable tenant context. A route's `engine.begin()` is not sufficient when identity was resolved on another connection.

### 4.2 Non-HTTP execution classes

| Class | Current source evidence | Required boundary |
|---|---|---|
| Alembic | `backend/alembic/env.py` uses configured `DATABASE_URL`; revisions include ORM metadata and hand-authored DDL/functions/triggers. | Separate migration owner and credentials; never use web runtime principal. Actual deployed separation is unknown. |
| Evidence reconciliation CLI | `backend/scripts/reconcile_evidence_objects.py`; dry-run by default, `--apply` write mode; source says manual/operator-invoked, not scheduled. | Separate narrow operator principal; explicit approval and dual control for mutation; auditable command receipt; separate S3 identity. |
| Pure verifier subprocesses | Inspected verifier workers use bounded stdin/stdout; no DB/network/application credentials in the inspected modules. | Remain credential-free. Parent retains transaction and authorization. A subprocess is not automatically an OS sandbox. |
| Advisory task functions | Caller supplies connection; source says no autonomous scheduler/retry runner. | Parent ticketed UoW; if scheduled in future, create a distinct service principal and job-purpose ticket. |
| Schema/security/PostGIS probes | Separate lab/qualification utilities, some with direct connections or fixture writes. | Disposable qualification identity and isolated DB only. Not production API principals. |
| SQLite edge outbox | Local SQLite transaction and synthetic pending payloads. | Separate device/local-file integrity boundary; not canonical PostgreSQL authorization. |
| Virtual edge sender and MQTT bridge | Synthetic signed sender; optional private-lab Paho TLS transport. | Separate device keys, API bearer, broker credentials, TLS trust and topic ACL. Server still authorizes intake in its own DB transaction. |
| S3 object operations | boto3 with environment credentials. | Separate workload identity, bucket/key-prefix scope, encryption, retention and access audit. DB ticket does not authorize S3. |
| AI gateway/provider | Separate HTTP egress and model/provider identity. | Endpoint allowlist, purpose, data minimization and tenant boundary. DB ticket does not authorize model-provider access. |
| Exports/streaming/bulk | Inspected dossier export is bounded JSON; frontend lifecycle export builds CSV locally. Repository-wide stream/COPY/bulk/read-replica absence is not established. | Complete inventory; materialize bounded authorized artifacts under a short read transaction; serve outside transaction. |

### 4.3 Database security and migration chain

The existing source review of Alembic revisions 0001–0033 reports:
- No migration-defined `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY` or `CREATE POLICY` declaration in the reviewed chain.
- No complete named least-privilege runtime-role contract, ownership transfer, role-attribute contract or positive grant matrix.
- Selected later identity/reviewer migrations revoke PUBLIC privileges, but revocation from PUBLIC alone is not a complete runtime role model.
- Append-only and constrained-transition triggers protect selected records; they do not provide row visibility isolation or complete actor authorization.
- ORM metadata is not the full physical schema because migrations include frozen metadata, hand-authored DDL, triggers and functions.
- The synthetic lab Compose configuration uses the same lab `DATABASE_URL` environment anchor for API and migration services; this is not evidence of production role separation.

These are source findings, not claims about a live database. No live catalog was queried. Do not assume that no manually installed RLS policy exists; equally, do not assume one does.

### 4.4 Source inventory utility limitations

`backend/tools/source_execution_map.py` is a heuristic Python AST scanner. Its own docstring says it does not import or execute target modules and is not a sound call graph. Static inspection shows it:
- scans only Python under `backend/` and `infra/`;
- records route decorators, selected call-name signals, imports and environment reads;
- does not scan TypeScript/JavaScript, shell, Dockerfiles, Compose, YAML workflows, SQL, Terraform or external provider configuration;
- does not resolve aliases, dynamic imports, dependency injection, runtime router factories, call graphs or indirect side effects;
- collects router mounts internally but its returned record does not include the `router_mounts` field;
- identifies calls by leaf function name, so aliases/wrappers and method-name collisions can cause misses or false positives.

Therefore, even a future run of this helper cannot by itself establish source-wide completeness. It may be used as one read-only inventory aid only after its scope and output limitations are documented. Its execution is not part of this tranche.

## 5. Canonical target architecture — proposed, not implemented

### 5.1 HTTP request UoW

Every authenticated HTTP request that touches tenant-protected data must have exactly one request-owned UoW:
1. Verify upstream bearer token signature, issuer, audience, expiry and approved authentication policy. Treat the result as a candidate subject, not tenant authority.
2. Resolve current canonical identity, domain, organization and epoch through the approved identity authority/broker.
3. Obtain a short-lived, signed ticket for the exact database audience and domain. Do not accept tenant/org/role claims directly from headers or caller-provided context.
4. Acquire one database connection and explicitly begin one transaction.
5. Install/verify the opaque ticket on that exact connection before the first protected SQL statement.
6. Database verifier checks signature/key, issuer/audience/domain/time, current epoch/revocation, expected runtime login role and replay policy; binds context to backend PID + transaction ID + role in private database state.
7. Execute every protected read/write, row/action/unit/reviewer grant check and audit receipt on that same connection and transaction.
8. Commit only after all required state and audit writes succeed; otherwise rollback. Release/invalidate connection safely.
9. A retry obtains a fresh transaction and follows the ticket policy again; never assume transaction-local state survives retries, savepoints or pool reuse.

This design is not a decision to use a particular broker product, signing algorithm or key custody provider. Those are unresolved governance and security decisions.

### 5.2 Helper and router contract

- Request handlers receive a narrow UoW/session protocol, not a raw shared Engine.
- Router factories do not open connections or own transactions.
- Helpers may receive a Session/Connection/UoW but never create a hidden Engine/session/connection.
- One component owns commit/rollback. Lower-level helpers never commit independently.
- Audit and immutable receipt writes are atomic with the state transition unless a separately approved transactional-outbox design is adopted.
- Read-only requests install context too.
- Forest statutory authority, jurisdiction, unit grants, reviewer grants and device grants remain distinct from tenant RLS. RLS does not decide statutory approval.
- AI tools remain advisory and cannot mint tickets, change roles, approve statutory applicability, dispatch real operations or verify their own outputs.

### 5.3 Separate principal matrix

| Principal class | Purpose | Must not be able to |
|---|---|---|
| HTTP runtime | Ticketed tenant/domain request work | Own schema, alter roles/policies, sign tickets, bypass RLS, migrate schema |
| Context broker | Resolve authoritative identity and issue narrow DB-audience tickets | Execute arbitrary tenant business SQL or grant statutory authority |
| DB ticket verifier | Verify issuer/audience/time/epoch/replay and bind transaction context | Issue tickets or act as a human/business principal |
| Migration | Apply reviewed schema changes | Serve user traffic or inherit tenant request context |
| Readiness/health | Minimal health/schema status | Read tenant business data or mutate tenant records |
| Operator CLI | Explicitly approved reconciliation/maintenance | Reuse web ticket; broaden scope or mutate without approval/receipt |
| Auditor/verifier | Narrow read/verify scope | Mutate evidence or impersonate an operational actor |
| Edge/device | Authenticate a device and submit bounded telemetry | Establish human identity or statutory/operational authority |
| MQTT | Broker/topic transport | Grant database tenant access |
| S3/object store | Object-specific read/write with bucket/prefix constraints | Treat DB ticket as object credential |
| AI provider | Receive only purpose-approved minimized inputs | Access DB directly or exercise statutory/operational actions |
| DBA/break-glass | Controlled recovery and administration | Routine tenant business operations; all use must be time-bounded and audited |

All credentials, role attributes, owners, key custody and positive grants remain unapproved/unverified.

## 6. Decisions still required before implementation

These are not safe to guess in code. Each needs a recorded owner, independent reviewer and approval:

| Decision ID | Decision to freeze | Minimum acceptance evidence | Status |
|---|---|---|---|
| P0-DEC-001 | Identity authority and broker ownership: which institution/service is authoritative for account, domain, membership and epoch; who operates the broker. | Approved trust model, ownership/RACI, threat model, availability and incident model. | OPEN |
| P0-DEC-002 | Signing and verifier key custody, rotation, revocation, backup and emergency compromise procedure. | Key-management architecture; custody separation; rotation/revocation drills; no web-runtime signing rights. | OPEN |
| P0-DEC-003 | Versioned ticket schema: issuer, DB audience, subject, org/domain, epoch, issued/expiry, key ID, unique ID, approved purpose/action claims. | Schema and canonicalization spec; clock-skew and max lifetime; claim minimization; test vectors. | OPEN |
| P0-DEC-004 | Replay model: one-use versus transaction-bound ticket; nonce storage; installer retry semantics; atomicity. | Replay threat analysis and verifier state machine; concurrency/retry test plan. | OPEN |
| P0-DEC-005 | Revocation serialization: how account/authority epoch changes race with in-flight transactions. | Defined revocation SLA; locking/serialization protocol; stale-epoch negative tests. | OPEN |
| P0-DEC-006 | Database verifier architecture: private context relation, binding to PID/transaction ID/login role, SECURITY DEFINER owner and fixed search_path. | SQL design, function ACL/ownership, dynamic SQL policy, bypass analysis, independent DB security review. | OPEN |
| P0-DEC-007 | Runtime/migration/readiness/operator/auditor/DBA role and schema ownership matrix. | Object-by-object positive grants, default privileges, no runtime owner/SUPERUSER/BYPASSRLS proof. | OPEN |
| P0-DEC-008 | Tenant and domain object classification, including shared/global, nullable-org, polymorphic and cross-party records. | Complete table/view/sequence/function/trigger/partition matrix with read/write/action and legitimate sharing rules. | OPEN |
| P0-DEC-009 | Pool/proxy compatibility, isolation, savepoints, nested transactions, cancellation, retries, connection invalidation/reset and read replicas. | Approved SQLAlchemy lifecycle; proxy mode compatibility; failure matrix and disposable acceptance plan. | OPEN |
| P0-DEC-010 | Evidence DB/S3 consistency, object key naming, workload identity, idempotency, orphan/stale pending recovery, retention and legal hold. | DB/object state machine; IAM/prefix policy; recovery controls; audit and records-owner approval. | OPEN |
| P0-DEC-011 | CLI and non-HTTP principal policy, including operator dual control and future worker/scheduler behavior. | Execution-class RACI; command receipt; scope/approval model; no ambient web credential. | OPEN |
| P0-DEC-012 | Export, bulk, COPY, stream, WebSocket, read replica and long-running job semantics. | Full language/repository inventory; bounded artifact policy; separate long-job identity and revocation model. | OPEN |
| P0-DEC-013 | Qualification and release separation: disposable test identities/DB versus staging/production identity, credentials and data. | Isolated qualification architecture; signed evidence provenance; explicit independent release gates. | OPEN |

## 7. Required object-level database matrix

No blanket RLS migration should be designed or applied. First classify every object. The matrix must include:
- tables, partitioned parents/children, views/materialized views, sequences, functions, procedures, triggers, schemas and extensions;
- owner, owner role attributes, runtime/migration/verifier/operator/auditor grants and default privileges;
- organization/domain/unit/jurisdiction keys, nullable/shared semantics and cross-organization reviewer/handover exceptions;
- SELECT/INSERT/UPDATE/DELETE paths, actor/action predicates and service-only writes;
- RLS enabled/forced status and each policy's command, role and predicate;
- trigger/function owner, SECURITY INVOKER/DEFINER, fixed search_path, dynamic SQL, EXECUTE grants and mutation side effects;
- ORM metadata, migration DDL and runtime query crosswalk;
- evidence-object bucket/key/prefix mapping and external custody controls.

The existing database object-level security specification is a design baseline. It is not a completed object matrix and not live catalog evidence.

## 8. Prioritized closure plan

### Work package P0-A — source inventory completion (documentation/static inspection only)
- Reconcile all API route modules and router factories against `main.py` registration conditions.
- Enumerate every SQLAlchemy Engine/Session/Connection, direct DBAPI/driver, transaction/commit/rollback, raw SQL and ORM writer call site.
- Map imports/callers for helpers and distinguish route-owned UoW from caller-owned connection functions.
- Enumerate process entrypoints across Python, JS/TS, shell, Docker/Compose, YAML workflows and tracked deployment manifests.
- Enumerate exports, file responses, streams, WebSockets, COPY/bulk loaders, replicas and scheduled/external process definitions.
- Mark every item with path/line, execution class, read/write effect, principal, tenant scope, transaction owner, external side effect and confidence.
- Do not claim repository-wide absence where external configuration or dynamic loading is inaccessible.

**Exit:** reproducible source inventory with coverage limitations, all known unknowns and no unresolved unclassified protected SQL entrypoint.

### Work package P0-B — trusted context and UoW design decisions
- Resolve P0-DEC-001 through P0-DEC-009.
- Freeze a versioned request UoW interface and ticket state machine.
- Specify connection-pool/proxy compatibility, request cancellation, rollback and retry.
- Map every route dependency to a single UoW lifecycle and ensure all protected SQL uses it.
- Preserve separate principal classes for migration, readiness, operator, auditor, edge, S3, MQTT and AI.

**Exit:** reviewed ADR and executable acceptance specification; no implementation implied.

### Work package P0-C — database object and authority policy design
- Complete P0-DEC-007/008 and object-level matrix.
- Reconcile migrations, ORM metadata, hand-authored DDL, triggers/functions and application SQL.
- Define Forest effective-dated appointment/delegation, jurisdiction and revocation contract with competent institutional owner.
- Keep statutory approval and device activation unavailable to ordinary application roles.

**Exit:** complete object classification and independently reviewed role/RLS/function ownership proposal; no migration applied.

### Work package P0-D — evidence and external side-effect design
- Complete P0-DEC-010/011/012.
- Define object upload/finalization/reconciliation state machine, S3 workload identity and retention/legal-hold controls.
- Freeze CLI dual-control and immutable operator receipts.
- Bound exports and define long-running artifact jobs.

**Exit:** separate DB and object-store trust contracts and complete side-effect map.

### Work package P0-E — validation plan (not authorized in this tranche)
- Define disposable PostgreSQL/PostGIS fixtures and distinct runtime/migration/verifier/operator principals.
- Prepare positive/negative tests for tenant/domain isolation, missing/expired/replayed tickets, stale epochs, pool reuse, savepoints, rollback, concurrency, retries, cancellation, read-only routes, direct SQL and object access.
- Include all route families and non-HTTP execution classes.
- Only execute after explicit authorization for tests/builds/migrations/catalog queries/probes.

**Exit:** approved test plan first; execution requires separate explicit approval. A passing disposable qualification is not institutional or production approval.

## 9. Source-level acceptance checklist

| Check | Required state | Current disposition |
|---|---|---|
| One canonical mission and independent domain boundary | Approved and consistent | Mission documented; ongoing governance/change control needed |
| Request UoW contract | One session/connection/transaction per protected HTTP request | Proposed only |
| Ticket issuer/broker and key custody | Approved and independently controlled | Open |
| Ticket verifier and transaction binding | Database-verifiable, fail-closed, no caller-controlled context | Not implemented |
| Runtime role | Non-owner, non-superuser, no BYPASSRLS, minimum grants | Not established |
| RLS/object matrix | Every object classified; per-table policies reviewed | Source review found no migration-defined RLS; complete matrix open |
| Forest identity and authority | Current institutional identity, appointment/delegation, jurisdiction and revocation | Application role model exists; institutional authority not established |
| Evidence custody | DB and S3 paths separately authorized and reconcilable | Partial source workflow; custody policy not accepted |
| Non-HTTP processes | Every process has explicit principal and purpose | Partial; operator/edge/AI/MQTT/storage remain separate designs |
| Export/stream/bulk | Complete inventory and bounded artifact contract | Partial; absence not established repository-wide |
| Dynamic entrypoint/source coverage | Reproducible complete inventory | Not established; helper is heuristic and partial |
| Runtime validation | Explicitly authorized and evidenced | Not authorized / not performed |
| Production release | Independent security, institutional and operational acceptance | HOLD / NO-GO |

## 10. Explicit next action and approval boundary

The next engineering action is **P0-A source inventory completion**, followed by decision workshops/review for P0-B through P0-D. Do not start implementing a broker, ticket verifier, RLS policies, new roles, migrations, request dependency, S3 IAM or authority records until the relevant decisions and explicit approval exist.

This document does not approve tests, builds, typechecks, CI, migrations, DB/catalog queries, API/browser probes, object-store operations, MQTT/network access, identity provisioning, procurement, device activation, staging, production or field activity.

## 11. Final status

- P0 architecture baseline: reconciled from existing design and source-review artifacts.
- Request UoW: **PROPOSED ONLY**.
- Ticket issuer/broker/key custody: **OPEN**.
- Database verifier/RLS/runtime role: **NOT IMPLEMENTED / NOT ESTABLISHED**.
- Forest institutional authority: **BLOCKED ON COMPETENT EXTERNAL AUTHORITY**.
- Evidence DB/S3 custody: **PARTIAL / NOT ACCEPTED**.
- Source-wide execution inventory: **PARTIAL; P0-A REMAINS OPEN**.
- Runtime validation: **NOT AUTHORIZED / NOT PERFORMED**.
- Implementation: **NOT AUTHORIZED**.
- PR #3: keep open, draft and unmerged.
- **Overall: P0_TRUST_FOUNDATION_DESIGN_RECONCILED — SOURCE_INVENTORY_PARTIAL — DECISIONS_OPEN — IMPLEMENTATION_NOT_AUTHORIZED — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD.**
