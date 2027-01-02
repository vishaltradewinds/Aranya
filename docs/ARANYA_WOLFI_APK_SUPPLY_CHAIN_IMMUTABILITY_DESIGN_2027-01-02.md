# ARANYA Wolfi APK supply-chain immutability design — 2 January 2027

## Decision

**Do not claim the current Wolfi API build is fully reproducible.** The selected base image is content-addressed, and direct package versions plus a complete installed-package inventory are pinned, but both Dockerfiles still resolve packages through a mutable APK repository index during image construction.

The next safe design is a **content-addressed, signed APK input bundle**, produced and retained as an independently governed OCI artifact (or equivalent immutable artifact store), then consumed offline by both selected API Dockerfile paths. Do not invent a repository snapshot URL, package checksum, signing identity, or artifact digest. None is present in the reviewed repository evidence.

## Current source facts

Reviewed at PR #3 head `2526fb82ca0e5775ae3df65060ba563f73c5afdb`:

- Root `Dockerfile` and `infra/qualification/Dockerfile.api-wolfi` use the same immutable Wolfi base digest.
- Both install exact direct versions for Python 3.11, CA certificates, libstdc++, ncurses and ncurses-terminfo-base.
- Both compare the complete installed OS package inventory against `infra/qualification/wolfi-api-os-packages.lock`.
- The inventory lock captures the expected package name/version set, but not the bytes or cryptographic digests of the APK files, APKINDEX, repository signing key set, or repository metadata.
- `apk add` still contacts the configured package repository. Therefore a mutable index, changed package availability, changed transitive resolution, key rotation, or repository outage can affect the build or make it unavailable.
- Python application dependencies already use a separate hash-locked wheel workflow. This design concerns the Wolfi OS/APK layer only.

## Target architecture

### 1. Snapshot producer — separately controlled

Create a dedicated, reviewed snapshot process that:

1. Resolves the exact package closure for the immutable Wolfi base and the approved runtime/build stages.
2. Captures the exact signed APK package files, APKINDEX metadata, repository signing public keys and required metadata for the selected architecture.
3. Records package name, version, architecture, source repository, APK SHA-256, signing-key fingerprint and dependency edges for every artifact.
4. Emits a deterministic manifest and a content-addressed archive/OCI artifact.
5. Signs the manifest/artifact using an independently controlled CI identity and records provenance (source commit, base digest, producer workflow identity, tool versions and creation time).
6. Retains immutable versions; never overwrites a published snapshot digest.

The producer must not run as part of the application Docker build and must not silently refresh the selected snapshot.

### 2. Consumer — offline and fail-closed

The selected API build should:

1. Accept only an explicit snapshot digest and a verified manifest/signature.
2. Verify the artifact digest, signature identity, repository-key fingerprints, architecture, package checksums and exact package closure before installation.
3. Install only the captured local APK inputs with network disabled for the package-install step.
4. Reject missing, extra, duplicate, wrong-architecture, unsigned, checksum-mismatched or unlisted packages.
5. Compare the final installed package inventory byte-for-byte with `wolfi-api-os-packages.lock`.
6. Bind the snapshot digest and manifest digest into the image labels, SBOM/provenance and qualification evidence manifest.
7. Preserve the existing strict HIGH/CRITICAL scan, exact-image scan/SBOM binding, runtime, native PostgreSQL/PostGIS, TLS/MQTT and paired browser/departmental acceptance gates.

Both `Dockerfile` and `infra/qualification/Dockerfile.api-wolfi` must consume the same snapshot contract. No path may fall back to the live APK repository.

### 3. Snapshot lifecycle and governance

- Snapshot creation is an explicit supply-chain maintenance operation, not a normal build side effect.
- New snapshots require a reviewed package-level diff, vulnerability review, license review, provenance verification and independent approval.
- Key rotation requires overlap and revocation evidence; never replace trusted keys implicitly.
- Retention and disaster recovery must preserve the exact artifact bytes for every qualified image.
- A qualified image is reproducible only while its base digest, snapshot digest, Python wheel inputs, application source and build toolchain are all retained and independently verifiable.
- A snapshot update does not qualify a runtime. It triggers the complete exact-image qualification sequence.

## Required manifest fields

The future machine-readable manifest must contain, at minimum:

- schema version and snapshot identifier;
- target architecture and Wolfi repository identity;
- immutable base image digest;
- APKINDEX digest and repository metadata digest;
- trusted signing-key fingerprints and signature verification result;
- complete package records (name, version, architecture, APK filename, SHA-256, signer/key fingerprint);
- complete dependency closure and package ordering policy;
- producer source commit, workflow identity, toolchain versions and provenance reference;
- artifact archive/OCI digest and signature reference;
- explicit `production_authorized=false` and `release_authorized=false` defaults.

A manifest with missing or unverified values must be rejected. Placeholder hashes, floating tags, unsigned package downloads, or a live-repository fallback are prohibited.

## Implementation sequence

| Stage | Work | Exit evidence |
|---|---|---|
| S0 — authority and storage | Approve an immutable artifact namespace, retention policy, signing identity and independent key custody | Documented ownership, access policy, retention and recovery controls |
| S1 — snapshot producer | Build a deterministic package-closure capture and signing workflow | Reproducible manifest; every package and repository metadata item verified |
| S2 — consumer integration | Replace live APK resolution in both selected API Dockerfiles with verified local snapshot inputs | Network-disabled install; exact package closure and inventory comparison |
| S3 — provenance binding | Add snapshot digest to image labels, SBOM/provenance and evidence manifest | Independent verification binds the exact snapshot to the exact image |
| S4 — qualification | Run the complete selected-runtime and paired qualification on one source commit and exact image digests | Strict scan/SBOM, runtime, DB/PostGIS, TLS/MQTT, browser and departmental acceptance all pass |

## Explicitly rejected shortcuts

- Do not pin only the APKINDEX hash while continuing to download unverified package bytes from a mutable endpoint.
- Do not store only package names and versions; that is not byte-level immutability.
- Do not use a floating mirror, mutable tag, runner-local cache or short-retention workflow artifact as the authoritative snapshot.
- Do not disable signature checks, use `--allow-untrusted`, weaken scanner thresholds, suppress findings, or accept a nearest package version.
- Do not assume the existing immutable base digest makes later `apk add` operations immutable.
- Do not upload packages to GHCR or another external registry, create credentials, change billing, or activate a new provider without explicit approval.

## Current execution boundary and blockers

This is a source-grounded design decision, not an implementation or validation claim. The repository does not currently contain a captured and verified APK package closure, immutable artifact digest, snapshot signing identity, or approved immutable storage namespace. Generating those values requires a package-resolution/snapshot operation and external artifact custody; guessing them would corrupt the supply-chain trust model.

No Docker build, package resolver, APK download, test, scanner, CI run, registry operation, credential creation, production/staging change or deployment was performed for this design.

**Decision:** keep the existing exact-version pins and complete inventory lock as fail-closed controls, but label the current build as version-pinned rather than fully reproducible. Implement S0–S4 only after the artifact namespace, signing authority and retention controls are explicitly approved. PR #3 remains open/draft/unmerged; production and release remain HOLD / NO-GO.


## Implementation progress — 2 January 2027

Following approval of the GHCR + GitHub Actions OIDC/Cosign target, source-only foundations have been added:

- `infra/qualification/wolfi_apk_snapshot.py` defines deterministic manifest creation from an explicitly supplied package capture, mandatory APK signature verification through the supplied APK tool, exact package-lock closure checks, and byte-hash verification for package and repository metadata inputs.
- `infra/qualification/WOLFI_APK_SNAPSHOT_CONTRACT.md` records the capture layout, consumer contract, GHCR/OIDC/Cosign trust boundary and fail-closed rules.
- The verifier rejects incomplete metadata, duplicate package identities, path traversal, wrong architecture, lock drift and package/key/metadata byte-hash mismatches.

This is **partial S1 source scaffolding**, not a completed snapshot producer or consumer. The capture job that resolves and retains the signed package closure, the pinned Cosign/GHCR publishing workflow, immutable package-retention configuration, exact GitHub workflow identity constraints, Dockerfile offline-consumer integration, image/SBOM provenance binding and end-to-end qualification remain outstanding. No package bundle or digest exists in the repository, so none has been fabricated.

The GHCR workflow must be added only with pinned, reviewed tooling and a manual publish gate. It must not run on pull requests, must use least-privilege `contents:read`, `packages:write`, and `id-token:write` only in the publish job, and must verify the resulting immutable digest before signing/retention. Signing identity and verification policy must pin the repository and workflow subject, not trust any signer from the organization.

No tests, builds, package resolution, Docker operations, scans, CI runs, registry operations, credential creation, publication, or deployment were performed. Existing Dockerfiles still use live APK repository resolution; current build remains version-pinned, not fully reproducible.
