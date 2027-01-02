# ARANYA P0-A1 Focused Forest, Spatial, Statutory and Device Source Review
Date: 2027-01-01
Repository: vishaltradewinds/Aranya
Branch: cto/spatial-postgis-qualification
PR: #3 (base cto/forest-conservation-reconciliation)
Reviewed source head: ad0d17f444070ec65a1918b0ba870d9d49be3f90

## 1. Scope and evidence boundary

This is a documentation-only, static source review. It records a focused pass over 59 backend application source files at the exact head above. The repository tree at that head was not truncated and contained 202 Python modules under backend/app/. The prior P0-A1 register recorded 80 modules as content-reviewed; because the earlier per-file reviewed set was not reconstructed in this pass, the two counts must not be added or used to claim a unique cumulative coverage total. The 202-module denominator remains authoritative; unique full-coverage completion is not established.

The focused pass selected Forest identity/authority and context, synthetic wildfire lifecycle, spatial/PostGIS, statutory/FSI, device provisioning and health, MQTT/Modbus/ONVIF/sensor/edge, OEM/gateway diagnostics, runtime configuration, database/session, schema readiness/inventory, and platform capability modules. The review used source text and static inspection only. No tests, builds, typechecks, CI, migrations, database/catalog queries, API/browser probes, container operations, live network/device calls, provider calls, or deployment actions were run.

This review is not a security certification, statutory opinion, live integration acceptance, ecological verification, or deployment approval.

## 2. Forest authority and identity

### Observed controls

- `forest_context.py` implements a read-only departmental context lookup. Its SQL joins forest units, context grants, active user and organization state, and checks the `forest:context:read` permission before querying through an Engine connection.
- `forest_rbac.py` explicitly treats role permission as necessary but insufficient; its comments state that a role does not itself grant statutory, provisioning, or physical activation authority. Several high-consequence actions are test-scoped; the statutory approval action is deliberately mapped to an empty role set.
- `department_read.py` requires explicit simulation mode and PostgreSQL, checks managed database posture and transaction read-only state, and uses a read-only execution option for its read app. This is a bounded lab/read surface, not evidence of production read-only enforcement across all routes.
- `department_dossier.py` checks simulation mode, PostgreSQL, permitted role, login/engine username correspondence, runtime role, database session identity, and active user identity before building its dossier app.
- Forest identity lifecycle code models time-bounded, distinct initiator and approver authorities, request digest binding, and action/role constraints. Candidate schema and executor/recording labs describe a multi-stage identity lifecycle and immutable evidence approach.
- Managed identity verification requires a bounded claim set and HTTPS issuer configuration, and resolves current identity/epoch from canonical state. The source describes no legacy-token fallback or live key lookup in the verification contract.

### Material gaps / limits

- Identity lifecycle and consent modules are labelled candidate/lab/probe in source. Their presence does not prove that an institution has legally delegated authority, that root authorities are populated from independently verified records, or that enrollment/revocation is production-operated.
- A source-level role/grant check is not proof of complete authorization across every route, background worker, alternate entrypoint, direct database principal, or deployment topology.
- Raw Engine injection remains a recurring router-factory pattern. Read-only checks in one app factory do not prove that every included router uses the same connection role, transaction boundary, or least-privilege posture.
- Institutional authority must remain external and evidenced. The platform must not convert an application role, fixture, synthetic grant, or capability flag into statutory authorization.

## 3. Synthetic wildfire workflow

### Observed controls

- Observation intake is explicitly bounded and labels its receipts as non-operational. The route checks simulation mode, role permission, and database-backed unit/context/observation grant state; writes are enclosed in an Engine transaction.
- Incident opening is described as synthetic and separate from observation and review authority. Response assignment, review, closure, recovery assessment, and lifecycle projection use distinct grant tables and role/action checks.
- Response and closure receipts explicitly deny operational incident status, response authorization, and physical activation. Recovery receipts explicitly deny recovery verification.
- Review and closure flows bind source digests across observations and subsequent synthetic records. Lifecycle projections represent stages and next actions without creating new write authority.
- Native probes are explicitly documented as disposable integrated-lab exercises, with synthetic fixture setup and HTTP-level checks.

### Material gaps / limits

- These modules qualify a synthetic workflow shape; they do not establish an operational incident command system, live dispatch, emergency communications, responder safety, resource availability, inter-agency coordination, or statutory control-room authority.
- A synthetic execution/closure/recovery record is not proof that field action occurred or that ecological recovery was achieved. Independent field evidence, chain of custody, geospatial/time provenance, authorized reviewer sign-off, and monitoring over time remain acceptance requirements.
- The presence of native HTTP/database probes in the repository is not evidence that they were run in this audit or that any production route is accepted.

## 4. Spatial and PostGIS

- `spatial_workspace.py` and `spatial_assessment.py` use unit-scoped synthetic envelope/set data and explicit spatial grants, context grants, active-unit/user/organization predicates, and role permissions.
- Spatial assessment checks bounds and point containment in application logic and, when PostgreSQL is used, checks PostGIS availability and uses `ST_Covers(ST_MakeEnvelope(...), ST_SetSRID(ST_MakePoint(...), ...))` for containment.
- The PostGIS acceptance probe builds a disposable hierarchy, synthetic envelopes, points, grants, and observation fixtures. Its source explicitly scopes it to a disposable PostgreSQL/PostGIS lab.
- Spatial receipts deny physical activation and operational incident authority.

### Material gaps / limits

- Synthetic geometry is not an authoritative forest boundary, cadastral record, notified protected-area polygon, fire perimeter, habitat layer, or field-verified feature.
- SRID 0 in the inspected containment expression is not a defensible production geospatial reference-system decision. Production spatial contracts must explicitly define authoritative CRS/SRID, transformations, precision/tolerance, geometry validity, boundary provenance/version, and jurisdictional ownership.
- No production PostGIS availability, extension version, index plan, spatial query performance, data quality, boundary licensing, or field accuracy was established in this source-only pass.

## 5. Statutory policy and FSI

- `statutory_policy.py` describes itself as pure synthetic readiness policy, not an authorization service. Its phase model requires explicit evidence categories and its result defaults physical activation authorization to false.
- `regulatory.py` models rules and returns conditional/incomplete eligibility language; it explicitly states that statutory authority remains external.
- FSI adapter/register/acceptance modules preserve original source bytes and distinguish fixture records from official-source verification. The inspected acceptance contract expects confidence to remain unset, official-source verification false, operational incident false, and feedback not sent.
- Institutional interoperability is a catalogue of candidate institutional source relationships and authority contracts, and expressly disclaims live endpoint/network access.

### Material gaps / limits

- Policy fixtures and rule tables are not a maintained legal register. Each rule needs authoritative source, jurisdiction, effective date, amendment/supersession history, competent authority, applicability logic, interpretation owner, and review date.
- FSI/FAMS, Van Agni, M-STrIPES, SACHET, CAMPA/e-Green Watch, PARIVESH and other named systems remain candidate integration relationships until access, data-sharing basis, API/format contracts, provenance, reconciliation, operational owner, and acceptance evidence are established.
- No official-source data ingestion, external authority confirmation, or regulatory interpretation was performed.

## 6. Device, gateway, and edge integrations

- MQTT modules describe a synthetic MQTT 5 bridge, exact topic ACLs, per-device credentials, TLS configuration, and a lab broker/bridge exercise. The MQTT runtime enforces TLS 1.2 minimum and uses explicit username/password and CA trust.
- Modbus and ONVIF profiles are offline fixture validators. The ONVIF profile rejects unexpected hosts and credentials in the stream URI and does not request a stream; its receipt explicitly denies physical activation.
- Sensor measurement and device-health modules classify credential/quality/reception states and keep physical-health verification false.
- Virtual edge transport is a localhost/lab-token HTTP path. Edge OEM capture disallows external device/path/URL/credential/transport inputs. The local outbox uses a private file mode check, SQLite transactions, and durable sync settings.
- Device provisioning and gateway workspace/diagnostic routers check simulation mode, scoped grants, active user/unit/set state, and action-specific roles. Diagnostic delivery is explicitly diagnostic-only and does not accept arbitrary destinations or operational data.

### Material gaps / limits

- These are lab/fixture/offline or synthetic adapters, not accepted live integrations. No device was connected, provisioned, commissioned, calibrated, tested, or activated.
- Production acceptance still requires a device/OEM inventory, supported firmware matrix, mutual authentication and certificate lifecycle, secure secret distribution/rotation/revocation, network segmentation, broker hardening, replay protection, monotonic sequence/time policy, offline buffering/reconciliation, signed firmware/update controls, clock integrity, health/SLA monitoring, tamper evidence, and field safety approval.
- MQTT credentials and TLS in source do not establish production certificate issuance, broker deployment hardening, topic isolation in the actual broker, or credential rotation operations.
- Modbus and ONVIF source reviewed here is offline profile validation, not live protocol interoperability or sensor accuracy verification.
- The edge outbox's local filesystem protections do not by themselves establish host hardening, encryption at rest, backup/restore, disk exhaustion controls, or secure device custody.

## 7. Runtime, database, schema, and capability controls

- `runtime_config.py` is described as fail-closed. The inspected source validates issuer URL shape, JWT secret minimum length, managed database credentials, explicit `sslmode=verify-full`, CA path constraints, and disables GSS encryption for the managed database configuration.
- `db.py` constructs the SQLAlchemy Engine and a shared `SessionLocal` at import from environment-derived runtime settings. It also contains ORM declarations for application entities.
- `schema_readiness.py` inspects migration head and managed runtime-role characteristics, including superuser/bypass-RLS/role-membership and schema ownership/create privileges. Its own comment says this is not a complete RLS audit.
- `schema_inventory.py` is a read-only ORM/Alembic/PostgreSQL catalog inventory utility.
- `platform_capabilities.py` expressly says capability discovery is informational and never an authorization grant.

### Material gaps / limits

- Static source checks cannot establish actual production environment values, secret-manager controls, TLS certificate validity/rotation, database role grants, RLS policies, connection pool behavior, backups, restore, failover, monitoring, or deployed process topology.
- Runtime configuration validation is not proof that all deployment environments use the intended settings or that every entrypoint imports and enforces the same configuration.
- A schema inventory/readiness utility is not a completed catalog audit. The audit did not query a database, compare live migration head, inspect live RLS policies, or verify grants.
- Shared Engine/session infrastructure and router factories require a complete route-to-transaction and principal-to-database-role map, including background workers and scripts.
- Capability endpoints must remain informational. Frontend visibility and route registration cannot substitute for server-side authorization.

## 8. Priority findings and closure requirements

| Priority | Finding | Required closure evidence |
|---|---|---|
| P0 | Institutional authority is represented by application contracts and synthetic grants, not yet independently evidenced live delegation | Signed authority/delegation register, verified institutional principals, scoped grants, revocation process, and independent acceptance |
| P0 | Synthetic wildfire lifecycle can be mistaken for operational capability if labels are lost downstream | End-to-end intended-vs-verified/synthetic provenance, operational command boundary, field evidence and independent ecological verification contracts |
| P0 | Production authorization and database least privilege are not established by source inspection | Complete route/worker/script-to-principal map, live role/RLS/grant audit, transaction/locking proof, and negative authorization evidence |
| P1 | Spatial foundation uses synthetic data and SRID 0 in a PostGIS containment check | Authoritative datasets, explicit CRS/SRID policy, geometry validation, provenance/versioning, performance and accuracy acceptance |
| P1 | Statutory/FSI connectors remain fixture/catalogue contracts | Legal source register and institution-approved interface/data-sharing agreements with end-to-end acceptance evidence |
| P1 | Device/gateway paths are lab/offline/localhost contracts | Hardware/OEM, security, calibration, field safety, reliability, and operational support acceptance |
| P1 | Runtime and schema source controls do not establish deployed posture | Environment-by-environment configuration evidence, live DB security/catalog evidence, backups/restore/failover and observability evidence |
| P2 | Capability/readiness surfaces may be overinterpreted by UI or operators | Explicit informational semantics, server-side authorization tests after validation authorization, and operator-facing state definitions |

## 9. Status and next engineering work

- Focused source review: 59 backend application files fetched and statically inspected at the recorded head.
- Backend application denominator: 202 Python modules.
- Unique cumulative reviewed count: not asserted; prior P0-A1 recorded 80 content-reviewed modules, but overlap has not been reconciled.
- Remaining source review: continue the full module inventory, then review backend tests, Alembic migrations, scripts, infrastructure, frontend, workflows, deployment manifests, and provider configuration as separate evidence classes.
- No source implementation was changed by this review.
- No validation or runtime operation was performed.
- Production remains HOLD / NO-GO.
- PR #3 remains open, draft, and unmerged.
- No merge, deployment, main-branch change, database/configuration mutation, identity provisioning, external integration activation, procurement, or field operation is authorized by this document.

## 10. CTO disposition

The source establishes meaningful synthetic architecture and multiple deliberate fail-closed boundaries. It does not establish a deployable institutional forest operations system. The next step is not to activate integrations or declare readiness; it is to complete source coverage and close the P0 authority, database-security, and intended-versus-verified evidence contracts, then seek explicit authorization for a separately controlled validation phase.
