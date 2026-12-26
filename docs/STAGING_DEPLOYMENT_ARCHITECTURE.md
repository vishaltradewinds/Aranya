# ARANYA controlled staging deployment architecture

Status: **design and acceptance contract only**. This document does not authorize a staging deployment, registry publication, provider change, migration, production change, or release.

## 1. Decision

The next target is an isolated, synthetic-data staging environment built only from an exact API + frontend image pair that passes the current-head qualification workflow. **No current-head pair is accepted yet.** A previously passing pair from an earlier source revision is historical evidence only and must not be reused as if it matched the current PR head. The later exact-head qualification recorded in the dated checkpoint below supersedes the initial no-pair status:

- API: root `Dockerfile` default target, immutable Wolfi base, Python 3.11, UID/GID 10001.
- Web: `infra/qualification/build_upstream_distroless_candidate.sh`, immutable Distroless Node 22 base, Node 22.23.5, UID/GID 65532.
- Promotion unit: the exact API and web image digests together, bound to one source commit and one evidence manifest. Never rebuild during promotion.

The currently connected Render services are **not** this deployment profile: `aranya-api` is native Python and `aranya-web` is native Node, both tracking `main` with auto-deploy enabled. They are outside this staging design and must remain untouched. No Vercel ARANYA project was found in the connected account at audit time.

## 2. Target topology (proposed; not provisioned)

```text
Operator / approved test clients
          |
     TLS ingress
          |
   private staging network
     |              |
 Distroless web   Wolfi API
                    |
             private PostgreSQL 16
               + PostGIS
                    |
        encrypted evidence object store
```

A one-shot migration task runs before API readiness, using a separate migration identity. The API runtime identity has only the application privileges it needs. PostgreSQL, object-store endpoints, administrative interfaces, metrics and backups are never public. Egress is deny-by-default with narrowly documented exceptions for explicitly enabled staging integrations. MQTT is disabled unless the dedicated test broker and test certificates are supplied.

Staging contains synthetic fixtures only. No real forest boundaries, personnel identities, incident records, credentials, telemetry or departmental data may be copied into it.

## 3. Image and evidence custody

1. Build from a reviewed PR source commit on the authorized qualification branch.
2. Resolve each upstream base to an immutable digest and verify its publisher signature using the documented identity policy.
3. Build API and frontend once. Record platform, source commit, image digest, base digest, runtime version and non-root UID/GID.
4. Scan the exact image archives at HIGH/CRITICAL severity using the pinned scanner; require zero findings. Generate CycloneDX SBOMs from those same archives.
5. Bind scan, SBOM, image digest and source commit in a content-addressed evidence receipt. Retain signed build provenance and signature-verification output.
6. Run native DB, tenant/role, evidence, TLS/MQTT (if enabled), browser, recovery and negative-authorization tests against those exact image digests.
7. Produce a staging release manifest. Reject missing, stale, mismatched, mutable-tag, cross-commit or unverified evidence.
8. Publish only to a dedicated staging registry namespace after separate registry and security approvals. Do not promote or rebuild from tags; use digests.
9. A deployment is a separately approved operation. The manifest verifier in this PR validates evidence only and cannot deploy, publish, authorize production or change Render.

The currently retained passing pair is qualification evidence, not a currently published registry image. Its evidence retention and digest availability must be checked again before any future use. No assumption of durable image custody is made.

## 4. Configuration and secrets

Use a staging-specific environment and isolated database/object-store resources. Inject secrets from an approved secret manager at runtime; never put values in Git, build arguments, image layers, CI logs, artifacts or the release manifest. The manifest may contain secret *references* and policy outcomes, never secret values.

Required explicit settings include environment=staging, a single forest domain, a bare HTTPS API origin, credential-lab=false, simulation=true, production_authorized=false, external connectors disabled by default, and a staging-only issuer/audience/key set. The existing frontend managed build guard intentionally blocks staging builds pending independent domain and identity qualification; this proposal does not bypass or weaken that guard. Before staging can be built, a separately reviewed change must define the staging profile's safe build authorization and tests while retaining backend authorization and fail-closed behavior.

No production signing key, identity provider, database, object store, webhook, notification channel, MQTT broker or administrative account may be reused.

## 5. Data, migration and recovery

- Provision a fresh disposable PostgreSQL 16 + PostGIS database with no production connectivity.
- Run migrations as a separate one-shot job. API readiness requires expected schema revision and database health; application startup must not create or migrate schema.
- Verify least-privilege application and read-only roles, RLS/tenant isolation where configured, and explicit denial for cross-tenant, wrong-domain and ungranted spatial scope.
- Store synthetic evidence in a private bucket with encryption, versioning and least-privilege access. Bind object checksums to database evidence records.
- Execute backup, clean-room restore and evidence-link verification before accepting staging. Record measured restore duration; do not claim RPO/RTO from design targets.
- Roll back application images by digest only when schema compatibility is demonstrated. Otherwise stop and use an approved forward-fix or restore plan. No automatic destructive downgrade.

## 6. Network, operations and observability

Only the TLS ingress is reachable by test clients. Database, object storage, migration task, worker, broker and telemetry endpoints remain private. Enforce resource limits, non-root execution, read-only root filesystems where compatible, health/readiness checks, bounded jobs, rate limits, log redaction and audit retention. Alerts cover readiness, error rate, latency, queue age, DB saturation, backup age, restore failure and certificate expiry. Synthetic test events must be visibly labelled.

No availability, capacity, latency, SLA, HA or field-operability claim is made until measured in the approved environment.

## 7. Staging acceptance gates

All gates below are required; no gate can be inferred from a different workflow or an earlier commit.

| Gate | Acceptance evidence |
|---|---|
| Source identity | PR head SHA and build provenance agree exactly |
| API image | Wolfi base digest, Python 3.11, UID/GID 10001, exact image digest |
| Web image | Distroless Node 22.23.5, UID/GID 65532, exact image digest |
| Supply chain | Publisher signature verification, pinned scanner, zero HIGH/CRITICAL findings, same-archive SBOM and scan |
| Pair binding | Both image digests appear in every paired test receipt |
| Migration | Fresh install, upgrade, repeat/idempotence and schema parity on PostgreSQL 16/PostGIS |
| Authorization | Positive and negative tenant, domain, role, spatial-grant, reviewer and revocation tests |
| Evidence | Immutable write/read, checksum/provenance, access denial, backup and clean-room restore |
| Application | Exact-image API readiness and live browser smoke; no intercepted API calls |
| Transport | TLS and MQTT only when explicitly enabled with staging-only certificates and broker |
| Operations | Private network, secret references, health checks, bounded resources, logs/alerts and rollback rehearsal |
| Governance | Named staging owner, independent security reviewer, change approval and explicit staging-only scope |

The machine-readable evidence contract is `infra/qualification/staging_release_contract.py`; its tests use synthetic manifests and do not establish that any gate has passed in a live staging environment.

## 8. Current blockers / non-goals

- Render currently runs native Node/Python services on `main`; this design does not change them.
- The frontend staging build profile is deliberately fail-closed.
- The complete default artifact-security workflow has failed Debian diagnostic results; the selected Wolfi API + Distroless pair has not passed on the current PR head because the refreshed Distroless base strict scan fails. Do not represent the historical earlier-revision pair as current-head qualification.
- Dual-control readiness remains `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`.
- Departmental identity authority, statutory acceptance, field validation, real data, physical devices, procurement and operational readiness remain unverified.
- Branch protection is not enabled on `main` according to the latest read-only GitHub API response. It requires an explicit repository-governance change and is not modified here.

## 9. Explicitly prohibited in this increment

No registry push, service creation/update, DNS/TLS change, secret creation/rotation, database provisioning/migration, external integration, branch protection change, merge, deploy, production mutation, procurement, field activation or TRL advancement. These require separate authorization after their respective gates are satisfied.

## Qualification checkpoint — 18 Dec 2026 (head a288138e)

- PR #3 head: `a288138e6711dd160482eba0108229c4cc9d6b78`; PR remains open, draft and unmerged.
- ARANYA CI run `50316349050`: frontend and backend jobs completed successfully.
- Native isolated runtime run `50316348979`: still in progress at latest poll. The workflow had passed its earlier PostGIS, identity, evidence, TLS/MQTT, backup/restore, restricted-access, dossier/gateway and browser gates. Its final fresh identity-administration and governed forest-recording journeys were not yet terminal; do not claim the entire run passed.
- Wolfi API qualification in artifact-security run `50316348961`: API build, immutable base/signature verification, exact package-lock, ABI/non-root, network-isolated readiness, exact-image strict scan/SBOM, PostgreSQL/evidence and TLS/MQTT steps passed. This is not a completed paired frontend qualification.
- Refreshed Distroless frontend run `50316348934`: failed at the strict scan of the exact upstream base before application candidate construction. The retained scan artifact `17235506608` identifies one HIGH finding: `CVE-2026-146838` in `libc6 2.41-12+deb13u6`, with no fixed version reported by Trivy. The scanned base digest was `gcr.io/distroless/nodejs22-debian13@sha256:985b7a195968208e02e7af9713e0941b395b71a0cc861f218991076a73a28533`. The Debian Security Tracker independently lists Trixie security package `2.41-12+deb13u6` as vulnerable for this CVE (minor issue/no DSA); do not treat the package update as a fix.
- Artifact-security run `50316348961` remains failed overall. The selected Wolfi API job also failed because its downstream refreshed Distroless frontend strict scan failed. Optional Wolfi Node 22/24 builds remain blocked by exact package-version availability; pins are unchanged. The Debian baseline/reduced-runtime strict scans remain failed. No findings, thresholds or pins were waived.
- A potential alternate frontend experiment is to evaluate a signed Node.js v22.23.5 musl binary on a minimal musl-based signed runtime, verifying the Node release signature and checksum, runtime ABI, exact package-lock and node_modules parity, TLS, non-root behavior, strict scan/SBOM and exact-image browser/API acceptance. This is a proposed research path only; it is not yet implemented or qualified. Do not substitute an unsigned/unverified binary or claim compatibility without testing.
- Evidence remains synthetic and isolated. No Forest Department field/institutional/statutory acceptance is established. Dual-control administrator readiness remains an independent blocker.
- Governance unchanged: PR #3 only; no merge, deployment, production service/database/identity mutation, procurement, field activation or TRL advancement.


## Qualification checkpoint — 18 Dec 2026 (current PR head 3b7719b8)

- PR #3 remains open, draft, unmerged; branch `cto/spatial-postgis-qualification`; current head at the start of this checkpoint: `3b7719b8d83665da112224ef8465741114dd9458`.
- Current-head ARANYA CI run `50317915558` completed successfully.
- Native isolated runtime run `50316348979` completed successfully: all 85 acceptance steps passed; disposable-resource cleanup passed; failure diagnostics were skipped. This includes the fresh disposable live governed forest-recording journey, real PostgreSQL identity administration, recovery/provenance, contention, reviewer-grant and browser workflows. It remains synthetic isolated evidence, not institutional, statutory or field acceptance.
- A newer native isolated runtime run `50317915279` is still in progress at the restricted documentary-review receipt step (step 54 of 85); earlier steps through 53 passed at latest poll. No conclusion is claimed until the job and cleanup are terminal.
- Current-head selected Wolfi API qualification run `50317915291`: exact Wolfi API base/signature, build, runtime lock/non-root, readiness, exact-image HIGH/CRITICAL scan + SBOM, PostgreSQL/evidence and TLS/MQTT steps passed. The job then failed at the refreshed Distroless frontend strict scan, so paired browser and full departmental acceptance were skipped. The separate Node 22/24 Wolfi package matrix also failed because the exact pinned package versions remain unavailable; the package-managed Debian frontend strict scan failed. No pin, lockfile or scanner threshold was changed.
- Current-head refreshed Distroless frontend run `50317916300` failed at the exact upstream base scan before candidate construction. Its retained artifact is `17236405740`; Trivy 0.69.3 found one HIGH vulnerability, `CVE-2026-146838`, in `libc6 2.41-12+deb13u6`, with no fixed version reported and status `affected`. The immutable base was `gcr.io/distroless/nodejs22-debian13@sha256:985b7a195968208e02e7af9713e0941b395b71a0cc861f218991076a73a28533`. Its publisher signature verified successfully, but the strict vulnerability gate correctly rejected it. This means the current-head Wolfi API + Distroless frontend pair is not qualified.
- The retained artifact was inspected directly; the finding is not inferred from the job's exit code. Do not suppress it, override its status, or reuse the earlier clean scan result for a different base digest or source revision.

### Frontend runtime remediation research

- The official Node.js v22.23.5 release archive publishes both glibc `node-v22.23.5-linux-x64.tar.xz` and musl `node-v22.23.5-linux-x64-musl.tar.xz` artifacts, with signed `SHASUMS256.txt.asc`. The official signed checksum list records the glibc archive SHA-256 as `cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8` and the musl archive as `aef6690916d4b4210b55618ea0beeb927d67184257879b1ebec6e309285f3c08`. These are source-published checksums, not yet a live in-pipeline verification for ARANYA. [Node.js v22.23.5 archive](https://nodejs.org/en/download/archive/v22.23.5) [Signed release index](https://nodejs.org/download/release/v22.23.5/)
- The Node.js release-key repository's pinned commit `aa9c60e03ede6da1e133786ee621a6083b3a5e71` was returned by GitHub as a verified commit. Its `gpg-only-active-keys` keyring is a viable candidate for verifying the signed release checksum file; the actual GPG verification still must run in CI before accepting the binary. [Node.js release keys](https://github.com/nodejs/release-keys)
- Chainguard's public documentation and catalog evidence for a musl runtime are inconsistent: some repository material describes a musl BusyBox tag, while the current BusyBox catalog/SBOM identifies a glibc-based image. Do not assume `cgr.dev/chainguard/busybox:latest` is a musl runtime or select an Alpine base without an independently verified publisher-signature path. [Chainguard BusyBox catalog](https://images.chainguard.dev/directory/image/busybox/overview) [BusyBox SBOM](https://images.chainguard.dev/directory/image/busybox/sbom)
- **Preferred next experiment:** use the already signature-verified, immutable Wolfi base digest used by the API candidate and obtain Node v22.23.5 from the official glibc release tarball. Verify the pinned release-keyring commit, PGP signature and archive checksum before extracting Node; build the frontend with that exact Node/npm version; copy only the built application, runtime Node binary and required runtime files into a clean final Wolfi image. The existing API base inventory already contains glibc, libgcc, libstdc++, and CA certificates, but Node's exact dynamic dependencies must be checked rather than assumed.
- Keep this as a separate diagnostic candidate until it passes: exact Node/npm version, runtime shared-library resolution, TLS, non-root UID/GID 65532, no npm/npx in final runtime, package-lock and node_modules parity, production server smoke, strict HIGH/CRITICAL scan of the exact image archive, CycloneDX SBOM from that same archive, archive/image/source receipt, exact API-image pairing, live Chromium, and the full departmental/dossier/gateway/commercial acceptance. Do not replace the existing gate before all these steps pass.
- The musl binary remains a secondary option only if a supported signed musl runtime base and all native Node dependencies can be established. The signed Wolfi/glibc route is preferred because the API's exact Wolfi base is already qualified and its package inventory includes the standard glibc runtime dependencies.
- No code, runtime pin, lockfile, scanner threshold, managed service, database, identity provider, DNS, secret, registry, or production setting was changed in this checkpoint. PR remains draft/open/unmerged; production HOLD; no staging deployment, merge, production mutation, procurement, field activation or TRL advancement.


## Candidate implementation checkpoint — 18 Dec 2026 (PR #3 head e5dff412)

A new frontend runtime candidate has been implemented on the authorized PR #3 branch. It is **not yet built or qualified**; all acceptance claims below are implementation intent until the current-head workflow passes.

- `frontend/Dockerfile.wolfi-node22`: two-stage build. Build stage uses the already pinned/signature-verified Wolfi base; runtime stage uses a separately resolved, immutable `cgr.dev/chainguard/glibc-dynamic` digest. The final image copies only the official Node executable and built application, sets UID/GID 65532, and has no global npm/npx installation. A controlled `/tmp` directory is copied in for runtime use.
- Runtime image labels bind the exact Chainguard base digest, Node.js v22.23.5 release and official Node archive SHA-256.
- `infra/qualification/build_wolfi_node22_candidate.sh` is the candidate qualification entrypoint. It resolves the runtime base to a digest; verifies its Chainguard signature, SPDX SBOM attestation and SLSA provenance attestation; scans the exact base archive with the strict HIGH/CRITICAL gate; and retains a same-archive CycloneDX SBOM and scan receipt.
- The script fetches Node.js v22.23.5 from the official release archive, pins the Node release-keys repository commit `aa9c60e03ede6da1e133786ee621a6083b3a5e71`, checks the commit's GitHub signature-verification result, verifies the signed `SHASUMS256.txt.asc` using the pinned active-key keyring, and checks the official glibc archive SHA-256 `cdeb8670a0c81f51b4dc4ac61919f9b1ad917b304bf8221eb939570663d240f8`. It then checks Node/npm versions, dynamic libraries, lockfile parity, build/runtime `node_modules` hashes, non-root runtime identity, TLS initialization and a synthetic `/forest` HTTP smoke.
- `infra/qualification/web_candidate_browser.sh` now has a `wolfi-node22` paired profile. `infra/qualification/wolfi_node22_pair_evidence.py` validates exact API/frontend image IDs, source commit, scan receipts, SBOMs, Node release evidence, base signature/attestations, browser evidence and synthetic-only authorization flags. The existing selected Wolfi API qualification job now invokes this candidate path; the separate refreshed Distroless workflow remains diagnostic.
- `frontend/.dockerignore` explicitly permits the candidate Dockerfile and the transient verified Node runtime build context. The transient extracted Node directory is removed by the qualification script's exit cleanup.

### Current verification state

- Latest native isolated runtime run `50317915279` completed successfully: all 85 acceptance steps passed, failure diagnostics were skipped, and disposable lab cleanup passed. This includes the fresh disposable live governed forest-recording acceptance. Synthetic isolated evidence only.
- Standard CI run `50317915558` passed on its source revision.
- The current-head candidate implementation has **not yet been executed by GitHub Actions**. Workflow runs observed for the prior candidate head `c811af41` were queued; they do not qualify the later glibc-dynamic implementation. No current-head pass is claimed.
- The previous refreshed Distroless route remains blocked by HIGH `CVE-2026-146838` in Debian `libc6 2.41-12+deb13u6`; it has not been suppressed or bypassed.
- Next gate is a current-head run of `wolfi-api-qualification`. It must verify the Chainguard base signature/attestations, Node release signature/checksum, base and final-image strict scans, runtime smoke, exact paired Chromium, and the full departmental/dossier/gateway acceptance. Any missing attestation, CVE, ABI mismatch, build failure or pairing mismatch is a fail-closed result.
- PR #3 remains open, draft and unmerged. Production HOLD. No Render/Vercel, DNS, secrets, DB, identity, registry, branch-protection, deployment, merge, procurement, field activation or TRL change is authorized by this candidate work.

Checkpoint: `ARANYA-2026-12-18-SIGNED-GLIBC-DYNAMIC-NODE22-CANDIDATE`


## Security hardening checkpoint — 18 Dec 2026 (PR #3)

Follow-up static review of the signed Node 22 frontend candidate found two evidence-integrity gaps. Both were corrected on the authorized PR #3 branch:

- The base-image scan archive is now exported from the resolved immutable `cgr.dev/chainguard/glibc-dynamic@sha256:...` reference, not from the mutable discovery tag. The build and scan therefore refer to the same resolved digest.
- The paired evidence validator now rejects a frontend runtime base whose declared default user is empty or root (`0`, `0:0`, or `root`). The final application image independently enforces UID/GID 65532.

Commits:
- `6b7748d122e521d464e27289e12860491eed127a` — scan exact resolved frontend base digest.
- `84b8a1e894594b8fe38b2b7f459ba6850448b5e3` — reject root-default frontend runtime base.

The four earlier workflows for candidate commit `93be2ee0bd0b54468025c8db09b4f10ea18989e6` remain queued and are not validation of the hardened head. At this checkpoint, no workflow runs had yet appeared for current head `84b8a1e894594b8fe38b2b7f459ba6850448b5e3`. No candidate build or strict scan pass is claimed.

PR #3 remains open, draft and unmerged. Production HOLD and all prior restrictions remain unchanged.

Checkpoint: `ARANYA-2026-12-18-NODE22-CANDIDATE-BASE-IDENTITY-HARDENING`


## Current-head qualification checkpoint — 19 Dec 2026 (PR #3)

Source branch: `cto/spatial-postgis-qualification`  
PR head: `162a678ea202c24464e8195e5037ae3731239b21`  
PR #3: open, draft, unmerged.  
Qualification workflow: [run 50466471288](https://github.com/vishaltradewinds/Aranya/actions/runs/50466471288)  
Native isolated runtime: [run 50466471421](https://github.com/vishaltradewinds/Aranya/actions/runs/50466471421)  
CI: [run 50466471286](https://github.com/vishaltradewinds/Aranya/actions/runs/50466471286)  
Refreshed Distroless diagnostic: [run 50466471467](https://github.com/vishaltradewinds/Aranya/actions/runs/50466471467)

### Exact-head evidence

- ARANYA CI completed successfully. Backend pytest reported **2,002 passed**; frontend CI/build passed.
- Native isolated runtime completed successfully: **89 successful steps, zero failed steps, one skipped step**. This includes synthetic PostGIS/spatial, identity lifecycle, governed forest recording, authenticated provenance recovery, reviewer-grant lifecycle, revocation, contention, rollback, browser and restore journeys. Disposable lab resources were removed.
- Mandatory `wolfi-api-qualification` completed successfully on this PR head. The exact Wolfi API scan reported zero HIGH/CRITICAL findings; native PostgreSQL/evidence and TLS/MQTT harness checks passed.
- The official Node.js v22.23.5 frontend candidate was built against the signed, immutable Chainguard `glibc-dynamic` base `cgr.dev/chainguard/glibc-dynamic@sha256:1b4cf2ab0f4b5757fa656026cc2aec75a823fd535f22aca7dc55249ffc3ed4d2`. Its exact-image strict scan reported zero HIGH/CRITICAL findings. Node release signature/checksum, runtime identity, paired Chromium and synthetic departmental/dossier/gateway acceptance passed.
- The paired evidence verifier checked the source checkout against PR head `162a678...`, verified the PR base/head relationship, and validated scan receipts, SBOMs and evidence hashes. The retained artifact is `aranya-wolfi-runtime-diagnostic`, artifact ID `17301686433`, SHA-256 `cbd6e77a3ac5ba9d8763754653be37274a46dd557066a6fbd2f6c9eae85f08ae`, retained until 26 Dec 2026. It is diagnostic evidence, not a registry image or durable image custody.

### Failures retained as diagnostics

The overall artifact dependency workflow completed successfully because the Debian baseline and exploratory package-matrix jobs are configured as non-blocking diagnostics. Their individual failures remain real and visible:

- The default Debian API image scan reported **52 HIGH findings across 16 CVE IDs**; its reduced API candidate reported **51 HIGH findings across 15 CVE IDs**. The reduced candidate build/readiness also failed.
- The default Debian frontend scan reported **22 findings (1 CRITICAL, 21 HIGH) across 10 CVE IDs**. The package-managed Trixie frontend diagnostic reported **53 findings across 17 CVE IDs**.
- Wolfi Node 22 and Node 24 package-matrix diagnostics could not resolve the exact pinned package versions from the current signed package index. The pins were not changed.
- These failures do not negate the separately mandatory, passing Wolfi API + signed official Node 22 frontend candidate. Conversely, the passing candidate does not remediate the Debian diagnostic images or prove that any managed deployment is using this pair.

### Remaining release and institutional blockers

- The selected pair is a **synthetic qualification candidate**, not a published or deployed staging pair. Registry custody, staging provisioning, migration execution in a staging environment, secret/configuration readiness, operational rehearsal and separate staging approval remain outstanding.
- Commercial identity readiness remains `HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`: one eligible administrator candidate, zero organizations with two candidates, zero current authority-pair groups, no verified independent administration and no durable token-revocation qualification.
- Statutory authority, institutional acceptance, field evidence, physical calibration/outcomes and Forest Department approval are not established by these CI results.
- The separate native isolated runtime run is a synthetic lab result only; it is not an operational field pilot.

### Decision

The current-head selected image-pair qualification gate is passed for this synthetic candidate. The broader Debian diagnostic findings remain unresolved and visible. **Do not infer staging or production readiness from this result.** No image was pushed to a registry; no staging or production service, database, DNS, secret, identity or configuration was changed; no merge, deployment, procurement, field activation or TRL advancement occurred.

Checkpoint: `ARANYA-2026-12-19-EXACT-HEAD-WOLFI-NODE22-PAIR-PASSED`


## Managed forest identity configuration increment — 21 Dec 2026

PR #3 engineering head now includes the mounted managed forest verifier. A managed forest-domain runtime (`ARANYA_ENV=staging|production`, `ARANYA_APPLICATION_DOMAIN=forest`) must be provisioned with:

- `ARANYA_FOREST_IDENTITY_ISSUER`: approved HTTPS identity issuer.
- `ARANYA_FOREST_IDENTITY_VERIFY_KEYS`: JSON map of one or two distinct key IDs to Ed25519 public-key hex values.

These are public verification keys, not signing secrets. The configuration is bounded and validated at startup. Managed forest requests are verified against the issuer/audience and current canonical forest identity epoch, receipt, binding and unrevoked proof. Missing trust material prevents managed forest startup; stale or inconsistent identity state denies authentication. Legacy HS256 fallback is not available in managed forest mode.

This is source implementation only. No trust material has been issued or installed, no Forest Department identity provider has been approved, and no staging or production configuration has been changed. A real issuer, institutionally approved key custody/rotation, live database grants/RLS, transaction-bound authorization and independent identity lifecycle acceptance remain release blockers.

Engineering commits were made on the existing PR #3 branch. No post-change validation suite was manually started; GitHub may independently schedule PR workflows in response to branch commits. The consolidated validation phase remains deferred until the engineering freeze.
