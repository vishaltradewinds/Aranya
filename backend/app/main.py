import os
from contextlib import asynccontextmanager
from fastapi import APIRouter,FastAPI,HTTPException
from pydantic import BaseModel,Field,ConfigDict
from fastapi.middleware.cors import CORSMiddleware
from enum import Enum
from uuid import uuid4
from datetime import datetime,timezone
from typing import Optional
from .db import SessionLocal,init_db,LotRecord,AuditRecord,LotTransitionRecord,EvidenceRecord,engine,RUNTIME
from .schema_readiness import check_database
from .runtime_config import require_release_authority
from .forest_context import make_forest_router
from .wildfire_observation import make_observation_router
from fastapi.responses import JSONResponse
from .state import LotStatus,can_transition
from .evidence import EvidenceType, EvidenceStatus as EvidenceLevel
from .regulatory import RuleRegistry,MP_BASELINE_RULES,RegulatoryStatus,RegulatoryContext
from .auth import Principal
from .commercial_identity import require_active_permission, assert_current_commercial_identity
from .commercial_lot_authority import scoped_lot
from .db import CommercialLotScope
from .ai_gateway import interpret
from .ai_api import router as ai_router
from .network_api import router as network_router
from .journey_api import router as journey_router
from .work_api import router as work_router
from .transaction_api import router as transaction_router
from .evidence_objects_api import router as evidence_objects_router
from .platform_capabilities import capability_document, PlatformCapabilitiesResponse
@asynccontextmanager
async def lifespan(_app):
    require_release_authority(RUNTIME)
    init_db()
    if RUNTIME.requires_migrations:
        check_database(engine, managed=True, require_restricted_role=RUNTIME.managed)
    yield

require_release_authority(RUNTIME)
app=FastAPI(title="ARANYA API",version="0.6.0",lifespan=lifespan)
if RUNTIME.commercial_epoch_read_key is not None:
    from .commercial_identity_session_lab import install_read_profile
    install_read_profile(app,RUNTIME)
allowed_origins=[x.strip() for x in os.getenv("ARANYA_ALLOWED_ORIGINS","http://localhost:3000,http://127.0.0.1:3000").split(",") if x.strip()]
app.add_middleware(CORSMiddleware,allow_origins=allowed_origins,allow_credentials=False,allow_methods=["*"],allow_headers=["*"])
# Domain exposure is selected at registration, not by hiding UI links.
economy_routes = APIRouter()
if RUNTIME.economy_enabled:
    app.include_router(ai_router)
    app.include_router(network_router)
    app.include_router(journey_router)
    app.include_router(work_router)
    app.include_router(transaction_router)
    app.include_router(evidence_objects_router)
if RUNTIME.forest_enabled:
    app.include_router(make_forest_router(engine))
    app.include_router(make_observation_router(engine, simulation=RUNTIME.simulation))
if RUNTIME.forest_enabled and RUNTIME.environment in {'development', 'test'} and RUNTIME.simulation:
    from .virtual_signed_intake import make_signed_router
    app.include_router(make_signed_router(engine, simulation=True))
    from .wildfire_review import make_review_router
    app.include_router(make_review_router(engine, simulation=True))
    from .wildfire_incident import make_incident_router
    app.include_router(make_incident_router(engine, simulation=True))
    from .wildfire_response import make_response_router
    app.include_router(make_response_router(engine, simulation=True))
    from .wildfire_closure import make_closure_router
    app.include_router(make_closure_router(engine, simulation=True))
    from .wildfire_recovery import make_recovery_router
    app.include_router(make_recovery_router(engine, simulation=True))
    from .wildfire_lifecycle import make_lifecycle_router
    app.include_router(make_lifecycle_router(engine, simulation=True))
    from .deployment_dossier import make_dossier_router
    app.include_router(make_dossier_router(engine, simulation=True))
    from .site_design_api import make_site_design_router
    app.include_router(make_site_design_router(engine, simulation=True))
    from .dossier_review import make_dossier_review_router
    app.include_router(make_dossier_review_router(engine, simulation=True))
    from .asu_sets import make_asu_sets_router
    app.include_router(make_asu_sets_router(engine, simulation=True))
    from .device_provisioning import make_device_provision_router
    app.include_router(make_device_provision_router(engine, simulation=True))
    from .gateway_diagnostics import make_gateway_router
    app.include_router(make_gateway_router(engine, simulation=True))
    from .gateway_workspace import make_gateway_workspace_router
    app.include_router(make_gateway_workspace_router(engine, simulation=True))
    from .device_health import make_device_health_router
    app.include_router(make_device_health_router(engine, simulation=True))
    from .measurement_monitor import make_measurement_router
    app.include_router(make_measurement_router(engine, simulation=True))
    from .equipment_workspace import make_equipment_workspace_router
    app.include_router(make_equipment_workspace_router(engine, simulation=True))
    from .spatial_workspace import make_spatial_router
    app.include_router(make_spatial_router(engine, simulation=True))
    from .spatial_assessment import make_spatial_assessment_router
    app.include_router(make_spatial_assessment_router(engine, simulation=True))
registry=RuleRegistry(MP_BASELINE_RULES)
class EvidenceStatus(str,Enum):
    CLAIMED="CLAIMED"; DOCUMENTED="DOCUMENTED"; REMOTE_VERIFIED="REMOTE_VERIFIED"; FIELD_VERIFIED="FIELD_VERIFIED"; AUTHORITY_VERIFIED="AUTHORITY_VERIFIED"; OUTCOME_VERIFIED="OUTCOME_VERIFIED"

class HealthStatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str


class ServiceHealthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    service: str
    version: str
    persistence: str
    regulatory_gate: bool
    ai_mode: str


class AuditRecordResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    action: str
    entity_id: str
    actor: str
    data: dict
    occurred_at: datetime


class LotEvidenceCreateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    entity_id: str
    evidence_type: str
    status: str
    content_hash: str
    captured_at: datetime


class LotEvidenceItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    entity_id: str
    evidence_type: str
    status: str
    source: str
    reference: str
    metadata: dict
    content_hash: str
    captured_at: datetime


class LotEvidenceVerifyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    entity_id: str
    status: str
    content_hash: str


class ProduceIn(BaseModel):
    producer_id:str=Field(min_length=1); product:str=Field(min_length=1); species:Optional[str]=None; quantity_kg:float=Field(gt=0); origin_state:str=Field(min_length=1); origin_district:str=Field(min_length=1); source_type:str=Field(min_length=1)
class Lot(BaseModel):
    id:str; producer_id:str; product:str; species:Optional[str]; quantity_kg:float; origin_state:str; origin_district:str; source_type:str; evidence_status:EvidenceStatus; regulatory_status:LotStatus; status:LotStatus; created_at:datetime
class TransitionIn(BaseModel):
    target_status:LotStatus; reason:str=Field(min_length=1)
class EvidenceIn(BaseModel):
    evidence_type:EvidenceType
    source:str=Field(min_length=1)
    reference:str=Field(min_length=1)
    metadata:dict={}
class EvidenceVerifyIn(BaseModel):
    status:EvidenceLevel
    verifier_note:str=Field(min_length=1)
def to_lot(r):
    return Lot(id=r.id,producer_id=r.producer_id,product=r.product,species=r.species,quantity_kg=r.quantity_kg,origin_state=r.origin_state,origin_district=r.origin_district,source_type=r.source_type,evidence_status=EvidenceStatus(r.evidence_status),regulatory_status=LotStatus(r.regulatory_status),status=LotStatus(r.status),created_at=r.created_at)
def audit(db,action,entity_id,actor,data):
    db.add(AuditRecord(id=str(uuid4()),entity_id=entity_id,action=action,actor=actor,data=data,occurred_at=datetime.now(timezone.utc)))
class AIRequest(BaseModel):
    message: str = Field(min_length=1)
    context: dict = {}

@app.get("/health/live",response_model=HealthStatusResponse)
def health_live():
    return {"status":"ok"}

@app.get("/health/ready",response_model=HealthStatusResponse)
def health_ready():
    try:
        require_release_authority(RUNTIME)
        check_database(engine, managed=RUNTIME.requires_migrations, require_restricted_role=RUNTIME.managed)
    except Exception:
        return JSONResponse(status_code=503, content={"status":"not_ready"})
    return {"status":"ready"}

@app.get("/health",response_model=ServiceHealthResponse)
def health(): return {"status":"ok","service":"aranya-api","version":"0.6.0","persistence":"sqlalchemy","regulatory_gate":True,"ai_mode":"local-first"}
@economy_routes.post("/api/v1/lots",response_model=Lot,status_code=201)
def create_lot(payload:ProduceIn, principal:Principal=require_active_permission("lot:create")):
    with SessionLocal() as db:
        assert_current_commercial_identity(db.connection(),principal,lock=True)
        if payload.producer_id != principal.user_id: raise HTTPException(403,"Delegated producer creation not qualified")
        lot_id=f"ARL-{uuid4().hex[:12].upper()}"; now=datetime.now(timezone.utc)
        r=LotRecord(id=lot_id,producer_id=payload.producer_id,product=payload.product,species=payload.species,quantity_kg=payload.quantity_kg,origin_state=payload.origin_state,origin_district=payload.origin_district,source_type=payload.source_type,evidence_status="CLAIMED",regulatory_status="UNKNOWN",status="ELIGIBILITY_REVIEW",created_at=now)
        db.add(r); db.flush()
        db.add(CommercialLotScope(lot_id=lot_id,organization_id=principal.organization_id,owner_id=principal.user_id,created_at=now))
        audit(db,"LOT_CREATED",lot_id,principal.user_id,{"status":r.status,"regulatory_status":r.regulatory_status})
        db.commit(); db.refresh(r); return to_lot(r)
@economy_routes.get("/api/v1/lots/{lot_id}",response_model=Lot)
def get_lot(lot_id:str, principal:Principal=require_active_permission("lot:read")):
    with SessionLocal() as db:
        return to_lot(scoped_lot(db,lot_id,principal))
@economy_routes.get("/api/v1/audit/{entity_id}",response_model=list[AuditRecordResponse])
def get_audit(entity_id:str, principal:Principal=require_active_permission("audit:read:self")):
    with SessionLocal() as db:
        scoped_lot(db,entity_id,principal)
        return [{"id":e.id,"action":e.action,"entity_id":e.entity_id,"actor":e.actor,"data":e.data,"occurred_at":e.occurred_at} for e in db.query(AuditRecord).filter(AuditRecord.entity_id==entity_id).order_by(AuditRecord.occurred_at).all()]

@economy_routes.post("/api/v1/lots/{lot_id}/evidence", status_code=201,response_model=LotEvidenceCreateResponse)
def add_evidence(lot_id:str,payload:EvidenceIn, principal:Principal=require_active_permission("evidence:create")):
    with SessionLocal() as db:
        lot=scoped_lot(db,lot_id,principal,write=True)
        evidence_id=f"ARE-{uuid4().hex[:12].upper()}"
        now=datetime.now(timezone.utc)
        metadata=dict(payload.metadata)
        metadata["submitted_by"]=principal.user_id
        metadata["submitted_role"]=principal.role.value
        from .evidence import EvidenceItem
        item=EvidenceItem(evidence_id,lot_id,payload.evidence_type,EvidenceLevel.CLAIMED,payload.source,payload.reference,now,metadata)
        record=EvidenceRecord(id=evidence_id,entity_id=lot_id,evidence_type=payload.evidence_type.value,status=EvidenceLevel.CLAIMED.value,source=payload.source,reference=payload.reference,metadata_json=metadata,content_hash=item.content_hash(),captured_at=now)
        db.add(record)
        audit(db,"EVIDENCE_SUBMITTED",lot_id,principal.user_id,{"evidence_id":evidence_id,"evidence_type":payload.evidence_type.value,"status":"CLAIMED","content_hash":record.content_hash})
        db.commit()
        return {"id":evidence_id,"entity_id":lot_id,"evidence_type":record.evidence_type,"status":record.status,"content_hash":record.content_hash,"captured_at":record.captured_at}

@economy_routes.get("/api/v1/lots/{lot_id}/evidence",response_model=list[LotEvidenceItemResponse])
def list_evidence(lot_id:str, principal:Principal=require_active_permission("lot:read")):
    with SessionLocal() as db:
        lot=scoped_lot(db,lot_id,principal)
        return [{"id":e.id,"entity_id":e.entity_id,"evidence_type":e.evidence_type,"status":e.status,"source":e.source,"reference":e.reference,"metadata":e.metadata_json,"content_hash":e.content_hash,"captured_at":e.captured_at} for e in db.query(EvidenceRecord).filter(EvidenceRecord.entity_id==lot_id).order_by(EvidenceRecord.captured_at).all()]

@economy_routes.post("/api/v1/evidence/{evidence_id}/verify",response_model=LotEvidenceVerifyResponse)
def verify_evidence(evidence_id:str,payload:EvidenceVerifyIn, principal:Principal=require_active_permission("evidence:review")):
    with SessionLocal() as db:
        previous=db.get(EvidenceRecord,evidence_id)
        if not previous: raise HTTPException(404,"Evidence not found")
        lot=scoped_lot(db,previous.entity_id,principal,review=True,write=True)
        if payload.status!=EvidenceLevel.DOCUMENTED or previous.status!=EvidenceLevel.CLAIMED:
            raise HTTPException(409,"Only documentary review is qualified")
        if lot.evidence_status!=EvidenceLevel.CLAIMED.value:
            raise HTTPException(409,"Current lot evidence state does not permit this review")
        order=list(EvidenceLevel)
        if order.index(payload.status) <= order.index(EvidenceLevel(previous.status)): raise HTTPException(409,"Evidence status must advance")
        new_id=f"ARE-{uuid4().hex[:12].upper()}"
        now=datetime.now(timezone.utc)
        metadata=dict(previous.metadata_json)
        metadata.update({"previous_evidence_id":previous.id,"verifier_id":principal.user_id,"verifier_role":principal.role.value,"verifier_note":payload.verifier_note})
        from .evidence import EvidenceItem
        item=EvidenceItem(new_id,previous.entity_id,EvidenceType(previous.evidence_type),payload.status,previous.source,previous.reference,now,metadata,previous.content_hash)
        record=EvidenceRecord(id=new_id,entity_id=previous.entity_id,evidence_type=previous.evidence_type,status=payload.status.value,source=previous.source,reference=previous.reference,metadata_json=metadata,content_hash=item.content_hash(),captured_at=now)
        db.add(record)
        lot.evidence_status=payload.status.value
        audit(db,"EVIDENCE_VERIFIED",previous.entity_id,principal.user_id,{"previous_evidence_id":previous.id,"evidence_id":new_id,"status":payload.status.value,"content_hash":record.content_hash})
        db.commit()
        return {"id":new_id,"entity_id":record.entity_id,"status":record.status,"content_hash":record.content_hash}
@economy_routes.post("/api/v1/lots/{lot_id}/transitions",response_model=Lot)
def transition_lot(lot_id:str,payload:TransitionIn, principal:Principal=require_active_permission("lot:transition")):
    with SessionLocal() as db:
        r=scoped_lot(db,lot_id,principal,write=True)
        current=LotStatus(r.status); target=payload.target_status
        if not can_transition(current,target): raise HTTPException(409,f"Invalid transition: {current.value} -> {target.value}")
        product_class="BAMBOO" if r.product.strip().upper()=="BAMBOO" or (r.species and "bamboo" in r.species.lower()) else "FOREST_PRODUCE"
        activity="MOVE" if target==LotStatus.IN_TRANSIT else "HARVEST"
        d=registry.evaluate(RegulatoryContext(product_class,r.origin_state,r.origin_district,r.source_type,activity,r.evidence_status))
        if target==LotStatus.TRADE_ELIGIBLE and d.status!=RegulatoryStatus.TRADE_ELIGIBLE: raise HTTPException(409,{"code":"REGULATORY_GATE_BLOCKED","regulatory_status":d.status.value,"rule_ids":d.rule_ids,"missing_requirements":d.missing_requirements,"reason":d.reason})
        if target in {LotStatus.MATCHED,LotStatus.ORDERED,LotStatus.IN_TRANSIT} and current in {LotStatus.ELIGIBILITY_REVIEW,LotStatus.UNKNOWN}: raise HTTPException(409,{"code":"ELIGIBILITY_GATE_BLOCKED","reason":"Lot must first reach an eligible or conditional state through governed review."})
        previous=current.value; r.status=target.value; r.regulatory_status=d.status.value
        db.add(LotTransitionRecord(id=str(uuid4()),lot_id=lot_id,from_status=previous,to_status=target.value,actor=principal.user_id,reason=payload.reason,occurred_at=datetime.now(timezone.utc)))
        audit(db,"LOT_STATUS_CHANGED",lot_id,principal.user_id,{"from":previous,"to":target.value,"regulatory_status":d.status.value,"rule_ids":d.rule_ids,"reason":payload.reason})
        db.commit(); db.refresh(r); return to_lot(r)

if RUNTIME.economy_enabled:
    app.include_router(economy_routes)

@app.get("/api/v1/platform/capabilities", response_model=PlatformCapabilitiesResponse)
def platform_capabilities():
    """Public route-registration metadata; never grants access to protected resources."""
    return capability_document(app, RUNTIME)
