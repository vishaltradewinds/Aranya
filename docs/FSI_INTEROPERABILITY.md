# FSI–ARANYA interoperability — foundation FSI-01

Official reference crosswalk (accessed 2026-12-03):
- https://fsiforestfire.gov.in/Home/NRTDetails — NRSC-to-FSI processing, MODIS
  1 km and SNPP-VIIRS 375 m nominal resolution, SMS/CSV/KML dissemination,
  repeat detections and thermal anomaly limitations.
- https://fsiforestfire.gov.in/FirePointSearch/Search — published point-search
  fields include date, time, sensor, latitude, longitude, state, district,
  circle, division, range, range block and beat. Only the field descriptions
  were used; no actual location data was imported.
- https://vanagniportal.fsiforestfire.gov.in/ — layers for NRT detections,
  large fires, fire-prone areas, danger ratings, forest cover and forest type.
- https://fsiforestfire.gov.in/Home/PreFireDetails — separate pre-fire danger
  rating product, displayed as WMS.
- https://fsiforestfire.gov.in/Home/NRT_Feedback — feedback summary.
- https://fsiforestfire.gov.in/ — dashboard disclaimer recommends combining
  satellite alerts with other detection sources for tactical decisions.

## Implemented contract
The adapter is a pure offline module within ARANYA, not a new platform.
Its UTF-8 CSV header is:
    format,grid,alert_id,sensor,detected_at,x,y,simulated

The version is ARANYA-FSI-FIXTURE/1, grid is
ARANYA-SYNTHETIC-LOCAL-GRID/1, IDs begin SYN-, and simulation is true.
Only MODIS and VIIRS fixture types are allowed. Inputs are limited to 64 KiB
and 100 rows, unique fixture identifiers, timezone-aware timestamps and
bounded integer local-grid positions. The exact file SHA-256 is retained in
the comparison report. This header is invented for internal acceptance; it
is NOT an official FSI CSV schema or claim of compatibility.

The comparison accepts only the existing trusted server-produced synthetic
spatial assessment projection. A caller-selected illustrative local-grid
radius and time window identify observation candidates. Evidence digests,
observation identifiers, credential state and independent review state
are preserved. Nominal satellite resolution is informational, never used
as a calibrated radius. The position is current, not verified at event time.
No candidate or absence of candidates can prove or disprove a fire.
No official provenance, confidence, operation, physical authorization or
feedback delivery is claimed. No networking or database writes occur.

## Integration sequence
1. Bind the adapter to the existing scoped assessment service, not a
   client-supplied projection; enforce current tenant/unit/set grants.
2. Add a canonical external evidence register with exact source bytes,
   delivery provenance, receipt time, content digest, replay/conflict
   handling, custody controls, quarantine and independent validation.
3. Add a separate UI evidence layer, distinct from ASU sensor observations
   and statutory decisions. Test timestamp and spatial uncertainty and
   repeat overpasses without merging distinct events.
4. Obtain official sample CSV/KML files, data-access terms and written
   integration authorization from the relevant departmental authority.
   Confirm schema, timezone, CRS, product/source identifiers, official
   versioning and correction semantics. Evaluate safe KML parsing and
   approved WMS/WFS services only after verification.
5. Design a human-reviewed feedback export with source alert reference,
   field observations, verification state and provenance. Do not submit
   until approved interface, authority and delivery receipts are verified.

This module has no API route, persistent register, official schema adapter,
live feed, geographic mapping, field response engine or outbound feedback.
Real geographic data is intentionally excluded from this development batch.
