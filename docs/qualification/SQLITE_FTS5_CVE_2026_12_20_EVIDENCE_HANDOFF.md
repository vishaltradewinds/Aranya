# ARANYA SQLite FTS5 CVE remediation — qualification evidence handoff

**Record type:** isolated engineering qualification handoff  
**Recorded:** 20 December 2026  
**Repository:** `vishaltradewinds/Aranya`  
**Evidence branch:** `qualification/sqlite-fts5-cve-2026-12-19`  
**Evidence branch head at handoff:** `d6cd86c064a3da114bcec047c70cb681e85095b4`  
**Related review target:** PR [#3](https://github.com/vishaltradewinds/Aranya/pull/3), draft/open/unmerged  
**Release status:** NOT AUTHORIZED — production HOLD

## Executive result

The isolated patched-SQLite qualification completed successfully in the exact Wolfi-based ARANYA API runtime and the full disposable native lab. The patch rebuilds SQLite from upstream source with the two relevant FTS5 fixes, packages the resulting libraries as signed Wolfi APKs, installs the package into the API image, and verifies Python 3.11 linkage and FTS5 operation.

This is evidence for a bounded SQLite/FTS5 remediation candidate. It is **not** evidence that PR #3's overall security gate is green, that the default production runtime has been replaced, or that ARANYA is authorized for release.

## Evidence index

| Gate | Workflow run | Result | What was verified |
|---|---:|---|---|
| Upstream SQLite source regression | [50484109729](https://github.com/vishaltradewinds/Aranya/actions/runs/50484109729) | PASS | Patched source tree; `fts5corruptD.test` 4/4 and `fts5misc.test` 300/300; 304/304 total |
| Wolfi-equivalent shared-library build | [50600594099](https://github.com/vishaltradewinds/Aranya/actions/runs/50600594099) | PASS | Build, runtime smoke and dynamic linkage against freshly built SQLite library |
| Full patched API runtime | [50604463254](https://github.com/vishaltradewinds/Aranya/actions/runs/50604463254) | PASS | Signed APK package set, Python 3.11 linkage, FTS5 create/insert/search, PostgreSQL 16/PostGIS, migrations, non-root API startup and readiness |
| Full patched native lab + strict image scan | [50605229689](https://github.com/vishaltradewinds/Aranya/actions/runs/50605229689) | PASS | Complete isolated native-lab acceptance; signed package build; exact patched API image HIGH/CRITICAL scan |

### Exact package and runtime details

- SQLite package version: `3.55.0-r1`.
- Produced packages: `sqlite`, `sqlite-libs`, `sqlite-dev`, `sqlite-doc`, and `sqlite-source`.
- APK signatures were verified in the qualification workflow.
- The API runtime installed the patched `sqlite-libs` package from the generated package set.
- Python 3.11 loaded the patched SQLite shared library; FTS5 table creation, insertion and search passed.
- Disposable PostgreSQL 16/PostGIS health and Alembic migration replay through `0033_forest_identity_consent` passed.
- API process ran as non-root UID/GID `10001:10001`; readiness returned `{"status":"ready"}`.
- Runtime markers included `ARANYA_API_NONROOT_PATCHED_SQLITE_FTS5_RUNTIME_PASSED`, `ARANYA_PATCHED_WOLFI_API_HEALTH_AND_SQLITE_RUNTIME_PASSED`, and `ARANYA_PATCHED_WOLFI_API_MIGRATION_PASSED`.

### Security scan scope

The full native-lab workflow scanned the exact patched API image using pinned Trivy `0.69.3` (image digest `sha256:bcc376de8d77cfe086a917230e818dc9f8528e3c852f7b1aff648949b6258d1c`). The configured HIGH/CRITICAL scan reported **zero findings**.

This statement is deliberately limited to the exact scanned image and the configured HIGH/CRITICAL severity threshold. It does not mean that all severities, every dependency, every image in the repository, or the overall PR security workflow has zero vulnerabilities. Retain the scan artifact and SBOM with the run evidence.

## Artifacts

- Signed SQLite APKs from native-lab run: [artifact 17357811228](https://github.com/vishaltradewinds/Aranya/actions/runs/50605229689/artifacts/17357811228)
- Patched API image security scan evidence: [artifact 17357547874](https://github.com/vishaltradewinds/Aranya/actions/runs/50605229689/artifacts/17357547874)
- API runtime evidence: [artifact 17357281968](https://github.com/vishaltradewinds/Aranya/actions/runs/50604463254/artifacts/17357281968)
- SQLite regression evidence: [artifact 17357451992](https://github.com/vishaltradewinds/Aranya/actions/runs/50604463254/artifacts/17357451992)

Artifact links are GitHub Actions artifacts and may expire under the repository's retention policy. This handoff records their identifiers; it does not assert independent long-term custody.

## Review boundaries and unresolved gates

1. **No PR #3 modification is made by this handoff.** The evidence is committed only to the isolated qualification branch. It has not been cherry-picked, merged or copied into the PR branch.
2. **Overall artifact-security gate remains separately unresolved.** Historical PR evidence records failed default Debian image/reduced-runtime gates and failed package-managed frontend scans. This SQLite candidate pass does not override those failures.
3. **Dual-control readiness remains blocked:** `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`. A genuine second eligible administrator, independent authority evidence and durable revocation qualification are still required.
4. No real Forest Department identity, actual forest boundary, field survey, statutory authority, government approval or institutional acceptance was tested.
5. Native-lab and browser acceptance are synthetic, disposable qualification only; they do not establish field acceptance or operational readiness.
6. No production database/service mutation, deployment, merge, field activation, procurement, expenditure or TRL advancement is authorized by this record.

## Reviewer disposition requested

Review this isolated SQLite/FTS5 remediation evidence as a candidate technical remediation. Independently verify the run logs, artifact contents, signatures, SBOM and exact image digest before deciding whether and how to incorporate the change into PR #3. Keep the PR draft and production HOLD until all independent security, identity, statutory and operational gates are satisfied.

---

**Prepared from recorded GitHub Actions qualification runs.** This document is an evidence index and scope statement, not an approval, attestation of field conditions, or release authorization.

## Incremental requalification checkpoint — 20 December 2026

**Code/workflow head under requalification:** `d6cd86c064a3da114bcec047c70cb681e85095b4` (the documentation-only commit that adds this checkpoint does not change that tested code head).  
**PR #3:** still open, draft and unmerged; head `baa30c6941df1e8fc803b4e26bb48d1858b82370`.  
**Production:** HOLD; no production service, database, secrets, identity or deployment changes.

### Newly verified results

1. **Upstream FTS5 source regressions — job PASS.** In workflow run [50619655990](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655990), the dedicated regression job completed successfully. It pinned SQLite 3.55.0 source commit `65ceee7c97b1ec3db2c2e76a78f3c254abc1d473`, applied upstream fixes `2f98790dd224128726c92a5771334d50fbab5f3a` and `2e21a28e8d6f579abceae3e995797a866e83356e`, and produced patched source tree `9d5cf8d1fe039e9c4b00135da328d9f5b22bb9e1`. The CVE-2026-154739 test file passed 4/4; the CVE-2026-154740 FTS5 misc suite passed 300/300; the configured shared-library FTS5 runtime smoke passed. The job uploaded [runtime evidence artifact 17363945480](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655990/artifacts/17363945480). The overall workflow was not yet complete at this checkpoint because the APK signing/package job was still running.
2. **Retained APK package and API image scan — bounded prior-artifact PASS.** Workflow [50619655974](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655974) completed successfully. It downloaded the APK artifact from historical run `50605229689` (the standalone review workflow still had a hard-coded source run at that time), verified all four APK package signatures and SHA-256 hashes, rebuilt the patched API image, and reported zero vulnerability entries across the scanned OS/Python package results using Trivy 0.69.3. The resulting CycloneDX SBOM contained 81 components; evidence artifact [17363805843](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655974/artifacts/17363805843) was retained. **This is not same-run OIDC provenance verification** and must not be represented as such; it reviewed the explicitly older retained package set.
3. **Python/SQLite package linkage — PASS.** The native-lab APK builder on run [50619655988](https://github.com/vishaltradewinds/Aranya/actions/runs/50619655988) successfully built and verified the Wolfi APK set and reported `PYTHON_SQLITE3_PACKAGED_APK_FTS5_PASSED 3.55.0`, with Python 3.11 dynamically loading `libsqlite3.so.0`. Its full native-lab job remained in progress at this checkpoint.

### Workflow corrections committed

- Replaced the Cosign certificate regex with an exact `--certificate-identity` match for the expected GitHub Actions workflow path and qualification branch, plus the GitHub OIDC issuer check. This avoids regex escaping ambiguity.
- The standalone artifact-review workflow is now manual-only, requires an explicit `source_run_id`, and verifies the OIDC bundle identity before APK signature/hash and image/SBOM checks. It no longer silently downloads a hard-coded historical run on every push.
- Added `paths-ignore: docs/**` to the two expensive qualification workflows so documentation-only evidence updates do not trigger another full native lab.
- The corrected main workflow's current-run keyless verification and all-severity image requalification were pending a fresh run at this checkpoint. Latest workflow runs [50620166883](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166883) and [50620166888](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166888) were queued/in progress following the workflow corrections.

### Release interpretation

The 304 upstream regression tests and the bounded zero-finding scan are positive technical evidence. They do not clear the wider PR #3 security gate, the exact paired frontend/API gate, the administrator dual-control blocker, statutory/departmental acceptance, Render exposure/autodeploy governance, or production release authorization. Keep PR #3 draft and production HOLD. No merge, deployment, rollback, environment change, production data operation, field activation or TRL advancement is authorized by this checkpoint.


## Final fresh requalification outcome — 20 December 2026

**Tested code/workflow head:** `d6cd86c064a3da114bcec047c70cb681e85095b4`. This documentation-only update is not part of the tested runtime code.  
**CVE qualification:** [workflow 50620166883](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166883) — **PASS**.  
**Full paired native lab:** [workflow 50620166888](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166888) — **PASS**.

### Fresh current-run evidence

1. **Upstream regressions and patched shared-library runtime — PASS.** The fresh FTS5 job applied the pinned upstream fixes for CVE-2026-154739 and CVE-2026-154740 to the pinned SQLite 3.55.0 source. The `fts5misc.test` suite reported 0 errors out of 300 tests; the `fts5corruptD.test` cases completed successfully; the patched shared-library FTS5 runtime smoke passed. Runtime evidence: [artifact 17364075599](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166883/artifacts/17364075599).
2. **Current-run OIDC provenance and APK signatures — PASS.** Cosign independently verified the APK bundle using the exact GitHub Actions workflow certificate identity for this qualification branch and issuer `https://token.actions.githubusercontent.com`; log output: `Verified OK`. All four generated APK package signatures were verified. This closes the earlier historical-artifact provenance gap for this run.
3. **Fresh all-severity API image scan — PASS.** The exact API image rebuilt from this run's signed APKs was scanned with pinned Trivy 0.69.3. The log reports `CURRENT_RUN_API_ALL_SEVERITY_FINDINGS 0`. Its CycloneDX SBOM contains 81 components. Evidence: [artifact 17363238894](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166883/artifacts/17363238894).
4. **Patched API runtime — PASS.** The same workflow successfully verified the package artifact, built the API image, migrated a disposable PostgreSQL database and started/probed the non-root API runtime. Evidence: [artifact 17364345566](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166883/artifacts/17364345566).
5. **Paired API + Distroless frontend — PASS for the configured native-lab gates.** The native lab verified the signed immutable Distroless base, built the paired runtime, and emitted the marker `ARANYA_PAIRED_PATCHED_API_DISTROLESS_FRONTEND_STRICT_SCANS_PASSED`. The exact patched API image HIGH/CRITICAL scan reported `PATCHED_API_HIGH_CRITICAL_FINDINGS 0`. The workflow completed all native-lab jobs successfully and removed its disposable containers, network and database volume. Evidence: [artifact 17363907670](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166888/artifacts/17363907670) and [APK artifact 17363955478](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166888/artifacts/17363955478).

### Interpretation and remaining HOLDs

These results qualify the isolated patched SQLite/API candidate and the configured paired synthetic runtime tests. They do **not** establish production readiness or clear the broader PR #3 release gate. The native-lab logs explicitly retain unresolved governance/readiness evidence: `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`; no organization had a current eligible administrator authority pair; independent administration and production identity qualification were not established. Some commercial role/write, backup/restore, attestation custody, physical calibration/outcome and offline-login checks also remain unqualified or explicitly false in the synthetic evidence. Statutory authority and field outcomes were not verified.

The native-lab output consistently records `production_authorized: false`. Keep PR #3 draft/open/unmerged and production HOLD. The earlier PR #3 diagnostic failures for artifact-security, package-managed frontend and exact-version Wolfi frontend remain separate unresolved issues; this isolated candidate pass does not override them. Existing Render public access/autodeploy governance findings remain untouched.

No merge, deployment, production data or secret change, identity activation, field operation, procurement, statutory approval or TRL advancement is authorized by these qualification results.


## Candidate-pair reconciliation update — 20 December 2026

PR #3's older diagnostic run [50469228748](https://github.com/vishaltradewinds/Aranya/actions/runs/50469228748) has four distinct outcomes: Debian artifact-security diagnostic failed with HIGH findings including the SQLite CVEs; package-managed frontend failed with 53 findings across 17 CVE IDs; Wolfi Node 22 and Node 24 failed exact package-version resolution; the separate Wolfi API job passed. These diagnostic rows are not the same images as the successful patched SQLite API + Distroless frontend candidate.

The isolated native-lab workflow now adds a machine-readable paired candidate manifest that binds source commit, exact API/frontend image IDs, non-root users, Distroless base digest, scan archive receipts, scan-report hashes and SBOM hashes. It asserts empty HIGH/CRITICAL findings and explicitly records that production, release, deployment, field activation, statutory acceptance and dual-control authority are not granted. Manifest and supporting evidence are retained as `aranya-qualified-paired-candidate-manifest`.

Implementation commit: `249cef97dc68da9198660d5f3a186270e69fb7dd`. Fresh workflow run: [50622291753](https://github.com/vishaltradewinds/Aranya/actions/runs/50622291753). **Pending:** the new run must complete successfully before the manifest is accepted. Prior successful pair evidence remains run [50620166888](https://github.com/vishaltradewinds/Aranya/actions/runs/50620166888), but it predates the aggregate manifest.

This workflow remains isolated to the qualification branch and is not yet a required check in PR #3. No PR #3 changes, merge, deployment, production changes or field activation are authorized.


## Exact paired-candidate manifest — completed verification, 20 December 2026

**Workflow:** [50622291753](https://github.com/vishaltradewinds/Aranya/actions/runs/50622291753) — **PASS** (both jobs succeeded).  
**Tested source/workflow commit:** `249cef97dc68da9198660d5f3a186270e69fb7dd`.  
**Retained manifest artifact:** [aranya-qualified-paired-candidate-manifest, artifact 17365042239](https://github.com/vishaltradewinds/Aranya/actions/runs/50622291753/artifacts/17365042239).  
**Artifact SHA-256:** `f03950bbcd90e18ebd359ec7157c3ea9d1d801c71a6e00cc85aaaa63e13a1223`.

The artifact ZIP was downloaded and its contents inspected. The manifest schema is `ARANYA-QUALIFIED-PAIRED-CANDIDATE/1`, qualification value `PASS_CONFIGURED_SYNTHETIC_NATIVE_LAB_GATES`, run ID `50622291753`, attempt `1`. It binds the same source commit to these exact Linux/amd64 images:

- API: `sha256:1691cccea838615e4b318f92e4236059313204550c1cccf2519347db94d1e89b`, non-root user `10001:10001`, Dockerfile `infra/qualification/Dockerfile.api-wolfi-sqlite-patched`.
- Frontend: `sha256:3c8a6347e13f40d8276e3a91c00cb68f288d77640c5f00ccb893ae8f9c63aebf`, non-root user `65532:65532`, immutable base `gcr.io/distroless/nodejs22-debian13@sha256:985b7a195968208e02e7af9713e0941b395b71a0cc861f218991076a73a28533`.

Both scan reports were inspected from the retained ZIP: 2 scan result entries each and zero vulnerabilities at every severity in both reports. API CycloneDX SBOM: 81 components; frontend SBOM: 36 components. Manifest scan/SBOM hashes match the actual retained files, and both scan receipts bind the exact image IDs and source commit with archive verification true. The disposable native lab cleanup completed successfully. Companion API security scan artifact: [17365530046](https://github.com/vishaltradewinds/Aranya/actions/runs/50622291753/artifacts/17365530046).

**Strict scope:** this is a successful configured synthetic qualification of the isolated candidate, not production approval, a release decision, statutory acceptance, department acceptance, or evidence of field outcomes. The manifest explicitly keeps `production_authorized`, `release_authorized`, `deployment_authorized`, `field_activation_authorized`, `dual_control_pair_verified` and `statutory_acceptance_verified` false. PR #3 remains open/draft/unmerged and its head is unchanged; this workflow is still isolated on the qualification branch and is not a required PR #3 check. Production remains HOLD, including `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`. No merge, deployment, production mutation, identity activation or field operation is authorized.
