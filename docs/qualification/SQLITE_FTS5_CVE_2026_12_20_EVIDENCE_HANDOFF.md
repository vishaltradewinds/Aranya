# ARANYA SQLite FTS5 CVE remediation — qualification evidence handoff

**Record type:** isolated engineering qualification handoff  
**Recorded:** 20 December 2026  
**Repository:** `vishaltradewinds/Aranya`  
**Evidence branch:** `qualification/sqlite-fts5-cve-2026-12-19`  
**Evidence branch head at handoff:** `05762391c301941694b97c029ac6ddd38a4522b9`  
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
