# ARANYA tenant-isolation architecture and implementation gate

Status: **engineering design / source inventory only**. No persistent RLS, database role, tenant credential, policy, migration, or live database change is implemented by this document.

Record date: 21 December 2026  
Repository: vishaltradewinds/Aranya  
Qualification PR: #3, branch cto/spatial-postgis-qualification

## 1. Security decision

ARANYA must not treat a caller-writable PostgreSQL custom setting (for example, SET app.tenant_id = ...) as the sole tenant authorization boundary. A shared runtime login that can freely set the tenant identifier can impersonate another tenant. RLS policies that trust that value would only move the vulnerability into the database.

A persistent RLS design therefore depends on a database-authenticated tenant context that the ordinary application request cannot forge. The implementation must select and prove one of these patterns before writing policies:

1. **Tenant-bound database logins:** a trusted connection broker provisions or selects a database login whose database role is restricted to one tenant. The application cannot assume another tenant role, and pooled connections are partitioned by authenticated tenant and role.
2. **Database-verifiable signed context:** a trusted identity broker signs short-lived, tenant- and actor-bound context; PostgreSQL verifies the signature against a database-controlled trust root. The application must not possess the signing key. This option is conditional on a supported, audited verification primitive and an explicit key-rotation/revocation design.

Do not implement a caller-supplied tenant ID, a freely settable GUC, an application-only check, or a SECURITY DEFINER function that accepts arbitrary tenant IDs as an equivalent substitute. A privileged shared application role with membership in every tenant role is also not an acceptable isolation boundary.

**Decision remains open.** The source and available evidence do not yet establish a secure broker, tenant-specific login lifecycle, or supported database-side asymmetric verification facility. Do not assume Neon supports a required mechanism without confirming it against the actual ARANYA project and current product documentation.

## 2. Initial source inventory

The following is a source-derived inventory from backend/app/db.py, the forest API modules registered by backend/app/main.py, and the forest identity metadata modules. It is a starting inventory, not a complete live PostgreSQL catalog. Migration-only, extension-owned, trigger, view, partition, sequence, function, and unreferenced tables still require reconciliation.

### 2.1 Core ORM tables — 24

organizations, users, lots, lot_transitions, evidence, evidence_objects, audit_events, networks, network_links, journeys, work_tasks, work_outcomes, handovers, settlements, commercial_lot_scope, commercial_lot_review_grants, commercial_journey_scope, commercial_handover_scope, commercial_task_evidence, commercial_task_review_grants, commercial_outcome_reviews, commercial_outcome_manifests, commercial_handover_packets, commercial_handover_acknowledgements.

### 2.2 Commercial identity lifecycle — 7

commercial_identity_authorities, commercial_identity_requests, commercial_identity_approvals, commercial_identity_execution_receipts, commercial_identity_bindings, commercial_identity_enrollment_proofs, commercial_identity_epochs.

### 2.3 Commercial review-grant lifecycle — 6

commercial_review_grant_authorities, commercial_review_grant_requests, commercial_review_grant_approvals, commercial_review_grant_receipts, commercial_review_grant_versions, commercial_review_grant_documentary_links.

### 2.4 Forest operational and grant tables — 28

forest_units, forest_context_grants, forest_observation_grants, wildfire_observations, forest_review_grants, wildfire_review_decisions, forest_incident_grants, wildfire_synthetic_incidents, wildfire_synthetic_executions, wildfire_synthetic_responses, wildfire_synthetic_closures, wildfire_synthetic_recovery, forest_deployment_dossiers, forest_dossier_grants, forest_dossier_review_grants, forest_dossier_reviews, forest_asu_sets, forest_asu_set_grants, virtual_device_keys, virtual_device_provision_records, forest_device_admin_grants, forest_gateway_diagnostic_receipts, forest_gateway_grants, forest_gateway_keys, forest_gateway_read_grants, forest_spatial_grants, forest_synthetic_envelopes, forest_synthetic_set_points.

### 2.5 Forest identity and consent — 8

forest_identity_authorities, forest_identity_requests, forest_identity_approvals, forest_identity_receipts, forest_identity_bindings, forest_identity_proofs, forest_identity_epochs, forest_identity_consents.

Initial named-table count: **73** (24 + 7 + 6 + 28 + 8). This count is not a claim that the complete deployed database contains exactly 73 tables.

## 3. Required ownership classification

Every catalog object must receive one explicit classification before a policy or migration is written.

| Class | Examples / source relationships | Required rule |
|---|---|---|
| Tenant root and membership | organizations, users, identity authorities, requests, approvals, receipts, bindings, proofs, epochs and consents | Exact organisation scope; sensitive lifecycle rows additionally restricted by actor, role, action and stage |
| Direct tenant-owned | Forest units and operational records with canonical organization_id; tenant-owned network rows; commercial scope records | Tenant identity must be established by the trusted database boundary; inserts and updates must preserve tenant ownership |
| Parent-derived tenant-owned | Lots and their transitions/evidence; journeys, tasks, outcomes, handovers and settlements; forest observations, decisions, incidents, responses, closures, recovery, dossiers, ASU/device/gateway/spatial records | Ownership must follow a canonical parent relationship, not caller-supplied payload fields |
| Explicit cross-tenant sharing | Commercial lot/task review grants and their request/approval/receipt/version/documentary records; any forest review/delegation grant with a different reviewer organisation | Permit only the exact active, versioned, purpose-bound grant. Preserve the reviewer organisation and sender/recipient semantics; never broaden to all rows of the parent tenant |
| Shared or global | Networks with nullable organisation ownership, network links, approved reference data | Define public/system visibility explicitly. A network link must not reveal either endpoint merely because the other endpoint is visible |
| Audit and evidence index | audit_events, generic evidence and evidence_objects relationships | Derive scope from the canonical referenced entity and retain append-only controls; do not treat a generic entity_id as a tenant key |

The classifications above are policy requirements, not assertions that current schema columns or constraints already enforce them.

## 4. Schema design prerequisites

Before enabling RLS:

1. Build a complete catalog from the exact migration chain and a disposable PostgreSQL 16 database: tables, partitions, views, materialized views, sequences, functions, triggers, owners, grants, policies, extensions and foreign keys.
2. Reconcile that catalog against SQLAlchemy metadata and every raw-SQL forest module. Record each table's owning tenant, parent key, direct tenant key, cross-tenant grant path, write path and deletion/retention rule.
3. For parent-derived tables, prefer a canonical tenant key protected by composite foreign keys to the parent (for example, (organization_id, parent_id)) where practical. A duplicated tenant key must be constraint-checked against its parent; it must not become an independent source of truth.
4. Define explicit rules for polymorphic audit/evidence links and network-to-network relationships. These cannot safely inherit a single generic tenant predicate.
5. Separate migration ownership, database administration, application runtime, tenant-scoped access and narrowly scoped SECURITY DEFINER owners. Runtime roles must not own protected tables, have BYPASSRLS, inherit unrestricted tenant roles, or have schema DDL privileges.
6. Apply both USING and WITH CHECK policies to each tenant-owned relation, and evaluate FORCE ROW LEVEL SECURITY with the actual owner and maintenance workflows. A table list with only SELECT policies is not complete isolation.
7. Review every SECURITY DEFINER function for fixed search_path=pg_catalog, fully qualified objects, narrowly scoped owner privileges, revoked PUBLIC execution, bounded parameters and tenant binding.

Do not add tenant columns or composite foreign keys until the canonical ownership path and all existing migration/ORM constraints have been reconciled. Do not enable RLS on selected tables while leaving join tables, partitions, evidence objects or write-side child records unprotected.

## 5. Cross-tenant and forest-specific constraints

- Commercial review exceptions remain exact-grant exceptions. A reviewer from another organisation must see only the specific lot/task and the exact active grant that authorises that review.
- Handover semantics must preserve sender, recipient and acceptance. A sender's visibility must not automatically grant access to recipient-only records, and vice versa.
- Forest jurisdiction, infrastructure ownership, unit hierarchy and statutory authority are separate dimensions. Tenant isolation must not collapse beat/range/division/reserve boundaries into organisation ownership.
- Forest grants must bind the exact user, organisation, unit, resource, action, authority, validity and revocation state. Parent-derived visibility alone does not prove operational permission.
- Synthetic incident and spatial records remain synthetic. Tenant isolation must not turn a fixture into field evidence or statutory authority.

## 6. Required qualification before acceptance

Use disposable PostgreSQL 16 with independent restricted logins. The test matrix must include:

- same-tenant read/write success for each permitted operation;
- cross-tenant SELECT, INSERT, UPDATE, DELETE, bulk operations, joins, CTEs, views, partitions and RETURNING denial;
- tenant reassignment and forged parent/child tenant combinations denied by constraints and RLS;
- exact cross-tenant reviewer grant success, wrong/inactive/expired/revoked grant denial, and no visibility outside the grant;
- network links and generic audit/evidence references cannot leak a hidden endpoint/entity;
- connection-pool reuse across tenants cannot retain a previous tenant context;
- runtime role cannot SET ROLE into another tenant, disable RLS, alter policies, create objects, truncate protected tables or use an owner/BYPASSRLS path;
- table-owner, migration-owner, SECURITY DEFINER and maintenance paths are separately verified;
- transaction rollback, concurrency, revocation and stale-context cases are tested;
- every protected relation has both row-visibility and write-check coverage, and catalog inspection proves no unprotected tenant-owned relation was omitted.

A rollback-only probe that temporarily creates two roles and six policies is not persistent RLS evidence and must not be reported as such.

## 7. Current evidence and blockers

- backend/app/db_security_probe.py is explicitly a rollback-only, six-table synthetic PostgreSQL probe. It reports runtime_rls_installed=False; it is not a runtime security boundary.
- The main application creates one SQLAlchemy engine/session factory from the configured database URL. The source inspected here does not establish tenant-specific database login isolation.
- The ARANYA Neon project was not present in the connected project listing at the previous checkpoint. No ARANYA live database was queried or changed. The correct project access is still required for live role/catalog evidence.
- The complete migration-to-live-catalog and ORM-to-migration parity inventory is not yet established.
- No persistent RLS migration, tenant broker, tenant credential, or role grant is authorised or implemented by this design.

## 8. Execution sequence

1. Close the complete DB-04 table/column/FK/catalog inventory using the exact migration chain and a disposable PostgreSQL 16 database.
2. Decide and threat-model the trusted database tenant-context mechanism. Reject any approach that the ordinary application runtime can forge.
3. Build a tenant/parent/grant matrix for all 73 initially inventoried tables and reconcile any additional catalog objects.
4. Implement the selected role/context boundary in an isolated lab only, with no production credentials or data.
5. Add policy-preserving migrations and least-privilege runtime roles only after the preceding evidence is complete.
6. Run the complete cross-tenant and bypass matrix on the frozen engineering head.
7. Obtain independent security review and explicit staging approval before any staging provisioning. Production remains HOLD.

Checkpoint: ARANYA-2026-12-21-TENANT-ISOLATION-DESIGN


## 9. Source-level schema findings and inventory instrumentation — 21 December 2026

### 9.1 Read-only inventory utility added

backend/app/schema_inventory.py now provides a read-only inventory path for:
- SQLAlchemy ORM table names and declared columns;
- primary keys, foreign keys, unique constraints, indexes and check constraints;
- database tables visible to the configured connection;
- Alembic revision ancestry and current script heads;
- PostgreSQL relation RLS flags and policy definitions;
- the database, current role and session role used for the catalog read.

The utility emits JSON and does not issue DDL or DML. It intentionally does not infer tenant ownership from table names. It now enumerates non-system schemas, tables, views, materialized views, sequences, relation owners and RLS flags, policies, non-internal triggers, functions (including SECURITY DEFINER/configuration), extensions, table grants and role memberships. It has been added to this branch as engineering instrumentation; it has not been executed or validated. Its output is still not a complete security catalog: column grants, default privileges, ownership of every object class, function execute grants, partition ancestry and migration/live-catalog parity require additional coverage or explicit reconciliation. It only reports objects visible to the configured connection.

### 9.2 Confirmed ORM design observations

| Area | Source observation | Engineering consequence |
|---|---|---|
| Connection identity | One module-level SQLAlchemy engine and SessionLocal are created from one DATABASE_URL | No tenant-specific login or connection broker is established by this module |
| Core business ownership | lots has producer_id but no organization_id; journeys has stakeholder_id but no organization_id | Tenant ownership must be resolved through canonical ownership relationships before adding a key or policy |
| Polymorphic references | audit_events.entity_id, evidence.entity_id, and evidence_objects.entity_id are generic string references without a declared FK to one canonical parent | They require explicit entity-type/parent resolution and cannot safely receive a generic tenant predicate |
| Actor references | Several actor, assigned_to, captured_by, accepted_by, from_party, to_party, payer and payee fields are strings without user FKs | Identity referential integrity and tenant ownership are not guaranteed by these columns |
| Evidence references | network_links.evidence_id, work_outcomes.evidence_id, and handovers.evidence_id are not declared as FKs in the ORM source | Evidence relationship reconciliation is required before relying on parent-derived scope |
| Commercial ownership | Separate commercial lot, journey and handover scope tables carry organisation and owner references; review-grant tables model cross-organisation reviewer access | Preserve these canonical scope/grant relationships; do not replace them with broad tenant equality |
| Identity metadata | Commercial lifecycle, review-grant lifecycle, forest identity and consent metadata are registered into Base.metadata from separate modules | Inventory must include dynamically registered metadata, not only declarative classes |

These are ORM-source observations only. The live migration chain and deployed database may add constraints or objects not represented by this source excerpt. No conclusion about deployed schema parity is permitted until the inventory is run against the exact migration chain and a disposable PostgreSQL catalog.

### 9.3 Required follow-through before schema changes

1. Run the inventory utility only after engineering freeze, against a disposable PostgreSQL 16 database created from the exact migration chain. This is an inventory/qualification operation and belongs to the later validation phase; no tests or validation have been started in this engineering increment.
2. Reconcile each generic entity reference with its actual polymorphic type discriminator and write path. If no discriminator exists, specify a safe canonical reference model before changing schema.
3. Resolve canonical organization ownership for lots and journeys, including producer ownership, multi-party workflows, handovers and cross-organisation review.
4. Add FK and composite-ownership constraints only through a reviewed migration after source and migration parity is known. Do not silently reinterpret existing actor or stakeholder strings as user IDs.
5. Extend the inventory to cover sequences, views/materialized views, partitions, triggers, functions, extensions, object owners, grants, default privileges and all schemas before claiming a complete database catalog.

### 9.4 Engineering state

- Implemented: read-only inventory utility source added on the existing PR #3 branch.
- Source-reviewed: core ORM ownership and reference gaps listed above.
- Not executed: inventory utility, tests, CI workflows or PostgreSQL catalog inspection.
- Not implemented: persistent RLS, trusted tenant-context broker, tenant-specific DB credentials, runtime role grants, schema ownership migrations or production authorization service.
- Gate: engineering remains open; testing and consolidated validation remain deferred until explicit engineering freeze.


## 10. Spatial platform engineering boundary — source review

The current spatial implementation remains a synthetic local-grid workspace. The backend checks PostGIS availability and performs containment using SRID 0 synthetic coordinates, while the frontend explicitly labels the display as a local synthetic grid rather than a geographic map or legal boundary. The spatial probe seeds disposable synthetic reserve/division/range/beat rows and fixture coordinates; it does not establish surveyed coordinates, authoritative forest boundaries, GNSS provenance, field acceptance, or a production spatial data pipeline.

The engineering work still required before any geographic or field claim includes: a governed spatial reference system and CRS transformation policy; canonical geometry sources and provenance; surveyed boundary/asset evidence with accuracy metadata; jurisdiction-versus-infrastructure-versus-statutory-authority separation; spatial versioning and approval; PostGIS indexes and topology/validity controls; and explicit separation of synthetic fixtures from operational observations. No CRS or boundary source should be selected by assumption.

Status: source-reviewed boundary only; no tests or spatial qualification run on the current head.


## 8. Catalog instrumentation increment — engineering implementation

The read-only inventory utility now additionally records:

- PostgreSQL partition status and partition-bound expressions for catalog relations;
- role security attributes, including superuser, role inheritance, role creation, database creation, login, replication and BYPASSRLS flags;
- column-level grants, separately from table-level grants;
- schema-scoped default privilege ACLs;
- exact schema-qualified ORM/catalog table parity rather than comparing only unqualified relation names;
- Alembic configuration resolution anchored at the backend directory, with working-directory fallback.

These are source changes only. The utility has not been executed, so no live catalog, role, grant, partition or migration-chain result is claimed. Catalog visibility remains subject to the connected database role's privileges; a partial result must be labelled as such. This increment does not create roles, grants, policies, tenant credentials or database objects.

## 9. Remaining engineering decisions — not waived by inventory

1. A complete inventory requires exact disposable PostgreSQL 16 migration replay and catalog output, then reconciliation with raw SQL and metadata. This is deliberately deferred to the post-freeze validation phase under the current user instruction.
2. Canonical ownership of lots and journeys must be resolved from authoritative domain relationships before introducing tenant keys or composite constraints.
3. Generic audit/evidence references need a typed parent model or an explicit registry/constraint strategy; a generic entity identifier is not sufficient tenant proof.
4. Actor, assignee, sender, recipient, payer, payee and custodian identifiers need a consistent identity-reference strategy while preserving cross-organisation workflow semantics.
5. Database-authenticated tenant context remains undecided. No policy may trust an arbitrary application-set GUC. A connection broker or signed context verifier requires a concrete threat model, supported primitive, key lifecycle and independent review before implementation.
6. Persistent RLS and role migrations remain blocked until the complete object inventory and trusted context are approved. No partial rollout is acceptable.


## 10. Canonical ownership paths confirmed in current application source

A source review of `commercial_lot_authority.py`, `commercial_work_authority.py`, `journey_api.py`, `work_api.py` and `transaction_api.py` establishes the following existing application-level scope paths. These are implemented request guards, not database-enforced tenant isolation:

| Resource | Current canonical scope path | Guardrail / limitation |
|---|---|---|
| Lot | `lots.id -> commercial_lot_scope.lot_id`; scope binds `organization_id` and `owner_id` | Runtime guard also requires `lots.producer_id = scope.owner_id`. Cross-tenant compliance review is a separate exact lot/reviewer/reviewer-organisation active grant. |
| Journey | `journeys.id -> commercial_journey_scope.journey_id`; scope binds `organization_id` and `owner_id` | Runtime guard requires `journeys.stakeholder_id = scope.owner_id`; no fallback to legacy unscoped journey records. |
| Work task | `work_tasks.journey_id -> journeys.id -> commercial_journey_scope` | Task visibility follows the scoped parent journey; callers cannot establish scope by task ID alone. |
| Outcome/evidence | Task and journey scope plus commercial task-evidence bindings and manifest/receipt paths | Generic evidence entity IDs remain polymorphic and are not independently tenant proof. |
| Handover | `handovers.id -> commercial_handover_scope`, binding task, journey, organisation, sender and recipient | Recipient path validates actual recipient and sender, parent task/journey, and sender/recipient fields; recipient visibility is not granted by sender ownership alone. |

The above resolves an important *application-level* ownership convention for commercial records: the scope tables are the canonical mapping for lots and journeys, and child work derives scope through the journey. It does **not** establish a database constraint against mismatched scope rows, a tenant-bound DB login, or RLS. The existing scope relations use single-column foreign keys in several places and do not yet prove all cross-column tenant/parent consistency.

## 11. Required schema integrity work before tenant RLS

The following is the selected engineering direction for a future reviewed migration, subject to full migration-chain and live/disposable catalog reconciliation:

1. Preserve `commercial_lot_scope` and `commercial_journey_scope` as canonical owner mappings; do not add a second independent `organization_id` source to `lots` or `journeys` without a migration proving parity and write-path compatibility.
2. Add database-enforced composite candidate keys and composite foreign keys so a lot/journey scope's owner belongs to the stated organization. The intended relation is `(owner_id, organization_id) -> users(id, organization_id)`; this requires a matching unique constraint on `users`.
3. Ensure child rows cannot claim a task, handover, outcome or evidence scope that conflicts with the parent journey's organization. Prefer composite keys where the relationship is stable; use a typed parent registry or separate typed foreign keys for polymorphic evidence/audit records rather than trusting arbitrary `entity_id`.
4. Enforce sender/recipient party organisation and task/journey linkage at the database boundary, preserving the current exact-party acceptance model.
5. Treat legacy unscoped records as quarantined for reconciliation, not as implicitly owned by the requesting principal. Do not backfill ownership from producer/stakeholder strings unless each mapping is independently evidenced.
6. Do not implement these constraints until every existing migration and raw SQL write path is reconciled. The test gate remains closed per the current engineering-first instruction.

## 12. Current increment boundary

This source review confirmed existing application-level canonical paths and identified the next database integrity work. No schema migration, database DDL/DML, RLS policy, role, credential or production authorization change was made. The catalog utility remains unexecuted. No tests or workflows were run.


## 13. ORM–migration–write-path reconciliation: commercial ownership integrity

This increment is a bounded source review, not a complete schema certification. The branch tree contains a sequentially named Alembic series from `0001_aranya_initial.py` through `0033_forest_identity_consent.py`. The review inspected the initial revision, commercial revisions 0024–0033, current `backend/app/db.py`, and the commercial journey/work/handover API and authority modules. Revisions 0002–0023 and the full repository-wide raw SQL/write surface have not yet been reconciled. No migration replay or catalog query was run.

### 13.1 Confirmed table/relationship matrix

| Domain object | ORM / migration evidence | Current application write/read path reviewed | Integrity status and engineering implication |
|---|---|---|---|
| User / organization | `users.id` primary key; `users.organization_id -> organizations.id`; no reviewed composite unique on `(id, organization_id)` | Principal resolution and active-party checks in commercial authority modules | User-to-organization membership is represented, but the composite candidate key needed by downstream composite FKs is not yet present in reviewed metadata. |
| Lot / lot scope | `lots.producer_id` is a non-FK string; `commercial_lot_scope.lot_id -> lots.id`, plus independent `organization_id -> organizations.id` and `owner_id -> users.id` | `commercial_lot_authority.py` requires `lots.producer_id = scope.owner_id`; exact review grant checked separately | No database constraint currently proves scope owner belongs to scope organization or that producer identifier resolves to that user. Scope creation/write path was not located in this bounded API review. |
| Lot review grant | `(lot_id, reviewer_id)` primary key; reviewer organization is a separate FK | `commercial_lot_authority.py` requires active exact lot/reviewer/reviewer-org grant and authority reference | Database does not prove reviewer belongs to reviewer organization. Keep cross-organization grant semantics exact; do not replace with broad tenant membership. |
| Journey / journey scope | `journeys.stakeholder_id` is a non-FK string; `commercial_journey_scope.journey_id -> journeys.id`, with independent organization and owner FKs | `journey_api.py` inserts journey and scope in one session; authority requires stakeholder equals scope owner | No database constraint proves owner belongs to scope organization or stakeholder resolves to the same user. |
| Work task | `work_tasks.journey_id -> journeys.id`; `assigned_to` is a nullable string, not a user FK | `work_api.py` creates tasks only after scoped journey lookup; task reads derive scope through journey | Parent scope is enforced in application queries; assignee identity and any task-to-organization denormalization remain unmodeled at DB boundary. |
| Outcome | `work_outcomes.task_id -> work_tasks.id`; legacy `evidence_id` is a nullable string | `work_api.py` creates an outcome after scoped task and evidence-manifest checks | A task FK exists, but the optional legacy evidence identifier is not itself a typed FK. |
| Outcome manifest | `outcome_id -> work_outcomes.id` and `task_id -> work_tasks.id` are separate FKs | `work_api.py` writes manifest in same transaction as outcome; review path verifies task/outcome linkage | No composite FK proves the manifest task is the task of its referenced outcome. |
| Task evidence | `evidence_id -> evidence_objects.id`, `task_id -> work_tasks.id`, `organization_id -> organizations.id`, `owner_id -> users.id` are independent references | `work_api.py` writes evidence object and task binding in one transaction; retrieval checks task, owner and organization | DB does not prove owner belongs to organization, or that task's journey scope belongs to that owner/organization. Evidence object's polymorphic `entity_id` has no FK. |
| Outcome review | Outcome, task, evidence binding, reviewer and reviewer organization are independently referenced | `work_api.py` checks outcome belongs to task and loads exact evidence/manifest/grant before recording | No composite constraints currently prove outcome-task-evidence consistency or reviewer membership in reviewer organization. |
| Task review grant | Task and reviewer are key/FK references; reviewer organization is a separate FK | Review authority path uses exact task/reviewer/reviewer-org grant | Reviewer membership and parent task scope are application-level checks, not composite DB constraints. |
| Handover / handover scope | Handover task FK; scope has handover PK, unique task FK, journey-scope FK, organization FK, sender and recipient user FKs | `transaction_api.py` writes handover and scope atomically; recipient path validates sender, recipient, task, journey, organization and packet | Individual FKs do not prove scope task belongs to scope journey, journey belongs to scope organization, or sender/recipient belong to that organization. |
| Handover acknowledgement | Handover packet FK; recipient user FK; packet digest | `transaction_api.py` checks exact recipient and packet digest before recording | No composite FK binds acknowledgement recipient to the scope's recipient or digest to the current packet row. |
| Audit/evidence/network references | `audit_events.entity_id`, `evidence.entity_id`, `evidence_objects.entity_id`, and `network_links.evidence_id` are generic string references | Multiple domain modules use evidence/audit records; exhaustive write-path inventory remains open | These are polymorphic references, not referentially or tenant-integrity-safe parent links. A typed parent registry or typed relation tables are required before DB isolation can rely on them. |
| Settlement parties | `payer` and `payee` are strings; task/outcome have individual FKs | Settlement write path was not fully reconciled in this increment | Do not silently reinterpret these fields as user IDs or tenant ownership; establish party type and identity semantics first. |

### 13.2 Observed write-path boundaries

- `journey_api.py`: creates `JourneyRecord`, flushes it, creates `CommercialJourneyScope`, then commits. The two rows share a transaction, but the database does not enforce owner/organization/stakeholder cross-column equality.
- `work_api.py`: creates a task after a scoped journey lookup. Task evidence creation writes `EvidenceObjectRecord` and `CommercialTaskEvidence` in one transaction. Outcome creation writes outcome and optional manifest in one transaction. These are application transaction guarantees, not relational composite guarantees.
- `transaction_api.py`: creates handover and `CommercialHandoverScope` in one transaction, with sender/recipient and task/journey/org checked by the API. Acceptance checks the actual recipient and packet digest. These checks are not all represented as composite foreign keys.
- `commercial_lot_authority.py` and `commercial_work_authority.py`: enforce object-level application scope and exact grants. They do not turn the current database role into a tenant-authenticated principal.
- This is not a repository-wide enumeration of every ORM write, SQL text execution, worker, probe, migration function or direct database client. That work remains open.

### 13.3 Constraint design candidates — not yet implemented

1. Add a candidate unique key on `users(id, organization_id)`, then use composite foreign keys from scope and reviewer/party rows where organization membership is a true invariant.
2. For lot and journey scope, enforce `(owner_id, organization_id) -> users(id, organization_id)`; separately decide whether `producer_id` and `stakeholder_id` can be migrated to typed user FKs without breaking historical records.
3. For handovers, add stable candidate keys on the relevant parent tuples and composite FKs tying `(task_id, journey_id)` to the task's actual journey, and tying sender/recipient to the required organization. Confirm whether recipient may ever be in a different organization before enforcing same-org membership; current reviewed API checks require same-org active party.
4. For outcomes and manifests/reviews, add composite candidate keys/FKs so the referenced outcome, task and evidence binding must describe the same task. Do not assume a standalone `outcome_id` FK plus standalone `task_id` FK is sufficient.
5. For task evidence, bind the evidence row to the task's canonical journey owner/organization through a database-verifiable relation. Preserve content hash, evidence type and payload integrity constraints already present.
6. Bind handover acknowledgements to the scope recipient and packet digest with composite keys/FKs, preserving immutable receipt semantics.
7. Design a typed parent model for audit/evidence and replace generic entity references incrementally. Do not create a catch-all FK to a polymorphic ID.
8. Resolve actor, assignee, sender, recipient, payer, payee and custodian identifier types before adding identity FKs. Preserve cross-organization review and sender/recipient transfer semantics.
9. Before any constraint migration, reconcile all writes including direct SQL, worker code, migration triggers/functions, lab/probe modules, import paths and legacy fixture data. Plan explicit quarantine/reconciliation for rows that do not satisfy the new invariants; no inferred ownership backfill.

### 13.4 Migration and implementation boundary

The inspected commercial revisions establish the current schema lineage for lot scope, journey/handover scope, task evidence, outcome manifests, handover packets, commercial identity, review grants, grant receipts and forest identity/consent. The initial revision establishes the core lot, organization, user, journey, task, outcome, handover, settlement and generic evidence tables. This does not certify revisions 0002–0023, all trigger/function behavior, or live catalog parity.

No migration, DDL/DML, RLS policy, role, grant, credential, production authorization change or data repair was made. No tests, workflows, migration replay, inventory command or database probe was run. The constraints above are engineering candidates pending full source reconciliation and a later reviewed migration plan.


## 14. Forest jurisdiction, statutory authority and spatial evidence boundary

A source review of revisions `0002`, `0003`, `0008`, `0012`, and `0019`–`0023`, plus `forest_context.py`, `forest_rbac.py`, `spatial_workspace.py`, `spatial_assessment.py` and `statutory_policy.py`, establishes the following:

### 14.1 What is implemented in source

- `forest_units` is an organization-scoped parent tree. Its primary key is `(organization_id, id)`; `parent_id` is constrained back to `(organization_id, id)`, preventing cross-organization parent links. A self-parent check is present.
- `forest_context_grants` maps a user to an organization/unit tuple; subsequent role-specific grants and ASU-set grants use composite references to the organization/unit context.
- Wildfire observations and the synthetic incident/response/execution/closure/recovery chain bind source observation, organization, unit, actor and evidence digests through composite keys and checks. The migrations explicitly constrain these workflow records as simulated/synthetic.
- ASU sets are organization/unit scoped; set grants bind to both the set and the underlying forest-context grant.
- Spatial grants are organization/unit/user scoped and require the corresponding forest context grant.
- The synthetic spatial envelope stores integer `min_x/min_y/max_x/max_y` bounds in a bounded local grid. Synthetic set points are tied to the envelope and ASU set through composite FKs.
- Spatial workspace and assessment code use PostGIS `ST_MakeEnvelope` / `ST_SetSRID` with SRID 0 for containment of these synthetic local-grid coordinates. The assessment is deterministic evidence assembly and explicitly not fire inference.
- `statutory_policy.py` describes itself as a pure synthetic readiness policy, not an authorization service. `forest_rbac.py` assigns no role to `statutory:approve`.

### 14.2 What is not established

- The `forest_units.kind` column is a free string in the inspected migration. The current schema does not itself establish an authoritative, validated division → range → sub-range → beat hierarchy or a statutory reserve/protected-area taxonomy.
- A parent tree and context grant are not proof of statutory jurisdiction, delegated powers, land ownership, boundary notification, or the identity of the competent authority.
- The inspected spatial tables are synthetic local-grid envelopes and points, not authoritative geographic polygons, surveyed coordinates, official cadastral/forest boundaries, or operational geospatial layers.
- SRID 0 local-grid containment must not be described as geographic distance, area, geodesic containment, map alignment, or field-verified jurisdiction.
- Satellite fixture ingestion/comparison is fixture-bound and does not establish authoritative satellite-provider integration, calibrated fire detection, operational alerting, or scientific validation.
- The current statutory readiness model is a synthetic evidence checklist. It does not decide legal applicability, issue a statutory sanction, authorize field action, or replace an officer's recorded statutory decision.

### 14.3 Engineering direction

1. Preserve `forest_units` as an organization-scoped administrative container only until the authoritative MP Forest Department hierarchy and its official identifiers are sourced.
2. Introduce a versioned jurisdiction model only after documenting official hierarchy types, parent/child rules, reserve/protected-area overlays, effective dates, boundary provenance and the competent authority for each decision. Do not infer statutory authority from a unit's parent chain.
3. Model three separate dimensions: administrative jurisdiction, infrastructure/asset location and statutory decision authority. Each requires its own source, custodian, validity period and evidence.
4. Spatial production layers must declare CRS/SRID, coordinate epoch where relevant, geometry type, accuracy/scale, source agency, survey or notification reference, effective date, transformation lineage and independent acceptance. Synthetic SRID-0 fixtures must remain segregated and visibly labelled.
5. Keep statutory policy evaluation pure and advisory. A statutory action requires a separate authenticated authority record, delegated-power basis, human decision, evidence packet and immutable receipt; role membership alone is insufficient.
6. Do not promote satellite fixtures or simulated wildfire observations to operational evidence. Provider adapters, calibration, quality controls, uncertainty, independent validation and field acceptance are separate engineering gates.

No jurisdiction tables, statutory authority grants, geographic boundaries or field records were added in this increment. This is a source-grounded architecture decision and evidence boundary, not a claim of official departmental acceptance.


## 15. Database tenant-context trust boundary — source review and decision gate

A bounded source review of `db.py`, `auth.py`, `managed_identity_token.py`, `managed_identity_resolution.py`, `db_security_probe.py`, `db_login_probe.py` and `runtime_config.py` clarifies the present boundary:

### 15.1 Current runtime

- `backend/app/db.py` constructs one process-global SQLAlchemy engine from `RUNTIME.database_url` and one shared `SessionLocal` factory. The reviewed runtime does not route requests to tenant-specific database credentials or pools.
- Application authentication verifies a bearer token and constructs a `Principal(user_id, organization_id, role, ...)`. Managed forest identity verification additionally checks issuer, audience, EdDSA signature, epoch and a current canonical identity resolver. This is application-side identity verification; it does not cryptographically bind PostgreSQL's current session to the tenant.
- No reviewed request path establishes an unforgeable database tenant identity before every tenant-scoped query.
- A session variable/GUC populated from `Principal.organization_id` by the application would remain caller-writable under a shared runtime login. A policy that trusts that value alone is rejected.

### 15.2 Existing lab evidence — strictly bounded

- `db_security_probe.py` contains rollback-only synthetic role/RLS checks using temporary roles, policies and synthetic rows. It does not create persistent runtime roles or policies.
- `db_login_probe.py` contains a synthetic direct-login experiment with temporary tenant-specific LOGIN roles, random in-process passwords, temporary RLS policies, and API checks. It is a lab qualification path, not a production connection broker, credential lifecycle, or deployed runtime configuration.
- Neither probe has been run on this increment/current head. Their source code is not evidence of live Neon roles, policies, login separation, or production tenant isolation.

### 15.3 Option assessment

| Option | Security property required | Operational cost / unresolved issue | Current decision |
|---|---|---|---|
| Tenant-bound database login plus connection broker | PostgreSQL derives tenant identity from authenticated database role/session; application cannot choose arbitrary tenant role or assume role without broker-held authority | Per-tenant credential issuance, rotation/revocation, pool isolation, connection exhaustion, fail-closed routing, cross-tenant worker access, and broker compromise boundary must be designed. Existing direct-login probe is only synthetic. | Viable candidate for a lab architecture; not implemented or approved for production. |
| Signed tenant context verified inside PostgreSQL | DB must independently verify issuer, tenant, actor, domain, role, epoch, expiry, audience and revocation; application must not be able to mint or alter claims | Requires a supported database-side verifier and independent key custody/rotation, replay resistance, canonical serialization, revocation freshness, function privilege hardening and operational recovery. App-side EdDSA verification alone is insufficient for RLS. | Not approved until a concrete DB-verifiable cryptographic primitive and key-custody model are proven. |
| Shared login plus caller-set GUC | Would require GUC value to be unforgeable to the request/application role | A caller with the shared login can set or replace ordinary custom GUC values; policies trusting them can be bypassed by arbitrary tenant claims. | Rejected as a sole tenant authorization boundary. |

### 15.4 Required decision evidence

Before implementing persistent RLS, prepare a threat model covering application compromise, SQL injection, arbitrary SQL under the runtime login, connection-pool reuse, background workers, migrations, support/admin access, cross-tenant review, emergency access, credential rotation and revocation. The selected mechanism must demonstrate:

1. The request cannot select or forge another tenant's database identity.
2. Every pooled connection is reset and re-bound safely; no previous tenant context can leak.
3. Tenant and actor identity are bound to domain, role, epoch, expiry and revocation semantics.
4. Cross-tenant review and sender/recipient handover are explicit, exact-grant exceptions, not broad RLS bypasses.
5. The migration owner, runtime login, function owner, BYPASSRLS status, table owner and FORCE ROW LEVEL SECURITY behavior are specified and independently reviewed.
6. Workers, scheduled processes, import jobs, read replicas and operator tools have explicit identities and policies.
7. Failure of the broker/verifier, stale identity state, unavailable key material or unknown tenant must fail closed.

No option is selected in this increment. Do not create persistent roles, policies, grants, tenant credentials or broker services until the threat model and supported mechanism are approved. No live database or environment was accessed.


## 16. Full Alembic revision-chain source review and forest write-path inventory

The source review now covers all 33 checked-in Alembic revision files from `0001_aranya_initial.py` through `0033_forest_identity_consent.py`. This is source inspection only: no revision was executed, replayed or compared to a live database catalog.

### 16.1 Revision-family reconciliation

| Revision range | Source-defined scope | Integrity controls observed | Remaining qualification |
|---|---|---|---|
| 0001 | Core lots, users, organizations, networks/links, journeys, tasks, outcomes, handovers, settlements, evidence/audit | PKs and selected single-column FKs; baseline metadata frozen independently of mutable ORM | Core commercial ownership fields remain largely string or independent FK references; catalog parity not verified. |
| 0002–0003 | Forest organization/unit context, wildfire observations | Organization-scoped forest unit hierarchy and context grants; observation bound to unit/actor | Official jurisdiction meaning is not established by the hierarchy. |
| 0004–0007 | Virtual device keys/receipts, wildfire review, deployment dossiers/reviews | Composite organization/unit/actor grants; uniqueness/check constraints; reviewer and dossier scope links | Device registration/approval identity and authority still partly application-controlled; review receipt has standalone user reference in observation review. |
| 0008–0012 | ASU sets, device binding/provisioning/reception, synthetic spatial envelope and points | Composite scope/grant references, bounded coordinates, device lifecycle constraints | Spatial geometry is synthetic integer local-grid, not authoritative CRS or GIS. Revision 0009 includes temporary table backup and raw SQL mutation as a controlled data migration; it was inspected, not run. |
| 0013 | Evidence immutability and narrow lifecycle guards | PostgreSQL trigger functions reject update/delete/truncate except specific field-preserving transitions; SQLite update/delete triggers | SQLite path does not install a truncate trigger. Guard functions are not tenant RLS. Device-key `active` transition remains authorization-controlled by application code. |
| 0014–0016 | Satellite fixtures, gateway diagnostics, gateway read grants | Composite unit/set/grant links, hash/size checks, append-only receipt guards and limited key approval/revocation transitions | Satellite/gateway artifacts are explicitly fixture/diagnostic evidence; not authoritative provider/field validation. PostgreSQL and SQLite trigger behavior differ; no runtime database behavior was tested. |
| 0017–0018 | Advisory simulation receipts and task event ledger | Composite actor/unit/set/run receipt FK; state/hash checks; append-only trigger guards; task event FK to exact simulation receipt | Simulation only; no autonomous or operational worker authorization. PostgreSQL and SQLite guard implementation differs. |
| 0019–0023 | Synthetic incident opening, response assignment/execution, closure and recovery | Composite observation/unit/digest/actor/grant bindings, state-specific checks and append-only evidence controls | Entire lifecycle is synthetic; no field response or statutory authority. |
| 0024–0031 | Commercial lot/journey scope, task evidence, outcome manifest, handover packet, commercial identity and review grants | Application-level exact grants plus selected FKs and digest/receipt constraints | Composite organization/owner/task/party integrity gaps described in section 13 remain. |
| 0032–0033 | Forest identity, consent and dual-session lifecycle | Composite forest context bindings, consent and proof/receipt relationships | Lab/fixture executor is not production identity authorization; no real departmental issuer/key custody proven. |

### 16.2 Raw SQL and transaction-bound write paths identified

The source review located direct SQL writes beyond ORM operations. This is a high-level inventory of the principal paths inspected, not a complete enumeration of every statement in all 201 Python modules.

| Path | Write mechanism and target | Scope / transaction control observed | Qualification gap |
|---|---|---|---|
| `wildfire_observation.py` | Parameterized SQL insert into `wildfire_observations` | Explicit transaction and forest context query; unique client event semantics | Source actor/context relationship must be reconciled against every caller and DB FK. |
| `wildfire_review.py` | SQL insert into `wildfire_review_decisions` | Locks eligible observation and checks authority before recording | Reviewer-to-organization identity is not directly represented as a composite FK in the review row. |
| `wildfire_incident.py`, `wildfire_response.py`, `wildfire_closure.py`, `wildfire_recovery.py` | SQL inserts into synthetic incident/response/execution/closure/recovery ledgers | Per-operation authority/grant and source digest checks; transaction locks; append-only triggers | Synthetic-only; must remain segregated from operational dispatch and statutory actions. |
| `device_provisioning.py` | SQL inserts and lifecycle updates to device key/provision records | Grant/action checks, explicit transaction and DB trigger-limited lifecycle | Trigger protects immutable key fields but the allowed active transition is application-authorized. |
| `gateway_diagnostics.py` | SQL inserts and approval/revocation updates; diagnostic receipt inserts | Scoped gateway grant and DB trigger-limited transition | Synthetic diagnostics only; identity/role authorization still depends on application and grant logic. |
| `advisory_ledger.py`, `advisory_tasks.py` | SQL inserts into append-only simulation receipt/task event tables | Caller-owned explicit transaction, scoped actor/unit/set, stable isolation and receipt linkage | Internal simulation modules; no external worker, operational action or automatic retry. |
| `deployment_dossier.py`, `dossier_review.py` | SQL insert dossier/review; update one-time review request timestamp | Forest context/grant authorization, transaction locks and immutable-field trigger | Synthetic dossier workflow; no actual statutory submission/approval. |
| `journey_api.py`, `work_api.py`, `transaction_api.py` | ORM inserts/updates for journey/scope, tasks, evidence, outcomes, handovers, packets and acknowledgements | Shared transaction and application scope checks | Cross-column consistency remains incompletely enforced by composite DB constraints. |
| `main.py` commercial routes | ORM lot/scope/evidence/audit writes and evidence review transitions | Current commercial identity, scoped lot, exact review grant and shared transaction | Core audit/evidence entity IDs remain polymorphic; lot producer remains string. |
| `evidence_objects_api.py` | ORM evidence-object insert plus external object-store upload | Scoped lot check before storage and DB insert | Object-store write precedes DB commit; failure/rollback can orphan a stored object. Generic `entity_id` has no typed FK, and the endpoint is lot-scoped only. |
| `network_api.py` | ORM network and network-link inserts | Active commercial identity and same-organization source/target checks | Link `evidence_id` is intentionally rejected when non-null; DB schema does not independently enforce same-organization network links or typed evidence relation. |
| `site_design_api.py`, `measurement_monitor.py` | SQL reads and explicit transactions | Synthetic-only, scoped context and bounded output | Read-only paths; they do not establish persistent tenant RLS. |
| `department_dossier.py`, `department_read.py` | Synthetic app construction and read-only identity/catalog checks | Requires configured login and actor match; catalog reader requires read-only transaction | Qualification harnesses only; not deployed production identity broker or operational read service. |

### 16.3 Database integrity and evidence-control distinctions

- Forest workflow tables use significantly stronger composite scope FKs than the initial commercial schema. Preserve these proven relationships; do not flatten forest context into generic tenant columns.
- Append-only triggers are table-specific lifecycle controls. They do not prove that the writer is authorized for a tenant. A database role with permission to insert can still insert a row unless separate role/RLS/privilege policy constrains it.
- PostgreSQL trigger functions and SQLite trigger bodies are not identical. In particular, the inspected SQLite guards omit PostgreSQL's TRUNCATE protection because SQLite has no equivalent TRUNCATE statement. Do not describe these as behaviorally identical without dialect-specific qualification.
- Migration 0009 contains a data transformation that temporarily backs up and updates device receipts while adding ASU set binding. This migration must be reviewed for historical data compatibility before any future replay or migration squash.
- Migrations 0013–0018 and later forest evidence guards use raw DDL/functions/triggers. A future schema inventory must include functions, triggers, privileges, ownership and policies, not just tables/columns/FKs.
- A read-only runtime/catalog check and a source-level migration review are separate evidence classes; neither proves the live production catalog is at the same revision.

### 16.4 Remaining source reconciliation

1. Complete a repository-wide classification of the remaining application modules (including all probes, labs, workers, adapters, imports and background tasks) and map every direct SQL write and ORM mutation to its principal, transaction boundary, tenant scope and target table.
2. Reconcile every ORM table and column to the complete revision chain, including Python defaults versus server defaults, indexes, unique constraints, checks, triggers, functions, and dialect-specific DDL.
3. Reconcile all call sites and data flows for actor/assignee/sender/recipient/payer/payee/custodian fields before adding typed identity constraints.
4. Reconcile external object storage writes with database transactions using an outbox/compensation design; do not assume the current DB transaction can atomically commit S3-compatible storage.
5. Reconcile any raw SQL bypass of ORM validators and any administrative or fixture-only routes accidentally mounted in the production application.
6. Only after this inventory is complete, draft additive integrity migrations with explicit legacy-row handling and separate review. Do not introduce RLS or tenant role migrations in the same change as unresolved schema repair.

No code, schema, DDL/DML, runtime route, object-store behavior, test, workflow, replay or database probe was changed or executed in this increment.


## 17. Application route exposure, runtime modes and bootstrap boundary

A source review of `main.py`, `runtime_config.py`, and `db.py` adds the following release and reachability facts:

### 17.1 Route registration

- Commercial AI, network, journey, work, handover/settlement and evidence-object routers are registered only when `RUNTIME.economy_enabled` is true.
- Forest context and wildfire observation routers are registered when `RUNTIME.forest_enabled` is true; observation router receives the configured `RUNTIME.simulation` flag.
- The synthetic signed-intake, wildfire review/incident/response/closure/recovery, dossier/review, site-design, ASU, device, gateway, measurement, equipment and spatial routers are registered only when all three conditions hold: forest enabled, environment is `development` or `test`, and simulation mode is true.
- Thus those synthetic workflow routers are not mounted by the reviewed source in staging/production mode. This is a source-derived route-registration result, not a live deployment observation.
- `combined_lab` application domain is rejected in managed environments and whenever simulation is false. Staging must remain simulation-only; production rejects simulation mode.
- The app has a commercial identity session-lab read profile installed only when its explicit epoch read key is configured; runtime config restricts that key to an isolated test lab.

### 17.2 Release and schema bootstrap

- `require_release_authority(RUNTIME)` is called at module import and in lifespan. Its current source explicitly rejects production startup with a release HOLD. This is an intentional hard gate, not a successful production readiness result.
- `db.py` constructs a single global engine and session factory. `init_db()` calls ORM `Base.metadata.create_all(engine)` only for SQLite or when `RUNTIME.allow_create_all` is true; managed runtime rejects `allow_create_all` and requires explicit migrations.
- `main.py` invokes `init_db()` at module import in addition to lifespan. The helper's guard means managed PostgreSQL should not be bootstrapped by `create_all`; nevertheless, import-time initialization is a lifecycle concern that should be moved behind explicit app startup/factory boundaries in future engineering, so module import has no schema side effect.
- `check_database` and managed schema readiness are configured for startup/health paths, but no live runtime was started and no catalog/readiness check was run in this increment.

### 17.3 Remaining route-governance work

1. Build a route inventory from the actual app object for each runtime profile (development, test, staging, production) using source-level registration analysis first; any runtime route enumeration belongs in the deferred validation phase.
2. Ensure production route policy is an explicit allowlist of intended domains and methods, not just router registration flags.
3. Move import-time engine/schema initialization behind an explicit application factory/lifespan and make test/lab apps injectable without importing production globals.
4. Verify every fixture, probe, native lab and candidate route is either unmounted or strongly unreachable in managed runtime; the route map above covers the principal synthetic forest routers, not every optional router attached by feature configuration.
5. Keep the production release HOLD intact until independent identity, DB privilege/RLS, statutory authority, spatial evidence and operational acceptance gates are satisfied.

No route, startup, runtime or schema bootstrap code was modified. No application was started, no route was enumerated at runtime, and no database was accessed.


## 18. Exhaustive package path inventory and targeted side-effect review (21 December 2026)

- Inspected the repository tree at `76ec9c39e3627c8e5d6c07103462100fc2b043f3`: exactly 201 Python files directly under `backend/app/`. Added `docs/BACKEND_MODULE_INVENTORY_2026-12-21.md` at commit `d47a12127b894824682906939e38acf708f71d54`, listing every path and placing each in a conservative filename-based review queue. This is path coverage, not a claim that all 201 modules have been read line-by-line or that labels prove reachability.
- Targeted source review reconfirmed that `main.py` calls `init_db()` at import time as well as in lifespan. This is an avoidable import side effect; a future app-factory/bootstrap refactor must first map all entrypoints and import contracts.
- `evidence_objects_api.py` uploads to S3 before committing its metadata row. A later DB failure can orphan the object; random object IDs make client retries non-idempotent. When S3 credentials are absent, the route records an `evidence://` URI with `RECEIVED`, which must not be represented as durable storage. No storage operation was performed.
- Safe evidence-storage remediation needs durable intent/outbox, client idempotency, staged object keys, checksum verification, explicit promotion/compensation, bounded retry/reconciliation and retention policy. Cross-system atomicity must not be claimed. No migration or storage action is authorized by this review.
- `edge_outbox.py` is a bounded local SQLite synthetic queue; `mqtt_runtime.py` can perform network I/O when invoked as a CLI. They are not proof of deployed workers or physical-device integration. Entrypoint, secret, filesystem and egress review remains open.
- `ai_api.py` has process-local rate limits and semaphore capacity; these are not distributed quotas. `network_api.py` enforces same-organization endpoint visibility in application code and rejects evidence binding as not qualified. `journey_api.py` writes journey and scope in one DB transaction. `work_api.py` and `transaction_api.py` rely on parent-scoped application guards and exact handover checks, with DB composite integrity gaps already documented.
- `commercial_identity.py` performs current identity checks against the shared DB connection; `managed_identity_resolution.py` explicitly describes a pre-request snapshot and requires transaction-bound authorization for writes. Neither establishes tenant identity to PostgreSQL itself.
- No tests, workflows, app startup, migration replay, inventory execution, DB probe, or external storage/MQTT operation was performed. The 201-path inventory remains a triage baseline; exhaustive module/call-site tracing and ORM/Alembic reconciliation are still open.


## 19. ORM metadata versus Alembic source reconciliation — 21 December 2026

### Scope and method

- Read `backend/app/db.py` in full and compared its declared core ORM tables and dynamically registered metadata families with the independent migration definitions in revisions `0001`, `0024`–`0033`, plus the forest identity metadata modules. This is source-to-source review only; no Alembic environment was imported, no metadata comparison script was run, no database catalog was queried, and no migration was replayed.
- `db.py` declares 24 conventional ORM tables: the 14 frozen core tables from revision `0001` plus 10 commercial ownership/evidence/handover tables introduced in `0024`–`0028). It additionally registers commercial identity metadata (`0029`), commercial review-grant metadata and documentary links (`0030`–`0031`), and forest identity/consent metadata (`0032`–`0033`).
- Forest operational/context/wildfire/spatial/device/advisory tables from `0002`–`0023` are not declared by the conventional `db.py` ORM models reviewed here. Their migration-owned DDL and raw SQL access paths must remain in the schema ledger; `Base.metadata.create_all` is not a complete representation of the full application schema.

### Findings

1. **Core revision 0001 parity is structurally close, but defaults need explicit classification.** Core columns, key relationships and nullability in the ORM match the frozen baseline definitions reviewed. Several ORM fields have Python/client defaults (for example `users.active`, network `capabilities`/`needs`/`active`, `work_tasks.evidence_required`, and `settlements.currency`) while the frozen migration explicitly warns that Python-side defaults are not DDL defaults. Do not silently convert these to server defaults: determine which write paths rely on ORM insertion and which raw SQL/other clients require database defaults.
2. **Commercial ownership revisions 0024–0028 are represented in ORM classes.** The class definitions cover lot scope/review grants, journey and handover scope, task evidence/review grants, outcome review/manifest, handover packet and acknowledgement. Previously documented composite ownership gaps remain; table presence is not proof of cross-column integrity.
3. **Commercial identity revision 0029 is dynamically registered in db.py.** Its seven metadata tables are defined by a separate helper rather than conventional mapped columns. The source structure aligns with the frozen migration family, but an executable metadata equality check has deliberately not been run.
4. **Commercial review-grant revisions 0030–0031 are dynamically registered.** The ORM helper includes authority/request/approval/receipt/version tables and the documentary-link relation with matching composite constraints/index intent. This remains source-level parity, not catalog proof.
5. **Forest identity revision 0032 and consent revision 0033 use separate application metadata modules.** The modules explicitly describe themselves as metadata contracts/candidates while migrations freeze independent DDL copies. Treat dual definitions as drift-sensitive: future changes must update both sides and add a controlled parity check before schema changes are accepted.
6. **The metadata graph is not the complete schema graph.** Triggers, trigger functions, grants/revokes, immutable-record policies, indexes created outside ORM table declarations, PostGIS extension dependencies, and migration-only operational tables are not captured by simply inspecting `Base.metadata`. The existing source inventory correctly requires a broader object ledger.
7. **Import-time side effects remain material.** `db.py` constructs the engine/session factory at import; `main.py` invokes `init_db()` at import as well as in lifespan. Since `init_db()` may call `Base.metadata.create_all` in eligible local configurations, importing the app can mutate a local database. Managed runtime guards reduce the production risk but do not make import-time schema mutation a sound lifecycle design.

### Required reconciliation before schema changes

- Build a deterministic, offline source-only metadata extractor for each frozen revision and current ORM metadata; compare table/column names, types, nullability, PKs, FKs, unique constraints, checks, indexes and defaults. Keep migration-only objects explicitly classified rather than treating them as missing ORM errors.
- Add an object ledger for views, materialized views, sequences, partitions, extensions, functions, triggers, trigger timing/events, table/function privileges, ownership, RLS policies and default ACLs.
- Classify every default as Python-side, SQLAlchemy server-side, migration server default, trigger-generated or caller-supplied; enumerate raw SQL writers before changing any default.
- Confirm Alembic `target_metadata`, include/exclude filters, schema naming and migration graph configuration against the app metadata without importing production runtime configuration or opening a database connection.
- Keep the frozen revisions immutable. Any parity correction must be additive, historically compatible, reviewed against all raw SQL/ORM write paths, and separately approved before migration implementation.

Status: source review identifies intentional partial ORM coverage and dual metadata definitions; **no full automated parity proof or live catalog parity is claimed**. No schema code or migrations were changed.


## 20. Alembic environment, migration entrypoints and import side effects — 21 December 2026

### Source reviewed

- Read `backend/alembic.ini`, `backend/alembic/env.py`, `backend/app/db.py`, `backend/app/main.py`, `backend/pyproject.toml`, the backend CI workflow, and the API container build/entrypoint source.
- The Alembic configuration sets `script_location = %(here)s/alembic` and `prepend_sys_path = %(here)s`. This anchors the migration directory and backend import path to the configuration file location rather than the caller's current working directory.
- `backend/alembic/env.py` imports `Base` from `app.db` and assigns `target_metadata = Base.metadata`. No `include_object`, `include_name`, schema filter, version-table schema, naming convention, or explicit metadata-selection filter is configured in this environment.
- Offline mode configures Alembic with the URL, literal binds and `compare_type=True`; online mode accepts an explicitly supplied connection through `config.attributes['connection']`, otherwise builds an engine with `engine_from_config` and `NullPool`. The caller-owned connection path is a useful integration seam, but the default online path owns a separate connection lifecycle.
- The offline path still imports `app.db` before deciding which migration mode to use. `app.db` loads runtime configuration, constructs the global SQLAlchemy engine and session factory at import. The engine is not itself a connection, but configuration parsing and engine construction are still application-runtime coupling in the migration environment.
- `main.py` imports the global engine/session factory and calls `init_db()` both at module import and during FastAPI lifespan. The API container starts `uvicorn app.main:app`; this makes the import-time bootstrap path part of the container startup contract. Managed runtime guards reject `create_all`, but local/test configurations may permit it.
- The backend CI workflow invokes pytest and qualification-contract tests; the API container copies the Alembic directory/configuration but its command starts the FastAPI application, not Alembic. The reviewed source tree shows worker modules named `advisory_verify_worker.py`, `commercial_verify_worker.py`, and `lifecycle_verify_worker.py`; their existence alone does not establish scheduled deployment or an active worker process.

### Implications and controls

1. `Base.metadata` is intentionally partial: it does not include migration-owned forest operational tables from revisions `0002`–`0023`, nor trigger/function/privilege/policy objects. Alembic autogeneration against this target must not be treated as a complete schema diff or used to delete objects absent from ORM metadata.
2. No schema filters are configured. Before enabling autogeneration or adding filters, establish the intended schema ownership boundary and explicitly represent migration-only objects; a broad filter could conceal drift, while an unfiltered partial metadata target can mislead operators about the completeness of generated diffs.
3. Importing `app.db` in `env.py` couples migration tooling to application runtime configuration and global engine construction. A safer future design is a side-effect-free metadata module (or metadata factory) that declares models without loading runtime secrets/configuration or constructing engines; Alembic should import that declaration surface only.
4. The FastAPI app should eventually use an explicit app factory and injected database/session dependencies. Schema creation should be an explicit local-only command or migration action, never an import side effect. This must preserve current deployment import contracts and all domain router configuration; do not perform a broad refactor until every entrypoint and caller is mapped.
5. The default online Alembic engine path should be reviewed against the deployment migration runner and its credential/connection ownership. Prefer a single explicit caller-owned connection where orchestration needs coordinated transaction, observability or restricted migration credentials; do not change credentials or run a migration as part of this source review.
6. Worker module names, CI commands and Docker entrypoints must be mapped to actual process definitions, scheduler configuration, import graph and deployment manifests before classifying workers as active, dormant or fixture-only.

Status: Alembic target metadata and migration configuration are source-reviewed. No Alembic module was imported or invoked; no metadata extraction/autogeneration, test, workflow, app startup, migration replay, DB connection/catalog query or runtime mutation was performed. No runtime behavior or live catalog parity is claimed.


### 20.1 Container and worker process topology cross-check

- The root `docker-compose.yml` defines only an `api` service, built from the root Dockerfile, with the API port exposed and restart policy. It does not define a worker, scheduler, migration service, database, or broker.
- The root Dockerfile's selected Wolfi API stage starts `uvicorn app.main:app`. The Debian diagnostic stage has the same API command. Neither declares a separate worker process.
- `compose.lab.yml` is explicitly labelled local simulation only. It defines a disposable PostGIS database, a one-shot `migrate` service running `alembic upgrade head`, an API service, a web service, and an optional MQTT profile. This is a local integrated-lab topology, not evidence of a managed deployment or production scheduler.
- Three worker-named modules were read: `advisory_verify_worker.py`, `commercial_verify_worker.py`, and `lifecycle_verify_worker.py`. They are bounded stdin/stdout document verifiers; they import no application DB/session/runtime modules and declare no network clients. Their docstrings and output fields explicitly limit them to deterministic/synthetic/documentary integrity and deny production authority/provenance claims.
- A separate Python process is not by itself an OS sandbox, tenant boundary, separately administered identity, or durable job queue. The reviewed worker modules contain no scheduler loop or daemon entrypoint beyond a one-document `__main__` stdin invocation. Their actual callers, subprocess resource limits, executable path, environment inheritance, timeout/kill behavior, stderr handling, and process permissions remain to be traced before any isolation claim.
- Worker-named modules and their unit tests are present in the repository, but the default compose and API Docker entrypoints do not launch them as resident services. No external scheduler/deployment manifest was found in the reviewed root tree paths; this is limited source-tree evidence, not proof about an external operator's infrastructure.


## 21. Worker caller, subprocess, MQTT and CI entrypoint trace — 21 December 2026

### 21.1 Verifier workers and actual callers

- `lifecycle_verify_worker.py` is invoked by `infra/qualification/lifecycle_verifier.py`, which is called by the `Networkless restricted verifier container acceptance` step in `.github/workflows/lab-runtime.yml`. The harness reads committed synthetic lifecycle packets from the disposable API/lab database, then runs the verifier image with `--network none`, read-only filesystem, UID/GID 10002, dropped capabilities, no-new-privileges, PID/memory/CPU limits, and no DB/JWT/lab credentials. The CI host and Docker daemon remain the trust root; this is not independently administered production attestation.
- `commercial_verify_worker.py` is invoked by `infra/qualification/commercial_verifier.py`, called by the `Networkless commercial documentary integrity verifier` workflow step. The script reads the exact API image/container identity, exports two committed synthetic documentary packets through `commercial_verifier_snapshot.py`, then executes the integrity worker and embedded signer/relying-party checks in a separate `--network none`, read-only, UID/GID 10002, capability-dropped, no-new-privileges, resource-limited container. The integrity worker receives no DB/JWT/lab credentials. The snapshot exporter opens a repeatable-read, read-only DB transaction and constrains the subject to fixed synthetic owner/organization identities.
- Important exception: the commercial verifier harness has an optional field-fixture path. In the workflow, `ARANYA_COMMERCIAL_FIELD_FIXTURE_IMAGE`, `DATABASE_URL` and `ARANYA_JWT_SECRET` are supplied to the harness process. It launches a separate fixture image sharing the API container's network namespace and passes the DB/JWT credentials to that fixture for field-packet preparation. The networkless verifier itself still runs without credentials/network; the field-fixture process is a different trust boundary and must not be conflated with the isolated verifier.
- `advisory_verify_worker.py` has no invocation in the reviewed workflow or the reviewed verifier harnesses. No active service or caller has been established. Classify as **unreferenced in reviewed entrypoints; caller/orphan status unresolved**, not as a deployed worker or definitively dead code.
- The three worker modules are not resident daemons. Their one-document stdin/stdout interfaces do not provide job durability, retries, queue ownership, scheduling, tenant identity, or independent administration.

### 21.2 Synthetic MQTT lab process chain

- The `Native TLS MQTT device provisioning, telemetry and review journey` step in `.github/workflows/lab-runtime.yml` builds a separate MQTT fixture image from the exact API image, confirms the running API image identity, then launches `python -m app.lab_demo --mqtt` in that fixture while sharing only the disposable API container's network namespace. The fixture receives the lab DB URL/JWT secret and explicit test/simulation flags; it is not the API container filesystem.
- `lab_demo.py` requires integrated test simulation on PostgreSQL, checks database readiness and exact database/user identity, obtains an advisory transaction lock, and seeds a previously empty synthetic organization/unit/users/grants/device/evidence store. It then uses loopback HTTP bearer tokens to exercise the API, stages a temporary SQLite outbox, sends/replays synthetic device packets and records synthetic review outcomes. These are fixture writes to the disposable lab DB; never treat this CLI as a production bootstrap.
- `mqtt_acceptance.py` is called only through `lab_demo --mqtt` in the reviewed workflow. It requires root in the disposable Linux fixture, creates ephemeral TLS certificate/private key, broker passwords, ACL and config under a temporary directory, starts a local Mosquitto broker with `Popen`, runs negative/positive ACL probes, forks a bridge process, and terminates/kills child and broker in cleanup. Temporary credential material is mode-restricted and the directory is temporary; the broker is loopback-bound. This is a CI-only local broker harness, not an externally hosted broker or a production MQTT service.
- `mqtt_runtime.py` provides transport helpers and a separate CLI (`acl`, `bridge`, `drain`). The CLI reads a caller-supplied config file and selected environment variables for broker passwords/operator tokens; `bridge` can run continuously and `drain` can send queued data over MQTT. It can therefore perform network I/O and credential reads when explicitly invoked. No default API Docker/Compose service or reviewed workflow step launches this CLI as a daemon; the CI harness imports its helpers in-process.
- `edge_outbox.py` provides a persistent local SQLite queue and a CLI that can drain it through a loopback HTTP API using `ARANYA_LAB_TOKEN`. It creates/chmods local queue files and can mutate remote lab API state when invoked. No default deployment service or reviewed workflow step invokes this CLI; the synthetic `lab_demo` creates a temporary queue directly through the class API.

### 21.3 Workflow and operational classification

- `.github/workflows/lab-runtime.yml` runs on every pull request and manual dispatch. It is a broad native integration/acceptance pipeline: Docker Compose config/build, PostgreSQL/PostGIS migrations and probes, API/frontend startup, HTTP/browser tests, MQTT fixture, backup/restore, identity, wildfire, commercial and verifier acceptance. The workflow's presence and source commands do not prove any run passed; this review did not dispatch it or execute its commands.
- `.github/workflows/ci.yml` runs on main pushes and pull requests and executes backend pytest, frontend npm/build tests and qualification contract tests. It is not a runtime worker scheduler.
- Root `docker-compose.yml` and Docker API image continue to define API only. `compose.lab.yml` defines the explicitly disposable DB/migrate/API/web/MQTT fixture stack. No managed worker/scheduler/cron/service manifest was identified in the reviewed tree. This is bounded repository evidence, not proof that no external operator has an out-of-repository scheduler.
- `run_testclient_probe.sh` launches a separate paired testclient image sharing only the disposable API network namespace and explicitly passes lab DB/JWT credentials with test/simulation flags. It is a CI harness for HTTP-enabled probes, not an API service or production deployment component.

### 21.4 Open caller-trace work and safety controls

1. Complete repository-wide reference tracing for every `*_probe.py`, `*_lab.py`, `*_worker.py`, and `__main__` block; current conclusions are grounded in the reviewed workflow, harness, CLI and module sources, not a completed static call graph for all 201 top-level app modules.
2. Identify whether `advisory_verify_worker.py` is intentionally reserved or should later be removed; do not remove it until all package, script, test and documentation references are exhaustively checked.
3. Define explicit process policy for any future worker: fixed executable/arguments, bounded stdin/stdout/stderr, timeout and kill escalation, resource ceilings, environment allowlist, read-only mounts, no credentials by default, no network by default, process identity, audit receipt and retry/idempotency semantics.
4. Keep MQTT broker/bridge/drain, edge queue, and lab demo classified as simulation/qualification tools until independently provisioned devices, trust anchors, broker tenancy, network egress, secret lifecycle, durable queue operations, device revocation and field acceptance are demonstrated.
5. No runtime entrypoint was executed in this review. No Docker command, broker, subprocess, CLI, API request, DB query, fixture seeding, migration, test or workflow was run.

Status: WORKER CALLERS PARTIALLY TRACED — LIFECYCLE AND COMMERCIAL VERIFIERS CI-ONLY — ADVISORY VERIFIER CALLER UNRESOLVED — MQTT AND OUTBOX CLIs SOURCE-REVIEWED — NO DEPLOYED WORKER/SCHEDULER EVIDENCE — REPOSITORY-WIDE STATIC CALL GRAPH STILL OPEN.

## 22. Backend module-to-runtime execution surface — source review increment

### Scope and inventory boundary

- The current branch tree contains 201 Python files directly under backend/app/. This confirms the previously documented top-level path count at the current branch snapshot; it does not count nested Python packages or scripts elsewhere.
- Added backend/tools/source_execution_map.py, a deterministic, read-only AST inventory utility. It parses Python source without importing target modules or executing them and emits JSON or a summary of imports, route decorators, __main__ guards, literal environment-key lookups and selected database/subprocess/network/filesystem/object-storage/scheduling call-name signals.
- The utility was not run in this increment, in accordance with the test/validation hold. Its output is a triage aid only: dynamic imports, aliases, indirect calls, decorators outside its recognized set, string-built SQL, framework dependency injection, and cross-language/workflow invocation may be missed. Signal names can be false positives and absence of a signal is not proof of no side effect.

### Source-reviewed module groups and actual surfaces

1. **Application and identity boundary:** main.py, auth.py, runtime_config.py, db.py, forest_context.py, forest_rbac.py, and managed_identity_resolution.py. Authentication constructs application principals; forest context reads the current org/unit/user/role grant from the DB; forest RBAC is default-deny and does not grant statutory approval or device activation. Runtime config rejects combined_lab in managed runtime and restricts integrated lab to test PostgreSQL configuration. The global DB engine/session and import-time init_db() lifecycle risks remain as documented in sections 19–20.
2. **Commercial HTTP write surfaces:** evidence_objects_api.py, network_api.py, journey_api.py, work_api.py, and transaction_api.py. These are router modules mounted by main.py only when the economy domain is enabled. They perform ORM writes to lots/evidence/network/journey/task/outcome/handover/acknowledgement paths and depend on application-level principal and parent-scope checks. Journey plus scope are created in one transaction; work and handover flows bind child records in application logic. Existing schema-level cross-tenant composite-integrity gaps remain. Evidence object upload still calls S3 put_object before committing metadata, leaving the previously documented orphan-object/retry/idempotency gap.
3. **Forest HTTP and migration-owned SQL surfaces:** wildfire_observation.py, wildfire_review.py, device_provisioning.py, gateway_diagnostics.py, and measurement_monitor.py build routers using raw SQL against migration-owned forest tables. Observation, review, device and gateway operations are guarded by current principal/context and simulation-specific role/action checks; writes append or transition synthetic fixture records. These source paths do not prove production field integration, official authority, or live acceptance. The statutory approval action remains denied by the reviewed RBAC map.
4. **Edge, sensor and interoperability surfaces:** modbus_read_adapter.py, register_adapter.py, fsi_adapter.py, sensor_measurement.py, edge_adapter.py, virtual_edge.py, mqtt_link.py, mqtt_runtime.py, edge_outbox.py, and diagnostic_delivery.py. The reviewed Modbus/register/FSi adapters are parsers/normalizers and explicitly avoid direct serial/network hardware I/O. virtual_edge.py can perform loopback HTTP delivery when its CLI is invoked. edge_outbox.py creates/chmods a local SQLite queue and can mutate a lab API during drain. mqtt_runtime.py reads configured secrets and connects/publishes/subscribes to an MQTT broker when its CLI is invoked. These are simulation/adapter tools, not evidence of deployed sensor, gateway or broker infrastructure.
5. **Spatial qualification surface:** spatial_postgis_probe.py is an explicit executable probe that connects using the global engine, inserts and later deletes disposable synthetic organizations, users, hierarchy, grants, envelope and point rows, checks PostGIS SRID 0 containment, and can issue loopback HTTP requests. It is a destructive-capable fixture tool despite its synthetic scope; it must only ever be run against a confirmed disposable database. It was not executed in this increment.
6. **Pure policy/domain helpers:** state.py, regulatory.py, provenance.py, intent.py, and forest_rbac.py are predominantly in-memory state, rule evaluation, chain-shape validation, intent parsing and permission maps. Their outputs are not independent legal determinations, authoritative provenance verification, or statutory decisions.

### Runtime reachability and unresolved boundaries

- Router modules above are only reachable through the main.py registration gates and their respective domain/simulation settings. A module's presence in the package does not imply a route is mounted.
- The reviewed root API container starts Uvicorn; local simulation composition and CI harnesses invoke selected labs/probes separately. No managed scheduler/worker service has been established from the reviewed repository manifests.
- This increment reviewed representative high-risk route, identity, domain, edge and spatial modules; it did not read every one of the 201 module bodies line-by-line and did not construct a complete transitive import/call graph. The earlier filename-only inventory is still not a complete audit.
- Remaining source work: inspect all 201 modules and nested packages; enumerate every router mount and feature gate; resolve import graph and every direct/indirect CLI caller; map all environment keys to deployment manifests; enumerate ORM/raw SQL writes and object-store/network/filesystem effects; inspect frontend/API caller paths and every workflow script; identify fixture-only code that can be isolated from production packages.
- No tests, workflows, app startup, Alembic operation, probe, CLI, Docker command, DB connection/query, object-store request, MQTT connection, filesystem mutation or field activity was executed.

Status: 201 TOP-LEVEL MODULE PATHS RECONFIRMED — SOURCE EXECUTION MAP UTILITY ADDED BUT NOT RUN — HIGH-RISK MODULE GROUPS SOURCE-REVIEWED — COMPLETE 201-MODULE LINE-BY-LINE AUDIT OPEN — TESTS_DEFERRED — PRODUCTION_HOLD.


## 23. Advisory, engineering-planning, OEM and institutional fixture modules

A further source-only pass inspected advisory ledger/task logic, the advisory verifier, ASU inventory, site-design API and snapshot export, engineering/BOM and OEM declarations, offline interoperability profiles, institutional source fixtures, ecological research fixtures, specialist triage, and preparedness planning. This extends the audit; it does not close the 201-module review.

### Advisory ledger and task lifecycle

- `advisory_ledger.py` is an internal simulation receipt writer, not a router or queue. It requires an explicit caller-owned transaction, a forest supervisor/control-room role, simulation=true, and a joined active grant/context/review/spatial/ASU/unit/user/org scope. PostgreSQL callers must use REPEATABLE READ or SERIALIZABLE for the current-evidence path. It writes an idempotent `forest_advisory_runs` receipt and explicitly marks no operational incident or physical activation.
- The ledger invokes `advisory_verify_worker.py` as a Python subprocess with isolated mode, an empty environment, bounded JSON stdin/stdout and a timeout. The worker itself imports only Python standard-library modules and reconstructs the report digest; its docstring correctly says a separate process is not an OS sandbox or independently administered identity. Thus the worker is not an orphan: it has a direct source caller in `advisory_ledger.py`. No workflow/harness entrypoint for the ledger/task API was established in this pass.
- `advisory_tasks.py` is a transaction-bound append-only simulation event lifecycle with actor/run scope, bounded attempts, short leases, hashed lease tokens, explicit recovery, and completion only after a verified advisory receipt. It has no scheduler, autonomous runner, external action or automatic retry loop. The caller must provide transactions and invoke the functions; no public route was identified in the reviewed file.
- The advisory task history reader verifies completed event references against the advisory receipt. The source code's transaction and role checks are application-level; this source review does not establish DB-level tenant RLS or live use.

### ASU design, BOM, qualification and asset declarations

- `asu_sets.py` exposes a simulation-gated, principal-scoped, read-only listing of synthetic ASU sets. It does not provision or activate devices.
- `site_design_api.py` exposes simulation-gated, jurisdiction-scoped, non-persistent design, preparedness and ecology previews. It checks the existing dossier authority scope, uses server-owned fictional preparedness/ecology fixtures, and returns explicit simulated/not-persisted/no-procurement/no-activation indicators. The preparedness admission semaphore is process-local, not a distributed quota or multi-instance concurrency control.
- `hierarchy_bom.py` separates logical administrative workspace reference counts from physical equipment quantities. Its site design accepts explicit planning inputs and produces an indicative calculation; it does not establish surveyed site conditions, peak coincidence, measured load, procurement approval or physical deployment. `module_bom.py` is an earlier virtual-only planning contract; its counts must not be interpreted as field coverage or equipment procurement.
- `design_snapshot.py` verifies deterministic engineering inputs and exports an immutable dossier snapshot, including optional qualification, diagnostics, lifecycle and commissioning declarations. It re-computes the declared calculation and checks the dossier envelope, but it does not verify physical documents, equipment identity, calibration, warranty, installation or independent acceptance.
- `oem_qualification.py`, `asset_commissioning.py` and `asset_lifecycle.py` accept bounded, strict declarations and evidence references, bind them to candidate quantities and hash canonical snapshots. Supplied document hashes/references are declarations: no document bytes or URLs are fetched, no vendor certification or commercial terms are authenticated, and no physical asset or work completion is verified. Their outputs correctly remain HOLD_UNVERIFIED with procurement and physical activation at zero/false.
- `oem_interoperability.py` is a closed offline registry of five parser/decoder fixtures (camera, weather, particulate, solar and battery). It imports fixed local profiles, not dynamic plugins; it performs no network or live equipment operation. Results are explicitly synthetic and not operational-health/scientific/physical acceptance.

### Institutional and ecological research fixtures

- `institutional_interoperability.py` is an in-memory fixture contract/catalog for potential institutional source families. Publisher namespaces are explicitly fictional; source status is DISCOVERED_NOT_AUTHORIZED. Receipt classification and grant checks are pure functions over caller-supplied fixture objects/history; there is no database, endpoint, network access, live source authentication, durable custody, atomic revocation or writeback.
- `ecological_research.py` supplies deterministic synthetic soil/flux fixture calculations and explicitly marks method status HOLD_NO_APPROVED_METHOD, source unauthenticated, unverified, research-only and not credit-eligible. It does not establish a validated measurement methodology or statutory/carbon-credit claim.
- These modules provide useful adapter contracts and source taxonomy, but are not integrations with FSI, SACHET, M-STrIPES, CAMPA, PARIVESH, NTPS, TRIFED, RupayKg or any government source. Official access, data-sharing authority, jurisdiction crosswalks, provenance custody and institutional acceptance remain open.

### Preparedness and specialist triage

- `preparedness_wildfire_planner.py` reuses bounded combinatorial/conservation solvers over explicit candidate, zone, resource and scenario declarations. It optimizes synthetic coverage/readiness under declared outages and returns planning-only outputs; it does not dispatch teams, predict fire, establish field capacity, or authorize conservation claims/procurement.
- `specialist_triage.py` derives a deterministic mandatory-review queue from already evaluated evidence. Optional model assistance sends only the closed review-code vocabulary to a fixed loopback Ollama endpoint, behind a process-local single-slot semaphore and bounded response/socket timeout. It cannot add/remove mandatory review obligations or grant authority. This is optional local model I/O, not a managed AI service or production integration.
- `specialist_qualification.py` uses fixed synthetic cases and can explicitly launch a bounded child process for optional local qualification. It does not download models or use provider credentials; live mode was not invoked.

### Remaining audit boundaries

- This pass did not establish the complete route-registration map for every module or every CLI/workflow caller. It did not exhaustively inspect all nested packages, frontend callers, deployment environment mappings or repository-wide references.
- The advisory verifier's direct subprocess caller is now identified, correcting the earlier unresolved-orphan note. Whether the advisory ledger/task functions are reachable from any intended application entrypoint remains open.
- No tests, workflows, app startup, CLI, subprocess, local model endpoint, database, migration, object storage, MQTT, filesystem mutation or field activity was executed in this increment.

Status: 201 TOP-LEVEL APP MODULES — ADVISORY/ENGINEERING/INSTITUTIONAL SOURCE GROUPS REVIEWED — ADVISORY VERIFIER DIRECT CALLER IDENTIFIED — FULL REPOSITORY CALLER/ROUTE/ENVIRONMENT GRAPH OPEN — TESTS_DEFERRED — PRODUCTION_HOLD.


## 24. Frontend-to-API and build-profile source review

A bounded frontend pass inspected the forest workspace API client and its request/action paths, equipment/planning/ecology/preparedness/commissioning/lifecycle/readiness components, encrypted draft backup, service worker, package scripts, build-profile enforcement, CI workflow and selected runtime Dockerfiles. The full frontend tree and every component/caller are not yet audited.

### Browser API and credential handling

- `frontend/app/forest/page.tsx` keeps the bearer token in React component state as part of the active session; the entry token field is cleared after a successful context request. The inspected code does not write the token to localStorage/sessionStorage or the service-worker cache. This is a source observation, not a browser runtime verification.
- The API helper accepts HTTPS, or HTTP only for loopback hosts; rejects URL credentials/query/fragment/non-root paths; sends bearer authorization, uses `cache: no-store`, `redirect: error`, and `credentials: omit`. It parses response JSON but individual feature flows add their own scope/contract checks.
- The frontend's action helper checks returned synthetic/physical-authority flags before refreshing. Wildfire lifecycle actions additionally bind observation/unit/source digest/status and execution/assessment digest fields. These are defense-in-depth client checks; backend authorization remains authoritative.
- Manual observation drafts are explicitly synthetic and session-only. Encrypted backup uses browser Web Crypto PBKDF2-SHA256 (600,000 iterations) and AES-256-GCM with a separate passphrase, authenticates the format as additional data, binds the backup to browser origin/API origin/server draft-scope digest, and re-fetches server scope before and after decrypting a restore. Restored drafts are not automatically submitted. This is an explicit export/import feature, not offline login or durable server custody.
- `frontend/public/sw.js` caches only the neutral public root/manifest; it excludes requests with Authorization and does not cache API responses or authenticated workspaces. This was source-reviewed only; no browser or service-worker execution occurred.

### Planning and evidence presentation

- Equipment, planning, preparedness, ecology, commissioning and lifecycle components label their inputs/outputs as synthetic, indicative, declared or unverified. The client validates key server response contracts before displaying results; no client-side result should be promoted to field acceptance or statutory readiness.
- Readiness component joins independently authorized snapshots on canonical set IDs, flags partial scopes and explicitly states that missing rows are unknown—not zero or healthy. It correctly disclaims atomic inventory, legal authorization and operational readiness.
- Frontend planning supports engineering inputs and declaration capture, but the OEM and commissioning references remain user-entered claims; no document bytes or vendor endpoints are fetched by these inspected components.

### Build and runtime profile

- `frontend/package.json` defines build-profile, encrypted-draft and spatial validator tests, TypeScript lint, and Next build scripts. The CI workflow runs Python tests, frontend tests and a lab-profile build on pull requests; these workflow definitions were inspected but not executed in this increment.
- `frontend/scripts/build-profile.mjs` requires explicit lab/staging/production profile, explicit domain for managed builds, HTTPS non-loopback API origin for managed builds, and disables credential-lab mode outside lab. `enforceBuildProfile` intentionally allows build only for lab; staging/production frontend builds fail closed pending independent domain/identity qualification. The Docker candidate currently builds the frontend with explicit lab profile/loopback API, so it is a qualification artifact, not a production frontend image.
- Root `Dockerfile` defaults to the selected immutable Wolfi API runtime stage with an evidence-locked OS package inventory and non-root UID/GID 10001. The Debian API image is retained as a named legacy diagnostic stage. The inspected frontend Wolfi Dockerfile uses the pinned Node 22.23.5 binary and a separate runtime base supplied by qualification workflow. Source definitions do not prove that any image is deployed or approved for production.
- No frontend app, browser, service worker, npm build, tests, Docker build, API request or deployment was run.

### Remaining frontend/runtime work

- Map every frontend page/component to its API endpoint, route factory, feature flag and permission; inspect economy and identity administration components, spatial/gateway/specialist flows, all browser automation fixtures and static asset paths.
- Trace every environment variable from frontend/backend source through Docker, Compose, GitHub Actions, Render/other deployment manifests and secrets references where accessible. Do not inspect or expose secret values.
- Reconcile API helper behavior and browser token lifecycle with managed identity design; source inspection alone does not qualify production session storage, CSRF/CORS, CSP, cookie policy, token revocation or independent administration.
- Complete route mount and caller inventory before app-factory or runtime packaging changes.

Status: FRONTEND CORE WORKSPACE/BUILD PROFILE SOURCE-REVIEWED — COMPLETE FRONTEND/API/ENVIRONMENT MAP OPEN — TESTS_DEFERRED — PRODUCTION_HOLD.


## 25. Economy and administration frontend qualification surfaces

A further bounded frontend pass inspected the economy workspace, stakeholder administration, reviewer-grant component, forest identity administration, spatial, gateway, specialist and OEM qualification components. It did not exhaustively inspect every one of the 600-line economy workspace or all API call sites.

### Economy stakeholder and evidence workflows

- `frontend/app/economy/page.tsx` is a client-side stakeholder workflow for journeys, tasks, documentary evidence, reviews, handovers and receipts. Its API helper restricts API origins to HTTPS or loopback HTTP and uses bearer auth, no-store, redirect-error and credentials-omit. It validates response IDs, digests, packet structure, evidence types and byte limits before exposing review/acceptance actions.
- Evidence download is bounded to 1 MiB, then browser SHA-256 is compared with the packet manifest before download. Handover acknowledgement requires exact packet digest, all listed evidence downloaded/verified, recipient identity match and a narrowly scoped mutation capability. UI receipts explicitly disclaim physical outcome verification and payability.
- Client-side `mayMutate` gates transition/review/handover by a server-provided scoped capability and expiry. This is not a replacement for backend authorization; a modified browser cannot establish authority.
- `frontend/app/economy/administration/page.tsx` is explicitly a governed identity lab/read-only qualification candidate, states the production administration service is not enabled, and requires a separate short-lived governed profile for mutation. It separates request creation, independent approval, execution and receipt recovery; all visible results require `production_authorized=false`.
- The reviewer-grant UI is rendered only when `NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB=true`; its inspected contract is lab-only with production authorization false and separates capability from actual request execution. Full backend capability/authority proof remains outside this UI.
- `frontend/app/forest/administration/page.tsx` uses fixed synthetic organization/target IDs and a `/fixture/forest/administration` endpoint. Its own text says this fixture is not mounted in the normal application and cannot execute identity changes. It must not be represented as the department's production identity administration portal.

### Forest workspace components

- Spatial UI is a schematic of independently scaled local-grid coordinates, explicitly not a geographic map, legal boundary, surveyed position or coverage estimate.
- Gateway and equipment UI handle test credentials, synthetic registrations, approvals/revocations and historical receipts. They explicitly state physical connectivity, power, queues, physical health and activation are not verified.
- Specialist UI requires human review, validates the mandatory review code vocabulary and task-history structure, and explicitly disables local model in its browser contract. It is advisory only.
- OEM qualification/commissioning forms accept document references and declared SHA-256 values only; the UI warns that no document is retrieved or verified. Candidate edits clear downstream declarations/selections where implemented. These remain unverified inputs.

### Boundary and next work

- These frontend paths are qualification/lab interfaces, not proof of a production department/economy operating service. UI gating, fixed IDs and response checks cannot establish independent administrator authority, durable revocation, database RLS, legal/statutory authority or institutional acceptance.
- Continue the full route matrix: enumerate each frontend URL/API path, backend router factory, mount condition, dependency, principal/grant predicate, DB transaction and synthetic/managed environment gate. Include every economy component and the forest gateway/spatial/specialist endpoints.
- No browser, npm, API, local model, database, migration, workflow or deployment activity was executed.

Status: ECONOMY/ADMINISTRATION FRONTEND SAMPLE REVIEWED — COMPLETE FRONTEND-TO-BACKEND ROUTE MATRIX OPEN — TESTS_DEFERRED — PRODUCTION_HOLD.


## 26. Frontend-to-backend route and authority matrix — 21 December 2026

This is a source-derived route matrix, not a runtime route enumeration. Frontend pages/components and backend router factories were read at the current branch head. The matrix records registration and authorization boundaries visible in source; it does not prove that any environment has the required flags or identity provider configured.

### Registration and environment gates

- `backend/app/main.py` registers commercial AI, network, journey, work, transaction and evidence-object routers only when `RUNTIME.economy_enabled`; this is selected by `ARANYA_APPLICATION_DOMAIN` through `RuntimeConfig.economy_enabled` (`economy` or `combined_lab`).
- Forest context and wildfire observation routers are registered only when `RUNTIME.forest_enabled` (`forest` or `combined_lab`). Context routes depend on `current_forest_principal`; observation routes use the same forest principal dependency and receive the runtime simulation flag.
- The additional signed-intake, wildfire review/incident/response/closure/recovery/lifecycle, dossier/site-design/review, ASU, device, gateway, measurement, equipment and spatial routers are registered only for forest-enabled development/test environments with simulation enabled. These are qualification/simulation surfaces, not a managed field-service deployment.
- Commercial identity session-read profile installation is conditional on `RUNTIME.commercial_epoch_read_key`. The frontend's credential qualification controls are conditional on `NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB=true`; these frontend flags do not themselves register backend routes or grant authority.
- `require_release_authority(RUNTIME)` rejects production startup. `main.py` also invokes `init_db()` at import and lifespan; no app startup or route enumeration was performed in this increment.

### Source-derived route mapping

| Frontend surface | API path family | Backend owner | Registration and authority boundary |
|---|---|---|---|
| Forest workspace | `/api/v1/forest/units/{unit}/context` | `forest_context.make_forest_router` | Forest domain gate; `current_forest_principal`; unit/org context checks in backend. |
| Forest workspace | `/api/v1/wildfire/units/{unit}/observations` | `wildfire_observation.make_observation_router` | Forest domain gate; forest principal; simulation flag passed into factory. |
| Forest administration | `/fixture/forest/administration/*` | Fixture-only administration path | Fixed synthetic identifiers; documented as not mounted in normal application; not a production identity service. |
| Economy workspace | `/api/v1/ai/*` | `ai_api.router` | Economy domain gate; commercial active principal. |
| Economy workspace | `/api/v1/networks/*` | `network_api.router` | Economy domain gate; `network:create/read/link` permissions and scoped organization checks. |
| Economy workspace | `/api/v1/journeys/*` | `journey_api.router` | Economy domain gate; `journey:create/read/advance`; journey and scope are written in one transaction. |
| Economy workspace | `/api/v1/work/*` | `work_api.router` | Economy domain gate; task/evidence/review permission dependencies and parent-scope checks. |
| Economy workspace | `/api/v1/transactions/*` | `transaction_api.router` | Economy domain gate; handover/acceptance/settlement permissions and packet/recipient binding checks. |
| Economy workspace | `/api/v1/evidence-objects/*` | `evidence_objects_api.router` | Economy domain gate; evidence-create and lot-read permission dependencies; external object write precedes metadata commit. |
| Economy administration | `/api/v1/identity/*` | Separate identity qualification modules | UI states production administration service is not enabled; governed qualification/read profiles only. Backend registration is conditional and not a production identity lifecycle proof. |
| Reviewer grants | `/api/v1/reviewer-grants*` | Reviewer-grant qualification module | Frontend rendered only under credential-lab flag; explicit lab profiles and production authorization false. |
| Forest planning/equipment/ecology/readiness/gateway/specialist | Component-specific calls | Forest simulation router factories where applicable | Source components include synthetic/unverified warnings; the exact full component-to-endpoint mapping remains open. |

### Shared browser and server controls

- The forest workspace helper derives API origin from `NEXT_PUBLIC_ARANYA_API_URL`, allows HTTPS or loopback HTTP under its URL validation, sends bearer authorization, and uses `cache: no-store`, `redirect: error`, and `credentials: omit`.
- Economy workspace and administration helpers use bearer authorization, no-store, redirect-error and credentials-omit. Client-side mutation gating is a usability/defence-in-depth control; backend permission dependencies and scope checks remain authoritative.
- Forest fixture administration calls `/fixture/forest/administration/{target}/status`, `request` and `approve` paths. Source documentation and UI state that this fixture is not mounted in the normal application.
- Economy identity administration explicitly displays that the production administration service is not enabled. Reviewer grant UI is hidden unless the credential-lab build flag is true and retains lab-only response contracts.
- No live routes, browser requests, environment values, provider credentials, database connections or runtime flags were inspected or exercised.

### Open route-matrix work and limitations

- The route matrix is a first source-derived crosswalk, not exhaustive: every forest component endpoint, identity qualification route, lifecycle export and all simulation router endpoint declarations still require individual source mapping.
- The route factory and feature flag mapping does not establish the actual environment configuration, deployed service topology, external identity provider, RLS policy enforcement, statutory jurisdiction or institutional authorization.
- The commercial API uses application permission and parent-scope checks; previously recorded schema-level cross-tenant composite-integrity gaps remain unresolved. Do not infer database-enforced tenant isolation from this matrix.
- The evidence-object API's S3 write-before-database-commit ordering remains an orphan/retry/idempotency concern. No storage operation occurred.
- Tests, workflows, app startup, API calls, database operations, migrations, Docker builds, browser automation and deployment were not run.

Status: ROUTE MATRIX — INITIAL SOURCE CROSSWALK RECORDED; FOREST COMPONENT/IDENTITY ROUTE ENUMERATION OPEN — BACKEND MODULE AUDIT PARTIAL — TESTS_DEFERRED — PRODUCTION_HOLD.


## 27. Forest UI endpoint and identity qualification crosswalk — 21 December 2026

This section extends section 26 from router-family ownership to the concrete endpoints called by the forest workspace and economy administration UI. It is still source-only; no running application or configured environment was inspected.

### Forest workspace: concrete endpoint ownership

| UI operation | Backend endpoint | Router owner | Gate / source authority |
|---|---|---|---|
| Lifecycle snapshot | `GET /api/v1/wildfire/units/{unit}/incident-lifecycle` | `wildfire_lifecycle.make_lifecycle_router` | Forest + development/test + simulation registration; forest principal; simulation check in handler. |
| Device health | `GET /api/v1/forest/units/{unit}/device-health` | `device_health.make_device_health_router` | Forest + development/test + simulation registration; forest principal; `device:health:read`. |
| Equipment workspace | `GET /api/v1/forest/units/{unit}/equipment-workspace` | `equipment_workspace.make_equipment_workspace_router` | Forest + development/test + simulation registration; forest principal; simulation plus one of equipment/measurement/health read capabilities. |
| Spatial workspace | `GET /api/v1/forest/units/{unit}/spatial-workspace` | `spatial_workspace.make_spatial_router` | Forest + development/test + simulation registration; forest principal; `spatial:read`. |
| Gateway workspace | `GET /api/v1/forest/units/{unit}/gateway-workspace` | `gateway_workspace.make_gateway_workspace_router` | Forest + development/test + simulation registration; forest principal; `gateway:diagnostic-read`. |
| Dossier list / export | `GET /api/v1/forest/units/{unit}/dossiers`; `GET .../dossiers/{id}/engineering-export` | `deployment_dossier.make_dossier_router` | Simulation-only registration; forest principal; dossier action gates; source documents remain declarations, not independently verified. |
| Dossier review | `GET /api/v1/forest/units/{unit}/dossier-review` and review actions | `dossier_review.make_dossier_review_router` | Simulation-only registration; forest principal and review role/action checks. |
| Observation list / submit | `GET/POST /api/v1/wildfire/units/{unit}/observations` | `wildfire_observation.make_observation_router` | Forest domain registration; forest principal; writes retain simulation semantics. |
| Review queue / reviewed candidates | `GET /api/v1/wildfire/units/{unit}/review-queue`; `GET .../reviewed-candidates` | `wildfire_review.make_review_router` | Simulation-only registration; forest principal; `wildfire:review`. |
| Review an observation | `POST /api/v1/wildfire/units/{unit}/observations/{id}/review` | `wildfire_review.make_review_router` | Simulation-only registration; forest principal; review action check. |
| Synthetic incident/response/closure/recovery | `POST /api/v1/wildfire/units/{unit}/observations/{id}/open-synthetic-incident`; synthetic incident assignment/execution/closure/recovery paths | `wildfire_incident`, `wildfire_response`, `wildfire_closure`, `wildfire_recovery` factories | Simulation-only registration and distinct test action permissions. Not operational dispatch or statutory incident command. |
| Planning / preparedness / ecology | `POST /api/v1/forest/units/{unit}/site-design`, `.../site-design/preparedness`, `.../site-design/ecology`; dossier save | `site_design_api`, `deployment_dossier` factories | Simulation-only registration; forest principal; generated drafts and declared assumptions, not procurement/field authorization. |
| Specialist advisory | `GET /api/v1/forest/units/{unit}/asu-sets/{set}/spatial-assessment`; `GET .../task-history` | `spatial_assessment.make_spatial_assessment_router` | Simulation-only registration; forest principal; requires spatial, measurement and wildfire review capabilities; advisory output only. |
| ASU set workspace | `GET /api/v1/forest/units/{unit}/asu-sets` | `asu_sets.make_asu_sets_router` | Simulation-only registration; forest principal; telemetry-submit role gate; virtual ASU data only. |
| Device registration/test approval/revocation | `POST /api/v1/forest/units/{unit}/asu-sets/{set}/devices` and `/{key}/approve-test`, `/{key}/revoke-test` | `device_provisioning.make_device_provision_router` | Simulation-only registration; forest principal; distinct device action checks; not physical key provisioning. |
| Gateway registration/test approval/revocation/diagnostics | `/api/v1/forest/units/{unit}/asu-sets/{set}/gateway-keys/*` | `gateway_diagnostics.make_gateway_router` | Simulation-only registration; forest principal; action and expected-role checks; test credentials/diagnostics only. |
| Measurement history | `GET /api/v1/forest/units/{unit}/asu-sets/{set}/devices/{key}/measurements` | `measurement_monitor.make_measurement_router` | Simulation-only registration; forest principal; `measurement:read`; synthetic telemetry. |
| Spatial assessment fixture | `POST .../spatial-assessment/satellite-fixtures`; `GET .../spatial-assessment` | `spatial_assessment.make_spatial_assessment_router` | Simulation-only registration; forest principal; combined spatial/measurement/wildfire-review capabilities; satellite fixture, not provider integration. |

The UI's action-path map is assembled in `frontend/app/forest/page.tsx`; the backend owner and handler checks above were confirmed in the corresponding router source. Components such as commissioning, qualification, lifecycle CSV export, spatial validation and readiness are predominantly local presentation/validation/export logic and do not independently call a production service. Gateway/equipment actions pass paths through the parent page's authenticated request helper.

### Identity and reviewer-grant UI: actual qualification boundary

- Economy identity administration calls `GET /api/v1/identity/requests`, `POST /api/v1/identity/requests`, `POST /api/v1/identity/requests/{id}/approval`, `POST /api/v1/identity/requests/{id}/execution` and `GET /api/v1/identity/requests/{id}/receipt`.
- The read router factory in `commercial_identity_admin_read.py` owns list and receipt routes. The write-lab module owns request and approval operations; the page explicitly validates `GOVERNED_IDENTITY_LAB` and `production_authorized=false`. Execution and recovery semantics are separately governed by the qualification modules; this does not establish a production identity lifecycle.
- The main application conditionally calls `install_read_profile(app,RUNTIME)` only when the epoch read key is configured. This is not a general production identity-admin router mount. The current source-only crosswalk does not establish that the UI's entire request/approval/execution contract is mounted in any live environment.
- Reviewer-grant UI calls `/api/v1/reviewer-grants/requests`, `/capabilities`, `/history/{task}`, request creation, approval and execution. The router in `commercial_review_grant_admin_http_lab.py` is created by a dedicated lab app in its own qualification harness; it is not included in `main.py`'s normal router registration. Treat the page as a qualification interface, not a reachable normal-app production API.
- Forest identity administration calls `/fixture/forest/administration/{request_id}/status`, `/request` and `/approve`. The lab installer is separate from the normal `main.py` route registration. Fixed synthetic IDs and fixture contracts remain non-production.
- The UI flags `NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB` and `NEXT_PUBLIC_ARANYA_API_URL` are client build/runtime inputs, not backend route-registration or authorization controls. A visible UI or configured URL is not proof that its corresponding qualification service is deployed.

### Crosswalk disposition

- Concrete forest workspace routes now have source owners and their visible feature, simulation and role gates recorded.
- Important distinction: forest context and observation endpoints are registered for forest domain generally, while the majority of lifecycle/device/gateway/spatial/planning/review workflows are only registered under the development/test simulation condition.
- The normal app does not mount the reviewer-grant lab app or forest identity fixture installer. The economy identity read profile is conditional and partial; production identity administration remains unavailable/unqualified.
- Full endpoint-level review of every handler's SQL predicate and transaction boundary remains open; the route matrix is not a complete authorization audit.
- No tests, app startup, browser requests, API calls, database operations, migrations, workflows or deployment were performed.

Status: FOREST UI ENDPOINT OWNERSHIP — SOURCE CROSSWALK RECORDED; IDENTITY/REVIEWER LAB MOUNT BOUNDARIES — SOURCE CROSSWALK RECORDED; HANDLER-LEVEL AUTHORIZATION/SQL AUDIT — OPEN; TESTS_DEFERRED — PRODUCTION_HOLD.


### Handler-level forest authorization and SQL audit — 21 December 2026

Scope: source review of `forest_context.py`, `wildfire_observation.py`, `wildfire_review.py`, `wildfire_lifecycle.py`, their shared auth/RBAC and incident/response/closure/recovery authority helpers, and the directly related frozen migration definitions `0001`–`0005`, `0019`–`0023`, and `0032`. No migration was replayed and no database was queried.

#### Forest context
- `current_forest_principal` is required. The read query binds organization, unit, user and token role, requires a Forest Department organization, and joins active user, unit and context grant. A role change or inactive membership therefore fails the SQL predicate.
- The endpoint uses a read-only connection and returns 404 for absent/unauthorized context. It does not lock grant/user/unit rows; this is a point-in-time read and must not be reused as authorization for a later write.
- Migration `0002` gives units an organization-scoped composite identity and parent FK, and context grants a composite PK/FK to unit plus a user FK. The grant-to-user organization relationship is not a composite FK; handler SQL verifies user organization explicitly.

#### Observation intake and own history
- Both endpoints require the forest principal, simulation enabled, and the observation-submit action role. The role matrix permits field, control-room and supervisor roles only.
- Submission rejects reserved `signed:` event IDs, canonicalizes the observation payload and hashes it, then checks active observation grant + context grant + active unit/user + Forest Department organization and current role inside the write transaction.
- PostgreSQL uses `FOR SHARE` over authority rows; SQLite uses `BEGIN IMMEDIATE`. Insert uses the unique organization/unit/submitter/client-event key. The follow-up read verifies the stored digest, returning 409 on key reuse with different content; identical replay returns the existing row.
- The history endpoint is scoped to the caller's own submissions, filters simulated records and excludes signed-prefixed IDs, limits to 100 with a continuation flag, and returns no-store. It rechecks the same authority predicate but does not lock authority rows because it is read-only.
- Migration `0003` constrains simulated=true and allowed observation kinds, and establishes the replay uniqueness key. It does not composite-bind the submitter to the organization at the FK level; handler authorization checks that relationship.

#### Independent review
- Review queue, reviewed candidates and review action require simulation enabled, a review-capable role (control room or supervisor), active review grant and context grant, active unit/user, matching role and Forest Department organization.
- The review queue excludes the submitter and already-decided observations. Reviewed-candidate reads are limited to the current reviewer and supported decisions; source digest is rechecked against the observation digest before returning the item.
- The write path locks the observation row on PostgreSQL, checks the caller is not the submitter, compares the supplied source digest, inserts one terminal decision, and verifies any conflict against the exact actor/decision/reason/digest tuple. A conflicting prior decision fails with 409.
- Migration `0005` provides a separate review grant and one decision per observation. The review decision's reviewer FK proves user existence, but the migration does not independently encode the reviewer organization/unit; handler authorization and later composite lifecycle FKs provide the reviewed path's application/source binding.

#### Synthetic incident/response/closure/recovery and lifecycle projection
- Reviewed the imported authority SQL and write handlers in `wildfire_incident.py`, `wildfire_response.py`, `wildfire_closure.py`, and `wildfire_recovery.py` because the lifecycle projection composes their grants and records.
- Incident opening requires a separate incident grant and a supported independent review; the opener differs from submitter and reviewer. Response assignment requires a separate response grant and an active field assignee with context grant; assigner differs from assignee. Execution is bound to the assigned officer. Closure requires a separate closure grant and a completed execution, and the closer differs from executor, assigner and opener. Recovery assessment requires a separate recovery grant and assessor differs from closer.
- The source digest and execution digest are re-derived/compared across lifecycle stages. The migrations `0019`–`0023` add composite source/actor FKs, uniqueness constraints and immutable-row triggers for PostgreSQL plus update/delete guards for SQLite. These are synthetic exercise records only.
- Lifecycle GET is simulation-only and read-only. It verifies a current context grant, computes action visibility from independent action grants and RBAC, scopes the joined records to organization/unit, and explicitly returns operational incident, response, physical activation and ecological outcome verification as false. It is not a dispatch or command endpoint.
- The lifecycle projection uses `_EXECUTOR` to establish a currently active context-granted user, then independently checks the per-stage grants. The execution action is role-gated and the underlying execution row is bound to the actor's assignment. No write is performed by this projection.

#### Identity, tenant and schema boundary findings
- `current_forest_principal` uses the managed issuer/key path in staging/production and fails closed when issuer or verification keys are incomplete. Managed token verification resolves the current account, role and epoch through `managed_identity_resolution.py`; that module explicitly describes this as a pre-request snapshot.
- The route handlers revalidate active user, role, organization, unit and action grants in their own SQL transactions. They do not revalidate the managed identity epoch/proof within the same transaction as a write. This leaves a revocation/epoch race between pre-request identity resolution and the handler transaction; transaction-bound identity authorization is a production blocker.
- Legacy HS256 forest principal parsing remains available outside managed/staging/production when the managed issuer/key environment is absent. This is a development/test compatibility path, not managed identity proof; runtime configuration and deployment wiring still require exhaustive reconciliation before release.
- Forest grant tables consistently scope grants to organization/unit/user and their context-grant lineage, but several grant-to-user relationships are not composite FKs proving that the user belongs to the grant organization. The reviewed handlers join users on both ID and organization, so these handlers deny mismatched rows; the schema is not a universal tenant boundary for other writers or direct SQL.
- No reviewed evidence establishes database RLS, tenant-bound DB credentials, or a transaction-bound trusted tenant identity. Application predicates are not equivalent to database-enforced tenant isolation.
- No schema or RLS changes are proposed in this increment. All remaining writers, raw SQL call sites, migration compatibility and identity semantics must be reconciled first.

#### Open work
1. Design transaction-bound managed identity/epoch/proof validation for every write path, with revocation ordering and connection/pool semantics explicitly specified.
2. Complete grant-to-user organization composite integrity design and audit every grant writer before migration design.
3. Continue handler SQL/transaction review for device provisioning, gateway diagnostics, measurement, spatial workspace/assessment, dossier, site design and equipment.
4. Continue repository-wide caller, route, env, frontend, workflow and deployment mapping before any schema/RLS implementation.
5. Preserve separate statutory authority, physical activation, institutional evidence and field acceptance gates; none is established by these synthetic routes.

No tests, workflow, application startup, browser/API request, DB probe, migration replay, scanner, Docker build, runtime validation, field activity or deployment was performed. This is source review only.

Status: ENGINEERING_OPEN — FOUR CORE FOREST HANDLERS AND SYNTHETIC LIFECYCLE AUTHORITY SOURCE-REVIEWED — IDENTITY EPOCH TRANSACTION BINDING OPEN — GRANT-TO-USER COMPOSITE INTEGRITY OPEN — REMAINING FOREST HANDLER AUDIT OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Handler-level device, gateway and measurement authorization audit — 21 December 2026

Scope: source review of `device_provisioning.py`, `gateway_diagnostics.py`, `measurement_monitor.py`, their shared ASU-set scope and forest RBAC helpers, signed telemetry intake, and migration definitions `0004`, `0008`–`0011`, `0015` and `0016`. No migration was replayed and no database was queried.

### Device provisioning
- All three write endpoints require simulation mode and an action-specific principal role. The DB authorization query then joins the exact device-admin grant to the ASU-set grant, context grant, ASU set, active unit, Forest Department organization and active user whose organization matches. PostgreSQL takes shared locks over those authority rows; SQLite begins an immediate transaction.
- Registration separately checks the target operator's active observation grant, ASU-set grant, context grant, active user and telemetry-submit role. It inserts an inactive key and a digest-bound registration record in one transaction; key/set/device and global public-key uniqueness conflicts return 409.
- Approval locks the scoped key/provision record, checks the caller-supplied digest, rejects self-approval, already approved/revoked or active keys, revalidates the original registrar's registration authority and the target operator's telemetry authority, then activates the key and records the independent approver in the same transaction.
- Revocation locks the same scoped resource, checks its digest and rejects repeated revocation, then deactivates the key and records the revoker. It does not require the original registrar/operator grants to remain active; this is consistent with revocation being an independent containment action, but revocation authority and its actor audit remain governed by the current revoke grant.
- Receipts explicitly report `simulated=true` and `physical_activation_authorized=false`. This is synthetic key lifecycle, not physical device commissioning or live credential authority.
- Migrations `0004`, `0009` and `0010` constrain device types, unique slots, set binding, active=false for unbound legacy rows, admin action names, and independent approval/revocation timestamp consistency. `0009` disables legacy active keys and adds a set-grant FK; the original observation-grant FK remains part of the device key's declared lineage.
- **Schema gap:** `0010` does not add a transition/immutability trigger for `virtual_device_provision_records` or a DB guard on `virtual_device_keys.active`. Application code enforces the intended approval/revocation transitions and rechecks the binding digest, but a direct database writer with table UPDATE privileges could bypass the route-level state machine. Do not claim DB-enforced immutable provisioning history.
- **Ownership gap:** registered/approved/revoked actor columns reference `users.id`, not a composite user/organization key. Handler joins and grant checks provide application scope for these routes; schema alone does not prove each actor belongs to the key's organization.

### Gateway registration, approval, revocation and diagnostic intake
- Every write requires simulation mode, a role-permitted action and a current gateway grant joined to the exact ASU-set grant, context grant, ASU set, active unit, Forest Department organization and active user/org pair. PostgreSQL locks the grant/context/resource authority rows; SQLite uses an immediate transaction.
- Registration requires a separately authorized operator with gateway diagnostic-submit grant. The immutable binding digest covers key, organization, unit, set, operator, gateway and public key.
- Approval locks the key for update, checks the supplied binding digest, rejects self-approval/revoked/already-approved state, and revalidates both registrar registration authority and operator submission authority. Revocation is a separately granted action and locks the key for update.
- Diagnostic intake requires the exact operator to be the caller, a recorded independent approval, no revocation, and a valid Ed25519-signed bounded OEM capture whose organization/unit/set/actor/gateway/key binding is checked. The receipt is unique by key/run/sequence; identical replay returns the existing receipt, while content conflict returns 409.
- Migration `0015` creates separate gateway grants and key/receipt tables, binds the operator to an ASU-set grant, constrains approval/revocation timestamps and key digest shape, and installs PostgreSQL trigger / SQLite trigger guards allowing only the intended approval or revocation transition on gateway keys while making diagnostic receipts append-only. Migration `0016` adds explicit gateway read grants; the reviewed `gateway_diagnostics.py` write router does not consume that read-grant table.
- Gateway receipts explicitly report diagnostic-fixture-only, no physical units tested, no operational ingestion, no scientific use and no physical activation. Signed OEM diagnostic acceptance is not a live gateway integration or field measurement.
- **Ownership gap:** registrar/approver/revoker columns are user FKs rather than composite organization/user FKs. The handler's grant revalidation checks organization membership for the relevant actors, but direct SQL and other writers are not covered by that route predicate.

### Measurement projection
- Read-only GET requires simulation mode and the measurement-read RBAC role. It applies the shared ASU scope predicate: exact organization/unit/set, caller's active set grant and context grant, active unit/user, matching role and Forest Department organization.
- The query joins the scoped set to a provisioned device key and provisioning record, checks independent approval and binding digest, then fetches signed events by the globally unique key ID and run. Each row is canonicalized, checked against organization/unit/set/key/operator/device/run/sequence and payload SHA-256, and verified with the bound Ed25519 public key. The response is bounded to 100 rows and no-store.
- The endpoint is read-only; SQLite uses a read transaction and PostgreSQL takes shared locks on set/grant/context/unit/org/user/key/provision rows. No DML occurs.
- **Revocation semantics require an explicit policy decision:** the measurement binding query requires approval but does not filter out `revoked_by` or require `k.active=true`. It can therefore return historical signed receipts after revocation; the response reports `credential_active=false`. This may be appropriate for audit retention, but the contract must explicitly distinguish retained historical-read permission from current credential authority and define whether current grants are sufficient for that retained access.
- **Read grant semantics require reconciliation:** measurement access is based on the caller's active ASU-set/context grants plus `measurement:read` RBAC. The reviewed handler does not use the separate `forest_gateway_read_grants` table introduced in `0016`; that table must not be assumed to govern measurement access without an explicit design decision.
- Migration `0011` adds nullable `received_at` for existing signed-event rows and an index. New canonical set receipts populate server reception time, but legacy rows may retain NULL; measurement projection currently passes through the stored value. Historical nulls must be represented as unknown, not fabricated timestamps.

### Cross-cutting identity and tenant boundary
- The three write routers revalidate user/org/unit/set/action grants in their handler transactions and lock the relevant authority rows. They still rely on the request principal established by the pre-request authentication dependency; the previously documented managed identity epoch/proof transaction-binding gap remains.
- Several actor references are ordinary user FKs rather than composite organization/user FKs. Application joins and grant checks are not a universal database tenant boundary. No persistent RLS, tenant-bound DB login or trusted transaction tenant context was found/implemented in this source review.
- Gateway database triggers are stronger than the provisioning-record schema in this area. Do not infer that one table's immutability guards apply to adjacent provisioning or telemetry tables.
- No schema/RLS/trigger changes are proposed in this increment. First reconcile every direct writer, privilege boundary, historical receipt contract and intended read-after-revocation policy.

### Open work
1. Specify and implement only after complete writer audit: DB-enforced device provisioning transition guards and actor/organization integrity.
2. Decide whether revoked device/gateway keys permit historical measurement/diagnostic reads; specify independent read-grant and retention semantics.
3. Reconcile `forest_gateway_read_grants` with the actual gateway/measurement read endpoints and frontend call sites.
4. Continue spatial workspace/assessment, dossier, site-design and equipment handler SQL/transaction review.
5. Complete repository-wide direct-SQL writer, migration, grant/privilege, route, environment and deployment mapping before schema/RLS changes.

No tests, workflows, app startup, browser/API request, DB probe, migration replay, scanner, Docker build, runtime validation, field activity or deployment was performed.

Status: ENGINEERING_OPEN — DEVICE/GATEWAY/MEASUREMENT HANDLERS SOURCE-REVIEWED — DEVICE PROVISIONING DB TRANSITION GUARD OPEN — HISTORICAL READ-AFTER-REVOCATION POLICY OPEN — GATEWAY READ-GRANT RECONCILIATION OPEN — IDENTITY EPOCH TRANSACTION BINDING OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Spatial, dossier, site-design and equipment handler audit — 21 December 2026

Scope: source review of `spatial_workspace.py`, `spatial_assessment.py`, `deployment_dossier.py`, `dossier_review.py`, `site_design_api.py`, `equipment_workspace.py`, shared ASU-set/FSI/advisory task helpers, and migration definitions `0006`–`0008`, `0012`, `0014`, `0017` and `0018`. No migration was replayed and no database was queried.

### Spatial workspace and specialist assessment
- Spatial workspace GET requires simulation and `spatial:read`, then scopes the synthetic envelope through the caller's spatial grant, context grant, active unit/user, organization and matching role. It locks authority and source rows on PostgreSQL; SQLite uses a read transaction. It checks integer local-grid bounds, active set points, and (on PostgreSQL) requires PostGIS and uses `ST_Covers` with SRID 0. The response explicitly says the grid is synthetic and geographic location is not verified.
- Spatial assessment import/read requires all three roles: spatial read, measurement read and wildfire review. It additionally checks the independent wildfire review authority and scoped spatial envelope/ASU set. Import requires a separate per-set FSI `can_import` grant; fixture retrieval requires `can_read`. Fixture bytes are canonical base64, parsed, bounded to the synthetic envelope, stored under a content digest and protected against UPDATE/DELETE (plus PostgreSQL TRUNCATE) by migration `0014` triggers.
- Assessment evidence assembly is bounded to 100 signed events, verifies provisioning digest and independent approver, verifies signed payload canonical form and Ed25519 signature through the measurement projection, binds any observation to its exact signed event and digest, and checks any independent review against the same source digest. The deterministic advisory and specialist triage outputs have no confidence score and explicitly deny operational incident and physical activation.
- The specialist output is not fire inference, official FSI data, calibrated satellite detection, geospatial truth or field evidence. The fixture store is immutable, but its grant row is a permission record, not proof of source authenticity. Receipt timestamps prove application receipt only.
- Task history is actor/run scoped and requires simulation supervisor/control-room role, a stable PostgreSQL REPEATABLE READ/SERIALIZABLE transaction (or explicit SQLite transaction), and the active ASU/context scope. It validates contiguous event numbering, legal transition sequence and completion receipt hash. Migration `0017` and `0018` make run receipts and task events append-only with digest/state constraints and parent/grant FKs.
- **Spatial schema gap:** migration `0012` constrains coordinate ranges and binds set points to the envelope and ASU set, but does not enforce that each point lies inside the envelope at the database level, nor does it make envelope/point rows immutable. Handler reads detect out-of-envelope points and fail closed. This is application integrity validation, not DB-enforced spatial containment.
- Spatial grants are tied to context grants through composite keys; this still does not establish a surveyed boundary, geodesic coordinate system, legal jurisdiction or statutory authority. SRID 0 is a synthetic local grid.

### Dossier intake and independent review
- Dossier create/list/export/request-review requires simulation, `dossier:submit`, an active dossier grant and active context/unit/user with matching organization and role. PostgreSQL locks authorization rows; create uses an idempotency key scoped to organization/unit/submitter and verifies exact payload+digest on replay.
- Dossier payloads are canonical JSON with SHA-256 integrity, include server-derived organization/unit/submitter scope, and are returned as DRAFT. Engineering/qualification/diagnostic/lifecycle/commissioning snapshots are deterministic declarations, not vendor certification, surveyed design, installed equipment or acceptance.
- Review queue/decision requires separate `dossier:review` role and review grant/context, excludes the submitter, requires review requested, verifies payload digest, and locks the dossier row for the decision. The schema binds review to the dossier and reviewer grant in the same organization/unit, and one review per dossier; a conflicting replay is rejected. Review result remains DRAFT and `READY_FOR_SYNTHETIC_ASSESSMENT` is not statutory or deployment approval.
- **Dossier persistence gap:** migrations `0006` and `0007` provide keys, FKs, uniqueness and decision checks, but no immutable-row trigger for dossier payload/digest or review rows. The application only changes `review_requested_at` on dossier submission; the DB does not independently prevent a privileged/direct SQL writer from rewriting dossier content or review history. Do not claim append-only dossier evidence.
- The dossier grant/review grant tables are composite-bound to context-grant rows, and dossier submitter/reviewer are composite-bound through those grants. That is stronger than a bare user FK, but still not a general database tenant boundary without RLS and restricted DB roles.

### Site design, preparedness and ecology previews
- Site design, preparedness and ecology endpoints require simulation, `dossier:submit` and the same active dossier/context/unit/user scope. They are non-persistent previews; no DB mutation is issued.
- Preparedness uses server-owned fictional profiles/resources/scenarios, bounded budget and deterministic planning; a process-local semaphore limits concurrent solver calls only within one worker process. It is not a distributed quota or operational resource plan.
- Ecology uses server-owned research fixtures and explicitly marks results synthetic, non-persisted and not externally transferable. Neither preview is ecological credit eligibility, statutory approval, engineering certification, procurement or deployment authority.
- Offline OEM interoperability catalog and equipment lifecycle/commissioning declarations are local reference/snapshot outputs; no live OEM API, physical serial identity, installation, calibration or independent acceptance is established by these handlers.

### Equipment workspace and correction
- Equipment workspace GET is a scoped synthetic projection: it requires simulation, a permitted device-admin/measurement/health role, and the caller's active ASU-set/context grant through the shared ASU scope. It reports device state/digest and derives register/approve/revoke affordances from the caller's active device-admin grants and action roles. Mutation endpoints still reauthorize independently; workspace booleans are UI hints only.
- Source review found `can_measure` was true for an approved key even when the key had been deactivated or its provisioning record revoked. Corrected `backend/app/equipment_workspace.py` so `can_measure` now requires approval, `k.active=true`, and no revocation. This aligns the projection with `measurement_monitor.py`'s reported credential-active state; it does not change historical measurement retention or grant new measurement authority.
- The equipment listing does not use a DB lock on its read-only device metadata query; this is a snapshot/UI projection and must not be relied upon to authorize a later action. The mutation handler remains authoritative.

### Cross-cutting gaps and next decisions
1. Decide and design DB-level immutable dossier and dossier-review history, plus DB-level spatial point-in-envelope integrity/immutability, after all writers and privilege paths are inventoried.
2. Reconcile historical measurement visibility after revocation with spatial assessment evidence assembly and equipment UI; do not conflate retained signed evidence with current measurement capability.
3. Reconcile FSI fixture permission grants, official-source provenance requirements and future real geospatial/FSI integration as separate authority and data contracts.
4. Continue remaining route/caller/environment/deployment and direct SQL writer mapping; do not introduce RLS/schema changes until full ownership and writer coverage is complete.
5. Keep identity epoch/proof transaction binding, DB tenant context, device provisioning transition guards, gateway read-grant semantics and grant-to-user composite integrity open from earlier audit increments.

No tests, workflows, app startup, browser/API request, DB probe, migration replay, scanner, Docker build, runtime validation, field activity or deployment was performed.

Status: ENGINEERING_OPEN — SPATIAL/DOSSIER/SITE-DESIGN/EQUIPMENT HANDLERS SOURCE-REVIEWED — EQUIPMENT MEASUREMENT-CAPABILITY PROJECTION CORRECTED — SPATIAL DB CONTAINMENT/IMMUTABILITY OPEN — DOSSIER APPEND-ONLY HISTORY OPEN — IDENTITY/TENANT BOUNDARY OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Repository-wide surface reconciliation — increment 1 — 21 December 2026

### Repository shape (Git tree source, no checkout/build/runtime)
- Recursive Git tree at the audited branch returned 512 blobs, not truncated.
- 353 paths are under `backend/`; this includes the application, 33 Alembic revisions, tests, dependency/packaging files and the static source-map utility. There are approximately 200 top-level `backend/app/*.py` modules; no nested Python package directories exist under `backend/app` in the current tree.
- Frontend comprises 57 paths, including 12 principal forest UI page/component files, economy UI and administration, public service worker/manifest, scripts and browser/unit test sources.
- Four GitHub Actions workflows: `ci.yml`, `lab-runtime.yml`, `artifact-security.yml` (large, 1,451-line workflow), and `refreshed-distroless-frontend.yml`.
- Infrastructure/qualification includes Dockerfiles, Compose files, Postgres/MQTT fixtures, qualification utilities and test fixtures. This is a source inventory, not proof that any workflow or image has run or is deployed.
- Two Alembic roots exist: root `alembic/` (single legacy initial revision) and active packaged `backend/alembic/` (33 revisions). `backend/app/db.py`, `backend/pyproject.toml`, and Docker build copy paths use the backend tree. Root `alembic/` appears legacy/unreferenced by the reviewed runtime/package path; do not delete until all workflow, tooling and operator references are searched.

### Application bootstrap and domain exposure
- `backend/app/main.py` creates the FastAPI app, installs CORS, and selects routers by `ARANYA_APPLICATION_DOMAIN` and runtime flags. Economy routes are registered only when economy is enabled; forest routes are registered when forest is enabled. Advanced synthetic forest routes are additionally gated to development/test plus simulation.
- The module imports the database engine and invokes `init_db()` at module import and again during lifespan. This remains an architectural lifecycle risk: import can mutate schema under a configuration that allows it; managed configuration is intended to reject `allow_create_all` and require migration checks, but import-time schema creation should ultimately be removed in favor of explicit controlled lifecycle/migration ownership.
- `/health/live` and `/health` are shallow process checks; `/health/ready` calls release-authority and DB readiness gates. Health response is not field/operational acceptance.
- `department_read.py` and `department_dossier.py` are separate direct-read/projection modules, not registered by the reviewed `main.py` router list. They require simulation and a specifically configured PostgreSQL login; department-read additionally asserts read-only transaction mode. Treat as qualification/read-path candidates, not evidence of a deployed departmental service.
- `schema_inventory.py`, `schema_readiness.py`, `migration_ownership_probe.py`, DB security/TLS probes and numerous `*_probe.py`/acceptance modules are diagnostic or qualification tools, not production request handlers. Several can create/drop synthetic DB objects or records and must only be run against confirmed disposable fixtures; none was run in this increment.

### Remaining backend side-effect and writer families (sampled source review)
- Asset lifecycle/commissioning, OEM interoperability/qualification, edge adapter, sensor measurement, ONVIF/profile modules and FSI parser are primarily domain/format/qualification helpers in the reviewed source sample; they do not establish a live hardware integration merely by existing.
- `evidence_objects_api.py` remains a real application write path: it calls S3-compatible `put_object` before committing relational metadata. A DB failure can orphan an object; retries use newly generated IDs rather than a proven idempotency key. If object-store credentials are absent, its fallback URI/status must not be described as durable evidence storage. Remediation needs intent/outbox, idempotency, quarantine/promotion, checksum, compensation and reconciliation design.
- `edge_outbox.py` is a local SQLite persistence subsystem. It creates a mode-restricted queue file, writes pending events and diagnostic captures, and can drain to an HTTP loopback transport when its CLI is invoked. It is not a database-backed tenant queue or proof of field connectivity. File lifecycle, encryption/key management, backup, retention, replay and operator ownership remain to be specified before production use.
- `mqtt_runtime.py` reads configuration and environment-provided credentials, establishes TLS MQTT connections, publishes requests/receipts and can run a bridge when invoked. `mqtt_acceptance.py` creates a temporary local Mosquitto broker/config/ACL/certificate fixture. The reviewed Compose MQTT service is optional under the `mqtt` profile and is a lab broker. No default managed broker, device fleet or operational MQTT bridge deployment is established.
- `virtual_edge.py` can send HTTP to a loopback API when its CLI runs; `lab_demo.py` seeds synthetic organization/unit/ASU/user/grant/envelope/device records and runs a bounded local synthetic workflow. It explicitly requires integrated test simulation and a PostgreSQL lab identity. These are fixture tools with write/destructive potential, not production operators.
- `department_dossier.py` reads active user rows only after checking simulation, PostgreSQL and an exact configured DB login; `department_read.py` asserts read-only transaction and exposes a limited read projection. Their source does not grant statutory authority or constitute a deployed department integration.
- `diagnostic_tls.py`, `diagnostic_delivery.py`, and `mqtt_link.py` are support/protocol modules; their presence alone is not a deployed endpoint or broker.

### Frontend API and configuration boundary
- Main forest UI centralizes API calls in `frontend/app/forest/page.tsx`; the other forest screens are imported components/types and generally do not define independent fetch clients. The client sends an explicit bearer token, uses `cache: no-store`, `redirect: error`, and `credentials: omit`. API origin is build-time `NEXT_PUBLIC_ARANYA_API_URL`.
- Economy UI and economy administration each implement their own fetch helper. They also send bearer tokens, disable browser credentials, disable caching and reject redirects. Identity credential and reviewer-grant UI sections are gated by the public build-time `NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB` flag; this is presentation/build gating, not backend authorization.
- Forest administration fixture UI directly calls `/fixture/forest/administration/*`; the fixture backend is not in the normal production router set. Frontend source/build flags must never be treated as an authorization boundary.
- No browser storage token persistence was established by the narrow fetch-client scan in this increment; inspect session/bootstrap modules and service-worker caching separately before making a storage/privacy conclusion.
- Frontend build profile uses `ARANYA_WEB_PROFILE`, `ARANYA_WEB_DOMAIN`, `NEXT_PUBLIC_ARANYA_API_URL` and `NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB`. These are build-time selectors and may be embedded in generated frontend assets.

### Configuration inventory (source-declared; not live environment inventory)
- Runtime config reads `ARANYA_ENV`, `DATABASE_URL`, `ARANYA_INTEGRATED_LAB`, `ARANYA_SIMULATION`, `ARANYA_ALLOW_CREATE_ALL`, `ARANYA_APPLICATION_DOMAIN`, `ARANYA_FOREST_IDENTITY_ISSUER`, `ARANYA_FOREST_IDENTITY_VERIFY_KEYS`, `ARANYA_JWT_SECRET`, `ARANYA_ALLOWED_ORIGINS`, commercial mediation/writer/review/handover lab secrets, commercial epoch read/write fixture settings, and synthetic verification-key settings.
- Evidence object storage reads `ARANYA_EVIDENCE_BUCKET`, `ARANYA_EVIDENCE_ENDPOINT`, `ARANYA_EVIDENCE_REGION`, `ARANYA_EVIDENCE_ACCESS_KEY`, `ARANYA_EVIDENCE_SECRET_KEY`.
- Edge/MQTT CLIs read key/config files and environment-named operator/broker tokens, MQTT bridge password, and `ARANYA_LAB_TOKEN`; Compose lab adds `ARANYA_LAB_DB_PASSWORD`, `ARANYA_LAB_JWT_SECRET`, optional `ARANYA_LAB_MQTT_DIR`.
- Frontend uses the two public build variables above. `run_testclient_probe.sh` passes only the lab DB URL/JWT secret plus explicit test/combined-lab/simulation flags to a disposable testclient container sharing the API network namespace.
- This is a source-declared key list, not a complete secret-manager inventory, deployed environment snapshot, rotation/ownership record or proof of configured values. Continue scanning all scripts/workflows for dynamic key names and provider-specific environment bindings.

### Build, workflow and deployment surface
- Root `Dockerfile` contains a legacy Debian diagnostic stage and a selected Wolfi API build/runtime stage. The selected API image runs as UID/GID 10001 and starts Uvicorn; package inputs are hash-locked and copied from `backend/`.
- `docker-compose.yml` is a minimal API-only Compose service with port 8000 and restart policy; it does not define a managed database, migrations, frontend, secret source, health gate or network policy.
- `compose.lab.yml` explicitly declares a local integrated simulation lab: PostGIS 16/3.5, migration one-shot, API, frontend, optional MQTT broker, named persistent DB volume, health checks and lab-only credentials. The GitHub lab workflow eventually runs `down -v`, which destroys its named lab volume; this workflow was not executed.
- Frontend lab Dockerfiles bake lab API origin and credential-lab build flag into the image. The standalone Wolfi API/frontend qualification Dockerfiles and artifact-security workflow are qualification/build evidence mechanisms, not by themselves a production deployment manifest.
- `ci.yml` defines backend/frontend tests/builds. `lab-runtime.yml` orchestrates extensive disposable database, identity, PostGIS, dossier, gateway, commercial, MQTT and browser qualification steps and teardown. `artifact-security.yml` contains large image build, package/security/evidence and artifact retention stages; `refreshed-distroless-frontend.yml` builds a frontend candidate. Source review only; none of these workflow steps were run by this audit.
- No Kubernetes, Helm, Terraform, Render, Vercel, systemd or managed cloud deployment manifest appeared in the recursive tree search. This does not rule out external operator configuration or out-of-repository deployment resources.
- Workflow actions include version tags such as checkout/setup-python/setup-node and upload-artifact; a dedicated action pinning/supply-chain audit remains open. Do not infer immutable action pinning from Docker base-image digests.

### Reconciliation status and exclusions
This increment is a structural tree inventory plus targeted source review, not a line-by-line audit of all ~200 application modules or all 512 blobs. The static AST map utility was not executed. No tests, workflow, scanner, Docker build, application startup, API/browser request, DB query/probe, migration/replay, broker, edge CLI, object-store operation, deployment or field action was performed.

Outstanding inventory work:
1. Finish every backend application module by import/caller/route/SQL/file/network/subprocess/environment side-effect category; include all nested scripts and test-only utilities.
2. Build an authoritative route-to-handler-to-SQL-writer-to-migration ownership matrix, including raw SQL, ORM and direct fixture/probe writers.
3. Inspect all frontend bootstrap/session/service-worker code for token lifecycle, cache and offline data handling; map every UI action to backend route and domain.
4. Complete dynamic environment/secret name scan across scripts, workflows, Docker/Compose and external runtime assumptions; document owner, scope, rotation and exposure.
5. Inspect all infra/Postgres/MQTT shell scripts and workflow job dependencies/permissions/artifact retention, then identify any external deployment configuration gaps.
6. Resolve duplicate root Alembic tree only after confirming no workflow/operator references.
7. After engineering freeze, seek explicit authorization for tests/CI/DB qualification; no test or runtime activity is authorized by this inventory.

Status: ENGINEERING_OPEN — REPOSITORY TREE INVENTORIED — TARGETED SOURCE RECONCILIATION INCREMENT 1 RECORDED — FULL MODULE/WRITER/SESSION/ENVIRONMENT/DEPLOYMENT AUDIT STILL OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Backend writer, caller and authority reconciliation — increment 2 — 21 December 2026

### Identity lifecycle modules: runtime versus qualification surface
- main.py mounts commercial domain routers only when economy is enabled and forest context/observation routers when forest is enabled. Advanced forest simulation routers are development/test + simulation gated. It does not mount the forest identity fixture administration app, the commercial identity write-lab router, or the separate cross-organization reviewer-grant HTTP lab.
- Forest identity files form several distinct layers: immutable lifecycle value/policy functions (forest_identity_lifecycle.py); unmounted fixture HTTP/admin harness (forest_identity_admin_lab.py); fixture write/executor and restricted-credential proof modules (forest_identity_write_lab.py, forest_identity_executor_lab.py, forest_identity_confirmed_execution_lab.py, forest_identity_sealed_execution_lab.py); and consent metadata/candidate helpers (forest_identity_consent_metadata.py, forest_identity_consent_candidate.py). The executor routines use explicit DB row locks, exact fixture database/login identities, request/approval digests and epoch receipts. Several probe/harness paths deliberately roll back their transaction. They are not a production identity provisioning service.
- The forest identity consent candidate verifies the 0033 schema/trigger state and records verifier-observed session/request metadata, but explicitly says this is not a digital signature over the request or proof of real institutional consent. It does not store bearer tokens/private keys. Do not upgrade the label to legally binding consent.
- managed_identity_token.py is a cryptographic verification contract requiring an explicit trust snapshot and current-account resolver; its own docstring says the current account check is pre-request and does not replace transaction-bound authorization. managed_identity_resolution.py resolves a pre-request DB snapshot. The earlier write-handler finding therefore remains: the identity epoch/proof must be bound to the same DB transaction as every consequential write before production.
- Commercial identity lifecycle/invitation/review-grant lifecycle modules are deterministic policy/transition functions. commercial_identity_admin_write_lab.py explicitly requires in-memory SQLite and returns execution_enabled=false; commercial_identity_execution_http_lab.py requires an exact PostgreSQL fixture database/login and a stored routine; the separate reviewer-grant HTTP lab creates a restricted fixture role and is not mounted by normal app bootstrap. Transaction labs explicitly require in-memory SQLite. These modules demonstrate fixture contracts, not a production identity control plane.
- Migration ownership: commercial identity/epoch/authority tables and routines begin at 0029; reviewer grants and related links are 0030–0031; forest identity tables/routines are 0032; consent metadata is 0033. This is source ownership only; none replayed.

### Evidence and storage write paths
- evidence.py is a typed in-memory evidence value/hash helper; it does not persist evidence.
- evidence_evaluation.py is deterministic bounded advisory computation over supplied evidence; no model inference, physical risk score, statutory decision or external action.
- evidence_objects_api.py is the mounted economy evidence persistence path. It authenticates evidence:create, uploads bytes to S3-compatible storage, then inserts relational metadata. The external object write and relational transaction are not atomic. A metadata failure can leave an orphan object; random object IDs do not prove request idempotency. The read route must be checked alongside object ownership/scope and signed download behavior before production acceptance. No object-store operation was performed.
- The migration set 0024–0028 owns commercial lot/work/task-evidence/outcome/handover persistence. Those domain tables do not make the separate S3 object upload atomic and do not establish DB-level tenant isolation for the object store.

### Asset/OEM lifecycle and sensor adapters
- oem_qualification.py, asset_commissioning.py, and asset_lifecycle.py are deterministic declaration/snapshot builders. They preserve declared vendor/equipment references, but explicitly return physical identity, installation, calibration, independent acceptance, statutory authorization and activation as unverified/false; status remains HOLD_UNVERIFIED. They do not write an asset register or authorize procurement.
- oem_interoperability.py is a closed offline decoder registry over local profiles (camera, weather, particulate, solar and battery). It evaluates supplied fixtures only; no dynamic import, URL, network I/O, equipment authorization or promotion into operational measurements. Its profile source/revision fields are catalog references, not proof of vendor certification or installed equipment.
- sensor_measurement.py defines bounded synthetic measurement schemas and input inventories; explicitly no approved scientific method, physical calibration or danger score. modbus_read_adapter.py, register_adapter.py, fsi_adapter.py, and edge_adapter.py parse/decode supplied bytes or local fixture frames; they do not open serial/TCP hardware transports. Register maps and FSI local-grid records are synthetic.
- edge_oem_capture.py and signed_oem_diagnostics.py validate bounded capture payloads and supplied-key signatures. A valid signature under a supplied key does not by itself establish registry membership, current authorization, gateway enrollment, physical identity, delivery authorization or scientific use; the result explicitly leaves those false.
- No reviewed asset/OEM helper writes a durable commissioned asset record. The remaining gap is not a missing CRUD endpoint to add blindly; first define institutional asset identity, custody, document verification, independent acceptance and lifecycle authority contracts.

### Edge queue, MQTT and diagnostic callers
- edge_outbox.py is the principal local durable writer in this family: SQLite queue/capture/delivery tables, checksums, bounded capacity, retry/blocked states and local receipt reconciliation. CLI drain uses a localhost HTTP transport and ARANYA_LAB_TOKEN. The queue has a filesystem path and restrictive initial file mode, but this is not tenant-isolated central persistence; file encryption, ownership, backup/retention, crash recovery, operator access and replay policy remain open.
- mqtt_runtime.py is a CLI-driven network side-effect module: loads config/key files, obtains named environment credentials, establishes TLS MQTT connections, publishes requests/receipts and can run a bridge. virtual_edge.py is a CLI HTTP sender. Neither is mounted as an app route by main.py; no default managed worker or service is established by source review.
- mqtt_acceptance.py starts a temporary Mosquitto process and temporary ACL/certificate/config fixtures; lab_demo.py seeds synthetic DB identities/grants and drives a local queue/API exercise. These are qualification fixtures with DB/process/network write potential. They must only be run under explicitly approved disposable lab conditions.
- mqtt_link.py, diagnostic_delivery.py, and diagnostic_tls.py are protocol/config support layers. Their import or presence is not evidence of a running broker, device fleet, field telemetry or diagnostic delivery service.

### Writer-to-owner matrix (source-level, current confidence)
| Writer / operation | Current owner | Scope/authority source | Main unresolved boundary |
|---|---|---|---|
| Commercial lots/work/tasks/reviews/handover | ORM/API + migrations 0001, 0024–0028 | Commercial principal and parent-scope checks | Composite DB ownership and cross-tenant constraints |
| Evidence object upload | S3-compatible object store + relational metadata | evidence:create, lot/entity checks | Cross-system atomicity, idempotency, object lifecycle |
| Forest observation/review/lifecycle | Raw SQL + migrations 0002–0005, 0019–0023 | Forest context/action grants and transaction checks | Identity epoch transaction binding; grant/user composite integrity |
| Device provisioning | Raw SQL + 0004, 0009–0010 | Device-admin + ASU/context grants | DB state-transition guards |
| Gateway diagnostics | Raw SQL + 0015–0016 | Gateway/ASU/context grants | Read-grant semantics and actor composite constraints |
| Spatial/FSI fixture store | Raw SQL + 0012, 0014 | Spatial/FSI fixture grants | DB envelope containment and spatial immutability |
| Dossier/review | Raw SQL + 0006–0007 | Dossier/review grants | Append-only DB history |
| Advisory task/run history | Raw SQL + 0017–0018 | Actor/ASU/context scope | Identity transaction binding |
| Forest identity fixture lifecycle | Stored routines/raw SQL + 0032–0033 | Fixture issuer, dual actor, restricted logins and exact lab DB | Not production identity administration; proof/consent semantics |
| Commercial identity/reviewer grant labs | Stored routines/raw SQL + 0029–0031 | Fixture logins, authorities, dual actor | Unmounted lab-only; no production lifecycle |
| Edge outbox | Local SQLite filesystem | CLI config/key file and local process | No central tenant identity, encryption/retention/operator governance |
| MQTT/virtual edge | External broker/HTTP from CLI | Configured key/token/password | No managed service deployment or field evidence |
| Asset/OEM declarations | In-memory deterministic builders | Supplied declaration and evidence references | No verified asset custody/installation/calibration/acceptance |

### Caller and import classification limits
- Normal production/domain route ownership is concentrated in main.py and the economy/forest router factories already inventoried. A large remainder of the 201 Python modules are policy helpers, decoders, offline fixtures, probes, lab apps, browser/acceptance support and DB qualification utilities; file existence must not be mistaken for a production endpoint.
- This increment used targeted source reads and signature/route/SQL call-site triage; it is not yet an exhaustive import graph or line-by-line review of all 201 modules. Dynamic imports, runtime registration from external packages and operator scripts outside the repository remain possible.
- No code or schema change was made in this increment. No tests, workflows, DB calls, migrations, app startup, browser/API, object storage, MQTT, subprocess fixture, scanner, build, deployment or field action was performed.

### Remaining backend reconciliation
1. Complete exact imports/callers for all 201 modules and map each to route, CLI, workflow, test-only or orphan/legacy status.
2. Read every ORM/raw-SQL writer and each corresponding migration definition; verify unique/foreign-key/trigger/privilege ownership, not just filename adjacency.
3. Complete evidence-object GET/download authorization and object retention/delete/reconciliation policy.
4. Inventory all direct SQL writes in scripts/workflows/qualification tools, including destructive rollback/cleanup boundaries.
5. Complete frontend session/bootstrap/service-worker token and evidence cache review.
6. Only after engineering freeze, request explicit authorization for disposable tests and DB qualification.

Status: ENGINEERING_OPEN — TARGETED BACKEND WRITER/AUTHORITY MATRIX RECORDED — IDENTITY FIXTURE LABS DISTINCT FROM PRODUCTION — EVIDENCE OBJECT CROSS-STORE ATOMICITY OPEN — ASSET/OEM PHYSICAL ACCEPTANCE UNVERIFIED — FULL IMPORT/CALLER AND WRITER/MIGRATION AUDIT OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Frontend session, authentication, service-worker and action reconciliation — increment 3 — 21 December 2026

### Frontend surface and browser persistence
- Reviewed all 18 frontend app TSX files and the app root/layout, PWA manifest, service-worker source, Next configuration, build-profile scripts, package scripts and encrypted draft-backup helper.
- No localStorage, sessionStorage, IndexedDB, document-cookie, WebSocket, EventSource or sendBeacon usage was found in the 18 app TSX files. Bearer tokens are held in React component state and passed in Authorization headers. No token is written to browser persistent storage by the reviewed frontend source.
- Authenticated API fetches consistently use cache:no-store, redirect:error and credentials:omit. API origin is constrained to HTTPS, or HTTP loopback for local qualification, with no URL credentials/query/hash/path. These are browser client controls; backend route authentication and authorization remain authoritative.
- No navigator.serviceWorker registration call was found in the reviewed app components. A service-worker source file and manifest exist, but repository frontend source does not register the worker. Do not describe offline/PWA operation as active based solely on those files.
- If separately registered by an external mechanism, the current service worker caches only the neutral root navigation and manifest, skips requests with Authorization, rejects cross-origin caching, and does not cache API or workspace routes. It deletes prior aranya-vN caches during activation. No authenticated data is deliberately cached by this source.
- Root layout links the manifest but does not register a service worker. No custom token persistence or background sync implementation was found.
- Browser storage findings are bounded to checked-in frontend source; browser extensions, injected scripts, hosting middleware, reverse proxies and external service-worker registrations are outside this source audit.

### Forest workspace session and draft lifecycle
- Forest login posts the supplied token to the scoped forest context route, then stores token/unit/mode in in-memory React session state and clears the password input. The shared API helper sends bearer token, no-store, redirect:error, credentials:omit.
- Forest main workspace does not persist the bearer token or session/drafts in browser storage. Session-only manual drafts are bounded to 20 in-memory records. The optional explicit backup is encrypted with PBKDF2-SHA-256 derived AES-256-GCM; a separate passphrase is required. Restore requires a fresh server response before and after decryption and exact origin/API-origin/scope digest matching. Restore never auto-submits; retry is an explicit user action.
- Draft backup is an export/import file workflow, not background synchronization or offline authentication. Old exported files may retain previously acknowledged drafts; users must manage/delete their own copies.
- Forest workspace has no client-side expiry timer for its main session. Backend token checks remain the authority; an expired token can leave the UI appearing connected until a request is rejected. This is a UX/session-clearing gap, not evidence of backend authorization bypass.
- Forest disconnect clears the in-memory session and unsent drafts only after explicit confirmation, then replaces the document. The UI correctly states this is local logout, not revocation of the separately issued bearer credential.
- Forest fetch helper does not attach AbortController signals; disconnect performs full-document replacement. No local background retry or automatic draft submission found.
- Forest actions validate receipt scope/digest/status and refresh server state after writes. Client-side receipt validation improves display/recovery but is not a substitute for server-side transaction authorization.

### Economy workspace and administration sessions
- Economy access token and returned identity/session are held in React state; login clears the password input. No browser persistence found. Fetches use no-store, redirect:error and credentials:omit.
- The /api/v1/ai/session endpoint is an identity/session check only; its backend docstring explicitly says it does not issue or refresh credentials. It is served by the economy AI router when the economy domain is enabled.
- Provider challenge/exchange UI is compile-time gated by NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB. The backend read-profile installer is stricter: only integrated test simulation on the exact aranya_lab PostgreSQL fixture is accepted, and it rejects non-GET operations except one precisely configured fixture transition/review/handover route. The public key is not a credential issuer or managed release authority.
- Economy read-only epoch sessions get a client expiry timer; ordinary full commercial bearer sessions do not get the same explicit timer. Backend token/permission checks remain authoritative. Revocation is detected on a denied request, then UI state is cleared by the workspace flow.
- Economy work, journey, evidence, review, handover and transaction screens use shared in-memory session props and per-operation AbortControllers. Cleanup aborts in-flight requests on unmount; unconfirmed write recovery is explicitly surfaced, and automatic retries/offline upload/settlement are not enabled.
- Economy stakeholder administration and reviewer-grant UI clear in-memory tokens/data on disconnect, abort pending requests, apply bounded expiry timers to governed profiles and require exact request/digest confirmation before separate approval/execution. These controls are client-side workflow safeguards; server and database authority remain mandatory.

### Qualification UI versus mounted backend routes
| Frontend surface | Requested backend route family | Main bootstrap status | Interpretation |
|---|---|---|---|
| Forest workspace | /api/v1/forest/units/*, /api/v1/wildfire/units/* | Forest context/observation routes when forest enabled; advanced dossier/review/device/gateway/spatial/lifecycle routes only development/test + simulation | Simulation qualification, not production forest operations |
| Forest stakeholder administration | /fixture/forest/administration/* | Not mounted by main.py; separate forest_identity_admin_lab app | Isolated fixture admin, not normal API production route |
| Economy workspaces | /api/v1/ai, /api/v1/network, /api/v1/journeys, /api/v1/work, /api/v1/transactions, /api/v1/evidence | Mounted only when economy domain enabled | Commercial API still depends on backend principal and parent-scope checks |
| Economy stakeholder administration | /api/v1/identity/requests* | Main app installs only the conditional epoch read-profile dependency; governed write implementation remains isolated fixture lab/unmounted | UI qualification candidate, not production identity administration |
| Economy reviewer-grant administration | /api/v1/reviewer-grants* | Separate reviewer-grant HTTP lab is not mounted in main.py | Synthetic cross-org proof only; UI visibility is not backend route availability |
| Provider credential challenge/exchange | /api/v1/identity/credential/challenge and /exchange | Build-flag UI only; read-profile backend has exact fixture-only gate and no general credential issuer | Not production IdP integration or credential issuance |

### Action-to-authority observations
- Forest workspace routes derive unit from encoded path and use separate observation, review, lifecycle, dossier, device, gateway, measurement, spatial and equipment endpoint families. The prior handler audits remain the source for action-level grants, locks and synthetic-only response semantics. The frontend does not supply a role or grant as authority.
- Forest administration page uses a fixed organization/target fixture and the dedicated fixture endpoint. It validates bounded status/history/receipt shape, expiry and exact request digest; the backend fixture app checks token, exact database/login, actor separation and canonical status. Its source is not installed in normal main.py.
- Economy identity admin UI's governed request/approval/execution controls are conditional on the returned profile, expiry and capability flags; exact digest confirmation and separate actor actions are required. The production administration service is explicitly described as not enabled. The main app's epoch read-profile dependency rejects non-GET writes except a single fixture path selected by runtime configuration.
- Reviewer-grant UI checks profile, request/receipt linkage, capability actions, version and digest, independent confirmation and post-mutation readback. Its separate HTTP backend constructs a restricted fixture role and canonical stored routines; it is not a production route.
- Build flag NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB changes which qualification UI is displayed; it does not install routes, issue credentials, grant permissions or authorize writes. Backend route registration and DB authority are separate.
- Build profile validates explicit lab/staging/production domain and API origin. Managed profiles require HTTPS and a single named domain, credential-lab flag false, but the checked-in Next build enforcement intentionally authorizes only lab builds; managed frontend build remains HOLD. The existence of a profile string does not mean a managed frontend artifact was built.
- The home page deliberately links forest and economy and labels both qualification/synthetic status. Backend domain gating, not hidden navigation, controls API route registration.

### Frontend-to-backend issues retained for engineering freeze
1. Add a bounded client session-expiry/clear mechanism to the main forest workspace, based on an authoritative server-provided expiry; do not invent expiry locally if the context response does not provide it. Backend must continue checking every request.
2. Reconcile whether ordinary commercial sessions need the same client-side expiry UX as epoch read-only sessions; server-side expiry remains mandatory.
3. Explicitly document service worker as unregistered/inactive unless an approved registration mechanism is added. If later registered, preserve strict public-shell-only cache behavior and test upgrade/deletion boundaries after authorization.
4. Confirm production build/release pipeline intentionally remains blocked by lab-only build authorization; do not relax without separate domain and identity qualification.
5. Keep fixture admin/provider/reviewer-grant screens visibly disabled or unavailable in managed builds and retain backend unmounted/fixture-only boundaries until a production identity control plane is independently designed and authorized.
6. Continue static route/action reconciliation for all child panels and ensure every UI affordance corresponds to a registered backend route in the selected runtime profile. Do not use browser automation yet.

### Audit limits and actions not taken
- This was source-only review of checked-in frontend code and selected backend route/bootstrap modules; no browser session, browser storage inspection, local server, API call, token, service worker, test, build or deployment was used.
- No code, route, identity, service-worker, cache, build-profile or schema change was made.
- No tests/workflows, migrations, database probes, application startup, browser automation, API requests, object storage, MQTT, subprocess fixtures, scanner, Docker build, deployment or field activity performed.

Status: ENGINEERING_OPEN — FRONTEND SESSION/STORAGE SOURCE AUDIT RECORDED — SERVICE WORKER PRESENT BUT NOT REGISTERED IN CHECKED-IN APP — IDENTITY ADMIN UIs DISTINCT FROM MOUNTED PRODUCTION ROUTES — FOREST CLIENT EXPIRY UX GAP — MANAGED FRONTEND BUILD HOLD — ACTION/ROUTE MATRIX PARTIAL — TESTS_DEFERRED — PRODUCTION_HOLD


## Frontend child-panel action-to-route and backend writer/migration reconciliation — increment 4 — 22 December 2026

### Scope and method
- Re-read the complete forest workspace route-call sites and the child-panel callback contracts for equipment, gateway, spatial, specialist, planning, preparedness, ecology, qualification, commissioning, lifecycle and readiness.
- Re-read main application router registration and the route declarations/selected handler and migration source for device provisioning, measurement, gateway diagnostics, spatial assessment, dossiers, dossier review and site design.
- This is source inspection only. No application startup, browser/API call, test, build, workflow, database access, migration replay, scanner, Docker build, external service, object storage, MQTT, deployment or field operation was performed.

### Runtime route registration — exact source boundary
- The normal application mounts forest context and observation routers only when `RUNTIME.forest_enabled` is true. The observation router receives the configured simulation flag; a forest-domain flag alone does not make synthetic writes operational.
- The advanced forest route family is mounted only when all three conditions hold: forest domain enabled, environment is `development` or `test`, and `RUNTIME.simulation` is true. This includes synthetic signed intake, review, incident/response/closure/recovery/lifecycle, dossier/site-design/dossier-review, ASU sets, device provisioning/health/measurement/equipment workspace, gateway registration/workspace, spatial workspace and spatial assessment.
- Economy routers are mounted only when `RUNTIME.economy_enabled` is true.
- Consequently, the forest UI can display a panel or build-time profile without the requested advanced endpoint existing in the selected backend runtime. The route factory's principal/action checks remain authoritative after registration. No managed-runtime availability is inferred from UI visibility.
- `main.py` still invokes `init_db()` at module import and again in lifespan. This is a source-level lifecycle concern, not a runtime observation.

### Forest workspace action-to-route matrix
| UI surface / action | HTTP route | Request contract / UI behavior | Backend owner and boundary |
|---|---|---|---|
| Connect / select unit | GET `/api/v1/forest/units/{unit}/context` | Bearer token; unit in path; response scope checked before session state is set | Forest context router; active principal, organization, unit, user and context grant |
| Device reception snapshot | GET `/api/v1/forest/units/{unit}/device-health` | Read-only; no body | Device-health projection; synthetic profile only |
| Equipment workspace | GET `/api/v1/forest/units/{unit}/equipment-workspace` | Read-only; returns ASU sets/devices and display capability flags | Equipment workspace projection; capability fields are hints, not grants |
| Spatial workspace | GET `/api/v1/forest/units/{unit}/spatial-workspace` | Read-only; client validates unit, synthetic status and false operational/activation flags | Spatial workspace; scoped spatial/context grants; SRID 0 local grid |
| Gateway workspace | GET `/api/v1/forest/units/{unit}/gateway-workspace` | Read-only; client validates unit and synthetic-only fields | Gateway workspace; scoped gateway/ASU/context visibility |
| Dossier list | GET `/api/v1/forest/units/{unit}/dossiers` | Field mode; no body | Dossier router; simulation and dossier-submit authority |
| Dossier review queue | GET `/api/v1/forest/units/{unit}/dossier-review` | Review mode; no body | Dossier-review router; separate review grant |
| Manual observation history | GET `/api/v1/wildfire/units/{unit}/observations` | Field mode; validates unit, simulated status and digest shape | Observation router; own-submit history |
| Observation submit | POST `/api/v1/wildfire/units/{unit}/observations` | JSON: `client_event_id`, `kind`, `observed_at`, `note`, `simulated=true`; explicit submit or individual queued retry | Observation router; action-specific role/grant, scoped transaction, idempotency key and digest comparison |
| Review queue | GET `/api/v1/wildfire/units/{unit}/review-queue` | Review mode; no body | Review router; simulation and review authority |
| Reviewed candidates | GET `/api/v1/wildfire/units/{unit}/reviewed-candidates` | Review mode; validates synthetic candidate status and digest | Review router; reviewer-scoped read |
| Observation decision | POST `/api/v1/wildfire/units/{unit}/observations/{id}/review` | JSON: `source_digest`, `decision` (`SIMULATED_FIRE_SUPPORTED` or `DISMISSED`), `reason` | Review router; independent reviewer, source-digest recheck and terminal decision |
| Incident lifecycle snapshot | GET `/api/v1/wildfire/units/{unit}/incident-lifecycle` | Lifecycle mode; validates all operational/response/physical/ecological authority flags false | Lifecycle router; simulation-only scoped read |
| Open synthetic incident | POST `/api/v1/wildfire/units/{unit}/observations/{observation_id}/open-synthetic-incident` | JSON: `source_digest`, `reason` | Incident router; actor separation and source binding |
| Assign synthetic response | POST `/api/v1/wildfire/units/{unit}/incidents/{observation_id}/assign-synthetic-response` | JSON: `source_digest`, `assigned_to`, `assignment_kind`, `reason` | Response router; independently eligible field assignee and actor separation |
| Record synthetic execution | POST `/api/v1/wildfire/units/{unit}/incidents/{observation_id}/record-synthetic-execution` | JSON: `source_digest`, `outcome`, `note` | Response-execution handler; assigned actor and execution digest |
| Close synthetic incident | POST `/api/v1/wildfire/units/{unit}/incidents/{observation_id}/close-synthetic-incident` | JSON: `execution_digest`, `reason` | Closure handler; independent closer, execution digest and state checks |
| Assess synthetic recovery | POST `/api/v1/wildfire/units/{unit}/incidents/{observation_id}/assess-synthetic-recovery` | JSON: `execution_digest`, `assessment_kind`, `note` | Recovery handler; independent assessor; no ecological outcome verification |
| Create dossier | POST `/api/v1/forest/units/{unit}/dossiers` | JSON: `request_key`, `virtual_site`, `purpose`, `virtual_sets`; planning editor values are embedded in the payload | Dossier router; simulation, submit grant and scoped idempotency |
| Request dossier review | POST `/api/v1/forest/units/{unit}/dossiers/{id}/request-review` | JSON: `digest` | Dossier router; current digest and submit authority |
| Record dossier review | POST `/api/v1/forest/units/{unit}/dossier-review/{id}` | JSON: `digest`, `decision`, `reason` | Dossier-review router; distinct reviewer and review grant; remains synthetic review |
| Export engineering packet | GET `/api/v1/forest/units/{unit}/dossiers/{id}/engineering-export` or `/dossier-review/{id}/engineering-export` | Read-only; client checks dossier ID/digest/unit and no procurement/activation authority | Dossier export projection; not engineering certification or procurement approval |
| Site design preview | POST `/api/v1/forest/units/{unit}/site-design` | JSON from planning editor; preview request | Site-design router; deterministic non-persistent synthetic preview |
| Preparedness preview | POST `/api/v1/forest/units/{unit}/site-design/preparedness` | JSON: profile and budget | Site-design router; non-persistent scenario preview |
| Ecology preview | POST `/api/v1/forest/units/{unit}/site-design/ecology` | JSON: selected research fixture | Site-design router; non-persistent fixture evaluation |
| Specialist assessment | GET `/api/v1/forest/units/{unit}/asu-sets/{set}/spatial-assessment?run={run}` | Read-only query; run constrained by client and server | Spatial-assessment router; spatial-read + measurement-read + wildfire-review permissions; synthetic evidence assembly |
| Specialist task history | GET `/api/v1/forest/units/{unit}/asu-sets/{set}/spatial-assessment/task-history?run={run}` | Read-only query | Advisory task history; scoped actor/run and stable read transaction |
| Register inactive device | POST `/api/v1/forest/units/{unit}/asu-sets/{set}/devices` | JSON: `key_id`, `operator`, `device`, `public_key_hex` | Device provisioning; REGISTER grant, active target operator and ASU/context scope |
| Approve device test credential | POST `/api/v1/forest/units/{unit}/asu-sets/{set}/devices/{key}/approve-test` | JSON: `digest` | Device provisioning; APPROVE grant, registrar/approver separation and binding recheck |
| Revoke device test credential | POST `/api/v1/forest/units/{unit}/asu-sets/{set}/devices/{key}/revoke-test` | JSON: `digest` | Device provisioning; REVOKE grant and binding recheck |
| Read measurements | GET `/api/v1/forest/units/{unit}/asu-sets/{set}/devices/{key}/measurements?run={run}&after={n}&limit=20` | Read-only; client exposes next-page control using `next_after` | Measurement monitor; measurement-read and scoped approved binding; signature/digest verification; response remains synthetic |
| Register inactive gateway | POST `/api/v1/forest/units/{unit}/asu-sets/{set}/gateway-keys` | JSON: `key_id`, `gateway_id`, `operator_id`, `public_key_hex` | Gateway router; REGISTER plus separate operator SUBMIT authority |
| Approve gateway test credential | POST `/api/v1/forest/units/{unit}/asu-sets/{set}/gateway-keys/{key}/approve-test` | JSON: `binding_sha256` | Gateway router; APPROVE grant, registrar/operator checks and binding digest |
| Revoke gateway test credential | POST `/api/v1/forest/units/{unit}/asu-sets/{set}/gateway-keys/{key}/revoke-test` | JSON: `binding_sha256` | Gateway router; REVOKE grant and binding digest |

### Child-panel and affordance reconciliation
- Equipment, gateway, spatial, specialist, planning, preparedness, ecology, qualification, commissioning, lifecycle-editor and readiness components are callback-driven or local projection/editor components. Their API calls are owned by `frontend/app/forest/page.tsx`; the child panels do not independently create an alternative API client or authorization path.
- Qualification, commissioning and lifecycle-editor values are assembled into the planning payload and persisted only when the user explicitly saves a dossier. They are not standalone asset, OEM, commissioning or lifecycle write APIs. The resulting declarations remain unverified.
- Readiness is a read-only synthesis of already loaded snapshots. Spatial is a read-only renderer. Specialist exposes assessment and task-history reads only.
- Equipment UI consumes `can_register`, `can_measure`, `can_approve`, `can_revoke`; gateway UI consumes `can_register`, `can_approve`, `can_revoke`. These fields determine which controls are displayed at refresh time. Each backend route must independently resolve principal, scope and action grant; client flags cannot authorize a request.
- The gateway diagnostics ingestion route (`POST .../gateway-keys/{key}/diagnostics`) and spatial satellite-fixture import route (`POST .../spatial-assessment/satellite-fixtures`) exist in the backend but have no corresponding affordance in the reviewed current child panels. Treat them as backend qualification surfaces, not as user-accessible product workflows.
- The ASU-set list route exists but is not directly called by the current forest workspace; set selection is sourced through scoped equipment/gateway workspace projections.
- The dossier, observation, reviewed-candidate, device-health and workspace lists expose partial/truncated indicators, but the reviewed forest UI does not provide a continuation control for every such collection. Measurement history is the explicit child-panel flow with an `after` cursor and next-page control. A displayed `has_more` or truncated flag must not be mistaken for a complete inventory.
- Root forest action helper sends GET when no body is supplied and JSON POST when a body is supplied. It serializes actions behind a shared busy state, refreshes the workspace after accepted mutations, and performs client-side receipt checks. The helper does not use AbortController; lifecycle mutations have a separate receipt contract. These are UX/recovery semantics, not substitutes for backend authorization.
- The frontend does not send role/grant claims as authorization inputs. The backend uses the bearer principal and route-specific transaction checks. No child panel should be interpreted as proof that the route is mounted in a managed runtime.

### Direct SQL writer-to-migration reconciliation — current source-level map
| Writer family / write surface | Owning migration set | Database-enforced protections observed in source | Residual / exact boundary |
|---|---|---|---|
| Forest hierarchy, context grants and observation intake | 0001–0003 | Org/unit keys and hierarchy FKs; observation kind/simulation checks and scoped client-event uniqueness | Actor-to-org relationship is not universally a composite FK; handler rechecks user/org/unit/grants in transaction |
| Independent observation review | 0005 | Review grant relation and one terminal decision per observation; digest/reviewer checks in handler | Reviewer user/org/unit binding is not uniformly composite at DB layer; route enforces actor separation and digest |
| Synthetic incident, response, execution, closure and recovery | 0019–0023 | Source/actor composite FKs, uniqueness/state checks and append-only/immutable row guards across PostgreSQL and SQLite paths | Synthetic workflow only; no operational dispatch, physical activation or statutory authority |
| Device provisioning and test credential lifecycle | 0004, 0009–0010 | Device/set binding FKs, unique slot/identity constraints, action grant table, approval actor inequality and approval/revocation timestamp pairing | Migration 0010 does not install a transition/immutability trigger on `virtual_device_provision_records` or a DB guard on `virtual_device_keys.active`; direct privileged SQL can bypass application transition/digest rules |
| Gateway key lifecycle and diagnostic receipts | 0015–0016 | Scoped gateway grants; operator-to-ASU grant FK; key checks; PostgreSQL trigger and SQLite guards permit only defined approval/revocation transitions; diagnostic receipts are append-only (including PostgreSQL truncate guard) | Gateway read-grant table added in 0016 is not consumed by the reviewed measurement route; read-authority semantics need explicit reconciliation before relying on it |
| Synthetic spatial envelopes and set points | 0012 | Coordinate range checks and FKs to forest units, envelopes and ASU sets | DB does not enforce each point inside its envelope and does not make envelope/point rows immutable; handler performs containment checks; SRID 0 local grid only |
| Satellite/FSI fixture persistence | 0014 | Fixture update/delete protections and PostgreSQL truncate guard; fixture digest/content validation in handler | Grant is permission to access fixture data, not proof of provider authenticity, calibrated detection or real geography |
| Dossier and independent dossier review | 0006–0007 | Scoped dossier/review grant FKs, request-key uniqueness, digest/decision/reason checks, one review per dossier | No append-only trigger for dossier payload/digest or review history; privileged/direct SQL can rewrite/delete rows beyond the handler's intended transition |
| Advisory run/task event history | 0017–0018 | Append-only run receipts/task events, digest/state constraints and actor/run scoping in handlers | Identity epoch/proof is not bound to every write transaction; task scope remains synthetic |
| Commercial lot/work/task-evidence/outcome/handover | 0024–0028 | Relational FKs, unique constraints and field checks across domain tables | Previously identified composite ownership gaps remain (e.g. owner/org, producer, stakeholder, assignee, outcome/task and evidence/task binding); application parent-scope checks are not universal DB tenant isolation |
| Commercial and forest identity fixture lifecycle | 0029–0033 | Fixture-specific tables, canonical routines/authority records, actor separation and consent metadata as defined by the migrations | Separate lab/fixture implementations; not mounted as production identity administration and not proof of real eligible administrators or durable production revocation |
| Evidence object persistence | 0026 plus evidence-object route and object-store configuration | Relational evidence metadata and ownership checks | S3-compatible object write precedes metadata commit; cross-system atomicity, idempotency, orphan reconciliation, delete/retention and durable-storage guarantees remain unresolved |
| Edge outbox persistence | Local SQLite schema owned by `edge_outbox.py`; no active Alembic migration | Local checksums, bounded queue and state transitions in the helper | Filesystem-local, not tenant-bound central DB; file encryption, owner/access controls, backup, retention, replay and operator lifecycle remain open |

### Privilege, caller and completeness limits
- The route-owned raw-SQL families above use explicit SQLAlchemy transactions and, on PostgreSQL, row locks in the reviewed write handlers. This does not establish a universal restricted DB role, tenant-bound DB login, RLS policy or trusted transaction tenant identity for all application and operator paths.
- Migration source establishes schema constraints and triggers but is not a live privilege snapshot. No production database roles, grants, RLS policies, connection identities or migration replay were inspected in this increment.
- The source review does not yet enumerate every raw SQL writer in all 201 backend modules, scripts, workflows, probes, fixtures and external operator tooling. The inventory above reconciles the previously reviewed route-owned writer families; probes/CLI/workflow callers still require a path-by-path write/destructive-effect classification.
- No DB privilege conclusion should be inferred from a route-level `Depends`, an app permission check, a migration FK or a CI fixture login alone.

### Engineering freeze items added by this increment
1. Resolve DB transition guards for device key activation/provision records, including safe migration/backfill compatibility and direct-writer privilege boundary.
2. Decide and implement DB-enforced spatial envelope containment and immutable/controlled envelope/set-point lifecycle, or formally keep these objects fixture-only until that control exists.
3. Add dossier payload/review-history immutability or explicitly constrain all writers and document a verified controlled update model.
4. Reconcile gateway read-grant semantics with measurement read authority; remove unused authority ambiguity or wire the intended check in a separately reviewed change.
5. Complete route UI pagination/partial-inventory semantics for dossier, observation, review, device-health and workspace lists.
6. Define an authoritative expiry contract for the forest context/session before adding a client timer; preserve server authorization on every request.
7. Complete full backend module/script/workflow caller and direct-writer inventory, including SQL grants/roles/RLS ownership, destructive fixture cleanup and external operator paths.
8. Preserve no-UI status for satellite fixture import and gateway diagnostic ingestion until a governed user workflow and source-authenticity contract are explicitly designed.

### Status and actions not taken
- Frontend child-panel callbacks and the parent workspace's route/action contracts are now source-mapped for the listed forest surfaces. This is not a runtime route enumeration or browser acceptance.
- Route availability is established only from source conditions in `main.py`; no app startup was performed.
- The SQL/migration matrix is a reconciliation of the previously reviewed route-owned writer families, not yet a complete repository-wide raw SQL caller audit or live database privilege audit.
- No code, route, schema, migration, identity, frontend behavior, configuration or workflow was changed.
- No tests/workflows, builds, migrations/replays, DB probes, app startup, browser/API checks, object storage, MQTT, process fixtures, scanners, Docker builds, deployment, procurement or field activity performed.

Status: ENGINEERING_OPEN — FOREST CHILD-PANEL ACTION/ROUTE MATRIX SOURCE-MAPPED — ADVANCED ROUTES DEV/TEST SIMULATION ONLY — DEVICE DIRECT-SQL TRANSITION GUARD GAP — SPATIAL DB CONTAINMENT/IMMUTABILITY GAP — DOSSIER APPEND-ONLY GAP — GATEWAY READ-GRANT SEMANTICS OPEN — LIST PAGINATION GAPS RECORDED — FULL SCRIPT/WORKFLOW/PRIVILEGE WRITER AUDIT OPEN — TESTS_DEFERRED — PRODUCTION_HOLD


## Frontend command dashboard implementation — 22 Dec 2026

- Updated `frontend/app/forest/page.tsx` and `frontend/app/forest/workspace.module.css` to present the existing Forest Department workspace as an authenticated Forest Operations Centre command dashboard.
- Added a clear qualification-environment header, section navigation, authorized-unit context bar, command overview metrics, production HOLD / physical readiness / statutory-authority indicators, and workspace shortcut links.
- Dashboard metrics are derived only from already-authorized, in-memory snapshots: visible sensor credentials, equipment sets, spatial records and gateway sets. Missing snapshots display an em dash with an unavailable/not-granted explanation; no zero-count inference or fabricated live telemetry is introduced.
- Added section anchors for readiness, wildfire, equipment, spatial, gateway and dossiers. Existing backend calls, bearer-token handling, route contracts, RBAC checks and mutation handlers were not changed.
- Preserved explicit synthetic/qualification labeling and the distinction between registry/receipt evidence and physical inventory, health, field readiness or statutory authority.
- Source-only implementation. No tests, typecheck, lint, build, workflow, browser, API, database, migration, runtime, Docker, deployment or field operation was run. Visual rendering and responsive behavior remain unverified pending the post-engineering validation phase.
- Production remains HOLD; PR #3 remains draft/open/unmerged.


## Stakeholder directory expansion — 22 Dec 2026

- Expanded the Forest Operations Centre page with a persistent stakeholder directory visible before authentication, so the operating-model map is available to all page visitors and not dependent on an active workspace session.
- Added 18 stakeholder groups with participant examples, responsibilities, ARANYA platform touchpoints, and explicit authority/evidence boundaries: state leadership; circle/division/reserve leadership; sub-division/range/beat administration; frontline personnel; wildfire control room; protected-area/biodiversity teams; GIS/remote sensing/data providers; equipment/ICT/telemetry; statutory/regulatory/law-enforcement authorities; district/disaster-management partners; local communities and community institutions; research/training institutions; civil-society/conservation partners; OEMs/vendors/service providers; independent auditors/verifiers; finance/procurement/programme/funding stakeholders; citizens/public-information users; and central/cross-government institutions.
- The directory is explicitly a proposed role-based ecosystem map, not a verified MP Forest Department organogram, named-person directory, statutory delegation, signed partnership or live integration. Current titles, authority, jurisdiction, data-sharing agreements and access grants must be verified before operational use.
- Each stakeholder entry distinguishes responsibilities from platform touchpoints and states a specific boundary so that platform access, submitted evidence, provider names, planning outputs or a generated digest are not mistaken for statutory authority, source authenticity, field truth, procurement approval or independent acceptance.
- Added responsive three/two/one-column layout and keyboard-visible navigation anchor. No API, auth, route, RBAC, database or runtime behavior was changed.
- Source-only implementation. No tests, typecheck, lint, build, workflow, browser, API, database, migration, runtime, Docker, deployment or field operation was run. Visual rendering and responsive behavior remain unverified pending engineering freeze and explicit validation authorization.
- PR #3 remains open/draft/unmerged; production remains HOLD.


## Stakeholder-to-RBAC and data-access control matrix — 22 Dec 2026

The Forest Operations Centre stakeholder page now includes an 18-group access-control matrix. For each group it specifies target jurisdiction/data scope, proposed RBAC profile, identity proof, approval separation, information sensitivity and audit evidence. Permission labels are proposed design vocabulary, not a deployed role catalogue or current grants.

### Cross-cutting authorization invariants

1. **Jurisdiction and tenant scope:** derive scope from authoritative, effective-dated administrative and protected-area records plus approved tenant membership. Browser-supplied unit IDs, map layers, user-selected roles and client feature flags are not authority. Keep administrative hierarchy, legal jurisdiction, land rights, infrastructure ownership and statutory competence distinct.
2. **Delegation:** each privileged approval references the legal/order instrument, issuing authority, named office/person, scope, conditions, effective period and revocation state. No implied delegation from a title, account or organisational membership.
3. **Identity proof:** authenticate managed human/workload identity; verify active status, organisation membership, posting/assignment, role, unit grant, session/key validity and authentication strength. Privileged operations require step-up MFA/signature as applicable. Revalidate identity epoch/revocation in the same write transaction as the protected mutation.
4. **Approval separation:** encode incompatible actor sets for submitter/reviewer, registrar/approver, vendor/acceptor, task assigner/executor, incident closer/executor, estimator/sanctioner, receiver/payment approver and auditor/implementer. Enforce in API and database constraints/triggers where possible; log governed exceptions.
5. **Information sensitivity:** classify records and fields; apply least privilege, purpose limitation, field-level redaction, encryption, retention/deletion and export controls. Precise wildlife locations, informants, personnel, enforcement cases, credentials and network topology require elevated controls.
6. **Audit:** capture authenticated actor/workload, tenant and unit scope, purpose, source digest, authority/delegation ID, action, before/after state, timestamp, approval chain, access/export, denial and credential lifecycle. Append-only properties must be enforced below the application layer for privileged writers.
7. **Default deny and revocation:** grants are explicit, narrow, time-bounded, reviewable and revocable. A role label alone never grants access. Cross-agency and partner access requires a current agreement and named purpose.

### Implementation and verification boundary

- Matrix entries are target profiles only; they do not claim those exact permissions exist or are granted. Reconcile each profile with actual route dependencies and database enforcement before role provisioning.
- Open blockers: transaction-bound managed identity/epoch revalidation; trusted tenant context at the database boundary; DB roles/GRANT/RLS coverage; direct SQL/ORM writer inventory and migration-owned constraints; dossier/review append-only enforcement; workflow and fixture credential boundaries.
- Do not use this matrix as approval to provision identities, alter grants, configure integrations, publish sensitive data or activate field operations. Production remains HOLD.
- Source-only UI and documentation update. No tests, builds, migrations, DB probes, runtime, browser or deployment validation was run; visual/behavioral acceptance remains pending engineering freeze and explicit authorization.
