"""Assign a synthetic exercise only; no real response dispatch."""
from datetime import datetime,timezone
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Path,Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import text
from .auth import Principal,current_forest_principal
from .forest_rbac import role_permits
from .wildfire_incident import _AUTHORITY

_AUTH=_AUTHORITY.replace('forest_incident_grants','forest_response_grants')
_ASSIGNEE="""SELECT 1 FROM forest_context_grants g JOIN users u
 ON (u.organization_id,u.id)=(g.organization_id,g.user_id)
 WHERE g.organization_id=:org AND g.unit_id=:unit AND g.user_id=:assignee
 AND g.active=true AND u.active=true AND u.role='FOREST_FIELD'"""

class AssignIn(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    source_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    assigned_to:str=Field(min_length=1,max_length=40)
    assignment_kind:Literal['SYNTHETIC_FIELD_CHECK','SYNTHETIC_RESOURCE_REVIEW','SYNTHETIC_RECOVERY_REVIEW']
    reason:str=Field(min_length=1,max_length=1000)

def make_response_router(engine,*,simulation:bool):
    router=APIRouter(prefix='/api/v1/wildfire/units/{unit_id}',tags=['synthetic-response-assignment'])

    @router.post('/incidents/{observation_id}/assign-synthetic-response',status_code=201)
    def assign(payload:AssignIn,response:Response,
               unit_id:str=Path(min_length=1,max_length=40),
               observation_id:str=Path(min_length=1,max_length=36),
               principal:Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not role_permits(principal.role,'wildfire:response-assign-test'):
            raise HTTPException(403,'Synthetic response authority required')
        p=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value,
               id=observation_id,digest=payload.source_digest,assignee=payload.assigned_to,
               kind=payload.assignment_kind,reason=payload.reason,now=datetime.now(timezone.utc).isoformat())
        with engine.begin() as c:
            if c.dialect.name=='sqlite':
                c.exec_driver_sql('BEGIN IMMEDIATE')
                pg=False
            elif c.dialect.name=='postgresql':
                pg=True
            else:
                raise HTTPException(503,'Unsupported database')
            if not c.execute(text(_AUTH+(' FOR SHARE OF a,g,f,o,u' if pg else '')),p).first():
                raise HTTPException(404,'Response context not found')
            incident=c.execute(text("""SELECT source_digest FROM wildfire_synthetic_incidents
              WHERE observation_id=:id AND organization_id=:org AND unit_id=:unit AND simulated=true"""
              +(' FOR UPDATE' if pg else '')),p).scalar_one_or_none()
            if incident is None:
                raise HTTPException(404,'Synthetic incident not found')
            if incident!=p['digest']:
                raise HTTPException(409,'Incident source digest mismatch')
            if p['actor']==p['assignee'] or not c.execute(text(_ASSIGNEE+(' FOR SHARE OF g,u' if pg else '')),p).first():
                raise HTTPException(404,'Eligible field assignee not found')
            count=c.execute(text("""INSERT INTO wildfire_synthetic_responses
              (observation_id,organization_id,unit_id,source_digest,assigned_by,assigned_to,assignment_kind,reason,assigned_at,simulated)
              VALUES (:id,:org,:unit,:digest,:actor,:assignee,:kind,:reason,:now,true)
              ON CONFLICT (observation_id) DO NOTHING"""),p).rowcount
            row=dict(c.execute(text("""SELECT observation_id,unit_id,source_digest,assigned_by,assigned_to,assignment_kind,reason,assigned_at
              FROM wildfire_synthetic_responses WHERE observation_id=:id AND organization_id=:org AND unit_id=:unit"""),p).mappings().one())
            if (row['assigned_by'],row['assigned_to'],row['assignment_kind'],row['reason'],row['source_digest'])!=(p['actor'],p['assignee'],p['kind'],p['reason'],p['digest']):
                raise HTTPException(409,'Synthetic response already assigned')
            if count!=1: response.status_code=200
        return {**row,'status':'ASSIGNED_SYNTHETIC','simulated':True,'operational_incident':False,
                'response_authorized':False,'physical_activation_authorized':False}

    return router
