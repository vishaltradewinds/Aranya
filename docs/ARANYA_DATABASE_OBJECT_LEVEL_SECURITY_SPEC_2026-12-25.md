# ARANYA database object-level tenant and authorization specification

Status: **design specification / source-derived inventory; not an implementation or live catalog assertion**  
Record date: 25 December 2026  
Repository: `vishaltradewinds/Aranya`  
Qualification: PR #3, branch `cto/spatial-postgis-qualification`

## 1. Purpose and decision

This document converts the source inventory into a per-object policy target. It is intended to prevent premature blanket RLS and to define what must be proven before any policy migration is authored.

**No RLS, role, grant, tenant-context, schema, trigger, function or application behavior is changed by this specification.** It does not authorize migrations, tests, catalog queries, role provisioning, staging or production changes.

The reviewed source establishes application-level scope checks, relational constraints and selected trigger-based integrity. It does not establish a complete database-enforced tenant boundary. The migration chain reviewed at the preceding checkpoint contains 33 revisions (0001–0033); the actual live catalog remains unknown.

## 2. Non-negotiable security invariants

1. Tenant context must be authenticated by a trusted boundary that the ordinary application request cannot forge. A caller-writable PostgreSQL GUC is not sufficient.
2. Separate migration, platform administration and application runtime identities. Runtime must not own protected objects, be superuser, hold BYPASSRLS, inherit/assume unrestricted roles, or possess schema DDL privileges.
3. A row's tenant is derived from canonical ownership, not a payload-supplied organization identifier. Duplicated tenant keys must be protected by composite foreign keys or equivalent database constraints.
4. Every protected table needs command-specific SELECT/INSERT/UPDATE/DELETE policy analysis, including both USING and WITH CHECK where applicable. RLS is not a replacement for action grants or statutory delegation.
5. Cross-tenant access is allowed only through a narrow, active, versioned, purpose-bound grant. Do not turn a reviewer exception into broad parent-tenant visibility.
6. Forest tenant, administrative jurisdiction, land/forest boundary, infrastructure ownership and statutory authority remain separate dimensions.
7. Trigger immutability is not tenant isolation. A protected append-only row can still leak through SELECT or accept an unauthorized INSERT if its write path is not separately controlled.
8. Polymorphic references, nullable ownership and shared registries require explicit type-aware policy; no generic `organization_id` predicate is safe for them.
9. Views, partitions, sequences, functions, triggers, large objects and object storage must be included in the security inventory, not only base tables.
10. Unknown or unclassified objects remain denied to ordinary tenant roles until classified.

## 3. Object-level table policy target matrix

The classification below is a proposed target derived from checked-in migration/ORM source and existing route crosswalks. “Candidate predicate” is a design direction, not executable SQL. Every entry remains subject to exact DDL/FK/query/trigger and catalog reconciliation.

### 3.1 Platform and legacy baseline

| Object | Target scope | Candidate policy basis | Required unresolved work |
|---|---|---|---|
| `organizations` | Tenant root | Exact authenticated tenant; tightly limited platform administration | Define public organization discovery fields vs private metadata; admin and bootstrap paths |
| `users` | Tenant + subject | Same tenant plus self/authorized directory purpose; privileged identity administration separately granted | Resolve directory visibility, user enumeration, service identities and lifecycle administration |
| `lots` | Parent-derived | Canonical `commercial_lot_scope` join; owner/producer relationship | Legacy `producer_id` is not a tenant FK; reconcile producer identity and historical unscoped rows |
| `lot_transitions` | Parent-derived | Parent lot scope for every operation | Ensure parent lookup is scoped and no direct child-table bypass |
| `evidence` | Polymorphic parent-derived | Type-aware canonical parent resolver; deny if type/parent cannot be resolved | `entity_id` generic string; enumerate all entity types and all direct reads/writes |
| `evidence_objects` | Polymorphic parent-derived + object store | Same parent resolver plus exact object metadata/URI authorization | Generic `entity_id`; reconcile object-store key prefixes, signed URLs, deletion, retention and orphan lifecycle |
| `audit_events` | Parent-derived / sensitive audit | Authorized parent scope plus actor/purpose-specific audit permission | Generic entity and actor strings; separate audit-reader and platform incident response access |
| `networks` | Tenant-owned or explicitly shared | Tenant equality for owned rows; separate explicit shared-network capability for null organization | Nullable `organization_id`; define who may create/read shared records and prevent null from meaning public |
| `network_links` | Two-parent derived | Both source and target networks must independently be visible and linkable | Prevent endpoint existence leaks; validate evidence reference; define permitted cross-org link semantics |
| `journeys` | Parent-derived | Canonical `commercial_journey_scope` and current participant authorization | `stakeholder_id` is not organization FK; resolve multi-party ownership and transfers |
| `work_tasks` | Parent-derived | Scoped journey plus task assignment/action grant; validate optional network scope | Actor/assignee strings and optional network link require identity and endpoint reconciliation |
| `work_outcomes` | Parent-derived | Scoped task plus outcome/reviewer action grant | Evidence reference is not a declared FK in ORM; reconcile direct writes and review semantics |
| `handovers` | Parent-derived + party-specific | Scoped task and `commercial_handover_scope`; sender/recipient-specific visibility | Preserve distinct sender and recipient views; actor fields are strings |
| `settlements` | Parent-derived / financial restricted | Scoped task plus separately approved financial capability; deny until finance workflow qualified | Payer/payee strings; no inferred payment authority; API financial mutations currently blocked |
 
### 3.2 Commercial scope, evidence and workflow

| Object | Target scope | Candidate policy basis | Required unresolved work |
|---|---|---|---|
| `commercial_lot_scope` | Direct tenant + lot | Exact organization and canonical lot/owner binding | Composite ownership constraints; safe transfer and historical backfill |
| `commercial_lot_review_grants` | Explicit cross-tenant grant | Task-specific lot + reviewer organization/user + active validity/version | Verify grant revocation, expiry, purpose and reviewer-only projection |
| `commercial_journey_scope` | Direct tenant + journey | Exact organization and owner binding | Composite ownership constraints; party changes and transfer lifecycle |
| `commercial_handover_scope` | Tenant + two named parties | Exact organization/task/journey and sender/recipient binding | Party visibility and acceptance separation; recipient identity binding |
| `commercial_task_evidence` | Tenant + task + evidence | Exact organization, owner, task and evidence binding | Ensure metadata and blob authorization are atomic/idempotent; orphan cleanup |
| `commercial_task_review_grants` | Explicit cross-tenant grant | Exact task, reviewer user/org, active grant and authority reference | Review-only access; revocation and versioning |
| `commercial_outcome_reviews` | Explicit reviewer exception | Exact task/outcome/evidence and reviewer grant | Verify reviewer sees only permitted fields and records |
| `commercial_outcome_manifests` | Parent-derived | Scoped outcome/task | Digest/manifest immutability and export authorization |
| `commercial_handover_packets` | Parent-derived | Exact handover scope and packet | Sender/recipient visibility; packet digest and export access |
| `commercial_handover_acknowledgements` | Recipient-bound child | Exact packet, recipient identity and digest | Prevent sender or unrelated tenant from acknowledging or reading recipient-only data |

### 3.3 Commercial identity and review-grant governance

| Object | Target scope | Candidate policy basis | Required unresolved work |
|---|---|---|---|
| `commercial_identity_epochs` | User-subject restricted | Exact user; narrowly scoped identity verifier/admin | Epoch reads should not expose identity metadata; lifecycle write ownership |
| `commercial_identity_authorities` | Tenant + actor + target scope | Exact organization, actor, action, scope and validity | Verify authority source and revocation; do not equate org membership with delegation |
| `commercial_identity_requests` | Tenant + initiator/target | Exact organization, target and authorized initiator | Target user FK/tenant binding; request privacy |
| `commercial_identity_approvals` | Request-derived | Exact request binding; independent approver | Separation-of-duties and immutable decision |
| `commercial_identity_execution_receipts` | Request/target-derived | Exact request/approval/target/epoch linkage | Execution principal and receipt authenticity |
| `commercial_identity_bindings` | User-subject restricted | Exact current user and identity verifier | Resolve organization from current identity; protect binding secrets/material |
| `commercial_identity_enrollment_proofs` | Request/user-derived | Exact request, target and binding digest | External provider reference remains documentary until independently verified |
| `commercial_review_grant_authorities` | Tenant/task/actor | Exact task organization, actor, action and authority | Validate authority instrument and validity |
| `commercial_review_grant_requests` | Dual-tenant request | Task organization + reviewer organization + exact reviewer/task | Separate task owner, initiator, reviewer; avoid either tenant seeing unrelated requests |
| `commercial_review_grant_approvals` | Request-derived | Exact request digest and independent approver | Immutable approval and separation-of-duties |
| `commercial_review_grant_receipts` | Request-derived | Exact request/task/reviewer/version/digest | Receipt read restricted to participating parties and verifier |
| `commercial_review_grant_versions` | Task/reviewer pair | Exact task and reviewer identity pair | Prevent version enumeration and stale grant reuse |
| `commercial_review_grant_documentary_links` | Grant/outcome-derived | Exact grant request/receipt/version/outcome/task | Documentary link must not itself confer access or prove independent verification |

### 3.4 Forest context and operational data

| Object | Target scope | Candidate policy basis | Required unresolved work |
|---|---|---|---|
| `forest_units` | Tenant + governed hierarchy | Organization membership plus exact unit; hierarchy is descriptive until separately authorized | Cycles, parent integrity, jurisdiction/tenure/authority separate from organization |
| `forest_context_grants` | Tenant + user + unit | Exact organization/user/unit, active status and validity | Grant administration and expiry; DB constraint must bind user organization |
| `forest_observation_grants` | Tenant + user + unit + action | Exact submitter, organization, unit, action and validity | Bind grant to authenticated identity epoch in write transaction |
| `wildfire_observations` | Parent-derived tenant/unit | Exact observation organization/unit and source submitter grant | Distinguish observation data from field truth; immutable payload vs permitted linkage |
| `forest_review_grants` | Tenant + unit + reviewer/action | Exact reviewer, organization, unit, active grant and purpose | Enforce reviewer/submitter separation and revocation at DB boundary |
| `wildfire_review_decisions` | Observation-derived + reviewer | Exact parent observation, reviewer grant and immutable decision | Prevent direct SQL rewrite/delete; confirm all decision paths |
| `forest_incident_grants` | Tenant + unit + actor/action | Exact incident action grant and context | Keep synthetic incident grant distinct from real incident command authority |
| `wildfire_synthetic_incidents` | Observation/review-derived | Exact source observation and review decision; actor chain | Synthetic-only; immutable state and cross-actor chain |
| `forest_response_grants` | Tenant + unit + actor/action | Exact response action grant | Not dispatch authority; role and assignee context must be rechecked |
| `wildfire_synthetic_responses` | Incident-derived | Exact incident + assignment grant + distinct assignee | Synthetic only; no operational dispatch |
| `wildfire_synthetic_executions` | Response-derived | Exact response and assigned executor | Synthetic execution evidence; preserve executor separation |
| `forest_closure_grants` | Tenant + unit + actor/action | Exact closure grant and source lifecycle | No statutory closure inferred |
| `wildfire_synthetic_closures` | Lifecycle-derived | Exact incident/response/execution predecessor and closure grant | Synthetic only; preserve independent actor checks |
| `forest_recovery_grants` | Tenant + unit + actor/action | Exact recovery grant and source lifecycle | Recovery action remains simulation scope |
| `wildfire_synthetic_recovery` | Lifecycle-derived | Exact closure/predecessor and recovery grant | Synthetic only; no field recovery claim |
| `forest_deployment_dossiers` | Tenant + unit + submitter | Exact organization/unit/submitter/request key | Payload immutability and review-history protection remain open |
| `forest_dossier_grants` | Tenant + unit + user/action | Exact submitter and dossier action grant | Bind user organization and authority at DB boundary |
| `forest_dossier_review_grants` | Tenant + unit + reviewer/action | Exact independent reviewer grant | Separate submitter/reviewer; expiry/revocation |
| `forest_dossier_reviews` | Dossier-derived + reviewer | Exact dossier, reviewer grant, decision and digest | No complete append-only protection currently established in reviewed migration |
| `forest_asu_sets` | Tenant + unit + set | Exact organization/unit/set | ASU membership is not tenure, legal jurisdiction or statutory control |
| `forest_asu_set_grants` | Tenant + unit + set + user/action | Exact set and actor/action grant | Bind current identity and revocation; grant semantics per operation |
| `forest_device_admin_grants` | Tenant + unit + set + actor/action | Exact device administration action | Synthetic credential only; physical provisioning explicitly out of scope |
| `virtual_device_keys` | Set/device-derived | Exact ASU set and registered operator; lifecycle action grant | Direct-SQL activation transition guard gap; immutable key material and revoke semantics |
| `virtual_device_provision_records` | Device/set-derived | Exact key, set, operator and approval chain | Migration does not install complete transition/immutability guard; direct writer gap |
| `forest_spatial_grants` | Tenant + unit + set + actor/action | Exact spatial action grant | Scope must not imply authoritative boundary or field jurisdiction |
| `forest_synthetic_envelopes` | Tenant/unit/set fixture | Exact spatial grant and governed fixture owner | No DB containment/immutability complete guarantee; SRID 0 synthetic local grid |
| `forest_synthetic_set_points` | Envelope/set child | Exact parent envelope and set | DB containment and immutable lifecycle gap; no surveyed coordinate inference |
| `forest_fsi_grants` | Tenant + unit + set + actor/action | Exact fixture import/read permission | Provider identity and source authenticity are separate controls |
| `forest_satellite_fixtures` | Tenant/unit/set + immutable fixture | Exact FSI grant and digest | Trigger protects selected mutation; fixture is not live satellite detection or verified geography |
| `forest_gateway_grants` | Tenant + unit + set + actor/action | Exact gateway action and operator scope | Keep test credential action grants distinct from live network authority |
| `forest_gateway_keys` | Set/gateway-derived | Exact ASU set, operator and approval/revocation chain | Test credential only; broker/network configuration not authorized |
| `forest_gateway_diagnostic_receipts` | Gateway/key/run-derived | Exact key, set, run and sequence | Append-only receipt; diagnostics remain synthetic qualification data |
| `forest_gateway_read_grants` | Tenant + unit + set + user/action | Exact measurement reader and scope | Source review found read-grant semantics not consumed by reviewed measurement route; resolve before policy |
| `forest_advisory_runs` | Tenant + unit + set + actor/run | Exact algorithm/source/report digest and run actor | Synthetic advisory run; append-only receipt does not validate source truth |
| `forest_advisory_task_events` | Advisory-run-derived | Exact run, actor, task and event state | Synthetic task history; prevent cross-run event linkage |
| `forest_identity_epochs` | User-subject restricted | Exact Forest user and verifier/admin | Identity epoch must be revalidated in protected write transaction |
| `forest_identity_authorities` | Tenant + actor + target scope | Exact org, actor, target role, action, function, validity, delegation digest | No title-based or implied statutory delegation |
| `forest_identity_requests` | Tenant + target + initiator | Exact organization, target, initiator and authority | Target identity and current organization must be revalidated |
| `forest_identity_approvals` | Request/authority-derived | Exact request, authority and independent approver | Separation-of-duties and immutable approval |
| `forest_identity_receipts` | Request/target-derived | Exact request/approval/target receipt binding | Provider proof remains documentary until external validation |
| `forest_identity_bindings` | User-subject restricted | Exact current user and identity verifier | User organization resolved from current membership; protect key/binding data |
| `forest_identity_proofs` | Request/user-derived | Exact request, receipt, user and proof digest | External provider reference not inherently verified |
| `forest_identity_consents` | Tenant + request + actor | Exact organization, request, target, actor and consent digest | Metadata fields not all FK-bound; consent is not legal authority by itself |

## 4. Special object classes beyond the 73 named tables

| Object class | Policy and inventory requirement | Status |
|---|---|---|
| Views | Inventory owner, definition, security_invoker/security_barrier settings and all underlying relation policies; deny tenant access until dependencies are safe | No complete live inventory |
| Materialized views | Treat as separately materialized data copies; tenant refresh/read authorization and refresh owner must be explicit | No complete live inventory |
| Partitions | Parent and child RLS behavior, direct child access, detach/attach and partition ownership must be tested; never assume parent policy automatically covers every access path | No complete live inventory |
| Sequences/identity generators | Restrict USAGE/SELECT/UPDATE; sequence gaps and global IDs can leak activity; never grant broad sequence access without need | No complete live inventory |
| Functions/procedures | Inventory owner, language, SECURITY DEFINER, fixed search_path, execute ACL, dynamic SQL and all referenced relations | Migration source review found no SECURITY DEFINER declaration; live function ACL/owner unknown |
| Triggers | Inventory enabled state, owner/function binding, bypass/maintenance paths and permitted transitions; trigger is not row-level authorization | Selected immutable/constrained-transition guards in migrations |
| Extensions | Inventory version, schema, owner and trusted/untrusted status; PostGIS functions must not be mistaken for tenant policy | Live catalog not queried |
| Schemas | Separate ownership and CREATE privileges; application runtime must not create/alter objects | No complete named-role/ownership contract in migrations |
| Large objects / object storage | Authorize object retrieval independently; key path, signed URL, lifecycle, retention and deletion must follow parent scope | Object-store parity and orphan recovery remain open |
| Edge/local SQLite | Treat as device-local trust domain, not as central tenant RLS; secure file ownership, encryption, backup, replay and operator lifecycle | Separate local schema; no central DB policy |

## 5. Database role and privilege target

| Principal | Intended responsibility | Must not have |
|---|---|---|
| Migration owner | Controlled schema migration and DDL, used only by migration workflow | Application request access; routine interactive runtime |
| Application runtime | Narrow application DML and required function execution under trusted tenant context | Object ownership, superuser, BYPASSRLS, role creation, database/schema CREATE, unrestricted role membership, broad TRUNCATE |
| Identity/context broker | Authenticate tenant/actor and establish non-forgeable context or tenant-bound DB identity | General data access beyond its broker function |
| Platform DBA/break-glass | Audited maintenance under separate approval and time-bounded session | Ordinary application traffic; unlogged/unreviewed access |
| Read-only auditor | Explicit audit/evidence read projection with purpose and scope | Mutation, identity provisioning, statutory approval or tenant-context impersonation |

This is a target model, not an existing role inventory. A final design must choose and threat-model one viable trusted-context approach: tenant-bound database logins selected by a trusted broker, or database-verifiable short-lived signed context with keys unavailable to the ordinary app. A freely settable tenant GUC is rejected.

## 6. Known source gaps to close before any RLS DDL

1. Baseline tables `lots`, `journeys`, polymorphic evidence/audit objects and nullable-organization `networks` need canonical ownership and historical-row disposition.
2. Every cross-tenant review/handover path needs explicit row/column projection and exact grant expiry/revocation semantics.
3. Forest context and action grants need database-enforced actor/organization/unit binding and same-transaction identity epoch/revocation checks.
4. Device key/provision-record transitions lack a complete direct-SQL guard; dossier payload/review history lacks a complete append-only guarantee; synthetic spatial envelope/point containment and immutability are not fully database-enforced.
5. Gateway read-grant semantics are not consumed by the reviewed measurement read route; resolve whether to remove, enforce or redesign before assigning policy.
6. Function EXECUTE ACLs, default privileges, schema/object ownership, sequence ACLs, view security settings, partition ancestry and object-storage permissions require a complete catalog read from a disposable PostgreSQL clone.
7. Full repository-wide raw SQL/ORM/script/workflow/operator write inventory remains incomplete; the reviewed route family map is not a proof of all callers.
8. Existing read-only `schema_inventory.py` is useful instrumentation but has not been run. Its catalog output must be extended/reconciled for function execute ACLs, ownership of all object classes, partition ancestry and migration/live catalog parity before calling the inventory complete.

## 7. Required proof sequence

1. Freeze the exact source head and migration graph; do not use production credentials.
2. Create a disposable PostgreSQL 16/PostGIS database from the exact migration graph only after explicit validation authorization.
3. Run and review the read-only catalog inventory; reconcile every catalog object with this matrix and migration source.
4. Resolve trusted tenant-context architecture and prove the ordinary application cannot forge or switch tenant context, including pool reuse.
5. Define positive grants and ownership for migration/runtime/broker/DBA/auditor principals; verify superuser, BYPASSRLS, role memberships, ownership, default privileges and function execute ACLs.
6. Produce table-specific SELECT/INSERT/UPDATE/DELETE policy predicates and WITH CHECK rules, plus exact cross-tenant grant exceptions.
7. Threat-model views, partitions, triggers, SECURITY DEFINER, sequences, object storage, bulk/CTE/RETURNING and maintenance paths.
8. Implement only in a separately authorized isolated qualification increment; run same-tenant, cross-tenant, stale/revoked context, direct SQL, role-bypass, concurrency, rollback and recovery tests.
9. Obtain independent security review before any staging authorization. Production remains HOLD until all release gates and statutory/field evidence are separately satisfied.

## 8. Evidence and authority boundary

- Derived from checked-in ORM/migration/route source and existing design documents at the stated branch checkpoint.
- Table-level target classification is proposed. It does not prove all physical columns, constraints or deployed rows match source.
- No live database catalog was queried. No RLS policy, role, grant, migration, trigger, function or schema change was implemented.
- No tests, builds, typechecks, CI, migration replay, DB probes, API/browser checks, deployment, identity provisioning, procurement or field activation were performed.

**Status:** OBJECT_LEVEL_POLICY_TARGET_MATRIX_DRAFT — 73_NAMED_TABLES_CLASSIFIED_AT_DESIGN_LEVEL — LIVE_CATALOG_PARITY_UNVERIFIED — TRUSTED_TENANT_CONTEXT_UNDECIDED — RLS_NOT_IMPLEMENTED — VALIDATION_DEFERRED — PRODUCTION_HOLD
