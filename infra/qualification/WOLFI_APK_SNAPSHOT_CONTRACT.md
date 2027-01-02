# Wolfi APK snapshot contract

This directory defines the source-side contract for the approved GHCR + GitHub Actions OIDC/Cosign design. It does not contain captured package bytes, trusted signing identities, or a published digest.

## Snapshot input layout

A separately controlled capture job must populate:

- `packages/*.apk`: complete, exact package closure for the target architecture.
- `metadata/APKINDEXES.tar.gz`, `metadata/repositories.txt`, `metadata/repository-metadata.json` and `metadata/repository-lock.json`: all original repository indexes, the exact configured repository list, provenance metadata, and the approved repository-state lock.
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

`.github/workflows/wolfi-apk-snapshot-capture.yml` and `infra/qualification/capture_wolfi_apk_snapshot.py` define a manual capture path. The host-side producer resolves exact package identities from the captured APKINDEX, then delegates index refresh, recursive package fetch and per-archive signature verification to Docker runs of the immutable approved Wolfi image. It preserves repository metadata and keys, inspects `.PKGINFO`, and rejects lock or architecture mismatches. The seven-day Actions artifact is temporary review staging only; it is not the canonical long-term artifact and is not automatically passed to publication.

The capture workflow now runs its Python orchestrator on the GitHub-hosted Ubuntu runner; all APK operations (`apk update`, exact recursive fetch, per-archive `apk verify`, and tool-version reporting) execute inside the approved immutable Wolfi image through Docker. The image is pulled by digest and the capture script requires the tool-image digest to equal the approved base digest. No Python package is installed from the live APK repository, and the transient APK cache is removed before the candidate bundle is finalized. This separates orchestration runtime from the governed APK toolchain; it does not make the upstream repository index immutable. The capture path now supports multiple cached repository indexes: it parses each index, requires every locked package identity to exist, rejects conflicting metadata for duplicate identities, and archives the complete index set as `APKINDEXES.tar.gz`. The verifier checks the archive member inventory and binds the actual `repositories.txt` bytes to the manifest. The capture receipt records successful `apk update` execution using the pinned image trust store and the separate per-package `apk verify` pass. These are process-boundary receipts, not independent attestations. The snapshot schema is version 2 to make the expanded metadata contract explicit. The capture path remains dormant because recursive-fetch closure, APK verification semantics, package-index authenticity/immutability, and the complete artifact have not been validated under explicit authorization. The captured index archive and repository configuration are content-hashed once captured, but upstream repository freshness, signed-index validation behavior, and reproducibility across different index states remain unqualified.

## Current implementation status

Source scaffolding now exists for manual capture and manual GHCR publication, but the supply chain is not operational or proven reproducible. Remaining work includes validating `apk verify` and recursive fetch on the exact pinned apk-tools build, qualifying recursive-fetch closure and addressing mutable repository metadata/index freshness, publisher/ORAS round-trip and digest extraction, a signed-manifest consumer in both API Dockerfile paths, offline-only package installation, provenance/SBOM digest binding, GHCR retention/immutability controls, and full exact-image qualification. No package bytes have been captured or published.


## Complete publication payload

The publisher now archives and publishes the complete bundle as one OCI layer: manifest, package inventory, repository index/configuration, public keys and all APK files. The archive is normalized for stable ordering, timestamps and ownership. The earlier multi-file publication omitted the key directory and was not a complete consumer input; that gap is corrected in source. Structural verification also rejects unmanifested or missing package files and unsafe package/key directory entries.

This remains unvalidated. ORAS archive round-trip, digest extraction, Cosign certificate identity matching, APK verification behavior and exact package installation have not been exercised. The Dockerfiles still use live APK package installation; they have deliberately not been changed until the complete verified bundle can be consumed without network access and the build-stage pip dependency is included in the same reproducibility boundary.


## Upstream repository state lock (2027-01-02)

`infra/qualification/wolfi-apk-repository.lock.json` is the required authority-controlled input to capture. It binds repository identifier, architecture, immutable base/tool image digests, exact APK tool version, exact ordered repository configuration, byte digest of that configuration, per-file APKINDEX byte digests, and the complete repository public-key filename-to-SHA-256 map. The producer refuses to run unless the lock is explicitly approved and contains an attributable authority, reference and timestamp. It compares every captured value with the approved lock before fetching packages. The snapshot embeds the lock and the structural verifier rechecks all bindings.

The committed lock is deliberately unapproved and unpopulated: actual repository URLs, APKINDEX bytes, signing-key fingerprints and APK tool version have not been captured and independently reviewed. No values have been fabricated. Therefore the manual capture workflow is blocked until a controlled, separately approved process populates and reviews the lock. This closes the prior silent-drift path at source level; it does not freeze the upstream repository or prove the trustworthiness of a future lock. Index and key changes require an explicit reviewed lock update. The lock is a governance control, not a substitute for apk-tools signature validation or immutable artifact custody.


## Publication source-run binding

The manual publisher now checks that the supplied source run is a completed successful `workflow_dispatch` execution of the exact ARANYA snapshot-capture workflow, on the same branch as the publisher dispatch, with a non-empty source commit. It also requires the artifact name to match the capture workflow's run-ID-derived naming convention before downloading. This is source-level provenance gating; it has not been executed, and the temporary artifact itself still requires structural verification and independent review before publication.


## Offline consumer implementation (2027-01-02)

`infra/qualification/consume_wolfi_apk_snapshot.sh` is the host-side consumer entrypoint. It requires a GHCR reference pinned to `@sha256:<64 hex>` and an explicit expected workflow ref, verifies the OCI signature against the dedicated `wolfi-apk-snapshot-publish.yml` identity and GitHub Actions OIDC issuer before pulling, pulls only that digest with ORAS, safely extracts the single normalized archive, runs the structural snapshot verifier against the governed package lock, and writes a verification receipt. It rejects floating tags and any unrecognized signer identity. It does not accept a caller-supplied boolean as proof of Cosign verification; the receipt is written only after the verifier commands return successfully.

Both `Dockerfile` and `infra/qualification/Dockerfile.api-wolfi` now require the `snapshot-input/` build-context directory, check the consumer receipt, merge only the captured public keys into the APK trust directory without silently replacing an existing key, independently run `apk verify` over every local APK, and install only the local package files with `apk add --no-network`. The exact installed OS inventory is still compared against `wolfi-api-os-packages.lock`. The `.dockerignore` explicitly permits only this snapshot directory in the otherwise restricted build context.

**Remaining hard blocker:** the existing build stage separately installs `py3.11-pip`, but that package is not in the current governed 40-package OS lock or snapshot capture closure. The Dockerfiles now request that package only from a local snapshot APK path with `--no-network`; the current lock cannot satisfy it. Do not add an assumed version. The package identity/version and complete dependency closure must be established from an approved repository lock, added to the governed snapshot closure, and reviewed before the build can succeed. Python wheel downloads also remain a separate networked, hash-locked build input path and are not yet folded into the APK snapshot. Consequently this is a fail-closed consumer implementation, not a validated or currently buildable offline release. No snapshot digest exists yet, no artifact has been published, and no validation has been performed.


### Consumer invocation and build binding

After a separately approved snapshot has been published, the consuming build environment must set `GITHUB_REPOSITORY=vishaltradewinds/Aranya`, `SNAPSHOT_REF=ghcr.io/vishaltradewinds/aranya-wolfi-apk-snapshot@sha256:<published digest>`, `EXPECTED_WORKFLOW_REF=<exact publisher workflow ref>`, and `SNAPSHOT_OUTPUT_DIR=snapshot-input`, then invoke `bash infra/qualification/consume_wolfi_apk_snapshot.sh`. Build either API Dockerfile with `--build-arg WOLFI_APK_SNAPSHOT_REF="$SNAPSHOT_REF"` and repository root as the build context. The Dockerfile compares that exact reference with the consumer receipt before it accepts the staged inputs. This invocation is documentation only; there is no approved digest to supply today.

The offline consumer currently gates package installation, not every build input: the Python wheel download step remains networked but hash-locked. A fully offline build must separately stage and verify the complete wheelhouse and bind its manifest to the same build provenance before claiming network-isolated reproducibility.


## Offline Python wheelhouse integration (2027-01-02)

The earlier `py3.11-pip` build-stage package blocker is addressed without adding a new APK identity. The existing governed 40-package OS closure already contains `py3-pip-wheel`; Wolfi places this bootstrap wheel under `/usr/share/python-wheels`. Both API Dockerfiles now locate that exact OS-locked wheel and invoke it through Python's zip import path. They no longer install the ungoverned `py3.11-pip` package.

The capture producer now creates a separate `wheels/*.whl` directory from `backend/requirements-qualified-linux-x86_64.txt` using `pip download --require-hashes --only-binary=:all: --no-deps`. The new `python_wheelhouse.py` helper reads the complete requirements lock, checks each wheel's embedded METADATA name/version, verifies its SHA-256 against the lock, rejects duplicate/extra/missing distributions, and writes `metadata/python-wheelhouse-manifest.json`. Snapshot schema v3 binds that manifest into the signed archive and the structural verifier rechecks the exact wheel set and requirement-lock digest. The capture workflow is explicitly x86_64 because the only governed wheel lock is x86_64.

The publisher archives the wheelhouse with the APKs, repository metadata and signing keys. The consumer verifies it before the Docker build. Both Dockerfiles compare the wheelhouse manifest's requirements-lock digest to the checked-in lock and install exclusively from the staged wheelhouse using `--no-index --find-links --require-hashes`; the prior networked `pip download` build step is removed. The final runtime stage still removes pip, setuptools and wheel from the application virtual environment.

This is source implementation only. The capture workflow has not run, no PyPI wheel has been downloaded, no APK has been captured, and no snapshot has been signed or published. The exact Wolfi pip-wheel path, zip-import bootstrap, offline venv installation, and complete snapshot round-trip remain unvalidated until the engineering freeze and explicit validation authorization. The snapshot repository lock remains unapproved/unpopulated, so capture remains blocked. No repository variables or external settings have been configured.


### Wheel capture execution boundary clarification

The Python wheel download itself is executed inside the same immutable Wolfi tool image, using its already-locked `py3-pip-wheel` archive and Python 3.11 interpreter. The Ubuntu runner only orchestrates Docker and performs the offline wheelhouse metadata/hash verification; it does not select wheels using its own Python version. This avoids accidental CPython 3.12 or host-platform wheel selection for the CPython 3.11 x86_64 lock. The download remains networked during the separately gated capture operation, but every resulting wheel must match the committed SHA-256 lock before it can enter the signed snapshot. No capture has been run.
