# ARANYA controlled staging deployment architecture

Status: **design and acceptance contract only**. This document does not authorize a staging deployment, registry publication, provider change, migration, production change, or release.

## 1. Decision

The next target is an isolated, synthetic-data staging environment built from the exact API + frontend image pair that passed the dedicated qualification workflow:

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
- The complete default artifact-security workflow has historical failed Debian diagnostic results; the selected Wolfi API + Distroless pair is a separately qualified candidate and must not be represented as a blanket production security-gate pass.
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
