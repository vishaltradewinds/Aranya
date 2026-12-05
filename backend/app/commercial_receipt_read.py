"""Historical receipt retrieval, not current evidence integrity verification.

Only the exact currently authorized actor may recover their receipt. The
existing immutable receipt and packet/manifest are authoritative; no new
mutation, replay or historical evidence backfill is performed.
"""
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from .db import (CommercialOutcomeReview,CommercialOutcomeManifest,WorkOutcomeRecord,
                 CommercialHandoverAcknowledgement,CommercialHandoverPacket,CommercialHandoverScope,
                 CommercialJourneyScope,JourneyRecord,WorkTaskRecord,HandoverRecord)
from .commercial_identity import assert_current_commercial_identity
from .commercial_task_evidence import reviewer_task,canonical_digest

def missing():
    return HTTPException(404,"Receipt not found")

def conflict():
    return HTTPException(409,"Receipt requires reconciliation")

def response(body):
    return JSONResponse(jsonable_encoder(body),headers={"Cache-Control":"no-store",
        "X-Content-Type-Options":"nosniff"})

def review_receipt(db,task_id,outcome_id,principal):
    task,scope,_=reviewer_task(db,task_id,principal,write=True)
    r=db.get(CommercialOutcomeReview,outcome_id)
    if r is None or r.task_id!=task_id or r.reviewer_id!=principal.user_id or r.reviewer_org_id!=principal.organization_id:
        raise missing()
    o=db.get(WorkOutcomeRecord,outcome_id)
    if o is None or o.task_id!=task_id or o.state!="DOCUMENTED" or o.evidence_id!=r.evidence_id:
        raise conflict()
    m=db.get(CommercialOutcomeManifest,outcome_id)
    version=1
    if m is not None:
        # Reconcile the historical receipt with its immutable manifest and
        # current claim fields. Do not read or attest current payload bytes.
        try:
            items=m.manifest["items"]
            anchor=items[0]
            expected=canonical_digest({"version":2,"outcome_id":o.id,"task_id":task.id,
                "outcome_type":o.outcome_type,"notes":o.notes,"manifest_digest":m.manifest_digest})
            valid=(m.task_id==task.id and m.manifest["version"]==2 and
                m.manifest["task_id"]==task.id and m.manifest["organization_id"]==scope.organization_id
                and m.manifest["owner_id"]==scope.owner_id and canonical_digest(m.manifest)==m.manifest_digest
                and anchor["id"]==r.evidence_id and anchor["sha256"]==r.content_hash
                and expected==r.outcome_digest)
        except (KeyError,TypeError,ValueError,IndexError):
            raise conflict() from None
        if not valid:
            raise conflict()
        version=2
    else:
        # Historical v1 receipt lacks immutable claim manifest. Preserve it,
        # but do not advertise full original claim reconstruction.
        if not r.outcome_digest or not r.content_hash:
            raise conflict()
    return {"kind":"documentary_review","receipt_state":"RECORDED",
        "outcome_id":r.outcome_id,"task_id":r.task_id,"reviewer_id":r.reviewer_id,
        "reviewer_org_id":r.reviewer_org_id,"outcome_digest":r.outcome_digest,
        "evidence_id":r.evidence_id,"content_hash":r.content_hash,
        "note":r.note,"recorded_at":r.recorded_at,"manifest_version":version,
        "current_evidence_verified":False,"historical_authority_verified":False,
        "physical_outcome_verified":False,"payable":False}

def handover_receipt(db,handover_id,principal):
    # Recovery belongs to the recorded recipient even if the sender later
    # becomes inactive. This is not permission to accept a new handover.
    assert_current_commercial_identity(db.connection(),principal,lock=True)
    s=db.get(CommercialHandoverScope,handover_id)
    if s is None or s.recipient_id!=principal.user_id or s.organization_id!=principal.organization_id:
        raise missing()
    r=db.get(CommercialHandoverAcknowledgement,handover_id)
    if r is None or r.recipient_id!=principal.user_id:
        raise missing()
    h=db.get(HandoverRecord,handover_id)
    p=db.get(CommercialHandoverPacket,handover_id)
    j=db.get(JourneyRecord,s.journey_id)
    scope=db.get(CommercialJourneyScope,s.journey_id)
    t=db.get(WorkTaskRecord,s.task_id)
    if (h is None or p is None or j is None or scope is None or t is None
        or scope.owner_id!=s.sender_id or scope.organization_id!=s.organization_id
        or j.stakeholder_id!=s.sender_id or t.journey_id!=s.journey_id
        or h.task_id!=s.task_id or h.from_party!=s.sender_id or h.to_party!=s.recipient_id
        or h.state!="ACCEPTED" or h.accepted_by!=s.recipient_id or h.accepted_at is None):
        raise conflict()
    try:
        valid=(p.packet["version"]==1 and p.packet["handover_id"]==handover_id
            and p.packet["task_id"]==s.task_id and p.packet["journey_id"]==s.journey_id
            and p.packet["sender_id"]==s.sender_id and p.packet["recipient_id"]==s.recipient_id
            and p.packet["organization_id"]==s.organization_id
            and canonical_digest(p.packet)==p.packet_digest==r.packet_digest)
    except (KeyError,TypeError,ValueError):
        raise conflict() from None
    if not valid:
        raise conflict()
    return {"kind":"handover_acknowledgement","receipt_state":"RECORDED",
        "handover_id":handover_id,"task_id":s.task_id,"recipient_id":r.recipient_id,
        "packet_digest":r.packet_digest,"note":r.note,"recorded_at":r.recorded_at,
        "current_evidence_verified":False,"historical_authority_verified":False,
        "physical_outcome_verified":False,"payable":False}
