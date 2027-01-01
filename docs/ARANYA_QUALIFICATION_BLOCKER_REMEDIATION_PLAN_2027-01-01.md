# ARANYA qualification blocker remediation plan — 1 January 2027

## Status and authority

- Repository: `vishaltradewinds/Aranya`
- PR: #3, branch `cto/spatial-postgis-qualification`, base `cto/forest-conservation-reconciliation`
- Reviewed PR head: `017bafb4929b523aa488f537639e8b5052e5abe5`
- PR remains open, draft, unmerged. Production and release remain HOLD / NO-GO.
- This document is a source-grounded engineering plan, not a claim that blockers are fixed.
- No application, Docker, dependency, workflow, lock, runtime or configuration source was changed in this pass. No test, build, scanner, container, migration, DB, API, browser, provider or CI operation was started.
- Merge, deployment, main-branch change, production/staging mutation, identity provisioning, field activation, statutory representation and release authorization remain outside scope.

## Executive assessment

The current evidence describes several independent qualification concerns, not one defect that can be fixed by changing a single image or rerunning CI:

1. **Selected Wolfi API package-inventory mismatch** — the exact installed package inventory did not match the committed lock in the reported failing qualification. The owning contracts are the immutable base selection and package lock in `Dockerfile`, `infra/qualification/Dockerfile.api-wolfi`, `infra/qualification/wolfi-api-os-packages.lock`, and the selected-runtime job in `.github/workflows/artifact-security.yml`.
2. **Wolfi frontend Node package availability drift** — the diagnostic matrix requested exact Node package versions that the current signed package index did not offer. The exact pin is in `frontend/Dockerfile.lab`; matrix values and resolution/build contract are in `.github/workflows/artifact-security.yml`. A different, signed official Node 22.23.5 build path already exists in `infra/qualification/build_wolfi_node22_candidate.sh` and `frontend/Dockerfile.wolfi-node22`. It must not be assumed interchangeable without checking the selected paired job.
3. **Frontend lock-resolution digest mismatch** — the artifact-security workflow computes a digest from the resolved lock and compares it with a literal expected digest. The committed `frontend/package-lock.json` is separately compared byte-for-byte with the lock copied into the built image. These are two different integrity checks and must be reconciled independently.
4. **API candidate startup/readiness failure** — the workflow retains container state and startup logs when readiness fails. The failure report does not, by itself, establish the underlying application exception. The retained diagnostics must be read and classified before proposing a code fix.
5. **Independent governance gate** — dual-control administrator readiness and durable revocation remain separate from container qualification. CI cannot create legitimate independent authority.

The earlier successful selected-runtime candidate qualification is evidence for the exact images and commit tested at that time. It is not a permanent guarantee that a later mutable package index, changed workflow, changed base digest or newer commit remains qualified. Conversely, a failed non-blocking Debian diagnostic is not proof that the currently selected Wolfi/Distroless candidate has the same vulnerabilities.

## Source ownership and remediation contracts

| Blocker | Source of truth / owning files | Required engineering response | Evidence required to close |
|---|---|---|---|
| Wolfi API OS inventory mismatch | `Dockerfile` (selected default API stage); `infra/qualification/Dockerfile.api-wolfi`; `infra/qualification/wolfi-api-os-packages.lock`; `.github/workflows/artifact-security.yml` selected job | Inspect the exact failed run's base digest, installed inventory, committed lock and build-context evidence. Determine whether the drift is caused by a changed base digest, package resolver behavior, lock ordering/format, or a mismatch between the two Dockerfile paths. Do not refresh the lock by copying an unreviewed current inventory. If a new immutable base is proposed, regenerate the complete inventory from that exact digest, review every package/version delta, and preserve the Python ABI, OpenSSL/TLS, SQLite and runtime contract. | Same immutable base digest recorded in provenance; exact complete installed inventory equals reviewed lock; exact built image has zero HIGH/CRITICAL findings; complete SBOM and archive receipt bind to that image; runtime and paired acceptance pass on that exact image. |
| Wolfi Node 22/24 package availability | `frontend/Dockerfile.lab` lines 19–27; `.github/workflows/artifact-security.yml` matrix around lines 536–627; `infra/qualification/build_wolfi_node22_candidate.sh`; `frontend/Dockerfile.wolfi-node22` | Keep the unavailable-package matrix diagnostic-only. Do not substitute the nearest package version or change the required Node version merely to make resolution green. The official Node 22.23.5 signed-binary route is a separate candidate with signature/provenance checks; confirm the mandatory selected pair uses that route and binds its exact runtime, lockfile and image digest. Treat Node 24 as a separate major-version candidate, not a required production runtime absent a product decision. | Signed official Node archive verification; exact Node/npm versions; exact committed lock and installed-module hash parity; non-root runtime; strict scan of the exact archived image; SBOM, provenance and paired browser/API acceptance. |
| Frontend lock-resolution digest | `.github/workflows/artifact-security.yml` lines 70–79 and 176–185; `frontend/package-lock.json`; `frontend/package.json` | Recompute the documented canonical rows from the actual committed lock and compare them with the workflow's canonicalization algorithm and expected digest. Identify whether the failure is actual dependency drift, lockfile metadata, serialization/order, or stale expected evidence. Do not change the expected digest until the committed lock has been reviewed as the intended dependency update; do not regenerate or replace the lock to satisfy a stale literal. Keep the independent in-image lock byte comparison and installed-module parity check. | Reviewed lock diff (or a documented no-diff explanation); reproducible canonical digest; exact in-image lock equality; npm audit evidence; installed-module parity; strict scan/SBOM of exact image. |
| API startup/readiness failure | `.github/workflows/artifact-security.yml` candidate readiness block around lines 232–282 and selected Wolfi readiness around lines 1119–1145; `backend/app/main.py`; `backend/app/runtime_config.py`; `backend/app/db.py`; `backend/app/schema_readiness.py` | Retrieve the failed job's retained `readiness-container-state.txt`, `readiness-container.log`, and bounded runtime diagnostics. Classify the first causal exception, not a later HTTP 503. Compare only the relevant runtime assumptions: environment, simulation mode, read-only filesystem/tmpfs, SQLite/PostgreSQL dialect, migration expectations, required release authority, UID/GID, interpreter/libc/OpenSSL. Do not add permissive fallback, weaken `require_release_authority`, skip DB checks, or make readiness return success on exception. | Root cause tied to a specific source contract; minimal reviewed fix if needed; readiness must fail closed on invalid configuration and pass only on the intended isolated candidate; exact-image scan/SBOM and all acceptance suites remain mandatory. |
| Debian legacy scan findings | Root `Dockerfile` legacy stage; `frontend/Dockerfile.lab` legacy stage; `.github/workflows/artifact-security.yml` non-blocking diagnostic jobs | Keep these findings visible as legacy/baseline diagnostic debt. Do not relabel them as fixed because the selected Wolfi/Distroless candidate passes. If legacy images remain supported or deployable, give them a separate retirement/remediation decision and owner. No vulnerability suppression, scanner-threshold reduction or fabricated scan artifact. | Explicit inventory of which deployment targets can still select legacy images; either verified retirement/non-selection or a separate exact-image remediation and strict scan. |
| Dual-control authority / revocation | `backend/app/commercial_identity_readiness.py`, related identity lifecycle and revocation source, governance release addendum, external authority evidence | Treat as a non-CI governance prerequisite. Obtain two genuinely eligible, distinct administrators with independently evidenced authority, canonical current authority records/epochs, and tested durable revocation through the approved governance process. Never synthesize or backfill authority to clear a readiness diagnostic. | Independent authority evidence and durable revocation evidence reviewed by the authorized governance owner. Synthetic fixture tests do not satisfy this gate. |

## Important source-level observations

- The root `Dockerfile` contains a Debian `legacy` stage and a selected Wolfi stage. The Wolfi stage checks its installed OS inventory against a committed lock before copying the application runtime.
- `infra/qualification/Dockerfile.api-wolfi` repeats the same general inventory-lock contract. The workflow's mandatory selected-runtime job reads the base digest from this file, builds the root Dockerfile with that base, and records the installed inventory. The two paths must be compared before editing either; avoid creating divergent canonical defaults.
- `frontend/Dockerfile.lab` has a Node 24 Wolfi package stage pinned to `nodejs-24=24.24.0-r0`, while the qualification matrix also tests Node 22 and Node 24 package availability. The report records the package index offering older exact versions, which is a resolver availability failure rather than evidence that changing the pin is safe.
- The official Node 22 candidate script verifies a signed Node release archive and then binds the runtime version, package lock, installed module hash, exact image scan, SBOM and scan receipt. This route should remain distinct from the package-managed Wolfi Node matrix.
- The artifact-security workflow has a Debian legacy diagnostic job marked `continue-on-error: true`; its failed scan must remain visible in evidence. The mandatory `wolfi-api-qualification` job is separately declared as blocking. A green overall workflow must be interpreted alongside the job-level results and exact candidate evidence, not as proof that every diagnostic job passed.
- The API's `/health/ready` path invokes release-authority and database checks and returns 503 when those checks raise. It is a useful fail-closed readiness signal, but a passing synthetic SQLite smoke is not a substitute for managed PostgreSQL role, migration-head, RLS and deployment-ingress qualification.
- The workflow's digest calculation for the npm resolution is based on sorted package rows containing package key, version, resolved URL and integrity. It is distinct from the byte-for-byte committed lock comparison and from installed `node_modules` hash parity.

## Ordered remediation sequence

### R1 — evidence custody and causal classification
1. Preserve the four workflow run IDs and the exact commit each run evaluated.
2. Fetch complete failed-job logs and retained artifacts for package inventory, Node resolution, npm digest and API startup.
3. Record each failure's first causal step, exit code, source commit, base digest, image ID, scanner digest and artifact checksum.
4. Explicitly mark any evidence unavailable or expired; do not infer a root cause from a summary line.

**Exit:** each failure has an exact source owner and a reproducible cause, or is explicitly marked unresolved.

### R2 — reconcile selected runtime contracts
1. Compare root `Dockerfile` and `infra/qualification/Dockerfile.api-wolfi` base and package-lock behavior.
2. Determine whether the API package mismatch is stale evidence, base drift, resolver drift or lock defect.
3. Compare the frontend lock digest algorithm with the committed lock; do not change the lock or expected digest without a reviewed dependency decision.
4. Confirm the mandatory paired frontend route is the signed official Node 22 candidate, not the failed package matrix.
5. Read retained API startup diagnostics before changing runtime or application code.

**Exit:** a minimal change proposal exists for each confirmed defect, with explicit non-changes for diagnostic-only failures.

### R3 — implement only reviewed source changes
- Change only the smallest set of source files that own a confirmed defect.
- Preserve immutable base selection, exact package inventory, signed provenance, Node/npm version, Python ABI, non-root identity, lockfile parity and exact-image evidence.
- Preserve strict HIGH/CRITICAL thresholds and fail-closed behavior.
- Do not promote a diagnostic image, update production routing, provision identities, or change service configuration.

**Exit:** source diff is reviewed against this plan and the mission/security acceptance contracts.

### R4 — validation, only after explicit authorization
No validation is authorized by this plan. After engineering freeze, request explicit approval for the validation batch. Then run the smallest staged sequence: source/unit checks; image build and inventory contract; exact-image scan and SBOM; synthetic runtime/readiness; native PostgreSQL/PostGIS and evidence acceptance; TLS/MQTT; paired browser/departmental journeys; provenance and evidence-manifest verification. Preserve failed jobs and diagnostic artifacts.

**Exit:** every mandatory selected-runtime job passes on the same source commit and exact image digests; no hidden failed gate; evidence manifest is complete. A successful CI run still does not grant institutional, field, statutory, production or release authority.

### R5 — independent governance and deployment decision
- Close dual-control authority and durable revocation through independently evidenced governance, not synthetic identities.
- Complete remaining DB authorization/RLS, ingress/authentication, secrets, backup/restore, observability, incident response, data protection, legal/statutory and field acceptance reviews.
- Only then present a separate release recommendation for the Founder/Chairman approval. PR #3 remains draft until separately authorized.

## Explicit non-goals and guardrails

- Do not change scanner thresholds, suppress findings, fabricate empty evidence, silently accept a downgraded Node version, or change a pinned dependency merely to make a job green.
- Do not conflate selected Wolfi/Distroless candidate evidence with Debian legacy diagnostic evidence.
- Do not equate successful CI, health endpoints, synthetic workflows, or the spatial PostGIS lab with departmental adoption, statutory authority, field operation, conservation outcomes or TRL 9.
- Do not treat the current documentation-only PR head as having been tested merely because an earlier source commit had successful jobs.

## Current decision

**Engineering status: remediation planning recorded; source fixes not yet applied.** The next authorized action is to inspect the retained failed-job evidence and produce a line-level minimal source patch proposal. Source edits and validation remain gated by explicit authorization. PR #3 stays open/draft/unmerged; production remains HOLD / NO-GO.
