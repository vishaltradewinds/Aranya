"""Minimal, action-scoped lifecycle projection; no new write authority."""
from fastapi import APIRouter,Depends,HTTPException,Path,Response
from sqlalchemy import text
from .auth import Principal,current_forest_principal
from .forest_rbac import role_permits
from .wildfire_incident import _AUTHORITY
from .wildfire_response import _EXECUTOR

from typing import Literal
from pydantic import BaseModel, ConfigDict


class IncidentLifecycleItemResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observation_id: str
    kind: Literal["SMOKE", "FLAME", "HEAT"]
    observed_at: str
    stage: Literal["REVIEWED_CANDIDATE", "INCIDENT_OPENED", "RESPONSE_ASSIGNED", "EXECUTION_DECLARED", "EXECUTION_INCOMPLETE", "CLOSED", "RECOVERY_ASSESSMENT_DECLARED"]
    next_action: Literal["OPEN_INCIDENT", "ASSIGN_RESPONSE", "RECORD_EXECUTION", "CLOSE_INCIDENT", "ASSESS_RECOVERY"] | None
    source_digest: str
    execution_digest: str | None
    assessment_kind: Literal["BASELINE_REQUIRED", "MONITORING_PLAN_REQUIRED", "SPECIALIST_REVIEW_REQUIRED"] | None


class IncidentLifecycleResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_id: str
    items: list[IncidentLifecycleItemResponse]
    has_more: bool
    simulated: Literal[True]
    operational_incident: Literal[False]
    response_authorized: Literal[False]
    physical_activation_authorized: Literal[False]
    ecological_outcome_verified: Literal[False]


_GRANTS=(('can_open','wildfire:incident-open-test','forest_incident_grants'),
         ('can_assign','wildfire:response-assign-test','forest_response_grants'),
         ('can_close','wildfire:incident-close-test','forest_closure_grants'),
         ('can_assess','wildfire:recovery-assess-test','forest_recovery_grants'))
_ROWS="""SELECT o.id AS observation_id,o.kind,o.observed_at,o.payload_sha256 AS source_digest,
 o.submitted_by,d.reviewed_by,i.opened_by,r.assigned_by,r.assigned_to,e.executed_by,
 e.outcome,e.execution_digest,cl.closed_by,a.assessed_by,a.assessment_kind
 FROM wildfire_observations o
 JOIN wildfire_review_decisions d ON d.observation_id=o.id AND d.source_digest=o.payload_sha256
 LEFT JOIN wildfire_synthetic_incidents i ON (i.observation_id,i.organization_id,i.unit_id,i.source_digest)=(o.id,o.organization_id,o.unit_id,o.payload_sha256)
 LEFT JOIN wildfire_synthetic_responses r ON (r.observation_id,r.organization_id,r.unit_id,r.source_digest)=(i.observation_id,i.organization_id,i.unit_id,i.source_digest)
 LEFT JOIN wildfire_synthetic_executions e ON (e.observation_id,e.organization_id,e.unit_id,e.source_digest)=(r.observation_id,r.organization_id,r.unit_id,r.source_digest)
 LEFT JOIN wildfire_synthetic_closures cl ON (cl.observation_id,cl.organization_id,cl.unit_id,cl.source_digest)=(e.observation_id,e.organization_id,e.unit_id,e.source_digest)
 LEFT JOIN wildfire_synthetic_recovery a ON (a.observation_id,a.organization_id,a.unit_id,a.source_digest)=(cl.observation_id,cl.organization_id,cl.unit_id,cl.source_digest)
 WHERE o.organization_id=:org AND o.unit_id=:unit AND o.simulated=true
 AND o.kind IN ('SMOKE','FLAME','HEAT') AND d.decision='SIMULATED_FIRE_SUPPORTED'
 AND o.submitted_by<>d.reviewed_by
 AND ((:can_open AND o.submitted_by<>:actor AND d.reviewed_by<>:actor)
 OR (:can_assign AND i.observation_id IS NOT NULL)
 OR (:can_execute AND r.assigned_to=:actor)
 OR (:can_close AND e.executed_by<>:actor AND r.assigned_by<>:actor AND i.opened_by<>:actor)
 OR (:can_assess AND cl.closed_by<>:actor))
 ORDER BY o.observed_at DESC,o.id LIMIT 101"""

def make_lifecycle_router(engine,*,simulation:bool):
    router=APIRouter(prefix='/api/v1/wildfire/units/{unit_id}',tags=['synthetic-lifecycle-read'])

    @router.get('/incident-lifecycle', response_model=IncidentLifecycleResponse)
    def lifecycle(response:Response,unit_id:str=Path(min_length=1,max_length=40),
                  principal:Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation:
            raise HTTPException(403,'Synthetic lifecycle only')
        p=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite':
                c.exec_driver_sql('BEGIN IMMEDIATE')
                pg=False
            elif c.dialect.name=='postgresql':
                pg=True
            else:
                raise HTTPException(503,'Unsupported database')
            if not c.execute(text(_EXECUTOR+(' FOR SHARE OF g,u,f,o' if pg else '')),p).first():
                raise HTTPException(404,'Lifecycle context not found')
            for flag,action,table in _GRANTS:
                p[flag]=role_permits(principal.role,action) and bool(c.execute(
                    text(_AUTHORITY.replace('forest_incident_grants',table)+(' FOR SHARE OF a,g,f,o,u' if pg else '')),p).first())
            p['can_execute']=role_permits(principal.role,'wildfire:response-execute-test')
            if not any(p[k] for k in ('can_open','can_assign','can_close','can_assess','can_execute')):
                raise HTTPException(404,'Lifecycle context not found')
            rows=c.execute(text(_ROWS),p).mappings().all()
            items=[]
            for r in rows[:100]:
                stage='REVIEWED_CANDIDATE'
                action=None
                if r['assessed_by'] is not None: stage='RECOVERY_ASSESSMENT_DECLARED'
                elif r['closed_by'] is not None:
                    stage='CLOSED'
                    if p['can_assess'] and r['closed_by']!=p['actor']: action='ASSESS_RECOVERY'
                elif r['executed_by'] is not None:
                    stage='EXECUTION_DECLARED' if r['outcome']=='EXERCISE_COMPLETED' else 'EXECUTION_INCOMPLETE'
                    if stage=='EXECUTION_DECLARED' and p['can_close'] and p['actor'] not in (r['executed_by'],r['assigned_by'],r['opened_by']):
                        action='CLOSE_INCIDENT'
                elif r['assigned_to'] is not None:
                    stage='RESPONSE_ASSIGNED'
                    if p['can_execute'] and r['assigned_to']==p['actor']: action='RECORD_EXECUTION'
                elif r['opened_by'] is not None:
                    stage='INCIDENT_OPENED'
                    if p['can_assign']: action='ASSIGN_RESPONSE'
                elif p['can_open'] and p['actor'] not in (r['submitted_by'],r['reviewed_by']):
                    action='OPEN_INCIDENT'
                items.append(dict(observation_id=r['observation_id'],kind=r['kind'],observed_at=r['observed_at'],
                    stage=stage,next_action=action,source_digest=r['source_digest'],
                    execution_digest=r['execution_digest'] if action in ('CLOSE_INCIDENT','ASSESS_RECOVERY') else None,
                    assessment_kind=r['assessment_kind']))
        return dict(unit_id=unit_id,items=items,has_more=len(rows)>100,simulated=True,
                    operational_incident=False,response_authorized=False,physical_activation_authorized=False,
                    ecological_outcome_verified=False)

    return router
