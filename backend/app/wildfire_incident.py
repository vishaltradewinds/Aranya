"""Synthetic incident opening, separate from observation and review authority."""
from datetime import datetime,timezone
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Path,Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import text
from .auth import Principal,current_forest_principal
from .forest_rbac import role_permits

_AUTHORITY="""SELECT 1 FROM forest_incident_grants a
JOIN forest_context_grants g ON (g.organization_id,g.unit_id,g.user_id)=(a.organization_id,a.unit_id,a.user_id)
JOIN forest_units f ON (f.organization_id,f.id)=(a.organization_id,a.unit_id)
JOIN organizations o ON o.id=a.organization_id
JOIN users u ON (u.organization_id,u.id)=(a.organization_id,a.user_id)
WHERE a.organization_id=:org AND a.unit_id=:unit AND a.user_id=:actor
AND u.role=:role AND o.org_type='FOREST_DEPARTMENT'
AND a.active=true AND g.active=true AND f.active=true AND u.active=true"""
_SOURCE="""SELECT o.submitted_by,o.payload_sha256,d.reviewed_by,d.source_digest,d.decision
FROM wildfire_observations o JOIN wildfire_review_decisions d ON d.observation_id=o.id
WHERE o.id=:id AND o.organization_id=:org AND o.unit_id=:unit AND o.simulated=true
AND o.kind IN ('SMOKE','FLAME','HEAT') AND d.decision='SIMULATED_FIRE_SUPPORTED'
AND o.submitted_by<>:actor AND d.reviewed_by<>:actor AND o.submitted_by<>d.reviewed_by"""

class OpenIn(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    source_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    reason:str=Field(min_length=1,max_length=1000)

class SyntheticIncidentReceiptResponse(BaseModel):
    model_config=ConfigDict(extra='forbid')
    observation_id: str
    unit_id: str
    source_digest: str
    opened_by: str
    opened_at: str
    reason: str
    status: Literal['OPEN_SYNTHETIC']
    simulated: Literal[True]
    operational_incident: Literal[False]
    response_authorized: Literal[False]
    physical_activation_authorized: Literal[False]


def make_incident_router(engine,*,simulation:bool):
    router=APIRouter(prefix='/api/v1/wildfire/units/{unit_id}',tags=['synthetic-incident-opening'])

    def params(principal,unit):
        if not simulation or not role_permits(principal.role,'wildfire:incident-open-test'):
            raise HTTPException(403,'Synthetic incident authority required')
        return dict(org=principal.organization_id,unit=unit,actor=principal.user_id,role=principal.role.value)

    def authorize(c,p):
        if c.dialect.name=='sqlite':
            c.exec_driver_sql('BEGIN IMMEDIATE')
            lock=''
        elif c.dialect.name=='postgresql':
            lock=' FOR SHARE OF a,g,f,o,u'
        else:
            raise HTTPException(503,'Unsupported database')
        if not c.execute(text(_AUTHORITY+lock),p).first():
            raise HTTPException(404,'Incident context not found')

    @router.post('/observations/{observation_id}/open-synthetic-incident',status_code=201,response_model=SyntheticIncidentReceiptResponse)
    def open_incident(payload:OpenIn,response:Response,
                      unit_id:str=Path(min_length=1,max_length=40),
                      observation_id:str=Path(min_length=1,max_length=36),
                      principal:Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        p=params(principal,unit_id)
        p.update(id=observation_id,digest=payload.source_digest,reason=payload.reason,
                 now=datetime.now(timezone.utc).isoformat())
        with engine.begin() as c:
            authorize(c,p)
            lock=' FOR UPDATE OF o FOR SHARE OF d' if c.dialect.name=='postgresql' else ''
            source=c.execute(text(_SOURCE+lock),p).mappings().one_or_none()
            if source is None:
                raise HTTPException(404,'Eligible independent review not found')
            if source['payload_sha256']!=p['digest'] or source['source_digest']!=p['digest']:
                raise HTTPException(409,'Observation and review digest mismatch')
            p.update(submitter=source['submitted_by'],reviewer=source['reviewed_by'],decision=source['decision'])
            count=c.execute(text("""INSERT INTO wildfire_synthetic_incidents
                (observation_id,organization_id,unit_id,source_digest,submitted_by,reviewed_by,review_decision,opened_by,opened_at,reason,simulated)
                VALUES (:id,:org,:unit,:digest,:submitter,:reviewer,:decision,:actor,:now,:reason,true)
                ON CONFLICT (observation_id) DO NOTHING"""),p).rowcount
            row=dict(c.execute(text("""SELECT observation_id,unit_id,source_digest,opened_by,opened_at,reason
                FROM wildfire_synthetic_incidents WHERE observation_id=:id AND organization_id=:org AND unit_id=:unit"""),p).mappings().one())
            if (row['opened_by'],row['source_digest'],row['reason'])!=(p['actor'],p['digest'],p['reason']):
                raise HTTPException(409,'Synthetic incident already recorded')
            if count!=1:
                response.status_code=200
        return {**row,'status':'OPEN_SYNTHETIC','simulated':True,'operational_incident':False,
                'response_authorized':False,'physical_activation_authorized':False}

    return router
