# Wolfi APK repository-state approval packet

**Status:** evidence specification prepared; approval values intentionally absent.  
**Target:** `wolfi-api-runtime`, Linux `x86_64`.  
**Pinned base and tool image:** `cgr.dev/chainguard/wolfi-base@sha256:349d1adbd25aa286f696c7b98fecf82e61949dffb6bc10f408958125ef678464`.  
**Production/release authority:** not granted.

## 1. Purpose and boundary

This packet defines the evidence required before `infra/qualification/wolfi-apk-repository.lock.json` can be populated and approved. It does not approve a repository, capture packages, authorize publication, or establish production readiness.

The repository lock must describe the exact upstream package-repository state observed by the pinned image. Do not infer repository URLs, index digests, signing-key fingerprints, or APK-tools version from the 40-package OS lock, Dockerfile, current date, or a previous observation.

## 2. Evidence required

| Lock field | Required evidence | Acceptance rule |
|---|---|---|
| `repository_id` | Architecture decision | Exactly `wolfi-api-runtime` |
| `architecture` | `apk --print-arch` from pinned image | Exactly `x86_64` |
| `base_image_digest` | Docker image inspect / immutable pull reference | Exact approved digest above |
| `tool_image_digest` | Docker image inspect / immutable pull reference | Exact approved digest above |
| `apk_version` | `apk --version` from pinned image | Exact output, independently reviewed |
| `repositories` | Raw `/etc/apk/repositories` bytes and parsed lines | Exact ordered list; no normalization |
| `repository_config_sha256` | SHA-256 of raw repository configuration | Recompute independently |
| `index_files_sha256` | SHA-256 of every cached `APKINDEX*.tar.gz` after successful `apk update` | Complete filename-to-digest map; no missing indexes |
| `repository_keys_sha256` | SHA-256 of every file in `/etc/apk/keys` | Complete filename-to-digest map; key set independently reviewed |
| `approval.authority` | Named accountable approving authority | Human/institutional authority, not automation |
| `approval.reference` | Review/decision record identifier | Traceable, immutable reference |
| `approval.approved_at` | UTC timestamp in ISO 8601 | Supplied by approving authority |

Preserve raw evidence: repository configuration, all APKINDEX archives, all repository public-key files, APK version, architecture, image digest and the observation report. A digest list without the underlying bytes is insufficient for review.

## 3. Controlled observation procedure

The evidence collection must run in an ephemeral runner using only the pinned image and read-only repository access:

1. Pull the exact immutable image digest and verify the resolved image digest equals the requested digest.
2. Run `apk update` inside that image using its built-in trust store.
3. Preserve the exact repository configuration and all repository public keys.
4. Preserve every cached APKINDEX archive produced by the update.
5. Record `apk --version`, `apk --print-arch`, image digest, repository lines, and SHA-256 maps for the raw files.
6. Upload the raw evidence as a short-retention review artifact. Do not fetch APK packages, wheels, or recursive dependencies during this observation-only step.
7. Have a reviewer independently recompute every digest and compare the repository URLs, key set, index freshness and signer trust with the intended Wolfi supply-chain policy.

The observation is not an approval. It is not a package snapshot. It must not write to GHCR, sign an artifact, configure repository variables, or change a deployment.

## 4. Lock population and approval

Only after independent review should an authorized maintainer copy the observed values into `wolfi-apk-repository.lock.json`. The final lock must satisfy all of these conditions:

- `approved` is `true` only after approval is documented.
- `architecture` is `x86_64`.
- Base and tool image digests equal the immutable approved digest.
- `apk_version` is the exact observed output.
- `repositories` preserves exact order and literal lines.
- Repository configuration digest matches the preserved raw bytes.
- Index filename/digest map is complete and matches preserved archives.
- Repository-key filename/digest map is complete and matches preserved key files.
- Approval authority, reference and UTC timestamp are populated and independently traceable.
- The reviewer records the evidence artifact identifier and the lock commit SHA in the decision record.

Any repository URL, index, key, tool version, image digest or architecture change requires a new observation and a reviewed lock update. Never silently refresh the lock.

## 5. Current state

The current lock remains deliberately blocked:

- `approved: false`
- `architecture: null`
- `apk_version: null`
- repository list empty
- repository configuration digest null
- index digest map empty
- signing-key digest map empty
- approval record empty

No upstream repository observation has been performed for this packet. No APK bytes or Python wheels have been captured. No workflow has been dispatched. No GHCR artifact or snapshot digest exists.

## 6. Decision record

Complete only after evidence review:

- Observation artifact:
- Observation run ID and source commit:
- Approved repository URLs:
- APK-tools version:
- Architecture:
- Base/tool image digest:
- Index digest map reviewed by:
- Repository signing-key map reviewed by:
- Lock commit:
- Approving authority:
- Approval reference:
- Approval timestamp (UTC):
- Exceptions (must be empty for approval):

**Decision:** `PENDING — NOT APPROVED`

## 7. Non-negotiable controls

No `apk fetch`, recursive package download, Python wheel download, snapshot signing, GHCR publication, repository-variable configuration, Docker build, test, scanner, CI qualification, migration, database operation, merge, deployment, or production/staging change is authorized by this document.
