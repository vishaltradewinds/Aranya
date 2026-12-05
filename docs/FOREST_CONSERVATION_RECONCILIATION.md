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
