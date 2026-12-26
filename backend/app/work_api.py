from __future__ import annotations
from datetime import datetime, timezone
from uuid import uuid4
from typing import Any, Literal
from fastapi import APIRouter, HTTPException, File, UploadFile, Response, Query
from fastapi.responses import JSONResponse
from sqlalchemy import select, and_, or_, func
from pydantic import BaseModel, ConfigDict, Field
from .auth import Principal
from .commercial_receipt_read import review_receipt, response as receipt_response
from .commercial_transition_runtime import execute_transition, execute_review
from .db import RUNTIME
from .commercial_identity import require_active_permission
from .commercial_work_authority import scoped_journey, scoped_task, owner_scope
from .commercial_handover_packet import validated_packet
from .commercial_identity import assert_current_commercial_identity
from .db import CommercialJourneyScope, CommercialHandoverScope, HandoverRecord, CommercialTaskReviewGrant
from .network_api import scoped_network
from .db import SessionLocal, WorkTaskRecord, WorkOutcomeRecord, JourneyRecord, NetworkRecord, EvidenceObjectRecord, CommercialTaskEvidence, CommercialOutcomeReview, CommercialOutcomeManifest
from .commercial_task_evidence import MAX_BYTES, EVIDENCE_TYPES, evidence_for_task, outcome_evidence, reviewer_task, claim_digest, build_manifest, canonical_digest, load_review_manifest
import hashlib

router=APIRouter(prefix="/api/v1/work",tags=["work"])
class TaskContractResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    journey_id: str
    network_id: str | None
    assigned_to: str | None
    task_type: str
    title: str
    state: str
    quantity: float | None
    unit: str | None
    location: str | None
    due_at: datetime | None
    evidence_required: list[str]
    created_at: datetime
    updated_at: datetime


class TaskListItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    journey_id: str
    title: str
    state: str
    evidence_required: list[str]


class TaskPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[TaskListItemResponse]
    next_cursor: str | None


class RecoveryEvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    task_id: str
    evidence_type: Literal["PHOTO", "DOCUMENT", "NOTE", "MEASUREMENT"]
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int
    storage_status: Literal["DB_STORED"]


class RecoveryOutcomeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    task_id: str
    state: str
    manifest_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class RecoveryHandoverResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    task_id: str
    from_party: str
    to_party: str
    quantity: float | None
    unit: str | None
    state: str
    packet_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class RecoveryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    state: str
    evidence: list[RecoveryEvidenceResponse]
    outcome: RecoveryOutcomeResponse | None
    handover: RecoveryHandoverResponse | None
    physical_outcome_verified: Literal[False]
    payable: Literal[False]


class ReviewAssignmentItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome_id: str
    task_id: str
    title: str
    state: str


class ReviewAssignmentPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ReviewAssignmentItemResponse]
    next_cursor: str | None


class EvidenceCaptureResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    task_id: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int
    evidence_type: Literal["PHOTO", "DOCUMENT", "NOTE", "MEASUREMENT"]
    storage_status: Literal["DB_STORED"]


class OutcomeClaimResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    task_id: str
    outcome_type: str
    state: Literal["CLAIMED"]
    evidence_id: str | None
    manifest_digest: str | None = Field(pattern=r"^[0-9a-f]{64}$")
    notes: str | None
    created_at: datetime


class ReviewManifestItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    type: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bytes: int


class ReviewManifestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[2]
    task_id: str
    organization_id: str
    owner_id: str
    required_types: list[str]
    items: list[ReviewManifestItemResponse]


class OutcomeReviewInspectionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome_id: str
    task_id: str
    state: str
    outcome_type: str
    notes: str | None
    evidence_id: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    manifest: ReviewManifestResponse | None
    manifest_digest: str | None = Field(pattern=r"^[0-9a-f]{64}$")


class DocumentaryReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["documentary_review"]
    receipt_state: Literal["RECORDED"]
    outcome_id: str
    task_id: str
    reviewer_id: str
    reviewer_org_id: str
    outcome_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_id: str
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    note: str
    recorded_at: datetime
    manifest_version: int
    current_evidence_verified: Literal[False]
    historical_authority_verified: Literal[False]
    physical_outcome_verified: Literal[False]
    payable: Literal[False]


class OutcomeReviewReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome_id: str
    state: str
    outcome_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    physical_outcome_verified: Literal[False]
    payable: Literal[False]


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

@router.post("/tasks",status_code=201,response_model=TaskContractResponse)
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

@router.get("/tasks",response_model=TaskPageResponse)
def list_tasks(response:Response,journey_id:str=Query(...,pattern=r"^ARJ-[A-F0-9]{12}$"),
               limit:int=Query(25,ge=1,le=50),after:str|None=Query(None,pattern=r"^ART-[A-F0-9]{12}$"),
               principal:Principal=require_active_permission("work:read")):
    if RUNTIME.managed:
        raise HTTPException(503,"Restricted discovery not qualified for managed runtime")
    with SessionLocal() as db:
        scoped_journey(db,journey_id,principal,write=True)
        q=select(WorkTaskRecord.id,WorkTaskRecord.journey_id,WorkTaskRecord.title,
            WorkTaskRecord.state,WorkTaskRecord.evidence_required).join(
            JourneyRecord,JourneyRecord.id==WorkTaskRecord.journey_id).join(
            CommercialJourneyScope,CommercialJourneyScope.journey_id==JourneyRecord.id
        ).where(WorkTaskRecord.journey_id==journey_id,*owner_scope(principal))
        if after is not None:
            q=q.where(WorkTaskRecord.id>after)
        rows=db.execute(q.order_by(WorkTaskRecord.id).limit(limit+1)).mappings().all()
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return {"items":[dict(r) for r in rows[:limit]],
            "next_cursor":rows[limit-1]["id"] if len(rows)>limit else None}

@router.get("/tasks/{task_id}/recovery",response_model=RecoveryResponse)
def recover_task(task_id:str,response:Response,principal:Principal=require_active_permission("work:read")):
    if RUNTIME.managed:
        raise HTTPException(503,"Restricted recovery not qualified for managed runtime")
    with SessionLocal() as db:
        task=scoped_task(db,task_id,principal,write=True)
        ids=db.execute(select(CommercialTaskEvidence.evidence_id).where(
            CommercialTaskEvidence.task_id==task.id).order_by(CommercialTaskEvidence.evidence_id).limit(9)).scalars().all()
        if len(ids)>8:
            raise HTTPException(409,"Evidence reconciliation required")
        items=[]
        for eid in ids:
            b=evidence_for_task(db,task,eid,principal.user_id,principal.organization_id)
            items.append({"id":eid,"task_id":task.id,"evidence_type":b.evidence_type,
                "content_hash":b.content_hash,"size_bytes":len(b.payload),"storage_status":"DB_STORED"})
        outcomes=db.execute(select(WorkOutcomeRecord).where(WorkOutcomeRecord.task_id==task.id).limit(2)).scalars().all()
        if len(outcomes)>1:
            raise HTTPException(409,"Outcome reconciliation required")
        claim=None
        if outcomes:
            o=outcomes[0]
            m=db.get(CommercialOutcomeManifest,o.id)
            if m is None:
                raise HTTPException(409,"Historical outcome requires reconciliation")
            scope=db.get(CommercialJourneyScope,task.journey_id)
            _,_,manifest=load_review_manifest(db,task,o,scope)
            claim={"id":o.id,"task_id":task.id,"state":o.state,"manifest_digest":manifest.manifest_digest}
        proposals=db.execute(select(HandoverRecord).where(HandoverRecord.task_id==task.id).limit(2)).scalars().all()
        if len(proposals)>1:
            raise HTTPException(409,"Handover reconciliation required")
        proposal=None
        if proposals:
            h=proposals[0]
            s=db.get(CommercialHandoverScope,h.id)
            if (s is None or s.task_id!=task.id or s.journey_id!=task.journey_id or
                s.organization_id!=principal.organization_id or s.sender_id!=principal.user_id or
                h.from_party!=s.sender_id or h.to_party!=s.recipient_id):
                raise HTTPException(409,"Handover reconciliation required")
            packet=validated_packet(db,h,task,principal.organization_id)
            if packet is None:
                raise HTTPException(409,"Historical handover requires reconciliation")
            proposal={"id":h.id,"task_id":task.id,"from_party":h.from_party,"to_party":h.to_party,
                "quantity":h.quantity,"unit":h.unit,"state":h.state,"packet_digest":packet.packet_digest}
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return {"task_id":task.id,"state":task.state,"evidence":items,
            "outcome":claim,"handover":proposal,"physical_outcome_verified":False,"payable":False}

@router.get("/tasks/{task_id}",response_model=TaskContractResponse)
def get_task(task_id:str,principal:Principal=require_active_permission("work:read")):
    with SessionLocal() as db:
        t=scoped_task(db,task_id,principal)
        return task_view(t)

@router.post("/tasks/{task_id}/state",response_model=TaskContractResponse)
def set_task_state(task_id:str,p:TaskStateIn,principal:Principal=require_active_permission("work:update")):
    if RUNTIME.commercial_writer_passwords is not None or principal.identity_epoch is not None or principal.session_expires is not None:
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

@router.post("/tasks/{task_id}/outcomes",status_code=201,response_model=OutcomeClaimResponse)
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

@router.post("/tasks/{task_id}/evidence",status_code=201,response_model=EvidenceCaptureResponse)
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

@router.get("/tasks/{task_id}/evidence/{evidence_id}", responses={200: {
        "description": "Scoped binary evidence download; not a JSON response.",
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
        "headers": {
            "Content-Disposition": {"schema": {"type": "string"}},
            "X-Content-Type-Options": {"schema": {"type": "string"}},
            "Cache-Control": {"schema": {"type": "string"}},
            "Content-Length": {"schema": {"type": "integer"}},
        },
    }})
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

@router.get("/review-assignments",response_model=ReviewAssignmentPageResponse)
def list_review_assignments(response:Response,limit:int=Query(25,ge=1,le=50),
        after:str|None=Query(None,pattern=r"^ARO-[A-F0-9]{12}$"),
        principal:Principal=require_active_permission("evidence:review")):
    if principal.role.value!="COMPLIANCE":
        raise HTTPException(403,"Independent reviewer role required")
    if RUNTIME.managed:
        raise HTTPException(503,"Restricted discovery not qualified for managed runtime")
    with SessionLocal() as db:
        assert_current_commercial_identity(db.connection(),principal,lock=True)
        o,t,g,s,r,m=(WorkOutcomeRecord,WorkTaskRecord,CommercialTaskReviewGrant,
            CommercialJourneyScope,CommercialOutcomeReview,CommercialOutcomeManifest)
        q=select(o.id.label("outcome_id"),t.id.label("task_id"),t.title,o.state).select_from(o).join(
            t,t.id==o.task_id).join(JourneyRecord,JourneyRecord.id==t.journey_id).join(
            s,s.journey_id==JourneyRecord.id).join(g,g.task_id==t.id).join(
            m,and_(m.outcome_id==o.id,m.task_id==t.id)).outerjoin(r,r.outcome_id==o.id).where(
            g.reviewer_id==principal.user_id,g.reviewer_org_id==principal.organization_id,
            g.active.is_(True),func.length(func.trim(g.authority_ref))>0,
            s.owner_id!=principal.user_id,s.organization_id!=principal.organization_id,
            JourneyRecord.stakeholder_id==s.owner_id,o.evidence_id.is_not(None),
            or_(and_(o.state=="CLAIMED",t.state=="EVIDENCE_PENDING",r.outcome_id.is_(None)),
                and_(o.state=="DOCUMENTED",r.task_id==t.id,r.reviewer_id==principal.user_id,
                    r.reviewer_org_id==principal.organization_id)))
        if after is not None:q=q.where(o.id>after)
        rows=db.execute(q.order_by(o.id).limit(limit+1)).mappings().all()
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return {"items":[dict(row) for row in rows[:limit]],
            "next_cursor":rows[limit-1]["outcome_id"] if len(rows)>limit else None}

@router.get("/tasks/{task_id}/outcomes/{outcome_id}/review",response_model=OutcomeReviewInspectionResponse)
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

@router.post("/tasks/{task_id}/outcomes/{outcome_id}/review",status_code=201,response_model=OutcomeReviewReceiptResponse)
def review_outcome(task_id:str,outcome_id:str,p:DocumentaryReviewIn,
                   principal:Principal=require_active_permission("evidence:review")):
    if RUNTIME.commercial_review_passwords is not None or principal.identity_epoch is not None or principal.session_expires is not None:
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


@router.get("/tasks/{task_id}/outcomes/{outcome_id}/review/receipt",response_model=DocumentaryReceiptResponse)
def get_documentary_receipt(task_id:str,outcome_id:str,response:Response,
                            principal:Principal=require_active_permission("evidence:review")):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    with SessionLocal() as db:
        return receipt_response(review_receipt(db,task_id,outcome_id,principal))
