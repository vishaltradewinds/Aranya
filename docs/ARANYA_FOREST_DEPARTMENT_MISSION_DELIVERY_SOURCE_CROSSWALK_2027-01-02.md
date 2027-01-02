# ARANYA Forest Department mission delivery — source crosswalk and engineering closure plan

**Date:** 2027-01-02  
**Repository:** `vishaltradewinds/Aranya`  
**Branch / PR:** `cto/spatial-postgis-qualification` / PR #3  
**Status:** source-level review and planning; not operational acceptance  
**Release posture:** PRODUCTION HOLD / NO-GO

## 1. Mission acceptance frame

ARANYA's Forest Department domain is intended to be an institutional digital nervous system for authorized personnel to observe, understand, prioritize, plan, coordinate, execute, verify and improve conservation and departmental operations. Wildfire is an initial software-first workflow, not the whole product.

The system must never:
- turn an application role into a statutory appointment or delegation;
- turn an observation, model output, sensor reading or software receipt into an incident finding or official decision;
- treat synthetic geometry, virtual telemetry or fixture data as a real location, device, forest asset or official source;
- infer ecological outcomes from activity counts or unverified claims;
- share Forest Department identity, permissions or protected data with the nature-based economy by default.

Evidence classes must remain distinct: intended, synthetic, claimed, documented, independently reviewed, authority-verified and outcome-verified. These states are not interchangeable.

## 2. Source evidence reviewed

The following source files were inspected at the current PR branch head:

| Source | Directly observed behavior | Mission interpretation |
|---|---|---|
| `backend/app/main.py` | Release-authority validation and DB initialization occur in lifespan; forest and economy route exposure is selected from runtime flags; advanced wildfire, device, gateway, spatial and dossier routers are mounted only in development/test with simulation enabled. | Router availability is not proof of production operational workflows. The advanced Forest lifecycle is currently a simulation qualification surface. |
| `backend/app/forest_context.py` | Context query joins forest unit, organization, context grant and active user; constrains organization type, role and active state. | Useful scoped read foundation. It is not proof of institutional appointment/delegation, DB-enforced RLS or source-wide transaction policy. |
| `backend/app/auth.py` | Managed Forest identity path verifies issuer/key configuration and resolves current session through database-backed resolver. If not in managed mode and no managed issuer/key configuration exists, Forest principal decoding can fall back to the legacy HS256 application token path. | Deployment-profile enforcement must prove that every managed/production Forest deployment uses the managed identity path and cannot silently fall back. |
| `backend/app/wildfire_observation.py` | Observation intake requires `simulated: true`, writes `simulated=true`, and returns `OBSERVATION_ONLY`; it does not create confirmed incidents. | Correctly bounded synthetic intake. It is not live field observation acceptance or operational incident creation. |
| `backend/app/spatial_workspace.py` | Uses `ARANYA-SYNTHETIC-LOCAL-GRID/1`; response explicitly says geographic location is not verified and physical activation is not authorized. PostgreSQL path checks PostGIS but uses SRID 0 for local synthetic coordinates. | Must not be presented as authoritative GIS, legal forest boundaries, beat/compartment geometry, GPS or field coverage. SRID 0 is a lab coordinate space, not the production CRS decision. |
| `backend/app/spatial_assessment.py` | Deterministic evidence assembly, synthetic state, no confidence score, and explicit non-operational flags; imports fixture-based FSI comparison. | Evidence aggregation is not fire inference, official satellite alert verification or incident command. |
| `backend/app/evidence_objects_api.py` | Writes pending metadata, commits, uploads object to S3, then finalizes metadata in a separate commit; failure paths retain pending/failed states. | Honest partial-failure handling exists, but database/object storage are not atomic. Needs an idempotent reconciliation worker, orphan detection, retries, custody/retention controls and independent authorization of object access. |
| `backend/app/db.py` | Shared SQLAlchemy Engine/session infrastructure and ORM models exist. | Not proof that every route, worker, script and object store operation shares one trusted request transaction or that DB privileges/RLS enforce all boundaries. |

## 2A. Source change delivered after review

**F-TRUST-01 — legacy Forest identity fallback restricted**

Commit `e2545a9e0993e72212f3fde03ac201c8578bb2e4` changes `current_forest_principal` so the legacy HS256 token path is reachable only when both `ARANYA_ENV=test` and `ARANYA_SIMULATION=true`. Any other runtime without managed Forest identity configuration now returns an availability error; partial managed configuration continues to fail closed. The managed path remains issuer/key based and resolves the current account through the database-backed resolver.

This is a source-level guard only. It has not been tested, deployed, or validated against every workflow/environment configuration. It does not provision identities, approve issuers or keys, establish statutory authority, or replace transaction-bound authorization. The test-only fallback is not production identity.

## 3. Priority engineering closure tracks

### P0 — Institutional trust, identity and authority

**F-TRUST-01 — Forest identity profile lock-down**

Current gap: legacy HS256 fallback remains in `current_forest_principal` when managed identity environment configuration is absent and runtime is not recognized as managed.

Required engineering outcome:
- deployment profile explicitly declares Forest identity mode;
- production/staging Forest mode fails closed unless managed issuer, key set, audience and current-account resolver are configured;
- legacy synthetic identity is available only in explicitly isolated test/simulation profiles;
- no managed identity failure falls back to HS256;
- issuer/key rotation, key ID, audience, issuer, tenant, session revocation and stale membership behavior are versioned and auditable.

Acceptance evidence: source call-site crosswalk, negative tests for missing/malformed issuer/key configuration and fallback attempts, token replay/expiry/revocation tests, and environment configuration evidence. No change to live identity settings is authorized by this document.

**F-TRUST-02 — Authority is not a role**

Current gap: Forest RBAC and context grants provide application-level access, not a legally effective appointment/delegation.

Required engineering outcome:
- effective-dated authority instruments, jurisdiction, role/function, scope, source document digest, issuer and revocation reference;
- separate application permission from statutory decision authority;
- two-person/independent approval where the relevant instrument or policy requires it;
- AI, application administrators, vendors and software receipts cannot grant statutory authority.

Acceptance evidence: competent department-approved authority model and source register; legal/administrative review; expired, revoked, out-of-jurisdiction and over-scoped negative tests.

**F-TRUST-03 — Transaction and DB enforcement**

Current gap: shared Engine/session infrastructure is not proof of one trusted request-scoped UoW or DB-enforced domain/object isolation.

Required engineering outcome:
- canonical transaction/UoW for protected Forest actions;
- current identity, active membership, unit grant and action authority rechecked in the same transaction as state change;
- explicit lock/serialization strategy for approval and revocation races;
- DB roles, grants, RLS, object ownership and worker credentials independently mapped;
- no route-local or background-worker bypass.

Acceptance evidence: source-wide route/worker/script-to-transaction/principal map, object-by-object DB privilege/RLS matrix, rollback/commit/cancellation/revocation tests and live catalog evidence after separate authorization.

### P1 — Departmental operational workflows

**F-OPS-01 — Wildfire workflow separation**

Current gap: observation intake and advanced workflow routers are simulation-only; simulated observations cannot become operational incidents by state promotion.

Required engineering outcome:
- separately authorized live observation sources and manual field reports;
- source authenticity, capture time, received time, location uncertainty, data quality and custody;
- independent review and competent command decision reference;
- response planning and assignment proposal, execution evidence, closure and recovery follow-up;
- no incident confirmation or dispatch from AI output alone;
- explicit distinction between operational incident records and synthetic qualification fixtures.

Acceptance evidence: approved operational SOP and authority matrix, end-to-end state/event contract, field user acceptance, incident decision references and independent evidence dossier.

**F-GIS-01 — Authoritative geospatial foundation**

Current gap: current workspace is a synthetic local grid. No authoritative GIS data or legal geometry is established by the inspected code.

Required engineering outcome:
- stewarded catalogue for each layer: source authority, license, CRS/SRID, datum/epoch, scale/resolution, positional accuracy, capture/effective date, lineage, sensitivity and permitted use;
- explicit CRS transformations and coordinate validation;
- versioned forest divisions/ranges/beats/compartments and protected-area boundaries only from approved authoritative sources;
- uncertainty and stale data shown to users;
- spatial joins and analytics must preserve source and geometry version;
- no conversion of synthetic grid coordinates into geographic coordinates.

Acceptance evidence: written data-sharing permission, source dataset checksums and provenance, GIS steward approval, known-control-point acceptance and independent spatial QA.

**F-DEVICE-01 — Physical field systems**

Current gap: virtual ASU, signed virtual telemetry, lab MQTT, gateway diagnostics and synthetic device-health paths are not physical commissioning.

Required engineering outcome:
- device identity and PKI, secure provisioning, serial/asset inventory, tamper controls, calibration, installation custody, firmware and vulnerability management;
- field-site safety, network resilience, monitoring, support and decommissioning;
- revocation and compromised-device containment;
- operational command remains a human/authorized institutional decision.

Acceptance evidence: OEM/installer records, calibration certificates, commissioning sign-off, device security review, field reliability and incident-response drills.

**F-EVID-01 — Evidence object custody**

Current gap: S3 object writes and DB metadata commits are separate. Existing pending/failed states are useful but require durable recovery.

Required engineering outcome:
- idempotent upload intent and content-addressed object identity;
- durable outbox/reconciliation worker with retry limits and dead-letter review;
- object orphan detection, metadata/object mismatch detection and recovery;
- malware/content validation, MIME and file-type verification, size limits and safe preview;
- per-domain bucket/prefix policy and short-lived scoped access;
- retention/legal hold, correction/supersession and export history;
- no public or guessed object URL access.

Acceptance evidence: object custody threat model, recovery tests for every crash boundary, authorization tests, audit evidence and storage retention approval.

**F-OFFLINE-01 — Field/offline operations**

Current gap: app-shell caching or backup is not a complete authenticated offline workflow.

Required engineering outcome:
- encrypted local evidence queue and device-bound keys;
- idempotent event IDs, monotonic sequence/counter and signed sync envelopes;
- revocation and device-loss handling, conflict resolution and duplicate prevention;
- bounded data retention and remote wipe where legally/technically appropriate;
- no offline action that purports to exercise authority unavailable to the user.

Acceptance evidence: offline/low-bandwidth field trials, device-loss/replay/revocation/conflict tests and Department IT/security approval.

### P2 — Whole-of-mission breadth and outcome assurance

**F-PORT-01 — Beyond wildfire**

The mission portfolio includes forest protection, biodiversity, wildlife, habitat, plantation, nursery, CAMPA, restoration, working plans, assets, personnel, community participation, research and ecological outcome assurance. These must be separately scoped product capabilities with accountable owners and source evidence. A menu item, model or dashboard is not an implemented workflow.

For each capability define: actor, lawful purpose, authoritative source, lifecycle, decision authority, evidence class, spatial/data requirements, offline requirements, measurable output and independent acceptance authority.

**F-OUTCOME-01 — Ecological outcome assurance**

Required engineering outcome:
- baseline and intervention design;
- scientifically valid indicator and sampling protocol;
- time-bound, spatially explicit observations;
- independent field/research verification;
- uncertainty, confounders and attribution limits;
- transparent negative findings and correction history.

No hectares protected, biodiversity gain, fire reduction, carbon benefit or livelihood improvement may be claimed from software activity metrics alone.

**F-ECON-01 — Nature-based economy trust separation**

The economy domain must remain complementary but independently governed. Forest Department protected data, identities and decision authority do not become commercial inputs by default. Community participation must account for rights, consent, benefit-sharing, grievance and legitimate source/claim verification.

Acceptance evidence: domain-specific threat model, approved data exchange contracts, community and rights-holder consultation, grievance and benefit-sharing process, and separate commercial/legal acceptance.

## 4. Ordered implementation programme

1. **P0 trust freeze:** identity profile, authority register, UoW, database role/RLS and domain-boundary contracts.
2. **Evidence custody:** object lifecycle, reconciliation worker, retention and export integrity.
3. **Authoritative data foundation:** GIS catalogue, source agreements, CRS/accuracy and provenance.
4. **One departmental flagship:** end-to-end wildfire loop with no synthetic-to-operational promotion.
5. **Field readiness:** offline workflow, device lifecycle, safety and support.
6. **Portfolio expansion:** biodiversity, wildlife, habitat, restoration, assets, personnel and community workflows.
7. **Outcome assurance:** independently designed ecological indicators and longitudinal verification.
8. **Nature-based economy:** rights-respecting, separately governed network-to-network workflows and explicit data exchange.

## 5. Validation and approval gates

The current instruction is engineering first, validation later. Accordingly, this document does not authorize tests, builds, typechecks, CI, migrations, DB/catalog queries, API/browser probes, containers, scanners, provider calls, device activation, field activity, external integration activation, identity provisioning, procurement, staging/production changes, merge or deployment.

After an engineering freeze, validation requires a separate explicit authorization. Institutional, legal, scientific, data-owner and field acceptance cannot be supplied by the engineering team or inferred from passing tests.

## 6. Current disposition

- No requirement in this document is marked ACCEPTED.
- The inspected source supports useful foundations but does not establish an operational Forest Department nervous system.
- Synthetic wildfire/spatial/device workflows remain synthetic.
- Institutional authority, production identity, complete DB isolation, authoritative GIS, physical device commissioning, offline field acceptance, statutory decisions and ecological outcomes remain open.
- PR #3 remains draft/open/unmerged; production and release remain HOLD / NO-GO.


**F-TRUST-02 design artifact:** `docs/ARANYA_FOREST_INSTITUTIONAL_AUTHORITY_CONTRACT_2027-01-02.md` defines the proposed authority-instrument, jurisdiction, delegation, lifecycle, decision-evidence and acceptance gates. It is explicitly non-authoritative pending competent Department/legal approval; it does not create an operational authority register.


**F-TRUST-03 / F-TXN-01 progress:** `backend/app/forest_authorization.py` provides the first shared transaction-local Forest action guard, now consumed by synthetic observation history and submission. The route audit is `docs/ARANYA_FOREST_TRANSACTION_BOUND_AUTHORIZATION_ROUTE_AUDIT_2027-01-02.md`. This is partial source implementation only; other simulation routers, transaction-local managed identity/session revocation and worker/script entrypoints remain open.


**F-TRUST-03 / F-TXN-01 further progress:** the shared Forest transaction-local authorization guard now covers synthetic observation intake/history, wildfire review queue/review decisions, synthetic incident opening, response assignment, closure, recovery assessment and lifecycle action-grant projection. Execution remains assignment-bound with its own in-transaction active-assignee check. See `docs/ARANYA_FOREST_TRANSACTION_BOUND_AUTHORIZATION_ROUTE_AUDIT_2027-01-02.md` for precise coverage and residual gaps. Managed identity/session revocation remains outside the route transaction; non-wildfire simulation routers and non-HTTP entrypoints remain open. No validation run.
