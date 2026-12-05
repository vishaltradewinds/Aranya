# ARANYA schema authority — PC-02.2

5 December 2026. Canonical application schema history: backend/alembic. Canonical legacy ORM declarations: backend/app/db.py. One versioned schema per authorized installation; one authoritative record, not a universal shared trust boundary.

The root alembic.ini is a compatibility entry point to the same backend migration directory, with absolute config-relative paths. The legacy root environment refuses execution. The old 0001_initial revision is preserved unchanged for historical evidence, not an alternative deployment chain. app.models reexports the existing mapped classes rather than declaring duplicate tables.

Canonical backend revisions remain unchanged (0001_aranya_initial through 0023_recovery_assessment). Departmental migrations contain SQL-defined records not represented by the initial commercial ORM metadata. Do not use autogenerate, create_all or ORM metadata equivalence as proof of complete managed schema correctness. Managed runtime requires migration-head and role checks; the current production HOLD remains.

## Existing database handling

- Inspect the actual catalog and alembic_version read-only before any change.
- If stamped 0001_initial, unversioned, unknown, divergent or partially populated: HOLD. Capture schema, constraints/indexes, row counts, provenance and a verified backup; reconcile against the frozen backend baseline and subsequent revisions in a disposable copy. Do not stamp, drop, replay or overwrite without reviewed evidence and approval.
- For canonical revisions, preserve immutable history and use a new reviewed migration for future changes. No automatic data migration or production role/grant changes are authorized.
- The root legacy revision remains visible for audit; direct execution is prohibited. Do not delete it until provenance and data-preservation obligations are resolved.

## Acceptance

Test both config paths from an unrelated working directory, revision history identity, ORM object identity, refusal of legacy execution, and native PostgreSQL/PostGIS replay and populated-data preservation. Separate domain data access, actor lifecycle, complete grants/RLS and legacy commercial authorization remain unresolved.
