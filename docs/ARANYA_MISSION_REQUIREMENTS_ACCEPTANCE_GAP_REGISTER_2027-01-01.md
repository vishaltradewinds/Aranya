# ARANYA mission requirements and acceptance gap register — 1 Jan 2027

## 1. Purpose and control status

This register converts `docs/ARANYA_MISSION_ALIGNMENT_REPOSITORY_AUDIT_2027-01-01.md` into a traceable delivery contract. It defines what must be true for ARANYA to fulfil its mission, where the current repository evidence points, what remains missing, who has the legitimate acceptance authority, dependencies, and objective evidence required to close each gap.

**Canonical aim:** intelligent forest, biodiversity and nature-based economy infrastructure — “Preserve. Protect. Regenerate. Empower.” The Forest Department domain is the institutional digital nervous system; the nature-based economy is a complementary network-to-network domain. They share a product foundation, not identities, permissions, protected data, statutory authority or deployment trust.

**Current release posture: PRODUCTION HOLD / NO-GO.** This is a requirements and source-level planning artifact, not an implementation, security certification, statutory opinion, deployment authorization, field approval or outcome claim.

### Change and execution boundaries

- Repository: `vishaltradewinds/Aranya`.
- Work only on existing branch `cto/spatial-postgis-qualification`, within existing PR #3 (base `cto/forest-conservation-reconciliation`).
- Keep PR #3 open, draft and unmerged.
- No main-branch changes, merge, deployment, production/staging configuration or database mutation, migration execution, identity provisioning, external integration activation, procurement, device activation, live field activity or institutional representation without explicit approval.
- No tests, builds, typechecks, CI runs, migrations, database/catalog queries, API probes, browser checks or external service probes are authorized by this register. Engineering freeze and explicit validation authorization remain prerequisites.
- Treat all synthetic/simulated records as synthetic. A designed control is not an implemented control; an implemented control is not a verified control; a software receipt is not institutional acceptance.
- “Owner” below means the accountable delivery role to be assigned by the project; it does not imply that a government department, officer, vendor or individual has accepted responsibility.

## 2. Status vocabulary

| Status | Meaning |
|---|---|
| VERIFIED_SOURCE | Directly supported by inspected repository source/documentation; not necessarily runtime-verified. |
| PARTIAL_SOURCE | Some source or design exists, but acceptance conditions are incomplete. |
| DESIGN_ONLY | Documented target or proposed contract; implementation not established. |
| SYNTHETIC_ONLY | Workflow/data path is deliberately simulated and not operational. |
| NOT_ESTABLISHED | No sufficient repository evidence of the required capability. |
| BLOCKED_EXTERNAL | Requires competent institution, data steward, legal authority, provider or field evidence unavailable to engineering alone. |
| NOT_TESTED | Validation intentionally not performed under current execution gate. |
| ACCEPTED | May be set only when the specified evidence exists and the named competent authority has accepted it. No row is ACCEPTED at creation. |

Priority: **P0** trusted institutional/security foundation; **P1** first departmental flagship; **P2** controlled integrations, wider portfolio and outcome assurance. A requirement may have multiple blockers and may not be closed by documentation alone.

## 3. Requirement-to-repository gap register

| ID / priority | Mission requirement and measurable acceptance condition | Current source evidence / gap | Accountable delivery owner (proposed) | Legitimate acceptance authority | Dependencies | Closure evidence required | Initial status |
|---|---|---|---|---|---|---|---|
| AR-MIS-001 / P0 | Freeze one canonical mission, definitions, domain boundaries and non-claims; all product, architecture, UX and release documents must agree. | `README.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCT_PRINCIPLES.md`, `docs/ARANYA_DIGITAL_NERVOUS_SYSTEM_VISION.md`; mission audit identifies coherent direction but drift control must be maintained. | Product architecture lead | Founder/product authority; departmental product owner for departmental scope | Governance decision; document inventory | Approved canonical product contract; traceable cross-document reconciliation; change-control record | PARTIAL_SOURCE |
| AR-MIS-002 / P0 | Preserve independent Forest Department and nature-based-economy trust domains in every deployment profile and data plane. No cross-domain access by default. | `frontend/app/page.tsx`, `/forest`, `/economy`, `runtime_config.py`, `main.py`; design is stronger than proven enforcement. | CTO / security architect | System owner and each data-owning institution | Deployment topology; identity; DB/object/search/worker/AI controls | Threat model; domain-specific profiles; adversarial negative-access evidence across API, DB, files, search, export, workers and AI tools | PARTIAL_SOURCE |
| AR-SEC-001 / P0 | Every request has one trusted, request-scoped transaction and authorization context; all writes, reads and audit events share the intended transaction boundary. No route-local bypass. | Main route families use mixed `SessionLocal()`, `engine.connect()`, `engine.begin()`; proposed UoW and trusted DB-audience ticket remain design-only. | Backend platform lead | CTO/security authority; independent security reviewer | Full entrypoint inventory; ticket issuer/key custody; transaction contract | Source-wide call-site inventory; approved UoW contract; implementation diff; tests proving commit/rollback, tenant/scope isolation, cancellation and no bypass | BLOCKED_EXTERNAL |
| AR-SEC-002 / P0 | Database enforces least privilege and tenant/domain/object scope independently of application UI checks. | Reviewed Alembic chain did not establish migration-defined RLS or complete runtime role contract. | Database/security lead | Data owner + security authority | Role matrix; ownership model; migration strategy; DB operator controls | Object-by-object privilege/RLS matrix; migration definitions; catalog evidence; negative tests for owner/runtime/verifier/operator roles | NOT_ESTABLISHED |
| AR-SEC-003 / P0 | Authentication, current account, membership and authority are resolved before protected work; revocation takes effect within a defined bounded interval and within transaction context. | Managed identity/token verification and current-account resolution do not establish complete Forest enrollment, transaction-bound revocation or authoritative issuer custody. | Identity/security lead | Institution's designated identity and access authority | Approved IdP; enrollment policy; authority register; UoW | Issuer/key custody record; enrollment and offboarding evidence; revocation SLA and tests; session/token replay and stale-authority tests | PARTIAL_SOURCE |
| AR-AUTH-001 / P0 | A Forest permission is traceable to a current appointment/delegation instrument, jurisdiction, effective dates, scope and revocation. Application roles must never imply statutory power. | `forest_rbac.py`, context grants, hierarchy standards; application roles are not government appointments or delegations. | Forest domain architect | Competent Forest Department authority / authorized establishment or delegation authority | Department-approved hierarchy and appointment/delegation source | Approved authority schema; effective-dated source register; decision audit trail; negative tests for expired, revoked, out-of-jurisdiction and over-scoped grants | BLOCKED_EXTERNAL |
| AR-AUTH-002 / P0 | Forest and economy identities, grants, attachments, secrets and operational events cannot cross domain boundaries without explicit, approved exchange contracts. | Separate role model and runtime selection exist; end-to-end isolation is not proven. | Security architect | Each domain data owner | AR-MIS-002, AR-SEC-002, identity and object custody | Cross-domain threat model and adversarial test evidence at every data access path; documented approved exchange contracts | PARTIAL_SOURCE |
| AR-DATA-001 / P0 | Database schema, migrations, ORM models, functions, views, partitions, sequences and ownership are reconciled and reproducible. | Canonical Alembic chain inventoried; prior review identified incomplete object/catalog and ORM parity evidence. | Database engineering lead | CTO + database owner | AR-SEC-002; migration inventory | Machine-readable object inventory; parity report; clean disposable DB migration evidence; rollback/forward-recovery evidence (after validation approval) | PARTIAL_SOURCE / NOT_TESTED |
| AR-EVD-001 / P0 | Evidence has verifiable source, authenticity, custody, integrity, provenance, access, retention, correction/supersession and export history. | Evidence metadata, digests, dossier and object APIs exist; separate DB and S3 operations are not atomic; object custody controls not accepted. | Evidence platform lead | Data owner, records custodian and security authority | AR-SEC-001/002; object-store identity and retention policy | Threat model; signed provenance contract; immutable audit/retention policy; malware/content validation; access logs; reconciliation and recovery evidence | PARTIAL_SOURCE |
| AR-EVD-002 / P0 | Evidence upload/download and object access are authorized independently of guessed URLs, UI visibility or metadata possession. | Evidence-object API and S3 paths exist; workload identity, bucket/prefix policy and object-level enforcement need acceptance. | Storage/security lead | Data owner and storage/security authority | AR-EVD-001; domain isolation | Bucket/prefix policy; short-lived access design; object authorization tests; orphan/partial upload recovery and audit evidence | NOT_ESTABLISHED |
| AR-OPS-001 / P1 | Complete one wildfire work loop: observation → source quality → independent review → authorized incident decision reference → response plan/assignment proposal → execution evidence → closure → recovery follow-up. | Wildfire modules represent lifecycle but are synthetic; advanced Forest routers mount only in development/test simulation. | Forest product engineering lead | Competent Forest Department operational owner | P0 trusted foundation; approved workflow and authority model | End-to-end acceptance pack with each state, role, transition, evidence and audit event; no hidden synthetic-to-real promotion | SYNTHETIC_ONLY |
| AR-OPS-002 / P1 | Every observation, incident, task, decision and outcome exposes evidence class and verification provenance: simulated, claimed, documented, independently verified, authority verified, outcome verified. | Synthetic labels and receipts exist; consistent semantics and lifecycle-wide enforcement must be reconciled. | Product assurance lead | Departmental product owner + independent assurance | AR-OPS-001; evidence model | State dictionary; API/schema/UX contract; transition tests; sample dossier demonstrating provenance at each step | PARTIAL_SOURCE |
| AR-GIS-001 / P1 | Every spatial layer declares authoritative source, steward, license, CRS, accuracy, scale/resolution, effective date, sensitivity and permitted use. | `spatial_workspace.py` explicitly uses a local synthetic grid, not geographic or legal geometry. | GIS/data engineering lead | Authorized GIS/data steward; Department | Data-sharing authority; layer inventory; domain security | Approved layer catalogue and metadata; lineage; CRS/accuracy validation; access policy; independent spatial acceptance | NOT_ESTABLISHED |
| AR-GIS-002 / P1 | Map geometry, location and coverage are never inferred from synthetic grids or device receipts; uncertainty and stale data are visible. | Synthetic spatial assessment and virtual telemetry are present; actual GPS, beat/compartment boundaries, fire perimeter and field coverage are not proven. | GIS + field systems lead | Department GIS steward and operational owner | AR-GIS-001; field/device source qualification | Test vectors with known control points; uncertainty/staleness UX; source lineage; field verification records | SYNTHETIC_ONLY |
| AR-HW-001 / P1 | Physical devices are inventoried, securely enrolled, calibrated, installed, accepted, monitored and decommissioned under approved procedures. | ASU, virtual keys, signed virtual telemetry, gateway receipts and device-health views are synthetic; no physical connectivity established. | Edge/IoT engineering lead | Department equipment custodian + OEM/authorized installer | Procurement and security approval; device PKI; site safety | Serial-number inventory; custody and commissioning records; calibration certificates; secure provisioning; live telemetry qualification; revocation/decommission tests | SYNTHETIC_ONLY |
| AR-STAT-001 / P0 | Statutory applicability and approval are decided by competent authority for the actual site, activity, date and instrument; software only records evidence and decisions. | `statutory_policy.py` is synthetic readiness policy, not authorization service; F01–F14 requires competent review. | Compliance workflow architect | Competent statutory authority / legal counsel | Current law/order register; site/activity facts; authority instruments | Approved applicability matrix; signed decision/reference; effective-date/version control; tests that role/AI/vendor artifact cannot grant approval | DESIGN_ONLY / BLOCKED_EXTERNAL |
| AR-OFF-001 / P1 | Field user can authenticate, capture encrypted offline evidence, queue safely, synchronize, resolve conflicts, handle revocation and recover without duplicate/lost records. | Draft backup is not offline login; service worker caches app shell; authenticated offline sync/replay remains outstanding. | Frontend/mobile + platform lead | Department field users and IT/security authority | Identity/revocation; evidence custody; conflict policy | Threat model; device-loss and revoked-user tests; replay/idempotency/conflict evidence; field usability acceptance under representative connectivity | PARTIAL_SOURCE |
| AR-UX-001 / P1 | Frontline and command experiences meet approved language, accessibility, device, low-bandwidth and role-specific usability needs. | Forest workspace and Hindi entry copy exist; full bilingual and accessible acceptance not established. | UX/accessibility lead | Department users; accessibility authority as applicable | User research; AR-OFF-001; approved terminology | Task-based usability results; assistive technology and WCAG/GIGW assessment as applicable; language review; signed user acceptance | PARTIAL_SOURCE |
| AR-INT-001 / P2 | External government, research, OEM and remote-sensing integrations use approved contracts, least privilege, provenance and official system-of-record rules. | FSI, M-STrIPES, FAMS, remote sensing and device integration are prospective; no live institutional integration established. | Integration architect | Each source-system owner and data-sharing authority | Institutional agreement; security review; AR-GIS-001; AR-EVD-001 | Signed interface/data-sharing agreement; API and data contract; source lineage; sandbox qualification; operational owner acceptance | NOT_ESTABLISHED / BLOCKED_EXTERNAL |
| AR-OUT-001 / P2 | Conservation, biodiversity, safety, response and public-resource outcomes are measured against independently reviewed baselines with uncertainty and attribution limits. | Planner outputs, synthetic telemetry and lifecycle receipts do not prove ecological or human outcomes. | Monitoring, evaluation and learning lead | Independent scientific reviewer + Department outcome owner | Field baseline; research protocol; data rights; AR-EVD-001 | Pre-registered indicators/method; baseline and comparison design; independent validation; reproducible report; caveats and uncertainty | NOT_ESTABLISHED |
| AR-ECO-001 / P2 | Community and nature-economy workflows protect rights, consent, lawful origin, benefit sharing, fair participation, buyer acceptance and payment integrity. | Network/journey/work/transaction and evidence foundations exist; real onboarding, settlement and independently evidenced lawful outcomes remain incomplete. | Economy domain product/security lead | Community/producer representatives, buyer and relevant lawful authorities | Separate domain trust boundary; identity, evidence, transaction and grievance controls | Participant consent and rights protocol; origin/chain-of-custody; benefit-sharing; settlement reconciliation; dispute and grievance acceptance | PARTIAL_SOURCE |
| AR-AI-001 / P0 | AI is advisory, attributable, bounded and observable; cannot grant identity, statutory authority, approve work, dispatch response or self-verify its own outcome. | AI gateway and deterministic helpers exist; complete production tool-authority and independent verifier coverage not proven. | AI governance lead | CTO/security authority + institutional data owner | AR-SEC-001/002; authority model; tool inventory | AI threat model; tool allowlist and deny tests; human decision references; provenance; evals and monitoring; independent verification path | PARTIAL_SOURCE |
| AR-DEP-001 / P0 | Each deployment is reproducible, domain-specific, fail-closed and recoverable; secrets, data, roles, migrations and release artifacts are controlled. | Runtime fail-closed settings, readiness, Docker/Compose and workflows exist; production release remains HOLD and operational evidence is absent. | Release/platform engineering lead | System owner, security authority and change board | P0 requirements; deployment profile; approved infrastructure | Signed deployment manifest; SBOM/provenance; config/secret review; reproducible install; migration rehearsal; rollback/restore; monitoring and incident runbooks | NOT_ESTABLISHED |
| AR-BCP-001 / P0 | Backups, restore, disaster recovery, audit continuity and data export/exit are proven to stated RPO/RTO and retention objectives. | Design documentation exists but no accepted backup/restore or DR evidence established. | SRE / data platform lead | System owner and records/data owner | AR-DEP-001; storage/database policy | Approved RPO/RTO; encrypted backups; restore drills; integrity reconciliation; DR exercise; portability/exit evidence | NOT_ESTABLISHED |
| AR-SEC-004 / P0 | Security assurance covers abuse cases, secrets, dependencies, audit integrity, incident response, vulnerability handling and independent review. | Security and production design records exist; source-level review does not establish adversarial assurance or independent clearance. | Product security lead | Independent security assessor + system owner | AR-SEC-001/002/003; deployment profile | Threat model; SAST/SCA/secret/container checks; penetration test; remediation evidence; incident exercise; formal risk acceptance | NOT_TESTED |
| AR-LIF-001 / P2 | Department and community operators have sustainable ownership, training, support, funding, maintenance, change control and data portability. | Product architecture does not establish funded operating model or institutional service acceptance. | Programme delivery lead | Contracting institution and participating communities | Institutional agreements; service design; lifecycle cost model | Operating model; RACI; training/support plan; SLA; funding/maintenance commitments; exit and portability acceptance | NOT_ESTABLISHED |
| AR-PORT-001 / P2 | Wider modules (biodiversity, wildlife, habitat, plantation, nursery, CAMPA, working plans, assets, staff safety) are added only after discovery, legal authority, data stewardship and reuse assessment. | These are prospective application families, not complete implemented capabilities. | Product portfolio lead | Departmental portfolio owner | P0/P1 foundations; discovery; prioritization | Approved capability charter per module; reuse assessment; data/authority contracts; measurable acceptance plan | NOT_ESTABLISHED |

## 4. Critical path and dependency order

1. **Governance baseline:** AR-MIS-001, AR-MIS-002, evidence-status vocabulary and change control.
2. **Trusted authority and data plane:** AR-SEC-001, AR-SEC-002, AR-SEC-003, AR-AUTH-001/002, AR-DATA-001, AR-EVD-001/002, AR-STAT-001, AR-AI-001.
3. **Qualification deployment foundation:** AR-DEP-001, AR-BCP-001, AR-SEC-004. No staging or production release follows merely from code completion.
4. **One wildfire flagship:** AR-OPS-001/002, AR-GIS-001/002, AR-OFF-001, AR-UX-001, AR-HW-001 as applicable.
5. **Controlled integration and outcomes:** AR-INT-001, AR-OUT-001, AR-ECO-001, AR-LIF-001, AR-PORT-001.

A downstream row cannot be declared accepted while a prerequisite that invalidates its trust claim remains open. For example, a successful UI workflow does not close AR-OPS-001 if identity, authority, evidence custody or transaction enforcement is unqualified.

## 5. Release gates and stop conditions

### Gate A — engineering design closure
- All P0 contracts have named owners, versioned decisions, dependencies and threat models.
- No unresolved ambiguity about domain boundary, authority source, transaction context, data custody or evidence classes.
- Source inventory is complete and traceable.
- Status remains **NOT TESTED** until validation is separately authorized.

### Gate B — disposable qualification acceptance
- Explicit authorization for tests/builds/migrations/probes is recorded.
- Reproducible qualification environment; synthetic data visibly separated from any real data.
- Automated negative authorization, transaction, revocation, evidence, offline replay, migration and recovery checks pass.
- Independent security review and evidence pack complete.
- Passing this gate is not production or field approval.

### Gate C — institutional and field acceptance
- Written authority for intended users, data, geography, workflows and external integrations.
- Competent authority validates appointments/delegations, jurisdiction, statutory applicability and operating procedures.
- Actual users accept accessible, local-language and offline workflows.
- Field devices, data layers, safety and support arrangements accepted.
- Explicit operational authorization by the institution.

### Gate D — outcome and lifecycle assurance
- Independent ecological/safety/service baselines and evaluation protocol.
- Verified outcomes with attribution limits and uncertainty.
- Sustainable operating, support, funding, training and exit arrangements.
- Periodic revalidation, incident response and change control.

**Stop conditions:** any cross-domain data exposure; missing or revoked authority; unverifiable evidence; synthetic-to-real status promotion without source proof; unauthorized statutory/operational decision; stale or misrepresented spatial data; uncontrolled AI tool action; inability to restore; unresolved critical security issue; or unsupported conservation/economic claim. Any stop condition keeps release HOLD.

## 6. Evidence pack format for future closure

Each requirement closure should attach:
1. Requirement ID and exact acceptance criteria version.
2. Source commit and changed paths.
3. Architecture/data/authority decision references.
4. Test/inspection method, environment and data classification.
5. Raw results, logs and reproducibility instructions.
6. Independent reviewer and conflicts/limitations.
7. Competent acceptance authority and dated approval where required.
8. Residual risks, expiry/revalidation date and rollback/stop procedure.

A GitHub issue, code merge, green CI check, screenshot or synthetic receipt alone is not sufficient institutional acceptance.

## 7. Immediate engineering recommendation

Do not expand ARANYA into additional departmental modules now. The next engineering batch should close **design and source inventory** for the P0 trust foundation: map every request entrypoint and DB access path to a single proposed UoW contract; define the trusted DB context and issuer/key custody; enumerate DB objects and role privileges; define Forest authority and revocation contracts; and map every evidence-object path to custody controls. Produce a dependency-linked implementation plan before changing runtime behavior.

This recommendation does not authorize implementation of the transaction boundary, RLS, identity, object storage, migrations or any external integration. Those are separate, high-impact engineering changes and require explicit approval after the design is reviewed.

## 8. Current register disposition

- Requirements captured: 29.
- Accepted requirements: 0.
- P0/P1/P2 priorities defined.
- Owners are proposed roles, not named or appointed persons.
- External institutional/data/legal acceptance remains blocked where identified.
- Runtime validation intentionally not performed.
- PR #3 remains the sole integration path; keep open, draft and unmerged.
- **Overall: REQUIREMENTS_REGISTER_CREATED — SOURCE_LEVEL_BASELINE — IMPLEMENTATION_NOT_AUTHORIZED — VALIDATION_NOT_AUTHORIZED — PRODUCTION_HOLD.**


## 4. Subsequent source crosswalk (2 Jan 2027)

The source-level Forest Department delivery review is recorded in [`ARANYA_FOREST_DEPARTMENT_MISSION_DELIVERY_SOURCE_CROSSWALK_2027-01-02.md`](ARANYA_FOREST_DEPARTMENT_MISSION_DELIVERY_SOURCE_CROSSWALK_2027-01-02.md). It adds explicit closure tracks for managed Forest identity fallback prevention, institutional authority instruments, transaction/DB enforcement, wildfire workflow separation, authoritative GIS, physical device commissioning, evidence-object reconciliation, offline field operations, mission portfolio breadth, ecological outcome assurance and Forest/economy trust separation. It does not change any requirement to ACCEPTED and does not authorize validation or operational activity.
