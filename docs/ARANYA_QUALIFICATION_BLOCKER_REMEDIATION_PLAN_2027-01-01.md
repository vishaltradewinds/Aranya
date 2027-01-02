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
3. **Frontend lock-resolution digest integrity control** — the artifact-security workflow computes a digest from the resolved lock and compares it with a literal expected digest. In workflow run `53130620182`, both `Reject unqualified dependency drift` and `Verify committed dependency locks against built artifacts` passed. Therefore the npm resolution digest is **not a confirmed blocker in this run**. Keep the check as a guardrail; do not change the expected digest without evidence of a future intentional lock update.
4. **Reduced Debian API candidate strict-scan failure** — artifact inspection shows its non-root, read-only synthetic SQLite startup and API schema smoke passed. The candidate then remains blocked by 54 HIGH findings across 17 CVE IDs, with no reported fixed versions. This is a legacy Debian diagnostic image, not the selected Wolfi API candidate.
5. **Independent governance gate** — dual-control administrator readiness and durable revocation remain separate from container qualification. CI cannot create legitimate independent authority.

The earlier successful selected-runtime candidate qualification is evidence for the exact images and commit tested at that time. It is not a permanent guarantee that a later mutable package index, changed workflow, changed base digest or newer commit remains qualified. Conversely, a failed non-blocking Debian diagnostic is not proof that the currently selected Wolfi/Distroless candidate has the same vulnerabilities.

## Source ownership and remediation contracts

| Blocker | Source of truth / owning files | Required engineering response | Evidence required to close |
|---|---|---|---|
| Wolfi API OS inventory mismatch | `Dockerfile` (selected default API stage); `infra/qualification/Dockerfile.api-wolfi`; `infra/qualification/wolfi-api-os-packages.lock`; `.github/workflows/artifact-security.yml` selected job | Inspect the exact failed run's base digest, installed inventory, committed lock and build-context evidence. Determine whether the drift is caused by a changed base digest, package resolver behavior, lock ordering/format, or a mismatch between the two Dockerfile paths. Do not refresh the lock by copying an unreviewed current inventory. If a new immutable base is proposed, regenerate the complete inventory from that exact digest, review every package/version delta, and preserve the Python ABI, OpenSSL/TLS, SQLite and runtime contract. | Same immutable base digest recorded in provenance; exact complete installed inventory equals reviewed lock; exact built image has zero HIGH/CRITICAL findings; complete SBOM and archive receipt bind to that image; runtime and paired acceptance pass on that exact image. |
| Wolfi Node 22/24 package availability | `frontend/Dockerfile.lab` lines 19–27; `.github/workflows/artifact-security.yml` matrix around lines 536–627; `infra/qualification/build_wolfi_node22_candidate.sh`; `frontend/Dockerfile.wolfi-node22` | Keep the unavailable-package matrix diagnostic-only. Do not substitute the nearest package version or change the required Node version merely to make resolution green. The official Node 22.23.5 signed-binary route is a separate candidate with signature/provenance checks; confirm the mandatory selected pair uses that route and binds its exact runtime, lockfile and image digest. Treat Node 24 as a separate major-version candidate, not a required production runtime absent a product decision. | Signed official Node archive verification; exact Node/npm versions; exact committed lock and installed-module hash parity; non-root runtime; strict scan of the exact archived image; SBOM, provenance and paired browser/API acceptance. |
| Frontend lock-resolution digest | `.github/workflows/artifact-security.yml` lines 70–79 and 176–185; `frontend/package-lock.json`; `frontend/package.json` | Recompute the documented canonical rows from the actual committed lock and compare them with the workflow's canonicalization algorithm and expected digest. Identify whether the failure is actual dependency drift, lockfile metadata, serialization/order, or stale expected evidence. Do not change the expected digest until the committed lock has been reviewed as the intended dependency update; do not regenerate or replace the lock to satisfy a stale literal. Keep the independent in-image lock byte comparison and installed-module parity check. | Reviewed lock diff (or a documented no-diff explanation); reproducible canonical digest; exact in-image lock equality; npm audit evidence; installed-module parity; strict scan/SBOM of exact image. |
| Reduced Debian API candidate strict-scan failure | `.github/workflows/artifact-security.yml` reduced candidate block around lines 232–282; `infra/qualification/Dockerfile.api-reduced`; root `Dockerfile` legacy stage | The retained artifact confirms non-root, read-only synthetic SQLite startup and API schema smoke passed. The actual blocker is the strict HIGH/CRITICAL scan: 54 HIGH findings across 17 CVE IDs, all with no reported fixed version in the artifact summary. Do not alter application startup or weaken the scan. Decide whether this Debian diagnostic image is retained solely as non-deployable baseline debt or requires a separately designed maintained-base replacement. | Explicit evidence that this Debian diagnostic target cannot be selected for deployment, or a separate exact-image replacement with strict scan/SBOM and runtime acceptance. |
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


## Run-specific evidence review — 1 January 2027

The following observations come from read-only retrieval of GitHub job status and logs for runs `53130620188`, `53130620182`, `53130620282`, and `53130620228`. The runs are historical evidence tied to their recorded source commit; they are not checks of the later documentation-only head `0434207438e59c252ddf8a4b96ac75e633877026`.

### Confirmed outcomes

- **ARANYA CI `53130620188`: passed.** Frontend `npm ci`, build-profile tests, adversarial encrypted-draft contract, production build and backend `pytest -q) completed successfully. The OpenAPI builder contract, workflow YAML, runtime evidence, fixture, archive custody and staging release contracts also passed.
- **Wolfi frontend Node 22 matrix:** failed at exact package resolution. The signed Wolfi index offered `22.23.2-r1`; the workflow required `nodejs-22=22.23.5-r0`. The strict scan and all paired acceptance steps were skipped.
- **Wolfi frontend Node 24 matrix:** failed at exact package resolution. The signed index offered `24.22.3-r2`; the workflow required `nodejs-24=24.24.0-r0`. The strict scan and all paired acceptance steps were skipped. This confirms package-index drift; it does not justify downgrading the runtime.
- **Mandatory Wolfi API job:** failed in the build step at `diff -u /tmp/wolfi-api-os-packages.lock /tmp/wolfi-api-os-packages.actual`, after the pinned Python and CA packages were installed. The same exact inventory-lock comparison failed in the native-lab stack build. Downstream readiness, migration, spatial, TLS/MQTT, browser and other acceptance steps were skipped. The log establishes an inventory mismatch; it does not expose the differing package rows in the retained console output. Retrieve the uploaded `aranya-wolfi-runtime-diagnostic` artifact and inspect its recorded package inventory before changing the lock.
- **Native-lab run `53130620282`: failed at `Validate and build isolated stack`.** The log shows the same Wolfi package inventory comparison failure; dependent acceptance steps were skipped. Failure cleanup completed.
- **Debian legacy artifact-security scan:** failed at the strict HIGH/CRITICAL scan. The reduced Debian API derivative still showed 55 HIGH findings across 18 CVE IDs in the filesystem diagnostic, with 54 findings having no reported fixed version. The package-managed frontend diagnostic scan reported 56 HIGH findings across 19 CVE IDs. These are legacy diagnostic findings and must remain visible; they do not identify the selected Wolfi image's vulnerability status.
- **Reduced frontend diagnostic:** strict scan reported one HIGH finding, `CVE-2026-146838`, against `libc6 2.41-12+deb13u6`. The authenticated OpenSSL overlay diagnostic also retained that HIGH glibc finding and failed its strict scan. Updating OpenSSL alone does not close the base-image issue.
- **Reduced Debian API runtime candidate:** the retained `api-candidate-smoke.txt` explicitly records that non-root, read-only synthetic SQLite startup and API schema smoke passed. Its strict scan is the blocker: 54 HIGH findings across 17 distinct CVE IDs, all with no reported fixed version in the scan summary. The artifact's `api-scan-comparison.json` shows the full image and flattened filesystem both contain the same 55 findings, so removing image metadata alone does not reduce the vulnerability set.
- **Refreshed Distroless frontend workflow `53130620228`:** exact frontend build and lock comparison passed, but the refreshed upstream base-only strict scan failed on HIGH `CVE-2026-146838` in `libc6 2.41-12+deb13u6`. The exact frontend rebuild and candidate scan were skipped. This is a base-image scan failure, not an application build failure.
- **npm lock integrity:** both dependency drift and committed-lock verification steps passed in run `53130620182`. The run therefore supplies no evidence for changing `frontend/package-lock.json` or the expected canonical digest.

### Refined blocker priority

1. **P0 — selected Wolfi API package-lock drift.** The mandatory runtime and native-lab both stop before application qualification. Obtain the exact inventory artifact and produce a reviewed package-level diff against the lock. Do not replace the lock with a guessed or current unreviewed package list.
2. **P1 — selected frontend provenance/candidate path.** The Node 22/24 package matrix is a diagnostic path and fails because exact package versions are absent. Keep it diagnostic. Separately confirm the mandatory official Node 22.23.5 signed-binary candidate route remains intact and is what the selected pair job invokes. The refreshed Distroless base path currently fails its own strict base scan; do not treat it as a replacement candidate.
3. **P1 — reduced Debian candidate security debt.** Its synthetic SQLite startup passed, but its strict scan failed with 54 HIGH findings across 17 CVE IDs and no reported fixed versions. It is a diagnostic candidate, not the selected Wolfi runtime; do not spend application changes on a readiness defect that the evidence does not show.
4. **P2 — Debian legacy image debt.** Keep findings visible and non-blocking only while these images are demonstrably not selected for deployment. Record an explicit retirement or remediation decision.
5. **Not a current blocker — npm lock digest.** Keep its integrity checks unchanged; no lock update is indicated by the reviewed run.
6. **Independent governance blocker — dual-control readiness and durable revocation.** This remains outside CI and must be evidenced independently.



## Source remediation applied — exact Wolfi API inventory drift

The retained log for job `164526080550` (run `53130620182`, source commit `3f06ba968e4cfbb9f8c2796bedeef105ab3f472e`) exposes the exact three package differences. The base image digest was signature-verified and matched the committed immutable base. The build installed the pinned Python 3.11 and CA package versions successfully. The inventory diff was:

- `libstdc++`: expected `16.2.0-r5`, installed `16.2.0-r6`
- `ncurses`: expected `6.6.20261219-r0`, installed `6.6.20261226-r0`
- `ncurses-terminfo-base`: expected `6.6.20261219-r0`, installed `6.6.20261226-r0`

No other inventory differences appeared in the logged diff. The package index had moved those three transitive runtime packages while the Dockerfile only pinned Python and CA certificates.

### Minimal source patch committed

At PR head `f7bea3690303fc78ebc082a6085903ca2717bf91`, the following source changes are committed:

1. `infra/qualification/wolfi-api-os-packages.lock`: updated only the three package versions to the exact versions observed in the failed build.
2. Root `Dockerfile`: explicitly pins `libstdc++=16.2.0-r6`, `ncurses=6.6.20261226-r0`, and `ncurses-terminfo-base=6.6.20261226-r0` alongside the existing Python and CA pins.
3. `infra/qualification/Dockerfile.api-wolfi`: applies the identical explicit package pins so the standalone candidate and root selected-runtime build share the same OS package contract.

This preserves the immutable Wolfi base digest, exact package inventory comparison, Python 3.11 ABI assertion, OpenSSL/glibc runtime contract, non-root runtime and strict scan gates. It does not suppress or downgrade a vulnerability finding.

### Residual reproducibility limitation

The Wolfi APK repository is still a mutable external package index. Explicit direct package pins plus the complete inventory lock make the build fail closed if the selected versions disappear or any transitive package drifts, but they do not provide a fully immutable repository snapshot. Full reproducibility would require a trusted immutable package-repository snapshot or archived signed APK inputs with independently verified checksums/provenance. Do not claim reproducibility is solved until that is implemented and evidenced.

### Validation status

**Not validated.** No Docker build, package resolver, test, scanner, CI run or external provider operation was started after this patch. The exact package diff is source evidence from the previous failed run; it is not evidence that the updated build passes. The next step requires an explicitly authorized validation run on the current head. All downstream scan, SBOM, PostgreSQL/PostGIS, TLS/MQTT, browser and departmental acceptance gates remain mandatory.

## Current decision

**Engineering status: exact Wolfi API package drift diagnosed and minimal source patch committed; validation not yet authorized or performed.** Source edits and validation remain gated by explicit authorization. PR #3 stays open/draft/unmerged; production remains HOLD / NO-GO.


## Follow-up source wiring review — 2 January 2027

Reviewed the current PR source at `2c03925f0f4b673dd6eed6f64bad7ccbfca007b5` without executing a build, test, scanner, package resolver, CI run or external provider operation.

- **Mandatory frontend route confirmed:** the blocking `wolfi-api-qualification` job invokes `infra/qualification/build_wolfi_node22_candidate.sh`, then runs the exact scanned Wolfi API + official Node 22 frontend paired Chromium and departmental/dossier/gateway acceptance. The script verifies the pinned official Node release-keys commit, signed Node 22.23.5 archive and SHA-256, npm 10.9.9, exact lockfile, installed-module parity, non-root runtime, strict exact-image scan, CycloneDX SBOM and scan-archive receipt.
- **The failed package matrix is diagnostic-only:** `wolfi-web-qualification` has job-level `continue-on-error: true`; its Node 22/24 APK package resolution is not the mandatory selected frontend path. Do not change the Node 22.23.5 signed-binary candidate or accept the nearest APK package version to clear that diagnostic.
- **API pin alignment confirmed in source:** root `Dockerfile` and `infra/qualification/Dockerfile.api-wolfi` both pin the same Python, CA, libstdc++, ncurses and ncurses-terminfo-base versions and compare the complete installed inventory with `infra/qualification/wolfi-api-os-packages.lock`.
- **No additional source patch justified by this review.** The remaining API reproducibility limitation is the mutable APK repository/index; a fully immutable, provenance-verified repository snapshot or archived signed APK inputs are still required before claiming hermetic reproducibility. No guessed snapshot URL or package mirror was introduced.

### Current engineering boundary

The exact Wolfi API package drift has a source-level correction, and the selected official Node 22 frontend route is already wired into the mandatory qualification job. Neither fact proves that the current PR head builds or passes qualification. Validation remains unperformed and requires the separate explicit validation authorization after engineering freeze. PR #3 remains open/draft/unmerged; production and release remain HOLD / NO-GO.
