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
