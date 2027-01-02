# ARANYA Resume Checkpoint — 2026-12-16

Checkpoint captured: 2026-12-16 16:44 UTC
Repository: vishaltradewinds/Aranya
Purpose: resume engineering without repeating completed qualification or accidentally promoting unapproved work.

## Governance / release state

- Production remains **HOLD**.
- No deployment, production database mutation, hardware activation, procurement, expenditure, merge, or TRL advancement is authorized by this checkpoint.
- PR #3 remains OPEN and DRAFT; it is not merged.
- PR #2 remains unmerged per the previously recorded project instruction.
- Continue in the existing workstream; do not create a parallel platform or duplicate workflow.

## Repository and ref evidence

- Default branch `main` observed at `ffaa547ec54afb3a4ded41e9d0afa68a0f5dd73e` (commit message: register manual lab qualification workflow without deployment; 2026-12-09).
- PR #3: `https://github.com/vishaltradewinds/Aranya/pull/3`
- PR #3 title/workstream: spatial PostGIS qualification; state open, draft true, merged false.
- PR #3 head branch: `cto/spatial-postgis-qualification`; PR API head SHA observed: `bd69df55389b10c8b675180a4076b8a87c1d1461`.
- PR #3 base branch: `cto/forest-conservation-reconciliation`; base SHA observed: `11a3ec8f09105c16b26c27c34371f3e51bac0900`.
- PR #3 contains 30 commits and 10 changed files at the observed snapshot.
- IMPORTANT: latest refreshed Distroless workflow run reports branch `cto/spatial-postgis-qualification` but head SHA `82ab0fc01aeee925a814297b00e68cd2c2eea430`, which differs from PR API head SHA above. Reconcile current branch tip, PR head, and run SHA before making any further changes or relying on PR checks.

## Latest CI evidence

### Integrated isolated runtime acceptance

- Run: `https://github.com/vishaltradewinds/Aranya/actions/runs/49838543258`
- Job ID: `153565513556`
- Workflow: ARANYA isolated runtime acceptance
- Branch: `cto/spatial-postgis-qualification`
- Run head SHA: `0c2781909fc1b71b8782aa7625bf786ff5c132e6`
- Conclusion: SUCCESS (2026-12-16 16:02 UTC).
- Logged successful steps include disposable lab setup, isolated stack validation, PostgreSQL/PostGIS migration replay, migration ownership/populated replay, forest identity schema and privilege acceptance, rollback-only identity lifecycle transitions, authenticated identity request/approval recording, API/frontend startup, non-root execution, spatial probe, frontend spatial validator tests, PostgreSQL TLS, MQTT device provisioning/telemetry/review, restricted database login/read-router checks, synthetic satellite evidence, advisory receipts and task lifecycle, and synthetic incident workflow.
- Treat this as isolated synthetic/lab acceptance only; it is not field or departmental validation.

### Refreshed Distroless frontend qualification

- Run: `https://github.com/vishaltradewinds/Aranya/actions/runs/49844270537`
- Job ID: `153585857312`
- Branch: `cto/spatial-postgis-qualification`
- Run head SHA: `82ab0fc01aeee925a814297b00e68cd2c2eea430`
- Conclusion: FAILURE (2026-12-16 16:19 UTC).
- Exact log diagnosis: the upstream Distroless base scan reported `findings: 0`, `production_authorized: false`, and `signature_verified: false`. The candidate image rebuilt, but runtime invocation failed with `exec: "node": executable file not found in $PATH` (exit 127).
- Do not describe this latest failure as a vulnerability finding. The observed failure is an entrypoint/runtime invocation issue. Do not relax scan thresholds or infer production eligibility from the zero-finding base scan.
- Artifact retained by the run: `aranya-refreshed-distroless-frontend`, artifact ID `17022730234`, SHA-256 `ab8c33e9a2849ca727b0a4d6c499d3d935716802f36503455e9beaadfe4da711`.

## PR #3 changed-file inventory

1. `.github/workflows/artifact-security.yml`
2. `.github/workflows/lab-runtime.yml`
3. `.github/workflows/refreshed-distroless-frontend.yml`
4. `backend/app/spatial_postgis_probe.py`
5. `frontend/app/forest/spatial-types.ts`
6. `frontend/app/forest/spatial-validation.ts`
7. `frontend/app/forest/spatial.tsx`
8. `frontend/package.json`
9. `frontend/tests/spatial-validation.test.mjs`
10. `infra/qualification/build_upstream_distroless_candidate.sh`

## Known governance blocker

- Previously recorded readiness diagnostic: `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`.
- The project record indicated zero eligible administrators and zero dual-control organisations at that diagnostic.
- Revalidate against current identity/governance evidence before changing this status. Do not manufacture test identities as real departmental administrators.

## Resume sequence

1. Reconcile the three relevant SHAs: PR #3 head, latest workflow run head, and current branch tip. Confirm exact ancestry and whether the run was for a newer commit not yet reflected in the PR snapshot.
2. Inspect the exact Dockerfile/Distroless entrypoint and the failing qualification command. Fix the invocation in the qualification harness without changing the locked Node version, suppressing security findings, or weakening policy.
3. Re-run the refreshed Distroless qualification; retain scan output, image digest, runtime evidence, and artifact checksum.
4. Preserve the successful isolated PostGIS/runtime acceptance; extend spatial tests only for identified gaps. Keep synthetic geography distinct from surveyed/authoritative forest boundaries.
5. Resolve dual-control identity readiness with independently authorized administrators and auditable approvals.
6. Continue statutory workflow reconciliation and wildfire incident lifecycle qualification, then seek independent institutional/field validation.
7. Update the authoritative project register with evidence links and status labels (verified / intended / blocked).

## Explicit non-claims

This checkpoint does not establish production readiness, deployment authorization, real forest-boundary accuracy, field operational readiness, statutory departmental acceptance, or a new Technology Readiness Level.
