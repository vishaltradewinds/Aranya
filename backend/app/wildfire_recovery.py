"""Post-closure synthetic ecological assessment; no physical recovery claim."""
from datetime import datetime,timezone
from hashlib import sha256
import json
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Path,Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import text
from .auth import Principal,current_forest_principal
from .forest_rbac import role_permits
from .wildfire_incident import _AUTHORITY

_AUTH=_AUTHORITY.replace('forest_incident_grants','forest_recovery_grants')

class AssessmentIn(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    execution_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    assessment_kind:Literal['BASELINE_REQUIRED','MONITORING_PLAN_REQUIRED','SPECIALIST_REVIEW_REQUIRED']
    note:str=Field(min_length=1,max_length=1000)

class SyntheticRecoveryAssessmentReceiptResponse(BaseModel):
    model_config=ConfigDict(extra='forbid')
    observation_id: str
    unit_id: str
    source_digest: str
    execution_digest: str
    closed_by: str
    assessed_by: str
    assessment_kind: Literal['BASELINE_REQUIRED','MONITORING_PLAN_REQUIRED','SPECIALIST_REVIEW_REQUIRED']
    note: str
    assessment_digest: str
    recorded_at: str
    status: Literal['RECOVERY_ASSESSMENT_DECLARED_SYNTHETIC']
    simulated: Literal[True]
    recovery_verified: Literal[False]
    ecological_outcome_verified: Literal[False]
    actual_fire_extinguished: Literal[False]
    operational_incident: Literal[False]
    response_authorized: Literal[False]
    physical_activation_authorized: Literal[False]


def make_recovery_router(engine,*,simulation:bool):
    router=APIRouter(prefix='/api/v1/wildfire/units/{unit_id}',tags=['synthetic-recovery-assessment'])

    @router.post('/incidents/{observation_id}/assess-synthetic-recovery',status_code=201,response_model=SyntheticRecoveryAssessmentReceiptResponse)
    def assess(payload:AssessmentIn,response:Response,
               unit_id:str=Path(min_length=1,max_length=40),
               observation_id:str=Path(min_length=1,max_length=36),
               principal:Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not role_permits(principal.role,'wildfire:recovery-assess-test'):
            raise HTTPException(403,'Synthetic recovery authority required')
        p=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value,
               id=observation_id,execution_digest=payload.execution_digest,kind=payload.assessment_kind,
               note=payload.note,now=datetime.now(timezone.utc).isoformat())
        with engine.begin() as c:
            if c.dialect.name=='sqlite':
                c.exec_driver_sql('BEGIN IMMEDIATE')
                pg=False
            elif c.dialect.name=='postgresql':
                pg=True
            else:
                raise HTTPException(503,'Unsupported database')
            if not c.execute(text(_AUTH+(' FOR SHARE OF a,g,f,o,u' if pg else '')),p).first():
                raise HTTPException(404,'Recovery context not found')
            source=c.execute(text("""SELECT source_digest,execution_digest,closed_by,closed_at,reason
                FROM wildfire_synthetic_closures WHERE observation_id=:id
                AND organization_id=:org AND unit_id=:unit AND simulated=true AND closed_by<>:actor"""
                +(' FOR UPDATE' if pg else '')),p).mappings().one_or_none()
            if source is None:
                raise HTTPException(404,'Eligible independent closure not found')
            if source['execution_digest']!=p['execution_digest']:
                raise HTTPException(409,'Closure evidence digest mismatch')
            canonical=dict(contract='ARANYA-SYNTHETIC-RECOVERY/1',organization_id=p['org'],
                unit_id=p['unit'],observation_id=p['id'],closure=dict(source),assessed_by=p['actor'],
                assessment_kind=p['kind'],note=p['note'],simulated=True)
            p.update(source_digest=source['source_digest'],closed_by=source['closed_by'],
                assessment_digest=sha256(json.dumps(canonical,sort_keys=True,separators=(',',':'),
                    ensure_ascii=False).encode()).hexdigest())
            count=c.execute(text("""INSERT INTO wildfire_synthetic_recovery
                (observation_id,organization_id,unit_id,source_digest,execution_digest,closed_by,
                 assessed_by,assessment_kind,note,assessment_digest,recorded_at,simulated)
                VALUES (:id,:org,:unit,:source_digest,:execution_digest,:closed_by,:actor,
                        :kind,:note,:assessment_digest,:now,true)
                ON CONFLICT (observation_id) DO NOTHING"""),p).rowcount
            row=dict(c.execute(text("""SELECT observation_id,unit_id,source_digest,execution_digest,
                closed_by,assessed_by,assessment_kind,note,assessment_digest,recorded_at
                FROM wildfire_synthetic_recovery WHERE observation_id=:id
                AND organization_id=:org AND unit_id=:unit"""),p).mappings().one())
            if (row['assessed_by'],row['assessment_kind'],row['note'],row['assessment_digest'])!=(
                p['actor'],p['kind'],p['note'],p['assessment_digest']):
                raise HTTPException(409,'Synthetic recovery assessment already recorded')
            if count!=1: response.status_code=200
        return {**row,'status':'RECOVERY_ASSESSMENT_DECLARED_SYNTHETIC','simulated':True,
                'recovery_verified':False,'ecological_outcome_verified':False,'actual_fire_extinguished':False,
                'operational_incident':False,'response_authorized':False,'physical_activation_authorized':False}

    return router
