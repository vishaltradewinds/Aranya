# ARANYA Production Execution

Version 2.0 | 5 December 2026 | Subordinate to [canonical architecture](ARCHITECTURE.md). No release authority.

## Single product, independent acceptance tracks

Departmental: observation → evidence → independently verified candidate → authorized simulated lifecycle → closure → recovery. At revision 25facff887a84a39e8993dcda66e308fd159cff3, [candidate job](https://github.com/vishaltradewinds/Aranya/actions/runs/47497891906/job/145605043478) passed extended departmental, restricted dossier (53 HTTP checks), gateway browser, TLS MQTT and strict candidate scans. [Original artifact workflow](https://github.com/vishaltradewinds/Aranya/actions/runs/47497891906) still failed; no production approval. TestClient-only probes are separate fixture evidence.

Economy: ordinary phone → voice/text/photo → intent → journey → next question → network match → evidence → workflow → legitimate outcome/value/settlement. Existing API and mobile entry foundations remain; commercial AI requires an active authorized account, sign-in/offline replay and complete tenant/object authorization remain unfinished.

## Consolidation gates

- Neutral product entry and clear domain contracts; no shared authorization by UI selection.
- Reconcile legacy root migration and duplicate ORM declarations without rewriting historical revisions or deleting unreviewed data.
- Domain-specific deployment profiles, current membership and object authorization, negative cross-domain tests for APIs/evidence/search/export/tasks/agent tools; no production dual-use trust boundary.
- Authorized identity lifecycle, role and database privilege qualification, protected object storage, audit/retention, scientific and privacy/security/accessibility review.
- Prove genuine authenticated offline synchronization and local-language workflows; distinguish browser intent capture from delivered work.
- Separate institutional pilot discovery (MP reserve candidates) from economy pilot (Jabalpur); no live participant onboarding, official integration, purchase, deployment or release without approvals.

Shared engineering may progress through synthetic evidence under SHAKTI. Production HOLD remains mandatory.

## PC-02.9E — Frontend build profile separation (6 December 2026 IST)

The existing forest and economy workspaces are synthetic and use four API-origin call sites with localhost fallback; economy identity-provider and reviewer-grant controls are lab-only. Backend managed profiles require explicit domain and HTTPS/TLS; production startup is independently blocked by require_release_authority. Do not infer a production UI from passing laboratory tests.

Introduce an explicit prebuild profile contract (lab/staging/production) and guard direct Next production-build invocation when using the repository Next config. The existing lab Docker recipe and CI explicitly select lab; localhost fallback and synthetic credential qualification remain confined to that profile. Managed preflight requires an explicit single domain, bare non-loopback HTTPS origin and disabled credential lab; both staging and production builds fail closed pending domain-specific UI, backend authorization, independent provider and operational qualification. No production endpoint selected, no managed Dockerfile/deployment, no runtime authorization bypass, no changes to the existing four request paths. This is a build-time guard, not a security boundary against a modified source tree or direct bypass of build tooling. Regression inventory: 13 Node tests; execution pending. Local npm build now requires ARANYA_WEB_PROFILE=lab. Existing dev server remains development tooling. A5/A6 open.

### PC-02.9F — Build context reconciliation

Actual native job https://github.com/vishaltradewinds/Aranya/actions/runs/47673877236/job/146159055560 and default artifact job https://github.com/vishaltradewinds/Aranya/actions/runs/47673877417/job/146159056052 failed during image build because the strict frontend Docker context omitted scripts. Reconcile the context and COPY instructions with the two explicit build-profile modules and Next configuration; retain all credential exclusions and avoid wildcard script inclusion. Add a fourteenth build-profile contract regression checking these declarations. Docker execution is still required to validate the correction. Existing backend route-profile tests already exercise forest/economy/combined_lab route registration and cross-domain HTTP 404s in fresh synthetic processes; avoid creating a duplicate domain router. Current production identity and database isolation remain unqualified. The production startup gate remains unchanged. Prioritize actual build remediation before additional authorization changes.

### PC-02.9H — Managed session verification contract

Add unmounted verification-only contract in backend/app/managed_identity_token.py. Reuse Ed25519 public key parsing, existing role vocabulary and Principal. Explicit immutable public-key snapshot (one or two distinct named keys), HTTPS issuer, distinct domain audience, exact claims including domain and epoch, 300-second maximum token life, no remote key retrieval or HMAC fallback. A trusted current-account resolver must match user, organization, role, domain, active state and current epoch before a principal is returned; missing/changed membership denies. The resolver is not implemented here for production. Forest epoch storage, authoritative external issuer binding, persistent lifecycle/revocation, atomic transaction rechecks, independent provisioning/rotation, and managed API integration remain open. No private issuer key, sign-in endpoint, managed route mounting, production gate change or real provider configured. Synthetic unit qualification pending. Do not treat pre-request resolution as transaction authorization.

### PC-02.9I — Canonical current-account resolution

Reuse existing commercial identity epoch, immutable invitation/binding/execution receipt and current enrollment proof tables. Introduce an unmounted read-only resolver for exact active economy account, COMMERCIAL organization, current epoch and matching invitation/receipt/proof (nonrevoked, currently valid). Changed role, org, proof or epoch fails closed. Do not provision administrator accounts or assume legacy membership is sufficient. No SQL grants, new table, write API or automatic backfill. Forest managed resolution explicitly returns no identity; current forest unit grants are jurisdiction authorization, not a session epoch or issuer binding. Do not repurpose commercial epoch tables for forest. Proposed forest persistence must first establish independent authority for enrollment, revocation, epoch advancement and immutable receipts, then additive migration and native migration/catalog/recovery qualification. No forest schema change in this batch. Fourteen synthetic SQLite resolver tests added; actual schema parity, PostgreSQL locking/concurrency, issuer subject mapping, production privileges and human authorization remain open. Read-only pre-request resolution is not transaction-bound revocation. Production HOLD.

## Resume checkpoint — PC-02.9I (6 December 2026, 22:12 IST)

Resume command: **Resume ARANYA from PC-02.9I.** Next proposed batch PC-02.9J: departmental identity lifecycle, statutory enrollment authority and persistent forest session revocation. First inspect latest branch/CI and diagnose actual failures; no redundant engineering or parallel repositories.

Pinned engineering head before this documentation-only checkpoint: `e669f3c10bb8b4cf8dcaec9f4d0590b0aa826c66` on `cto/forest-conservation-reconciliation`. Main remains `82dd8945899a9303fa74fba25f9956471a898a06`; draft PR #2, no merge authorization. Branch protection not independently confirmed. Earlier verified engineering baseline `c31b9037547551f6791eafcefa72253616649e7d` had complete native and alternative image qualification; actual PR merge checkout `6ba09dfe60db56d2168738d5c0daee1a56d53123` had identical source tree. See COMMERCIAL_AUTHORIZATION.md PC-02.9 through 02.9C for evidence hashes, original artifact IDs, image custody limitations and adoption gates. Do not transfer acceptance claims to later commits.

Latest observed status at checkpoint:
- https://github.com/vishaltradewinds/Aranya/actions/runs/47674562424 — frontend passed; backend pytest running, new 14 resolver cases not yet confirmed.
- https://github.com/vishaltradewinds/Aranya/actions/runs/47674562368 — native migration/integration running.
- https://github.com/vishaltradewinds/Aranya/actions/runs/47674562430 — default and alternative artifact jobs running.
- Prior managed-token CI https://github.com/vishaltradewinds/Aranya/actions/runs/47674331317 passed; corrected frontend Docker baseline CI https://github.com/vishaltradewinds/Aranya/actions/runs/47674044380 passed. Prior default artifact job 146159570425 failed its three vulnerability gates; alternative job 146159570617 still running at checkpoint.

Resume sequence:
1. Verify exact-head CI, native lab, strict alternative artifact qualification, and actual logs for any failure. Check source checkout/tree identity rather than assuming branch SHA equals PR checkout.
2. Audit forest statutory authority, existing forest roles/context grants and current user/organization data model. Define independent enrollment and revocation authority; distinguish jurisdiction grant from session epoch. Do not repurpose commercial identity tables for forest.
3. Design additive forest persistence with immutable enrollment/revocation receipts, explicit trusted issuer-subject binding, epoch advancement, dual-control governance, no backfill or implicit administrator bootstrap; qualify migrations, ORM/catalog parity, recovery and restricted role privileges before mounting any route.
4. Reuse current commercial resolver and verifier; qualify actual PostgreSQL resolution and transaction-bound rechecks, no stale authority or legacy token fallback in a future managed profile. Current unmounted resolver denies forest managed sessions.
5. Continue A2–A8 release gates. Lab image export and separate clean-load workflows exist but manual retention/restore not executed; no unapproved storage costs. Current frontend managed builds and backend production startup remain blocked. No real identity provider, production credentials, registry publication, deployment or statutory pilot permission.

Production HOLD. No new branch, merge, deletion, registry publication, production DB access or deployment. Preserve existing evidence and prioritize verification before further code.
