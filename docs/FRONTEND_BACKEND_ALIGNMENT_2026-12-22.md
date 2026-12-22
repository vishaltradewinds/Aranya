# ARANYA Frontend–Backend Alignment Register
Date: 22 December 2026
Branch: `cto/spatial-postgis-qualification`
PR: #3 (draft, open, unmerged)
Baseline source head: `a73992546cff313e00a4de247e9028ab746b6f8f`

## Purpose and acceptance contract

This register defines the source-level alignment target for every current frontend route and feature against the actual backend route, runtime registration condition, request/response contract, identity model, scope enforcement and operational authority. It is an engineering inventory, not proof of runtime availability.

Alignment is complete only when:
1. Every frontend API call resolves to a backend route registered in the intended runtime profile, or is visibly and explicitly marked unavailable with no misleading action.
2. Each request body, query parameter, response schema, pagination rule, error state and receipt is represented by a shared, versioned contract rather than duplicated informal TypeScript assumptions.
3. Each screen action maps to a real backend capability and backend authorization check. Hiding a button or setting a public frontend flag is never authorization.
4. Identity, tenant, jurisdiction, unit, grant, approval separation, credential epoch/revocation and purpose are enforced by the backend and, for writes, inside the same transaction.
5. Lab/fixture/synthetic-only behavior is visibly distinguished from managed, institutional, statutory and physical operations.
6. Backend capabilities with no frontend surface are classified as intentionally backend-only or assigned a future UI surface; no UI is invented for an unqualified capability.

## Scope inspected

Source-reviewed the existing `frontend/app` route tree (16 application TSX routes/components plus layout/home and support modules) and the backend application registration plus the route modules that service those surfaces. The repository tree contains 537 paths and 201 Python modules directly under `backend/app`. This was a targeted integration review of the complete current frontend surface, not a line-by-line audit of every backend Python file.

Frontend surfaces:
- `/`, `/forest`, `/forest/administration`
- Forest feature modules: administration, commissioning, ecology, equipment, gateway, lifecycle, planning, preparedness, qualification, readiness, spatial, specialist, draft backup and lifecycle export
- `/economy`, `/economy/administration`, reviewer-grant administration
- Shared layout, service worker and static assets

## Runtime registration truth

### Normal application registration

- Economy routers are registered only when `RUNTIME.economy_enabled`: AI, network, journey, work, transaction and evidence-object routers, plus the legacy lot/audit/evidence/transition routes declared in `main.py`.
- Forest context and observation routers are registered only when `RUNTIME.forest_enabled`.
- Advanced forest routers (review, synthetic incident/response/closure/recovery/lifecycle, dossier, site design, dossier review, ASU sets, device provisioning, gateway diagnostics/workspace, device health, measurement, equipment workspace, spatial workspace and spatial assessment) are registered only when forest is enabled **and** environment is development/test **and** simulation is true.
- `require_release_authority(RUNTIME)` remains a startup gate; production release is held.
- The commercial epoch read-profile installer is conditional on `RUNTIME.commercial_epoch_read_key`, but that installer only supplies an epoch-bound principal dependency override for a constrained isolated test profile. It does not register the frontend's identity administration or credential challenge/exchange endpoints.
- The normal `main.py` does not register the forest identity fixture application or reviewer-grant administration lab router.

### Consequence

A frontend build can display a page even when its backend route is absent in the selected runtime. A successful TypeScript compile, UI flag or page navigation cannot establish backend route registration or permission. The frontend must use explicit deployment capabilities or render a truthful unavailable state; it must not infer authority from environment variables or labels.

## Frontend-to-backend route crosswalk

### Forest Operations Centre

| Frontend feature | Backend route contract | Registration / authority boundary |
|---|---|---|
| Session/context connection | `GET /api/v1/forest/units/{unit_id}/context` | Forest-enabled; managed forest principal and current context grant. |
| Manual observation/history | `GET/POST /api/v1/wildfire/units/{unit_id}/observations` | Forest-enabled; synthetic observation semantics; submission is not incident confirmation. |
| Review queue and reviewed candidates | `GET /api/v1/wildfire/units/{unit_id}/review-queue`, `/reviewed-candidates`; `POST /observations/{observation_id}/review` | Advanced forest development/test simulation only; independent reviewer grant and submitter separation. |
| Synthetic incident lifecycle | `GET /api/v1/wildfire/units/{unit_id}/incident-lifecycle`; POST open/assign/execute/close/recovery actions | Advanced forest development/test simulation only; synthetic receipts explicitly deny operational/physical authority. |
| Device health | `GET /api/v1/forest/units/{unit_id}/device-health` | Advanced forest development/test simulation only; credential/receipt visibility is not physical health verification. |
| Equipment workspace | `GET /api/v1/forest/units/{unit_id}/equipment-workspace` | Advanced forest development/test simulation only; registry projection, not installed inventory. |
| ASU set inventory | `GET /api/v1/forest/units/{unit_id}/asu-sets` | Advanced forest development/test simulation only; scope-bound. |
| Device credential lifecycle | `POST /api/v1/forest/units/{unit_id}/asu-sets/{set_id}/devices`; `/{key_id}/approve-test`; `/{key_id}/revoke-test` | Advanced forest development/test simulation only; separate registrar/approver/revoker; test credential only. |
| Gateway workspace | `GET /api/v1/forest/units/{unit_id}/gateway-workspace` | Advanced forest development/test simulation only. |
| Gateway credential and diagnostics | `POST /api/v1/forest/units/{unit_id}/asu-sets/{set_id}/gateway-keys`; `/{key_id}/approve-test`, `/revoke-test`, `/diagnostics` | Advanced forest development/test simulation only; signed synthetic diagnostic receipt, not physical gateway activation. |
| Measurement history | `GET /api/v1/forest/units/{unit_id}/asu-sets/{set_id}/devices/{key_id}/measurements` | Advanced forest development/test simulation only; signed fixture/history read; revocation semantics must be explicit in UI. |
| Spatial workspace | `GET /api/v1/forest/units/{unit_id}/spatial-workspace` | Advanced forest development/test simulation only; synthetic SRID 0 local grid, not legal/surveyed boundary. |
| Spatial assessment and task history | `POST/GET /api/v1/forest/units/{unit_id}/asu-sets/{set_id}/spatial-assessment`; `/satellite-fixtures`, `/task-history` | Advanced forest development/test simulation only; fixture import and advisory outputs are not official remote sensing or field findings. |
| Dossier list/create/export/request review | `GET/POST /api/v1/forest/units/{unit_id}/dossiers`; `/{dossier_id}/engineering-export`; `/{dossier_id}/request-review` | Advanced forest development/test simulation only; draft/planning output, no procurement or deployment authority. |
| Dossier review | `GET /api/v1/forest/units/{unit_id}/dossier-review`; `GET /{dossier_id}/engineering-export`; `POST /{dossier_id}` | Advanced forest development/test simulation only; reviewer scope and submitter separation; review does not equal statutory approval. |
| Planning, preparedness and ecology previews | `POST /api/v1/forest/units/{unit_id}/site-design`; `/preparedness`; `/ecology` | Advanced forest development/test simulation only; deterministic previews, not field assessment, ecological verification, procurement or approval. |
| Specialist advisory | `GET /api/v1/forest/units/{unit_id}/asu-sets/{set_id}/spatial-assessment` and `/task-history` | Advanced forest development/test simulation only; advisory-only and evidence-linked. |
| Commissioning / OEM qualification editors | No direct network call in the child components; they construct a declaration embedded in the parent dossier request. | Must remain clearly labelled declared/synthetic and HOLD; no OEM certification, serial verification, physical installation or independent acceptance. |
| Encrypted offline draft backup | Browser-local cryptographic export/import; no backend route. | Local encrypted draft only; restore requires fresh server scope checks and never auto-submits. |
| Stakeholder directory / RBAC matrix | Static proposed design content in the frontend. | Proposed model only; not deployed roles, current MP organogram, identity proof or live grants. |

### Forest identity administration

- Frontend page calls `/fixture/forest/administration/{request_id}/status`, `/request` and `/approve`.
- Backend implementation is `forest_identity_admin_lab.py`, whose module explicitly states it is never mounted in the main application. Its `BASE` is `/fixture/forest/administration`; it is a tightly bounded synthetic fixture, not a department identity lifecycle service.
- Current page text acknowledges that it is not mounted in the normal application. Keep this page unavailable outside the dedicated isolated fixture host; do not mount it in normal or production runtime to make the screen appear functional.

### Nature-based economy

| Frontend feature | Backend route contract | Registration / authority boundary |
|---|---|---|
| Commercial session | `GET /api/v1/ai/session` | Economy-enabled; commercial principal and current organization/identity checks. |
| AI intent understanding | `POST /api/v1/ai/understand` | Economy-enabled; advisory/intent only. |
| Journeys | `POST/GET /api/v1/journeys`; `GET /{journey_id}`; `POST /{journey_id}/advance` | Economy-enabled; organization/stakeholder scope; intent is not execution authority. |
| Work/task discovery and lifecycle | `POST/GET /api/v1/work/tasks`; `GET /tasks/{task_id}`, `/recovery`, `/review-assignments`; `POST /tasks/{task_id}/state`, `/outcomes`, `/evidence`; review and evidence retrieval routes | Economy-enabled; role/scope/action checks and current commercial identity; evidence and review remain separate lifecycle records. |
| Evidence object upload/read | `POST /api/v1/evidence-objects`; `GET /{object_id}` | Economy-enabled; durable storage configuration and upload/DB atomicity are unresolved; no UI should imply durable receipt when the backend returns a non-durable fallback. |
| Handover proposals/acceptance | `POST /api/v1/transactions/tasks/{task_id}/handover`; `GET /handovers`; packet/evidence reads; `POST /handovers/{handover_id}/accept` | Economy-enabled; sender/recipient and acceptance scope must be backend-authorized. |
| Settlements | Backend has settlement routes; no current matching frontend flow was identified in the reviewed page. | Backend-only until payment/finance authority, counterparty binding and acceptance semantics are resolved. |
| Networks | Backend network router exposes create/list/read/link/matches; no matching frontend flow was identified in the reviewed page. | Backend-only until participant/relationship consent and scope are defined. |
| Lots, audit and legacy evidence | `main.py` exposes lot, audit, lot-evidence, verify and transition routes; no complete matching current frontend surface was identified. | Legacy/backend surface; do not treat as the canonical participant lifecycle until domain ownership and contract consolidation are decided. |

### Economy identity and reviewer-grant administration

The current frontend calls:
- `/api/v1/identity/requests`, `/requests/{id}/approval`, `/execution`, `/receipt`
- `/api/v1/identity/credential/challenge` and `/credential/exchange`
- `/api/v1/reviewer-grants/requests`, `/capabilities`, `/history/{task_id}`, and request approval/execution routes.

The normal `main.py` does not register these identity administration, credential challenge/exchange or reviewer-grant routes. The commercial identity read-profile hook is not an endpoint router. The reviewer-grant HTTP implementation is an isolated lab router factory and is not included in normal app registration. Therefore these pages must be treated as lab integration candidates, not live identity administration. The public frontend flag `NEXT_PUBLIC_ARANYA_CREDENTIAL_LAB` only controls rendering; it does not mount routes or grant authority.

## Confirmed alignment gaps

| ID | Severity | Finding | Required disposition |
|---|---|---|---|
| FE-BE-001 | Critical | Forest identity UI points at a fixture API that is not mounted by normal `main.py`. | Bind only to a separately declared isolated fixture deployment; otherwise render unavailable and disable all calls. |
| FE-BE-002 | Critical | Economy identity administration UI calls routes absent from normal `main.py`; no production lifecycle service is registered. | Keep disabled/unavailable until a governed backend contract, issuer, epoch/revocation model and dual-control service are approved and mounted. |
| FE-BE-003 | Critical | Economy credential challenge/exchange UI calls endpoints not registered by normal `main.py`. | Remove apparent provider-login affordance or gate behind an explicit capability returned by the backend; never rely on a public env flag. |
| FE-BE-004 | Critical | Reviewer-grant UI calls an isolated lab router not registered by normal `main.py`. | Keep lab-only and capability-gated; do not mount fixture grants in general runtime. |
| FE-BE-005 | High | Most forest operational feature routes exist only in development/test with simulation. UI labels the overall workspace qualification/synthetic, but child affordances need consistent per-feature route availability and simulation boundary. | Introduce explicit backend capability contract and render per-feature availability, mode, evidence class and action scope. |
| FE-BE-006 | High | Frontend manually defines response types and validators in multiple components; there is no single shared API contract package tying them to backend Pydantic models. | Create versioned request/response contracts and generated or mechanically cross-checked TypeScript types; include pagination, status, error and receipt semantics. |
| FE-BE-007 | High | Frontend UI capability flags and user-selected mode are presentation controls, not authorization. | Keep all authorization backend-side; show only capability hints returned from authenticated backend profile. |
| FE-BE-008 | High | Static 18-group stakeholder RBAC matrix is a target design, not current deployed role/permission mapping. | Preserve explicit proposed label; later reconcile each proposed profile against a verified identity, statutory delegation and route permission. |
| FE-BE-009 | High | Economy UI coverage is incomplete relative to backend network, lot, audit, settlement and legacy evidence routes; those APIs are not yet represented as a unified product contract. | Classify as intentionally backend-only or design a coherent UI after canonical domain ownership and controls are resolved. |
| FE-BE-010 | High | Evidence upload can return a non-durable fallback if object storage credentials are absent and writes object storage before DB commit. | Frontend must distinguish durable object receipt from fallback/temporary state; backend needs idempotent staged upload/outbox/compensation before claiming durable evidence. |
| FE-BE-011 | Medium | Historical measurement reads may remain available after credential revocation while marking credential inactive. | UI must distinguish historical evidence access from active credential authority; do not label as current device status. |
| FE-BE-012 | Medium | Child panels receive callback props and rely on parent route construction; endpoint ownership is not obvious at component level. | Centralize typed API client and feature service modules so UI components cannot invent endpoint strings or drift request shapes. |

## Required engineering sequence

1. **Freeze this inventory as the baseline.** No tests/build/runtime calls during this engineering phase.
2. Add a backend-authored capability document/endpoint contract describing runtime profile, registered route groups, simulation state, unavailable features and authorization profile. Never return secret values or trust browser-supplied capability flags.
3. Create a single typed frontend API client with named route builders, typed payload/response contracts, bounded pagination, abort/timeout behavior, no-store requests, safe origin validation and normalized errors. Replace ad-hoc `fetch`/path construction in parent pages and administration panels.
4. Correct frontend capability gating for the three unavailable administration integrations (forest fixture, economy identity lifecycle, reviewer grants) and credential challenge/exchange. No fake success, route fallback or production fixture mounting.
5. Align all forest feature panels to the backend request/response contract: context, observation, review, lifecycle, dossier, spatial, ASU, device, gateway, measurement, planning, preparedness, ecology and specialist. Preserve the synthetic-only boundary.
6. Align economy panels to journey, work, evidence object and handover contracts; explicitly mark networks/lots/audit/settlements as backend-only until product/domain governance approves their UI and lifecycle.
7. Reconcile TypeScript validators against Pydantic request/response models, including strict unknown-field behavior, identifier formats, digest semantics, timestamps, status transitions, pagination and error codes.
8. Add route/contract drift checks and a complete UI-to-route inventory. Only after engineering freeze run the authorized build, tests, disposable DB migration/contract checks and browser acceptance as a final validation phase.

## Governance and validation state

- Source review only; no code tests, builds, browser automation, workflow runs, database probes, migrations, runtime probes or external API calls were executed for this alignment register.
- No identity grants, users, tenant permissions, database permissions, secrets, environment configuration, integrations or production resources were changed.
- No frontend/backend source implementation has yet been changed by this register.
- PR #3 remains draft/open/unmerged; production remains HOLD.
- All target role names and capability states in this document are design/source classifications, not verified deployed permissions or production service availability.
