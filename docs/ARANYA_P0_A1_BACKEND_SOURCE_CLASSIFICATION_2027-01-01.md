# ARANYA P0-A1 backend source classification — 1 January 2027

## Status

**P0_A1_BACKEND_REVIEW_ADVANCED — TREE_CLASSIFIED — 80_OF_202_APP_MODULES_CONTENT_REVIEWED — EXECUTION_SURFACES_PARTIALLY_MAPPED — P0-A1_NOT_CLOSED.**

Reviewed repository head: `0e7e5d3ec99c570e6d8f7fa9dd963c82ff53e7f5` on `cto/spatial-postgis-qualification`, PR #3.

This is a documentation-only static review. No source was changed. No Python code, scanner, test, build, typecheck, CI, migration, database/catalog query, API/browser probe, container, provider or deployment operation was run.

## 1. Backend tree denominator

At this head the recursive Git tree contains 357 entries under `backend/`:

| Backend path class | Entries | Interpretation |
|---|---:|---|
| `backend/app/` | 202 | Application modules; mix of HTTP routers, domain helpers, identity/security, probes/labs and integrations. |
| `backend/tests/` | 114 | Test source; not evidence that tests pass. |
| `backend/alembic/versions/` and environment | 34 | Migration history and execution environment; privileged separate process. |
| `backend/scripts/` | 2 | Script entrypoints; includes evidence reconciliation. |
| `backend/tools/` | 1 | Static source-execution-map scanner. |
| Backend config/constraints | 4 | Alembic, package/dependency and qualified dependency constraints. |

The 202 application-module count is a path count, not a count of production endpoints or runtime-loaded modules. 80 of these modules were fetched and statically inspected during this pass. The remaining 122 app modules have not been individually content-reviewed here. The 114 test files and 34 migration entries have not been exhaustively reviewed in this P0-A1 pass.

## 2. Entrypoint review: `backend/app/main.py`

The current main module was fetched and inspected. It establishes these concrete facts:

1. FastAPI lifespan calls `require_release_authority(RUNTIME)`, `init_db()`, and conditionally `check_database(engine, managed=True, require_restricted_role=RUNTIME.managed)` when migrations are required. The module also invokes `require_release_authority(RUNTIME)` at import/application construction.
2. CORS origins are read from `ARANYA_ALLOWED_ORIGINS`; the default is localhost origins. Credentials are disabled in the CORS middleware, but this alone does not prove application authentication or production ingress configuration.
3. Economy router registration is conditional on `RUNTIME.economy_enabled`. It includes AI, network, journey, work, transaction and evidence-object routers.
4. Forest router registration is conditional on `RUNTIME.forest_enabled`; both `make_forest_router(engine)` and `make_observation_router(engine, simulation=RUNTIME.simulation)` receive the raw Engine.
5. Additional Forest routers are included only when Forest is enabled, environment is development/test, and simulation is enabled. This branch imports signed intake, review, incident, response, closure, recovery, lifecycle, dossier, site design, dossier review, ASU sets, device provisioning, gateway diagnostics/workspace, device health, measurement, equipment and spatial routers.
6. Commercial lot, evidence, audit and transition handlers in this module create route-local `SessionLocal()` contexts and commit in the handler. Lot creation invokes `assert_current_commercial_identity(db.connection(), principal, lock=True)` on that session's connection before writing. This is a useful same-session check, but does not implement the proposed signed request ticket, authoritative DB context verifier or common request UoW.
7. `/health/ready` performs release-authority and database readiness checks. It is not an end-to-end deployment qualification, and its actual behavior depends on the deployed runtime configuration.
8. `/api/v1/platform/capabilities` exposes route-registration metadata; the docstring explicitly says it does not grant access to protected resources.

**CTO finding:** route inclusion flags are a material security boundary and must be verified against deployed configuration, not inferred from source defaults. Passing raw Engine objects to Forest router factories preserves per-handler connection creation and remains inconsistent with the proposed request-scoped transaction/ticket boundary.

## 3. Reviewed module classification (80 fetched modules)

Classification below is based on module purpose/name and source-text indicators observed during static inspection. Keyword indicators are not proof of reachability, actual side effects, or absence of unobserved effects. A module may belong to multiple classes.

### 3.1 Commercial identity, authorization and transaction domain

Reviewed modules include:

- Core/authority: `commercial_identity.py`, `commercial_identity_invitation.py`, `commercial_identity_lifecycle.py`, `commercial_identity_token.py`, `commercial_identity_readiness.py`, `commercial_lot_authority.py`, `commercial_work_authority.py`, `commercial_task_evidence.py`, `commercial_receipt_read.py`, `commercial_transition_runtime.py`, `commercial_handover_packet.py`, `commercial_review_grant_lifecycle.py`, `commercial_source_governance.py`, `commercial_measurement_source.py`.
- Candidate/lab/probe families: `commercial_identity_admin_read.py`, `commercial_identity_admin_write_lab.py`, `commercial_identity_browser_lab.py`, `commercial_identity_canonical_probe.py`, `commercial_identity_credential_http_lab.py`, `commercial_identity_credential_lab.py`, `commercial_identity_credential_native_lab.py`, `commercial_identity_dashboard_native_lab.py`, `commercial_identity_enrollment_native_lab.py`, `commercial_identity_execution_http_lab.py`, `commercial_identity_governed_browser_lab.py`, `commercial_identity_native_probe.py`, `commercial_identity_request_native_lab.py`, `commercial_identity_session_lab.py`, `commercial_identity_transaction_lab.py`, `commercial_epoch_application_probe.py`, `commercial_epoch_application_write_probe.py`, `commercial_epoch_browser_lab.py`, `commercial_epoch_http_lab.py`, `commercial_epoch_mutation_browser_lab.py`, `commercial_epoch_runtime_bridge.py`, `commercial_epoch_writer_probe.py`, `commercial_field_native_probe.py`, `commercial_handover_native_probe.py`, `commercial_handover_write_probe.py`, `commercial_mediated_api_probe.py`, `commercial_mediated_handover_probe.py`, `commercial_mediated_review_probe.py`, `commercial_native_probe.py`, `commercial_read_login_probe.py`, `commercial_review_grant_admin_http_lab.py`, `commercial_review_grant_browser_lab.py`, `commercial_review_grant_canonical_execution_lab.py`, `commercial_review_grant_interlock_lab.py`, `commercial_review_grant_native_lab.py`, `commercial_review_grant_persistence_candidate.py`, `commercial_review_grant_persistence_native_lab.py`, `commercial_review_grant_readiness.py`, `commercial_review_grant_recovery_lab.py`, `commercial_review_grant_transaction_lab.py`, `commercial_review_write_probe.py`, `commercial_reviewer_login_probe.py`, `commercial_source_attested_probe.py`, `commercial_source_authority_probe.py`, `commercial_source_event_probe.py`, `commercial_source_governance_probe.py`, `commercial_write_probe.py`, `commercial_challenge_probe.py`, `commercial_attestation.py`, `commercial_field_criteria.py`, `commercial_verifier_snapshot.py`, `commercial_verify_worker.py`, `commercial_epoch_*` family.
- These modules contain combinations of DB access, identity/permission/token handling, signatures/verification, HTTP, filesystem and subprocess indicators. They must not be treated as production-ready merely because candidate/probe paths exist. Each candidate needs a clear disposition (production path, lab-only, test-only, superseded, or remove) and a verified import/route reachability record.

### 3.2 Database and institutional authority

Reviewed: `db.py`, `auth.py`, `forest_context.py` (prior review), `department_dossier.py`, `department_read.py`, `department_token.py`, `db_login_probe.py`, `db_security_probe.py`, `db_tls_probe.py`.

Key distinctions:
- `db.py` is the shared engine/session/model foundation and must be treated as a critical trust boundary, not merely a connection utility.
- `auth.py` and token modules provide application-level identity/claims behavior; they do not by themselves prove database-enforced tenant or statutory authorization.
- Department read/dossier/token modules represent institutional read/authority concerns; statutory authority and departmental role assignment require separate source and policy review.
- DB login/security/TLS probes are qualification tools. Their existence is not a passing result and their credentials must not be confused with API runtime credentials.

### 3.3 Forest, evidence, devices and edge

Reviewed: `asset_commissioning.py`, `asset_lifecycle.py`, `asu_sets.py`, `device_health.py`, `device_provisioning.py`, `diagnostic_delivery.py`, `diagnostic_tls.py`, `dossier_diagnostics.py`, `dossier_review.py`, `ecological_research.py`, `edge_adapter.py`, `edge_oem_capture.py`, `edge_outbox.py`, `equipment_workspace.py`, `evidence.py`.

Indicators and design implications:
- Several router modules accept an Engine and open their own DB connection/transaction; route transaction ownership and DB context installation remain to be mapped module-by-module.
- Device/OEM/diagnostic paths require a distinct device principal, transport security, replay protection and capability policy. A signed payload or device profile does not establish that a physical device is authorized for a particular protected asset or action.
- `edge_outbox.py` combines persistence, local filesystem/edge concerns and verification indicators. Local outbox state must not be equated with authoritative central evidence or successful delivery.
- Evidence abstractions and evidence-object persistence are distinct layers; object-store custody, DB metadata and reconciliation remain a multi-system consistency boundary.
- Ecological research and design modules may be advisory/read-model paths; do not imply statutory authority or field outcomes without accepted evidence.

### 3.4 Advisory, AI and other reviewed modules

Reviewed: `advisory_ledger.py`, `advisory_native_probe.py`, `advisory_task_native_probe.py`, `advisory_tasks.py`, `advisory_verify_worker.py`, `advisory_write_probe.py`, `ai_api.py`, `ai_gateway.py`.

- Advisory ledger/task modules include DB and worker/verifier-related indicators. Preserve caller-owned transaction boundaries; distinguish advisory outputs from decisions by an authorized officer.
- AI API/gateway modules include external-network/provider-egress indicators. Provider access, data minimization, retention and credentials need a separate outbound principal and policy.
- Probe and verifier modules must be classified as executable qualification utilities, not silently treated as ordinary request handlers or trusted workers.

## 4. Side-effect classification from this pass

| Side-effect family | Evidence encountered | Required control |
|---|---|---|
| SQL reads/writes/transactions | Commercial, DB, advisory, edge and Forest modules | One explicit transaction owner; ticket/context installed and verified on the same DB connection; no hidden Engine/session creation in protected helpers. |
| HTTP/provider network | AI, mediated probes, browser/HTTP labs, edge diagnostics | Egress allowlist, provider-specific principal, timeouts, payload minimization, audit and no implicit access to restricted Forest data. |
| Subprocess | Native/mediated probes and runtime bridge indicators | Explicit allowlisted executable, bounded arguments/environment/time/output, no shell interpolation, separate operator/lab principal. |
| Filesystem | Browser labs, probes, TLS/evidence/edge paths | Explicit workspace, safe path handling, permissions, retention and no trust in local files as authoritative records. |
| Cryptographic verification | Identity, attestation, token, verifier and diagnostic paths | Key custody/rotation/revocation, issuer/audience/purpose binding, replay controls and authoritative verification. |
| Device/MQTT/edge | Edge, OEM, device, diagnostic and MQTT-related modules | Separate device identity, broker/topic ACL, mTLS, anti-replay, asset binding and safety interlocks. |
| Worker/scheduling | Advisory task and verifier worker indicators | No scheduler/queue reachability assumed; identify external scheduler, worker principal, retry/idempotency and transaction scope. |

## 5. Unreviewed and unresolved backend modules

The 122 app modules not individually fetched in this pass remain open for source classification. The 114 test files, 34 migration entries, 2 scripts, scanner, package constraints and all dependency/transitive execution behavior also remain to be reconciled. The module list and current tree must be refreshed before later edits because the branch may advance.

The most important next source batches are:
1. Remaining core Forest routers and wildfire lifecycle/response/recovery/closure modules.
2. Spatial, statutory, FSI, OEM, sensor, Modbus/ONVIF, MQTT and virtual-edge modules.
3. Runtime configuration, schema readiness/inventory, migration ownership, platform capabilities and main DB/session helpers.
4. Every remaining probe/lab/candidate module, with explicit reachability and retirement status.
5. CLI scripts, migrations and scanner; tests are a separate evidence class, not production code.

## 6. P0-A1 acceptance criteria

P0-A1 cannot close until:
- All 202 app modules are classified with evidence from source, not filename alone.
- Every HTTP router is mapped to its mount condition and dependency chain.
- Every SQL/Engine/Session/Connection call site is mapped to transaction owner and context-ticket behavior.
- Every network, subprocess, filesystem, object-store, device, worker and scheduler side effect is mapped to a principal, scope, retry/idempotency behavior and audit record.
- Lab/probe/candidate modules have explicit production-reachability status and cannot be accidentally exposed by runtime flags.
- Migration, script, tool and test code are separately classified.
- No unknown external worker/provider/edge process is represented as absent merely because it is not visible in the app module scan.

## 7. Disposition

**P0-A1 remains IN PROGRESS.** The main entrypoint and 80 app modules have been reviewed; this is meaningful source coverage, not a complete backend audit. Do not declare P0-A complete, do not authorize implementation of the trust foundation on the basis of this partial map, and retain PR #3 open/draft/unmerged with production HOLD / NO-GO.
