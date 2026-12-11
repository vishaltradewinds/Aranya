# ADR — Forest Department product boundary

Consolidation note (5 December 2026): this remains the departmental isolation contract within the unified product defined in [ARCHITECTURE.md](ARCHITECTURE.md). A neutral common entry does not grant cross-domain access; department-only deployments must expose only approved departmental capabilities.

Status: founder-approved product direction, recorded for implementation in draft PR #2. Not government approval, certification, or a release decision.

## Mission and scope
ARANYA's flagship application is an operational wildfire prevention, preparedness, detection, verification, response coordination, closure and ecological recovery system for Indian Forest Departments. Madhya Pradesh is the initial implementation context; nationwide adoption is the design objective, not an established customer relationship. Forest preservation and human safety govern all optimisation. Government officials, not the vendor or AI, retain statutory and operational authority.

## Architecture decision
Keep one authoritative repository and common software foundation. Existing nature-based economy features remain preserved, but are a distinct application domain and must not appear in departmental navigation, searches, dashboards, reports, or APIs by default. No automatic sharing of identities, records, evidence, permissions or workflow authority between domains. Explicit lawful, scoped and audited interoperability only. Do not delete existing functionality. No second production platform or uncontrolled data duplication. Department-controlled data environments use the same versioned schema and codebase.

## User and workflow contract
- State headquarters: strategic oversight and aggregate reports; circle and division: operational supervision, incident review and resource planning; range and beat: authorized field observations and tasks; control room: review queue and coordination; IT/security administrators: access, configuration, audit; authorized scientific personnel: assessment. Titles and delegations are illustrative and configurable, not universal statutory powers.
- Distinguish forest hierarchy from civil district and disaster-management jurisdiction. Scope grants are explicit; hierarchy alone does not confer approval or access.
- Departmental UX: three principal experiences (strategic command, operational workspace, frontline mobile). Hindi/English and extensible localization; responsive, accessible GIGW-aligned interface; status and freshness visible; offline drafts with explicit synchronization and receipt. No marketplace/settlement UI within departmental workspace.
- Operational state: observation -> candidate -> authorized verification -> simulated incident -> approved response reference -> closure -> recovery. Preserve provenance, uncertainty, scope, history and review. Never present simulation as an actual fire. No automated dispatch, public warning, enforcement or ecological intervention.
- Combinatorial planner and SHAKTI-governed agent orchestration support authorized analysis, not decisions beyond delegated authority. Preserve deterministic fallback, bounded tasks and independent verification.
- Government alignment: follow the official-source applicability crosswalk and UX acceptance gates in GOVERNMENT_COMPLIANCE_AND_UX_ARCHITECTURE.md and the deployment design in WILDFIRE_SOFTWARE_PRODUCTION_ARCHITECTURE.md. Government certification and actual department approval remain outstanding.

## Software-first delivery and acceptance
Use fictional geometries, synthetic observations, simulated adapters and configurable generic administrative structures. Authentic datasets, surveillance placement, physical network design, scientific risk calibration, OEM qualification and state-specific operational constraints remain deferred; they are not software build prerequisites. Real emergency use requires separate operational qualification and authorization.
1. Audit and reconcile the existing remote codebase and local Batch 26 modules.
2. Establish scoped identity, domain isolation, canonical data and migration contracts before exposing new workflows.
3. Implement wildfire operational backend and planning/agent jobs; preserve existing APIs behind appropriate permissions.
4. Implement Next.js departmental UI and PWA; test role-specific navigation AND backend cross-domain denial, accessibility, offline replay and synthetic end-to-end journeys.
5. Build reproducible container deployment, run native PostgreSQL/PostGIS acceptance, backup/restore and security gates; deploy staging only under approved conditions.
6. Require explicit release approval; no paid infrastructure, official integrations or actual emergency operation authorized by this ADR.

Acceptance must include negative tests for cross-domain reads, writes, attachments, exports, searches, task access and agent tools. UI hiding is not authorization. No claim of implementation until evidence exists.
