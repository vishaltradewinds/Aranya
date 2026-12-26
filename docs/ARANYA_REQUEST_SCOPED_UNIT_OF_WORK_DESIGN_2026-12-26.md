# ARANYA request-scoped unit-of-work and principal boundary design

Date: 26 December 2026  
Design status: **PROPOSED — NOT IMPLEMENTED — BROKER/KEY CUSTODY UNAPPROVED — VALIDATION NOT AUTHORIZED**  
Applies to: Commercial API, Forest API, internal writers, worker/CLI and device-ingestion execution classes.

## 1. Decision sought

Adopt one request-scoped SQLAlchemy unit of work (UoW) for each authenticated HTTP request that touches tenant-protected PostgreSQL objects. The UoW owns one session, one checked-out connection and one explicit transaction. A broker-issued, database-audience tenant-context ticket must be installed on that exact connection before the first protected SQL statement. Authentication, current identity/epoch, tenant/domain, action grant and row/resource authorization are distinct checks; successful authentication alone grants no object access.

This is a design proposal only. No dependency, middleware, ticket issuer, database function, RLS policy, role, migration or runtime change is included in this commit.

## 2. Non-negotiable invariants

1. **One connection / one transaction:** every protected query and write in a request uses the UoW's exact connection and transaction. No hidden `SessionLocal()`, `engine.connect()`, `engine.begin()`, raw driver connection or second session may be opened by a route dependency or helper.
2. **Ticket before protected SQL:** the database context installer runs before any protected tenant-table read/write. A transaction cannot start protected work with an absent, invalid, expired, replayed or mismatched ticket.
3. **No caller-controlled tenant context:** no `SET app.tenant_id`, custom GUC, request header, JWT claim or arbitrary SQL parameter is accepted as proof of tenant context. Context is verified cryptographically and bound server-side to backend PID, transaction ID and runtime login role.
4. **Context is not permission:** RLS establishes tenant visibility/isolation. Separate action, row, unit, reviewer, delegation, statutory and object grants remain mandatory and are rechecked in the same transaction.
5. **Least privilege:** web runtime has no ownership, superuser, `BYPASSRLS`, migration, broker signing or verifier-key custody rights. The verifier owner is non-login; secrets and context rows are inaccessible to runtime except through narrow verifier functions.
6. **Fail closed:** missing or unknown object classification, ticket claim, key, principal, audience, domain, grant, epoch, function ACL or transaction binding blocks access.
7. **No ambient context:** no process-global, thread-local, async-task-local or pooled-connection tenant state. Context expires with transaction end and is reset before pool reuse.
8. **Separate principals:** migrations, readiness, DBA/break-glass, auditor, workers, operator CLI, S3, MQTT and AI-provider egress each have independent credentials, audience/purpose and policy. A web request ticket is never reused for them.

## 3. Proposed HTTP request lifecycle

The following is a conceptual sequence, not code:

1. Parse bearer credentials and verify upstream signature/issuer/audience/expiry using the approved identity provider. This step establishes a candidate subject, not a trusted database tenant.
2. The trusted identity/context broker resolves the current canonical account, organization, domain and identity epoch from authoritative identity storage, and applies account lifecycle/revocation rules.
3. Broker issues a short-lived signed ticket for a specific database audience and domain. Ticket schema must be frozen and versioned; include issuer, audience, subject, organization, domain, epoch, issue/expiry, key ID, unique ticket ID and any explicitly approved purpose/action scope. Do not put broad mutable role or unbounded grants in the ticket.
4. Request UoW acquires one pooled DB connection and begins an explicit transaction.
5. On the exact connection, call the narrow database verifier/installer with the opaque ticket. Database verifies issuer/audience/domain/time/key/signature, replay policy, current identity/epoch and expected runtime login role; it binds verified context to backend PID + current transaction ID + role in private storage.
6. All protected ORM and raw SQL execute through this session/connection. Resource/action/unit/reviewer grants are checked in the same transaction. Helpers accept the UoW/session/connection explicitly and never open their own connection.
7. Commit only after all writes and audit receipts succeed; otherwise rollback. On commit/rollback, context becomes unusable; pooled connection reset is defense in depth, not the primary isolation mechanism.
8. Release connection. Any retry obtains a fresh transaction and reinstalls a fresh or still-valid ticket under broker policy; never assume transaction-local state survives retry/savepoint/pool checkout.

### SQLAlchemy integration shape

Target API is a dependency/context manager that owns the complete lifecycle, conceptually:

```python
with SessionLocal() as session:
    with session.begin():
        connection = session.connection()
        install_verified_context(connection, opaque_ticket)
        yield RequestUnitOfWork(session=session, principal=verified_claim)
```

This snippet is explanatory pseudocode only. FastAPI generator dependency semantics, cancellation/exception handling and broker latency must be designed carefully before implementation. In particular, the broker must not issue a ticket based solely on client-supplied organization/role claims. No protected SQL may run before installation. The final API should not expose a raw `Engine` to request handlers.

## 4. Dependency and module refactor contract

### Authentication and identity

- Split candidate bearer authentication from database authorization. Token parsing returns an immutable candidate identity only.
- Remove the current pattern where `current_forest_principal` opens a short-lived `SessionLocal()`, resolves identity, closes it, and lets the route later open another connection.
- Remove the commercial `active_commercial_principal` separate `engine.connect()` identity check as a standalone authorization boundary.
- Broker issuance/current identity resolution is a distinct trusted service boundary; DB verifier independently rejects stale epoch or inactive principal within the protected transaction.
- A request dependency must create exactly one UoW and make it available to all dependent authorization functions and route handlers. Dependency caching/order must be explicitly verified in tests later; do not assume it.

### Commercial APIs

- Migrate `main.py` lot/evidence/audit handlers, `network_api.py`, `journey_api.py`, `work_api.py`, `transaction_api.py` and `evidence_objects_api.py` to receive the same UoW.
- Replace route-local `SessionLocal()` with the UoW session; pass that session to `commercial_task_evidence`, `commercial_receipt_read`, `commercial_work_authority`, packet/manifest and other helpers.
- Existing same-session `assert_current_commercial_identity(db.connection(), ...)` checks are useful application checks but do not replace DB ticket installation or RLS.
- Restricted `commercial_transition_runtime.py` currently creates a separate `NullPool` engine under fixed synthetic lab actor bindings. Keep it a non-production qualification adapter; production writer architecture must be independently designed and must not promote fixture actor/password mapping into a broker.

### Forest APIs

- Replace router factories that accept a raw shared `Engine` with request-scoped UoW dependencies.
- Apply the same dependency to context, observation, signed intake, review, incident, response, closure, recovery, lifecycle, dossier/review, ASU, device provisioning, gateway diagnostics/workspace, device health, measurement, equipment and spatial workspace/assessment.
- Read-only routes must install context too. Do not treat `engine.connect()` as exempt from tenant isolation.
- Keep exact Forest unit/context grants and statutory approval authority separate from tenant RLS. An ASU membership, device key, review grant or dossier receipt is not statutory jurisdiction or approval.

### Internal helper contract

- Helpers may accept `Session`, `Connection` or a narrow UoW protocol, but must not create engines/sessions/connections.
- A helper called within a request inherits the UoW; it must not commit independently unless explicitly designated as the transaction owner.
- Transaction ownership is singular. Lower-level helpers never commit/rollback the request transaction.
- Audit and immutable receipt writes occur in the same transaction as the protected state transition, unless a separately documented outbox pattern is approved.

## 5. Non-HTTP execution contracts

| Execution class | Required principal / transaction contract |
|---|---|
| Advisory task lifecycle | Not an autonomous queue today; caller supplies a connection and owns transaction. Preserve this explicit contract, require a ticketed UoW when called from protected API, and a separate service principal if later scheduled. |
| Advisory verifier subprocess | `advisory_verify_worker.py` is a bounded pure stdin/stdout verifier invoked by `advisory_ledger.py` with `env={}`, timeout and output cap. It receives no DB/JWT/network credentials and is not a tenant principal. Parent transaction remains responsible for ticket and writes. A subprocess boundary is not an OS sandbox. |
| Commercial/lifecycle verifier workers | Standalone bounded documentary/synthetic chain validators with no DB/network/application credentials in inspected source. Treat as pure verifier processes, not trusted authority, identity broker or autonomous worker. Parent must authenticate and persist receipts inside its own ticketed transaction. |
| Evidence reconciliation CLI | Separate operator principal, explicit dry-run/apply, narrow object and DB scope, immutable command receipt and dual-control for mutation. Fresh ticket/transaction per run or bounded batch; never reuse HTTP ticket. S3 IAM remains separate. |
| Schema inventory, DB security and PostGIS probes | Separate disposable qualification principal and isolated DB. Never run against production or use web runtime credentials. Catalog access is evidence collection, not tenant API authorization. |
| Alembic | Dedicated migration owner/credential, invoked only by approved release process. Not a tenant ticket and never the web runtime role. Current `env.py` uses configured `DATABASE_URL`; live credential/role separation remains unknown. |
| Local edge outbox | `edge_outbox.py` is a SQLite local synthetic delivery cache with its own explicit `BEGIN IMMEDIATE` transaction. It is not canonical server state or PostgreSQL tenant context. Protect local file permissions, device identity, queue integrity and replay; do not treat its local transaction as server authorization. |
| MQTT runtime/bridge | Optional Paho TLS private-lab transport with configured broker credentials and bounded request/receipt flow. Separate broker principal, per-topic ACL and TLS trust. No physical activation claim. Canonical HTTP intake remains authoritative. |
| Virtual edge sender | Signs bounded synthetic frames and sends to canonical HTTP intake. Device signature/key authorization is separate from the human/API DB ticket; server must bind device key, organization, unit, set and replay/sequence state in its own ticketed transaction. |
| S3/object storage | Separate workload identity and bucket/key-prefix policy. Each DB phase in upload/finalization/reconciliation uses its own ticketed transaction; object storage is not part of PostgreSQL transaction. |
| AI gateway/provider | Separate local model/provider process identity, endpoint allowlist, data minimization and tenant-purpose boundary. No DB ticket grants model-provider access. |
| Exports/streams/COPY/WebSockets | Complete source inventory remains open. Prefer bounded ticketed read transaction that materializes an authorized immutable artifact, then stream artifact outside DB transaction. Define separate explicit contracts for bulk/COPY, replicas and long-running jobs. |

## 6. Transaction and failure semantics to specify

Before code, freeze decisions for:
- ticket maximum lifetime, clock skew, unique ticket replay semantics and key rotation/revocation;
- whether ticket is one-use or transaction-bound by DB verifier; if installer retries, how idempotency works;
- DB verifier's atomic binding of PID, transaction ID and role; behavior on nested transactions/savepoints;
- transaction isolation and how identity epoch/revocation is serialized against concurrent writes;
- FastAPI cancellation, client disconnect, exception, commit failure, deadlock and retry semantics;
- pool reset, connection invalidation and proxy/transaction-pooling compatibility;
- read-only transactions and replica behavior;
- async jobs, scheduled tasks, long-running exports, batch size and ticket renewal;
- broker/verifier outage and emergency break-glass process;
- SECURITY DEFINER ownership, fixed search_path, execute ACL, dynamic SQL prohibition and secret custody;
- audit log of ticket ID/digest without logging bearer token, signature or sensitive claims.

## 7. Implementation gates

No implementation begins until all gates are explicitly approved:
1. Broker owner, independent operation, signing-key custody and verifier-key custody.
2. Versioned ticket schema, audience/domain/purpose model and revocation semantics.
3. Complete protected-object inventory and role/object/action policy matrix, including functions, sequences, views, partitions, extensions, storage and shared/polymorphic rows.
4. Approved least-privilege runtime, verifier, broker, migration, operator, auditor and DBA role model.
5. Exact transaction-pooling/proxy and SQLAlchemy lifecycle design.
6. Disposable PostgreSQL 16 qualification plan with positive, negative, replay, stale epoch, cross-tenant, pool-reuse, savepoint, rollback, retry, worker and operator tests.
7. Explicit user authorization to implement and separately authorize validation. Production remains HOLD until independent evidence and governance acceptance.

## 8. Status

REQUEST_UOW_DESIGN_PROPOSED — NO_APPLICATION_IMPLEMENTATION — NO_TICKET_ISSUER — NO_DATABASE_VERIFIER_OR_RLS — EXECUTION_CLASS_PRINCIPALS_UNAPPROVED — SOURCE_INVENTORY_PARTIAL — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD
