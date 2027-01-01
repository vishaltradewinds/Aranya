# ARANYA Repository-Wide Qualification Evidence Reconciliation
Date: 2027-01-01
Repository: vishaltradewinds/Aranya
Branch: cto/spatial-postgis-qualification
PR: #3
Base: cto/forest-conservation-reconciliation
Evidence head: 3f06ba968e4cfbb9f8c2796bedeef105ab3f472e

## 1. Executive disposition

**Deployment: NO-GO. Production: HOLD. PR: keep open and draft.**

This report reconciles the GitHub Actions workflow results associated with the evidence head above. It does not rerun workflows, builds, tests, scanners, containers, migrations, database queries, or live service probes. Evidence was retrieved from the repository's recorded GitHub Actions run and job records/logs.

Four workflow runs were associated with the reviewed commit:
- ARANYA CI: completed successfully.
- ARANYA artifact dependency qualification: failed.
- ARANYA isolated runtime acceptance: failed.
- ARANYA refreshed Distroless frontend qualification: failed.

One CI workflow success must not be interpreted as deployment qualification. Three independent release/qualification gates failed.

## 2. Exact workflow and job disposition

| Workflow | Run ID | Result | Key job outcomes |
|---|---:|---|---|
| ARANYA CI | 53130620188 | SUCCESS | frontend and backend jobs succeeded |
| ARANYA artifact dependency qualification | 53130620182 | FAILURE | Wolfi web Node 22/24, artifact-security, package-managed web, Wolfi API jobs failed; cleanup/restoration jobs skipped |
| ARANYA isolated runtime acceptance | 53130620282 | FAILURE | native-lab failed |
| ARANYA refreshed Distroless frontend qualification | 53130620228 | FAILURE | qualify-refreshed-frontend failed |

Run records are tied to the reviewed commit SHA, not to an inferred current deployment.

## 3. Failure evidence

### 3.1 Pinned Wolfi Node package drift

The Node 22 job attempted to install an exact pinned package version that the configured package repository did not offer; the repository offered a different revision and the package solver rejected the pin.

The Node 24 job had the same class of failure: requested nodejs-24=24.24.0-r0, while the repository offered 24.22.3-r2.

**Classification:** reproducibility / upstream package-index drift. This is not evidence that the application itself failed at runtime. The pin and repository snapshot must be reconciled deterministically; do not silently relax exact pinning.

### 3.2 Wolfi API image package-lock mismatch

The API image build compared installed package inventory with a committed expected inventory. The exact package set differed, so the build stopped at the lock comparison.

**Classification:** immutable base/package snapshot drift. Update the lock only after a deliberate, reviewed requalification of the exact resulting image and its vulnerability posture.

### 3.3 Strict vulnerability gates

The package-managed web scan reported 56 findings and exited non-zero. The workflow log explicitly marks the candidate as not production-authorized.

The Wolfi API and upstream Distroless base scan steps also failed their strict no-HIGH/no-CRITICAL assertion. The available logs show that the strict gate rejected non-empty findings. These results are not an assertion that every finding is exploitable; they are a failed release policy gate requiring triage, provenance, fix/exception evidence and a fresh scan.

Trivy also emitted version-check guidance in the logs. That message alone is not proof that the scanner caused the failure; the logs separately show strict finding assertions and package/image gate failures.

**Classification:** unresolved dependency/base-image security findings and strict policy rejection. No exception or suppression should be introduced merely to obtain green CI.

### 3.4 Artifact-security qualification

The artifact-security job failed in several stages, including image scan gates and candidate qualification. One candidate step explicitly refused an unqualified npm lock candidate after comparing a calculated dependency digest to the expected value. Candidate API readiness also failed and the workflow retained startup diagnostics.

The job's cleanup/restoration jobs were skipped after failure. The logs include cleanup logic for runner-local candidate images; this is not evidence of a production image mutation.

**Classification:** multiple distinct blockers: dependency-lock qualification mismatch, strict vulnerability findings, and candidate startup/readiness failure. Treat them as separate defects, not a single generic scanner failure.

### 3.5 Isolated runtime acceptance

The native-lab job failed while building the API image at the same exact Wolfi package inventory comparison described above. The Compose lab then could not complete its intended service acceptance path.

**Classification:** lab runtime qualification blocked by immutable package snapshot drift. The failure does not prove a defect in live production services, but it means this lab acceptance did not pass.

### 3.6 Refreshed Distroless frontend qualification

The refreshed frontend qualification job failed. Its log shows a strict upstream Distroless base-image vulnerability assertion rejecting non-empty findings. The workflow is designed to refuse a base with HIGH/CRITICAL findings.

**Classification:** base-image security qualification failure. No replacement base or suppression is accepted without signature/provenance verification and a full scan of the exact candidate.

## 4. What passed and what did not

### Passed
- GitHub Actions ARANYA CI frontend job.
- GitHub Actions ARANYA CI backend job.

### Failed
- Artifact dependency qualification.
- Isolated runtime acceptance.
- Refreshed Distroless frontend qualification.
- Multiple child jobs for exact package inventory, dependency-lock qualification and strict vulnerability assertions.

### Not established
- Production runtime behavior or service health.
- Production image provenance, signing, promotion or rollback readiness.
- Live database role/RLS posture, migration head or restore capability.
- Actual deployment environment secrets, TLS, ingress, DNS, backups, observability or failover.
- Institutional Forest Department authorization, operational wildfire response or verified ecological outcomes.
- Live FSI/statutory integrations or hardware/device commissioning.

## 5. Required engineering remediation sequence

1. **Preserve strict security policy.** Retrieve full scanner reports and SBOMs from the run artifacts; classify each finding by package, version, severity, reachability, fix availability, image layer and provenance. No blind suppression.
2. **Reconcile immutable package snapshots.** Identify the authoritative Wolfi repository snapshot for the pinned Node and API package sets. Either restore the intended repository snapshot or deliberately update the pin/lock with a documented review and requalification. Do not use floating latest tags.
3. **Resolve npm lock candidate mismatch.** Identify the precise lockfile and dependency graph delta causing the candidate digest mismatch. Reconcile the committed lock and qualification expectation through reviewed changes, not by changing the expected hash to whatever the job produces.
4. **Diagnose API candidate startup.** Inspect retained startup logs and container state from the failed artifact qualification run; map each startup failure to configuration, migration, dependency or runtime cause. Do not infer from the readiness failure alone.
5. **Select a clean, verifiable Distroless base.** Confirm upstream signature/provenance and scan the exact digest. Preserve the strict HIGH/CRITICAL policy.
6. **Re-run controlled qualification only after remediation is complete and validation is explicitly authorized.** The user has not authorized a new CI/build/scan/runtime execution in this continuation.
7. **Keep production HOLD.** A green CI workflow is necessary but insufficient; all qualification gates and the independent institutional/data/security acceptance criteria must pass.

## 6. Governance and execution boundary

This is a read-only evidence reconciliation artifact. It does not change application code, dependency pins, lockfiles, workflow policy, image references, secrets, databases, runtime configuration, environments, or deployments.

No new tests, builds, typechecks, CI runs, scanners, image builds, containers, migrations, DB/catalog queries, API/browser probes, external integration calls, hardware activity or deployment actions were initiated by this report.

PR #3 must remain open, draft and unmerged. No main-branch changes, merges, deployments, production/staging changes, identity provisioning, integration activation, procurement or field activity is authorized.

## 7. CTO conclusion

ARANYA has a passing frontend/backend CI workflow, but the actual qualification evidence is red: artifact dependency qualification, isolated runtime acceptance and refreshed Distroless frontend qualification all failed. The dominant blockers are exact package snapshot drift, dependency-lock candidate mismatch, strict vulnerability findings and an API candidate readiness failure.

**The correct next step is remediation against the recorded evidence, not deployment.** Keep the project in engineering closure, retain intended-versus-verified distinctions, and request explicit authorization before launching another validation cycle.
