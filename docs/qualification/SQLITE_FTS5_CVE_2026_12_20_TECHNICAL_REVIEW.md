# ARANYA SQLite FTS5 qualification — technical evidence review

**Review date:** 20 December 2026  
**Review scope:** Read-only review of the isolated SQLite/FTS5 qualification branch, GitHub Actions job records/logs, workflow definitions, package recipe, artifact metadata, and PR #3 metadata.  
**Disposition:** Candidate remediation evidence is internally consistent at the CI-log level. It is **not** a third-party attestation, binary-level artifact inspection, PR approval, or release authorization.

## Repository and change isolation

- Qualification branch: `qualification/sqlite-fts5-cve-2026-12-19`
- Branch head reviewed: `0906e556736298ca3c38c89564523804447c604b`
- PR #3 remains open, draft, unmerged, and mergeable.
- PR #3 head at review: `baa30c6941df1e8fc803b4e26bb48d1858b82370`
- PR #3 base at review: `11a3ec8f09105c16b26c27c34371f3e51bac0900`
- No changes were made to PR #3 or production resources during this review.

## Evidence rechecked

| Gate | GitHub run | Observed result |
|---|---:|---|
| Upstream FTS5 regression | [50484109729](https://github.com/vishaltradewinds/Aranya/actions/runs/50484109729) | 4/4 corrupt-index tests and 300/300 FTS5 misc tests passed |
| Patched shared-library/runtime build | [50600594099](https://github.com/vishaltradewinds/Aranya/actions/runs/50600594099) | Job succeeded; runtime evidence artifact retained |
| Signed Wolfi APK + API runtime | [50604463254](https://github.com/vishaltradewinds/Aranya/actions/runs/50604463254) | APK build, Python 3.11 linkage, API readiness, FTS5 smoke and migration to head succeeded |
| Full patched native lab | [50605229689](https://github.com/vishaltradewinds/Aranya/actions/runs/50605229689) | APK build and native-lab jobs succeeded; exact patched API image scan reported zero HIGH/CRITICAL findings |

### Source and patch consistency

- The qualification workflow pins SQLite 3.55.0 to source commit `65ceee7c97b1ec3db2c2e76a78f3c254abc1d473`.
- It records upstream fix commits `2f98790dd224128726c92a5771334d50fbab5f3a` and `2e21a28e8d6f579abceae3e995797a866e83356e`.
- The source regression log shows cherry-pick metadata conflicts for SQLite Fossil manifest files; the workflow retains the pinned base metadata and continues with the upstream source-code patch. The final patched tree is recorded as `ecc151d1e11e091567b6ac89a2b78b5facc143d3`.
- The Wolfi Melange recipe applies the two upstream commit diffs specifically to `ext/fts5` on the same pinned SQLite base. This is consistent with the source regression workflow's stated patch intent.
- The source log contains a non-fatal `testfixture -version` diagnostic (the command is guarded with `|| true`). The two actual regression commands then complete with zero errors. This diagnostic is not counted as a test failure.

### Runtime and package checks

- APK verification commands completed successfully for the generated package set; the logs show the package verification output as `0 - OK`.
- Package SHA-256 values were generated and uploaded with the APK artifact.
- Python 3.11's `_sqlite3` extension was checked with `readelf`/loader tracing and resolved `libsqlite3.so.0` to `/usr/lib/libsqlite3.so.0`.
- Python FTS5 create/insert/search smoke passed against SQLite 3.55.0.
- The API ran as UID/GID 10001, reported readiness, passed the FTS5 runtime smoke, and migrated the disposable PostgreSQL/PostGIS database through `0033_forest_identity_consent`.
- The full native-lab workflow's exact patched API image scan used the pinned Trivy 0.69.3 image and reported `PATCHED_API_HIGH_CRITICAL_FINDINGS 0`. This result is limited to HIGH/CRITICAL severities and that exact scanned image.

## Artifact custody and verification limits

GitHub's run metadata confirms these artifacts exist and were not expired at review time:

- Run 50604463254: APK artifact 17356593810; API runtime evidence 17357281968; SQLite regression evidence 17357451992.
- Run 50605229689: APK artifact 17357811228; scan evidence 17357547874.

The GitHub connector exposed artifact metadata and job logs, but did not provide artifact binary bytes for independent extraction and re-verification in this review. Therefore this review does **not** independently re-run APK signature verification, recompute the archived APK hashes, inspect the full SBOM/Trivy JSON, or establish durable external custody. Those checks remain reviewer follow-up items. The CI logs record successful in-workflow checks; that is not the same as independent binary custody verification.

## Outstanding gates — unchanged

1. The overall PR artifact-security workflow remains separately unresolved; this isolated patched-image scan does not override the historical failed default Debian/reduced-runtime/frontend security gates.
2. Dual-control administrator readiness remains `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`.
3. Synthetic identity, geometry, browser and native-lab checks are not Forest Department institutional, statutory, legal-boundary, surveyed-field or operational acceptance.
4. No merge, deployment, production database/service change, identity activation, field activation, procurement, expenditure or TRL advancement is authorized.

## Review recommendation

Accept the qualification as **successful isolated technical evidence for the SQLite 3.55.0 FTS5 patch candidate**, subject to a separate reviewer obtaining and inspecting the retained APK, signature/public-key material, SHA-256 manifest, scan JSON and SBOM. Do not treat this as clearance of the wider PR security gate. Keep PR #3 draft and production HOLD. Any incorporation into PR #3 requires explicit authorization and fresh PR-scoped CI.


## Supplemental artifact-level review (20 December 2026)

The two retained artifacts from run 50605229689 were subsequently downloaded and inspected locally in a read-only review:

- APK bundle: artifact 17357811228, 4,413,xxx bytes (ZIP; see exact GitHub artifact metadata for authoritative size).
- Scanner report bundle: artifact 17357547874, 23,xxx bytes (ZIP).

### Independently reproduced checks

- Recomputed SHA-256 for all four APK files and ran `sha256sum -c sqlite-apk-sha256.txt`: **all four matched** the archived manifest.
- APK archive structure contains a `.SIGN.RSA256.melange.rsa.pub` signature entry in each of the four packages. The corresponding 4096-bit RSA public key is present as `melange.rsa.pub`.
- The CI workflow log records `apk verify` success for each APK. This local review did not have the apk-tools verifier available, so it inspected signature-entry presence and key material but did **not** independently perform the cryptographic APK signature verification. Treat the CI verification as recorded evidence, not an independently reproduced signature check.
- Parsed the archived Trivy JSON (Trivy 0.69.3) for the exact image digest `sha256:eda3d4a2da6ab67e4d59c23d611fd9645214233c0b821fd87f5949b3137a9bf2`. Both OS-package and Python-package result sections contain zero vulnerability entries. Thus the downloaded JSON supports **zero reported findings across all severities in this scan**, a stronger and more precise statement than only zero HIGH/CRITICAL. It remains limited to this image, scanner version, database state, and scan configuration.
- The scanner bundle contains the Trivy JSON and scanner digest record; it does **not** contain an SBOM document. SBOM verification therefore remains outstanding.

### Updated custody conclusion

Binary artifact retrieval, archive extraction, APK hash-manifest reproduction, signed-entry/key presence inspection, and Trivy JSON parsing are now independently completed. Independent cryptographic signature verification, SBOM review, and durable external custody are still outstanding. This supplemental review does not alter PR #3 or release holds.
