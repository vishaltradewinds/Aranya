from __future__ import annotations
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from .auth import Principal
from .commercial_receipt_read import handover_receipt, response as receipt_response
from .commercial_transition_runtime import execute_handover
from .db import RUNTIME
from .commercial_identity import require_active_permission
from .db import SessionLocal, HandoverRecord, SettlementRecord, CommercialHandoverScope, CommercialHandoverPacket, CommercialHandoverAcknowledgement
from .commercial_work_authority import scoped_task, active_party, recipient_handover
from .commercial_task_evidence import build_manifest, canonical_digest, evidence_for_task
from .commercial_handover_packet import make_packet, validated_packet

router=APIRouter(prefix="/api/v1/transactions",tags=["transactions"])
class HandoverIn(BaseModel):
    to_party:str=Field(min_length=1,max_length=100)
    quantity:float|None=Field(default=None,gt=0,allow_inf_nan=False)
    unit:str|None=None
    evidence_id:str|None=None
    evidence_ids:list[str]|None=Field(default=None,max_length=8)
    notes:str|None=Field(default=None,max_length=1000)
class AcceptIn(BaseModel):
    expected_digest:str|None=Field(default=None,pattern=r"^[0-9a-f]{64}$")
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
        if p.evidence_id is not None and p.evidence_ids is not None:
            raise HTTPException(422,"Use either evidence_id or evidence_ids")
        ids=p.evidence_ids if p.evidence_ids is not None else ([p.evidence_id] if p.evidence_id else [])
        if not ids and (t.evidence_required or p.evidence_ids is not None):
            raise HTTPException(409,"Task evidence required")
        manifest=build_manifest(db,t,ids,principal.user_id,principal.organization_id) if ids else None
        if db.query(CommercialHandoverScope).filter_by(task_id=task_id).first() is not None:
            raise HTTPException(409,"Handover already exists")
        h=HandoverRecord(id=f"ARH-{uuid4().hex[:12].upper()}",task_id=task_id,from_party=principal.user_id,to_party=p.to_party,quantity=p.quantity,unit=p.unit,evidence_id=manifest['items'][0]['id'] if manifest else None,state="PENDING_ACCEPTANCE",accepted_by=None,accepted_at=None,notes=p.notes,created_at=datetime.now(timezone.utc))
        db.add(h);db.flush()
        db.add(CommercialHandoverScope(handover_id=h.id,task_id=t.id,journey_id=t.journey_id,
            organization_id=principal.organization_id,sender_id=principal.user_id,recipient_id=p.to_party,
            created_at=h.created_at))
        packet=make_packet(h,t,manifest,principal.organization_id) if manifest else None
        if packet is not None:
            db.flush()
            db.add(CommercialHandoverPacket(handover_id=h.id,packet=packet,packet_digest=canonical_digest(packet)))
        t.state="HANDOVER_PENDING";t.updated_at=datetime.now(timezone.utc);db.commit();db.refresh(h)
        return {"id":h.id,"task_id":h.task_id,"from_party":h.from_party,"to_party":h.to_party,"quantity":h.quantity,"unit":h.unit,"evidence_id":h.evidence_id,"state":h.state,"packet_digest":canonical_digest(packet) if packet else None}

@router.get("/handovers/{handover_id}/packet")
def inspect_handover_packet(handover_id:str,principal:Principal=require_active_permission("transaction:accept")):
    with SessionLocal() as db:
        h,t=recipient_handover(db,handover_id,principal)
        packet=validated_packet(db,h,t,principal.organization_id)
        if packet is None:
            raise HTTPException(404,"Handover packet not found")
        return {"packet":packet.packet,"packet_digest":packet.packet_digest,"state":h.state}

@router.get("/handovers/{handover_id}/packet/evidence/{evidence_id}")
def read_handover_evidence(handover_id:str,evidence_id:str,principal:Principal=require_active_permission("transaction:accept")):
    with SessionLocal() as db:
        h,t=recipient_handover(db,handover_id,principal)
        packet=validated_packet(db,h,t,principal.organization_id)
        if packet is None or evidence_id not in {item["id"] for item in packet.packet["evidence"]["items"]}:
            raise HTTPException(404,"Handover evidence not found")
        binding=evidence_for_task(db,t,evidence_id,h.from_party,principal.organization_id)
        return Response(content=binding.payload,media_type="application/octet-stream",headers={
            "Content-Disposition":'attachment; filename="handover-evidence.bin"',
            "X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})

@router.post("/handovers/{handover_id}/accept")
def accept_handover(handover_id:str,p:AcceptIn,principal:Principal=require_active_permission("transaction:accept")):
    if RUNTIME.commercial_handover_passwords is not None:
        # The restricted routine checks exact binding, both current actors,
        # evidence, terms, digest and state. No owner locks or owner mutation
        # before this transaction, and never fall back to the legacy path.
        state=execute_handover(RUNTIME,principal,handover_id,p.expected_digest,p.notes)
        # Preserve existing response contract. This is a scoped read after
        # commit; a later read failure cannot roll back the recorded receipt.
        with SessionLocal() as db:
            h,_=recipient_handover(db,handover_id,principal)
            if h.state!=state or h.accepted_by!=principal.user_id or h.accepted_at is None:
                raise HTTPException(503,"Handover receipt response unavailable")
            return {"id":h.id,"state":h.state,"accepted_by":h.accepted_by,"accepted_at":h.accepted_at}
    if RUNTIME.managed:
        raise HTTPException(503,"Restricted handover execution not qualified for managed runtime")
    with SessionLocal() as db:
        h,t=recipient_handover(db,handover_id,principal)
        if h.state!="PENDING_ACCEPTANCE" or t.state!="HANDOVER_PENDING":
            raise HTTPException(409,"Handover is not pending acceptance")
        packet=validated_packet(db,h,t,principal.organization_id)
        if packet is not None:
            if p.expected_digest!=packet.packet_digest:
                raise HTTPException(409,"Exact handover packet acknowledgement required")
            db.add(CommercialHandoverAcknowledgement(handover_id=h.id,recipient_id=principal.user_id,
                packet_digest=packet.packet_digest,note=p.notes,recorded_at=datetime.now(timezone.utc)))
        elif h.evidence_id is not None or t.evidence_required or p.expected_digest is not None:
            # Historical evidence-backed proposals did not freeze the terms;
            # preserve them without silently granting acknowledgement authority.
            raise HTTPException(409,"Historical handover requires reconciliation")
        else:
            h.notes=p.notes or h.notes
        h.state="ACCEPTED";h.accepted_by=principal.user_id;h.accepted_at=datetime.now(timezone.utc)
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


@router.get("/handovers/{handover_id}/receipt")
def get_handover_receipt(handover_id:str,principal:Principal=require_active_permission("transaction:accept")):
    with SessionLocal() as db:
        return receipt_response(handover_receipt(db,handover_id,principal))
