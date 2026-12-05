from __future__ import annotations
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from .auth import Principal
from .commercial_identity import require_active_permission
from .db import SessionLocal, HandoverRecord, SettlementRecord, CommercialHandoverScope
from .commercial_work_authority import scoped_task, active_party, recipient_handover

router=APIRouter(prefix="/api/v1/transactions",tags=["transactions"])
class HandoverIn(BaseModel):
    to_party:str=Field(min_length=1,max_length=100)
    quantity:float|None=None
    unit:str|None=None
    evidence_id:str|None=None
    notes:str|None=Field(default=None,max_length=1000)
class AcceptIn(BaseModel):
    notes:str|None=Field(default=None,max_length=1000)
class SettlementIn(BaseModel):
    payer:str=Field(min_length=1,max_length=100)
    payee:str=Field(min_length=1,max_length=100)
    amount:float=Field(gt=0)
    currency:str=Field(default="INR",min_length=3,max_length=10)
    basis:str=Field(min_length=3,max_length=500)
    outcome_id:str|None=None

@router.post("/tasks/{task_id}/handover",status_code=201)
def create_handover(task_id:str,p:HandoverIn,principal:Principal=require_active_permission("transaction:handover")):
    with SessionLocal() as db:
        t=scoped_task(db,task_id,principal,write=True)
        if t.state not in {"IN_PROGRESS","EVIDENCE_PENDING"}:
            raise HTTPException(409,"Task is not ready for handover")
        if p.to_party==principal.user_id:
            raise HTTPException(409,"Independent counterparty required")
        active_party(db,p.to_party,principal.organization_id,"transaction:accept")
        if t.evidence_required or p.evidence_id is not None:
            raise HTTPException(409,"Task evidence binding not yet qualified")
        if db.query(CommercialHandoverScope).filter_by(task_id=task_id).first() is not None:
            raise HTTPException(409,"Handover already exists")
        h=HandoverRecord(id=f"ARH-{uuid4().hex[:12].upper()}",task_id=task_id,from_party=principal.user_id,to_party=p.to_party,quantity=p.quantity,unit=p.unit,evidence_id=p.evidence_id,state="PENDING_ACCEPTANCE",accepted_by=None,accepted_at=None,notes=p.notes,created_at=datetime.now(timezone.utc))
        db.add(h);db.flush()
        db.add(CommercialHandoverScope(handover_id=h.id,task_id=t.id,journey_id=t.journey_id,
            organization_id=principal.organization_id,sender_id=principal.user_id,recipient_id=p.to_party,
            created_at=h.created_at))
        t.state="HANDOVER_PENDING";t.updated_at=datetime.now(timezone.utc);db.commit();db.refresh(h)
        return {"id":h.id,"task_id":h.task_id,"from_party":h.from_party,"to_party":h.to_party,"quantity":h.quantity,"unit":h.unit,"evidence_id":h.evidence_id,"state":h.state}

@router.post("/handovers/{handover_id}/accept")
def accept_handover(handover_id:str,p:AcceptIn,principal:Principal=require_active_permission("transaction:accept")):
    with SessionLocal() as db:
        h,t=recipient_handover(db,handover_id,principal)
        if h.state!="PENDING_ACCEPTANCE" or t.state!="HANDOVER_PENDING":
            raise HTTPException(409,"Handover is not pending acceptance")
        h.state="ACCEPTED";h.accepted_by=principal.user_id;h.accepted_at=datetime.now(timezone.utc)
        h.notes=p.notes or h.notes
        # Receipt is not independent outcome verification or payable value.
        t.state="EVIDENCE_PENDING";t.updated_at=datetime.now(timezone.utc)
        db.commit();return {"id":h.id,"state":h.state,"accepted_by":h.accepted_by,"accepted_at":h.accepted_at}

@router.post("/tasks/{task_id}/settlements",status_code=201)
def create_settlement(task_id:str,p:SettlementIn,principal:Principal=require_active_permission("transaction:settlement")):
    with SessionLocal() as db:
        scoped_task(db,task_id,principal,write=True)
        raise HTTPException(409,"Settlement authority and verified payable outcome not yet qualified")

@router.post("/settlements/{settlement_id}/accept")
def accept_settlement(settlement_id:str,principal:Principal=require_active_permission("transaction:accept")):
    # No historical proposal has a qualified immutable party/value binding.
    # Do not disclose existence, change records, or initiate a payment.
    raise HTTPException(404,"Settlement not found")
