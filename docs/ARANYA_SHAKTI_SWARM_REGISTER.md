# ARANYA — SHAKTI PD-01 capability register and conformance gap

Register version 1; 4 December 2026. Scope: synthetic wildfire advisory only. This is a project-specific engineering assessment, not a new standard or production approval. Governing references: [PD-01](SHAKTI_AGENTIC_AI_SWARM_DIRECTIVE.md) and [Universal Governance and Lifecycle](SHAKTI_UNIVERSAL_GOVERNANCE_AND_LIFECYCLE.md), reconciled into this development candidate on 7 December 2026 from [PR #1, immutable source](https://github.com/vishaltradewinds/Aranya/tree/48290d0236b773df4328921e857e4c226b96cc4b/docs). PR #1 remains open and its history is preserved; inclusion of the documents is not a merge, approval, or evidence of operational conformance. The capability assessments below remain historical until requalified against current implementation.

## Functional capability register

| Function | Existing implementation / responsibility | Permission boundary | Gap |
|---|---|---|---|
| Orchestration | evidence_evaluation.py, advisory_tasks.py | Fixed dependency graph, scoped simulation task | Distributed workers and autonomous objective decomposition not verified |
| Domain specialist | specialist_triage.py, sensor_measurement.py, spatial_assessment.py | Read-only synthetic guidance, no fire inference | Approved scientific methods and physical calibration absent |
| Research/evidence | signed intake, measurement monitor, FSI fixture register | Explicit synthetic evidence and source scope | Authentic official data and research workflow absent |
| Engineering/operations | ASU planning, gateway/device diagnostics, lab acceptance | Virtual fixtures and authorized human workflows | No autonomous operational agent or field commissioning |
| Security/safety/compliance | forest RBAC, current DB grants, scoped transactions, restricted-write probes | No statutory or physical authority | Full least-privilege runtime, security review and retention policy pending |
| Quality/verification | separate deterministic reconciliation, CI and native probes | Reject mismatched evidence and report | Independent verifier runtime and external acceptance pending |
| Monitoring/recovery | durable task leases, capped retries, escalation | Internal task functions, explicit authorized caller | No automatic worker or operational monitor |
| Reporting/audit | advisory receipts, task events, source/output digests | Append-only simulation evidence | Independent audit, operator-facing task history and retention pending |

Technical accountability: platform engineering owner; departmental approval reserved to authorized human officials. No agent possesses spending, enforcement, public-warning, incident-confirmation or physical-actuation permissions.

## PD-01 control crosswalk

| Control | Assessment | Evidence / remaining requirement |
|---|---|---|
| 1 identities and least privilege | PARTIAL | Application role/scope checks, disposable restricted login proof; separately provisioned runtime agents absent |
| 2 authoritative state/evidence | PARTIAL | Migration 0017 receipts and 0018 task events; production authority and retention unverified |
| 3 dependencies/idempotency | PARTIAL | V3 fixed graph, native competing transitions; distributed coordination pending |
| 4 trust and injection | PARTIAL | Strict schemas, fixed review-code-only optional loopback adapter; independent adversarial/model tests pending |
| 5 independent verification | PARTIAL | Deterministic independent calculation, same runtime; separate verifier and human scientific acceptance pending |
| 6 bounded recovery | PARTIAL | Three-attempt/60-second lease defaults, failure containment; queue service, hard total inference deadline, distributed caps pending |
| 7 audit/versioning | PARTIAL | Durable source and report digests, task events; historical source reconstruction and audit/retention acceptance pending |
| 8 human approval | PARTIAL | Simulation-only, explicit role gates, no operational authority; real departmental approval chain unverified |
| 9 cost/resources/availability | PARTIAL | One process-local model slot, 32-token output, 8 KiB response, two-second socket timeout; real model performance/cost metrics absent |
| 10 fallback | PARTIAL | Deterministic guidance and model failure fallback; real provider failure drills pending |
| 11 data protection | PARTIAL | Scoped evidence and synthetic-only allowlist; complete deployment privacy, secrets and retention review pending |
| 12 continuous evaluation | NOT VERIFIED | Regression CI exists; operational drift, bias, hallucination and model-change evaluation absent |

## Acceptance evidence and gate

- [1,006 backend tests and frontend build](https://github.com/vishaltradewinds/Aranya/actions/runs/47284832750): passed at d3fd736; one warning.
- [Native task concurrency and recovery baseline](https://github.com/vishaltradewinds/Aranya/actions/runs/47284146466): passed at d57a114.
- Optional model adapter is disabled in departmental API; mocked tests do not establish working model inference or scientific quality.
- New specialist UI and browser regression are committed but require fresh acceptance.
- Threat priorities: stale or revoked identity, forged receipt, duplicate worker, altered dependency trace, untrusted model output, disclosure, blocked provider, runaway resource use. Keep no real data in synthetic labs.
- Fallback: deterministic review queue; no assertion of safety when evidence is absent. On task expiry use explicit recovery; after maximum attempts escalate to human. Do not silently rerun consequential actions.
- Release gate: HOLD / PD-01 NON-CONFORMANCE OPEN. No TRL upgrade or full swarm claim. Production deployment, physical activation and statutory acceptance remain unauthorized.

Next acceptance: real local model qualification in an isolated synthetic environment; independent verifier execution identity; bounded worker runtime and resource metrics; scoped durable task history UX; approved scientific and field validation. Reassess this register at each material change and after official review.
