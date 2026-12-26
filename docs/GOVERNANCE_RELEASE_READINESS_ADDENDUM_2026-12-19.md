# ARANYA governance and release-readiness addendum

Status: **engineering control plan and qualification record**. This document does not create administrator identities, confer departmental authority, approve staging or production deployment, or authorize field operations.

Record date: 19 December 2026  
Repository: `vishaltradewinds/Aranya`  
Qualification PR: #3, branch `cto/spatial-postgis-qualification`  
Qualification source head: `fc129b08e2d5a80490fe05280f51db0a55751bc4`  
Qualification workflow: `50322731936`

## 1. Decision summary

The selected synthetic runtime pair completed its current-head qualification on the source head above. The `wolfi-api-qualification` job completed with 20 successful steps, zero failed steps and two intentionally skipped custody steps. The API and frontend passed strict HIGH/CRITICAL scans with zero findings, and exact-pair Chromium plus departmental, dossier and gateway acceptance completed successfully.

This is **candidate qualification evidence only**. It is not a staging deployment, institutional acceptance, statutory sign-off, production release or field validation.

The qualification pair is:

| Component | Exact image digest | Runtime identity |
|---|---|---|
| API | `sha256:21000f396562af7945b0616adcab3b4548a0abf88a8da5458c7714f06a46a83b` | Python 3.11, UID/GID 10001 |
| Web | `sha256:dee82840cd3adce53ddda8cdc370cfb2592577b522c6c7d401093b6724250b55` | Official Node 22.23.5, UID/GID 65532 |

The frontend candidate uses the separately verified official Node 22.23.5 release on an immutable Chainguard glibc-dynamic runtime base. Do not describe it as the previously proposed Distroless frontend.

The following diagnostic jobs in workflow `50322731936` failed and remain visible:
- `artifact-security`: Debian/package-managed diagnostic image scan failures.
- `package-managed-web-qualification`: strict package-managed frontend diagnostic failure.
- Wolfi package-matrix Node 22 and Node 24 jobs: exact pinned package versions were not available in the signed package index.

These failures are not waived. The selected Wolfi API + signed official Node 22 frontend route passed its own exact-image gates. No scanner threshold, CVE finding, lockfile or package pin was weakened to obtain that result.

The exact-pair custody packaging and upload steps were skipped. No durable external image custody is claimed.

## 2. Governance hold

Current administrator readiness remains:

`HOLD_NO_EXISTING_DUAL_CONTROL_PAIR`

The latest recorded readiness diagnostic found zero eligible administrators, zero dual-control organisations, eight identity-lifecycle write dependencies, zero direct runtime writes, and no existing independent authority pair. These are control-readiness observations, not permission to manufacture identities or bypass institutional onboarding.

**No administrator, reviewer, approver, verifier, service account or statutory authority may be created or represented as real by this engineering work.** Identity enrollment must be performed by the authorised Forest Department / organisation authority using its approved identity proofing and account lifecycle process.

## 3. Required dual-control evidence

Before any staging environment that depends on privileged administration can be accepted, the accountable organisation must provide independently verifiable evidence for all of the following:

1. Two distinct, named human administrators enrolled through the approved institutional identity process.
2. Verified role and organisational appointment for each administrator, with source evidence and effective dates.
3. Independent authentication factors and individual accounts; no shared credentials or shared recovery channel.
4. Explicit separation of duties: one administrator cannot approve their own privileged change or satisfy both sides of a two-person control.
5. A tested approval record binding requester, approver, action, target, reason, timestamp, policy version and immutable audit reference.
6. Joiner, mover, leaver and emergency-access procedures, including prompt revocation and periodic access recertification.
7. Negative tests demonstrating denial when either administrator is missing, inactive, out of scope, revoked or attempting self-approval.
8. Independent review of the evidence and test results by a designated security/governance reviewer who is not one of the two administrators.

No synthetic test user or CI identity counts toward these requirements. Until all eight items are satisfied, the dual-control gate remains HOLD.

## 4. Identity lifecycle qualification plan

The next implementation/verification work is limited to non-production, synthetic fixtures and test harnesses:

- Map all eight recorded identity-lifecycle write dependencies to their owning API, persistence boundary, policy check and audit event.
- Verify that privileged mutations require an authenticated actor, an in-scope organisation, an explicit permission and an independent second approval where policy requires it.
- Test replay, duplicate submission, stale approval, cross-organisation access, role downgrade, account suspension and revocation.
- Verify that revocation invalidates active sessions/tokens and is reflected in subsequent authorisation decisions.
- Ensure audit events are append-only from the application perspective and carry actor, approver, target, decision, policy version and correlation identifiers.
- Keep bootstrap, recovery and break-glass paths disabled unless a separately approved, institution-owned design and test evidence exist.
- Do not add production identities, mutate a production identity provider, change live grants, or enable administrative write paths.

A passing synthetic test is evidence of code behaviour only. Institutional identity proofing and authority remain external prerequisites.

## 5. Security diagnostic remediation

Keep the failed Debian/package-managed jobs as diagnostic findings. Remediation must be performed against the actual vulnerable dependency or base-image source, not by changing scanner policy.

For each finding:
- preserve the original artifact, scan database/version, exact image digest, package name/version, CVE and fixed-version information;
- confirm vulnerability status and remediation availability from the package publisher/advisory;
- update only through a reviewed base or dependency change with reproducible lockfile changes where required;
- rebuild and scan the exact resulting image archive at HIGH/CRITICAL;
- retain a same-archive SBOM, scan receipt, source commit and image digest;
- rerun relevant API/frontend and paired acceptance.

Do not suppress findings, downgrade severity, exclude packages, substitute a mutable tag, or call a diagnostic pass a selected-runtime pass. The selected Wolfi API + official Node 22 frontend qualification remains a distinct, successful route.

## 6. Evidence custody and independent review

The two qualified image archives were not packaged or uploaded by the workflow because the explicit custody input was not requested. Therefore:
- the image digests and qualification evidence are recorded, but durable image archive custody is not established by this run;
- do not assume registry availability or attempt promotion from a tag;
- before any staging consideration, establish an approved, access-controlled evidence store and record archive SHA-256, image digest, source SHA, SBOM, scan receipt, provenance, uploader, reviewer and retention policy;
- independently verify all hashes after transfer and document custody acceptance.

The candidate manifest is an evidence-consistency receipt. It does not itself cryptographically perform publisher verification, scan images, provision resources or authorise deployment.

## 7. Release gates and authority

| Gate | Current state | Required closure evidence |
|---|---|---|
| Exact synthetic API + frontend pair | Passed on source head above | Preserve run and pair receipts |
| Selected-image strict scans | Passed; zero HIGH/CRITICAL | Same-archive scan and SBOM retained |
| Paired browser and departmental/dossier/gateway synthetic acceptance | Passed | Independent evidence review |
| Debian/package-managed diagnostics | Failed | Remediate source dependencies/base and rescan |
| Exact Wolfi package Node 22/24 matrix | Failed due unavailable exact pins | Publisher-supported exact pin or retain separate official Node archive route |
| Qualified image custody | Not performed; skipped | Explicitly approved custody workflow and hash verification |
| Institutional dual-control administrators | HOLD | Two real institutionally enrolled administrators and independent review |
| Identity lifecycle and revocation institutional acceptance | Not established | Approved live institutional process and evidence |
| Isolated staging provisioning/deployment | Not performed | Separate explicit staging approval, owner, security reviewer and resource approval |
| Production deployment / field activation / statutory acceptance | HOLD | Separate formal authorisations and field/institutional evidence |

No gate may be inferred from another gate or from an earlier source revision.

## 8. Non-authorisations

This addendum does not authorise:
- PR merge, production or staging deployment, service or database mutation;
- changes to Render, Vercel, DNS, secrets, registry, identity provider or branch protection;
- creation of administrator identities or privileged grants;
- procurement, expenditure, hardware activation, field activity or statutory submission;
- a claim of Forest Department acceptance, production readiness or TRL advancement.

PR #3 remains draft, open and unmerged. Any source commit after the recorded qualification head invalidates exact-head qualification for the new head and requires fresh CI and qualification evidence.

## 9. Next engineering sequence

1. Preserve the successful exact-pair qualification and failed diagnostic artifacts.
2. Add a code-to-control map for the eight identity-lifecycle write dependencies, using synthetic-only test data.
3. Add or strengthen negative tests for dual approval, self-approval, cross-organisation scope and revocation; do not enable live writes.
4. Prepare a remediation matrix for the failed Debian/package-managed diagnostic findings without changing thresholds or pins speculatively.
5. Define the custody procedure and independent reviewer checklist; do not upload or publish images absent explicit custody approval.
6. Re-run CI and selected runtime qualification on any new PR head.
7. Keep governance, staging and production gates closed until their own evidence and approvals exist.

Checkpoint: `ARANYA-2026-12-19-WOLFI-PAIR-GOVERNANCE-READINESS-ADDENDUM`
