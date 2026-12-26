# ARANYA backend module inventory — 21 December 2026

Repository: `vishaltradewinds/Aranya`  
Branch: `cto/spatial-postgis-qualification`  
Source tree head inspected: `76ec9c39e3627c8e5d6c07103462100fc2b043f3`  
Scope: all `201` Python modules directly under `backend/app/` (including `__init__.py`).

## Inventory method and limits

This is an exhaustive **path inventory** of the package at the recorded tree SHA, with conservative filename-based triage labels. A label is a review queue, not proof of runtime reachability, write behavior, or safety. The list does not include nested packages, scripts outside `backend/app/`, frontend code, CI workflows, or all importers/callers. No test, workflow, migration replay, database probe, schema inventory command, app startup, or runtime route enumeration was executed. The source inspection below is a targeted spot-check, not a claim that all 201 modules have been read line-by-line.

## Path inventory by first-pass review queue

### domain/service/adapter candidate — call sites and side effects must be checked (49)

- `backend/app/__init__.py`
- `backend/app/advisory_tasks.py`
- `backend/app/ai_gateway.py`
- `backend/app/asset_commissioning.py`
- `backend/app/asu_sets.py`
- `backend/app/commercial_attestation.py`
- `backend/app/commercial_field_criteria.py`
- `backend/app/commercial_handover_packet.py`
- `backend/app/commercial_measurement_source.py`
- `backend/app/commercial_source_governance.py`
- `backend/app/commercial_task_evidence.py`
- `backend/app/commercial_verifier_snapshot.py`
- `backend/app/department_dossier.py`
- `backend/app/deployment_dossier.py`
- `backend/app/design_snapshot.py`
- `backend/app/device_health.py`
- `backend/app/device_provisioning.py`
- `backend/app/dossier_review.py`
- `backend/app/ecological_research.py`
- `backend/app/evidence.py`
- `backend/app/evidence_evaluation.py`
- `backend/app/hierarchy_bom.py`
- `backend/app/institutional_interoperability.py`
- `backend/app/intent.py`
- `backend/app/measurement_monitor.py`
- `backend/app/module_bom.py`
- `backend/app/oem_interoperability.py`
- `backend/app/onvif_camera_profile.py`
- `backend/app/preparedness_combinatorial.py`
- `backend/app/preparedness_conservation.py`
- `backend/app/preparedness_wildfire_planner.py`
- `backend/app/provenance.py`
- `backend/app/regulatory.py`
- `backend/app/sensor_measurement.py`
- `backend/app/spatial_assessment.py`
- `backend/app/specialist_triage.py`
- `backend/app/sps30_profile.py`
- `backend/app/state.py`
- `backend/app/statutory_policy.py`
- `backend/app/vedirect_battery_profile.py`
- `backend/app/vedirect_solar_profile.py`
- `backend/app/virtual_signed_intake.py`
- `backend/app/wildfire_closure.py`
- `backend/app/wildfire_incident.py`
- `backend/app/wildfire_observation.py`
- `backend/app/wildfire_recovery.py`
- `backend/app/wildfire_response.py`
- `backend/app/wildfire_review.py`
- `backend/app/wxt536_profile.py`

### worker/transport/adapter candidate — execution and external effects must be checked (16)

- `backend/app/advisory_ledger.py`
- `backend/app/advisory_verify_worker.py`
- `backend/app/commercial_epoch_runtime_bridge.py`
- `backend/app/commercial_transition_runtime.py`
- `backend/app/commercial_verify_worker.py`
- `backend/app/edge_adapter.py`
- `backend/app/edge_oem_capture.py`
- `backend/app/edge_outbox.py`
- `backend/app/fsi_adapter.py`
- `backend/app/lifecycle_verify_worker.py`
- `backend/app/modbus_read_adapter.py`
- `backend/app/mqtt_link.py`
- `backend/app/mqtt_runtime.py`
- `backend/app/register_adapter.py`
- `backend/app/runtime_config.py`
- `backend/app/virtual_edge.py`

### probe/lab/qualification candidate — reachability must be checked (93)

- `backend/app/advisory_native_probe.py`
- `backend/app/advisory_task_native_probe.py`
- `backend/app/advisory_write_probe.py`
- `backend/app/commercial_challenge_probe.py`
- `backend/app/commercial_epoch_application_probe.py`
- `backend/app/commercial_epoch_application_write_probe.py`
- `backend/app/commercial_epoch_browser_lab.py`
- `backend/app/commercial_epoch_http_lab.py`
- `backend/app/commercial_epoch_mutation_browser_lab.py`
- `backend/app/commercial_epoch_writer_probe.py`
- `backend/app/commercial_field_native_probe.py`
- `backend/app/commercial_handover_native_probe.py`
- `backend/app/commercial_handover_write_probe.py`
- `backend/app/commercial_identity_admin_write_lab.py`
- `backend/app/commercial_identity_browser_lab.py`
- `backend/app/commercial_identity_canonical_probe.py`
- `backend/app/commercial_identity_credential_http_lab.py`
- `backend/app/commercial_identity_credential_lab.py`
- `backend/app/commercial_identity_credential_native_lab.py`
- `backend/app/commercial_identity_dashboard_native_lab.py`
- `backend/app/commercial_identity_enrollment_native_lab.py`
- `backend/app/commercial_identity_execution_http_lab.py`
- `backend/app/commercial_identity_governed_browser_lab.py`
- `backend/app/commercial_identity_native_probe.py`
- `backend/app/commercial_identity_request_native_lab.py`
- `backend/app/commercial_identity_session_lab.py`
- `backend/app/commercial_identity_transaction_lab.py`
- `backend/app/commercial_mediated_api_probe.py`
- `backend/app/commercial_mediated_handover_probe.py`
- `backend/app/commercial_mediated_review_probe.py`
- `backend/app/commercial_native_probe.py`
- `backend/app/commercial_read_login_probe.py`
- `backend/app/commercial_review_grant_admin_http_lab.py`
- `backend/app/commercial_review_grant_browser_lab.py`
- `backend/app/commercial_review_grant_canonical_execution_lab.py`
- `backend/app/commercial_review_grant_interlock_lab.py`
- `backend/app/commercial_review_grant_native_lab.py`
- `backend/app/commercial_review_grant_persistence_native_lab.py`
- `backend/app/commercial_review_grant_recovery_lab.py`
- `backend/app/commercial_review_grant_transaction_lab.py`
- `backend/app/commercial_review_write_probe.py`
- `backend/app/commercial_reviewer_login_probe.py`
- `backend/app/commercial_source_attested_probe.py`
- `backend/app/commercial_source_authority_probe.py`
- `backend/app/commercial_source_event_probe.py`
- `backend/app/commercial_source_governance_probe.py`
- `backend/app/commercial_write_probe.py`
- `backend/app/db_login_probe.py`
- `backend/app/db_security_probe.py`
- `backend/app/db_tls_probe.py`
- `backend/app/diagnostic_delivery.py`
- `backend/app/diagnostic_tls.py`
- `backend/app/dossier_diagnostics.py`
- `backend/app/evidence_guard_probe.py`
- `backend/app/forest_identity_admin_lab.py`
- `backend/app/forest_identity_browser_lab.py`
- `backend/app/forest_identity_confirmed_execution_lab.py`
- `backend/app/forest_identity_contention_probe.py`
- `backend/app/forest_identity_context_lab.py`
- `backend/app/forest_identity_execution_probe.py`
- `backend/app/forest_identity_executor_lab.py`
- `backend/app/forest_identity_login_lab.py`
- `backend/app/forest_identity_record_lab.py`
- `backend/app/forest_identity_record_probe.py`
- `backend/app/forest_identity_restricted_record_lab.py`
- `backend/app/forest_identity_schema_probe.py`
- `backend/app/forest_identity_sealed_execution_lab.py`
- `backend/app/forest_identity_sealed_login_lab.py`
- `backend/app/forest_identity_session_lab.py`
- `backend/app/forest_identity_write_lab.py`
- `backend/app/fsi_acceptance.py`
- `backend/app/gateway_diagnostics.py`
- `backend/app/gateway_native_probe.py`
- `backend/app/gateway_tls_acceptance.py`
- `backend/app/gateway_workspace_probe.py`
- `backend/app/gateway_write_probe.py`
- `backend/app/incident_native_probe.py`
- `backend/app/lab_demo.py`
- `backend/app/lifecycle_login_probe.py`
- `backend/app/lifecycle_read_probe.py`
- `backend/app/migration_ownership_probe.py`
- `backend/app/mqtt_acceptance.py`
- `backend/app/oem_qualification.py`
- `backend/app/recovery_write_probe.py`
- `backend/app/reduced_dossier_probe.py`
- `backend/app/reduced_read_probe.py`
- `backend/app/restricted_numeric_probe.py`
- `backend/app/restricted_observation_probe.py`
- `backend/app/restricted_runtime_probe.py`
- `backend/app/signed_oem_diagnostics.py`
- `backend/app/spatial_postgis_probe.py`
- `backend/app/specialist_qualification.py`
- `backend/app/virtual_lab.py`

### API/read/workspace candidate — route registration and dependencies must be checked (19)

- `backend/app/ai_api.py`
- `backend/app/commercial_identity_admin_read.py`
- `backend/app/commercial_identity_readiness.py`
- `backend/app/commercial_receipt_read.py`
- `backend/app/commercial_review_grant_readiness.py`
- `backend/app/department_read.py`
- `backend/app/equipment_workspace.py`
- `backend/app/evidence_objects_api.py`
- `backend/app/forest_context.py`
- `backend/app/fsi_register.py`
- `backend/app/gateway_workspace.py`
- `backend/app/journey_api.py`
- `backend/app/main.py`
- `backend/app/network_api.py`
- `backend/app/schema_readiness.py`
- `backend/app/site_design_api.py`
- `backend/app/spatial_workspace.py`
- `backend/app/transaction_api.py`
- `backend/app/work_api.py`

### security/persistence/authority candidate — direct writes and trust boundaries must be checked (24)

- `backend/app/asset_lifecycle.py`
- `backend/app/auth.py`
- `backend/app/commercial_identity.py`
- `backend/app/commercial_identity_invitation.py`
- `backend/app/commercial_identity_lifecycle.py`
- `backend/app/commercial_identity_token.py`
- `backend/app/commercial_lot_authority.py`
- `backend/app/commercial_review_grant_documentary_link_candidate.py`
- `backend/app/commercial_review_grant_lifecycle.py`
- `backend/app/commercial_review_grant_persistence_candidate.py`
- `backend/app/commercial_work_authority.py`
- `backend/app/db.py`
- `backend/app/department_token.py`
- `backend/app/forest_identity_consent_candidate.py`
- `backend/app/forest_identity_consent_metadata.py`
- `backend/app/forest_identity_dual_session.py`
- `backend/app/forest_identity_lifecycle.py`
- `backend/app/forest_identity_schema_candidate.py`
- `backend/app/forest_rbac.py`
- `backend/app/managed_identity_resolution.py`
- `backend/app/managed_identity_token.py`
- `backend/app/models.py`
- `backend/app/schema_inventory.py`
- `backend/app/wildfire_lifecycle.py`

## Targeted source findings from this increment

### Application bootstrap and route exposure

- `backend/app/main.py` has module-level `require_release_authority(RUNTIME)`, constructs the FastAPI app, installs routers conditionally, and calls `init_db()` both in lifespan and again at module import. The import-time call is a lifecycle side effect and should be removed or isolated behind an explicit application factory/startup boundary before broader import-based tooling is safe.
- Economy routers are registered when `RUNTIME.economy_enabled`; forest context and observation routers when `RUNTIME.forest_enabled`; a large set of synthetic routers is registered only for forest-enabled development/test with simulation true. This is source-derived routing, not a live deployed route inventory.
- `commercial_identity_session_lab.install_read_profile` is conditionally imported and installed when a read key is configured. Its exact managed-runtime guard must remain explicit; do not infer that all lab-like modules are unreachable solely from their filenames.

### Evidence object transaction boundary

- `backend/app/evidence_objects_api.py` reads the upload into memory with a 10 MiB cap, checks lot scope, calls S3-compatible `put_object` before inserting `EvidenceObjectRecord`, then commits the database row. A database commit failure after successful object upload can orphan the object; retry can create duplicate objects because the object ID is newly random on each request. When storage credentials are absent, it writes a metadata row with `evidence://` URI and `RECEIVED` status, so the status must not be presented as durable object storage.
- Safe remediation requires an explicit state machine and idempotency key, staging/quarantine key, durable DB intent/outbox, object checksum verification, promotion/cleanup compensation, retry/reconciliation worker, and retention/authorization rules. Do not claim cross-system atomicity. No storage operation was performed in this review.

### Synthetic edge and transport boundary

- `edge_adapter.py`, `virtual_edge.py`, `edge_outbox.py`, and `mqtt_runtime.py` declare synthetic fixture/virtual transport boundaries in source. The local SQLite outbox persists staged payloads and delivery receipts; MQTT code performs network operations when its CLI actions are invoked. These are not evidence of physical device integration or production workers. Their entrypoints, credential custody, filesystem permissions, network egress and deployment reachability need separate classification.
- `forest_context.py` is a read-only context query scoped by organization/unit/user/role and current grants; this is an application query guard, not DB-enforced tenant isolation.
- `forest_rbac.py` explicitly makes role permission necessary but insufficient and denies statutory approval and physical activation by default. It does not itself establish statutory authority.

## Engineering decisions carried forward

1. Do not add RLS or integrity migrations until the full call-site inventory, historical compatibility, ORM/Alembic parity, and party/ownership semantics are reconciled.
2. Do not trust caller-writable GUCs as tenant identity. Tenant-bound connection broker vs database-verifiable signed context remains unresolved.
3. Treat every `*_probe`, `*_lab`, `*_native`, `*_browser`, and `*_acceptance` module as potentially executable until imports, entrypoints, route mounting and environment gates are traced.
4. Keep S3/object-store and MQTT side effects outside request transactions only with durable idempotent state and reconciliation; never report a successful DB transaction as proof of external object durability.
5. Separate synthetic/fixture evidence from live institutional, statutory, field and physical-device evidence.
6. Tests and consolidated validation remain deferred until engineering freeze. Production remains HOLD.

## Next source-review batch

- Trace all imports and references to the 201 modules from `main.py`, CLI entrypoints, workflow commands, tests, and package scripts; identify executable modules and hidden side effects.
- Read each remaining module and classify actual ORM mutations, raw SQL, subprocess/network/object-store calls, file writes, credential reads, and worker scheduling.
- Reconcile `db.py` ORM metadata against all 33 Alembic revisions and include functions, triggers, policies, grants, indexes, views, partitions, sequences and extensions in the object ledger.
- Design evidence-object idempotency/outbox/compensation without performing real storage actions.
- Refactor bootstrap only after import contracts and deployment entrypoints are mapped; do not change production configuration.
