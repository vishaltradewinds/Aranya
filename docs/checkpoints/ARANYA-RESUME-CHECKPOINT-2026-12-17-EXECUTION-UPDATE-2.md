# ARANYA Resume Checkpoint — 17 December 2026 (Execution Update 2)

Captured: 2026-12-17 07:10 UTC
Repository: `vishaltradewinds/Aranya`
Workstream: PR #3 — `cto/spatial-postgis-qualification`

## Release authority and controls

- Production remains **HOLD**.
- PR #3 remains **open, draft and unmerged**. PR #2 remains unmerged.
- No merge, deployment, production database mutation, hardware activation, procurement, expenditure, production identity changes or TRL advancement is authorized.
- Keep all current work in disposable/synthetic qualification. No synthetic boundary or administrator evidence may be described as official or field-verified.

## Branch reconciliation at checkpoint capture

- Feature branch observed head: `7f6acdb613e184f667f5a5e219a58dea4e9d361a`.
- PR #3 base: `11a3ec8f09105c16b26c27c34371f3e51bac0900`.
- Compare: 43 commits ahead, 0 behind.
- PR #3 latest observed metadata: open, draft=true, merged=false. No submitted PR reviews were returned.
- Workflow runs triggered for the observed head:
  - ARANYA isolated runtime acceptance: `49997646568` — running.
  - ARANYA CI: `49997647067` — frontend success; backend success (12/12).
  - Refreshed Distroless frontend qualification: `49997646704` — running.
  - Artifact dependency qualification: `49997646959` — running.

## Confirmed native-lab and spatial acceptance

- Completed run `49995849271`: native-lab job completed successfully, 89/89 steps; no failed steps.
- Native PostGIS geometry/workspace/assessment/invalid geometry/role-scope isolation/revocation probe: 26/26 passed.
- Frontend synthetic spatial validator tests passed.
- Browser-based synthetic dual-administrator enrollment, reviewer-grant administration and lifecycle workflows passed.
- Synthetic forest identity contention, populated recovery/immutability, authenticated provenance recovery, live identity administration and governed forest recording acceptance passed.
- The later rerun `49997646568` is in progress (28/89 at last observation), with no failures reported. Preserve the completed 89/89 run as the verified baseline; do not represent the rerun as complete until it finishes.

## Distroless frontend

- Completed run `49995851984`: refreshed Distroless candidate passed the exact Node `v22.23.5` lock, OpenSSL/TLS runtime check, UID/GID `65532:65532`, package-lock parity, node_modules digest parity, network-isolated smoke, strict HIGH/CRITICAL scan and SBOM/receipt checks.
- Latest rerun `49997646704` was in progress at the last observation (5/7 steps).
- This is diagnostic qualification only. Signature verification, institutional acceptance, promotion and release authorization remain false.

## API security candidate and remaining security work

- Run `49997425679`, job `154115313035`, Wolfi API alternative:
  - Exact existing Python wheel lock and Python 3.11 ABI verified.
  - Non-root UID/GID `10001:10001`, read-only/runtime import contract passed.
  - Network-isolated synthetic API readiness passed.
  - Exact candidate strict HIGH/CRITICAL scan and CycloneDX SBOM passed.
  - Native PostgreSQL/evidence acceptance and separate TLS/MQTT harness passed.
  - At checkpoint capture, the paired patched frontend build step was running; paired Chromium and departmental/dossier/gateway acceptance had not yet completed.
- Latest repeat `49997646959` was running; Wolfi API job was at 7/19 steps and had not yet completed strict scan/native acceptance.
- Wolfi frontend candidates still fail: exact pinned Node 22.23.5-r0 and Node 24.24.0-r0 packages are unavailable in the current Wolfi package index. Do not downgrade Node or change the application lock to force a pass.
- Package-managed Debian frontend candidate still fails its strict exact-artifact scan.
- Legacy artifact-security run `49997425679` completed **FAILURE**:
  - API image: 54 HIGH findings (16 distinct CVE IDs).
  - Legacy web image: 22 findings (1 CRITICAL, 21 HIGH; 10 findings without a reported fix).
  - Reduced API candidate: 53 HIGH findings (15 distinct IDs).
  - Reduced web candidate: 3 HIGH findings.
  - Authenticated OpenSSL overlay diagnostic did not pass the strict scan.
  - Do not suppress, ignore or downgrade findings.
- The new workflow resolves `python:3.11.18-slim-trixie` and records the exact RepoDigest. The observed resolved digest was `python@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34`, identical to the previously pinned base. Therefore this experiment did **not** refresh the Python base or remediate the 54 API findings. Do not claim otherwise.
- The default Python base remains immutable through the `PYTHON_BASE` ARG fallback. The workflow records the resolved base digest in its retained artifact. The fixture contract test now validates this contract; latest ARANYA CI passed.

## Governance readiness — still a real institutional blocker

Latest completed read-only readiness diagnostic from run `49995849271`:
- `readiness=HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`.
- 6 active commercial identities; all 6 missing epoch binding.
- 2 commercial organisations; 1 eligible administrator candidate.
- 0 organisations with two administrator candidates; 0 current authority-pair groups for ACTIVATE/INVITE/REVOKE.
- Independent administrator authority and grant authority not verified.
- 8 documentary receipts; 0 linked current grants.
- 16 identity write dependencies and 7 canonical tables with direct write privilege.
- Durable token revocation not qualified; production authorization false.
- The synthetic dual-administrator and reviewer-grant browser tests validate software workflow only. They do not create real institutional administrators or verify Forest Department authority.

## Changes made in this continuation

- Added a controlled `PYTHON_BASE` build argument while preserving the exact immutable fallback digest.
- Added workflow resolution and retention of the selected Python base RepoDigest for reproducible diagnostic builds.
- Updated `infra/qualification/test_fixture_contract.py` to assert the pinned fallback and explicit immutable digest-resolution workflow.
- Latest CI for commit `7f6acdb613e184f667f5a5e219a58dea4e9d361a` passed frontend and backend jobs.

## Resume sequence

1. Reconcile PR head/base and workflow run SHAs after this checkpoint commit.
2. Finish latest native-lab rerun and confirm all 89 steps; preserve prior successful 89/89 run.
3. Finish Distroless rerun and retain exact candidate scan/SBOM/archive receipt.
4. Finish Wolfi API + patched frontend paired Chromium and departmental/dossier/gateway qualification. Retain separate artifact identities and scan receipts; no promotion.
5. Inspect latest API Wolfi artifact for full SBOM, scan receipt, runtime lock and image digest. Do not conflate its successful API-only acceptance with a paired application pass.
6. Find a genuinely newer, immutable Python runtime base or another maintained runtime candidate; current resolved tag was the same old digest. Keep strict vulnerability thresholds unchanged.
7. Continue resolving the real dual-administrator, authority, epoch, grant, documentary receipt, direct-write and token-revocation gaps through the approved institutional process.
8. Update this checkpoint/register with evidence and verified/intended/blocked/synthetic-only labels.

## Explicit non-claims

No production readiness, deployment authorization, field validation, official forest boundary accuracy, departmental acceptance, statutory acceptance, real-world dual-control authority, hardware activation or TRL advancement is established by this checkpoint.

## Execution results after 07:10 UTC checkpoint (17 Dec 2026)

Captured after completion of the four active workflow runs. Branch at run start: `2c581f60eb039e9db54ccbb7b469ca6778c52989`; PR #3 remained open, draft and unmerged; base `11a3ec8f09105c16b26c27c34371f3e51bac0900`; 49 commits ahead, 0 behind.

### Latest workflow evidence

- Native isolated lab run `49999982779`, job `154123650586`: completed successfully. All executed steps passed, including PostgreSQL/PostGIS migrations, spatial probes, tenant/identity privilege controls, rollback/recovery, evidence and dossier workflows, TLS/MQTT, gateway, Chromium browser journeys, synthetic commercial and forest identity workflows, backup/restore and cleanup. Two diagnostic/cleanup-related steps were skipped by workflow conditions; no failed step. This remains disposable synthetic qualification only.
- ARANYA CI run `49999982777`: backend job `154123650360` passed all steps including pytest; frontend job `154123650753` passed npm ci, profile tests, adversarial encrypted-draft contract and production build.
- Refreshed Distroless frontend run `49999982688`, job `154123650267`: passed. Resolved immutable amd64 base `gcr.io/distroless/nodejs22-debian13@sha256:985b7a195968208e02e7af9713e0941b395b71a0cc861f218991076a73a28533`; base-only and rebuilt exact frontend candidate strict HIGH/CRITICAL scans passed. Candidate preserved exact Node `v22.23.5`, TLS smoke, UID/GID `65532:65532`, committed package-lock and installed node_modules parity, network-isolated HTTP smoke, SBOM and archive receipt. This is a diagnostic candidate, not a paired application release or signature/institutional authorization.
- Artifact dependency/security run `49999982660`, job `154123650228`: failed closed. Legacy web image reported 22 findings (1 CRITICAL, 21 HIGH; 10 without a reported fix). Reduced API candidate reported 53 HIGH findings across 15 distinct CVE IDs; filesystem-only diagnostic reported 54 HIGH across 16 IDs. The API image and reduced backend remain unqualified. The refreshed Distroless web candidate scan itself reported zero HIGH/CRITICAL findings, but the paired application gate did not pass.
- Package-managed Debian frontend job `154123650625`: candidate built, strict scan failed with 51 HIGH findings across 15 distinct IDs, including inherited util-linux, SQLite, systemd, ncurses, dpkg and Perl packages.
- Wolfi API job `154123650639`: API-only exact artifact strict scan reported zero HIGH/CRITICAL findings; interpreter ABI, exact existing Python wheel lock, non-root contract, isolated API readiness, native PostgreSQL/evidence checks and TLS/MQTT harness passed. Paired frontend step failed with `RuntimeError: Unexpected package identity`; paired Chromium and departmental/dossier/gateway acceptance were skipped. This is not a paired-runtime pass.
- Wolfi frontend Node 22 and Node 24 jobs `154123650578` and `154123650745`: failed to build exact pinned Node packages; do not change Node pins or relax dependency locks to force a pass.
- The artifact job's authenticated OpenSSL overlay diagnostic also failed. No finding was suppressed and no threshold was relaxed.

### Engineering interpretation / next gate

- The refreshed Distroless base remediation is now verified for the frontend candidate and should replace the previous stale base pin in the reduced frontend diagnostic path; exact immutable digest and candidate evidence are retained by run `49999982688`.
- The remaining critical release engineering blocker is the API runtime/base: the Python base still resolves to the old immutable digest `sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34`. Its Debian 13.8 package inventory carries multiple HIGH findings; the current reduced API candidate is not clean. Find a genuinely refreshed, supported immutable Python runtime or a minimal maintained runtime, preserve the exact Python wheel lock/ABI, and rerun strict scan + SBOM + native acceptance.
- Investigate the Wolfi paired frontend failure as a package-identity/Node-runtime compatibility defect without altering the application lock or Node pin. Wolfi API-only success must remain separately labelled.
- Once API and frontend candidates both independently pass exact-artifact strict scan, rerun paired Chromium, departmental/dossier/gateway and native acceptance against those exact image digests. Do not infer paired acceptance from component-only runs.

### Governance and release status

- Synthetic browser workflows demonstrate software lifecycle behavior only. They do not supply real Forest Department administrators, official authority pairs, legal forest boundaries, field observations, institutional acceptance or statutory approval.
- The last verified institutional readiness state remains `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`; independent authority, grant authority and durable token revocation remain unqualified. No new evidence in this run establishes real officials or authority.
- Production remains **HOLD**. PR #3 remains **open, draft and unmerged**. No production service/database/identity changes, merge, deployment, procurement, expenditure, hardware activation or TRL advancement is authorized.

### Resume sequence

1. Continue from PR #3 branch head `2c581f60eb039e9db54ccbb7b469ca6778c52989` (or newer head after this checkpoint commit); reconcile exact head/base and rerun statuses.
2. Keep the refreshed Distroless frontend candidate evidence and immutable digest; do not treat it as a production release.
3. Resolve the API base/runtime findings with a genuinely newer immutable maintained base and exact locked wheels; preserve strict HIGH/CRITICAL scan.
4. Diagnose Wolfi's `Unexpected package identity` paired frontend failure without relaxing Node or dependency pins.
5. Rerun paired image scans, SBOMs, browser and departmental workflows against the exact immutable API/frontend digests.
6. Maintain real institutional dual-control, authority, epoch, grant and revocation evidence as separate gates.

## Follow-up qualification cycle — checkpoint commit 9816ddd (17 Dec 2026)

- Source commit that triggered this cycle: `9816ddd97315e54ca75329817a33d0ee85e485a3`.
- ARANYA CI run `50001652733`: backend and frontend jobs passed. Backend pytest and workflow/fixture contract checks passed; frontend npm ci, profile tests, encrypted-draft adversarial contract and production build passed.
- Refreshed Distroless frontend run `50001652686`, job `154129158791`: passed again. Exact locked frontend candidate on immutable base `gcr.io/distroless/nodejs22-debian13@sha256:985b7a195968208e02e7af9713e0941b395b71a0cc861f218991076a73a28533` passed strict HIGH/CRITICAL scan and candidate runtime/lock/SBOM/receipt checks.
- Native isolated runtime run `50001652922`, job `154129159847`: completed successfully, 90/90 steps; 89 executed steps passed and one failure-only diagnostics step was skipped. Includes PostGIS, spatial boundaries, native migrations, tenant and identity privilege controls, TLS/MQTT, evidence, dossier, gateway, Chromium, commercial/forest identity lifecycle, authenticated provenance, recovery, and cleanup. All are disposable synthetic tests, not field or institutional acceptance.
- Artifact security run `50001652757`, job `154129159909`: failed closed. Exact default Debian API image scan: 54 HIGH findings across 16 distinct CVE IDs (49 findings had no reported fix; 5 had a reported fix). Main affected OS package families include util-linux/bsdutils, dpkg, ACL, ncurses, SQLite, systemd/libudev and related libraries; glibc CVE-2026-136270 is also reported at libc6/libc-bin 2.41-12+deb13u5 with fixed version 2.41-12+deb13u6. The base tag still resolves to the old immutable digest. The reduced API candidate failed its strict scan too. Do not represent Debian API as qualified.
- The package-managed Debian frontend diagnostic built but its strict exact-artifact scan failed with 51 HIGH findings across 15 distinct CVE IDs. It is not an alternative.
- Wolfi API candidate in this cycle independently passed exact-artifact strict HIGH/CRITICAL scan with zero findings, CycloneDX SBOM, Python 3.11 ABI and existing hash-locked wheel contract, non-root runtime, isolated synthetic readiness, native PostgreSQL/evidence acceptance, and separate TLS/MQTT harness. However the job failed at the separate patched-frontend pairing step; paired Chromium and departmental/dossier/gateway acceptance did not run. Keep this candidate API-only and diagnostic; no paired-runtime pass.
- Wolfi Node 22/24 frontend jobs still fail because the exact pinned Node package versions are unavailable in the current package index. No lock or pin relaxation.
- The OpenSSL overlay diagnostic failed its own package-contract assertion because the refreshed Distroless candidate already carries a newer `libssl3t64` inventory than the verifier's hard-coded prior-version precondition. This is a stale diagnostic assumption, not evidence that the refreshed Distroless candidate failed; its independent exact-candidate strict scan passed. Do not force an unnecessary overlay onto the refreshed base. Keep the strict scan mandatory.
- No production artifacts were promoted; no security threshold, Node pin, npm lock, or Python wheel lock was relaxed.

### Current engineering decision

The evidence supports retaining two separate diagnostic components: (1) the refreshed Distroless frontend candidate with zero HIGH/CRITICAL findings, and (2) the Wolfi API candidate with zero HIGH/CRITICAL findings and API-only native/TLS checks. The next bounded task is to qualify these exact components as a pair in one isolated workflow, binding both immutable image digests, preserving SBOMs and scan receipts, and running the paired HTTP/Chromium plus departmental/dossier/gateway acceptance. Do not infer pair success from component-only passes. Fix or bypass the stale OpenSSL overlay diagnostic only by recording that the refreshed Distroless base already satisfies the intended OpenSSL floor; never suppress scanner findings.

The institutional governance hold is unchanged: synthetic identity workflows do not establish real Forest Department authority, independent official administrators, statutory acceptance, or field validation. Production remains **HOLD**; PR #3 remains open/draft/unmerged. No merge, deployment, production mutation, procurement, expenditure, hardware activation, or TRL advancement.


## Resume checkpoint — 13:17 IST, 17 December 2026

### Current branch and PR
- Repository: `vishaltradewinds/Aranya`; workstream: PR #3, `cto/spatial-postgis-qualification`.
- Last confirmed branch head before this checkpoint write: `9e7944ab796668758067c872ec27432d46ec229a`; base: `11a3ec8f09105c16b26c27c34371f3e51bac0900`.
- PR #3 remains open, draft and unmerged. PR #2 remains unmerged.
- This checkpoint update is documentation only; it does not authorize merge, deployment, production changes or TRL advancement.

### Latest qualification cycle results
- ARANYA CI run `50003016250`: backend and frontend jobs both completed successfully. Backend pytest and workflow/fixture contracts passed; frontend npm ci, build-profile tests, adversarial encrypted-draft contract and production build passed.
- Refreshed Distroless frontend run `50003016235`, job `154133644122`: all qualification steps passed, including exact locked frontend source build, refreshed immutable upstream base strict scan, rebuilt exact frontend candidate and retained base/candidate evidence. This remains a candidate qualification, not release authorization.
- Artifact security run `50003016282`: failed closed. Default Debian API strict scan failed; reduced backend candidate failed strict qualification; package-managed Debian frontend strict scan failed. Wolfi API-only candidate steps passed exact artifact strict scan/SBOM, Python ABI and existing wheel-lock contract, non-root runtime, isolated readiness, native PostgreSQL/evidence and TLS/MQTT checks; its paired patched-frontend build failed, so paired Chromium and departmental/dossier/gateway checks were skipped. Wolfi Node 22 and Node 24 frontend builds failed before scan because exact pinned packages were unavailable. No component-only result establishes a paired application pass.
- In the same artifact run, authenticated OpenSSL frontend remediation diagnostic failed, and the refreshed Distroless frontend's separate qualification passed. Do not treat the diagnostic failure as invalidating the independent Distroless pass; retain exact strict scan as mandatory.
- Native isolated lab run `50003017149`, job `154133647751`: still **in progress** at capture. Steps through governed administrator import qualification passed; step 79, native Chromium real reviewer-grant administration read journey, was running. Subsequent reviewer-grant lifecycle, contention, recovery, live forest identity/recording and cleanup steps were pending. Do not mark this run complete or infer results for pending steps. Previous completed native run `50001652922` remains the verified 90/90-step baseline (89 executed passes; failure-only diagnostics step skipped).

### Engineering interpretation and next work
1. Preserve the refreshed Distroless frontend candidate and its immutable base/evidence as a frontend-only qualification.
2. Preserve the Wolfi API candidate as API-only diagnostic evidence. The paired frontend path is still blocked by package identity/runtime compatibility; exact Wolfi Node package pins remain unavailable.
3. Next engineering gate remains a single isolated workflow that builds/pulls exact immutable Wolfi API and Distroless frontend digests, binds both scan receipts and SBOMs to those digests and source commit, then runs paired HTTP, Chromium, departmental, dossier and gateway acceptance. Do not infer paired success from separate component passes.
4. Continue finding a genuinely refreshed, supported immutable Python API runtime base or compatible maintained runtime. Keep exact Python wheel lock/ABI, Node pin, npm lock, scanner thresholds and security findings unchanged. Do not suppress or downgrade findings.
5. Poll native run `50003017149` to completion and append its final conclusion/step counts to the next checkpoint.
6. Keep institutional dual-control, real administrator authority, epoch binding, grant linkage, documentary receipt, direct-write and durable token-revocation gaps separate from synthetic software tests.

### Status labels and controls
- **Verified:** CI pass; refreshed Distroless frontend candidate qualification pass; Wolfi API-only strict scan and API-only native/TLS checks pass; prior native isolated 90/90 baseline.
- **Blocked:** Debian API and package-managed Debian frontend strict scans; Wolfi API+frontend pairing; Wolfi Node 22/24 frontend builds; current native rerun still pending at capture.
- **Synthetic-only:** native lab, spatial, identity, browser, dossier, gateway, TLS/MQTT and lifecycle workflows.
- **Not established:** Forest Department institutional/field/statutory acceptance, official boundary accuracy, real dual-control authority, production readiness or TRL advancement.
- Production remains **HOLD**. PR #3 remains **open, draft and unmerged**. No merge, deployment, production database/service/identity mutation, procurement, expenditure, hardware activation or TRL advancement is authorized.


## Resume checkpoint — 17 December 2026, 17:xx IST (runtime vulnerability disposition)

### Exact source and PR state
- Repository: `vishaltradewinds/Aranya`; PR #3; branch `cto/spatial-postgis-qualification`.
- Source head inspected: `6b7d17d65c95a7fe279e83af04bb2bc260729438`; base `11a3ec8f09105c16b26c27c34371f3e51bac0900`.
- PR remains open, draft, and unmerged. No merge, deployment, production change, or release authorization.

### Debian frontend scan — exact finding
- Artifact `17111755067` (`aranya-package-managed-web-diagnostic`) was independently downloaded and parsed.
- Its strict Trivy 0.69.3 HIGH/CRITICAL scan reports 51 HIGH findings across 15 CVE IDs; no CRITICAL findings in this report.
- Affected package families include ncurses/tinfo, SQLite, util-linux/bsdutils and related libraries, dpkg, passwd/login, systemd/libudev, ACL, zstd, and perl-base. Several CVEs have no fixed version reported in the scan; only CVE-2026-124851 and CVE-2026-150246 in this report include explicit fixed versions. Do not infer that a blanket apt upgrade resolves the full set.
- The artifact runtime metadata records Node v22.23.5, OpenSSL 3.5.9, UID/GID 65532. This is a Debian package-managed diagnostic image, not the selected qualified frontend candidate.
- No scanner thresholds, dependency locks, or Node pins were changed.

### Qualified alternative — exact immutable Distroless candidate
- Refreshed Distroless run `50044562776`, artifact `17110434217` (`aranya-refreshed-distroless-frontend`), was downloaded and independently inspected.
- Base: `gcr.io/distroless/nodejs22-debian13@sha256:985b7a195968208e02e7af9713e0941b395b71a0cc861f218991076a73a28533`.
- Candidate image: `sha256:aeff50d1978d486ad92641885e86f94cb13fef92b3a8c66af31b9a5c566fcb94`; runtime Node v22.23.5, OpenSSL 3.5.9, UID/GID 65532.
- Both the exact upstream-base Trivy report and exact candidate Trivy report contain zero HIGH/CRITICAL vulnerability objects. The artifact also includes CycloneDX SBOM, exact scan receipt, source/runtime identity, and module-hash comparison. This is verified isolated synthetic qualification, not production approval.
- The separate parent qualification run `50044562749` completed success, including the selected Wolfi API + Distroless frontend paired acceptance; the Debian package-managed image remains a diagnostic baseline and is not that qualified pair.

### Engineering disposition
- Do not attempt an unbounded Debian package refresh or hard-code guessed package versions to clear a diagnostic-only image. The strict scanner remains fail-closed, and the Debian result remains explicitly failed/unqualified.
- Preserve the immutable, zero-HIGH/CRITICAL Distroless frontend candidate and the separately qualified Wolfi API + Distroless paired evidence as the only current synthetic qualification path.
- If Debian becomes a required runtime, it must receive a separate package-index/fixed-version investigation, full rebuild, exact archive scan, SBOM, and application acceptance. No Debian runtime adoption is inferred from the Distroless result.
- Old artifact `17110582658` from run `50042278445` remains a separate exposure: prior inspection found credential-like synthetic fixture values. It was not sanitized by the newer artifact redaction work and still requires manual deletion in the GitHub Actions run's Artifacts section. No connected GitHub artifact-delete action is available; do not claim deletion.

### Governance
- Synthetic qualification only; no Forest Department institutional, field, statutory, or real dual-control acceptance.
- Production remains HOLD. PR #3 remains open/draft/unmerged. No merge, deployment, production mutation, procurement, expenditure, hardware activation, or TRL advancement.
