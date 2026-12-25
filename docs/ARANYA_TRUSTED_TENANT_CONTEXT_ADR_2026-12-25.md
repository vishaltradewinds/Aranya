# ARANYA trusted tenant-context architecture decision record

Date: 25 December 2026  
Repository: vishaltradewinds/Aranya  
Branch/PR: cto/spatial-postgis-qualification / #3  
Status: **PROPOSED TARGET — NOT IMPLEMENTED — SECURITY REVIEW REQUIRED**

## 1. Decision

Adopt a **broker-issued, short-lived, database-verified context ticket, installed only inside the application's explicit database transaction** as the preferred target for a shared PostgreSQL runtime role.

The application request process must not possess the ticket-signing key. A separately governed identity/context broker validates the upstream identity token, resolves the current canonical account and identity epoch, and issues a narrowly scoped ticket for the database audience. PostgreSQL verifies the ticket using a private verification secret unavailable to the application runtime role, then records the verified subject in a private transaction-context relation. RLS helper functions consult that private relation and re-check current account/epoch state and current action grants.

This is a target architecture, not a claim that the current repository or deployment has this broker, ticket format, private relation, or RLS.

## 2. Trust boundaries and data flow

1. **Identity issuer:** signs the user's short-lived managed identity token. Its private signing key is outside the application process. Existing managed Forest token code already uses EdDSA verification and a fixed trust snapshot; the database ticket is a separate audience and credential, not a reuse of the API token.
2. **Context broker:** independently verifies issuer, audience, expiry, domain and exact claims; resolves the user, organization, active state and current identity epoch against canonical identity records; refuses ambiguity, stale epoch, inactive account, missing proof, or unavailable authority source. It signs a DB-audience ticket containing issuer, audience, subject, organization, domain, epoch, issued-at, expiry, key ID and unique ticket ID. It does not issue statutory permissions or broaden unit/action grants.
3. **Application runtime:** receives the ticket for the authenticated request but does not hold the signing/verification secret, cannot access private context tables, cannot assume privileged roles, and cannot set tenant authority through a GUC. A stolen ticket can represent only its signed subject/org/domain/epoch until expiry; it cannot be edited to another tenant.
4. **PostgreSQL runtime role:** begins a transaction and calls one narrowly exposed context-install function with the ticket. A fixed SECURITY DEFINER verifier checks the MAC, audience, issuer, key ID, time window, claim types and database-side current identity/epoch. It inserts the verified context into a private relation keyed by backend PID, transaction ID and runtime login role. It returns only success/failure and a non-sensitive context identifier.
5. **RLS policy helpers:** read the private relation through fixed-search-path, non-user-writable functions; require the current backend PID, current transaction ID, expected session_user, unexpired ticket and still-current identity/epoch. Policies then derive row ownership from canonical relational parents and independently evaluate current action/context/reviewer grants. Tenant context is not itself permission.
6. **Transaction completion:** COMMIT/ROLLBACK ends the transaction binding. A subsequent transaction on the same pooled connection has a different transaction ID and receives no context until a new ticket is installed. Stale context rows are inert and may be removed by a separately privileged maintenance process.

## 3. Ticket and database verifier contract

Proposed ticket claims (exact schema to be frozen before implementation):
- iss, aud, kid, jti
- sub, org, domain, epoch
- iat, exp

Requirements:
- Short lifetime, proposed maximum 60 seconds; no refresh token, wildcard tenant, list of organizations, role wildcard, unit wildcard or statutory approval claim.
- MAC covers the exact encoded payload bytes; no parse-and-reserialize ambiguity. The verifier rejects duplicate JSON keys, unknown claims, wrong types, non-canonical base64url, unsupported algorithms, unknown key IDs, oversized tokens, invalid lifetime, future issue time and expired ticket.
- Separate keys per environment and audience. Rotation supports a bounded overlap with explicit key IDs. Key material is provisioned out of band and never placed in application environment/configuration.
- PostgreSQL verifier key is stored in a private schema/table readable only by the no-login verifier owner; application runtime has no SELECT/UPDATE/DDL access. Context broker has no general database credential.
- The verifier function uses a fixed search_path, schema-qualified objects, no dynamic SQL, strict argument validation, a non-login owner, explicit EXECUTE grants only to the runtime role, and PUBLIC EXECUTE revoked. Function ownership, ACL and extension dependency must be catalog-verified before use.
- pgcrypto HMAC is a candidate implementation primitive only; extension availability, supported algorithms, key custody, constant-time comparison and deployment compatibility require explicit review. No extension or function is added by this ADR.
- The verifier does not trust current_setting('app.tenant_id'), arbitrary custom GUCs, request headers, JWT claims supplied without MAC verification, or caller-supplied role/unit/action.

## 4. Transaction and connection-pool contract

Every protected request follows one indivisible sequence:
1. Acquire a connection from the approved pool.
2. Explicitly begin a transaction before any protected read/write.
3. Install the context ticket through the verifier function on that same connection and transaction.
4. Perform all protected SQL on that same connection/transaction; do not open a second connection inside the request scope.
5. Commit on success; rollback on any exception, cancellation or failed authorization.
6. Return the connection only after transaction completion and driver reset. No context may be stored in process-global, thread-local, async-task-global or connection-object state.

Additional requirements:
- SQLAlchemy dependency/session lifecycle must make transaction scope explicit; implicit autocommit and route-level independent engine.connect() calls must not bypass the context boundary.
- A retry after a connection failure must acquire a fresh transaction and reinstall a fresh ticket; never assume prior context survived.
- Savepoint rollback must remove a context installation made after that savepoint. A full rollback must always remove the installation.
- Transaction-pooling proxies are acceptable only if backend PID and transaction ID remain stable for the complete transaction. Session-pooling assumptions must not be silently imported.
- Background jobs, schedulers, migration commands, exports, streaming responses, COPY, bulk operations and read replicas require separate explicit context/role contracts; they must not inherit a web request's context.
- Long-running transactions fail closed after ticket expiry. The application must split work into bounded transactions rather than silently extend authority.

## 5. Alternatives considered

| Option | Decision | Reason |
|---|---|---|
| Caller-settable SET app.tenant_id / custom GUC | Reject | Ordinary runtime SQL can forge it; connection reset alone does not make it an authority source. |
| Trust API JWT claims directly in RLS | Reject | PostgreSQL does not natively validate the existing EdDSA JWT contract; passing decoded claims lets a compromised app assert identity. |
| Application-held HMAC key shared with PostgreSQL | Reject | Application compromise would permit minting arbitrary tenant tickets. |
| Per-tenant PostgreSQL login roles | Not selected as default | Strong isolation when identity-to-role mapping and pooling are rigorously managed, but high role/credential lifecycle cost and poor fit for many users/tenants; may be a dedicated high-assurance option. |
| One database connection proxy that owns all SQL execution | Strongest isolation, future alternative | Keeps credentials and context entirely outside app, but requires a substantial data-access architecture change and can become a broad privileged SQL proxy. |
| Broker ticket + private DB verifier + transaction binding | Preferred target | Preserves a shared least-privilege runtime role while making tenant claims unforgeable by that role and binding authority to one transaction. Still requires independent security review and cannot defend against database superuser/host compromise. |

## 6. Threat model and controls

| Threat | Required control | Residual risk / acceptance condition |
|---|---|---|
| Caller changes org, sub, domain or epoch | MAC verified in PostgreSQL; exact ticket audience and claims | Broker/key compromise remains high impact. |
| Application process compromised | No signing key, no private context-table access, no role escalation; short-lived subject-bound tickets | Attacker can use tickets it can steal while valid and act as that subject within its grants; minimize ticket exposure and lifetime. |
| Replay of a valid ticket | Short expiry, unique jti, transaction binding, optional replay ledger/rate controls | A replay within validity can re-establish the same subject context unless one-time consumption is separately made atomic and durable; replay does not permit changing claims. |
| Pool connection reused across tenants | PID + transaction-ID + runtime-role binding; explicit begin/commit/rollback; no GUC authority | Must be proven with actual pool/proxy topology, including cancellation and retry paths. |
| Stale membership or revoked identity | Re-check canonical active state and identity epoch in the database policy helper for each statement or equivalent transaction-consistent mechanism | Isolation level and revocation latency must be documented; do not claim instantaneous revocation without proof. |
| Stale action/unit/reviewer grant | Query exact current grant in policy/action predicate, including validity, actor, tenant, unit, action and revocation | Each grant family needs its own schema and policy crosswalk. |
| Context ticket copied to another tenant | Signed claims cannot be edited; policies require exact row owner and current grant | Same-subject ticket theft remains possible until expiry. |
| Direct SQL / ORM bypass | All runtime SQL uses non-owner role subject to FORCE RLS; deny unknown objects and direct table access lacking policy | Superuser, object owner and BYPASSRLS remain trusted administrative boundaries. |
| SECURITY DEFINER abuse | No-login owner, fixed search_path, qualified names, minimal body, revoked PUBLIC, explicit EXECUTE ACL, reviewed owner | Function source and live catalog parity must be independently verified. |
| Transaction rollback / nested work | Context row inserted transactionally; rollback removes it; nested/savepoint semantics specified | Must test savepoint, cancellation, deadlock, retry and driver behavior in disposable PG16 only after authorization. |
| Async/background job or read replica | Separate service identity and explicit ticket audience/purpose; no inherited request context | Each execution class needs independent design and audit trail. |
| DB owner/superuser or host compromise | Separate migration owner, runtime, broker, DBA/break-glass and auditor principals; key custody and audit | Out of scope for RLS to defend against a fully privileged DBA/host attacker; require organizational controls and external audit. |
| Cross-tenant reviewer grant abused | Exact resource, reviewer subject/org, purpose, action, validity and version; only narrow columns/rows | Never infer general tenant membership from a reviewer exception. |
| Statutory authority inferred from role/unit | Separate statutory authority instrument and approval workflow; explicit deny until independently verified | A valid login, Forest role, ASU set or unit grant is not statutory delegation. |

## 7. Mandatory role and object ownership model

- aranya_migration_owner: NOLOGIN, owns schema objects and runs reviewed migrations only through a separately authenticated migration principal. Never used by application traffic.
- aranya_runtime: LOGIN or equivalent service credential, non-owner, NOSUPERUSER, NOBYPASSRLS, no schema CREATE, no membership enabling SET ROLE to privileged roles; only required table DML and verifier EXECUTE.
- aranya_context_verifier: NOLOGIN, owns only verifier/context objects and required private key material; no broad table ownership and no application login.
- aranya_context_broker: external workload identity; holds ticket signing key but no general PostgreSQL credential. If a database connection is later required, it receives only a separate constrained broker role and reviewed API.
- aranya_platform_dba: separately authenticated break-glass administration, time-bounded and audited; never used by runtime.
- aranya_auditor: read-only, explicitly scoped views/exports; no direct unrestricted access to identity secrets or tenant payloads.

All roles, memberships, default privileges, schema ownership, table/sequence/function/view/partition ACLs and PUBLIC grants must be enumerated from the live catalog. This ADR does not assert these roles exist.

## 8. Fail-closed behavior

Deny protected access if ticket missing, malformed, expired, wrong audience/domain, unknown key ID, invalid signature, duplicated claim, stale identity epoch, inactive user/organization, ambiguous canonical identity, missing unit/action/reviewer grant, transaction/PID mismatch, unexpected session_user, unavailable verifier/key, or unknown/unclassified object. Do not fall back to legacy HS256, caller-supplied GUC, app-side tenant filters alone, or unrestricted owner credentials.

## 9. Repository-specific gap and required refactor

The inspected managed identity path verifies EdDSA tokens against a configured trust snapshot and resolves a current identity through managed_identity_resolution.py. That resolver explicitly describes itself as a pre-request snapshot, not transaction-bound authorization. current_forest_principal resolves through SessionLocal; the Forest context route subsequently opens its own engine.connect() connection. The current path therefore does not yet bind identity verification and protected SQL to one database transaction. The existing commercial fallback HS256 path is application-secret based and is not suitable as a database trust anchor.

Before implementation, inventory and refactor all protected request paths so authentication, ticket acquisition, transaction start, context installation and all protected SQL use a coherent transaction boundary. Do not retrofit only the Forest context route or assume FastAPI dependency order alone guarantees connection reuse.

## 10. Acceptance gates before any executable change

A. **Architecture:** approve issuer/broker ownership, key custody, ticket schema, audience/domain separation, revocation semantics, pool/proxy topology and incident response.  
B. **Source inventory:** map every API, worker, CLI, migration, export, stream, direct writer, ORM session and raw SQL path to a principal and transaction contract.  
C. **Schema:** reconcile all tables, views, partitions, sequences, functions, triggers, schemas, extensions, object storage and special/shared/polymorphic objects to the existing 73-table matrix and actual migration graph.  
D. **Database:** on an authorized disposable PostgreSQL 16 clone only, inspect catalog ownership/ACL/RLS/policies and prove verifier/function properties; do not infer live production state from source.  
E. **Security tests:** after explicit authorization, test forged/altered/expired/replayed tickets, wrong audience/domain, stale/revoked epochs, pool reuse, cross-tenant reads/writes, USING/WITH CHECK, joins/subqueries/CTEs/RETURNING/COPY, savepoints, rollback, cancellation, retries, background work, views/partitions/functions and BYPASSRLS/owner controls.  
F. **Independent review:** threat model, code review, migration review, key-custody review and red-team sign-off before any staging or field activation proposal.  
G. **Release:** separate institutional approval, dual-control administrators, statutory authority evidence and operational readiness; this ADR cannot authorize release.

**Decision state:** TRUSTED_CONTEXT_TARGET_PROPOSED — BROKER_AND_KEY_CUSTODY_UNAPPROVED — TRANSACTION_BINDING_NOT_IMPLEMENTED — RLS_NOT_IMPLEMENTED — LIVE_CATALOG_UNVERIFIED — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD
