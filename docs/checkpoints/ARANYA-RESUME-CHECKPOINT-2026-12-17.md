# ARANYA Resume Checkpoint — 2026-12-17

Captured: 2026-12-17 (GitHub Actions evidence through approximately 06:49 UTC)
Repository: `vishaltradewinds/Aranya`
Workstream: PR #3 — `cto/spatial-postgis-qualification`

## Authority and release guardrails

- Production remains **HOLD**.
- No merge, deployment, production database mutation, hardware activation, procurement, expenditure, or TRL advancement is authorized.
- PR #3 remains the existing workstream; keep it draft/open and unmerged.
- PR #2 remains unmerged.
- Continue using synthetic/disposable qualification only. Do not represent synthetic boundaries or fixtures as official/field-verified data.

## Ref reconciliation

- Default branch `main`: `ffaa547ec54afb3a4ded41e9d0afa68a0f5dd73e`.
- PR #3 base branch `cto/forest-conservation-reconciliation`: `11a3ec8f09105c16b26c27c34371f3e51bac0900`.
- Feature branch latest observed commit: `d6e3401566f7989cf59103c37aed049494abb645`.
- Compare result: feature branch is **33 commits ahead, 0 behind** its base; merge base equals base SHA.
- The latest PR workflow checked out synthetic merge commit `456b90227dea85234975d1f11f4c9aefdca86614`, explicitly “Merge d6e3401566f7989cf59103c37aed049494abb645 into 11a3ec8f09105c16b26c27c34371f3e51bac0900”. This reconciles the branch/head/run SHA distinction. The merge commit is a GitHub PR test ref, not a merge into the base branch.
- No PR reviews or review threads were returned in the latest review query.

## Distroless runtime qualification

- Prior failure `exec: "node": executable file not found in $PATH` was an executable-path defect.
- Commit `4d5e15ab0b3a0d49dc19b928e5208491e995a258` changed the candidate entrypoint and explicit invocations to `/nodejs/bin/node`.
- Commit `d6e3401566f7989cf59103c37aed049494abb645` changed the diagnostic to emit actual runtime identity/version before enforcing the lock.
- Latest Distroless run: `49994963089`, job `154107290775`, **FAILURE** at the exact runtime-version gate.
- Upstream base scan: **0 HIGH/CRITICAL findings**.
- Captured candidate runtime: Node `v22.24.0`, OpenSSL `3.5.10`, UID/GID `65532:65532`.
- Existing frontend build/runtime lock remains Node `v22.23.5` (pinned build image digest in `frontend/Dockerfile.lab`). Do not silently relax or update this lock. The candidate now launches; the remaining blocker is upstream Distroless Node patch-version drift. Find a verified immutable Distroless/runtime source that supplies the locked Node version, or document a separately reviewed compatibility design. Preserve non-root identity, exact package-lock parity, module-tree digest parity, networkless smoke test, SBOM and strict scan. Do not promote this candidate.

## Spatial and isolated-lab qualification

- Latest isolated runtime run: `49994962987`, job `154107288745`, still **in progress** at the last observation (36/89 successful steps).
- Native PostgreSQL/PostGIS spatial geometry/API boundary smoke: passed.
- Frontend synthetic spatial validator tests: passed.
- Earlier completed integrated lab run `49850353637` also passed the full recorded native-lab suite; this remains synthetic/disposable qualification, not field acceptance.
- The current run had also passed the synthetic incident opening, restricted wildfire read projection, networkless verifier, backup/restore and dossier review steps before its last observed in-progress step.
- Preserve the existing spatial tests; do not replace them with looser assertions or treat synthetic local-grid coordinates as authoritative geography.

## CI and parallel qualification

- Latest ARANYA CI run `49994962992`: backend **SUCCESS**, frontend **SUCCESS**.
- Latest artifact dependency qualification `49994962986` was still running at last observation. Its Node 22 and Node 24 Wolfi frontend candidate jobs failed at their build step; the package-managed frontend candidate failed its strict exact-artifact scan/SBOM step. Do not treat alternative runtime candidates as qualified.
- The separate artifact-security job reported a failure at container OS/application vulnerability scanning while other diagnostic steps continued. Inspect exact findings before any remediation; do not suppress or ignore findings.

## Governance readiness

- Last completed read-only administrator diagnostic available from run `49850353637` (2026-12-16): `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`.
- Diagnostic values: 1 eligible administrator candidate; 0 organizations with two administrator candidates; 0 organizations with a current authority pair; ACTIVATE/INVITE/REVOKE pair groups all 0; independent administrator authority and grant authority not verified; production authorization false.
- Six active commercial identities lacked epoch binding; 16 identity write dependencies and 7 canonical tables with direct write privilege were reported. Documentary receipt linkage was 0/8.
- The current run `49994962987` had not yet reached its read-only administrator readiness step at checkpoint capture. Re-read its output after completion; do not infer that governance readiness changed.
- No synthetic or test administrator may be promoted into a real institutional authority. Obtain independently authorized administrators and auditable identity/authority evidence through the approved institutional process before attempting dual-control readiness.

## Resume sequence

1. Recheck branch tip, PR head, base SHA and workflow merge SHA after any new commit.
2. Keep Node `v22.23.5` locked; resolve Distroless runtime version drift with a pinned, verified source rather than changing the lock.
3. Re-run the Distroless candidate and retain runtime JSON, base/candidate scan JSON, SBOM, image digest, archive digest and smoke evidence.
4. Let run `49994962987` finish; inspect the administrator readiness output and record all spatial and governance step results.
5. Resolve artifact-security and alternate-runtime qualification failures from their exact findings, without suppressions or release promotion.
6. Reconcile independent administrator authority, reviewer eligibility, documentary receipt linkage, direct-write dependencies and dual-control pairs.
7. Update the authoritative ARANYA register/checkpoint with verified, intended, blocked and synthetic-only distinctions.

## Explicit non-claims

No production readiness, deployment authorization, field validation, official boundary accuracy, departmental acceptance, hardware activation, statutory acceptance or TRL advancement is established by this checkpoint.
