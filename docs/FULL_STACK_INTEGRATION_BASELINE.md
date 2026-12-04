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


## EFPE-24 — project-local ASU equipment qualification register (3 December 2026)

Manufacturer pages checked 3 December 2026. This is a reference portfolio
for technical discovery, not a purchasing shortlist or approved BOM.
Prioritize reuse of existing departmental equipment, then Indian finished
OEM products and comparative international alternatives. Supplier country,
origin of components, local content, certification, exact part, price and
delivery must be independently established. No inventory purchases.

| ID / equipment function | Manufacturer reference / documented capability | Adapter or acceptance decision |
|---|---|---|
| EQ01 visible and thermal imagery | Axis Q1952-E thermal, ONVIF documentation https://help.axis.com/en-us/axis-q1952-e | Read-only image/event interface discovery; evaluate detection versus radiometry, coverage, privacy, storage, false alerts; visible camera model and Indian alternative still open |
| EQ02 weather station | Omicron WCD 6816 RS485 Modbus https://omicron.in/en/product/wcd-6816-compact-weather-station/ ; Vaisala WXT530 firmware/order-dependent Modbus RTU https://docs.vaisala.com/r/M211840EN-G/en-US/GUID-31C79EF9-D2F9-4812-9BF2-BE5738A6D673 | Existing offline Modbus adapter; exact manufacturer map and calibration required |
| EQ03 environmental measurement | Sensirion SPS30 particulate sensor UART/I2C https://sensirion.com/sps30 | Component-level reference only; require finished third-party outdoor instrument, sampling and calibration; CO and independent gas instrument not yet selected; no own assembly |
| EQ04 industrial edge | India-first Ficus Weblogger Linux ARM, RS485/RS232/RS422 https://www.ficussystems.com/products/weblogger/ ; Atreyo AIC-1708 Linux/RS485/GbE and optional SSD/LTE https://atreyo.in/en/products/computers-gateways/industrial-computer-AIC-1708 | Verify runnable signed edge stack, protected key store, resource and power budgets, storage endurance, recovery and support; no hardware acquisition |
| EQ05 industrial I/O | Moxa ioLogik E1200 Modbus TCP, SNMP and REST https://moxa.com/en/products/industrial-edge-connectivity/controllers-and-ios/universal-controllers-and-i-os/iologik-e1200-series | Optional isolated read-only I/O; model-specific inputs and addressing, no control outputs |
| EQ06 cellular backhaul | Teltonika RUT956 LTE, Ethernet, RS232/RS485 https://www.teltonika-networks.com/products/routers/rut956 ; India-first Atreyo router families https://atreyo.in/en/products | Confirm actual carrier/site coverage, failover, antenna, security, approval, recurrent cost and Indian variant; no cloud subscription assumption |
| EQ07 low-rate long-range link | Milesight UG67 outdoor LoRaWAN, IN865 option https://www.milesight.com/iot/product/lorawan-gateway/ug67 | Optional sensor transport only; site survey, regional variant, duty cycle, link budget, applicable radio approvals and network server needed; no video streaming |
| EQ08 solar generation | Waaree small solar module portfolio https://shop.waaree.com/small-solar-modules/ | Passive generation; derive Wp from load, shading, worst-month yield and electrical design; no model or quantity selected |
| EQ09 charge controller | Victron SmartSolar 100/30 and 100/50 VE.Direct https://www.victronenergy.com/media/pg/Manual_SmartSolar_MPPT_100-30__100-50/en/technical-specifications.html | Read-only diagnostics candidate; no configuration/control; model voltage/current compatibility and protocol samples pending |
| EQ10 storage battery | Exide tubular solar batteries, flooded and gel families https://www.exideindustries.com/products/solar-batteries/tubular-solar-batteries-new.aspx | Passive battery; separate compatible monitor required for credible charge estimate; chemistry, containment, autonomy, temperature, maintenance and waste obligations pending |
| EQ11 DC power measurement | Elmeasure DC energy meters RS485/Modbus RTU https://www.elmeasure.com/energy-and-power-monitors/dc-energy-meters | Existing Modbus parser reusable after exact register and electrical qualification; no inference that voltage alone proves battery charge |
| EQ12 enclosure and mounting | Rittal AX plastic enclosure family up to IP66 https://webinfo.rittal.com/en/plastic-enclosures-ax | Confirm exact assembled system ingress rating, heat, ventilation, corrosion, wildlife-safe siting and structural authority; no universal rating |
| EQ13 surge and circuit protection | Schneider Electric India DC devices https://www.se.com/in/en/product-subcategory/80030-acti-9-devices-for-dc-circuits-direct-current/ ; Phoenix Contact PV protection https://www.phoenixcontact.com/en-in/products/surge-protection/surge-protection-for-photovoltaic-systems/surge-protective-devices-for-photovoltaic-systems?p=4 | Competent electrical design determines voltage/current/fault rating, protection coordination, earthing, lightning and installation; not software-controllable |
| EQ14 storage and installation accessories | No exact finished model qualified | Industrial storage, time source, isolated serial adapters, cable/glands, PoE if required, mounts, spares and test instruments; existing compatible assets first |

### Quantity and cost basis (not an order)

One approved ABU logical beat is not automatically one physical set. For
each proposed ASU set, count approved observation sources by coverage and
scientific need, not by a fixed camera/sensor bundle. Share edge, network and
power only after capacity and failure-domain review; record exact scope.
Compute daily Wh as sum of measured loads W multiplied by operating hours,
including conversion and idle losses. Derive battery usable Wh from required
autonomy and worst-case conditions; translate to rated capacity using
approved chemistry-specific usable fraction, degradation and temperature.
Derive PV Wp from daily energy, site-specific worst-month equivalent sun
hours and validated system efficiency. Do not assume a solar site in a forest.
Determine storage from signed event volume, video retention where authorized,
maximum outage and endurance. Cellular subscriptions and service OPEX must
be explicit. No numeric site inputs, costs or BOM quantities asserted.

### Qualification record and gates

For every equipment row retain exact SKU, manufacturer, country/local-content
evidence, firmware, manual/revision and source date, interfaces and data
rights, asset owner, installed scope, golden samples, parser tests, security,
calibration, power/environmental/physical acceptance, applicable certificate
IDs and validity, tender terms, vendor authorization and service terms,
cost/availability and approval. Status for all 14 functions: DISCOVERY_ONLY /
HOLD. Product pages support interface or family identification, not the
remaining gates. EQ03 and EQ14 have explicit finished-product gaps; EQ01
visible/Indian alternatives remain open. No field operation, OEM contact,
procurement or shared SHAKTI adoption authorized. Keep physical equipment,
software, evidence and permission lifecycle in the same project baseline.


## EFPE-28 — engineering lifecycle consolidation checkpoint (3 December 2026)

Exact accepted application commit: 00fc78bf06f80a8e4765bc75bd2dbfcdcf7371b0.
https://github.com/vishaltradewinds/Aranya/actions/runs/47132877809:
frontend job successful; backend job 144347060816 recorded **643 passed,
1042 warnings in 19.06s**. Warnings not yet classified; do not represent
this as warning-free. Native workflow 47132877815 was in progress at
checkpoint. The preceding EFPE-26 run 47131916408 failed at the browser
dossier review request. Scoped selectors were corrected; root cause not
independently established. The malformed dossier source replacement was
repaired and the corrected source and digest expression read back.

### Reconciled engineering evidence (supersedes earlier status snapshots)

| Workstream | Exact evidence / disposition |
|---|---|
| EFPE-19 concurrent camera replay and device revocation | fc61a455; CI 47127821314 and native 47127821329 succeeded |
| EFPE-20 durable edge cache, semantic integrity and abrupt process exit | 44b3a67b; CI 47128152181 and native 47128151782 succeeded; actual electrical interruption not tested |
| EFPE-21 scoped equipment continuity | 26ad98b2; CI 47128905752 and native 47128905910 succeeded |
| EFPE-22 synthetic infrastructure diagnostics | 5259dce1; CI 47129342022 and native 47129341859 succeeded; weather identity is lab proxy |
| EFPE-23 offline read-only Modbus decoding | 4e0c9531; CI 47130177104 and native 47130177570 succeeded; no real bus I/O or OEM map |
| EFPE-24 equipment discovery register | 6a6ccaa9; CI 47130795586 and native 47130795818 succeeded; fourteen function rows, none physically qualified |
| EFPE-25 site engineering/BOQ calculation | 20232b68; CI 47131300384 and native 47131300338 succeeded |
| EFPE-26 jurisdiction-scoped planning preview | 0414a51f; CI 47131916517 succeeded; native 47131916408 failed browser review request |
| EFPE-27 corrected design dossier, review and export | 00fc78bf; application CI 47132877809 passed; native 47132877815 pending at checkpoint |

Canonical planning path: hierarchy_bom.SiteDesign and site_design -> scoped
site_design_api preview -> design_snapshot input digest -> existing
deployment_dossier immutable payload -> independent dossier_review ->
scoped engineering-export -> browser JSON or numeric-only indicative BOQ
CSV. Legacy dossier payload shape preserved. No second dossier, database or
procurement system. Calculation version ARANYA-ASU-DESIGN/1 must be kept
reproducible; changing calculation semantics requires a new version and
historical verification support. No authentic site inputs, model-specific
qualification evidence, quotes, procurement or physical authorizations
are included. A successful hash is not independent evidence of truth.
The preview/dossier APIs are mounted only for simulation in development/test.

### Release gate decisions

E0 simulation scope remains authorized. E1/E2 official interface, science,
equipment and commercial discovery partial; E3 permanent production
privilege/identity architecture not accepted; E4 application regression
successful, native integrated acceptance pending at this checkpoint;
E5 physical validation and statutory evidence unavailable; E6 deployment
and E7 field assurance HOLD. Do not widen engineering until native
browser acceptance is reconciled. Next bounded work after success:
site-specific evidence and model/firmware/quotation qualification inside
the existing dossier contract, versioned historical design verification,
and restricted native planning/export tests. No automatic approval based
on a catalogue, numerical estimate or synthetic review. PR #2 remains
draft; no main merge or production database changes.


## EFPE-36 — consolidated native laboratory acceptance (3 December 2026)

Accepted exact application commit 2aad6af452eb7a5b649adb23cb78892e921edda5.
Both ARANYA CI 47138668868 and isolated runtime acceptance 47138669201
completed successfully. Backend: 646 passed, 129 warnings. Frontend build
successful. Native job 144367769219 completed all substantive stages,
including PostgreSQL/PostGIS replay, migration ownership separation,
TLS MQTT, device provisioning, evidence protection, restricted logins,
synthetic satellite evidence, backup/restore, restricted dossier
planning/review/export, Chromium browser, numeric telemetry and atomic
observation lifecycle.

Native restricted dossier probe: actor API checks 32, actor login
checks 21, concurrent revocation checks 12, managed role gate checks 2,
restricted API checks 14, restricted SQL checks 28. Numeric probe:
15 native numeric, 15 mediated write, 10 reader boundary and 9 structural
boundary checks. Direct SQL signature verification and production role
installation remain false. Browser logged one requested-review status
and zero repeated-action buttons; all four disconnect cleanup records
reported cleared credential, no context, equipment, device identifier,
dossiers, planning or disconnect controls. Native browser test also
completed engineering draft save and JSON/CSV downloads. Local document
replacement is not server-side bearer token revocation.

This supersedes the pending/failed native status recorded in EFPE-28.
The remaining 129 warnings include the previously investigated SQLite
unnamed CHECK reflection warning and test-client dependency deprecation.
Constraint preservation has regression coverage. Do not suppress warnings
or infer physical readiness from this successful lab run.

E4: isolated software and synthetic integration acceptance passed at the
identified commit. E1/E2 external ecosystem and commercial discovery remain
partial; permanent managed identity/privilege architecture, real interfaces,
scientific approval, exact OEM qualification, physical and statutory field
acceptance remain open. E5/E6/E7 field progression HOLD. The draft PR is
unmerged. Next bounded development: versioned equipment qualification
evidence inside the existing engineering dossier, exact model and firmware
references, source digest and independent review, unknown applicability
explicitly represented. No procurement, external commitment or deployment.

Evidence:
- https://github.com/vishaltradewinds/Aranya/actions/runs/47138668868
- https://github.com/vishaltradewinds/Aranya/actions/runs/47138669201


## EFPE-39 — first documented OEM read profile (3 December 2026)

EQ02 weather station: Vaisala WXT536, guide M211840EN-G, exact
published input register map:
https://docs.vaisala.com/r/M211840EN-G/en-US/GUID-7430D9C0-AC3F-4FD7-994E-2608A5966012/GUID-0448D1A6-416A-4E37-AA1E-7A61778ADCB7
Register semantics:
https://docs.vaisala.com/r/M211840EN-G/en-US/GUID-7430D9C0-AC3F-4FD7-994E-2608A5966012
Project-local profile VAISALA-WXT536-M211840EN-G-RTU/1 uses existing
Modbus RTU response validator, function 4 single-register declared
request contexts, zero-based addressing, model identity high byte 6
and software suffix (not exact firmware version). Maps humidity,
temperature, wind speed/direction, absolute air pressure, absolute rain
counter and wind quality; checks documented signedness, limits,
divisors, invalid sentinels and rain saturation. No differential rain
read or counter reset. No serial connection or polling. Synthetic
fixture response bytes and per-response SHA-256 retained in returned
offline result; read address context not echoed by Modbus RTU and not
authenticated by CRC. No automatic live telemetry or scientific
measurement promotion. Calibration, physical model/serial/firmware,
golden device captures, timing, installed interface and site approval
all remain HOLD.

Indian-first EQ02 candidate Omicron WCD 6816:
https://omicron.in/en/product/wcd-6816-compact-weather-station/
Catalogue specifies RS485 Modbus, 12–24 VDC and IP66; manufacturer
register map and exact firmware not located in the reviewed public
page. Do not substitute Vaisala addresses or synthetic register map.
Country-of-origin, availability, certification and quote remain
unverified. No purchase or external commitment.

Prior OEM backend contract exact commit cad0b43: 659 tests passed,
CI 47139877034 and native 47139876969 successful. UI commit b047bfd:
CI 47140320302 successful, 659 tests; native 47140320339 pending at
initial checkpoint. New WXT536 implementation d3612966 introduces 17
offline regression cases; final test execution pending. Existing
qualification declarations are unverified references, not OEM approval.


## EFPE-40 — camera read-response profile (3 December 2026)

OEM UI commit b047bfd passed application CI 47140320302 and complete native
acceptance 47140320339. WXT536 commit 2c36ede passed 676 backend tests
(including 17 new WXT536 cases) and frontend build, CI 47140847977.

EQ01 candidate: AXIS Q1952-E thermal camera. Manufacturer documentation:
https://help.axis.com/en-us/axis-q1952-e
https://www.axis.com/products/axis-q1952-e/support
ONVIF operations index:
https://www.onvif.org/onvif/ver20/util/operationIndex.html
The manufacturer describes ONVIF accounts and media profiles. Exact
firmware-specific ONVIF conformity and model/SKU applicability remain
external qualification requirements. Direct WSDL retrieval was unavailable
during this review; the implemented subset is not schema or conformance
certification.

Profile AXIS-Q1952-E-ONVIF-MEDIA1-FIXTURE/1 processes synthetic SOAP 1.2
GetDeviceInformation, GetProfiles and GetStreamUri responses. Enforces
bounded UTF-8 XML, forbids DTD/declarations/processing instructions,
requires exact fixture identity and declared firmware, unique selected
profile, supported Media 1 encoder, resolution and reserved
camera.invalid RTSP URI. Outputs response digests, never the URI.
No network discovery, connection, real credentials, video acquisition,
configuration mutation, fire inference or stream-to-request binding claim.
17 new offline test cases at 5d2f94f; execution pending.
Physical acceptance and procurement remain HOLD.


## EFPE-41 — particulate sensing component interoperability (3 December 2026)

WXT536 commit 2c36ede: both CI 47140847977 and native 47140848159 passed.
Camera commit d8e10c4: CI 47141381690 passed, 693 backend tests including
17 new camera cases; native 47141381714 pending at initial verification.

EQ03 component reference: Sensirion SPS30. Manufacturer datasheet,
version 2.0 D1 June 2023:
https://sensirion.com/file/datasheet_sps30
Reviewed printed pages 2, 6, 18 and 19. The I2C 0x69 float-format
fixture profile verifies 3-byte data-ready response and 60-byte measured
value response; each two data bytes protected by CRC-8 (0x31, initial
0xff). Manufacturer example BEEF -> 92. The ten big-endian float
quantities represent four mass concentrations, five number concentrations
and typical particle size. Mass range 0–1000 ug/m3 and number range
0–3000 count/cm3 used for range screening. Nonfinite/negative values
are not normalized to zero; typical particle size checked for finite,
nonnegative value only (not a claimed manufacturer range).
No-new-sample is distinct from zero particulate concentration.

Profile SENSIRION-SPS30-I2C-FLOAT-FIXTURE/1 retains response bytes and
SHA-256, does not transmit I2C commands, start measurements or select
device mode. Caller-declared address, pointer and format are not
authenticated by CRC. Integer-format and UART profiles are excluded.
Data-ready does not independently prove measurement freshness or
identity. The component is not a field-ready EQ03 instrument:
qualified OEM enclosure, airflow, environmental range, power, data
gateway, calibration evidence and outdoor placement remain open.
CO/gas channels and wildfire thresholds remain separately unqualified.
No custom hardware manufacturing or assembly scope is introduced.
21 new offline tests added at b21cac8; execution pending.


## EFPE-42 — solar controller diagnostics (3 December 2026)

Camera commit d8e10c4 passed CI 47141381690 and native 47141381714.
SPS30 commit 177fa2f passed CI 47142153257 (714 backend cases, 129
warnings, frontend build); native 47142153339 pending at initial check.

EQ09 candidate: Victron SmartSolar MPPT 100/30, PID 0xA056.
Primary references:
https://www.victronenergy.com/upload/documents/VE.Direct-Protocol-3.34.pdf
https://www.victronenergy.com/media/pg/Manual_SmartSolar_MPPT_100-30__100-50/en/technical-specifications.html
https://www.victronenergy.com/live/vedirect_protocol:faq
Protocol revision 3.34 (14 April 2025), printed pages 5, 6, 12, 15.
VE.Direct text blocks use CRLF, tab-separated labels and values,
and one terminal binary checksum byte (sum modulo 256 equals zero).
Profile VICTRON-SMARTSOLAR-100-30-TEXT-FIXTURE/1 decodes V, I, VPV,
PPV, CS and ERR. Retains raw response and SHA-256. Reports missing
measurements and unknown/fault states explicitly. Project-local parser
bounds are not electrical limits. Strict synthetic serial and firmware
matching is not proof of physical identity. Unknown fields are ignored
with their names retained. Text-only single-block subset: asynchronous
HEX interleaving and stream reconstruction excluded, no serial I/O,
no commands, no configuration. Manufacturer-recommended isolated
interface and exact SKU/firmware qualification remain mandatory.

Battery state of charge, state of health and autonomy cannot be inferred
from charger voltage/current. Independent battery-monitor EQ11 profile
and site power commissioning remain separate gates. No electrical
installation or procurement authorization. 25 new offline tests added
at 9db3867; execution pending.


## EFPE-43 — independent battery-monitor profile (3 December 2026)

SPS30 commit 177fa2f passed CI 47142153257 and native 47142153339.
Solar controller commit 2b390ab passed CI 47142787390 (739 backend
tests, including 25 solar cases, 129 warnings; frontend build passed).
Native 47142787347 was still running at initial verification.

EQ11 candidate: Victron SmartShunt 500A/50mV, product ID 0xA389.
Primary protocol reference, VE.Direct 3.34:
https://www.victronenergy.com/upload/documents/VE.Direct-Protocol-3.34.pdf
Reviewed pages 6, 7, 11 and 14, including product ID, units, unavailable
values and alarm mask semantics. Operational limitations:
https://www.victronenergy.com/media/pg/SmartShunt/en/operation.html
https://www.victronenergy.com/media/pg/SmartShunt/en/technical-data.html

VICTRON-SMARTSHUNT-500A-TEXT-FIXTURE/1 reuses the bounded text block
checksum parser. Decodes reported voltage, current, instantaneous power,
consumed charge, SOC and time-to-go. CE/SOC/TTG unavailable marker is
not zero; TTG -1 indicates device-reported non-discharge, not verified
unlimited autonomy. Alarm mask preserves recognized and unknown bits.
Missing alarm is not an inactive alarm. Exact identity fields are
synthetic declarations. Raw bytes and digest retained. No control,
calibration, battery parameter writes, serial connection, live data or
certified electrical metering. Project parser limits are not electrical
ratings. Battery configuration, synchronization, physical installation,
measurement accuracy, battery health and load-test evidence remain
HOLD. Do not treat device estimates as independently verified capacity
or power continuity. 21 regression cases added at a8d9897; execution
pending. No procurement or physical activation.


## EFPE-44 — unified OEM interoperability registry (3 December 2026)

Solar controller commit 2b390ab passed application CI 47142787390
and complete native acceptance 47142787347. Battery monitor commit
6685445 passed application CI 47143317143 (760 backend tests including
21 independent battery-monitor cases; 129 warnings; frontend build).
Native 47143317202 was running at initial verification.

ARANYA-ASU-OEM-INTEROPERABILITY/1 is the closed, project-local offline
registry in backend/app/oem_interoperability.py. It dispatches five
existing documented profile decoders by exact profile and equipment
function, with no dynamic loading or live network/serial I/O. EQ01
camera, EQ02 weather, EQ03 particulate component, EQ09 solar controller
and EQ11 independent battery monitor preserve their individual evidence
limitations. EQ03 is explicitly component-only. Result digests and a
deterministically ordered set manifest bind the decoded evidence.
Missing functions and incomplete/invalid readings require review;
a complete fixture is not a healthy field set. All scientific use,
physical acceptance, power continuity and wildfire detection flags
remain false. The first set contract accepts one fixture per supported
function; this is not a physical inventory or a full 14-function BOM.

13 new regression cases at fc9e270 cover all five decoders in one
manifest, missing readings/functions, order-independent digest,
invalid dispatch and immutable registry. Execution pending.
Next: bind offline fixture execution results to declared OEM
candidates and the existing immutable dossier without changing
legacy evidence bytes; then expose a scoped simulated diagnostics
workflow. Actual OEM assets, gateway acquisition, field validation,
statutory approvals and procurement remain HOLD.


## EFPE-54 — durable signed diagnostic delivery (3 December 2026)

Consolidated verified baseline: 8de9778, application CI 47151249988
(852 tests passed, 145 warnings; frontend build), native runtime
47151249847 passed, including independently verified gateway receipt
mediation and rejection after revocation. Native restricted writer uses
disposable one-key policies and a trusted separate verifier, not
production write mediation or SQL-native Ed25519.

The existing private SQLite Outbox now stages an exact signed
diagnostic envelope in diagnostic_delivery, linked to its retained
diagnostic_captures parent with foreign keys enabled. This is bounded
by the existing capture quota; no additional database or private-key
persistence. Explicit expected gateway/key/public key and replay of
source bytes required at every attempt. The diagnostic-only path is
derived from verified scope; telemetry drain never sends diagnostics.
Only exact canonical server receipt identity, digests, UTC timestamp
and negative operational/physical flags are accepted. Transient or
lost responses retain the packet; denied or inconsistent responses
block until explicit retry. The original capture and signed envelope
remain retained even after acknowledgement. Local receipt counts are
not fresh authority checks. Receipt checksums detect corruption but
do not authenticate the server or prevent a privileged local actor
from fabricating a plausible acknowledgement; a trusted authenticated
transport is required. No automatic purge, rekey or physical delivery.

19 new integration cases added against the actual in-process
diagnostic API, including response loss after commit and restart,
revocation, replay, forged receipt rejection and corrupted signatures.
Execution pending at this checkpoint. Native loopback/TLS transport
and independent verifier integration in the delivery path remain to
be validated. No production DB, procurement or physical activation.


## EFPE-55–58 — gateway communication and departmental readiness (3 December 2026)

Verified baseline 4e79602: application CI 47171797196, 878 passed
(171 warnings), frontend build passed; native 47171797007 passed
server-authenticated loopback TLS, untrusted certificate and bearer
denial, response-loss replay, separate signature attestation and
restricted receipt insertion. Migration 0016 adds explicit gateway
read grants. Gateway workspace revalidates the latest historical
signed receipt; it does not assert live connectivity or physical health.

EFPE-57 adds native browser credential registration, independent
approval, diagnostic submission, revocation and logout checks, plus
a static restricted reader with explicit grant revocation and row
locking. At e35ca39 application CI 47173120011 passed; the new native
run was not visible when checked. Do not claim the new probe passed.

EFPE-58 adds a mobile-friendly, read-only operational overview within
the existing departmental session. It joins only already authorised
sensor reception, equipment registry, gateway workspace and synthetic
spatial snapshots by ASU ID in the selected beat. Source retrieval
times and permissions differ; no atomic or complete inventory is
claimed. Partial and unavailable results remain explicit. Dossiers
are unit-level only, not allocated to sets by inference. No new
authority, API, database or score is introduced. Live connectivity,
power, battery, local queue, physical maintenance, installed assets,
qualification and statutory authority remain unknown or HOLD.
Browser checks cover granted/absent scope, verified gateway history
and cleanup. Latest execution pending; no physical or production
deployment, procurement or operating authority.


## Wildfire operational lifecycle — integrated synthetic acceptance (4 December 2026)

Verified baseline: 5bc5388a2a0b575abd1324e5ea3a190c69dab158,
application CI 47355584079 (1207 passed, one warning; frontend build passed),
native runtime 47355584012 passed, including the interactive departmental
Chromium workflow. Artifact qualification 47355584177 failed the original
image, reduced frontend/backend and authenticated OpenSSL remediation gates.
Release and production activation remain HOLD.

One canonical migration chain through 0023_recovery_assessment, no duplicate
state stores. Manual/signed observation -> independent review -> synthetic
incident opening -> response assignment -> execution declaration -> independent
closure -> specialist recovery assessment. Native HTTP acceptance covers
11 opening, 12 assignment, 10 execution, 10 closure and 11 recovery checks;
the populated restoration proof matches 39 scoped table manifests and restores
32 protection triggers in disposable PostgreSQL/PostGIS (not production
ownership or ACL restoration). All records remain simulated and immutable.
Opening requires an actor distinct from submitter/reviewer; closure excludes
opener, assigner and executor, and recomputes the execution evidence digest.
Specialist assessment is not ecological outcome verification. One assignment,
one terminal execution declaration, one closure and one recovery assessment
per observation in this bounded implementation. Incomplete execution blocks
closure; no reassignment, cancellation, incident grouping or reopening yet.

The existing /forest workspace now provides action-scoped lifecycle readback
and five interactive forms, server-side live grant checks, exact receipt
binding, refresh, explicit simulation labels and session cleanup. The browser
acceptance exercises all five actions on the separately reviewed manual
observation using distinct lab identities, then reads back the completed
assessment and checks the ungranted IT identity. No token storage. Logout
clears the local session; it does not revoke separately issued bearer tokens.

Remaining gates: restricted production-role mediation for all lifecycle
mutations and reads; independent privilege/RLS and concurrency verification;
security remediation with authenticated dependency evidence; incident
reassignment/recovery semantics and approved real-world data/workflows;
field hardware, scientific validation, departmental authorization and
controlled deployment. No operational dispatch, actual wildfire suppression,
verified ecological recovery or physical activation is authorized.
