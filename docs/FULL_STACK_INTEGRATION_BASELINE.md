# ARANYA full-stack integration baseline

Status: engineering contract, not field acceptance. Consolidate in PR #2.
The current branch already includes device reception status; do not duplicate it.

| Layer | Existing foundation | Next acceptance boundary |
|---|---|---|
| OEM hardware | Virtual camera, gas and weather roles | Exact OEM model, interface, calibration, power and environmental qualification |
| Edge | Python signed v2 sender | Durable bounded outbox, restart recovery, protected keys, receipt verification |
| Network | HTTP JSON | Local TLS endpoint, MQTT broker with per-device ACL and authenticated bridge; LoRaWAN only for suitable low-rate sensors |
| Identity | JWT, scoped role and grants, Ed25519 | Machine identity separate from human sessions, rotation and revocation |
| Ingestion | Canonical key and receipt registry | Mandatory approved provisioning provenance, transaction-safe revocation |
| Persistence | Alembic, isolated SQLite tests | PostgreSQL 16 migration replay, least privilege, RLS, concurrency and recovery |
| GIS | Jurisdiction model | PostGIS synthetic geometry, restricted location access |
| Intelligence | Injected signals and independent review | Calibrated model evaluation, uncertainty, human decision, no automatic statutory action |
| Operations | Next.js forest workspace, reception API | Scoped equipment inventory, approval queue, reception status, browser and accessibility tests |
| Infrastructure | Managed runtime readiness | Reproducible local stack, backup/restore, observability and security acceptance |

## Integration contract
One canonical device registry and receipt ledger. The edge outbox is a temporary
delivery cache, never a second authoritative database. Persist the exact signed
envelope before transmission. Retry the same bytes; acknowledge only a matching
durable receipt. Bound storage and expose backpressure; never silently discard.
Authorization denial or identity conflict requires operator intervention, not
unbounded retries. No private keys in frontend, broker payloads or logs.

MQTT delivery acknowledgement is not application acceptance. A bridge must
preserve the original signed envelope, enforce topic-to-set/device binding and
return the canonical application receipt. Do not grant a broker service identity
blanket departmental access. Do not introduce a second ingestion path bypassing
the existing authorization transaction.

Reception freshness is not physical health. Distinguish missing receipts,
stale receipts, inactive credentials, unknown time and verified equipment
diagnostics. Never infer fire absence from connectivity loss.

## Acceptance sequence
1. Reconcile current branch and full migration graph, including concurrent work.
2. Enforce provisioning provenance at intake; define historical fixture handling.
3. Implement bounded persistent edge outbox and restart/replay acceptance.
4. Integrate local MQTT transport and per-device ACL negative tests.
5. Connect equipment management and reception UI to scoped APIs.
6. Run native PostgreSQL, full frontend/backend build, end-to-end browser and
   container acceptance before any release decision.
7. Qualify OEM equipment and site-specific statutory permissions separately.

No procurement, live forest data, production deployment or physical activation
is authorized by this baseline. Hardware quantities and costs remain subject to
site survey and OEM qualification. Existing statutory dossier gates remain
independent of synthetic device approval.
