"""Task-bound evidence custody and independent documentary review.

Use the existing evidence object registry; the bounded payload and immutable
binding are committed in the same database transaction. No external upload.
"""
import hashlib
import json
from fastapi import HTTPException
from sqlalchemy import select
from .db import (CommercialTaskEvidence, CommercialTaskReviewGrant,
                 CommercialJourneyScope, EvidenceObjectRecord, JourneyRecord, WorkTaskRecord, CommercialOutcomeManifest)
from .commercial_identity import assert_current_commercial_identity
from .commercial_work_authority import lock_query

MAX_BYTES=1048576
EVIDENCE_TYPES=frozenset({"PHOTO","DOCUMENT","NOTE","MEASUREMENT"})

def evidence_for_task(db, task, evidence_id, owner_id, organization_id):
    binding=db.get(CommercialTaskEvidence,evidence_id)
    obj=db.get(EvidenceObjectRecord,evidence_id)
    if (binding is None or obj is None or binding.task_id!=task.id
        or binding.owner_id!=owner_id or binding.organization_id!=organization_id
        or obj.entity_id!=task.id or obj.captured_by!=owner_id
        or obj.storage_status!="DB_STORED" or obj.evidence_type!=binding.evidence_type
        or obj.content_hash!=binding.content_hash or obj.size_bytes!=len(binding.payload)
        or hashlib.sha256(binding.payload).hexdigest()!=binding.content_hash):
        raise HTTPException(409,"Task evidence binding not established")
    return binding

def outcome_evidence(db,task,evidence_id,principal):
    if evidence_id is None:
        if task.evidence_required:
            raise HTTPException(409,"Task evidence required")
        return None
    binding=evidence_for_task(db,task,evidence_id,principal.user_id,principal.organization_id)
    if set(task.evidence_required or [])-{binding.evidence_type}:
        raise HTTPException(409,"All required evidence types must be bound; multi-object manifest not yet qualified")
    return binding

def reviewer_task(db,task_id,principal,*,write=False):
    assert_current_commercial_identity(db.connection(),principal,lock=write)
    if principal.role.value!="COMPLIANCE":
        raise HTTPException(404,"Task review not found")
    query=select(WorkTaskRecord,CommercialJourneyScope).join(
        JourneyRecord,JourneyRecord.id==WorkTaskRecord.journey_id).join(
        CommercialJourneyScope,CommercialJourneyScope.journey_id==JourneyRecord.id).where(
        WorkTaskRecord.id==task_id,JourneyRecord.stakeholder_id==CommercialJourneyScope.owner_id,
        CommercialJourneyScope.owner_id!=principal.user_id,
        CommercialJourneyScope.organization_id!=principal.organization_id)
    row=db.execute(lock_query(db,query,WorkTaskRecord,write)).one_or_none()
    if row is None:
        raise HTTPException(404,"Task review not found")
    task,scope=row
    q=select(CommercialTaskReviewGrant).where(
        CommercialTaskReviewGrant.task_id==task_id,
        CommercialTaskReviewGrant.reviewer_id==principal.user_id,
        CommercialTaskReviewGrant.reviewer_org_id==principal.organization_id,
        CommercialTaskReviewGrant.active.is_(True))
    if write and db.bind.dialect.name=="postgresql":
        q=q.with_for_update(read=True)
    grant=db.execute(q).scalar_one_or_none()
    if grant is None or not grant.authority_ref.strip():
        raise HTTPException(404,"Task review not found")
    return task,scope,grant

def claim_digest(outcome,binding):
    # Exact submitted claim content, not proof of real-world truth.
    doc={"outcome_id":outcome.id,"task_id":outcome.task_id,
         "outcome_type":outcome.outcome_type,"notes":outcome.notes,
         "evidence_id":binding.evidence_id,"evidence_type":binding.evidence_type,
         "content_hash":binding.content_hash}
    return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")).hexdigest()


def canonical_digest(doc):
    return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(",",":"),
        ensure_ascii=False,allow_nan=False).encode("utf-8")).hexdigest()

def build_manifest(db,task,ids,owner_id,organization_id):
    if not 1<=len(ids)<=8 or len(set(ids))!=len(ids):
        raise HTTPException(409,"Evidence manifest requires one to eight distinct objects")
    bindings=[evidence_for_task(db,task,eid,owner_id,organization_id) for eid in sorted(ids)]
    if set(task.evidence_required or [])-{b.evidence_type for b in bindings}:
        raise HTTPException(409,"Evidence manifest does not cover required types")
    return {"version":2,"task_id":task.id,"organization_id":organization_id,"owner_id":owner_id,
        "required_types":sorted(set(task.evidence_required or [])),
        "items":[{"id":b.evidence_id,"type":b.evidence_type,
                  "sha256":b.content_hash,"bytes":len(b.payload)} for b in bindings]}

def load_review_manifest(db,task,outcome,scope):
    row=db.get(CommercialOutcomeManifest,outcome.id)
    if row is None:
        # Preserve v1 reviews and permit only their existing exact single-object contract.
        binding=evidence_for_task(db,task,outcome.evidence_id,scope.owner_id,scope.organization_id)
        if set(task.evidence_required or [])-{binding.evidence_type}:
            raise HTTPException(409,"Legacy evidence does not cover required types")
        return binding,claim_digest(outcome,binding),None
    if row.task_id!=task.id or not isinstance(row.manifest,dict):
        raise HTTPException(409,"Outcome manifest mismatch")
    try:
        ids=[item["id"] for item in row.manifest["items"]]
        if not all(isinstance(eid,str) for eid in ids):
            raise ValueError("Invalid manifest item")
    except (KeyError,TypeError,ValueError):
        raise HTTPException(409,"Outcome manifest invalid") from None
    rebuilt=build_manifest(db,task,ids,scope.owner_id,scope.organization_id)
    if rebuilt!=row.manifest or canonical_digest(rebuilt)!=row.manifest_digest or outcome.evidence_id!=rebuilt["items"][0]["id"]:
        raise HTTPException(409,"Outcome manifest changed")
    anchor=evidence_for_task(db,task,outcome.evidence_id,scope.owner_id,scope.organization_id)
    digest=canonical_digest({"version":2,"outcome_id":outcome.id,"task_id":task.id,
        "outcome_type":outcome.outcome_type,"notes":outcome.notes,"manifest_digest":row.manifest_digest})
    return anchor,digest,row
