from __future__ import annotations
from datetime import datetime, timezone
from uuid import uuid4
from typing import Any
from fastapi import APIRouter, HTTPException, File, UploadFile, Response
from pydantic import BaseModel, Field
from .auth import Principal
from .commercial_receipt_read import review_receipt, response as receipt_response
from .commercial_transition_runtime import execute_transition, execute_review
from .db import RUNTIME
from .commercial_identity import require_active_permission
from .commercial_work_authority import scoped_journey, scoped_task
from .network_api import scoped_network
from .db import SessionLocal, WorkTaskRecord, WorkOutcomeRecord, JourneyRecord, NetworkRecord, EvidenceObjectRecord, CommercialTaskEvidence, CommercialOutcomeReview, CommercialOutcomeManifest
from .commercial_task_evidence import MAX_BYTES, EVIDENCE_TYPES, evidence_for_task, outcome_evidence, reviewer_task, claim_digest, build_manifest, canonical_digest, load_review_manifest
import hashlib

router=APIRouter(prefix="/api/v1/work",tags=["work"])
class TaskIn(BaseModel):
    journey_id:str
    network_id:str|None=None
    task_type:str=Field(min_length=2,max_length=80)
    title:str=Field(min_length=2,max_length=200)
    quantity:float|None=None
    unit:str|None=None
    location:str|None=None
    due_at:datetime|None=None
    evidence_required:list[str]=Field(default_factory=list,max_length=30)
class TaskStateIn(BaseModel):
    state:str=Field(min_length=2,max_length=50)
class OutcomeIn(BaseModel):
    outcome_type:str=Field(min_length=2,max_length=80)
    evidence_id:str|None=None
    evidence_ids:list[str]|None=Field(default=None,max_length=8)
    notes:str|None=Field(default=None,max_length=1000)

def task_view(t):
    return {"id":t.id,"journey_id":t.journey_id,"network_id":t.network_id,"assigned_to":t.assigned_to,"task_type":t.task_type,"title":t.title,"state":t.state,"quantity":t.quantity,"unit":t.unit,"location":t.location,"due_at":t.due_at,"evidence_required":t.evidence_required or [],"created_at":t.created_at,"updated_at":t.updated_at}

@router.post("/tasks",status_code=201)
def create_task(p:TaskIn,principal:Principal=require_active_permission("work:create")):
    with SessionLocal() as db:
        j=scoped_journey(db,p.journey_id,principal,write=True)
        if j.state!="INTENT_CONFIRMED":
            raise HTTPException(409,"Confirm intent before creating work")
        if p.network_id:
            scoped_network(db,p.network_id,principal)
        now=datetime.now(timezone.utc)
        t=WorkTaskRecord(id=f"ART-{uuid4().hex[:12].upper()}",journey_id=p.journey_id,network_id=p.network_id,assigned_to=None,task_type=p.task_type,title=p.title,state="OPEN",quantity=p.quantity,unit=p.unit,location=p.location,due_at=p.due_at,evidence_required=p.evidence_required,created_at=now,updated_at=now)
        db.add(t);db.commit();db.refresh(t);return task_view(t)

@router.get("/tasks/{task_id}")
def get_task(task_id:str,principal:Principal=require_active_permission("work:read")):
    with SessionLocal() as db:
        t=scoped_task(db,task_id,principal)
        return task_view(t)

@router.post("/tasks/{task_id}/state")
def set_task_state(task_id:str,p:TaskStateIn,principal:Principal=require_active_permission("work:update")):
    if RUNTIME.commercial_writer_passwords is not None:
        # Do not hold an owner transaction across the restricted write.
        # This lab-only read is scoped, and never writes task state.
        with SessionLocal() as db:
            scoped_task(db,task_id,principal)
        committed=execute_transition(RUNTIME,principal,task_id,p.state)
        with SessionLocal() as db:
            response=task_view(scoped_task(db,task_id,principal))
        response["state"]=committed
        return response
    if RUNTIME.managed:
        raise HTTPException(503,"Restricted transition execution not qualified for managed runtime")
    transitions={"OPEN":{"ACCEPTED","CANCELLED"},"ACCEPTED":{"IN_PROGRESS","CANCELLED"},"IN_PROGRESS":{"EVIDENCE_PENDING","CANCELLED"},"EVIDENCE_PENDING":{"CANCELLED"}}
    with SessionLocal() as db:
        t=scoped_task(db,task_id,principal,write=True)
        if p.state not in transitions.get(t.state,set()):
            raise HTTPException(409,"Work transition not qualified")
        t.state=p.state;t.updated_at=datetime.now(timezone.utc);db.commit();db.refresh(t);return task_view(t)

@router.post("/tasks/{task_id}/outcomes",status_code=201)
def record_outcome(task_id:str,p:OutcomeIn,principal:Principal=require_active_permission("work:outcome")):
    with SessionLocal() as db:
        t=scoped_task(db,task_id,principal,write=True)
        if t.state not in {"IN_PROGRESS","EVIDENCE_PENDING"}:
            raise HTTPException(409,"Work is not ready for outcome claim")
        if p.evidence_ids is not None and p.evidence_id is not None:
            raise HTTPException(422,"Use either evidence_id or evidence_ids")
        ids=p.evidence_ids if p.evidence_ids is not None else ([p.evidence_id] if p.evidence_id else [])
        if not ids and (t.evidence_required or p.evidence_ids is not None):
            raise HTTPException(409,"Task evidence required")
        manifest=build_manifest(db,t,ids,principal.user_id,principal.organization_id) if ids else None
        anchor=manifest["items"][0]["id"] if manifest else None
        if db.query(WorkOutcomeRecord).filter_by(task_id=task_id).first() is not None:
            raise HTTPException(409,"Outcome already claimed")
        o=WorkOutcomeRecord(id=f"ARO-{uuid4().hex[:12].upper()}",task_id=task_id,outcome_type=p.outcome_type,state="CLAIMED",evidence_id=anchor,notes=p.notes,created_at=datetime.now(timezone.utc))
        db.add(o);db.flush()
        if manifest is not None:
            db.add(CommercialOutcomeManifest(outcome_id=o.id,task_id=t.id,manifest=manifest,
                manifest_digest=canonical_digest(manifest)))
        t.state="EVIDENCE_PENDING";t.updated_at=datetime.now(timezone.utc);db.commit();db.refresh(o)
        return {"id":o.id,"task_id":o.task_id,"outcome_type":o.outcome_type,"state":o.state,"evidence_id":o.evidence_id,"manifest_digest":canonical_digest(manifest) if manifest else None,"notes":o.notes,"created_at":o.created_at}


class DocumentaryReviewIn(BaseModel):
    note:str=Field(min_length=1,max_length=1000)
    expected_digest:str=Field(pattern=r"^[0-9a-f]{64}$")

@router.post("/tasks/{task_id}/evidence",status_code=201)
async def capture_task_evidence(task_id:str,evidence_type:str,file:UploadFile=File(...),
                                principal:Principal=require_active_permission("work:outcome")):
    if evidence_type not in EVIDENCE_TYPES:
        raise HTTPException(422,"Unsupported evidence type")
    payload=await file.read(MAX_BYTES+1)
    if not payload:
        raise HTTPException(422,"Empty evidence")
    if len(payload)>MAX_BYTES:
        raise HTTPException(413,"Task evidence exceeds 1 MiB")
    digest=hashlib.sha256(payload).hexdigest()
    with SessionLocal() as db:
        task=scoped_task(db,task_id,principal,write=True)
        if task.state not in {"IN_PROGRESS","EVIDENCE_PENDING"}:
            raise HTTPException(409,"Task not ready for evidence")
        # Bound per-task storage; independent storage quota and lifecycle review remain pending.
        if db.query(CommercialTaskEvidence).filter_by(task_id=task_id).count()>=8:
            raise HTTPException(409,"Task evidence limit reached")
        eid=f"AREO-{uuid4().hex[:12].upper()}"
        now=datetime.now(timezone.utc)
        db.add(EvidenceObjectRecord(id=eid,entity_id=task_id,evidence_type=evidence_type,
            object_uri=f"evidence-db://{eid}",content_hash=digest,mime_type="application/octet-stream",
            size_bytes=len(payload),captured_by=principal.user_id,captured_at=now,storage_status="DB_STORED"))
        db.flush()
        db.add(CommercialTaskEvidence(evidence_id=eid,task_id=task_id,
            organization_id=principal.organization_id,owner_id=principal.user_id,
            evidence_type=evidence_type,content_hash=digest,payload=payload))
        db.commit()
        return {"id":eid,"task_id":task_id,"content_hash":digest,"size_bytes":len(payload),
                "evidence_type":evidence_type,"storage_status":"DB_STORED"}

@router.get("/tasks/{task_id}/evidence/{evidence_id}")
def read_task_evidence(task_id:str,evidence_id:str,principal:Principal=require_active_permission("work:read")):
    with SessionLocal() as db:
        try:
            task=scoped_task(db,task_id,principal)
            owner,org=principal.user_id,principal.organization_id
        except HTTPException as exc:
            if exc.status_code!=404:
                raise
            task,scope,_=reviewer_task(db,task_id,principal)
            owner,org=scope.owner_id,scope.organization_id
        binding=evidence_for_task(db,task,evidence_id,owner,org)
        return Response(content=binding.payload,media_type="application/octet-stream",headers={
            "Content-Disposition":'attachment; filename="task-evidence.bin"',
            "X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})

@router.get("/tasks/{task_id}/outcomes/{outcome_id}/review")
def inspect_outcome_review(task_id:str,outcome_id:str,principal:Principal=require_active_permission("evidence:review")):
    with SessionLocal() as db:
        task,scope,_=reviewer_task(db,task_id,principal)
        outcome=db.get(WorkOutcomeRecord,outcome_id)
        if outcome is None or outcome.task_id!=task.id or not outcome.evidence_id:
            raise HTTPException(404,"Outcome not found")
        binding,digest,manifest=load_review_manifest(db,task,outcome,scope)
        return {"outcome_id":outcome.id,"task_id":task.id,"state":outcome.state,
                "outcome_type":outcome.outcome_type,"notes":outcome.notes,"evidence_id":binding.evidence_id,
                "content_hash":binding.content_hash,"expected_digest":digest,
                "manifest":manifest.manifest if manifest else None,"manifest_digest":manifest.manifest_digest if manifest else None}

@router.post("/tasks/{task_id}/outcomes/{outcome_id}/review",status_code=201)
def review_outcome(task_id:str,outcome_id:str,p:DocumentaryReviewIn,
                   principal:Principal=require_active_permission("evidence:review")):
    if RUNTIME.commercial_review_passwords is not None:
        # Read-only scoped lookup; never hold owner locks across mediated writes.
        with SessionLocal() as db:
            task,scope,_=reviewer_task(db,task_id,principal)
            outcome=db.get(WorkOutcomeRecord,outcome_id)
            if outcome is None or outcome.task_id!=task.id or not outcome.evidence_id:
                raise HTTPException(404,"Outcome not found")
        state=execute_review(RUNTIME,principal,outcome_id,p.expected_digest,p.note)
        return {"outcome_id":outcome_id,"state":state,"outcome_digest":p.expected_digest,
                "physical_outcome_verified":False,"payable":False}
    if RUNTIME.managed:
        raise HTTPException(503,"Restricted review execution not qualified for managed runtime")
    with SessionLocal() as db:
        task,scope,grant=reviewer_task(db,task_id,principal,write=True)
        outcome=db.get(WorkOutcomeRecord,outcome_id)
        if outcome is None or outcome.task_id!=task.id or not outcome.evidence_id:
            raise HTTPException(404,"Outcome not found")
        if task.state!="EVIDENCE_PENDING" or outcome.state!="CLAIMED" or db.get(CommercialOutcomeReview,outcome_id):
            raise HTTPException(409,"Outcome not reviewable")
        binding,digest,manifest=load_review_manifest(db,task,outcome,scope)
        if digest!=p.expected_digest or not p.note.strip():
            raise HTTPException(409,"Review evidence or claim changed")
        db.add(CommercialOutcomeReview(outcome_id=outcome_id,task_id=task.id,
            evidence_id=binding.evidence_id,reviewer_id=principal.user_id,
            reviewer_org_id=principal.organization_id,authority_ref=grant.authority_ref,
            content_hash=binding.content_hash,outcome_digest=digest,note=p.note.strip(),
            recorded_at=datetime.now(timezone.utc)))
        outcome.state="DOCUMENTED"
        db.commit()
        return {"outcome_id":outcome_id,"state":"DOCUMENTED","outcome_digest":digest,
                "physical_outcome_verified":False,"payable":False}


@router.get("/tasks/{task_id}/outcomes/{outcome_id}/review/receipt")
def get_documentary_receipt(task_id:str,outcome_id:str,
                            principal:Principal=require_active_permission("evidence:review")):
    with SessionLocal() as db:
        return receipt_response(review_receipt(db,task_id,outcome_id,principal))
