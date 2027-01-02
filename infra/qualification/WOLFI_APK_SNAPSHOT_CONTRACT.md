# Wolfi APK snapshot contract

This directory defines the source-side contract for the approved GHCR + GitHub Actions OIDC/Cosign design. It does not contain captured package bytes, trusted signing identities, or a published digest.

## Snapshot input layout

A separately controlled capture job must populate:

- `packages/*.apk`: complete, exact package closure for the target architecture.
- `metadata/APKINDEX.tar.gz` and `metadata/repository-metadata.json`: original repository index and provenance metadata.
- `keys/*`: repository public signing keys, preserved byte-for-byte.
- `package-inventory.json`: JSON object with a `packages` array. Each record has `name`, `version`, `architecture`, and `filename`.

Run `python infra/qualification/wolfi_apk_snapshot.py create ...` only in a controlled capture environment with an approved APK tool and the governed lock. After fetching the exact recursive closure, the producer invokes `apk verify` separately for every `.apk` file. The command validates archive integrity and cryptographic signatures against the pinned image's `/etc/apk/keys` trust store; the receipt records the exact verified filenames, command boundary, APK tool version, repository index digest and repository-key hashes. The manifest verifier rechecks that receipt against the complete package and key inventory. The receipt remains self-generated process evidence, not a cryptographic attestation by itself. The offline consumer must independently verify the signed OCI artifact identity and repeat `apk verify` against the preserved trust roots before installation. It does not invent hashes or update the lock.

The consumer's `verify` command checks all package and metadata hashes, architecture, duplicate identities and exact lock closure. It also revalidates the fetch receipt against the package inventory, repository index digest, repository-key hashes, target architecture, base digest, APK tooling version and repository metadata. It is a structural verifier, not a substitute for Cosign verification or independent APK signature verification. The build consumer must verify the signed manifest/artifact identity before extraction, then verify APK signatures again and install only local files with networking disabled.

## GHCR / OIDC / Cosign boundary

The approved target is a digest-addressed GHCR OCI artifact signed by the dedicated GitHub Actions workflow identity using OIDC keyless Cosign. The exact repository, workflow identity, certificate issuer and subject constraints must be pinned in the verifier. The artifact must be immutable and retained for the lifetime of every image that references it.

No workflow currently publishes or signs a snapshot. No GHCR package, credential, registry permission, billing setting or external service has been created or changed. Publication must remain a manual, explicitly gated operation after the snapshot input has been independently reviewed.

## Fail-closed rules

- Never accept a floating tag, missing digest, unknown signing identity, unsigned package, package hash mismatch, missing key, wrong architecture, extra/missing package or lock drift.
- Never fall back to a live APK repository or network package installation.
- Keep `production_authorized=false` and `release_authorized=false`.
- This contract alone does not make either Dockerfile reproducible. Both selected API Dockerfile paths still require a separately reviewed offline-consumer integration and exact-image qualification.


## Manual GHCR publication workflow

`.github/workflows/wolfi-apk-snapshot-publish.yml` and `publish_wolfi_apk_snapshot.sh` provide a manual, explicit-confirmation publication path for a previously captured and reviewed artifact. It downloads a named artifact from a specified workflow run, runs structural manifest/hash/lock verification, packages the complete bundle (including repository keys and inventory) into one deterministic archive layer, pushes it to GHCR under a run-unique tag, signs the resulting digest with GitHub Actions OIDC keyless Cosign, and immediately verifies the signature against this repository's workflow identity and dispatch ref. The digest-addressed reference is emitted in a receipt.

The publication workflow does not capture or resolve packages. A separate trusted capture producer is still required to produce the artifact. GHCR tag immutability and long-term retention are not configured by this workflow; the digest is canonical, but registry retention policy and immutable-tag enforcement remain an administrative control to be reviewed. The workflow is intentionally not invoked here. It requires a manual dispatch with `confirm_publish=true`, an existing reviewed artifact, and GitHub package permissions.


## Manual package-capture producer

`.github/workflows/wolfi-apk-snapshot-capture.yml` and `infra/qualification/capture_wolfi_apk_snapshot.py` define a manual capture path. The producer attempts to resolve exact package identities from the cached APKINDEX, fetch the recursive package closure, preserve repository metadata and keys, inspect `.PKGINFO`, and reject lock or architecture mismatches. The seven-day Actions artifact is temporary review staging only; it is not the canonical long-term artifact and is not automatically passed to publication.

The capture path is not ready to dispatch. The workflow installs the exact locked Python 3.11 package into the ephemeral pinned-base container before invoking the producer; this bootstrap still resolves against the live APK repository and has not been validated. The producer now explicitly runs `apk verify` against every fetched APK, but command availability and signature behavior remain unvalidated against the exact pinned apk-tools build. The capture implementation also assumes exactly one cached APKINDEX and that `apk fetch --recursive` returns precisely the governed package set; both remain unverified. The capture workflow must remain dormant until the Python bootstrap, repository-index multiplicity, recursive-fetch closure behavior, signature-verification semantics and complete capture artifact are independently validated under explicit authorization.

## Current implementation status

Source scaffolding now exists for manual capture and manual GHCR publication, but the supply chain is not operational or proven reproducible. Remaining work includes validating `apk verify` on the exact pinned apk-tools build, resolving the non-reproducible Python bootstrap and capture-index assumptions, publisher/ORAS round-trip and digest extraction, a signed-manifest consumer in both API Dockerfile paths, offline-only package installation, provenance/SBOM digest binding, GHCR retention/immutability controls, and full exact-image qualification. No package bytes have been captured or published.


## Complete publication payload

The publisher now archives and publishes the complete bundle as one OCI layer: manifest, package inventory, repository index/configuration, public keys and all APK files. The archive is normalized for stable ordering, timestamps and ownership. The earlier multi-file publication omitted the key directory and was not a complete consumer input; that gap is corrected in source. Structural verification also rejects unmanifested or missing package files and unsafe package/key directory entries.

This remains unvalidated. ORAS archive round-trip, digest extraction, Cosign certificate identity matching, APK verification behavior and exact package installation have not been exercised. The Dockerfiles still use live APK package installation; they have deliberately not been changed until the complete verified bundle can be consumed without network access and the build-stage pip dependency is included in the same reproducibility boundary.
