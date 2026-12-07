# Forest conservation integration: reconciliation gate

Historical reconciliation proposal; scope precedence now belongs to [ARCHITECTURE.md v2.0](ARCHITECTURE.md). Both domains are preserved as complementary application domains; neither can confer the other's authority.

Status: proposed, documentation only. Production HOLD.

## Scope
Retain ARANYA's existing network-to-network nature-based economy operating model. Introduce forest preservation and ecological resilience as a departmental domain within the same product, not a competing platform. Statutory and scientific authority remains with the relevant institutions. Preserve native forests, habitat connectivity, water, soils and community rights before optimizing technology expenditure.

## Baseline crosswalk
Remote main reviewed at 82dd8945899a9303fa74fba25f9956471a898a06. Its README, backend entry point, model definitions, dependency manifest and frontend manifest were inspected. The existing backend uses FastAPI, SQLAlchemy and Alembic; the frontend uses Next.js. Existing lot, work, evidence, network, journey and transaction APIs must not be overwritten.
A separate local forest research demonstrator (commit 33da94eaeeb9049dc7599e381eadff82ac104d25) exists; its history is not imported by this proposal. It uses FastAPI, SQLite and a plain JavaScript UI. Reported local tests do not establish production or integration acceptance.

| Domain | Reconciliation decision |
|---|---|
| Identity and permissions | Reuse existing identity architecture after audit; add scoped departmental roles; no second production identity store. |
| Database | Extend existing migration chain with forest-domain tables; validate PostgreSQL/PostGIS in a disposable environment. No parallel production database. |
| Evidence | Reuse existing evidence and audit contracts after scope and integrity review; retain external official references. |
| Frontend | Integrate conservation views into the existing Next.js application rather than replacing it with demo pages. |
| Field operations | Port validated offline and field-report behavior after browser and device acceptance. |
| Planning | Port preservation-constrained optimization as a pure, independently testable domain service; proposals only. |
| Telemetry | Integrate signed equipment observations after device enrollment, protocol, transport and key lifecycle acceptance. |
| Government systems | Use authorized connectors and preserve official systems of record. |
| Environmental MRV | Exchange authorized evidence with the applicable assurance system; no duplicated issuance authority. |

## Release gates
1. Inventory full remote tree, pending changes, migration graph, permissions, CI and existing tests; compare with complete local source.
2. Review repository visibility and perform secret, personal-data, licensing and sensitive ecological-data checks before any source import.
3. Reconcile applicable SHAKTI governance, including the coordinated agentic AI swarm proposal in PR #1. No conformance claim until implemented and tested.
4. Port pure algorithms first, then database and scoped API contracts, then UI and offline/edge adapters; independently test each boundary.
5. Run all existing remote regressions plus ported tests, native PostgreSQL/PostGIS migration and isolation checks, browser/accessibility tests and representative field acceptance.
6. Require authorized institutional integration and independent security/scientific validation before operational deployment.

This document does not import code, merge either history, approve hardware, change repository visibility, create infrastructure or deploy anything.


## CON-06A — Historical source recovery and preliminary capability crosswalk (7 December 2026)

The original demonstrator was not accessible at its commit SHA in this GitHub repository (API returned no commit). It was recovered from the founder's existing file library instead. No source was imported into the application in this batch.

| Recovered archive | SHA-256 |
|---|---|
| Aranya_MP_Batch23.bundle | 88facb35890a14845ee404151a675980aa8ff37eddd6fec6a8a2db988d2d5278 |
| Aranya_MP_Batch23.zip | d8fa4d993db12aa17c70cac49b875c71fef8c6efda62a053c37068451613ae04 |
| Aranya_Batch26_Wildfire_Planner.bundle | 8ffdd5011cda47464644ba6fe617e4071692c3d1c4065d52264c79989739a62f |

Both bundles cloned successfully in isolated temporary repositories; Batch 26 git fsck --full succeeded. Batch 23 commit 33da94eaeeb9049dc7599e381eadff82ac104d25 is an ancestor of Batch 26 b80ec3fd4a2aa2e12cbb6f483d33cbcb40c0c381. Batch 26 contains 125 tracked paths; its delta from Batch 23 is 10 paths (1,879 insertions, 4 deletions). Use Batch 26 as the historical recovery baseline, preserving both archives and all earlier lineage. The ZIP checksum establishes archive identity only; this batch did not assert ZIP-to-tree equivalence.

Fresh isolated local execution at Batch 26: python -m unittest discover -q (338 passed); node --test test_queue.cjs (11 passed). All six installed Python dependency versions matched requirements.txt (Shapely 2.1.2, FastAPI 0.128.2, Uvicorn 0.48.0, Pydantic 2.13.5, HTTPX 0.28.1, cryptography 46.0.4). These are synthetic demonstrator tests only; not acceptance of the integrated application, real data, field readiness or statutory authority.

Preliminary crosswalk against PR #2 pinned at 74ff055d7ef3ede5f9cfc461b925d83691d1860f. File inventory and selected source bodies reviewed; a missing filename is not proof that equivalent functionality is absent.

| Historical source | Existing integrated target or overlap | Disposition |
|---|---|---|
| combinatorial.py, conservation.py, wildfire_planner.py, associated tests | backend/app/site_design_api.py, hierarchy_bom.py; frontend/app/forest/planning.tsx | Candidate functional gap: bounded conservation-constrained portfolio selection, declared outage dependency closure, weighted simultaneous readiness matching and lexicographic optimization not demonstrated by inspected site-sizing implementation. Inspect all relevant services before porting pure kernels; no second planning engine. |
| sizing.py | hierarchy_bom.py, site_design_api.py, test_site_design.py | Reuse existing ASU sizing; reconcile formula/unknown-input cases and tests rather than duplicate. |
| spatial_assets.py, ingest.py | spatial_workspace.py, spatial_assessment.py, fsi_adapter.py, fsi_register.py | Existing scoped synthetic GIS and FSI foundation; historical geographic ingest and classification need source/CRS and permission comparison. |
| fusion.py, scientific.py, integrated.py | evidence_evaluation.py, sensor_measurement.py, specialist_triage.py, spatial_assessment.py | Preserve deterministic evidence safety contract; compare scientific algorithm assumptions and uncertainty; no operational fire inference. |
| device_telemetry.py, twin.py | virtual_signed_intake.py, device_provisioning.py, measurement_monitor.py, device_health.py, asset_lifecycle.py | Reuse current signed receipts and scope authority; map replay, revocation, freshness and fault tests. |
| department.py, workflows.py | forest_rbac.py, auth.py, wildfire_observation.py, wildfire_review.py, wildfire_incident.py, wildfire_response.py, wildfire_closure.py, wildfire_recovery.py | Reuse canonical identity, migration and incident lifecycle. Compare report review, field workflow and CAMPA coverage; do not import SQLite departmental identity or duplicate APIs. |
| readiness.py | statutory_policy.py, deployment_dossier.py, dossier_review.py, specialist_qualification.py | Crosswalk evidence categories and explicit approval boundaries; no duplicated approval service. |
| web/queue.js, test_queue.cjs, web/app.js | edge_outbox.py; existing Next.js forest workspace | Device edge outbox is not equivalent to stakeholder offline capture/replay; map browser queue semantics against existing PWA code before implementation. |
| ecosystem.py, ecosystem_qualification.md, soil/carbon research | Canonical architecture's cross-domain governed evidence interface | Research candidate only; validate methods, licensing, data authority and integration with applicable assurance platform; do not create a parallel credit or MRV authority. |
| National planning research, vendor registers, synthetic datasets, prior reports | Existing ASU/FSI/research and pilot documents | Preserve source provenance; inspect secrets, licensing, sensitive locations, data validity and supersession before selective incorporation. |

### Next gate CON-06B
1. Complete source-level coverage crosswalk of all 125 paths, including research, fixtures, test cases and legacy migrations; screen for secrets, personal data, sensitive ecological locations and licensing.
2. Prioritize conservation-constrained portfolio and robust preparedness kernels: existing sizing is not a substitute for multi-scenario optimization. Preserve bounded exhaustive reference (14 candidates, 12 zones, six scenarios, 24 resource slots), hard conservation constraints, dependency closure, critical demand, infeasibility and deterministic tie breaks. References supplied to the kernel do not establish independent verification.
3. Use existing backend/app namespace, current forest scope/RBAC, synthetic-only API contracts and evidence receipts; no historical SQLite authentication or duplicate application. No live dispatch, procurement, physical actuation or measured conservation claims.
4. Port regression vectors and prove parity in current application, then native PostgreSQL/PostGIS and browser acceptance as applicable. Current artifact-security HOLD and SHAKTI PD-01 non-conformance remain in force.

Status: historical source recovery and fresh local regression complete; full functional equivalence and integrated source preservation OPEN. No source code import, merge, deployment, procurement, new branch or production data access in CON-06A.


## CON-06B — Preparedness pure-kernel port (7 December 2026)

Historical source: Batch 26 b80ec3fd4a2aa2e12cbb6f483d33cbcb40c0c381. Integrated target parent: 2cc229d942eae4faca56667f57cf7f31a79841f2. Seven source/test files transferred as exact Git blobs verified against the independently tested local port. No new dependencies, API, migration, data store, authentication system, external model or service.

| File | Git blob SHA |
|---|---|
| `backend/app/preparedness_combinatorial.py` | `ff7e99a5dd928149b7c79bf77e4930b931c0104e` |
| `backend/app/preparedness_conservation.py` | `b208eea6caef234746a5c8aaaa09477039282068` |
| `backend/app/preparedness_wildfire_planner.py` | `55334bd31cd2ba0830989df4ac7842abab259d50` |
| `backend/tests/test_preparedness_boundaries.py` | `d30f121c2a25d9f735f9298ebd0bed57b45704ff` |
| `backend/tests/test_preparedness_combinatorial.py` | `07763b62ec3826cc8421f9f63f841f18bf67e3aa` |
| `backend/tests/test_preparedness_conservation.py` | `c9c527c2e52bdb502747c20a53f91a2a06da63e5` |
| `backend/tests/test_preparedness_wildfire_planner.py` | `7697fc25c3990692481ec643b7ebd14308bfb7f4` |

Adaptations: package-relative imports; synthetic-only checks in base solver and preparedness planner; bounded habitat graph at planner boundary. Historical 53 pure tests retained; four additional tests cover false/nonboolean synthetic inputs, base-solver rejection, habitat size and infeasible authority flags. Legacy SQLite/API tests excluded. Fresh local discovery 57/57 passed, and patch applied to a clean temporary worktree with 57/57 passed again (one trailing blank-line whitespace warning). Run from backend: `python -m unittest discover -s tests -p 'test_preparedness*.py' -q`.

Source package and patch are archived as `ARANYA_CON06B_preparedness_candidate.zip` (SHA-256 ac3616768aa1902d5418f4480be4a473125464ad5bbdfa96708ecb5b3f78eca8). All 125 historical paths inventoried; non-ported paths remain in the recovered bundle pending detailed disposition.

This is a pure internal reference engine only. It does not expose a route or grant dispatch, procurement, operational or conservation authority. Declared scenario failure groups, coverage, resource readiness, ecological evidence and reviewed flags are fixture inputs, not independently verified facts. Exact search is bounded, not a national-scale optimizer; CPU deadline, authenticated scoped request/evidence boundary, licensing review, scientific validation, production security and native acceptance are open. Do not use real data or enable a production path. Full historical equivalence is not established. Existing ASU site sizing and all current migration/identity contracts remain unchanged.

Next CON-06C: validate exact-head CI; design strict synthetic scoped service contract with existing forest authorization and server-owned evidence/provenance, measured computation bounds and independent verification; compare existing planning UI; add browser and adversarial acceptance before any integration claim. Production HOLD and PD-01 non-conformance retained. No merge/deployment/field activation or expenditure.


## CON-06C — Scoped fictional preparedness preview (7 December 2026)

Adds a non-persistent POST under the existing site-design router, /api/v1/forest/units/{unit_id}/site-design/preparedness, and a sibling panel in the existing forest planning workspace. The existing development/test-only simulation mount, dossier:submit role and current active organization/user/unit/context/dossier grants are reused; no new authority or persistence is created. Strict inputs are the three server-owned fictional profile names and an integer INR budget 0–3,000,000. No caller-supplied evidence, locations, impacts, candidates or graph accepted. Server hashes fixture, scoped input and result; these are reproducibility references, not signatures, immutable custody, measured performance or independent verification. Fixed fixture has ten candidates before screening, three zones, three scenarios and three resource slots. A nonblocking process-local semaphore limits concurrent calculations to one; distributed quotas, hard deadlines and performance measurement remain open. Current database grant check held through calculation. No real-world dispatch, procurement, activation or conservation claim. Test additions cover deterministic reference, infeasible case, malformed/forged input, scope, current revocation, busy and simulation-disabled boundaries. Integrated CI, native database and browser acceptance pending; no test success claimed at this commit. Production HOLD remains.


## CON-06D — Native preparedness browser acceptance candidate (7 December 2026)

Extend the existing disposable PostgreSQL/Chromium forest acceptance, not a new browser harness. Validate the exact central-dry fixture, displayed 80.00% weighted model readiness and INR 2,000,000 fictional cost, digest references, infeasible budget and removal of stale successful results, forged dispatch input and cross-unit denial, current dossier grant revocation while the UI remains mounted, restoration in a finally block, and session/disconnect cleanup. The mutation helper requires integrated lab, simulation, test environment and aranya_lab database/current_user, and changes only the existing synthetic field grant with an expected-state check. No production data or credentials. This commit adds acceptance coverage; passing results must be verified from exact-head workflow. Production HOLD retained.


## CON-06E.1 — Session-only field observation retry candidate (7 December 2026)

Historical web/queue.js and its eleven regression cases use password-derived encryption and a different account/event contract. Do not import that identity/password system or silently persist sensitive data in localStorage. Current wildfire_observation.py already provides scoped idempotency, reserved ID rejection, active role/grant checks, conflict rejection and authoritative observation-only receipts. Reuse that API and existing form. Add a bounded 20-item in-memory synthetic session queue with exact content, same-reference conflict detection, manual retry, receipt checks, explicit discard, no auto replay and no stored credentials. A failed/denied or ambiguous response retains the queued item. Session disconnect/reload discards volatile drafts; this is not durable offline capture. Current PWA neutral-shell cache remains unchanged. No new API, migration or database. Independent browser acceptance, race/concurrency hardening, secure persistent storage and authenticated offline reopen are outstanding. Historical encrypted queue remains preserved in Batch 26. Production HOLD.

### CON-06E.1 — Restricted route contract correction and retry acceptance

CON-06D CI passed, but [native runtime run 47768888293](https://github.com/vishaltradewinds/Aranya/actions/runs/47768888293) failed before Chromium at restricted_runtime_probe.py:336, constructing the actor-bound departmental app. Source inspection found the new preparedness route absent from FIELD_ROUTES, causing exact-route inventory mismatch. Reconcile that explicit field-only route with five native actor API checks; reviewer app still has no such route, no grants or SQL privileges added. Also add synthetic browser queue test for network abort, retained exact draft, successful retry and authoritative receipt. This is a source-level root-cause correction and acceptance candidate; exact-head native pass remains required. No full durable offline or production claim.


## CON-06E.2 — Historical scientific and sensor fusion reconciliation (7 December 2026)

Recovered Batch 26 commit b80ec3fd4a2aa2e12cbb6f483d33cbcb40c0c381: fresh isolated execution `python -m unittest test_fusion test_scientific test_ecosystem -q` passed 52/52 historical tests. No source data or external references were revalidated in this batch. Existing signed receipt assembly, scientific input inventory, independent review, FSI fixture adapter, deterministic advisory verification and scoped spatial API remain canonical.

Historical fusion.py used uncalibrated normalized scores, source IDs, 250-m proximity and sensor freshness cutoffs; these do not establish calibrated detection, independent acquisition or position at event. Do not copy scores, physical distance or freshness thresholds into the current synthetic local-grid system. Retain only the 300-second illustrative temporal review comparison between distinct key IDs and device roles on already scoped canonical signal receipts. Exclude inactive credentials, dismissed observations and numeric-only frames, reject duplicate or malformed identities, normalize UTC, cap input at 100 and pair details at 100 while preserving exact pair counts. Add a versioned nested review-context projection to the existing scientific_inputs response. It cannot declare fire, confidence, danger, independent acquisition, co-location, calibration, dispatch or physical authority. No new route, data store, dependency or privilege. The current approved-method HOLD is unchanged. Ten new regression cases cover temporal reference, exclusions, determinism, malformed inputs, bounded details, empty input and scoped integration; fresh integrated CI pending.

Historical scientific.py district retrospective aggregates, satellite identity/date normalization, Wilson intervals and carbon source discrepancy audit remain research-only until source provenance, source-specific method contracts, uncertainty and licensing are reviewed. No real satellite feed, carbon stock or credit claim authorized. Historical ecosystem.py requires separate evidence and method crosswalk, including RupayKg interoperability where appropriate. Production HOLD retained.


## CON-06E.3 — Historical geographic ingestion reconciliation (7 December 2026)

Recovered Batch 26 at b80ec3fd4a2aa2e12cbb6f483d33cbcb40c0c381: local `python -m unittest test_ingest test_spatial_assets -q` passed 48/48 historical tests. Historical ingest.py uses FIRMS-style VIIRS acquisition identities, WGS84 polygon masks, duplicate/conflict handling and boundary ambiguity; spatial_assets.py has fictional latitude/longitude asset positions and manual heartbeat/SQLite identity. These are not official forest boundaries or operational evidence. Existing scoped synthetic PostGIS containment, canonical signed device registry, measurement monitor and immutable FSI source register supersede the old application paths.

Port only the evidence-review principle, not the historical database, WGS84 fixtures, thresholds or geographic assumptions. Add a nested versioned location review on the existing satellite comparison response, operating on canonical stored fixture bytes and current scoped synthetic envelope. It identifies interior and boundary alert IDs and coincident groups by declared sensor type, normalized UTC instant and local-grid position. These are NOT established acquisition identities: the fixture lacks satellite/platform and source-product version lineage. Preserve every source row; no inferred duplicate deletion, conflict resolution, incident merge, jurisdiction, geographic location or historical positioning claim. Six new regression cases cover coincidence, boundary, differentiation, malformed/outside envelope and existing authorized register integration. No new routes, dependencies, database or authority. Exact-head qualification pending.

Remaining ecosystem research crosswalk: ecosystem.py fixed-depth fine-earth soil carbon, half-hour NEE interval coverage and candidate-methodology screening are research-only. No port of an MRV credit authority. Establish source/method rights, review units and uncertainty, maintain separate method validity and verification, and use a governed evidence handoff to RupayKg only after the applicable methodology and authority are validated. Historic soil and flux data remain in the recovered archive; no real data imported. Real FIRMS/FSI schema and delivery access, authoritative polygon rights/CRS and cross-file correction semantics remain OPEN. Production HOLD retained.


## CON-06E.4 — Ecological research arithmetic and evidence boundary (7 December 2026)

Historical Batch 26 ecosystem.py and test_ecosystem.py: fresh local 21/21 historical regression cases passed. The historical handoff accepted a caller-supplied result and claimed source hash; do not import that trust boundary or stale methodology screening codes. Add an internal pure synthetic ecological research contract in backend/app/ecological_research.py. Compute fixed-depth fine-earth soil stock and supplied half-hour NEE integration from exact bounded UTF-8 JSON bytes, with strict fields, duplicate JSON key rejection, unit/sign/time/quality checks, no gap filling or extrapolation, and SHA-256 of actual bytes and resulting content. Input bound 512 KiB, maximum 1,488 half-hour intervals; numeric format bounds are not instrument limits. No source authentication, chain-of-custody, method approval, stock change, equivalent-soil-mass correction, uncertainty determination, field validation, issuance or real-data transfer. Synthetic identifiers do not prove data is fictional. The module is not mounted on an API or a browser; no persistent store or network calls. Preserve historical 21 tests in the recovered bundle; new candidate acceptance includes reference arithmetic, malformed data, incomplete coverage, source/result identity and authority denials.

Cross-platform policy: ARANYA retains forest ecological observation and evidence preparation; RupayKg retains canonical carbon MRV, methodology governance, verified accounting and credit-related authority. Any future connector requires scoped authorization, source rights, verified provenance, data minimization, versioned method applicability, independent verification, replay/receipt contract and approved recipient interface. No external write, API credentials, live handoff or changes to RupayKg in this batch. Historical BEE/ICFRE and other research references not revalidated here; no current regulatory claim.

Exact previous head d5df82ee984a7ee1695881eb5522dd23fd371a3e: CI 47770357824 and native runtime 47770357827 completed successfully; artifact gate still unresolved at inspection. New ecological candidate tests not yet qualified on integrated CI. Production HOLD.


## CON-06E.5 — Scoped ecological workspace preview (7 December 2026)

Mount only server-owned fictional soil-stock, complete flux and incomplete flux fixtures in the existing simulation-only site-design router at POST /api/v1/forest/units/{unit_id}/site-design/ecology. Strict closed fixture name input; no measurements, source hashes, caller results or transfer/credit flags accepted. Reuse current organization/unit/actor/role and active dossier/context grants and PostgreSQL locks, with no permission expansion. Update actor-bound field route allowlist and add five restricted PostgreSQL/API checks; reviewer app continues to deny the endpoint. Bind report source and content references to current actor scope through SHA-256 (not signed custody or source authentication). Add existing field workspace panel, input-change cleanup, clear incomplete-coverage HOLD, native Chromium scenarios and session cleanup. Fifteen new parameterized API cases cover fixture/digest reference, current revocation, forged inputs, role/scope and simulation-disabled denial. No real data, persisted ecological evidence, statutory approval, transfer, RupayKg write, new database, dependency or deployment. Existing method HOLD and production HOLD remain. Exact-head CI and native browser execution still required.


## CON-06E.6 — Explicit encrypted persistent draft backup candidate (7 December 2026)

Previous ecological workspace head 83566fc4624133e8b8f6010ffc5fe4c093d793a2: application CI 47772225844 and native runtime 47772225798 passed; artifact gate 47772225825 failed. Retain production HOLD.

Extend current authorized manual observation history with a stable server-computed actor/organization/unit/role scope digest; no new permission, endpoint or store. Add browser-native Web Crypto AES-256-GCM (128-bit authentication tag, random 96-bit IV and 128-bit salt) and PBKDF2-SHA256 600,000 iterations; explicit user-held separate passphrase, bounded 128 KiB ciphertext envelope and 20 exact synthetic drafts. The encrypted payload binds to authenticated history scope plus browser/API origin. Fresh online history authorization required before restore; wrong passphrase, wrong scope, damaged file, duplicate references, conflicts and over-capacity restore fail without replacing the existing queue. No stored tokens, credentials, plaintext localStorage/IndexedDB, background replay or new identity subsystem. Downloaded encrypted file is a user-managed persistent snapshot, not automatic PWA storage or offline login; old files can contain acknowledged drafts and must be managed manually. Replaying the same original draft still relies on server idempotency and current authorization. This is synthetic-only; no real departmental evidence or sensitive locations. Offline application shell, secure platform key custody, multi-tab coordination, stale backup retirement, independently qualified cryptography and production operation remain open. Add backend scope regression; native encrypted backup browser qualification to follow. No test pass claimed at this new head.

### CON-06E.6 — Native backup acceptance candidate

Extend existing native Chromium acceptance with encrypted download inspection (no fixture passphrase, token, event ID or note plaintext), cleared passphrase input, reload and fresh authorized reconnect, wrong-passphrase rejection, authenticated-ciphertext tamper rejection, exact duplicate backup restore without queue duplication, and 200 replay with identical prior authoritative receipt. These scenarios are committed, not yet executed at this head. Wrong authenticated scope, conflict/capacity and multi-tab handling still require dedicated adversarial coverage. No production data.

## CON-06E.7 — Adversarial encrypted recovery qualification candidate (7 December 2026)

Add 16 direct Node regression cases for randomized encryption, exact roundtrip, wrong scope and web/API origins, wrong passphrase, salt/IV/ciphertext tampering, malformed/oversized envelope, insecure/noncanonical scope, loopback fixture, password/empty set, atomic conflicts, duplicate IDs, combined queue cap and synthetic-only fields. Node supplies the secure-context flag for this harness; native Chromium remains the separate real browser qualification. Existing CI now executes these tests against the actual TypeScript module. Tighten scope encoding to the exact canonical origin pair and lowercase server digest; reject nonsecure nonloopback origins. Recheck current server authorization after decryption before restoring drafts. No new permissions or dependencies. Backup authenticity is not server-signed custody, and a holder of the passphrase can generate altered drafts; every submission remains subject to authoritative API validation and review. Multi-tab synchronization and full offline reopen remain open. Prior artifact scan 47772225825 failed; observed Debian OS package findings without fixed versions and diagnostic setuptools finding, with Wolfi API candidate passing independently. No scanner waiver, production base replacement or release authorization. Current acceptance pending.


## CON-07.1 — Exact paired runtime evidence gate (7 December 2026)

Reviewed artifact qualification run 47772225825 (artifact-security job 146471128001): baseline API scan 48 HIGH findings (47 with no reported fix); baseline web 17 findings (1 CRITICAL, 16 HIGH; none with reported fix); reduced API 47 HIGH findings, all with no reported fix; reduced web 2 HIGH findings with reported fixes. The authenticated OpenSSL overlay candidate scan reported 0 HIGH/CRITICAL findings. Wolfi API qualification passed in the same workflow. These counts are scan finding rows, not unique CVEs, and pertain only to that workflow's exact artifacts, not the latest head. Existing paired Wolfi + patched distroless frontend workflow already verifies exact image IDs, native PostgreSQL/PostGIS, SBOMs, restricted probes and browser workflows. Reuse it instead of creating another container architecture. No baseline gate waived or production base changed.

Strengthen retained candidate manifest: consolidated forest browser suite emits one versioned structured receipt only after completing all assertions and final disconnect. Existing paired-image identity checks remain mandatory. Verifier rejects missing, duplicate, incomplete or unsafe receipt, requiring preparedness/reference/revocation, ecological complete/incomplete, network retry, encrypted reload/restore, wrong passphrase and tamper rejection, authoritative idempotent replay and session cleanup. Explicitly identifies synthetic mode and network fault injection; offline login and production authorization false. Four new verifier test methods (including parameterized denial subtests). This is acceptance evidence from the controlled harness, not independent cryptographic proof of test execution. Current exact-head validation pending. No runtime substitution, branch creation, merge, deployment or image archive retention requested. Production HOLD.

## CON-07.2 — Same-archive security evidence provenance (7 December 2026)

Previous encrypted backup native run 47774144846 passed. Correct a provenance gap: patched frontend scan and SBOM previously used separate Docker saves. Both alternative runtimes now hash the saved archive before scanning, use that same archive for both outputs, verify unchanged digest and Linux/amd64 config identity afterward, and record scanner pin, source commit, image ID and report hashes. Existing candidate manifest verifier requires both receipts and rejects substitutions and mismatched source/image/scanner or authority. Four additional verifier regression methods with denial subtests, including receipt creation and archive tampering. No scanner waiver, new dependency, production base replacement or archive retention. Receipts are controlled-harness evidence, not signed provenance, independent archive restoration or rebuild reproducibility. Exact-head acceptance pending. Production HOLD.

## CON-07.3 — Independent custody evidence revalidation (7 December 2026)

Reuse existing explicit workflow-dispatch-only image retention and separate clean runner restoration, disabled by default. Both producer and restoring runner now rederive the complete candidate manifest from retained evidence (including same-archive scan and SBOM receipts), check exact source checkout, event, run/attempt, platform and lab-only flags; reject evidence substitution and unlisted evidence. Restoration checks the exact four-file custody bundle and checksum inventory and validates both image archives and absence of both image identities before loading either. Reuses existing layer-diff-ID, config digest, runtime user, platform and tag checks. Adds five verifier regression methods. No archive retention dispatched, no additional storage requested, no new runtime architecture or production authorization. A future successful explicit clean-load run proves restoration of the retained image bytes/identities, not independent rebuild reproducibility or signed provenance. Current exact-head test acceptance pending. Production HOLD.


## CON-08.1 — Integrated acceptance baseline and outstanding gates (7 December 2026)

Read-only inventory at e42ee32685b4563fee11c226ff1578353d2b7358: 443 tracked blob paths, 104 backend test_*.py modules directly under backend/tests, 16 frontend test scripts (*.py/*.mjs directly under frontend/tests), 31 Python migration revisions under backend/alembic/versions. Complete recursive tree response, not test counts or proof that every historical capability has been ported. PR #2 remains draft on cto/forest-conservation-reconciliation; main 82dd8945899a9303fa74fba25f9956471a898a06. No new database, branch, merge or deployment.

### Evidence pinned by qualification revision

| Revision | Actual observed evidence | Decision |
|---|---|---|
| 6518c83219d79e3009cda5029b09db46b9e78613 | [CI 47775594165](https://github.com/vishaltradewinds/Aranya/actions/runs/47775594165); backend job 146481992523: 1,830 pytest passes, 3 warnings; 31 candidate-evidence and 11 archive-custody unittest methods passed; frontend succeeded | Application CI passed at this revision only |
| 3494faedde021994667de9fa9f1ea2e46c980b98 | [Native 47774909868](https://github.com/vishaltradewinds/Aranya/actions/runs/47774909868/job/146479766054); structured FOREST_CONSOLIDATION_ACCEPTANCE receipt observed, all required positive flags true; offline_login_qualified and production_authorized false | Consolidated forest browser accepted at this revision |
| d351e09e986747b514ff15adec0192404e8a1025 | [Alternative pair job 146478559504](https://github.com/vishaltradewinds/Aranya/actions/runs/47774541004/job/146478559504); Wolfi zero reported HIGH/CRITICAL findings, paired Chromium, departmental, grant, identity, commercial/epoch and exact mutation acceptance; candidate verifier passed | Earlier synthetic exact pair qualified, not current scan-archive/custody contract |
| d351e09e986747b514ff15adec0192404e8a1025 | [Default artifact job 146478559982](https://github.com/vishaltradewinds/Aranya/actions/runs/47774541004/job/146478559982) failed strict baseline scans and both reduced-runtime steps; clean restoration skipped | Default runtime gate unresolved |
| e42ee32685b4563fee11c226ff1578353d2b7358 | [CI 47775908732](https://github.com/vishaltradewinds/Aranya/actions/runs/47775908732), [native 47775908740](https://github.com/vishaltradewinds/Aranya/actions/runs/47775908740), [artifact 47775908706](https://github.com/vishaltradewinds/Aranya/actions/runs/47775908706) in progress at inspection; frontend succeeded | No complete exact-head acceptance claim |

GitHub PR workflow association is not proof of literal head checkout: inspect checkout provenance/merge tree before transferring results. Counts above are executed test counts from logs for the specified job, not estimates for this revision. Earlier evidence remains historical.

### Integrated capability and residual risk register

| Capability | Current disposition | Required next evidence |
|---|---|---|
| Forest conservation and ASU preparedness | Scoped synthetic planner, no procurement or actuation | Field surveys, approved ecological constraints, real failure model and OEM validation |
| Fire observation through closure/recovery | Synthetic workflow and signed evidence foundation | Approved methods, authorized operational roles and field incident drills |
| GIS / FSI | Scoped local-grid fixture register, coincidence review | Official source agreement, authorized CRS/polygons, acquisition identity and correction semantics |
| Scientific intelligence | Bounded temporal review context, no validated inference | Independent calibration, approved scientific methods, measured false alarm/detection performance |
| Ecology and carbon | Fictional arithmetic workspace; no MRV or credit claim | Verified sources, approved methods, uncertainty and authorized RupayKg evidence interface |
| Field synchronization | Explicit encrypted file recovery after fresh authorization; native receipt replay demonstrated | Offline shell/reopen, device-key custody, multi-tab/device conflict and lifecycle testing; no live data |
| Forest identity | Scoped lab roles and active grants | Canonical managed enrollment authority, persistent session epoch/revocation, production least privilege; resume PC-02.9I/J |
| Nature-based economy | Existing commercial and epoch synthetic acceptance preserved | Managed domain identity and isolation, participant consent, workflow and settlement governance |
| Agentic intelligence | SHAKTI PD-01 historical partial controls | Separate verifier, bounded worker execution, actual model tests, operational evaluation; no full swarm conformance |
| Runtime and dependency security | Earlier alternative pair qualified; default scan failed | Fresh exact-head strict paired scans and same-archive receipts; separately approved baseline replacement or remediation |
| Artifact custody | Full manifest revalidation and preflight code committed | Explicit cost-approved retention, clean-runner restoration; pinned complete build inputs and separate rebuild comparison |
| Operational readiness | HOLD | Statutory permissions, privacy, accessibility/local-language, recovery, field acceptance, independent assurance |

### CON-08.2 priority and decision

Do not add another platform or declare completion based on test count. First close current CI failures, preserve exact paired qualification evidence, review the full historical 125-path disposition register (not yet complete), then return to the highest-priority application gap: managed departmental identity lifecycle and revocation (PC-02.9I/J). Establish statutory enrollment authority, transactional revalidation, migration and database-role acceptance without real-user provisioning. Remaining real-world permissions, field validation, security remediation and governance gates must not be simulated into existence. No production TRL 9, regulatory certification, full PD-01 conformance, main convergence or deployment authorization.


## CON-08.2 / PC-02.9J.1 — Managed departmental identity policy candidate (7 December 2026)

Inspected canonical managed_identity_token.py, managed_identity_resolution.py, auth.py, forest_rbac.py, migrations 0002/0029 and commercial lifecycle reference. Forest account resolution intentionally remains denied: unit/action grants are not enrollment authority or persistent identity epoch. No commercial identity tables are repurposed. Introduce unmounted pure synthetic forest identity lifecycle policy, reusing existing Role/FOREST_ROLES and canonical dual-control pattern. Three bounded transition plans: initial enrollment of an existing inactive unbound canonical account (epoch 0), revocation (increment epoch and deactivate), reactivation (increment epoch and require current proof). No creation of users, grant changes, token issuance, actual issuer configuration or authorization. Two distinct active HQ actors with distinct explicit current action/target-role/request-or-approval delegations, same forest organization and digest-bound timely approval; HQ limitation is a proposed fictional role restriction, not a statutory designation or delegation. Require matching target and proof for activation; revocation does not require an unexpired proof. Reject stale epochs, exhaustion, false authority and unsafe scope. Snapshots are not independently verified by this pure module; an issuer/subject binding derivation, proof verification, authority registry, transactional locks, immutable receipts and database privileges remain future gates. No migration, API, runtime authorization change or actual enrollment. 41 parameterized reference test cases added; exact-head execution pending. Production HOLD.

Next PC-02.9J.2: design authoritative departmental persistence and independently qualified authority bootstrap without self-approval. Preserve fail-closed forest resolver until schema, proof source, epoch advancement and revocation are transactionally validated. Continue complete historical path disposition audit separately. Previous CI and native results remain revision-specific.

## CON-08.2 / PC-02.9J.2 — Isolated departmental identity persistence candidate (7 December 2026)

Previous policy CI 47776697814 passed. Existing canonical migration 0031 and ORM are unchanged: several native/paired qualification workflows pin the current revision, so do not advance the schema before coordinated migration acceptance. Add standalone metadata candidate for seven proposed forest identity tables (delegations, requests, approvals, receipts, bindings, proofs, epochs); canonical users and organizations are referenced, not recreated in application runtime. Composite foreign keys bind action/role/scope to both authorities, approval to exact request, receipt to approval and target, initial binding to executed enrollment, current epoch to exact receipt/binding. Distinct initiator/approver/target constraints and bounded epoch checks. Isolated SQLite tests create only fictional fixture accounts and proposed tables; PostgreSQL DDL compilation is not native execution. 22 proposed test cases; current CI pending. No canonical Base registration, migration installation, production DDL, permissions or resolver activation. Current authority status, approval timing, proof validity, exact before-epoch equality, monotonic current epoch, and target's organization/role must be validated in a transactional executor; static FK/check constraints alone do not establish these. Immutable triggers, PostgreSQL catalog/privilege acceptance, bootstrap and recovery remain open. No real authority or new identity system. Next: freeze candidate in additive migration and coordinate every schema-head gate, install immutable protection and native migration/recovery tests before exposing resolver. Production HOLD.

## CON-08.2 / PC-02.9J.3 — Additive canonical forest identity migration (7 December 2026)

Previous schema candidate CI 47777285088 succeeded. Freeze independent 0032_forest_identity migration from candidate metadata and register the seven tables in existing canonical Base. Explicit PostgreSQL PUBLIC revocation, immutable row/truncate protections for requests, approvals, receipts and bindings, SQLite row guards, destructive downgrade denied; no account or delegation bootstrap. Update identified hard-coded migration-head gates in lab/artifact/paired and recovery scripts, extend general backup manifests to the seven empty forest identity tables and restored guard count to 70. Existing commercial historical recovery subsets remain intact. Upgrade replay and ownership probes retained; add rollback-only PostgreSQL 16 empty-schema/catalog/14 privilege denial/truncate probe in native and Wolfi jobs. Independent migration/ORM DDL parity and SQLite migrated schema mutation regressions. Native populated forest identity recovery, transaction executor, proof authenticity, monotonic epoch advancement, real delegation bootstrap and resolver activation remain unqualified. No deployment, actual database migration or production authority. Current CI/native/artifact acceptance pending; inspect remaining hard-coded assumptions if a run fails. Production HOLD.

## CON-08.2 / PC-02.9J.4 — Transaction-bound synthetic forest identity executor (7 December 2026)

Add unmounted PostgreSQL-only executor guarded by integrated lab/test/simulation, verified disposable database identity, exact synthetic-fi-org and synthetic-fi-prefixed actors/requests. Locks organization, stored request/approval, sorted current canonical actors and delegations, epoch/binding and proof; uses database wall clock after acquiring locks. Recomputes request digest, rejects existing receipts rather than reexecuting, checks highest recorded epoch, calls existing pure policy, and atomically writes immutable receipt, binding/current epoch and canonical active state inside savepoint. No caller-supplied snapshots or time, no API, grant changes, token issue, live proof authentication or real account provisioning. Native rollback-only fixture stages three transitions and four denials (replay, stale epoch, revoked authority and revoked proof), checks current state, exact ledger count and post-rollback absence. Existing migration 0032 qualification was still running when this batch began; current native execution pending. Concurrent independent transactions, failure injection, populated durable backup/recovery, restricted executor privileges and managed resolver remain open. Organization lock serializes this fictional executor only, not arbitrary SQL or legacy writers. No production database changes. Production HOLD.

## CON-08.2 / PC-02.9J.5A — Native failure remediation and late transaction rollback (7 December 2026)

At ecc4b94 application CI 47778728134 passed, but native job 146492209579 failed on initial receipt INSERT rowcount assertion (executor line 96). Replace driver-dependent DML rowcount check with exactly one PostgreSQL RETURNING row for every write. Migration 0032 native job 146490774063 and paired candidate job 146492215633 reached existing commercial qualification but failed obsolete literal 0031 checks in commercial_review_grant_persistence_native_lab.py and commercial_review_grant_canonical_execution_lab.py. Update those and the two head assertions in commercial_review_grant_recovery_lab.py; preserve deliberate historical upgrade to 0030. Add native injected late failure using a disposable transaction-local test trigger on the synthetic target's canonical user update, require SQLSTATE 23514 and absence of partial receipt, binding, epoch and activation before removing the trigger and retrying the same enrollment. No security gate bypass, migration rewrite, new authority, real account or production changes. This batch remedies observed failures; current native and paired qualification must be rerun before any claim of success. Concurrent committed transactions and populated backup recovery remain next; default artifact gate separately failed strict scans. Production HOLD.
