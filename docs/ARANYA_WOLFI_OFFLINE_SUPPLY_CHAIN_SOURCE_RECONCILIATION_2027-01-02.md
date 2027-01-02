# ARANYA Wolfi offline supply-chain source reconciliation

**Review date:** 2027-01-02  
**Review scope:** source-only inspection of the capture, wheelhouse, snapshot verifier, consumer, publisher, Dockerfiles and selected qualification workflow.  
**Branch:** `cto/spatial-postgis-qualification`  
**Validation status:** not run — no tests, builds, workflow dispatches, package downloads, scans, registry operations or external configuration changes.

## Executive result

The offline supply-chain implementation is materially connected in source, but it is not yet an approved or qualified supply chain. The repository-state lock remains unapproved and unpopulated, no real snapshot exists, and no image build has demonstrated the package or wheel installation path. Source-level reconciliation found and corrected two documentation/source defects:

1. The consumer's Python receipt writer contained a literal line break inside a quoted Python string, making the embedded receipt-writing program syntactically invalid. It now serializes the terminating newline as an escaped newline.
2. The contract referenced a non-existent approval-packet filename and retained an outdated statement that the offline consumer had not yet been integrated. Both statements now match the current repository paths and source implementation.

The selected mandatory Wolfi Docker build now explicitly uses Docker's `--network=none` build option. This is a source-level control only; it has not been executed.

## Source path reconciliation

| Stage | Source path | Current source-level behavior | Status |
|---|---|---|---|
| Repository authority | `infra/qualification/wolfi-apk-repository.lock.json` | Requires explicit approval, exact architecture, base/tool digests, APK tool version, ordered repositories, index hashes and signing-key hashes | Deliberately blocked: unapproved/empty |
| APK capture | `infra/qualification/capture_wolfi_apk_snapshot.py` | Uses pinned Wolfi image for APK update/fetch/verify; compares repository observations and exact package closure | Not executed |
| Python wheel capture | `backend/requirements-qualified-linux-x86_64.txt`, `infra/qualification/python_wheelhouse.py` | Captures binary wheels with hashes, checks embedded METADATA, rejects extra/missing/duplicate distributions | Not executed |
| Snapshot manifest | `infra/qualification/wolfi_apk_snapshot.py` | Binds APKs, indexes, repository lock, keys and Python wheelhouse manifest; rejects unapproved repository lock | Not executed |
| Publication | `infra/qualification/publish_wolfi_apk_snapshot.sh` | Re-verifies bundle, archives complete payload, pushes digest-addressed GHCR artifact and signs it with workflow OIDC | Not executed |
| Consumption | `infra/qualification/consume_wolfi_apk_snapshot.sh` | Verifies digest and expected Cosign identity before ORAS pull; safely extracts; structurally verifies; writes receipt | Not executed |
| Image build | `Dockerfile`, `infra/qualification/Dockerfile.api-wolfi` | Installs local APKs with `apk verify` and `apk add --no-network`; installs locked wheels with pip `--no-index` and `--require-hashes` | Not built |
| Mandatory CI | `.github/workflows/artifact-security.yml` | Stages snapshot before selected image build; Docker build explicitly disables networking | Not run |

## Corrected defects

### Consumer receipt serialization

The embedded Python program in `consume_wolfi_apk_snapshot.sh` previously had a physical newline inside a quoted string literal. The source now writes `"\\n"` as the JSON file terminator. This correction was committed as `8d845b39fb39af6d4b80ac063f4e589dac5703f1`.

### Contract consistency

`WOLFI_APK_SNAPSHOT_CONTRACT.md` now references the actual review document `docs/ARANYA_WOLFI_REPOSITORY_LOCK_REVIEW_PACKAGE_2027-01-02.md` and describes the source-level consumer integration accurately while retaining the qualification blockers. Committed as `603efc6579db64e717e461279fedce1e482f2b6b`.

### Explicit offline build

The selected `wolfi-api-qualification` build command now includes `docker build --network=none`. This prevents build-stage RUN commands from silently relying on network package or wheel downloads. It does not replace the separate online capture stage. Committed as `af65b2bded83384353703e08f37e194a0b32d11a`.

## Remaining design and assurance gaps

1. **Repository lock approval is absent.** No repository URLs, APKINDEX hashes, key fingerprints, APK tool version or architecture were invented. Capture must continue to fail closed.
2. **No real input bundle exists.** All package/wheel manifests currently describe the intended structure, not captured evidence.
3. **APK behavior is unqualified.** Exact pinned apk-tools behavior for index authentication, recursive dependency closure, local `apk verify`, and `apk add --no-network` remains untested.
4. **Pip bootstrap is unqualified.** The use of the OS-locked `py3-pip-wheel` via Python's wheel/zip import path, pip's `--python` target-interpreter behavior, venv installation, and removal of pip/setuptools/wheel remain untested.
5. **No signed snapshot exists.** ORAS archive round-trip, digest extraction, Cosign workflow identity, and GHCR access/retention/immutability remain unverified.
6. **Consumer receipt is a workflow hand-off, not a standalone cryptographic proof.** Dockerfile text checks do not independently validate the receipt signature. The authoritative path must remain the workflow that runs Cosign verification and structural verification before building. Any alternate/direct build must not be represented as qualified unless it repeats that authenticated consumer step.
7. **Workflow source-run provenance needs independent qualification.** The publisher currently checks the source run's workflow display name, dispatch event, completion/success, branch and commit presence, plus the run-ID-derived artifact name. This source-level check has not been exercised against GitHub's actual API payloads and artifact custody semantics.
8. **No variables or retention controls are established.** The mandatory consumer needs approved `ARANYA_WOLFI_APK_SNAPSHOT_REF` and `ARANYA_WOLFI_APK_SNAPSHOT_WORKFLOW_REF` values. GHCR package retention and immutable-tag policy remain administrative prerequisites.
9. **No provenance/SBOM digest binding has been demonstrated.** The selected image qualification must bind source commit, snapshot digest, final image digest, scan result, SBOM and provenance in one reviewable evidence chain.

## Required next gates

1. Obtain an independently observed repository-state evidence bundle through a separately approved capture/observation process.
2. Have an accountable human authority review and approve the exact repository lock. Do not self-approve or infer approval from a successful workflow.
3. Only after approval, authorize one manual capture; inspect raw logs, APKINDEX/key/package evidence and wheelhouse evidence independently.
4. Separately authorize GHCR publication and Cosign signing; verify digest and certificate identity.
5. Configure the two consuming repository variables through the authorized administrative process.
6. After engineering freeze, obtain explicit validation authorization; run exact offline build and qualification, record all failures without relaxing locks or gates.
7. Reconcile provenance/SBOM/scan/image digest evidence and all remaining platform mission requirements before any release decision.

## Governance status

- PR #3 remains open, draft and unmerged.
- Production, staging and release remain HOLD / NO-GO.
- No tests, builds, typechecks, CI, capture, package/wheel downloads, scans, migrations, database queries, registry publication, signing, secret/variable changes, deployment or field activity were performed as part of this review.
- No merge, base-branch change, production configuration change or release approval is authorized by this document.
