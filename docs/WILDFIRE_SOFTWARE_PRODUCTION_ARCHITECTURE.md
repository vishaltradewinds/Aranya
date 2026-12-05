# ARANYA — Software-first national wildfire production architecture

Status: proposed authoritative target design for review in PR #2. Not an implemented deployment or a release approval.
Scope revision: 2 December 2026. Software product and deployability first. Authentic terrain/forest datasets, surveillance placement, physical network redundancy design, scientific risk calibration, OEM qualification and state-specific operational constraints are deferred. Synthetic inputs and simulated adapters suffice for software acceptance; they do not establish real-world emergency readiness. No purchase, external connection or production launch is authorized by this design.

## 1. Context and decisions
One product and authoritative repository (vishaltradewinds/Aranya), with wildfire management as flagship departmental domain and existing nature-based economy journeys preserved. Forest preservation is the governing mission. Government systems retain authority over their official records. Use the existing Next.js/React/TypeScript frontend and FastAPI/Pydantic/SQLAlchemy/Alembic backend. Remote main baseline 82dd8945899a9303fa74fba25f9956471a898a06; PR #2 reviewed head 04864eaea807b0c1f3d5e0bb664660fa0b32e05c. Existing Compose defines only api; db defaults to SQLite; main initializes tables on import/startup; frontend manifest pins Next 14.2.32. These are observations, not production approval. Audit supported dependency versions and lockfiles before release. Batch 26 local solver baseline b80ec3fd4a2aa2e12cbb6f483d33cbcb40c0c381, separate history. Port pure modules and tests; no second application or production identity database. Supersedes conflicting stack selections in the local demonstrator architecture (notably Vite/static UI). Do not merge or replace existing code blindly.

## 2. Component and trust topology
Browser/PWA -> HTTPS gateway -> Next.js web + /api/v1 FastAPI.
Simulators/authorized future adapters -> ingestion API -> validation/quarantine -> canonical observations.
API and workers -> PostgreSQL/PostGIS (one logical authoritative store per approved installation); evidence object storage for bytes; database stores custody metadata and digest. Existing official systems retain their data authority.
API -> durable job/outbox tables -> bounded worker processes (triage, planner, agent orchestration, reporting, integration).
Worker -> optional approved model provider behind restricted adapter. Deterministic workflows work without an LLM. Agent output is a proposal, never implicit authorization.
Gateway is the only public ingress. Database, object store, worker and administrative endpoints on private networks. No live device or government connectors enabled by default. Metrics/logs available only to authorized operators.

## 3. Product workspaces and service boundaries
| Workspace | Domain services |
|---|---|
| State/circle command | scoped dashboard, queue, incident overview, cross-unit coordination |
| Division/range | verification, preparedness, work tasks, approvals, resource register |
| Beat/frontline | reporting, evidence capture, offline drafts and explicit synchronization |
| Wildfire incident desk | candidate triage, merge/link, review, authorized response references, closure |
| Planning | scenario input, bounded exact solver jobs, results, comparison, review |
| Infrastructure | simulated asset/telemetry register, faults, maintenance tickets |
| Conservation/recovery | damage observations, regeneration tasks, evidence and follow-up |
| Audit/admin | identity/scope, policy, access/audit, source registry, export controls |
| Community/nature economy | existing journey, work, network, lot and transaction modules; separate permissions and no automatic authority transfer |

Responsive map workspace accepts synthetic geometries and empty state without real maps. English/Hindi strings externalized; support keyboard, accessible labels, status text, no color-only critical indications. Role-aware navigation is convenience, not security.

## 4. Canonical data model
Extend existing Alembic chain rather than bootstrap parallel schemas. Tables grouped into bounded domains; retain existing IDs and contracts where safe.
- Existing organizations/users plus scoped memberships, administrative units (parent, level, external reference), scope closure table, session/revocation and authority review; no path-prefix authorization.
- Source registry, observation (type, source, source event ID, timestamp, received_at, quality, simulated flag, optional geometry/CRS, evidence reference, digest), observation revision and quarantine. Unique tenant/source/event ID; same digest is idempotent, changed digest is conflict.
- Incident candidate, candidate-observation link, verification, incident state history, authorization/approval reference, response task, closure and recovery record. Distinct observations, candidates and officially confirmed incidents. No incident confirmation from AI or simulator.
- Asset, device reference, resource slot, readiness snapshot, maintenance work order. Simulated mode explicit and isolated.
- Planning scenario/version, immutable input manifest, job, result, per-scenario assignments, objective values, solver/version/bounds, infeasibility reason, review decision. Store exact input hash and output digest. Solver does not claim actual protection or dispatch.
- Evidence metadata, original object version/digest, custody events, audit events, external reference; scoped access to attachments/exports. Existing object API needs hardening before reuse.
- Agent/task register, job lease, attempt log, verification result, escalation, approval and transactional outbox.
Every new domain row includes tenant/scope, stable identity, revision and appropriate audit metadata. Foreign keys enforce same-scope relationships where applicable. PostGIS geometry optional; no real layer required. Store UTC time, localize at display. Explicit simulation flag and provenance; default-deny cross-tenant. RLS on tenant-owned tables with non-owner/non-BYPASSRLS runtime roles and transaction-local server-validated context; migration and backup roles isolated. Revalidate active membership and permissions at mutation and delivery; no trust in client-provided scope. Cross-scope grants explicit and logged. Separate environment databases/storage/secrets for dev, staging, production; not independent production ledgers.

## 5. Versioned API design (proposed, not live)
Use OpenAPI-generated TypeScript types, consistent errors, request IDs, cursor pagination, idempotency keys for writes, optimistic revision checks and bounded payloads.
| Route family | Contract |
|---|---|
| GET /api/v1/me | active principal, scope and allowed actions |
| /api/v1/forest/units | scoped read/admin scope configuration |
| POST /api/v1/wildfire/observations | validated observation and provenance, idempotent |
| /api/v1/wildfire/candidates | list, detail, review and evidence linking |
| /api/v1/wildfire/incidents | authorized confirmation, transition, task and closure |
| /api/v1/wildfire/resources | scoped readiness inventory |
| /api/v1/wildfire/plans | create immutable scenario, submit planning job, status/result/review |
| /api/v1/wildfire/recovery | observations and restoration follow-up |
| /api/v1/evidence | existing contracts reconciled with staged object upload and authority |
| /api/v1/sync | draft replay with scoped idempotency/conflict reporting |
| /api/v1/integrations | admin-only adapter configuration/status, disabled by default |
| /health/live and /health/ready | distinct process vs dependencies/schema health |
HTTP 202 for queued work, 409 for stale revision or payload conflict, 422 for invalid constraints, 429 for throttling. Jobs separately report queued/running/succeeded/infeasible/failed/timed-out/cancelled; never equate timeout with infeasible. Results require fresh authorization to retrieve or approve. Human confirmation/closure requires accountable actor, authority and evidence; no autonomous emergency action. Preserve existing API compatibility or version changes explicitly.

## 6. Workflow and algorithm orchestration
Synthetic observation -> validated observation -> candidate -> independent/authorized field review -> confirmed or dismissed -> authorized response reference -> closure -> recovery follow-up. Separate test simulations from official records; simulated candidates cannot transition into real incident status. Corrections supersede history. Deliberate human transitions, transaction-level constraints and audit. Notification outbox uses idempotent recipients and retries, default simulated sink.
Port combinatorial.py, conservation.py and wildfire_planner.py from Batch 26 into a pure domain package, with dependency audit and regression parity; retain exact small reference (14 options, 12 zones, 6 scenarios, 24 readiness slots). Bounded worker, time and memory limit, canonical manifest, deterministic tie breaking, explicit infeasible outcome and independent feasibility verification. Output risk-weighted readiness proxy, not actual fire risk or avoided loss. No new terrain, placements, physical network design or calibrated risk models required. Larger CP-SAT/MILP interface reserved, not a condition for this release.
SHAKTI agent roles: orchestrator, intake/triage, conservation planning, evidence verification, security/policy, monitoring/recovery and reporting. Role-scoped task APIs; immutable instructions and typed input; evidence references, bounded retries and independent verifier; prompt-injection-resistant tool policy; no direct DB writes by model, secrets access, external notifications or physical actuation. Human approvals for consequential operations. Fallback deterministic queue and workflow without any paid LLM. Record model/version, time/cost caps and reasons for abstention. Align with PR #1; architecture alone not swarm conformance.

## 7. Repository target structure (proposed)
Keep backend/app and frontend; add bounded modules under backend/app/wildfire/ (models, schemas, service, policy, routes, planner, adapters, workers), shared authority/evidence modules in existing backend/app, revisions under backend/alembic/versions, tests under backend/tests. Add frontend/app wildfire routes and shared generated API client, offline PWA module and localization. infra/ contains release Compose, proxy, backup/restore and environment examples; .github/workflows contains CI; docs contains ADRs, runbooks, threat model and acceptance evidence. Preserve existing routes; avoid parallel root-level service. Dependency locks, SBOM and image digests part of release manifest.

## 8. Production deployment topology and sizing
Baseline: Linux x86-64 host(s), OCI containers with Compose on approved infrastructure. Gateway (NGINX or equivalent) terminates TLS; web and API separate containers; one migration job; one bounded worker; PostgreSQL 16 + compatible PostGIS; approved S3-compatible evidence store; scheduled backups and restricted observability. Private service networks, only 443 public (80 redirect if required). Managed database/object storage optional if approved and within budget. Never expose database or object console publicly. Image versions/digests pinned at release, nonroot where supported, read-only filesystem except required paths, health/readiness, CPU/RAM limits, secret injection. No hardcoded credentials or demo accounts. No automatic schema creation on import in production; DATABASE_URL must be explicit PostgreSQL, startup refuses schema mismatch and missing secrets. Migration runs with separate role before API readiness.
- Dev: existing hardware, small fixtures, simulated sinks; containers optional.
- Staging/production-like sandbox: initially 4 vCPU / 8–16 GB RAM / 100 GB SSD planning envelope for low-volume synthetic tests, not measured capacity or a quote. One host acceptable for sandbox, no HA claim.
- Operational target: separate approved database/evidence hosting and scalable stateless web/API/worker; capacity and SLA based on measured load, deployment authorization and budget. No Kubernetes, mandatory GPU or paid AI initially.
- Configuration: environment name, database URL, issuer/audience, signing or OIDC configuration, object bucket/credentials, allowed origins, job limits, retention, simulation mode, connector toggles. Startup fail closed if production uses demo mode, SQLite, insecure defaults or missing dependencies. Simulation must be visibly labeled and use sandbox-only credentials/storage. No real connectors by default.
- Backup: database encrypted backups and WAL/PITR where available, object versioning/backups and manifest; restore into isolated environment and verify linked evidence. Initial design targets RPO <= 24h and RTO <= 4h for sandbox acceptance, actual operational targets by department SLA. Monitor queue age/depth, error/latency, DB saturation, storage, retries, restore age, model budgets. Redact sensitive data from logs. Software availability/backup design does not imply physical network redundancy engineering.

## 9. CI/CD and release
PR -> existing + ported unit tests -> lint/type/build -> disposable PostgreSQL/PostGIS migration replay (fresh, existing upgrade, repeat and restore) -> role/RLS/negative tests -> integration tests -> frontend browser/offline and accessibility -> dependency/secret/image scans and SBOM -> reproducible release image build -> approved staging rollout -> smoke and backup/restore -> human release gate. No auto deploy from draft PR. Same tested immutable images promoted by digest. Store release manifest and migration checksums. Before migration, verify backup and test rollback/forward fix. Rollback application only if schema compatible; otherwise approved forward fix or restore plan, no automatic destructive downgrade. CI should test explicit DB URL and startup refusal, no production access. Deploy only via authorized change control. No provider accounts, billing or external connections in this phase.

## 10. Software acceptance matrix
S1 Reconciliation: full repo inventory, existing workflows regressions, local solver parity, one migration chain.
S2 Security: expired/revoked/malformed identity, cross-tenant/scope denial, wrong attachment, stale authorization, session invalidation, export and negative tests.
S3 Database: schema upgrade/replay, same-scope FK constraints, RLS/privileges, concurrency rollback, backup/restore.
S4 Workflows: synthetic end-to-end observation -> candidate -> review -> sandbox incident -> response reference -> closure -> recovery; simulation cannot create live incident; duplicate and conflict tests.
S5 Planner/agents: exact oracle fixtures, infeasible and timeout distinction, resource caps, job replay/cancel, unauthorized action rejection, offline model fallback, independent verification.
S6 UX: state-to-beat responsive journeys, offline draft encryption/replay, locale, accessibility, browser acceptance.
S7 Deployment: pinned images, secret-free repo, private dependencies, health checks, controlled migration, monitoring, repeatable staging deployment, measured load and restore drill. Record hardware and workload with results. No operational SLA claims from synthetic tests.
S8 Release: security review, versioned evidence, operator runbook, explicit approval. Software-ready designation only after S1-S8 pass. Existing field/operational readiness remains separate: authentic data, scientific/field acceptance, institutional permission, hardware etc are deferred, not waived for real emergency operation.

## 11. Coherent delivery sequence
A: architecture decision + full reconciliation, identity/data foundation, release skeleton.
B: canonical wildfire observations, candidate/incident/workflows and evidence; integration API contracts.
C: port bounded planner + durable jobs + SHAKTI orchestration and verification.
D: frontend and mobile PWA workspaces, synthetic map, reporting, operator/admin.
E: container build, migration/CI/QA, staging deployment with synthetic data, recovery and acceptance.
F: approved software release; real operational activation only as a separately authorized qualification scope.
Current design only; no fresh software tests, deployed runtime, new infrastructure or production data changes in this design increment. No mandatory recurring SaaS. Actual hosting, backups, support and security review cost remains unquoted.
