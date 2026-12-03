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

## EFPE-01 — ecosystem crosswalk and acceptance reconciliation (3 December 2026)

Scope: public-source project research and existing simulation baseline, not operational
integration, scientific approval or field permission. No external system access or
real geographic data imported. Departmental authorities retain their systems of record.

| Ecosystem / primary source | Existing implementation at f5a959d6 | Decision and next evidence |
|---|---|---|
| FSI NRT: https://fsiforestfire.gov.in/Home/NRTDetails | backend/app/fsi_adapter.py, fsi_register.py; migration 0014 | INTEGRATE approved samples only; verify official schema, source identity, corrections, CRS/time and access; distinguish alert from confirmed fire |
| FSI risk maps: https://fsiforestfire.gov.in/Home/PreFireDetails and https://vanagniportal.fsiforestfire.gov.in/ | backend/app/spatial_assessment.py, spatial_workspace.py | ADAPT existing spatial workspace; confirm authorized WMS layer/version, time, CRS, staleness; risk is not observation |
| MP FAMS: https://mpforest.gov.in/img/files/Initiative.pdf, printed pp10–11 (2012-era example, screenshots checked) | backend/app/forest_context.py, forest_rbac.py, wildfire_observation.py, wildfire_review.py | RETAIN existing departmental authority; INTEGRATE only after interface, current SOP and identity confirmation. Historic FAMS already maps alerts to jurisdictions, messages staff and records field feedback; do not duplicate dispatch |
| SFRI: https://mpsfri.org/index.php/forest-utilization-division | backend/app/sensor_measurement.py, measurement_monitor.py, evidence_evaluation.py | ADAPT only after approved scientific method, inputs, validation and rights; March 2026 localized fire danger project lists objectives, not algorithm |
| M-STrIPES: https://ntca.gov.in/a/m-stripes/ and https://backend.ntca.gov.in/faqs/ | No verified adapter in PR inventory | RETAIN official patrol/ecology/conflict workflows; HOLD interface pending demand and access; protect sensitive wildlife data |
| e-Green Watch: https://egreenwatch.nic.in/ | No verified adapter in PR inventory | RETAIN forestry works system; HOLD future interoperability pending approved requirement and sample |
| PARIVESH: https://cpc.parivesh.nic.in/SingleWindow.aspx | backend/app/statutory_policy.py, deployment_dossier.py, dossier_review.py | REUSE dossier and link authorized clearance evidence; no independent clearance issue or assumed API |
| Departmental hierarchy and ASU-01 | backend/app/hierarchy_bom.py, asu_sets.py, forest_context.py | REUSE logical units and explicit direct grants; current approved hierarchy and site SOP required; no automatic authority inheritance or one-set-per-beat assumption |

### Scientific backlog
Public SFRI project listings establish research relevance, not findings or rights.
Localized danger rating: versioned method reference, required input/units, missing
data/uncertainty and independent evaluation. No fabricated coefficients.
Fireline criteria (https://www.mpsfri.org/index.php/biotechnology-division):
reference approved prescriptions and evaluate alternatives using synthetic GIS;
no field execution. Post-fire vegetation and fauna assessments
(https://mpsfri.org/index.php/habitat-ecology-division): record comparable
observations and sampling provenance, not automatic ecological conclusions.
Community coordination research (https://www.mpsfri.org/index.php/about-us/mission-and-goal):
confirm actual JFMC role, consent and authority before implementing action workflows.
Soil effects and fuel-load inputs require approved methods, baseline and calibration.
Scientific method onboarding must retain exact source/version, applicability,
validation, uncertainty, reviewer, approval and supersession. Until then use
only explicitly fictional fixtures; no operational danger score or recommendation.

### Hardware and commercial discovery
Two documented weather instrument candidates: Vaisala WXT530 series including
WXT536 (RS-485/Modbus RTU options:
https://docs.vaisala.com/r/M211840EN-G/en-US/GUID-6B30C4BA-CEF6-40DF-9F60-41935D25AB9D)
and Omicron WCD 6816 (RS485 Modbus:
https://omicron.in/en/product/wcd-6816-compact-weather-station/).
Exact installed configuration, register maps, calibration, supply, origin,
certification applicability, price, power, environmental rating and support
remain unqualified. Reuse existing compatible assets first. No procurement.
Camera/thermal, particulate/gas, edge, communications, power/enclosure and
service qualification remain open. Do not treat a catalogue as a tested BOM.
Public tender leads: MP Noradehi Wildlife wireless equipment and Sidhi
DFO/SDH/2024/Supply Fire Protection Equipment. These demonstrate procurement
categories only, not a current open bid, award, customer commitment or eligibility.
Source: https://mptenders.gov.in/nicgep/app (search by division/reference).
Obtain tender specifications, acceptance terms, quantities, maintenance,
qualification, budget and operating cost before commercial recommendation.

### Native acceptance evidence reconciled
PR #2 head f5a959d6ac649ecc3ed82b8aace837a9d128f806:
- https://github.com/vishaltradewinds/Aranya/actions/runs/47093282308:
  frontend npm build and backend pytest jobs succeeded.
- https://github.com/vishaltradewinds/Aranya/actions/runs/47093282456:
  isolated native-lab job succeeded, including container build, PostgreSQL/PostGIS
  migration replay, startup, TLS MQTT, privilege/grant locking, evidence guards,
  restricted login read routes, synthetic satellite evidence, backup/restore,
  restricted dossier write and browser workflow. Failure diagnostics skipped
  as expected. Job step conclusions checked; exact test totals not inspected.
These results apply only to that commit and disposable simulation profile.
No permanent runtime write authorization, per-set database isolation, actual
government integration, physical equipment qualification or operational readiness
is implied. Existing migration baseline and privilege issues remain open.
PR #1 is a separate unmerged documentation change (two files); PR #2 is the
existing engineering draft. No new PR, merge or duplicate policy proposed here.

### Next engineering sequence and acceptance
E0 scope: software simulation only; wildfire first, other domains discovery.
E1 discovery and E2 crosswalk: PARTIAL/BLOCKED for official access, science,
current SOPs, commercial and physical qualification.
E3 architecture: existing stack retained; final architecture acceptance blocked
by runtime privilege design and real interface evidence.
E4 simulation: CI success above; broader production acceptance blocked.
E5–E7 field validation, release and operational assurance: BLOCKED / not assessed.
Next bounded batch: inspect full runtime privilege/locking paths and freeze
historical migration baseline; define method provenance contract using existing
evidence services, avoiding a second registry. Actual engineering changes
require applicable research and scope gates; no new external connection, live
data, deployment or purchasing. Independent review not performed in this batch.


## EFPE-23 — OEM interoperability qualification (3 December 2026)

Verified application and native acceptance for EFPE-21 (47128905752, 47128905910)
and EFPE-22 (47129342022, 47129341859). These are synthetic results, not field
qualification. The diagnostic frame currently uses a weather identity as a
fixture-only proxy. It is not a real gateway identity.

| Manufacturer / reference | Documented interface | Decision / outstanding evidence |
|---|---|---|
| Omicron WCD 6816 — https://omicron.in/en/product/wcd-6816-compact-weather-station/ | RS485 Modbus | Indian supplier candidate; obtain exact register map, model/firmware, units, calibration, environmental qualification, compliance and commercial quote |
| Vaisala WXT530 series — https://docs.vaisala.com/r/M211840EN-G/en-US/GUID-FC5684D6-A239-4FE6-B385-E827EF1A27AD | RS485 Modbus RTU and other protocol options | Candidate; confirm actual ordered interface and configuration; no fictional mapping reused |
| Victron SmartSolar MPPT 100/30 and 100/50 — https://www.victronenergy.com/media/pg/Manual_SmartSolar_MPPT_100-30__100-50/en/features.html | VE.Direct communication | Candidate for power diagnostics; determine model-specific readable quantities and battery-monitor requirement; no remote control |
| Moxa ioLogik E1200 family — https://www.moxa.com/en/products/industrial-edge-connectivity/controllers-and-ios/universal-controllers-and-i-os/iologik-e1200-series | Modbus TCP, SNMP and REST among supported interfaces | Candidate for industrial I/O interoperability; exact variant, network isolation, supply and support unqualified |

Protocol reference: https://www.modbus.org/introduction-to-modbus and
https://www.modbus.org/modbus-specifications. Read register responses only
(functions 03/04); no coil/register writes or device configuration. New
backend/app/modbus_read_adapter.py validates offline captured fictional RTU
unit/CRC and TCP transaction/protocol/length/unit, expected function and count,
then reuses existing RegisterSource to retain decoded raw register values
inside signed evidence. The original wire response is not retained by this
adapter. CRC is transmission error detection, not authentication. RTU/TCP
read replies do not contain the requested starting address: a real reader
must correlate a single outstanding request and qualified profile, enforce
timeouts and reject stale/unsolicited replies. No live transport is enabled.

Qualification requires exact manufacturer part/firmware and manual revision;
documented address/function/encoding/endianness/scale/sentinels/units;
golden captures against a reference instrument; error/timeout/restart
validation; power, isolation, surge, environmental, calibration and field
acceptance evidence; applicable Indian certification and tender requirements;
vendor authorization, supply and lifecycle support; approved cost and
competent departmental permission. All remain HOLD. Reuse compatible installed
equipment first. No purchase, write commands, external connection or
hardware manufacture. No inference that a catalogue candidate is compliant
or commercially approved. The wider SHAKTI research-first hold is unchanged;
this is project-local synthetic interface engineering only.
