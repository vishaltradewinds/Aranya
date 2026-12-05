# Database security acceptance — I2

## Boundary
The existing native simulation uses the PostgreSQL lab owner connection.
Application-level JWT, current role and direct grants are not a substitute for
database privilege separation. The new security probe does not change the
runtime connection or install permanent policies. Do not claim production RLS,
tenant isolation against compromised API credentials, or immutable storage yet.

## Native proof
After the existing MQTT journey, run only in the explicitly disposable lab:

    docker compose -f compose.lab.yml exec -T api python -m app.db_security_probe

The probe requires PostgreSQL 16, exact lab database/session/current role, test
mode, simulation and exact migration head. It refuses existing probe identities
or policies. It adds a second synthetic tenant with the same beat identifier,
two NOLOGIN read roles and temporary RLS policies on organizations, forest
units, virtual keys, wildfire observations, signed receipts and independent
wildfire decisions. The latter two derive tenant ownership from canonical
parent records. Each restricted role must see only its expected tenant rows.
Direct SQL modification, insertion, deletion, truncation, RLS disabling and
access to grant/identity tables must fail with SQLSTATE 42501. Savepoints
distinguish expected denial from arbitrary SQL errors. The outer transaction
is rolled back, then the probe checks role/policy/tenant cleanup and the six
original receipts. A second check uses two real connections: a shared row lock
must prevent a concurrent grant update until released. The successful test
update is rolled back as well.

This proves only the proposed read-policy mechanism and row locking when the
native run succeeds. SET LOCAL ROLE is exercised from the privileged lab
session; it does not establish unprivileged login isolation or trusted role
switching in the live API. It does not test per-set read RLS or every table.

## Required runtime architecture
1. Freeze the migration baseline and inventory every SQL read/write/lock path.
2. Separate no-login schema ownership, migration operator and restricted API
   login roles. Startup must fail for runtime roles with ownership, superuser,
   BYPASSRLS or unauthorized DDL/role privileges.
3. Establish trusted request identity binding within each DB transaction.
   A caller-writable custom GUC alone is not an independent authorization
   boundary. Evaluate scoped database identities or a narrowly audited trusted
   mediation layer. Never trust an org identifier from the client as authority.
4. Implement policies for both read and write (USING and WITH CHECK) across
   direct and indirect ownership. Preserve existing explicit unit/set/action
   permissions; do not substitute tenant isolation for departmental RBAC.
5. Reconcile PostgreSQL row-lock privilege requirements: FOR SHARE requires
   UPDATE privilege on at least one column of locked tables. Do not grant
   unrestricted writes to authorization records just to make locks work.
   Evaluate narrowly scoped lock helpers and verified privilege boundaries.
6. Consolidate signed receipt finalization before enforcing append-only guards:
   the current ingestion transaction inserts a receipt then links its
   observation by UPDATE. Preserve atomic creation and concurrent replay
   semantics. Separate credential revocation and independently recorded review
   decisions from evidence mutation. Design and test immutable history and
   authorized correction records before restricting DML.
7. Run actual restricted-role HTTP integration, two-tenant and cross-set
   negatives, stale/revoked permission races, pool/session context reset,
   direct SQL privilege tests, backup/restore and populated migration replay.
   Keep the native MQTT and browser gates mandatory.

No managed database changes or production deployment are authorized by this
document or by success of the rollback-only probe.

## I3 — additive evidence guards
Migration 0013 adds update/delete guards on six canonical tables and PostgreSQL
TRUNCATE guards. Observations and terminal wildfire/dossier decisions are
append-only under ordinary DML; signed receipt bytes, signature, digest,
reception time and identity cannot be updated. A single null-to-observation
link is allowed only for the canonical signed event identity and matching
organization, unit and submitter. A dossier may acquire its first review
request timestamp; device key bindings cannot be rewritten but active state
can change. SQLite supports update/delete triggers for isolated development
tests, not PostgreSQL-equivalent privileged security.

This is a narrow integrity layer, not a trusted insertion/authorization
boundary: it does not cryptographically verify SQL inserts, prove that receipt
linkage occurs in its original transaction, prevent a privileged owner from
disabling triggers, or prevent arbitrary key active-state changes by a
privileged SQL writer. SQLite replacement statements and connections with
different trigger settings are outside the tested guarantee. Provisioning
decision records, correction workflows, permanent runtime RLS, migration
owner separation and backup/restore remain separate gates. The new native
probe requires the guard migration and rolls back its test changes; native
MQTT acceptance must still pass with all guards installed.

## I4 — actual restricted login read-path acceptance
The native CI harness creates two ephemeral LOGIN roles with no ownership,
superuser, BYPASSRLS or role/database creation privileges. Static tenant
policies use the role rather than caller-writable session variables. The
second fixture duplicates the first beat and set identifiers in a different
tenant; the ten-table SELECT allowlist excludes legacy business tables.
Each role authenticates directly through a separate NullPool engine (no
SET ROLE from the owner connection). The same four existing read router
factories are mounted in a temporary in-process FastAPI test application:
context, ASU inventory, equipment workspace and device reception. Native SQL
tests require denial of writes, truncation, DDL and role escalation.
The harness removes its policies, roles and second tenant after the test.
This requires a disposable owner-managed database and must not run on a
managed or production database; an interrupted CI job discards the lab.

This is a read-path experiment, not a changed credential for the running API.
The restricted roles can directly read their tenant's allowed tables, not
just the user's assigned sets; application RBAC remains necessary.
Locking/write routes (including measurement and spatial assessment) and the
full legacy application are intentionally excluded. A future runtime design
must resolve write/lock privileges and trusted identity binding without
granting role escalation or unrestricted grant writes. Native CI success is
required to claim actual restricted login acceptance.

## I4b — restricted dossier write profile
The complementary `app.restricted_runtime_probe` runs after the two-read-login
probe has cleaned up. It creates a distinct synthetic tenant, two synthetic
departmental identities and a non-owner login with tenant-specific SELECT,
INSERT and narrow UPDATE policies on eight tables. Six authorization tables
receive a constrained false-only lock marker for PostgreSQL row-lock privilege;
the runtime login cannot modify actual authority columns. Only the dossier
request timestamp can be updated by this login on the dossier record.
The real context and dossier routers are exercised through ASGI with a separate
database login: create, identical replay, review request, independent review,
wrong-tenant denial and field-review denial. The SQL probe also checks role
escalation, unauthorized DDL, grant changes and cross-tenant insertion.

This is a one-shot disposable lab profile, not a migration or the live server
database role. The synthetic write fixture and policies persist until the
disposable CI database/volume is destroyed; evidence guards are not disabled
to remove them. The owner-connected lab API continues to bypass these
temporary policies. The login still has tenant-wide insert permissions on
the two dossier tables; unit/action authority and reviewer independence
remain application-enforced, so compromised credentials are not equivalent
to a fully mediated write boundary. The test-only lock markers are not a
production schema decision. Native success is required before claiming this
write path works. The permanent role and per-action transaction design
remains a release gate.

## I5 — disposable backup/restore acceptance
The recovery script runs in the local PostgreSQL container after the read-login
probe has cleaned up and before the restricted dossier fixture is installed.
It requires the exact lab database, owner identity, PostgreSQL 16, migration
0013 and expected synthetic fixture counts. It refuses a preexisting restore
database. A private custom-format logical dump is restored into a distinct
temporary database using a single transaction and exit-on-error.
Ordered SHA-256 data manifests on 22 named tables compare source and restored
rows. Native PostGIS containment and all twelve evidence guard triggers must
survive; protected receipt update and truncation must fail after restoration.
The original source manifests must remain unchanged. The temporary dump and
restore database are removed on completion or ordinary errors.

This bounded fixture test is not a production backup policy: ownership and
ACLs are deliberately omitted from the restore, and the test does not cover
point-in-time recovery, off-site encrypted backup storage, credential recovery,
concurrent writes, actual disaster recovery objectives, or a large dataset.
Native CI must pass before claiming successful restoration.


## I6 — production qualification gate, 4 December 2026

Verified integrated simulation baseline: [af7cf71](https://github.com/vishaltradewinds/Aranya/commit/af7cf7176aa59ca34df5627ea4eb9775597dffc8), [CI](https://github.com/vishaltradewinds/Aranya/actions/runs/47292123374) 1,020 passed (one warning), frontend passed; [native acceptance](https://github.com/vishaltradewinds/Aranya/actions/runs/47292123384) complete including restricted logins, task contention, 30 scoped restore manifests, 22 protected triggers and browser workflows. The old I5 counts describe an earlier revision, not the current inventory. Current migration head: 0018_advisory_tasks.

Production remains blocked. `load_runtime` validates configuration, not release authority. `require_release_authority` now refuses production application construction, startup and readiness. There is no environment-variable override. Removal requires a reviewed change with independent release evidence. Development, test and staging qualification remain available under their existing configuration rules; staging is not a production surrogate and the integrated lab is explicitly test-only.

| Qualification item | Observed boundary / required work |
|---|---|
| Application routing | main.py mounts legacy commercial routers and lot/audit endpoints as well as the forest context/observation routes; the complete forest workflow is currently simulation-only. Explicit deployment-domain separation and negative route inventory tests are required. Do not expose the combined application as an authorized Forest Department production service. |
| Commercial authorization | get_lot and get_audit in main.py use role permission checks but do not themselves demonstrate entity/tenant ownership enforcement. Other commercial read/write paths require a full separate authorization audit; keep them outside departmental deployment. |
| Database identity | schema_readiness.check_runtime_role checks login, flags, memberships, DDL and ownership. It does not establish a table/column privilege allowlist, tenant RLS, policy correctness or trusted actor binding. Do not infer those properties from startup success. |
| Scoped reads | Native direct-login prototypes demonstrate restricted access, but the full API remains owner-connected in the disposable lab. Qualify a dedicated department-only read profile with exact actor/unit/set scope and direct SQL negative checks. |
| Writes and locks | Dossier, signed measurement, observation, gateway and advisory mediation have separate disposable probes. Establish permanent non-owner profile(s), source-attestation rules, explicit row-lock privileges, independent verification and revocation race acceptance before any deployment. |
| Transport and secrets | Managed settings require explicit PostgreSQL and HTTPS web origins but do not enforce verified database TLS or certificate identity. Qualify TLS trust roots, secret rotation, log redaction, ingress and egress; no production credential is available or requested here. |
| Recovery | Native logical restore passed, omitting ACL/ownership. Qualify restoration of roles/policies, encrypted backups, RPO/RTO and recovery from compromised credentials on disposable infrastructure. |
| Container and dependencies | Current Dockerfile does not specify a non-root runtime user or immutable image digest; qualify non-root execution, filesystem boundaries, SBOM, vulnerability and dependency review before release. |

Acceptance order: (1) explicit departmental route boundary and tested deny-by-default profile, (2) native non-owner actor-scoped read/write/lock profiles and current grants, (3) managed TLS, container and recovery qualification, (4) independent security/privacy/accessibility and statutory review with scientific/physical validation as applicable, (5) authorized release. Do not convert laboratory passes into production evidence. No live database, credentials, spending or deployment touched.


## I7 — isolated runtime acceptance and transport/container increment

Verified same-head baseline [87345767](https://github.com/vishaltradewinds/Aranya/commit/87345767ef98b6f02c9a4c41b10cc357a0679805): [CI](https://github.com/vishaltradewinds/Aranya/actions/runs/47294476178) 1,026 passed, one warning; frontend passed; [native acceptance](https://github.com/vishaltradewinds/Aranya/actions/runs/47294476152) complete. Read qualification: 38 restricted SQL checks, 56 router checks and four profile denials. Dossier qualification: 52 actor API checks, 21 actor login checks and 12 concurrent revocation checks. These are synthetic scoped proofs, not permanent production grants or general runtime qualification.

Managed URL configuration now requires an explicit named PostgreSQL endpoint, credentials, `sslmode=verify-full`, an absolute approved CA file path, `gssencmode=disable` and bounded `connect_timeout` of 3, 5 or 10 seconds. Other URL query options are denied. Example (illustrative only, no credential):

    postgresql+psycopg://<login>:<secret>@<db-host>/<database>?sslmode=verify-full&sslrootcert=/run/secrets/db-ca.pem&gssencmode=disable&connect_timeout=5

The file must be provisioned by the authorized operator and readable by the runtime user; the gate does not establish that the CA, host, server or credentials are approved. See PostgreSQL 16 libpq SSL documentation (https://www.postgresql.org/docs/16/libpq-ssl.html). Live database TLS, wrong-host/CA rejection, server TLS policy, environment and filesystem trust, certificate rotation and migration-tool transport qualification remain separate acceptance tasks. The existing isolated lab intentionally uses its own local test connection, not the managed URL profile.

The API image defaults to numeric UID/GID 10001. Application files and packages remain root-owned. The frontend lab image already uses a non-root user. Native CI checks the API UID/GID and code-directory writability and the frontend UID. Root is explicitly retained only for disposable CI package setup and the local broker fixture that changes ownership of private temporary files; these commands are not production runtime behavior. If using the image in development with SQLite, supply an explicit writable database path outside the source tree, for example a private mounted data directory owned by UID 10001; default relative SQLite is not suitable for the non-root image. Managed PostgreSQL migrations continue to use their separately authorized database identity; non-root OS execution alone does not establish database least privilege.

Latest configuration tests and non-root integrated native run are required before claims of success for this increment. Production HOLD, independent security, scientific/field and governmental approval gates remain in force.


## I8 — image qualification reconciliation (4 December 2026)

Same-head baseline f216456: [CI](https://github.com/vishaltradewinds/Aranya/actions/runs/47301554659) 1,038 passed, one warning, frontend success. [Image qualification](https://github.com/vishaltradewinds/Aranya/actions/runs/47301554718) dependency drift, installed Python/npm vulnerability checks, OS inventory, SBOM generation, and retained checksums passed; strict original-image and candidate image vulnerability gates failed. Artifact 15825585155 was downloaded and all listed SHA-256 checksums independently verified.

| Image / artifact | HIGH | CRITICAL | Interpretation |
|---|---:|---:|---|
| Current backend | 48 | 0 | 47 OS package findings without reported fixes; one disputed setuptools 70.3.0 finding (CVE-2025-47273) |
| Current frontend | 16 | 1 | 17 OS package findings without reported vendor fixes |
| Isolated distroless frontend | 2 | 0 | Two libssl3t64 findings with reported fix 3.5.10-1~deb13u1 |

These counts are package/finding instances, not distinct CVEs. Current image CycloneDX component counts: backend 162; frontend 134. Actual backend filesystem search and importlib.metadata report only setuptools 84.2.1 at /usr/local/lib/python3.11/site-packages. Trivy's image SBOM lists both 70.3.0 (no FilePath) and 84.2.1 (explicit METADATA path); image scan warns about third-party SBOM accuracy. This discrepancy is not resolved by the filesystem evidence alone. Retain original scan and require a separate merged-filesystem diagnostic scan, comparing exact CVE/package/version tuples. Do not exempt, suppress, or replace the required original scan.

The isolated candidate is Node v22.23.5, UID 65532, distroless Node 22 Debian 13 base digest sha256:c73ddeb03e1dc2d579aa111c83d6699c6b8b487e35c0c631d4a3a20229fc25ee. Offline synthetic /forest smoke passed; no complete browser/API integration on candidate. Candidate scan is not clean. Prefer an upstream rebuilt base with the vendor-patched OpenSSL package; do not falsify package metadata or substitute unverified copied libraries. Requalify the complete runtime and exact image, including TLS, browser, recovery, application inventories and scanner evidence, before promotion. Candidate remains outside the existing lab runtime. No production resources touched. Current production HOLD is mandatory.


## I9 — hash-locked and reduced-runtime qualification (4 December 2026)

The 42 Linux x86-64 CPython 3.11 wheel hashes and npm lock containing 72 dependency entries are committed; the runtime builds enforce hash-checked wheel installation and npm ci. Both built dependency inventories and exact lock reconciliation passed. Test-only dependencies remain separate and not fully hash-locked. OS packages are not fully pinned, so byte-identical image reproducibility is not established.

Verified reference head `6ba1abdcd01c500325bee230cdc7b292a257c763`: [CI](https://github.com/vishaltradewinds/Aranya/actions/runs/47307425674) 1,038 passed, one warning, frontend success; [native](https://github.com/vishaltradewinds/Aranya/actions/runs/47307425907) complete success. All three reduced-backend native steps passed, including eight owner-fixture read comparisons, 48 restricted read HTTP checks and 39 actor-bound dossier HTTP checks. Separate field/reviewer containers receive scoped temporary database login credentials; they use a shared disposable JWT signing secret. Production credential issuance, segregation of signing authority, full restricted write profile catalogue validation, managed TLS deployment, revocation across long-lived connections and production RLS installation are NOT qualified by this test.

The reduced backend removes pip, setuptools, wheel and ensurepip; it passed non-root read-only startup, application inventory comparison and restricted native HTTP tests. The earlier [candidate comparison](https://github.com/vishaltradewinds/Aranya/actions/runs/47305008609) recorded 47 HIGH backend candidate findings versus 121 HIGH/CRITICAL on the Debian 12 distroless Python alternative. The latter is rejected and retired from recurring CI. The reduced frontend has two outstanding HIGH OpenSSL findings in the prior retained comparison; no full integrated frontend candidate acceptance. These historical finding counts are not a fresh claim for a later image or scanner database. The [current strict security gate](https://github.com/vishaltradewinds/Aranya/actions/runs/47307425854) failed both original-image and candidate scans. No finding is suppressed.

Decision: preserve tested lab configuration; keep candidates isolated; prioritize supported patched upstream bases or reviewed remediation, rather than repeated arbitrary base changes. Require fresh image-specific security evidence, independent release authority, signed provenance, permanent least-privilege and field/statutory qualification before any production use. No production changes or new approval.


## I10 — synthetic signing authority and restart-based key lifecycle (4 December 2026)

Verified engineering head `94c7778527bbb7c5a7f5dc0687dd1fdefa77ceeb`: [CI](https://github.com/vishaltradewinds/Aranya/actions/runs/47312326207) 1,094 passed, one warning, frontend success. [Native acceptance](https://github.com/vishaltradewinds/Aranya/actions/runs/47312326212) completed successfully. Reduced-runtime native logs establish 8 owner-fixture read parity checks, 48 restricted read HTTP checks, 14 read token rejections, 12 read key lifecycle HTTP checks, and 53 actor-bound dossier checks including 14 token rejections (135 total without double counting). Existing complete native suite passed.

The restricted read and dossier qualification processes now receive distinct synthetic audience-bound Ed25519 verification keys, never the signing private keys or symmetric JWT secret. Separate offline issuers create disposable signed tokens. The verifier rejects conflicting profiles, absent keys, symmetric fallback, unexpected headers, wrong issuer/audience/signature and invalid token lifetime. Trust configuration admits at most two named distinct public keys. Restarted read containers demonstrate initial acceptance of the original key only, overlap of two authorized keys, and rejection of the retired key after replacement. The process-level rollover tests cover both audiences; native HTTP rollover was exercised only for the read profile. This supersedes the shared signing-secret limitation for these specific reduced qualification surfaces in I9, not the general lab or managed runtime. No production issuer, protected trust configuration service, distributed immediate revocation, permanent role installation, or credential lifecycle authorization is qualified.

[Security run](https://github.com/vishaltradewinds/Aranya/actions/runs/47312326186) still fails strict original and reduced candidate image scans. New reporting-only workflow change `b6406857fb38949b7ef9636c006f78cd7e8d25f5` retains current per-image vulnerability inventories and fix status and emits bounded console evidence; its fresh run is pending. No threshold relaxation or finding suppression. Production HOLD, existing independent review and statutory gates unchanged.


## I11 — frontend candidate payload integrity gate (4 December 2026)

Baseline `1b73f2560474c06ac267e82c54322539ecd7b1f3`: [CI](https://github.com/vishaltradewinds/Aranya/actions/runs/47365355593) 1,207 passed, one warning; [native lab](https://github.com/vishaltradewinds/Aranya/actions/runs/47365355658) passed through migration 0023. [Security workflow](https://github.com/vishaltradewinds/Aranya/actions/runs/47365355597) remains failed: original API 48 HIGH (47 without reported fixes), original web 16 HIGH and 1 CRITICAL, reduced API 47 HIGH (all without reported fixes), unpatched reduced web 2 HIGH. The authenticated Debian OpenSSL overlay diagnostic passed strict scan and verified 10 package payload files. This is not complete integrated frontend qualification.

This increment requires the exported candidate's non-package payload inventory to match the unpatched candidate by path, type, SHA-256 of regular file contents, owner/group, mode and link target; directory metadata and timestamps are not attested. Seven targeted fixture tests cover permitted package replacement and rejection of changed bytes, ownership, link, extra, missing and duplicate paths. The existing workflow now includes the patched frontend scan in the required retained summary. Fresh execution is required; no new clean-scan or runtime claim until verified. No findings are suppressed; no promotion, merge, field activation or production release. Next: exact patched frontend integrated browser/API acceptance, supported backend OS remediation, independent provenance and remaining release controls.


## I12 — patched frontend integrated qualification increment (4 December 2026)

Adds a conditional diagnostic acceptance step only after the authenticated OpenSSL candidate passes the strict scanner and payload verification. Uses the exact local candidate image ID from that step, the existing API qualification image, disposable PostgreSQL/PostGIS migrations, existing synthetic lab_demo fixture, loopback-only browser access and fresh masked credentials. Reuses departmental Chromium test helpers for wrong-jurisdiction denial, authorized field connection, permission boundaries, historical measurement display and disconnect/storage cleanup. Records browser evidence and image identity in the existing artifact. No replacement of original scans, no deployment, no new production authority. Targeted field-read journey only; complete gateway and incident workflow parity, production TLS, independent security review and supported backend OS remediation remain pending. New workflow execution not yet verified.


## I13 — supported backend package remediation discovery (4 December 2026)

The reduced API's earlier retained scan contains 47 HIGH OS finding instances without a scanner-reported fix. Rather than arbitrary base-image swaps or suppressions, the new diagnostic reconciles each current Debian finding against the exact installed package version and authenticated APT candidate in the disposable qualified API image. Records separate no candidate, no newer version, newer version with unverified fix, below reported fix and reported fix available pending rescan. Deduplicates findings and caches package queries; fails on malformed, contradictory or mismatched evidence. Ten synthetic tests added; fresh execution pending. No package installed, CVE resolved, base changed or release authorized by this step. Preserve strict scans and existing candidate/lab workflows. A newer version alone is not sufficient; any supported patch must undergo exact artifact re-scan and full native acceptance.


## I15 — patched frontend role and revocation browser qualification (4 December 2026)

I12 exact-image targeted field browser test passed in [artifact workflow 47372442107](https://github.com/vishaltradewinds/Aranya/actions/runs/47372442107) at f467017f: jurisdiction denial, authorized field connection, sensor measurement and session cleanup. The same run verified 13,071 unchanged non-package payloads, ten package payload files and zero HIGH/CRITICAL findings in the patched diagnostic image. Overall strict security gate remains failed. [Native lab](https://github.com/vishaltradewinds/Aranya/actions/runs/47372442087) passed at that head. I13 [CI](https://github.com/vishaltradewinds/Aranya/actions/runs/47372705318) 1,207 passed, one warning; [native](https://github.com/vishaltradewinds/Aranya/actions/runs/47372705336) passed. I13 authenticated Debian reconciliation step succeeded; its final evidence inventory is not yet retrieved.

I15 extends the existing patched candidate browser test using already established native test selectors and the same disposable three-actor fixture. Tests field actor selecting reviewer view without gaining authority, authorized reviewer spatial evidence, IT denial of ungranted lifecycle access, IT's authorized synthetic device revocation and historical measurement visibility afterward, with disconnect and credential storage checks. Fresh execution required. This does not establish complete gateway/incident workflow parity, operational authority or production readiness. No image promotion, change to strict scans, deployment or production database access.


## I16 — same-head qualification reconciliation (5 December 2026)

Verified reference `bd812e499207a1106a6f603310725c94ee254fc7`. [CI 47373544477](https://github.com/vishaltradewinds/Aranya/actions/runs/47373544477) completed successfully: 1,207 backend tests passed, one warning; frontend build passed. [Native lab 47373544467](https://github.com/vishaltradewinds/Aranya/actions/runs/47373544467) completed successfully, including PostgreSQL/PostGIS, TLS, restricted DB roles, telemetry, evidence integrity, advisory tasks, departmental/gateway browser, backup/restore and disposable cleanup. Synthetic laboratory only.

[Artifact security 47373544775](https://github.com/vishaltradewinds/Aranya/actions/runs/47373544775), job 145182535728, remains failed. Exact run scan summaries: original API 48 HIGH (47 without reported fix), original web 16 HIGH and 1 CRITICAL (all without reported fix), reduced API 47 HIGH across 11 distinct vulnerability IDs (all without reported fix), unpatched reduced web 2 HIGH with reported fixes, patched frontend diagnostic 0 HIGH/CRITICAL. Authenticated Debian package reconciliation recorded all 47 reduced API finding instances as NO_NEWER_APT_CANDIDATE. No available newer authenticated APT candidate was found in that run; this is not proof that no supported fix can exist later or in another distribution. No backend package changed and no CVE resolution asserted.

The patched frontend diagnostic verified 10 OpenSSL package payload files at 3.5.10-1~deb13u1, 13,071 unchanged non-package payloads, strict scan success and exact-candidate Chromium acceptance (field/reviewer/IT, denial, revocation, historical evidence and cleanup). I15 targeted acceptance is therefore closed at the reference head. This is not a promoted image, comprehensive production integration or certification.

CTO decision: keep current tested reference and strict release gate. Do not repeat an unchanged APT upgrade or strip package inventory to obtain a clean report. Next engineering increment: qualify a supported alternative backend runtime in disposable CI only, preserving hash-locked Python dependencies, application ABI, non-root execution, complete OS/SBOM inventory and independent scan; reject unsupported candidates or dependency drift and require same-candidate native PostgreSQL/PostGIS, TLS, restricted role, verifier, MQTT, browser and recovery parity before considering adoption. Candidate selection requires evidence of maintained OS/security support and compatible packages. If no qualified alternative is available, keep the security blocker open while progressing independent production identity and verifier administration controls in the existing design. No new branch, release promotion, production role installation, field activation, purchase, deployment, statutory claim, or TRL upgrade.

This register-only commit does not change application code or establish fresh test results for its own head; evidence above is pinned to the tested reference.
