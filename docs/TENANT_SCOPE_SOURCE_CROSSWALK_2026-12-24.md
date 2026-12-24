# ARANYA tenant-scope source crosswalk — 24 December 2026

Status: source-derived engineering inventory; **not** a database RLS policy, migration, runtime audit, or production authorization claim.

## Classification rules

- **Organization-scoped (explicit):** row carries an organization identifier, or its current source query joins through an explicit organization-bound scope record.
- **Object-scoped (parent-derived):** row has no organization column but is reachable only through a parent object whose organization/owner scope is checked in source.
- **Global/shared registry:** intended to be shared across organizations; this still requires explicit read/write permission rules and does not imply unrestricted access.
- **Indirect/weakly scoped:** a source identifier or actor field exists but the table itself has no enforced organization FK/scope in the inspected ORM definition.
- **Unclassified:** the source evidence inspected is insufficient; do not expose cross-tenant reads or writes by assumption.

## Commercial and platform ORM catalog

| Table | Source-derived scope class | Evidence / unresolved issue |
|---|---|---|
| `organizations` | Global/shared registry | Organization root; row-level read/write authority still requires role policy. |
| `users` | Organization-scoped | Non-null FK `organization_id`; active identity is revalidated against user/org/role. |
| `lots` | Object-scoped via `commercial_lot_scope` | Lot row itself has producer_id but no organization FK; `scoped_lot` joins the explicit scope row and checks producer/owner. |
| `commercial_lot_scope` | Organization-scoped | Non-null organization_id and owner_id; primary key is lot_id. |
| `commercial_lot_review_grants` | Organization-scoped + object-scoped | Binds lot scope, reviewer user, reviewer organization; grant is inactive by default and authority_ref is required. |
| `lot_transitions` | Object-scoped | Child of lots by lot_id; must only be read/written after scoped lot resolution. |
| `evidence` | Indirect/weakly scoped | entity_id is a string, not a declared FK to a tenant-scoped parent. Requires explicit parent authorization on every path. |
| `audit_events` | Indirect/weakly scoped | entity_id and actor are strings without organization FK; must be filtered by authorized parent/entity and actor policy. |
| `networks` | Organization-scoped or shared | organization_id is nullable; null rows are potentially shared/global and require an explicit shared-network policy. |
| `network_links` | Object-scoped | source/target network FKs; authorization must check both endpoint networks and prevent cross-org linking unless policy permits. |
| `journeys` | Object-scoped via `commercial_journey_scope` | Journey row has stakeholder_id but no organization FK; scope row binds journey, organization, owner. |
| `commercial_journey_scope` | Organization-scoped | Explicit organization_id and owner_id; primary key journey_id. |
| `work_tasks` | Object-scoped via journey | FK journey_id; must resolve journey through commercial_journey_scope before access. network_id also requires endpoint scope validation. |
| `work_outcomes` | Object-scoped via task | FK task_id; read/write through scoped task and evidence binding. |
| `handovers` | Object-scoped via task and handover scope | FK task_id; sender/recipient are strings; canonical scope table binds actual parties and organization. |
| `commercial_handover_scope` | Organization-scoped + object-scoped | organization_id, sender_id, recipient_id, task/journey binding; distinct-party constraint. |
| `settlements` | Object-scoped via task | FK task_id; payer/payee are strings. Financial mutations are currently blocked at API boundary; do not infer payment authority. |
| `evidence_objects` | Indirect/weakly scoped | entity_id is a string, not a declared FK; object URI and storage status require scoped parent authorization and lifecycle reconciliation. |
| `commercial_task_evidence` | Organization-scoped + object-scoped | organization_id, owner_id, task_id and evidence_id bind the binary payload to the scoped task. |
| `commercial_task_review_grants` | Organization-scoped + object-scoped | Task/reviewer/reviewer_org binding; inactive by default, authority_ref required. |
| `commercial_outcome_reviews` | Organization-scoped + object-scoped | Binds outcome, task, evidence, reviewer and reviewer_org; reviewer must have current explicit grant. |
| `commercial_outcome_manifests` | Object-scoped | Outcome/task FK; read only after scoped outcome/task authorization. |
| `commercial_handover_packets` | Object-scoped | Handover scope FK; packet digest is stored, but parent handover authorization remains mandatory. |
| `commercial_handover_acknowledgements` | Object-scoped | Handover packet FK and recipient user; current recipient identity and packet digest must be checked. |

## Commercial identity tables

| Table | Source-derived scope class | Evidence / unresolved issue |
|---|---|---|
| `commercial_identity_epochs` | User-scoped | Keyed by user_id; current identity epoch is used for session invalidation. |
| `commercial_identity_authorities` | Organization-scoped + actor-scoped | actor/user, organization, scope, authority reference and validity window. |
| `commercial_identity_requests` | Organization-scoped + actor-scoped | organization_id and initiator_id; target_id is not declared as a user FK in this metadata. |
| `commercial_identity_approvals` | Object-scoped | Composite FK to exact request digest; approver is a user FK. |
| `commercial_identity_execution_receipts` | Object-scoped | Exact request/approval digest linkage; target user and epoch transition recorded. |
| `commercial_identity_bindings` | User-scoped | Keyed by user_id, binding digest and request linkage. |
| `commercial_identity_enrollment_proofs` | Object-scoped | Request FK and binding digest; proof provider reference must not be treated as independently verified without source verification. |

## Commercial review-grant lifecycle tables

| Table | Source-derived scope class | Evidence / unresolved issue |
|---|---|---|
| `commercial_review_grant_authorities` | Organization/task/actor-scoped | Explicit organization_id, task_id, actor_id, action and authority reference. |
| `commercial_review_grant_requests` | Organization/task/reviewer-scoped | Carries task_org and reviewer_org, task, reviewer, initiator, version and digest bindings. |
| `commercial_review_grant_approvals` | Object-scoped | Composite FK to request binding; approver distinct from initiator and reviewer. |
| `commercial_review_grant_receipts` | Object-scoped | Exact request/task/reviewer/version/digest linkage. |
| `commercial_review_grant_versions` | Task/reviewer-scoped | Composite key task_id/reviewer_id; canonical grant and last receipt linkage. |
| `commercial_review_grant_documentary_links` | Outcome/task/reviewer-scoped | Binds documentary outcome review to grant request/receipt/version/digest. |

## Forest identity metadata

The current metadata builders declare the following forest identity tables. These are schema candidates/contracts; the managed migrations own production DDL and trigger behavior.

| Table family | Source-derived scope class | Evidence / unresolved issue |
|---|---|---|
| `forest_identity_authorities` | Organization/actor-scoped | organization_id and actor_id, target role, action, function, validity and delegation digest. |
| `forest_identity_requests` | Organization/target/initiator-scoped | organization_id, target_id, initiator_id and authority FK; exact binding/digest constraints. |
| `forest_identity_approvals` | Organization/request/actor-scoped | Composite request and authority FKs; independent approver constraint. |
| `forest_identity_receipts` | Target/request-scoped | Target user and exact request/approval binding; organization inherited through request, not a direct tenant key. |
| `forest_identity_bindings` | User-scoped | User-keyed binding; current organization association must be resolved from current identity. |
| `forest_identity_proofs` | Request/user-scoped | Request/receipt linkage; provider reference is documentary until externally validated. |
| `forest_identity_consents` | Organization/request/actor-scoped | organization_id, target_id, actor_id, authority/session digests and request/receipt FKs; several metadata fields do not themselves declare FKs. |

## Confirmed source-level enforcement patterns

- Commercial identity validation joins the current user to the current organization and checks active state and role.
- Lot access uses `scoped_lot`, which joins `commercial_lot_scope`, checks producer/owner consistency, and uses a separate explicit reviewer grant.
- Journey/task/handover access uses `commercial_journey_scope`, `commercial_handover_scope`, active-party checks and row locks on PostgreSQL writes.
- Forest context reads join forest unit, grant and user on the same organization identifier.
- These are selected application-level controls. They do **not** establish comprehensive database-enforced tenant isolation.

## Mandatory unresolved classifications and release gates

1. `audit_events`, `evidence`, `evidence_objects`, nullable-org `networks`, and all legacy or dynamic tables need explicit access policy and complete route/query coverage.
2. Network links must validate both source and target organization scopes.
3. Tables created by Alembic but absent from current ORM metadata, views, materialized views, triggers and functions are not classified by this ORM-only crosswalk.
4. The forest operational tables and GIS layers require jurisdiction/organization/authority classification independently; a forest-unit organization_id must not be treated as a substitute for statutory jurisdiction.
5. No table should receive a generic RLS policy until each query path, owner role, BYPASSRLS/superuser/ownership behavior, security-definer function, trigger, and legitimate cross-tenant workflow is reconciled.
6. The read-only schema inventory must be run against a disposable PostgreSQL copy and reconciled with every migration head before RLS design or release migration is approved.

## Validation and authority status

- Source only. No live database catalog was queried and no RLS policy was installed.
- No tests, builds, typechecks, CI, migrations, runtime probes, deployment, identity provisioning or field activation were performed.
- Production authorization remains HOLD.


## Alembic migration-created schema inventory — source-only, 24 December 2026

The following is a static inventory of the checked-in `backend/alembic/versions` chain at reviewed source head `1cb189431690e101a982e76bb88ca4d60e4bc377`. It records table names declared by the frozen baseline and subsequent migration source. It is **not** proof that a particular database has applied these revisions or that the live catalog matches them.

### Frozen baseline (0001)

The frozen baseline explicitly declares: `lots`, `audit_events`, `organizations`, `users`, `lot_transitions`, `evidence`, `networks`, `network_links`, `journeys`, `work_tasks`, `work_outcomes`, `handovers`, `settlements`, and `evidence_objects`. The migration deliberately owns a frozen metadata snapshot rather than importing mutable ORM metadata. Existing databases at this revision require catalog reconciliation, not re-execution.

### Forest operational and synthetic migration additions

| Revision | Declared table additions |
|---|---|
| 0002 | `forest_units`, `forest_context_grants` |
| 0003 | `forest_observation_grants`, `wildfire_observations` |
| 0004 | `virtual_device_keys`, `virtual_signed_events` |
| 0005 | `forest_review_grants`, `wildfire_review_decisions` |
| 0006 | `forest_dossier_grants`, `forest_deployment_dossiers` |
| 0007 | `forest_dossier_review_grants`, `forest_dossier_reviews` |
| 0008 | `forest_asu_sets`, `forest_asu_set_grants` |
| 0010 | `forest_device_admin_grants`, `virtual_device_provision_records` |
| 0012 | `forest_spatial_grants`, `forest_synthetic_envelopes`, `forest_synthetic_set_points` |
| 0014 | `forest_fsi_grants`, `forest_satellite_fixtures` |
| 0015 | `forest_gateway_grants`, `forest_gateway_keys`, `forest_gateway_diagnostic_receipts` |
| 0016 | `forest_gateway_read_grants` |
| 0017 | `forest_advisory_runs` |
| 0018 | `forest_advisory_task_events` |
| 0019 | `forest_incident_grants` |
| 0020 | `forest_response_grants` |
| 0022 | `forest_closure_grants` |
| 0023 | `forest_recovery_grants` |

Revisions 0009, 0011, and 0013 alter or guard existing schema rather than declaring a new table in their source. Revisions 0021 likewise adds behavior/constraints without a new table declaration. Several forest tables carry explicit organization/unit/user grant keys; others inherit scope through a grant or parent relation. They require table-by-table query and trigger review before any tenant/RLS classification is considered final.

### Commercial and identity migration additions

| Revision | Declared table additions |
|---|---|
| 0024 | `commercial_lot_scope`, `commercial_lot_review_grants` |
| 0025 | `commercial_journey_scope`, `commercial_handover_scope` |
| 0026 | `commercial_task_evidence`, `commercial_task_review_grants`, `commercial_outcome_reviews` |
| 0027 | `commercial_outcome_manifests` |
| 0028 | `commercial_handover_packets`, `commercial_handover_acknowledgements` |
| 0029 | `commercial_identity_epochs`, `commercial_identity_authorities`, `commercial_identity_requests`, `commercial_identity_approvals`, `commercial_identity_execution_receipts`, `commercial_identity_bindings`, `commercial_identity_enrollment_proofs` |
| 0030 | `commercial_review_grant_authorities`, `commercial_review_grant_requests`, `commercial_review_grant_approvals`, `commercial_review_grant_receipts`, `commercial_review_grant_versions` |
| 0031 | `commercial_review_grant_documentary_links` |
| 0032 | `forest_identity_authorities`, `forest_identity_requests`, `forest_identity_approvals`, `forest_identity_receipts`, `forest_identity_bindings`, `forest_identity_proofs`, `forest_identity_epochs` |
| 0033 | `forest_identity_consents` |

The ORM crosswalk above already classifies the current commercial identity/review-grant and forest identity metadata families. This migration inventory exposes the remaining forest operational, simulation, spatial, gateway, advisory and incident-grant tables as a distinct reconciliation workload rather than silently treating them as absent or global.

### Migration/ORM ownership boundary

- `backend/alembic/env.py` sets `target_metadata = Base.metadata`, but the migration chain also contains frozen definitions, hand-authored table DDL, composite foreign keys, constraints, PostgreSQL functions and triggers. A comparison of `Base.metadata` alone cannot enumerate all physical database objects.
- Revisions 0017 and 0018 create append-only advisory ledgers and PostgreSQL protection functions/triggers; revisions 0024–0028 also create protected commercial scope/evidence/handover records. Table scope and trigger effects must be catalogued separately.
- This source inventory does not include live-created objects, extensions, views/materialized views, sequences beyond table-owned defaults, policies/grants/owners, or database drift. No live schema query was performed.
- Next database-policy prerequisite remains a disposable-catalog reconciliation of every table and dependent object, with explicit owner/jurisdiction/system classification and all route/query paths. No generic RLS migration is authorized by this inventory.

### Confirmed network-link endpoint scope

The current `backend/app/network_api.py` source resolves both the path/source network and the requested target network through `scoped_network`, which filters each by the caller's current organization and active status. It rejects self-links and currently rejects evidence binding as not yet qualified. This closes the specific source-level question about whether both endpoints are checked; it does not resolve nullable-organization shared-network policy or establish database-enforced tenant isolation.

### Inventory status

Static source inventory only. The Alembic chain has not been executed, no database catalog has been queried, and no migration or RLS change was made. Validation remains deferred.
