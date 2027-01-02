# ARANYA Forest transaction-bound authorization — route and source closure

**Date:** 2027-01-02  
**Repository:** `vishaltradewinds/Aranya`  
**Status:** static source audit and implementation contract  
**Release posture:** PRODUCTION HOLD / NO-GO

## 1. Scope and result

This review answers a narrow question: which Forest Department API routes can currently change persisted Forest-domain state, and whether the current request identity, unit membership and action grant are revalidated in the same database transaction as that state change.

**Finding:** the current application registration exposes only Forest context read and synthetic observation routes under the general Forest feature flag. The wildfire review/incident/response/closure/recovery lifecycle, dossier, device, gateway, equipment and spatial routers are registered only when runtime environment is development/test and simulation is enabled. These simulation routes are not live departmental operations.

No production operational Forest state-changing workflow was established by this source review.

## 2. Route exposure and mutation map

| Router / capability | Registration condition | Persisted mutation | Authorization pattern | Status |
|---|---|---|---|---|
| `forest_context.make_forest_router` | `RUNTIME.forest_enabled` | None; context GET only | Managed Forest principal dependency; query checks active organization, unit, user, role and context grant | Read-only context, not a statutory action |
| `wildfire_observation.make_observation_router` | `RUNTIME.forest_enabled` | Synthetic observation POST | Explicit simulation flag, role action, observation grant + context grant + active unit/org/user; grant rows locked on PostgreSQL in same transaction as insert | Synthetic write only |
| Signed intake | Development/test + simulation | Synthetic signed observation intake | Separate synthetic signed-token profile | Lab only |
| Wildfire review | Development/test + simulation | Synthetic review decision | Reviewer role + review grant + context grant + source separation; transaction-bound | Lab only |
| Wildfire incident | Development/test + simulation | Synthetic incident row | Incident role + incident grant + context grant; source and independent review digest bound in transaction | Lab only |
| Wildfire response | Development/test + simulation | Synthetic assignment and execution | Action role + response/context grants; assignee/executor checks and source digest; transaction-bound | Lab only |
| Wildfire closure | Development/test + simulation | Synthetic closure row | Closure role + closure/context grants; independent actor and recomputed execution digest; transaction-bound | Lab only |
| Wildfire recovery | Development/test + simulation | Synthetic recovery assessment | Recovery role + recovery/context grants; independent closure and digest check; transaction-bound | Lab only |
| Wildfire lifecycle | Development/test + simulation | None; projection GET | Rechecks executor context and action grants in transaction | Lab projection only |
| Dossier / dossier review | Development/test + simulation | Synthetic dossier and review artifacts | Separate simulation-specific modules and grants | Lab only |
| Device / gateway / measurement / equipment | Development/test + simulation | Synthetic provisioning, diagnostics, health or measurement artifacts | Action roles and specialized grants; not physical activation | Lab only |
| Spatial workspace / assessment | Development/test + simulation | Synthetic spatial workspace/assessment artifacts | Read/action roles and synthetic spatial context | Lab only |

The complete registration list is visible in `backend/app/main.py`. This table is not a substitute for a future whole-repository router/worker/script call graph.

## 3. Existing strengths

- Forest roles are default-deny in `forest_rbac.py`; legacy `ADMIN` does not gain Forest actions.
- `allowed()` gives Forest roles only `forest:context:read` in the general application permission map.
- Specialized wildfire actions require role permission and an explicit action-specific grant; role permission is documented as necessary, never sufficient.
- Observation POST checks the dedicated observation grant, context grant, active unit, active organization, active user and current DB role in the same transaction as the insert.
- PostgreSQL mutation paths use row locks for grant/context rows; SQLite lab paths request an immediate write transaction.
- Wildfire lifecycle records are explicitly synthetic and do not authorize physical response or establish ecological outcomes.
- The managed identity resolver loads current identity through the database; route-level database grants are then rechecked separately.

## 4. Remaining transaction-boundary gaps

### F-TXN-01 — identity resolution and mutation are separate transactions

`current_forest_principal` invokes the managed resolver through its own `SessionLocal` scope and closes it before the route handler opens its mutation transaction. The observation and synthetic mutation handlers recheck user active state, role, organization, unit and grants inside their own transaction, which mitigates many stale-membership cases. However, the architecture does not yet prove a single transaction-local identity epoch/session revocation check bound to the state transition.

**Required:** resolve canonical identity/session epoch inside the same transaction used for protected state changes, or provide a cryptographically bound identity assertion whose epoch/revocation state is locked and rechecked in that transaction. Do not reuse a dependency-created ORM session after it has closed.

### F-TXN-02 — authorization SQL is duplicated

Observation, review, incident, response, closure, recovery and lifecycle modules each carry similar but separately maintained SQL. This creates drift risk: future changes to organization type, active state, role, unit, grant, lock scope or isolation semantics may be applied inconsistently.

**Required:** a shared, narrowly scoped authorization primitive with:
- fixed allow-listed grant table identifiers (never caller-provided SQL identifiers);
- action-to-role default-deny check;
- current user/org/unit/context/grant predicates;
- PostgreSQL row-lock set and explicit SQLite lab behavior;
- caller-owned transaction (helper must never silently commit);
- no statutory authority implication;
- auditable denial semantics;
- tests proving revocation/approval races and lock behavior.

### F-TXN-03 — no institutional authority check exists

The current action grants are software permissions. They do not prove the actor has a valid departmental instrument or statutory delegation. The proposed authority contract is not yet backed by an approved legal/administrative taxonomy or an operational register.

**Required:** do not enable a real statutory action until the competent Department approves the authority instrument catalogue, action matrix, jurisdiction and revocation procedure. Evaluate authority within the same transaction as the protected decision.

### F-TXN-04 — worker and non-HTTP entry points are not fully mapped

This route review is not a complete review of workers, CLI commands, scripts, scheduled jobs, event consumers or direct database access. No claim is made that all non-HTTP state transitions share the same principal and UoW.

**Required:** complete an entrypoint-to-state-mutation inventory across backend app, workers, scripts, migrations, edge services, frontend server actions and database roles before declaring closure.

## 5. Canonical transaction contract

Every future protected Forest state transition must execute within one caller-owned transaction:

1. Begin transaction at the canonical service boundary.
2. Resolve or revalidate authenticated identity, issuer/session, user status and identity epoch.
3. Lock and verify organization membership, Forest unit, context grant and action-specific grant.
4. Evaluate action role (default deny) and resource/jurisdiction scope.
5. Evaluate current, verified institutional authority instrument and delegation chain where the action requires it.
6. Enforce separation of duties and source/evidence eligibility.
7. Lock the target aggregate and check expected version/state.
8. Apply state transition and append immutable audit/outbox event.
9. Commit once; rollback all state and audit/outbox changes on any failure.

The transaction must define lock ordering to avoid deadlocks. Revocation and approval must serialize against protected action execution. Any external side effect (object storage, messaging, device command) must be emitted through a transactional outbox and processed idempotently after commit; the external side effect is not part of the database transaction.

No authorization decision may be cached across a request boundary or treated as a reusable bearer capability.

## 6. Implementation sequencing

1. Introduce and qualify a shared Forest authorization primitive without changing live configuration.
2. Migrate the synthetic observation path first as a low-risk reference consumer.
3. Migrate each simulation router and lifecycle projection to the shared primitive.
4. Map workers/scripts and database permissions.
5. Design transaction-local managed identity/session revocation evaluation.
6. Add authority-instrument evaluation only after institutional/legal approval.
7. Freeze source, then request separate explicit validation authorization.

## 7. Validation gate

No tests, builds, typechecks, CI, migrations, database/catalog queries, API/browser probes, containers, scanners, external provider calls, identity provisioning, staging/production changes, merge or deployment are authorized by this document.

The current user instruction authorizes source engineering and documentation only. Validation must wait for engineering freeze and explicit authorization.

## 8. Disposition

- Current production Forest API surface: context read and simulation-bounded observation intake; no live departmental decision/write workflow demonstrated.
- Synthetic wildfire lifecycle: simulation-only.
- Existing DB rechecks and row locks: useful foundations, not proof of a canonical transaction-local identity/authority model.
- Shared UoW and authorization primitive: NOT IMPLEMENTED / NOT ACCEPTED.
- Institutional authority enforcement: NOT IMPLEMENTED / NOT ACCEPTED.
- Worker/script/database entrypoint closure: OPEN.
- Production: HOLD / NO-GO.


## 9. Source implementation added after audit

Commits `df2d37a86504cf8326ebba74bea92e41a8d95b12` and `f1b2f0d2cc9769eb7b3ccf34dc6c7bec812cc3d7` introduce `backend/app/forest_authorization.py` and migrate the synthetic observation history/submit routes to its `lock_forest_action_context` helper.

The helper uses a fixed allow-list of grant-table identifiers, default-deny action-to-role evaluation, and rechecks active user, organization type, Forest unit, context grant and action grant. PostgreSQL locks the authorization rows with `FOR SHARE`; SQLite behavior remains explicitly lab-only and caller-transaction-owned. The helper never commits and expressly does not establish statutory authority.

**Scope limitation:** this is the first migrated consumer, not completion of the shared UoW programme. Review/incident/response/closure/recovery and other simulation routers still have local authorization SQL. Managed identity/session resolution still occurs in a separate dependency session before the route transaction. Worker/CLI/script/database entrypoints remain unmapped. No tests or validation were run.


## 10. Second migration wave — synthetic wildfire lifecycle

The shared helper is now also used by the following simulation-only routes/projections:

- `wildfire_review.py`: review queue, reviewed-candidate projection and review decision all revalidate `wildfire:review` through the shared guard inside the route transaction.
- `wildfire_incident.py`: synthetic incident opening uses `wildfire:incident-open-test` through the shared guard.
- `wildfire_response.py`: synthetic response assignment uses `wildfire:response-assign-test`; execution continues to validate the active field assignee and assignment record inside its transaction.
- `wildfire_closure.py`: synthetic closure uses `wildfire:incident-close-test`.
- `wildfire_recovery.py`: synthetic recovery assessment uses `wildfire:recovery-assess-test`.
- `wildfire_lifecycle.py`: the projection now evaluates its open/assign/close/recovery action grants through the shared guard; its executor-context check remains separately scoped to the active assigned field officer.

The legacy per-router grant SQL was removed from review, incident, closure and recovery. The response assignment query was removed as well; its executor-context query remains because execution authority is the specific active assignment rather than a separate action-grant table.

**Remaining limitations:** the shared helper currently serializes membership/grant checks only for the grant-table-backed actions listed in its allow-list. It does not yet bind managed identity/session revocation state to this transaction, provide a generic actor-context guard for assignment execution, or implement statutory authority instruments. Dossier, device, gateway, spatial, measurement and equipment simulation routes are not yet migrated. Worker/CLI/script and database-role paths remain outside this route-focused pass. No tests, builds, typechecks or runtime validation were performed.


## 11. Transaction-local managed identity epoch revalidation

Source implementation now adds `lock_forest_identity(connection, principal)` to `backend/app/forest_authorization.py` and invokes it before action-role/grant checks in `lock_forest_action_context`.

For managed principals, the helper requires signed `identity_epoch` and `session_expires`, rejects expired sessions, then calls `resolve_current(..., lock=True)` using the exact same SQLAlchemy connection/transaction as the protected action. The locked resolver rechecks the current user, Forest Department organization, role, canonical identity epoch, latest enrollment/reactivation receipt and unrevoked/unexpired proof; PostgreSQL applies `FOR SHARE` locks to the identity-chain rows. This makes a concurrent epoch/proof revocation serialize against the protected action, subject to the database transaction isolation and all revocation writers using the same canonical rows.

The legacy principal path remains accepted only for `ARANYA_ENV=test` and `ARANYA_SIMULATION=true`; it has no managed epoch and is not an operational identity profile. SQLite lock semantics remain qualification-only and are not evidence of production concurrency safety.

**Residuals:** this is an identity-epoch/session-expiry revalidation, not a separate per-device/per-session revocation registry. Any future independent session revocation mechanism must be added to the same transaction and lock set. The proof validity timestamp is evaluated at the transaction query; very long-running actions must keep transaction duration bounded. Current row-lock behavior and all caller transaction boundaries remain unvalidated. No tests, builds, typechecks, CI or database operations were run.
