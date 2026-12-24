"""Independent closure of a completed synthetic exercise, never a real fire."""
from datetime import datetime,timezone
from typing import Literal
from hashlib import sha256
import json
from fastapi import APIRouter,Depends,HTTPException,Path,Response
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import text
from .auth import Principal,current_forest_principal
from .forest_rbac import role_permits
from .wildfire_incident import _AUTHORITY

_AUTH=_AUTHORITY.replace('forest_incident_grants','forest_closure_grants')
_SOURCE="""SELECT e.source_digest,e.execution_digest,e.executed_by,e.outcome,e.note,
 r.assigned_by,r.assigned_to,r.assignment_kind,r.reason,r.assigned_at,i.opened_by
 FROM wildfire_synthetic_executions e
 JOIN wildfire_synthetic_responses r USING (observation_id,organization_id,unit_id,source_digest)
 JOIN wildfire_synthetic_incidents i USING (observation_id,organization_id,unit_id,source_digest)
 WHERE e.observation_id=:id AND e.organization_id=:org AND e.unit_id=:unit
 AND e.simulated=true AND r.simulated=true AND i.simulated=true
 AND e.executed_by=r.assigned_to AND :actor<>e.executed_by
 AND :actor<>r.assigned_by AND :actor<>i.opened_by"""

class CloseIn(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    execution_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    reason:str=Field(min_length=1,max_length=1000)

class SyntheticClosureReceiptResponse(BaseModel):
    model_config=ConfigDict(extra='forbid')
    observation_id: str
    unit_id: str
    source_digest: str
    execution_digest: str
    closed_by: str
    reason: str
    closed_at: str
    status: Literal['CLOSED_SYNTHETIC']
    simulated: Literal[True]
    execution_digest_verified: Literal[True]
    operational_incident: Literal[False]
    response_authorized: Literal[False]
    physical_activation_authorized: Literal[False]
    actual_fire_extinguished: Literal[False]
    recovery_verified: Literal[False]


def make_closure_router(engine,*,simulation:bool):
    router=APIRouter(prefix='/api/v1/wildfire/units/{unit_id}',tags=['synthetic-incident-closure'])

    @router.post('/incidents/{observation_id}/close-synthetic-incident',status_code=201,response_model=SyntheticClosureReceiptResponse)
    def close(payload:CloseIn,response:Response,
              unit_id:str=Path(min_length=1,max_length=40),
              observation_id:str=Path(min_length=1,max_length=36),
              principal:Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not role_permits(principal.role,'wildfire:incident-close-test'):
            raise HTTPException(403,'Synthetic closure authority required')
        p=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value,
               id=observation_id,execution_digest=payload.execution_digest,reason=payload.reason,
               now=datetime.now(timezone.utc).isoformat())
        with engine.begin() as c:
            if c.dialect.name=='sqlite':
                c.exec_driver_sql('BEGIN IMMEDIATE')
                pg=False
            elif c.dialect.name=='postgresql':
                pg=True
            else:
                raise HTTPException(503,'Unsupported database')
            if not c.execute(text(_AUTH+(' FOR SHARE OF a,g,f,o,u' if pg else '')),p).first():
                raise HTTPException(404,'Closure context not found')
            source=c.execute(text(_SOURCE+(' FOR UPDATE OF e FOR SHARE OF r,i' if pg else '')),p).mappings().one_or_none()
            if source is None:
                raise HTTPException(404,'Eligible independent execution not found')
            assignment={k:source[k] for k in ('source_digest','assigned_by','assigned_to','assignment_kind','reason','assigned_at')}
            canonical=dict(contract='ARANYA-SYNTHETIC-EXECUTION/1',organization_id=p['org'],
                unit_id=p['unit'],observation_id=p['id'],assignment=assignment,
                outcome=source['outcome'],note=source['note'],simulated=True)
            digest=sha256(json.dumps(canonical,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
            if digest!=source['execution_digest'] or digest!=p['execution_digest']:
                raise HTTPException(409,'Execution evidence digest mismatch')
            if source['outcome']!='EXERCISE_COMPLETED':
                raise HTTPException(409,'Incomplete synthetic exercise cannot be closed')
            p.update(source_digest=source['source_digest'],executed_by=source['executed_by'],
                     outcome=source['outcome'],assigned_by=source['assigned_by'],opened_by=source['opened_by'])
            count=c.execute(text("""INSERT INTO wildfire_synthetic_closures
                (observation_id,organization_id,unit_id,source_digest,execution_digest,executed_by,outcome,
                 assigned_by,opened_by,closed_by,reason,closed_at,simulated)
                VALUES (:id,:org,:unit,:source_digest,:execution_digest,:executed_by,:outcome,
                        :assigned_by,:opened_by,:actor,:reason,:now,true)
                ON CONFLICT (observation_id) DO NOTHING"""),p).rowcount
            row=dict(c.execute(text("""SELECT observation_id,unit_id,source_digest,execution_digest,closed_by,reason,closed_at
                FROM wildfire_synthetic_closures WHERE observation_id=:id AND organization_id=:org AND unit_id=:unit"""),p).mappings().one())
            if (row['closed_by'],row['execution_digest'],row['reason'])!=(p['actor'],digest,p['reason']):
                raise HTTPException(409,'Synthetic closure already recorded')
            if count!=1: response.status_code=200
        return {**row,'status':'CLOSED_SYNTHETIC','simulated':True,'execution_digest_verified':True,
                'operational_incident':False,'response_authorized':False,'physical_activation_authorized':False,
                'actual_fire_extinguished':False,'recovery_verified':False}

    return router
