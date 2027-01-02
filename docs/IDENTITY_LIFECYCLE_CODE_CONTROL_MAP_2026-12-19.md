# ARANYA identity lifecycle code-to-control map

Status: **source-level engineering map and synthetic test plan**. This is not an identity authority register, a production authorization, or evidence that the Forest Department has enrolled administrators.

Record date: 19 December 2026  
Branch: `cto/spatial-postgis-qualification`

## 1. Scope and evidence boundary

The repository contains separate forest-domain and commercial-domain identity lifecycle work. They must not be collapsed into one authority domain.

The current forest implementation is explicitly a synthetic reference/lab design:
- `forest_identity_lifecycle.plan()` is a pure policy planner. It requires `synthetic=True` and returns `execution_authorized=False`, `statutory_authority_verified=False`, `grants_changed=False`, and `token_issued=False`.
- `forest_identity_dual_session.review()` validates two current managed sessions, rechecks them, and invokes the pure planner. It explicitly returns `persisted_approval_authenticated=False`, `transaction_bound=False`, and `production_authorized=False`.
- `forest_identity_executor_lab.execute()` is constrained to the integrated disposable test lab, PostgreSQL, and a caller-owned transaction.
- `forest_identity_admin_lab` is an isolated fixture API and is not mounted in the main application.
- `managed_identity_token.verify_session()` checks the signed managed-token claims against a currently resolved active identity and matching epoch. This is not proof that a durable approval record has been authenticated or that a session is revoked in every deployed service.

Accordingly, these modules demonstrate bounded synthetic behaviour; they do not establish a production lifecycle executor or real departmental identity authority.

## 2. Eight control domains mapped to code

| Control domain | Current code surface | Existing evidence / test surface | Remaining qualification |
|---|---|---|---|
| 1. Identity enrollment / invitation | `forest_identity_lifecycle.Action.ENROLL`; `forest_identity_executor_lab`; commercial counterpart `commercial_identity_lifecycle.Action.INVITE` | `test_forest_identity_lifecycle.py`; commercial lifecycle tests; native disposable forest acceptance | Institution-owned identity proofing, binding provenance, and approved canonical write path |
| 2. Activation / reactivation | Forest `Action.REACTIVATE`; commercial `Action.ACTIVATE`; target epoch and active-state checks | Forest lifecycle and dual-session tests; commercial lifecycle tests | Live policy owner, atomic lifecycle mediation, and real account lifecycle evidence |
| 3. Revocation / suspension | Forest `Action.REVOKE`; `forest_identity_write_lab`; commercial lifecycle version transition | Forest lifecycle, execution and native database acceptance; managed token tests | Durable revocation propagation to all sessions, caches, workers and relying services; measured revocation latency |
| 4. Authority delegation and scope | Forest `Delegation` checks in `forest_identity_lifecycle.plan()`; commercial `AuthoritySnapshot`; readiness inventory | Forest lifecycle denial matrix; commercial lifecycle and readiness tests | Real appointment/delegation evidence, validity, scope, independent verification and periodic recertification |
| 5. Independent two-person approval | Forest `Approval`, `forest_identity_dual_session.review()`, isolated admin request/approve handlers | `test_forest_identity_dual_session.py`; new `test_forest_identity_dual_session_controls.py`; live synthetic admin browser acceptance | Authenticate persisted approval against canonical storage in one locked transaction; prevent requester self-approval; prove two independently enrolled humans |
| 6. Session and token lifecycle | `managed_identity_token.verify_session()`; `auth.py` domain separation | `test_managed_identity_token.py`; forest dual-session tests | Production issuer/key governance, rotation/revocation operations, session invalidation across all services, and operational recovery |
| 7. Canonical persistence and atomic execution | Forest request/approval/receipt/epoch/binding/proof tables; `forest_identity_executor_lab.execute()`; commercial canonical tables | Alembic identity migrations; native PostgreSQL contention, recovery, and recording acceptance | A supported, mounted, policy-mediated production service; serializable/locked transaction semantics and least-privilege role grants |
| 8. Audit, evidence, recovery and readiness | Forest receipt/history checks; commercial `commercial_identity_readiness.assess()`; recovery scripts | Readiness tests; recovery orchestration tests; native evidence/recovery acceptance | Independent evidence custodian/reviewer, institutional retention policy, durable revocation proof and signed custody records |

### Important code-to-control distinction

The current readiness file `backend/app/commercial_identity_readiness.py` declares **16 explicit database column/operation privilege dependencies** in `WRITE_DEPENDENCIES`: nine user-table insert/update dependencies and seven commercial task-review-grant insert/update dependencies. These are privilege checks, not sixteen implemented production lifecycle services and not the eight logical control domains above. Its readiness assessment is read-only and returns `production_authorized=False`.

The earlier diagnostic label of eight identity-lifecycle write dependencies is retained as a historical diagnostic observation; it must not be substituted for the current source inventory. The two counts describe different inventories and are not reconciled by assumption.

## 3. Existing synthetic negative-test coverage

The current tests already exercise important denial cases:

- **Forest policy:** wrong actor/approver, self-approval, target-as-actor, inactive or wrong-role delegation, wrong organisation/domain, expired or future delegation, mismatched digest, stale epoch, wrong binding, invalid proof, invalid target state, and request expiry.
- **Dual sessions:** same session, swapped sessions, expired token, invalid audience/signature, missing account, inactive account, changed epoch, changed organisation, wrong role/domain and target identity misuse.
- **Managed tokens:** strict EdDSA header/issuer/audience/claim set, current active identity/epoch, no legacy fallback and invalid trust snapshots.
- **Commercial policy/readiness:** independent actors, authority reference/scope, active state, target version, canonical epoch, paired authority groups and enrollment binding reconciliation.
- **Native isolated acceptance:** disposable PostgreSQL request/approval/receipt flows, role separation, contention and recovery. These are lab results, not real-user or institutional acceptance.

New test file `backend/tests/test_forest_identity_dual_session_controls.py` adds focused regression cases for:
1. explicit synthetic-scope requirement;
2. reuse of one session for both actors;
3. target identity attempting to act as approver;
4. identity/epoch change between the two session verification passes;
5. expired approver session;
6. receipts that must never claim persisted-approval authentication, transaction binding, execution or production authority.

These tests are pure synthetic tests. They do not connect to a live database or create accounts.

## 4. Residual control gaps — do not mark passed

1. **Canonical approval authentication:** the pure dual-session review explicitly says persisted approval is not authenticated. Bind the approval digest, approver, authority, target, organisation, scope and time to canonical rows under the same database transaction and locks as execution.
2. **Atomic two-person transaction:** the two session lookups are rechecked, but the reference reviewer explicitly says it is not transaction-bound. Prevent TOCTOU between identity resolution, approval validation and mutation.
3. **Real administrator pair:** no synthetic account, test fixture, CI actor or code owner may count as a real institutional administrator. Two separately enrolled and independently verified human administrators remain a governance prerequisite.
4. **Revocation propagation:** epoch comparison is a useful fail-closed mechanism, but deployed services must demonstrate that every request path resolves current identity state and that caches, sessions, jobs and downstream relying parties cannot continue using revoked authority.
5. **Production route boundary:** fixture routes and executors must remain unmounted from the main application. Any future production service requires a separately reviewed route, policy, database role, migration, audit and threat model.
6. **Commercial/forest domain isolation:** commercial ADMIN authority must not imply Forest Department authority. Domain, organisation type, role, scope and issuer/audience remain independently enforced.
7. **Evidence provenance:** approval evidence, appointment/delegation evidence and custody receipts require independent source verification. A self-asserted JSON snapshot or synthetic digest is not proof of appointment.

## 5. Next test and engineering sequence

1. Run the new test file and existing forest lifecycle, dual-session, managed-token, commercial lifecycle and readiness tests in CI.
2. Add a test harness around a single transaction-scoped reviewer that reads canonical request, approval, authority, target and epoch rows under locks; it must remain disposable-lab-only until separately authorised.
3. Add negative tests for approval-row tampering, wrong target/organisation/scope, duplicate approval, replay, stale authority, concurrent revocation and rollback on partial write.
4. Add an end-to-end revocation propagation test across every supported relying service, with an explicit measured upper bound; do not claim revocation until the full path is proven.
5. Preserve route non-mounting and database least-privilege tests. Do not add real identity records or change production grants.
6. Obtain institution-owned administrator enrollment and independent review outside the engineering repository before reconsidering the dual-control HOLD.

## 6. Governance state

`HOLD_NO_EXISTING_DUAL_CONTROL_PAIR` remains in force.

No production identity provisioning, live grants, identity-provider mutation, route activation, deployment, merge, procurement, field activation, statutory submission or TRL advancement is authorised by this mapping or its tests.

Checkpoint: `ARANYA-2026-12-19-IDENTITY-CODE-CONTROL-MAP`


## 7. Managed forest verifier integration — engineering increment 2026-12-21

The earlier statement that the managed verifier was unmounted is superseded for the mounted forest authentication dependency by the source changes below. This increment does **not** close the separate canonical approval/transaction, institutional authority, production RLS or release gates.

### Implemented on the existing PR #3 branch

- `backend/app/managed_identity_resolution.py` now resolves both commercial and forest identities. The forest projection requires an active Forest Department user, an allowed forest role, matching organisation, current epoch-to-receipt linkage, matching identity binding, matching request/action/role/digest, and a current unrevoked enrollment/reactivation proof. Missing or inconsistent records deny.
- `backend/app/auth.py` now uses the Ed25519 managed verifier for forest requests in staging and production. Missing trust configuration returns unavailable; invalid credentials or stale epochs are rejected. Managed environments do not fall back to legacy HS256 forest tokens. Development/test retain their existing synthetic/legacy path unless the managed trust variables are explicitly configured.
- `backend/app/runtime_config.py` now requires a valid managed forest trust snapshot when the managed application domain is `forest`.
- `backend/tests/test_managed_identity_resolution.py` adds synthetic forest current-state, stale epoch, revoked proof, inactive account, wrong role/domain, mounted auth and no-legacy-fallback cases.
- `backend/tests/test_runtime_config.py` adds missing/invalid trust snapshot configuration cases.

### Managed forest trust configuration contract

Required only when `ARANYA_ENV` is `staging` or `production` and `ARANYA_APPLICATION_DOMAIN=forest`:

- `ARANYA_FOREST_IDENTITY_ISSUER`: HTTPS issuer URL; no credentials, query or fragment.
- `ARANYA_FOREST_IDENTITY_VERIFY_KEYS`: JSON object of one or two distinct key IDs mapped to lowercase 64-character Ed25519 public-key hex values. Duplicate IDs and duplicate key material are rejected. The raw JSON is bounded to 512 characters.

The verifier uses strict issuer/audience/domain/role/epoch claims and the canonical database resolver. Trust keys are public verification material only; this change does not create an issuer, sign tokens, provision identities, or establish institutional appointment evidence.

### Explicit limits

- The resolver is a pre-request current-state snapshot. It does not itself hold locks through downstream writes or prove atomic authorisation for a mutation.
- Forest consent/approval recording and the fixture executor remain lab-only; no production identity administration API is mounted by this increment.
- The current forest lifecycle proof is accepted only while its canonical proof is unrevoked and within its validity interval. Operational provider trust, evidence custody and independent institutional review remain outstanding.
- This change does not install persistent tenant RLS, alter database grants, inspect a live Neon project, or verify production role privileges.
- The source and test changes have been committed to the existing PR #3 branch. **No test suite or workflow was started after these engineering changes**, in accordance with the engineering-first sequencing instruction. The new tests are authored but unexecuted.

Next phase after engineering freeze: run the consolidated validation suite once, inspect all results, then address any evidence-backed defects in a new engineering increment before another validation cycle.

## 8. Transaction-bound synthetic dual-consent execution — engineering increment 2026-12-21

The fixture-only `forest_identity_executor_lab.execute()` now requires both immutable consent rows (`REQUEST` and `APPROVE`) in addition to the canonical request and approval. Within the caller-owned disposable PostgreSQL transaction, it locks and reconciles:

- the exact request and approval digest, organisation, target, action, role, requester, approver and distinct authority records;
- both consent stages, their actor and authority IDs, request digest, approval linkage, recording chronology and distinct session fingerprints;
- each administrator's current identity epoch, last receipt, active unrevoked proof, proof digest and delegation-evidence digest;
- session expiry and the fixed synthetic issuer/key identifier before invoking the pure lifecycle policy and recording the synthetic receipt/epoch transition.

The transaction now fails closed when a consent is absent, mismatched, stale, expired, replayed, associated with a changed administrator epoch, or linked to different authority/proof evidence. Consent validation and synthetic state mutation share the same transaction and row-lock scope.

**Evidence boundary:** this is a source-level fixture implementation, not a passing test or a production authorization service. The executor remains unmounted and restricted to the disposable integrated test lab. The synthetic recorder gateway verifies each Ed25519 session when consent is recorded; the executor validates the persisted provenance and current canonical state but does not independently re-verify the original bearer token. The fixed fixture issuer and key identifier are not production trust configuration. No institutional authority, real administrator, production role, or live database is involved.

### Still open

1. A separately designed and reviewed production authorization service and database privilege boundary.
2. Persistent tenant isolation across the full schema, with a trusted tenant-context establishment mechanism. Caller-writable session settings alone are not an acceptable authorization boundary.
3. Production issuer/key custody, rotation, independent identity proofing and institutional dual-administrator evidence.
4. Live database role/grant and RLS evidence, plus full schema/ORM/migration parity.
5. Test and exact-head qualification of this increment, deferred until engineering freeze.

The earlier pure `forest_identity_dual_session.review()` remains a non-transactional reference check and still reports `persisted_approval_authenticated=False` and `transaction_bound=False`. Do not conflate it with the separate synthetic executor increment above.

Checkpoint: `ARANYA-2026-12-21-SYNTHETIC-DUAL-CONSENT-EXECUTOR`



## 9. Authenticated consent qualification fixture correction — 2026-12-24

The native acceptance entry point previously invoked the lifecycle executor directly after hand-inserting a synthetic target request and approval. Once migration `0033_forest_identity_consent` made both immutable consent stages mandatory, that older probe correctly failed closed because no current `REQUEST` or `APPROVE` consent rows existed.

The correction is fixture-side; the executor's consent requirement is unchanged:

- `forest_identity_record_probe.stage_administrators()` now seeds only the two fixed synthetic HQ fixture identities with internally linked request, approval, receipt, binding, epoch and proof rows. This is a disposable test trust-anchor fixture, not an execution of the production lifecycle, not an appointment record and not evidence of real administrators.
- The actual synthetic target transition is then recorded through `forest_identity_record_lab.create_request()` and `approve_request()`, using separate signed Ed25519 fixture sessions, current epoch/proof/delegation checks, and the immutable consent recorder.
- The native `forest_identity_execution_probe` entry point now delegates to the authenticated recording probe and requires evidence of a request, independent approval, both consent rows, rollback-only execution and `production_authorized=false`.
- No consent bypass, consent backfill, executor relaxation, real identity provisioning, production route or production privilege was introduced.

**Verification status:** source changes committed to the existing PR #3 branch. The prior CI failure is explained by the stale direct-executor harness. The corrected exact head has not yet produced a visible CI run; therefore this increment is not marked test-passed. The synthetic fixture trust anchor itself still requires native PostgreSQL validation, including the consent foreign keys and immutability triggers.

Checkpoint: `ARANYA-2026-12-24-AUTHENTICATED-CONSENT-PROBE`



## 10. Native CI failure analysis and corrective source increment — 2026-12-24

The exact-head CI batch for `cbcf31f3584a74353861685611beea3a97ae6073` exposed three source/qualification issues and two independent image-security/package-availability blockers:

- Native PostgreSQL identity recorder: the generated PL/pgSQL function failed while assigning JSON-populated composite rows to typed row variables. The restricted recorder now uses explicit `SELECT * INTO` for both the request/approval row and consent row. No grant, role, executor, or consent policy was relaxed.
- Backend OpenAPI source contract: the evidence lifecycle checker searched for the next route using an incorrectly escaped newline delimiter and failed to isolate the upload handler. The delimiter now matches the actual newline before the next router decorator. The evidence route's fail-closed storage requirements remain unchanged.
- Previous native job also logged expected denial cases for restricted table/function access, immutable consent updates/deletes/truncate, and missing provenance storage. These are denial-test diagnostics, not by themselves evidence of a bypass. The actionable native failure was the composite-row assignment error.
- Refreshed Distroless strict scan failed on HIGH/CRITICAL findings in the Debian 13.8 base audit. Preserve the finding output and strict threshold; do not suppress or mislabel this as a clean image.
- Wolfi Node 22/24 and package-managed frontend qualification failed because the pinned exact package versions were not available in the current Chainguard package index. Keep application Node pins and lockfiles unchanged until a reviewed, security-equivalent package resolution is established.

Corrective commits on the same PR branch:
- `a2911c3ba9fdabb8b7db7cba5bd12bbf1e63a713` — explicit composite-row loading in the restricted recorder.
- `086a034d2bc5dcc24031e6414e61876a542b4121` — correct evidence route source boundary in the OpenAPI checker.

At this checkpoint, PR #3 remains open and draft, branch `cto/spatial-postgis-qualification`, exact head `086a034d2bc5dcc24031e6414e61876a542b4121`. No workflow run for this exact head was visible at the time of inspection. The earlier exact-head batch failed in native lab, backend CI and refreshed Distroless qualification; frontend CI passed; artifact dependency qualification was still in progress at first inspection and its Node/package-managed subjobs subsequently failed. The next gate is fresh CI on `086a034d`, including native PostgreSQL/PostGIS replay and the authenticated dual-consent probe. No test pass is claimed for these corrections.

Production, merge, deployment, identity provisioning and field activation remain HOLD. The synthetic recorder is not a production authorization service; external dual-administrator authority evidence remains a separate blocker.

Checkpoint: `ARANYA-2026-12-24-NATIVE-CI-FORENSIC-CORRECTION`



## 11. Recorder fail-closed probe isolation and OpenAPI list contracts — 2026-12-24

Follow-on native/backend CI on `edaf3bc016d5960618d2014ab01a35bd0e56d9fd` exposed two additional qualification defects:

- The missing-provenance recorder test dropped and rolled back the canonical `forest_identity_consents` table inside the outer transaction. PostgreSQL then reported a stale composite type cache lookup when the restricted recorder was called again. The test now simulates a missing recorder function at the exact persistence boundary, asserts DBAPI denial and unchanged request history, and restores the function mapping in `finally`. It no longer performs DDL against the canonical consent table. Consent constraints and recorder privileges are unchanged.
- The OpenAPI contract checker treated the GET evidence collection as a single response model. It now validates both audit and evidence collection endpoints as array schemas whose item refs match their respective Pydantic models.

Corrective commits:
- `5678b60d4fbdbb13c06d93eaf9b4b393e77fc3ba` — validate array response contracts for both audit and evidence list routes.
- `699bb96d4cec8c827228fbe9fcd514f23f62812b` — isolate missing-recorder test without dropping canonical consent storage.

No passing qualification is claimed for these changes until fresh workflows on the latest exact head complete. Production, merge, deployment, identity provisioning and field activation remain HOLD.

Checkpoint: `ARANYA-2026-12-24-RECORDER-PROBE-ISOLATION`


## 12. Native identity, reviewer, test-fixture and browser acceptance follow-up — 2026-12-24

The follow-on exact-head runs isolated additional test and contract defects. Corrections were made only on the existing PR #3 branch; none changes production authorization or relaxes security controls.

- The native missing-recorder probe initially reused an already recorded request ID, so duplicate-request validation prevented it from reaching the missing-recorder persistence boundary. It now uses a distinct synthetic request ID and recomputed digest.
- The confirmed-execution test restored a mutated synthetic HQ provider proof to a hard-coded digest instead of the fixture's original SHA-256. It now restores the exact deterministic provider digest. The native verifier identified the mismatch as `proof_digest`; subsequent native runs passed migration replay, identity schema/privilege checks, rollback-only lifecycle transitions, authenticated request/approval recording, and actual forest recording login acceptance.
- The confirmed-execution lab now reports only failed provenance field names when a mismatch occurs. This is diagnostic-only; all authorization comparisons remain enforced.
- The dossier reviewer called an undefined `integrity` helper. It now uses the canonical `_digest` function and returns the existing 409 integrity response on mismatch. Its SQLite test fixture now includes the migration's required `created_at` column.
- The managed identity resolution test contained JavaScript `.repeat(64)` expressions in Python fixture code. These are now Python string repetition; the seeded forest identity is asserted as a valid current identity instead of incorrectly expecting no result.
- The isolated lab page smoke previously expected the obsolete `Virtual Operations Centre` heading. It now checks that the `/forest` route returns an HTML document. The Chromium browser test's initial heading assertion was also updated to the current `Forest Operations Centre` heading.

Observed workflow evidence:
- Run `51583414625` on source head `091b72cbf1c7479c65537cd6d7d98a3c449c2fb2`: PostgreSQL/PostGIS replay, identity schema and privileges, rollback-only lifecycle, authenticated consent recording, restricted login, TLS/MQTT, backup/restore, and dossier acceptance progressed successfully. It then failed at browser `initial navigation` because the browser test still expected the obsolete heading. The heading assertion is corrected in commit `c63a3f85fed8ef2c4fc23cee88e09baab93f4771`; a fresh exact-head run is required.
- Backend CI run `51583324593` on the earlier source head reported 1,987 passed, 14 failed and 9 errors. The previously identified dossier-review fixture, Python `.repeat`, and forest-resolution assertion defects were corrected; the remaining failures include separate AI-boundary, commercial identity/work authority, deployment-dossier contract, and SQLite API/network fixture issues. Do not describe backend CI as green.
- Refreshed Distroless qualification continues to fail the strict HIGH/CRITICAL scan; the refreshed upstream base reports HIGH `CVE-2026-146838` on glibc. Wolfi frontend Node 22/24 jobs continue to fail because the exact pinned package versions are unavailable in the current package index. No pin, lockfile, scanner threshold or vulnerability finding was suppressed.

At the time of this checkpoint, PR #3 remains open, draft, unmerged, and based on `cto/forest-conservation-reconciliation`. Continue only on `cto/spatial-postgis-qualification`. No merge, deployment, production DB/config mutation, real identity provisioning or field activation is authorized. Production remains HOLD.

Checkpoint: `ARANYA-2026-12-24-NATIVE-IDENTITY-AND-BROWSER-FOLLOW-UP`


## 13. Backend fixture isolation, response contracts and browser navigation — 2026-12-24

The next CI forensic pass produced the following bounded corrections on the existing PR #3 branch:

- The default economy API tests now create their ORM schema only after asserting the configured engine is SQLite. This fixes missing `organizations` tables in isolated test modules without permitting test bootstrap against a managed database.
- The AI session endpoint omits optional epoch capability fields when they are absent. The AI-boundary mock now returns the complete strict interpretation response contract.
- Application-profile tests now treat `/api/v1/platform/capabilities` as a shared platform route, rather than incorrectly classifying it as an economy-only route.
- Engineering dossier export omits optional qualification, diagnostics, lifecycle and commissioning sections when absent; immutable stored dossier content and integrity checks are unchanged.
- Documentary review and handover receipt recovery responses now set `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.
- Evidence-object upload now checks the authenticated lot scope before disclosing whether durable object storage is configured. The test uses a synthetic fake object-store adapter with the production call signature.
- Direct unit calls to the AI session route now supply an explicit FastAPI `Response` object; this tests the route implementation without accidentally passing a principal as the response object.
- The native browser smoke now waits for DOM content rather than `networkidle`, which is not a reliable readiness signal for a live Next.js page with persistent network activity.

Relevant commits:
- `dfbf595377d922d8fa66e6804c527aeb84b01d61` and `6d8a09fa7589461af2dd97247da50ef518d64f7b` — isolated SQLite schema initialization for economy API tests.
- `0692dc09f2514eb40e391b0de6babb539a053f2d` — omit absent AI session epoch fields.
- `9a1c431574e6c5c1b5821047ea338496a37d11b2` — complete AI interpretation test fixture.
- `ba5b1d3d49f82090964c2e9265a3583fe94c678f` — shared platform capability route classification.
- `42caf203b42096df5be6243f0d655e5e74f6f88a` — omit absent optional engineering export sections.
- `b5ee983ae333a7f7bf36c06dcce54f8a9277dd2b` and `b8240541a2d038d6513b42a8051072b8bec488f7` — no-store receipt recovery headers.
- `965017286103bb25667f0673a91b8b290bf7ec59` — browser DOM readiness.
- `73bc3cea4c4bbaaa24263561fa7d46064fc6e132` and `8bfc06a435f8c18fd58d0a540acc6ea193ee4589` — explicit Response injection in direct route tests.
- `71342518098a52d3cfbbbeb9ca30781ca5df57ce` and `b9fd2d4c66b48872ef7f25b91aa3a873c4006dd1` — evidence scope-before-storage check and synthetic object-store test adapter.

Latest available backend CI evidence is still from the preceding source head and reported 1,987 passed, 14 failed and 9 errors. The above corrections require a fresh exact-head run before any pass claim. The latest native run reached the browser test after the database, identity, authenticated consent and rollback gates, then failed at initial navigation; the navigation readiness check is corrected, but a fresh exact-head browser run is still required.

Security remains a hard blocker: the artifact scan reported 54 HIGH findings in the Debian 13.8 API filesystem diagnostic, spanning 17 distinct vulnerability IDs; the refreshed Distroless scan also failed its HIGH/CRITICAL gate. Wolfi frontend builds still cannot resolve the exact pinned Node package versions `22.23.5-r0` and `24.24.0-r0`; the package-managed frontend candidate also failed. No CVE suppression, scanner-threshold relaxation, dependency downgrade or lockfile weakening was made.

PR #3 remains open, draft and unmerged on `cto/spatial-postgis-qualification`. No production database/configuration mutation, merge, deployment, real identity provisioning or field activation is authorized. Production remains HOLD.

Checkpoint: `ARANYA-2026-12-24-BACKEND-AND-BROWSER-FORENSIC-CORRECTIONS`


## 14. Exact-head native qualification failure and response-contract correction — 2026-12-24

Fresh exact-head workflows for `c03718e11c70e64d1605576880e9793cc0080b14` completed with backend CI and frontend CI passing. The native lab progressed through database migration replay, identity/consent, browser-related setup, restricted runtime checks and backup/restore, then failed in the restricted dossier write/review acceptance.

The guarded probe frame was `probe_actor_api` line 413. Its independent reviewer engineering-export comparison failed because:
- the submitter export route in `backend/app/deployment_dossier.py` declares `response_model_exclude_none=True`;
- the reviewer export route in `backend/app/dossier_review.py` used the same response model but did not exclude absent optional fields;
- consequently, equivalent export payloads differed only in serialization of absent optional fields.

Correction committed to the existing PR #3 branch:
- `33a705d18a686b5ba954b625b75f16ec22035bf3` — `backend/app/dossier_review.py` now sets `response_model_exclude_none=True` on the reviewer engineering-export route.
- The native assertion remains strict; no comparison was weakened and no authorization, RLS, role, or evidence boundary was changed.

Exact-head security qualification remains failed:
- Refreshed Distroless base scan rejects HIGH/CRITICAL findings.
- Debian 13.8 API diagnostic includes affected HIGH findings, including glibc `CVE-2026-146838`, util-linux/lastlog2 findings and SQLite findings; no suppressions or severity downgrades.
- Wolfi Node 22 and Node 24 exact package pins remain unavailable in the current package index; package-managed frontend and Wolfi API qualification did not pass.
- These are release blockers, not accepted exceptions.

Next: await fresh exact-head CI/native/security workflows triggered by commit `33a705d`; verify the dossier reviewer export parity and continue through the remaining native lab steps. Preserve all security thresholds and runtime pins. PR #3 remains open/draft/unmerged; production HOLD.



## 15. Browser navigation diagnostic hardening and latest exact-head results — 2026-12-25

Fresh workflows on source head `070cc27593809203c895a713c5a3eb462613f900` completed:
- Main CI: frontend and backend jobs both passed.
- Native lab run `51586770305`: failed at browser acceptance step `initial navigation`. Earlier database migration replay, PostGIS, identity/consent, restricted dossier acceptance, backup/restore and synthetic lifecycle gates had progressed, but this run does not qualify the complete browser workflow.
- Refreshed Distroless run `51586770341`: strict refreshed-base scan failed.
- Artifact qualification run `51586770348`: API, package-managed web, Wolfi Node 22/24 and artifact-security jobs failed. The exact Wolfi Node 22 package pin `22.23.5-r0` is unavailable; the package index exposed `22.23.2-r1`, which is not substituted. Node 24 exact pin likewise remains unavailable.
- The Debian 13.8 API diagnostic reported 54 HIGH findings across 17 distinct IDs, 53 with no reported fix. The Debian 12.15 web-container audit reported 24 findings: 1 CRITICAL (`CVE-2023-45853`, zlib1g, `will_not_fix`) and 23 HIGH. Missing candidate audit evidence was also reported; incomplete evidence is not treated as a pass.

Browser forensic finding:
- The native log records only the sanitized wrapper failure at `frontend/tests/forest_browser.py` line 621. The existing diagnostic branch did not reliably emit its safe metadata, so the root cause of initial navigation remains unproven; do not attribute it to a feature gate or frontend/backend transport without evidence.
- Commit `d5e3ca41d41fcd98cf129317463f832eb568a582` hardens only the synthetic browser test diagnostics: captures the navigation HTTP status and browser page-error types, and isolates safe metadata probes so one failed probe cannot suppress the diagnostic record. No page content, credentials, cookies, tokens, headers or storage values are logged. No product behavior or authorization logic changed.

Next qualification must run on the new exact head and inspect the emitted diagnostic before any behavioral correction. Preserve the strict security gate and exact runtime pins. Do not mark the native browser flow accepted until the full workflow passes.

PR #3 remains open, draft and unmerged on `cto/spatial-postgis-qualification`. No merge, deployment, production DB/config mutation, real identity provisioning or field activation is authorized. Production remains HOLD.

Checkpoint: `ARANYA-2026-12-25-BROWSER-DIAGNOSTIC-HARDENING`



## 16. Exact-head native and artifact qualification follow-up — 2026-12-25

Source revision under qualification: PR #3 head `a27b00f3eb92bf8a1ae545d9f316e95c5e8adba0` (workflow checkout used merge ref `4f16bdb87e7eaed4c16aac278e4debc24ada20e3`). All work remains confined to the existing PR branch and disposable qualification environments.

### Native isolated runtime run 51760151548

Latest inspected state at 09:12 UTC: job `160013216892` remained **in progress**, with 63 of 89 steps successful, zero failed steps, and the active step `Native Chromium authenticated commercial workflow`. Do not mark this run complete or passed until GitHub reports a terminal conclusion and all remaining steps are inspected.

The following exact steps had completed successfully by that poll:
- Native browser departmental workflow; restricted ASU numeric telemetry; atomic observation lifecycle.
- Native gateway lifecycle/diagnostic receipt isolation; restricted gateway receipt write mediation; Chromium forest identity administration read-only contract; governed forest recording contract; Chromium gateway management lifecycle; restricted gateway workspace read/revocation.
- Commercial evidence and concurrent documentary review; actual restricted commercial owner and independent reviewer login/revocation; commercial handover packet and concurrent acknowledgement.
- Actual restricted commercial writer logins and dedicated definer mediation; actor-bound commercial task HTTP write mediation; documentary review receipt and HTTP mediation; restricted handover receipt execution; handover acknowledgement HTTP mediation.
- Networkless documentary integrity verifier; transactional attestation challenge consumption; signed measurement source event qualification; relying-party/source revocation authority; independently attested restricted source receipt execution; governed dual-authority source policy lifecycle.

These are synthetic/disposable qualification results only. They do not establish actual institutional administrators, statutory authority, production authorization, or field acceptance.

### Artifact dependency qualification run 51760151512

Terminal failures remain visible and are not waived:
- Wolfi Node 22 and Node 24 frontend candidate builds failed because the signed package index did not provide the exact pinned package revisions `22.23.5-r0` and `24.24.0-r0`. Do not substitute the older package versions.
- The package-managed frontend diagnostic job failed. Its emitted candidate smoke command still tests for the obsolete `Virtual Operations Centre` text at `/forest`; the current browser contract uses `Forest Operations Centre`. This is a concrete stale-smoke-contract lead, but the job log did not provide a sufficiently isolated terminal assertion excerpt in this review to claim that this was the sole failing assertion. The Docker `InvalidDefaultArgInFrom` message is a build warning; the explicit BASE argument was supplied.
- The artifact-security job failed its strict OS/application image scan and candidate gates. The retained scan evidence includes Debian 13.8 API filesystem HIGH findings (including util-linux/lastlog2 and SQLite-related packages, with no fixed version reported for the cited entries), Debian 12.15 web findings including CRITICAL `CVE-2023-45853` on zlib marked `will_not_fix`, and missing `web-openssl-audit.json` evidence after an earlier candidate step failed. Missing evidence is not a clean scan.
- Evidence sanitization reported zero secrets/tokens emitted; the uploaded dependency qualification artifact SHA-256 manifest verified successfully.

### Required follow-up

1. Await terminal completion of native run `51760151548`; inspect the final authenticated commercial browser workflow and all cleanup/teardown steps. If it fails, retrieve the exact failing step log before changing code.
2. Reconcile the package-managed frontend smoke against the current `Forest Operations Centre` route contract, but only after isolating the exact failing assertion and adding a focused regression check. Do not treat this stale text as an explanation for unrelated artifact scan failures.
3. Preserve exact Wolfi package pins and strict HIGH/CRITICAL thresholds. Resolve base-image findings through a maintained exact-image rebuild and rescan; do not suppress findings or fabricate missing audit evidence.
4. Recheck the PR head and rerun qualification on any subsequent corrective commit before claiming a pass.

### Governance

PR #3 remains open, draft and unmerged. Production remains HOLD. No merge, deployment, production database/configuration change, real identity provisioning, statutory submission, procurement, field activation or TRL advancement is authorized by these synthetic tests.
Checkpoint: `ARANYA-2026-12-25-EXACT-HEAD-QUALIFICATION-FOLLOW-UP`


## 17. Epoch browser capability-fixture root cause and correction — 2026-12-25

Native run `51760151548` completed with 73/90 successful steps and one failed step, `Native Chromium epoch session dashboard contract (intercepted API)`. Disposable lab teardown passed and removed its containers, network and database volume.

The safe browser diagnostic proved the navigation itself was healthy: `/economy` returned HTTP 200, document readiness was complete, and there were no browser page errors. The rendered heading was `Backend capability unavailable`.

Root cause was isolated to the synthetic browser fixture in `frontend/tests/epoch_dashboard_browser.py`:
- Its route interceptor special-cased `/api/v1/ai/session`, but returned a generic `{"items":[],"next_cursor":null}` payload for every other API path.
- The page's `BackendCapabilityGate` requests `/api/v1/platform/capabilities` before rendering the economy dashboard.
- The generic list payload did not satisfy `ARANYA-CAPABILITIES/1`, so the frontend correctly failed closed and did not render the access-token input.
- This is a fixture contract defect, not evidence that the production API capability calculation is wrong. No production gate or authorization logic was changed.

Correction committed to the same PR branch:
- `48b5b747c38dd1951b2e742ea4ae8d748127531f` — the epoch browser fixture now returns the complete capability response contract, with only the economy workflow capability enabled for this synthetic read-only browser test and all other features explicitly unavailable.
- The test continues to intercept the API and enforce read-only session behavior, denial/revocation clearing, and GET-only request behavior.
- No capability bypass, production permission, mutation grant, or runtime route change was introduced.

Verification is pending: a fresh workflow on the corrected exact head must pass the epoch browser contract and the complete native lab before this correction can be marked test-passed. The preceding run's other successful synthetic checks remain historical evidence only; the skipped post-failure checks must be rerun.

Artifact dependency run `51760151512` remains separate and failed its strict image-security/package qualification gates as recorded in section 16. No vulnerability threshold or runtime pin is changed.

Governance unchanged: PR #3 open/draft/unmerged; production HOLD; no merge, deployment, production mutation, real identity provisioning, field activation, statutory submission or TRL advancement.
Checkpoint: `ARANYA-2026-12-25-EPOCH-CAPABILITY-FIXTURE`


## 18. Exact-head browser-fixture follow-up and artifact security results — 2026-12-25

Qualification revision: PR #3 head `8dc96d47ab2e710d12e4f2e02c38c9d9520fe4a3` on the existing branch `cto/spatial-postgis-qualification`. PR #3 remains open, draft and unmerged; base remains `cto/forest-conservation-reconciliation`.

### Exact-head workflow observations

- ARANYA CI run `51762571789`: **success**.
- Native isolated runtime run `51762571807`: still **in progress** at the latest inspection, 23/89 steps successful, zero failed steps; active step was reduced-backend actual restricted-login HTTP acceptance. This is not a complete native acceptance result.
- Artifact dependency run `51762571802`: still **in progress** at latest inspection. The package-managed frontend job completed **failure** at strict exact-artifact scan/SBOM. Its Trivy scan detected Debian 13.8, 79 OS packages, and 55 findings across 18 distinct vulnerability IDs. The job emitted `production_authorized:false`; strict gate exited non-zero. Do not treat the earlier successful frontend candidate build or corrected smoke contract as image qualification.
- The same artifact run's Wolfi Node 22 and Node 24 frontend candidate jobs failed at their exact pinned package builds. Preserve the exact requested pins `22.23.5-r0` and `24.24.0-r0`; do not substitute older signed-index versions.
- Artifact-security job remained in progress while its container/application scan and reduced frontend/backend candidate gates had already failed. Its final reconciliation and evidence collection are pending.
- Refreshed Distroless frontend run `51762571771`: **failure** at the strict refreshed-base scan. The inspected output detected Debian 13.8 with 14 OS packages and exited non-zero; the precise vulnerability finding list was not present in the retained log excerpt. Do not infer a clean result or claim a specific CVE from this excerpt.

### Interpretation and required follow-up

The frontend smoke-contract correction has not removed the independent image-security blockers. The package-managed candidate is now demonstrably blocked by its strict scan (55 findings / 18 IDs), and the refreshed Distroless candidate also fails its strict scan. No severity thresholds, vulnerability suppressions, package pins, or incomplete-evidence exceptions are authorized. Continue exact-head native and Wolfi API qualification to terminal state; retrieve final security evidence and identify maintained, authenticated base-image remediation candidates before another exact-image qualification. Do not claim acceptance until the full relevant workflow and cleanup steps pass.

### Governance

All findings are from synthetic/disposable qualification. They do not establish production authorization, institutional identity, statutory authority, or field readiness. PR #3 remains open/draft/unmerged. Production remains HOLD. No merge, deployment, production DB/config mutation, real identity provisioning, statutory submission, procurement, field activation or TRL advancement is authorized.

Checkpoint: `ARANYA-2026-12-25-ARTIFACT-SECURITY-RECONCILIATION`


## 19. Epoch form readiness race, isolated smoke contracts, and exact security findings — 2026-12-25

Latest code revision at documentation time: commit `6eab90bbb2e34ccba2544cf48bd865b704b8b3c6` on the existing PR #3 branch. This section supersedes no prior evidence; it records additional diagnostics and corrective changes.

### Epoch dashboard browser test

Native run `51762109098` (source head `7bf096a28bbb863e6f8f5e6c7cd2c523fd269ecf`) failed at `Native Chromium epoch session dashboard contract (intercepted API)`, 69/89 steps successful before downstream steps were skipped.

The expanded, sanitized diagnostic established:
- `/economy` returned HTTP 200; document ready state was `complete`; no browser page errors.
- The single input existed and was enabled, with `aria-label=Commercial access token`, `type=password`, and `commercial_token_label_count=1`.
- The first immediate locator count occurred before the asynchronous capability-gated form had mounted; the second diagnostic probe found the input. This is a test timing race, not a missing page/form or authorization defect.
- Commit `02f17615688433a76aa85ee05dd1d9271934f6a7` changes the native browser test to wait up to 15 seconds for the token input to become visible before asserting its count. A fresh native run `51763009066` was in progress at the latest poll (36/89 steps, no failures reported); the epoch step has not yet been rerun to terminal completion.

### Standalone frontend smoke contract

Standalone runtime candidates are started with `--network none`; the `/forest` and `/economy` routes are backend-capability gated and therefore are not valid standalone frontend-server smoke endpoints. The paired API/browser acceptance continues to exercise the protected routes with the actual synthetic API.

The standalone smoke checks were changed to request `/` and assert the public homepage marker `One living ecosystem.` in:
- `.github/workflows/artifact-security.yml` (package-managed frontend candidate checks).
- `infra/qualification/build_reduced_web.sh`.
- `infra/qualification/build_upstream_distroless_candidate.sh`.
- `infra/qualification/build_wolfi_node22_candidate.sh`.
- `infra/qualification/web_openssl_candidate.sh`.

The Wolfi Node 22 diagnostic on run `51762571802` confirmed HTTP 200 and the expected homepage marker, but the check still failed because the renamed result field `has_home_marker` was read using the stale predicate `result.has_forest_heading`. Commit `6eab90bbb2e34ccba2544cf48bd865b704b8b3c6` corrects the predicate to `result.has_home_marker`. Fresh validation is pending; do not claim the candidate smoke or image qualification has passed until the exact-head run completes.

### Exact package-managed image scan evidence

Package-managed candidate build/smoke completed successfully on the corrected route, but strict exact-image scan/SBOM failed. Retained scan evidence for the Debian 13.8 image:
- 79 OS packages inventoried.
- 55 HIGH-severity findings across 18 distinct CVE IDs.
- Finding status breakdown: 51 `affected`, 3 `fixed`, and 1 `fix_deferred`.
- 23 package names appear in the finding rows. Repeated util-linux family findings include CVE-2026-76642, CVE-2026-78408, CVE-2026-78409 and CVE-2026-78410; SQLite package findings include CVE-2026-119373, CVE-2026-119374, CVE-2026-119379, CVE-2026-119586, CVE-2026-154739 and CVE-2026-154740. The libc finding is CVE-2026-146838 on Debian 13.8 libc6/libc-bin. The scanner reported no fixed version for the affected rows.
- These are image/package findings, not a clean scan. No vulnerability suppression, threshold relaxation, or package pin substitution was made.

Refreshed Distroless Debian 13.8 frontend base qualification also remains failed on HIGH CVE-2026-146838 with no fixed version reported in the retained scan. The exact pinned Wolfi Node 22/24 matrix jobs continue to fail because the signed package index does not provide the requested `22.23.5-r0` / `24.24.0-r0` revisions; do not replace these pins with the older available revisions.

### Latest conventional CI

CI run `51763009052` on commit `02f17615688433a76aa85ee05dd1d9271934f6a7` completed successfully:
- Backend job: 14/14 steps passed, including pytest.
- Frontend job: 10/10 steps passed, including production build.

This CI result does not supersede native browser qualification or strict artifact-security gates.

### Governance and remaining gates

PR #3 remains open, draft and unmerged. Production remains HOLD. Synthetic qualification does not prove institutional administrator authority, statutory authority, production authorization or field readiness. No merge, deployment, production DB/configuration mutation, real identity provisioning, procurement, statutory submission, field activation or TRL advancement is authorized.

Required next steps: verify the epoch form wait on a fresh exact-head native run; verify the corrected Wolfi Node 22 homepage predicate; continue strict image remediation using maintained, authenticated base candidates; retain exact package pins and all HIGH/CRITICAL thresholds.

Checkpoint: `ARANYA-2026-12-25-EPOCH-AND-ARTIFACT-RECONCILIATION`
