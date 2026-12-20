# ARANYA SQLite FTS5 qualification — technical evidence review

**Review date:** 20 December 2026  
**Review scope:** Isolated SQLite/FTS5 qualification branch, CI logs, source/package recipes, retained artifacts, independent signature verification, all-severity scan, CycloneDX SBOM, and PR #3 isolation.  
**Disposition:** The SQLite patch candidate has strong isolated technical evidence. This is not a third-party attestation, production approval, Forest Department acceptance, or release authorization.

## Repository and change isolation

- Qualification branch: `qualification/sqlite-fts5-cve-2026-12-19`
- Latest qualification branch head at this review: `da3f0a5a18fc5ad08801cc65db30dc5e4a646e5f`
- PR #3 remains open, draft, and unmerged; its head remains `baa30c6941df1e8fc803b4e26bb48d1858b82370`.
- The requalification workflow and its outputs are confined to the isolated qualification branch.
- No PR #3 changes, production resource changes, deployment, or field activation were made.

## Source and runtime qualification

| Gate | Run | Result |
|---|---:|---|
| Upstream FTS5 regression | [50484109729](https://github.com/vishaltradewinds/Aranya/actions/runs/50484109729) | 4/4 corrupt-index tests and 300/300 FTS5 misc tests passed |
| Patched shared-library/runtime build | [50600594099](https://github.com/vishaltradewinds/Aranya/actions/runs/50600594099) | Passed |
| Signed Wolfi APK + API runtime | [50604463254](https://github.com/vishaltradewinds/Aranya/actions/runs/50604463254) | Package build, Python 3.11 linkage, API readiness, FTS5 smoke and disposable PostgreSQL/PostGIS migration passed |
| Full patched native lab | [50605229689](https://github.com/vishaltradewinds/Aranya/actions/runs/50605229689) | Native lab and package build passed |
| Independent artifact requalification | [50608957700](https://github.com/vishaltradewinds/Aranya/actions/runs/50608957700) | Signature verification, exact patched API image rebuild, all-severity Trivy scan, CycloneDX SBOM and evidence upload all passed |

The qualification workflow pins SQLite 3.55.0 source and applies the two upstream FTS5 fixes. Source regression reported zero errors across 304 tests. The patched API ran as UID/GID 10001, loaded patched SQLite through Python 3.11, passed FTS5 create/insert/search, and migrated the disposable PostgreSQL/PostGIS database through migration `0033_forest_identity_consent`.

## Independent artifact requalification — run 50608957700

Evidence artifact: [aranya-sqlite-independent-artifact-review](https://github.com/vishaltradewinds/Aranya/actions/runs/50608957700/artifacts/17359092102)  
Artifact SHA-256: `93f19998e267681a9b9354d0c4f4487aa95cbb7360948cfd8659983a6f66687a`  
Artifact size: 33,016 bytes; retained until 19 January 2027.

### APK integrity and cryptographic signatures

The workflow downloaded the four retained SQLite APKs and the Melange public key from run 50605229689. It rechecked the SHA-256 manifest and ran `apk verify` using apk-tools inside a pinned Wolfi base image. All four package verifications returned `0 - OK`:

- `sqlite-3.55.0-r1.apk`: `1040669cda0ebf963de05db3817e092cb7432f52d073010e8d4fec06c7214cbf`
- `sqlite-dev-3.55.0-r1.apk`: `5f891de063bcbb3e4d4e4443c492a3705174c205b1b5bb423fd4252430d18d1f`
- `sqlite-doc-3.55.0-r1.apk`: `b55087f9b710d0ee17238904dffc04e0b6e54fd0df0aab6794a1161f16928f94`
- `sqlite-libs-3.55.0-r1.apk`: `5811e428eb48f0b990dc0efaf1fe17a9f41304b40382a216383b55bde1bd57b5`

This closes the earlier independent cryptographic signature-verification gap for these exact retained APK bytes and key.

### Full-severity vulnerability scan

The requalification workflow rebuilt the patched API image from the retained signed `sqlite-libs-3.55.0-r1.apk` package and ran Trivy 0.69.3 with `--scanners vuln` and no severity filter.

- Image reference: `aranya-api-patched-sqlite:artifact-review`
- Image ID: `sha256:22b5e9f2b935f8f5344d8c2880b2e5baa40a7456b7272e18ed256311069574d1`
- Trivy report contains zero vulnerability entries in the Wolfi OS package result and zero in the Python package result: **0 reported findings across all severities in this exact scan**.
- The earlier 50605229689 scan was severity-filtered; its zero HIGH/CRITICAL result must not be represented as an all-severity scan. Run 50608957700 is the authoritative all-severity result for this qualification image.

This finding is bounded by the exact image, Trivy version/database, package recognition, and scan configuration. It is not a guarantee of absence of vulnerabilities or a substitute for runtime threat modelling and ongoing rescanning.

### CycloneDX SBOM

- CycloneDX format, specification version 1.6.
- 81 components enumerated for the exact rebuilt patched API image.
- SBOM JSON parsed in CI; workflow asserted CycloneDX format and a non-empty component list.
- The SBOM is included in the retained evidence artifact.

### Independent local artifact inspection

The evidence ZIP was downloaded and parsed independently after CI completion. The APK verification log confirms four `0 - OK` results; the Trivy JSON was parsed and both package result sections contained zero vulnerability entries; the CycloneDX JSON declared 81 components and spec version 1.6. The evidence artifact's SHA-256 is recorded above.

## Outstanding gates — unchanged

1. This isolated qualification does not clear the wider PR security gate or historical Debian/reduced-runtime/frontend findings.
2. Dual-control administrator readiness remains `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`.
3. Synthetic identity, geometry, browser and native-lab checks are not Forest Department institutional, statutory, legal-boundary, surveyed-field or operational acceptance.
4. No merge, deployment, production database/service change, identity activation, field activation, procurement, expenditure or TRL advancement is authorized.
5. Durable custody outside GitHub Actions artifact retention has not been established; the current artifact has a finite retention period.

## Review recommendation

Accept this as **successful isolated technical qualification evidence for the SQLite 3.55.0 FTS5 patch candidate**, including reproducible package hashes, cryptographic APK signature verification, a full-severity scan with zero reported findings for the exact rebuilt image, and a validated 81-component CycloneDX SBOM. Do not interpret it as clearance of the wider PR security gate or as release approval. Keep PR #3 draft and production HOLD. Incorporation into PR #3 requires explicit authorization and fresh PR-scoped CI.


## Wider security-gate workflow audit — 20 Dec 2026

The current PR #3 workflow source and the completed run on its exact head were re-inspected after the SQLite artifact qualification.

- PR #3 head inspected: `baa30c6941df1e8fc803b4e26bb48d1858b82370`.
- Artifact dependency workflow run: [50469228748](https://github.com/vishaltradewinds/Aranya/actions/runs/50469228748). Its workflow run reports success, but its job-level results show **artifact-security failed**, **package-managed-web-qualification failed**, and both exact-version Wolfi Node 22/24 matrix jobs failed. The Wolfi API qualification job passed. The native-lab workflow run [50469228714](https://github.com/vishaltradewinds/Aranya/actions/runs/50469228714) passed.
- Source inspection of `.github/workflows/artifact-security.yml` confirms `continue-on-error: true` on the `artifact-security`, `package-managed-web-qualification`, and `wolfi-web-qualification` jobs. Therefore, the workflow-level green conclusion is **not evidence that those diagnostic security jobs passed**. The failed job conclusions remain material and must be read individually.
- The artifact-security job's strict Debian API/web image scan is configured for HIGH/CRITICAL findings with exit code 1. Its reduced backend candidate is separately scanned with the same severity threshold. The job also retains exact Python/npm dependency inventory, OS package inventory, SBOM and reconciliation steps. This audit found no threshold relaxation in the inspected workflow.
- The package-managed frontend diagnostic requires exact Debian Trixie versions for `libc6`, `libc-bin` and `libssl3t64`, checks the npm lock and installed `node_modules` content parity, then runs a strict HIGH/CRITICAL scan. Its failed job must not be treated as a qualified runtime.
- The Wolfi frontend matrix requires exact signed package versions `nodejs-22=22.23.5-r0` and `nodejs-24=24.24.0-r0`; its failed build steps remain package-availability/build failures, not successful substitutes. Do not fall back to the previously rejected older Node 22 package or change Node pins.
- **Governance finding:** the present workflow is structured as a diagnostic matrix whose security jobs are non-blocking at the workflow status level. A green overall Actions run can coexist with failed security qualification jobs. Before any future release gate is relied upon, its required-check policy must explicitly distinguish diagnostic jobs from the selected release candidate and require the exact selected candidate's strict scan and paired runtime acceptance. This review records the gap; it does not change branch protection, workflow policy, or PR #3.

### Immediate next technical gate

1. Retrieve and inspect the retained failed scan artifacts for the exact PR #3 head; reconcile each finding to package name, installed version, fixed version, Debian/Wolfi package source, and whether the package is in the final runtime image.
2. Continue the minimal-image candidate work only on the isolated qualification branch, preserving exact Node 22.23.5 and npm lock parity for the frontend and the qualified Python 3.11 application dependency set for the API.
3. Require strict exact-image scans and exact-image API/frontend paired tests before recommending any candidate. Do not use a successful native lab or the isolated SQLite result as a substitute for the wider security gate.

No PR #3 files, workflow thresholds, required-check settings, production resources, or runtime pins were changed by this audit. PR #3 remains draft/open/unmerged and production remains HOLD.


## Complete paired runtime engineering — 20 Dec 2026

The isolated qualification branch now composes the two independently engineered runtime remediations into one exact paired lab candidate:

- API: Wolfi Python 3.11 runtime with the locally built and signature-verifiable SQLite 3.55.0-r1 library APK; the package lock remains exact and the API runs as UID/GID 10001.
- Frontend: new `distroless` target in `frontend/Dockerfile.lab`, built from the existing Node 22.23.5 locked build stage and an immutable Distroless Node 22 nonroot base. The base is resolved by digest, Cosign-verified, and strictly scanned before use. The runtime retains the exact frontend lockfile and node_modules copied from the existing build stage, and runs as UID/GID 65532 without npm/npx.
- Compose override now builds the patched API and Distroless frontend together; the frontend healthcheck calls the explicit Node executable path.
- The patched native-lab workflow now has a 60-minute budget, verifies the Distroless base signature and HIGH/CRITICAL scan, builds both exact images, verifies expected non-root identities, scans those exact image archives with the pinned Trivy 0.69.3 image, emits CycloneDX SBOMs and archive-bound scan receipts, and only then proceeds to the existing PostgreSQL/PostGIS, migration, API, frontend, browser and departmental workflow acceptance suite.
- The existing exact package and lockfile checks are preserved. No dependency pin, scanner threshold, CVE finding, branch protection rule, or release policy is weakened.

**Engineering status:** implementation committed to the isolated qualification branch. **Testing status at commit time:** pending the newly triggered complete paired runtime workflow. A successful result will qualify only this synthetic lab candidate; it does not authorize merge, deployment, institutional identity activation, field operations, or TRL advancement.


### Distroless runtime hardening before final paired acceptance

The initial paired-runtime implementation was tightened before treating the image as a candidate: it now uses the Node executable supplied by the signed immutable Distroless base rather than copying a separate Debian Node binary into that base. The final stage copies only Next.js standalone output, static assets and public assets; it excludes the build-stage toolchain and uses the standalone `server.js` entrypoint. The qualification workflow checks the runtime reports Node `v22.23.5`, verifies the standalone server and Next.js runtime are present, and checks that npm/npx are absent before scanning the exact image. This is an engineering refinement; the paired qualification remains pending until the complete workflow succeeds.

## Incremental evidence audit — 20 December 2026

The isolated qualification branch was advanced to code/workflow head `d6cd86c064a3da114bcec047c70cb681e85095b4`; this documentation update is evidence-only.

### New source-level result

Workflow [50619655990](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655990) completed its dedicated upstream SQLite regression job successfully:
- CVE-2026-154739: `fts5corruptD.test`, 4/4, zero errors.
- CVE-2026-154740: `fts5misc.test`, 300/300, zero errors.
- Patched shared-library FTS5 runtime smoke: passed.
- Pinned SQLite base: `65ceee7c97b1ec3db2c2e76a78f3c254abc1d473`.
- Applied upstream fix commits: `2f98790dd224128726c92a5771334d50fbab5f3a` and `2e21a28e8d6f579abceae3e995797a866e83356e`.
- Patched source tree: `9d5cf8d1fe039e9c4b00135da328d9f5b22bb9e1`.
- Retained test artifact: [17363945480](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655990/artifacts/17363945480).

### Requalification provenance correction

The successful standalone review run [50619655974](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655974) verified APK hashes and APK signatures, rebuilt the API image, found zero vulnerability entries across the scanned OS/Python results, and emitted an 81-component CycloneDX SBOM. However, inspection of its workflow source and logs established that it downloaded a hard-coded artifact from historical run `50605229689`. It therefore proves integrity and scan results for that older retained artifact, **not** current-run keyless OIDC provenance. The evidence artifact is [17363805843](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655974/artifacts/17363805843).

To close that distinction, the main FTS5 workflow now verifies the current run's signed APK bundle using Cosign with an exact GitHub workflow certificate identity and the GitHub Actions OIDC issuer. The separate review workflow is manual-only and requires a selected source run; it verifies the same exact OIDC identity before rebuilding/scanning. The earlier regex-based identity check was replaced with exact identity matching to avoid ambiguous backslash handling. These corrected workflows still require a successful fresh run before current-run keyless provenance can be marked PASS.

### Current paired native lab

The native-lab APK builder on [50619655988](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655988) passed package generation, APK signature verification and Python 3.11 linkage to patched SQLite 3.55.0. Its full native-lab job was still running at the checkpoint. The all-severity API image scan in run 50619655974 is a separate, older-artifact result and does not replace the native-lab workflow's configured HIGH/CRITICAL paired-image scan.

### CI hygiene

The stale push-triggered artifact-review workflow with a fixed historical run ID was converted to `workflow_dispatch` with required `source_run_id` input. The two expensive qualification workflows now ignore documentation-only changes. The documentation commit will therefore not itself start another qualification run.

### Unchanged blockers

PR #3 remains draft/open/unmerged at `baa30c6941df1e8fc803b4e26bb48d1858b82370`. The broader PR #3 artifact-security, package-managed frontend, and exact-version Wolfi frontend jobs remain failed in run [50469228748](https://github.com/vishaltradewinds/Aranya/actions/runs/50469228748), despite the overall workflow conclusion being success because these are diagnostic/non-blocking jobs. Dual-control remains `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`. Render's existing public access and auto-deploy settings remain unchanged and require governance approval. No merge, deployment, production change, field activation, statutory acceptance or TRL advancement is authorized.


## Final fresh requalification outcome — 20 December 2026

The two fresh workflows triggered from tested code/workflow head `d6cd86c064a3da114bcec047c70cb681e85095b4` completed successfully:

- [CVE/SQLite qualification run 50620166883](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166883): source regression job, patched shared-library runtime, current-run keyless artifact provenance, four APK package signature checks, all-severity API image scan, CycloneDX SBOM, and disposable PostgreSQL/API runtime acceptance all passed. Cosign logged `Verified OK` for the exact workflow identity and GitHub Actions OIDC issuer. The API scan reported zero findings across all severities and an 81-component SBOM. The API runtime evidence artifact is [17364345566](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166883/artifacts/17364345566); independent package/signature/scan evidence is [17363238894](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166883/artifacts/17363238894).
- [Paired native-lab run 50620166888](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166888): all jobs completed successfully. The immutable Distroless base signature and strict scan passed; paired patched API + Distroless frontend strict scans passed; PostgreSQL/PostGIS, migration, API, synthetic identity/authority, browser and departmental workflow acceptance steps completed; exact patched API HIGH/CRITICAL scan reported zero findings. The disposable lab was removed. Security scan artifact: [17363907670](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166888/artifacts/17363907670).

The FTS5 regression log reports 0 errors out of 300 `fts5misc.test` cases, successful `fts5corruptD.test` cases and a successful patched shared-library runtime smoke. The earlier 4/4 and 300/300 summary is consistent with the fresh test file output; do not interpret the successful test run as a proof beyond these upstream regression cases.

### What this closes

The earlier open qualification items for a fresh current-run OIDC identity check, all-severity API scan, patched API runtime and paired synthetic native-lab execution are now closed for this isolated candidate. The old historical-artifact provenance limitation is superseded by the current-run `Verified OK` result.

### What remains open

A successful Actions workflow is not equivalent to every business/security readiness predicate being true. Native-lab logs still report `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`, no current eligible organization authority pair, and production authorization false. Independent administration, production identity readiness, some commercial writer/role qualification, backup/restore, attestation custody and physical outcome/calibration remain unqualified or false. Statutory authority, department acceptance and field outcomes were not established. The earlier PR #3 diagnostic failures for artifact-security, package-managed frontend and exact-version Wolfi frontend also remain separate and unresolved; this isolated paired candidate does not replace those release gates.

PR #3 remains draft/open/unmerged. Production remains HOLD. Render governance findings remain unchanged. No production deployment, merge, identity activation, field use, procurement, statutory approval or TRL advancement is authorized.


## PR #3 diagnostic failure reconciliation — 20 December 2026

The older PR #3 diagnostic run [50469228748](https://github.com/vishaltradewinds/Aranya/actions/runs/50469228748) was inspected at job-log level after the isolated candidate passed. These failures are distinct from the successful isolated SQLite/paired-lab workflows and remain release blockers.

1. **Debian API artifact-security diagnostic — FAILED.** Its scan log includes HIGH findings against Debian 13.8 packages, including `libsqlite3-0` version `3.46.1-7+deb13u2` for CVE-2026-154739 and CVE-2026-154740, as well as other OS packages. The log also records affected `libncursesw6`, `libsmartcols1`, `libsystemd0`, `libtinfo6`, `libudev1`, `libuuid1`, `login`, `mount`, `ncurses-base`, `ncurses-bin` and `util-linux` packages. Some entries have no fixed version in the scanner output. This is the older Debian runtime candidate, not the newly built Wolfi SQLite API image that passed its current-run all-severity scan.
2. **Package-managed frontend diagnostic — FAILED.** The strict HIGH/CRITICAL scan reports 53 findings across 17 distinct CVE IDs in the scanned Debian 13.8/frontend package inventory. The log includes CVE-2026-154739 and CVE-2026-154740 among the IDs. This candidate is not the Distroless frontend image that passed the isolated paired-lab strict scan.
3. **Wolfi Node 22 frontend diagnostic — FAILED at package resolution.** The requested exact pin `nodejs-22=22.23.5-r0` could not be selected; the package repository output included `22.23.2-r1`, which conflicts with the exact pin. Do not silently substitute the older version.
4. **Wolfi Node 24 frontend diagnostic — FAILED at package resolution.** The requested exact pin `nodejs-24=24.24.0-r0` could not be selected; the repository output included `24.22.3-r2`, which conflicts with the exact pin. Do not silently substitute the older version.
5. **Wolfi API diagnostic — PASS** in the same run, but this does not clear the failed API and frontend diagnostics above.

### Engineering disposition

The successful isolated candidate now supplies a separately qualified technical path: patched Wolfi SQLite/API plus immutable Distroless Node 22 frontend, with current-run OIDC provenance, zero current-run all-severity API findings, and successful paired synthetic native-lab strict scans. Do not copy these results onto the older Debian or exact-pin Wolfi matrix rows; they are different image candidates and distinct workflow evidence.

The next safe engineering task is a controlled, evidence-linked reconciliation of the failed diagnostic candidate rows against the successful paired candidate: map exact image digests, package inventories, scanner findings and lockfile/runtime composition; then determine whether the existing release workflow can select the qualified paired candidate without weakening thresholds or silently changing pinned versions. Any workflow redesign remains on the isolated qualification branch and must preserve the separate PR #3 release review. No changes to PR #3, branch protection, production, Render, secrets, identity authority or field activation are authorized here.


## Candidate-pair integration reconciliation — 20 December 2026

### Workflow-level reconciliation

Inspection of PR #3's older artifact qualification run [50469228748](https://github.com/vishaltradewinds/Aranya/actions/runs/50469228748) confirms these are separate workflow jobs, not one combined release result:

- `artifact-security`: failed; it is a Debian baseline/diagnostic path and its filesystem diagnostic surfaced HIGH package findings including SQLite CVE-2026-154739 and CVE-2026-154740.
- `package-managed-web-qualification`: failed; 53 HIGH/CRITICAL findings across 17 CVE IDs.
- `wolfi-web-qualification` Node 22 and Node 24 matrix legs: failed because exact requested package versions were unavailable in the signed repository; no fallback is acceptable.
- `wolfi-api-qualification`: passed. This is a separate Wolfi API qualification and must not be conflated with the newer patched-SQLite/Distroless pair.

The successful patched pair is built by `.github/workflows/qualification-patched-native-lab.yml` from `infra/qualification/Dockerfile.api-wolfi-sqlite-patched`, `frontend/Dockerfile.lab#distroless`, and `infra/qualification/compose.patched-sqlite.override.yml`. Its own run [50620166888](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166888) passed all configured synthetic native-lab jobs. The PR #3 workflow at its older head does not automatically inherit this separately added workflow; no claim is made that PR #3's required checks now exercise this candidate.

### Implemented exact-pair binding

Commit `249cef97dc68da9198660d5f3a186270e69fb7dd` adds a final successful-path manifest step to the isolated native-lab workflow. It verifies the exact API and frontend image IDs remain the ones that were scanned, checks their non-root users, verifies both scan-archive receipts bind the same source commit and image IDs, rechecks that both HIGH/CRITICAL scan reports are empty and both CycloneDX SBOMs are nonempty, and records the immutable Distroless base digest. It explicitly marks release, production, deployment, field activation, statutory acceptance and dual-control approval as false. The workflow retains this manifest and supporting scan/SBOM/receipt evidence in a dedicated artifact.

Fresh run [50622291753](https://github.com/vishaltradewinds/Aranya/actions/runs/50622291753) is currently executing the new workflow revision. Its manifest has **not yet been produced or verified**; do not treat the code change itself as a passed qualification.

### Release disposition

This closes the design ambiguity by distinguishing diagnostic images from the exact patched pair and adding a machine-checkable pair identity record. It does not change PR #3 or make the new workflow a required PR #3 check. To bring this candidate into PR #3's actual merge gate later, its workflow definition and relevant candidate changes must be reviewed and integrated into that PR's head under separate authorization; do not merge, cherry-pick into PR #3, or change its branch automatically.

PR #3 remains draft/open/unmerged. Production remains HOLD. The missing dual-administrator authority pair and other governance/field/statutory evidence remain blockers.


## Exact paired-candidate manifest verification — 20 December 2026

The new isolated workflow [50622291753](https://github.com/vishaltradewinds/Aranya/actions/runs/50622291753) completed with **success**. Both jobs passed, including the final exact paired candidate manifest generation, artifact retention and disposable-lab cleanup. Tested workflow/source commit: `249cef97dc68da9198660d5f3a186270e69fb7dd`.

Artifact [17365042239](https://github.com/vishaltradewinds/Aranya/actions/runs/50622291753/artifacts/17365042239), SHA-256 `f03950bbcd90e18ebd359ec7157c3ea9d1d801c71a6e00cc85aaaa63e13a1223`, was downloaded and inspected. Its `ARANYA-QUALIFIED-PAIRED-CANDIDATE/1` manifest binds exact API image `sha256:1691cccea838615e4b318f92e4236059313204550c1cccf2519347db94d1e89b` and frontend image `sha256:3c8a6347e13f40d8276e3a91c00cb68f288d77640c5f00ccb893ae8f9c63aebf` to the same source commit and workflow run. The API and frontend scan JSONs each contain two scan result entries and zero reported vulnerabilities; the retained SBOMs contain 81 and 36 components respectively. Their actual file hashes match the manifest and archive receipts. The frontend base is pinned to immutable Distroless Node 22 digest; both runtime images are recorded as non-root.

This closes the aggregate pair-identity/evidence gap for the isolated synthetic candidate. It does **not** clear the older PR #3 Debian/package-managed/exact-version diagnostic failures, because those are different image candidates. The qualification workflow is not integrated as a required PR #3 check. PR #3 remains open/draft/unmerged at its unchanged head; production remains HOLD. The manifest explicitly leaves release, production, deployment, field activation, dual-control verification and statutory acceptance false. No merge, deployment, production change, field activation, or TRL advancement follows from this pass.
