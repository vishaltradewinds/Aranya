# ARANYA Forest institutional authority contract — design gate

**Date:** 2027-01-02  
**Repository:** `vishaltradewinds/Aranya`  
**Status:** proposed domain contract; not a statutory authority register  
**Release posture:** PRODUCTION HOLD / NO-GO

## 1. Purpose and non-equivalence

This contract defines the minimum engineering shape for representing institutional authority separately from application identity and role-based access.

The following are distinct and must never be conflated:

1. **Authentication:** who is presenting the session.
2. **Membership:** whether that person currently belongs to an organization.
3. **Application role:** which software capabilities may be presented or invoked.
4. **Unit/action grant:** which application resources and actions are in scope.
5. **Institutional authority:** whether a competent authority has legally or administratively empowered the person to perform a specified function, within a defined jurisdiction and effective period.
6. **Decision record:** the actual human/institutional decision, made under the applicable procedure and linked to the authority instrument in force at that time.

A role, grant, signed token, database row, administrator action, model output or software-generated receipt cannot by itself create statutory authority.

## 2. Proposed authority instrument record

The eventual domain model should preserve, at minimum:

| Field group | Required meaning |
|---|---|
| Stable identity | Non-reusable instrument record ID and version |
| Issuing authority | Competent issuing office/body and verified issuer identity |
| Official reference | Instrument/order/delegation number and instrument type |
| Legal basis | Applicable statute, rule, government order, departmental delegation or other competent basis, with exact citation supplied by the authority owner |
| Subject | Exact person or office empowered; canonical user/office identity reference |
| Function | Explicit permitted function/action; no generic administrator or superuser authority |
| Jurisdiction | Organization, territorial scope and applicable unit identifiers; geometry version only when formally approved |
| Delegation chain | Parent instrument and delegator/delegate relationship where sub-delegation is legally permitted |
| Effective period | Effective-from, effective-until, issue date and recorded-at timestamps |
| Source evidence | Original document/object reference, content digest, media type, custody metadata and verification record |
| Status | Draft, submitted, verified, active, suspended, revoked, expired or rejected; transitions are append-only events |
| Verification | Verifier identity, competence basis, verification method, timestamp and evidence |
| Revocation/supersession | Revoking authority, reason/reference, effective time and successor instrument |
| Audit | Actor, event, prior version digest, new version digest and immutable event reference |

The exact legal basis, issuing authority catalogue, instrument types, delegation rules, jurisdiction taxonomy and retention requirements must be supplied or approved by the competent Forest Department and its legal/administrative authority. Engineering must not invent them.

## 3. Enforcement contract

For a protected action, the authorization decision must evaluate all of the following, at the time of the action:

- valid authenticated session and current canonical identity;
- active organizational membership and current identity epoch;
- active application role and explicit action permission;
- active unit/resource grant;
- active, verified authority instrument for the precise function;
- issuer and delegation chain still valid;
- territorial and organizational jurisdiction contains the target resource;
- action timestamp falls within the effective period;
- instrument has not been suspended, revoked, superseded or invalidated;
- any required separation of duties, quorum or independent review is satisfied.

For state-changing actions, current identity, grants and authority must be rechecked in the same transaction as the protected state transition, with explicit locking/serialization semantics to prevent revocation/approval races. A pre-request token check is not a substitute.

The authorization result should be a short-lived, action/resource-bound decision object or an equivalent transaction-local evaluation. It must not be a bearer capability that can be replayed for another action, unit, user or time.

## 4. Decision and evidence contract

Every protected institutional decision must record:

- exact decision type and target resource;
- human decision-maker and canonical identity;
- authority instrument ID and immutable version/digest relied upon;
- jurisdiction and scope evaluated;
- policy/rule version used;
- decision timestamp and effective time;
- evidence references and their evidence classes;
- independent reviewer/approver where required;
- outcome, reasons, conditions and correction/supersession linkage.

AI may summarize evidence, surface anomalies, draft options or prioritize review. AI must not be represented as the statutory decision-maker or use an application role to self-authorize a decision.

## 5. Separation of duties

The eventual policy must explicitly define which functions require:
- distinct requester and approver;
- distinct authority verifier and decision-maker;
- independent reviewer;
- quorum or multi-signature approval;
- escalation where no valid authority instrument is found.

These controls must be derived from competent instruments and approved procedures. A universal two-person rule must not be invented where the competent policy says otherwise; equally, engineering must not silently omit a mandated separation.

## 6. Lifecycle and race handling

The register should be append-only at the event level. Corrections must create a new version or superseding event rather than rewriting historical authority relied upon by an earlier decision.

Required lifecycle behaviors:
- activation only after source authenticity and competent verification;
- effective-date enforcement independent of data-entry date;
- immediate denial after suspension/revocation becomes authoritative;
- expiration without manual cleanup;
- parent delegation suspension/revocation cascades to dependent delegations where legally applicable;
- duplicate instrument/reference detection and conflict queue;
- stale cached authorization invalidation;
- immutable historical decision replay against the exact authority version then in force.

No record may be activated from a synthetic fixture or test identity.

## 7. Privacy, security and records management

Authority documents may contain personal and sensitive institutional information. The implementation must use:
- restricted source-document storage and scoped retrieval;
- encryption and managed key lifecycle;
- least-privilege access by function and jurisdiction;
- access and export audit;
- retention, archival, legal hold and lawful disclosure policy;
- tamper-evident digests and verifiable provenance;
- no public document URLs or broad commercial-domain access.

A digest proves byte consistency against a supplied source; it does not prove that the source is genuine, legally valid or issued by a competent authority.

## 8. Acceptance gates before implementation

The authority register must not be implemented as an operational authority system until all of the following are supplied:

1. Department-approved authority/instrument taxonomy and legal basis catalogue.
2. Competent issuing/verifying offices and their evidence-verification procedure.
3. Approved jurisdiction model and authoritative territorial source.
4. Delegation/sub-delegation and revocation rules.
5. Action-to-authority matrix for each statutory or institutional workflow.
6. Separation-of-duties and appeal/correction requirements.
7. Privacy, records-retention and disclosure requirements.
8. Named institutional product owner and acceptance authority.

Until then, engineers may implement only non-authoritative schemas, interfaces and synthetic fixtures that are clearly labelled and cannot authorize real actions.

## 9. Acceptance status

- This document is a proposed engineering contract, not a legal opinion or departmental approval.
- No authority instrument has been created, verified or activated.
- No statutory action has been enabled.
- No identity, role, unit grant or production setting has been provisioned or changed.
- All authority-dependent operational workflows remain NOT ACCEPTED.
