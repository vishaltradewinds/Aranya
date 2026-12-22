from __future__ import annotations
from datetime import datetime, timezone
from uuid import uuid4
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from pydantic import BaseModel, ConfigDict, Field
from .auth import Principal
from .commercial_identity import require_active_permission, assert_current_commercial_identity
from .commercial_work_authority import scoped_journey, owner_scope
from .db import SessionLocal, JourneyRecord, CommercialJourneyScope, RUNTIME
from .intent import understand
from .ai_api import IntentContext

router=APIRouter(prefix="/api/v1/journeys",tags=["journeys"])

class JourneyContractResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    stakeholder_id: str
    intent_type: str
    journey_key: str
    state: str
    intent: dict[str, Any]
    next_action: str
    created_at: datetime
    updated_at: datetime


class JourneyListItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    stakeholder_id: str
    intent_type: str
    journey_key: str
    state: str
    next_action: str


class JourneyPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[JourneyListItemResponse]
    next_cursor: str | None


class JourneyStartIn(BaseModel):
    message:str=Field(min_length=1,max_length=4000)
    context:IntentContext=Field(default_factory=IntentContext)

class JourneyAdvanceIn(BaseModel):
    state:str=Field(min_length=2,max_length=50)
    next_action:str=Field(min_length=1,max_length=200)

def view(j:JourneyRecord)->dict[str,Any]:
    return {"id":j.id,"stakeholder_id":j.stakeholder_id,"intent_type":j.intent_type,"journey_key":j.journey_key,"state":j.state,"intent":j.intent_payload,"next_action":j.next_action,"created_at":j.created_at,"updated_at":j.updated_at}

@router.post("",status_code=201,response_model=JourneyContractResponse)
def start_journey(payload:JourneyStartIn,principal:Principal=require_active_permission("journey:create")):
    parsed=understand(payload.message,payload.context.model_dump(exclude_none=True))
    now=datetime.now(timezone.utc)
    with SessionLocal() as db:
        assert_current_commercial_identity(db.connection(),principal,lock=True)
        j=JourneyRecord(id=f"ARJ-{uuid4().hex[:12].upper()}",stakeholder_id=principal.user_id,intent_type=parsed.intent_type.value,journey_key=parsed.journey_key,state="INTENT_IDENTIFIED",intent_payload=parsed.as_dict(),next_action=parsed.missing_questions[0] if parsed.missing_questions else "intent_confirm",created_at=now,updated_at=now)
        db.add(j);db.flush()
        db.add(CommercialJourneyScope(journey_id=j.id,organization_id=principal.organization_id,owner_id=principal.user_id,created_at=now))
        db.commit();db.refresh(j);return view(j)

@router.get("",response_model=JourneyPageResponse)
def list_journeys(limit:int=Query(25,ge=1,le=50),after:str|None=Query(None,pattern=r"^ARJ-[A-F0-9]{12}$"),
                  principal:Principal=require_active_permission("journey:read")):
    if RUNTIME.managed:
        raise HTTPException(503,"Restricted discovery not qualified for managed runtime")
    with SessionLocal() as db:
        assert_current_commercial_identity(db.connection(),principal,lock=True)
        q=select(JourneyRecord.id,JourneyRecord.stakeholder_id,JourneyRecord.intent_type,
            JourneyRecord.journey_key,JourneyRecord.state,JourneyRecord.next_action).join(
            CommercialJourneyScope,CommercialJourneyScope.journey_id==JourneyRecord.id
        ).where(*owner_scope(principal))
        if after is not None:
            q=q.where(JourneyRecord.id>after)
        rows=db.execute(q.order_by(JourneyRecord.id).limit(limit+1)).mappings().all()
        return JSONResponse({"items":[dict(r) for r in rows[:limit]],
            "next_cursor":rows[limit-1]["id"] if len(rows)>limit else None},
            headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

@router.get("/{journey_id}",response_model=JourneyContractResponse)
def get_journey(journey_id:str,principal:Principal=require_active_permission("journey:read")):
    with SessionLocal() as db:
        j=scoped_journey(db,journey_id,principal)
        return view(j)

@router.post("/{journey_id}/advance",response_model=JourneyContractResponse)
def advance_journey(journey_id:str,payload:JourneyAdvanceIn,principal:Principal=require_active_permission("journey:advance")):
    with SessionLocal() as db:
        j=scoped_journey(db,journey_id,principal,write=True)
        if (j.state,payload.state) not in {("INTENT_IDENTIFIED","INTENT_CONFIRMED"),("INTENT_IDENTIFIED","CANCELLED")}:
            raise HTTPException(409,"Journey transition not qualified")
        if payload.state=="INTENT_CONFIRMED" and j.intent_type=="UNKNOWN":
            raise HTTPException(409,"Intent clarification required")
        j.state=payload.state;j.next_action="plan_work" if payload.state=="INTENT_CONFIRMED" else "closed"
        j.updated_at=datetime.now(timezone.utc)
        db.commit();db.refresh(j);return view(j)
