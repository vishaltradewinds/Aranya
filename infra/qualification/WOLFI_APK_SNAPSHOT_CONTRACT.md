# Wolfi APK snapshot contract

This directory defines the source-side contract for the approved GHCR + GitHub Actions OIDC/Cosign design. It does not contain captured package bytes, trusted signing identities, or a published digest.

## Snapshot input layout

A separately controlled capture job must populate:

- `packages/*.apk`: complete, exact package closure for the target architecture.
- `metadata/APKINDEX.tar.gz` and `metadata/repository-metadata.json`: original repository index and provenance metadata.
- `keys/*`: repository public signing keys, preserved byte-for-byte.
- `package-inventory.json`: JSON object with a `packages` array. Each record has `name`, `version`, `architecture`, and `filename`.

Run `python infra/qualification/wolfi_apk_snapshot.py create ...` only in a controlled capture environment with an approved APK tool and the governed lock. The producer verifies APK signatures before writing a deterministic manifest. It does not resolve packages, invent hashes, or update the lock.

The consumer's `verify` command checks all package and metadata hashes, architecture, duplicate identities and exact lock closure. It is a structural verifier, not a substitute for Cosign verification or APK signature verification. The build consumer must verify the signed manifest/artifact identity before extraction, then verify APK signatures again and install only local files with networking disabled.

## GHCR / OIDC / Cosign boundary

The approved target is a digest-addressed GHCR OCI artifact signed by the dedicated GitHub Actions workflow identity using OIDC keyless Cosign. The exact repository, workflow identity, certificate issuer and subject constraints must be pinned in the verifier. The artifact must be immutable and retained for the lifetime of every image that references it.

No workflow currently publishes or signs a snapshot. No GHCR package, credential, registry permission, billing setting or external service has been created or changed. Publication must remain a manual, explicitly gated operation after the snapshot input has been independently reviewed.

## Fail-closed rules

- Never accept a floating tag, missing digest, unknown signing identity, unsigned package, package hash mismatch, missing key, wrong architecture, extra/missing package or lock drift.
- Never fall back to a live APK repository or network package installation.
- Keep `production_authorized=false` and `release_authorized=false`.
- This contract alone does not make either Dockerfile reproducible. Both selected API Dockerfile paths still require a separately reviewed offline-consumer integration and exact-image qualification.


## Manual GHCR publication workflow

`.github/workflows/wolfi-apk-snapshot-publish.yml` and `publish_wolfi_apk_snapshot.sh` provide a manual, explicit-confirmation publication path for a previously captured and reviewed artifact. It downloads a named artifact from a specified workflow run, runs structural manifest/hash/lock verification, pushes it to GHCR under a run-unique tag, signs the resulting digest with GitHub Actions OIDC keyless Cosign, and immediately verifies the signature against this repository's workflow identity and dispatch ref. The digest-addressed reference is emitted in a receipt.

The publication workflow does not capture or resolve packages. A separate trusted capture producer is still required to produce the artifact. GHCR tag immutability and long-term retention are not configured by this workflow; the digest is canonical, but registry retention policy and immutable-tag enforcement remain an administrative control to be reviewed. The workflow is intentionally not invoked here. It requires a manual dispatch with `confirm_publish=true`, an existing reviewed artifact, and GitHub package permissions.
