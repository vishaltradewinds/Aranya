# Wolfi repository-state lock review package

**Status:** preparation only — NOT APPROVED FOR CAPTURE  
**Date:** 2027-01-02  
**Target:** `wolfi-api-runtime`, x86_64, immutable Wolfi base/tool image  
**Related PR:** #3 — native spatial qualification  
**Authority boundary:** this document does not authorize workflow dispatch, package/index downloads, registry publication, signing, credential creation, build, deployment or release.

## 1. Decision required

The repository-state lock at `infra/qualification/wolfi-apk-repository.lock.json` is deliberately unapproved. Its current values include `approved=false`, null architecture and APK tool version, empty repository list, empty index digest map and empty repository-key digest map. The capture producer correctly refuses to run in this state.

Do not change these fields to guessed values. A reviewer must approve a specific observed repository state, not approve a generic intention to use Wolfi.

## 2. Exact lock contract

The candidate lock schema is `aranya.wolfi-apk-repository-lock.v1`. The populated lock must bind all of the following:

| Field | Required evidence | Acceptance rule |
|---|---|---|
| `approved` | Explicit approval record | Must be boolean true only after independent review |
| `repository_id` | Named workload/repository purpose | Exactly `wolfi-api-runtime` |
| `architecture` | APK tool/index target | Exactly `x86_64` for the current Python wheel lock |
| `base_image_digest` | Existing selected base digest | Exact immutable digest already committed in Dockerfiles |
| `tool_image_digest` | Image executing APK operations | Exact immutable digest; currently required to equal base digest |
| `apk_version` | Output of `apk --version` inside the pinned tool image | Exact observed string; no range or floating selector |
| `repositories` | Ordered lines copied from `/etc/apk/repositories` | Exact order and byte content; no unreviewed mirror |
| `repository_config_sha256` | SHA-256 of the captured repository config bytes | Independently recomputed |
| `index_files_sha256` | Filename-to-SHA-256 map for every cached APKINDEX archive | Complete set, independently recomputed |
| `repository_keys_sha256` | Filename-to-SHA-256 map for every trusted repository public key | Complete set, independently recomputed |
| `approval.authority` | Named accountable approver/authority | Non-empty and independently attributable |
| `approval.reference` | Review/decision record identifier | Stable reference to the evidence and approval |
| `approval.approved_at` | UTC timestamp | Recorded only after the review decision |

The package closure must separately match every identity in `infra/qualification/wolfi-api-os-packages.lock`. The Python wheel closure must match `backend/requirements-qualified-linux-x86_64.txt` and each wheel's SHA-256.

## 3. Evidence bundle required before approval

The capture process, when separately authorized, must produce a review bundle containing:

1. Immutable base/tool image reference and independently observed image RepoDigest.
2. Exact APK tool version and architecture.
3. Exact repository configuration bytes and their SHA-256.
4. Every cached APKINDEX archive, original filename, byte SHA-256 and complete archive-member inventory.
5. Every repository public key, original filename and byte SHA-256.
6. Evidence that APK index update and APK signature verification were performed by the pinned image's APK tool and trust store. Process receipts are supporting evidence, not independent attestations.
7. Exact 40-package OS closure, each APK archive, package identity, architecture, byte SHA-256 and verification result.
8. Recursive dependency closure reconciliation against the committed package lock; any extra or missing package blocks approval.
9. Python wheelhouse: exact wheel filenames, embedded distribution name/version, byte SHA-256, and comparison against the requirements lock.
10. Capture workflow run ID, source commit, workflow identity, artifact ID, artifact digest and retained raw logs/receipts.

No such capture artifact is currently asserted to exist. The seven-day Actions artifact is only temporary review staging and must not be treated as canonical custody.

## 4. Independent review procedure

The reviewer should independently recompute, not merely trust the producer's JSON:

- Repository configuration SHA-256.
- Each APKINDEX archive and each index member SHA-256.
- Complete trusted-key filename/hash map.
- APK package identity, architecture and SHA-256 inventory.
- Python wheel filename, METADATA name/version and SHA-256 inventory.
- Exact equality with the two committed package locks.
- Base/tool image digest and APK tool version.
- Capture run source branch/commit and the workflow definition used.

Review must also determine whether the captured APKINDEX files are cryptographically authenticated by the exact pinned APK tooling/trust-store behavior, whether `apk fetch --recursive` really produces the full closure, and whether the package install path works with networking disabled. A self-generated success receipt alone does not prove these properties.

Any index, key, repository URL/order, APK tool version, base digest, package inventory or wheel lock change requires a new review. No nearest-version substitution, mutable mirror fallback, disabled signature check, unsigned package, hash bypass, scanner waiver or relaxed severity threshold is acceptable.

## 5. Current source-level blockers and observations

- The repository lock is unapproved and unpopulated; therefore capture is blocked by design.
- The capture workflow is manual and dormant by default. It has not been dispatched in this work.
- No APK or Python wheel bytes have been captured by this work; no snapshot manifest has been produced from real inputs.
- No GHCR artifact or digest exists; no Cosign signing or verification round-trip has occurred.
- The selected mandatory CI workflow requires the repository variables `ARANYA_WOLFI_APK_SNAPSHOT_REF` and `ARANYA_WOLFI_APK_SNAPSHOT_WORKFLOW_REF`. Their existence/value has not been established or changed here.
- The wheelhouse source path uses the existing `py3-pip-wheel` package as a pip bootstrap and a hash-locked requirements file. The exact installed wheel path and zip-import bootstrap are still unqualified.
- The Dockerfiles require a verified snapshot input and install local APKs/wheels with network fallback disabled. This is intentionally fail-closed and means the selected image build is not currently ready to run.
- The snapshot verifier checks structural hashes and lock bindings. It is not a substitute for Cosign identity verification, APK signature verification, exact-image scanning, SBOM/provenance binding or runtime acceptance.
- GHCR retention and immutable-tag policy are administrative controls not configured by the source workflow.

## 6. Approval record — intentionally blank

The following fields must remain blank until a human authority has reviewed the actual evidence bundle:

- Approving authority:
- Approval/reference ID:
- Approval timestamp (UTC):
- Evidence bundle digest:
- Reviewer independent of capture operator:
- Exceptions (must be none for this strict path):
- Decision: NOT APPROVED

The source lock must remain `approved: false` until the accountable authority records the decision through the governed repository change process. The assistant must not impersonate that authority or self-approve.

## 7. Explicit non-authorizations

This review package does not authorize:

- Running `.github/workflows/wolfi-apk-snapshot-capture.yml`.
- Downloading APK indexes, APK packages or Python wheels.
- Running Docker builds, tests, scanners, typechecks or CI.
- Publishing to GHCR, creating credentials or changing repository variables/secrets.
- Signing or promoting an artifact.
- Updating production/staging configuration, databases or services.
- Merging PR #3, deploying, field activation, statutory acceptance or release.

**Current decision remains:** PR #3 draft/open/unmerged; production and release HOLD / NO-GO.
