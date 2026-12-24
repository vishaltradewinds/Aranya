"""Independent synthetic dossier review; no statutory approval or phase advance."""
import hashlib
import json
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .forest_rbac import role_permits
from .design_snapshot import export_snapshot
from .deployment_dossier import DossierPageResponse, EngineeringDossierExportResponse, DossierReceiptResponse, _receipt

AUTH = '''SELECT 1 FROM forest_dossier_review_grants r
JOIN forest_context_grants g ON (g.organization_id,g.unit_id,g.user_id)=(r.organization_id,r.unit_id,r.user_id)
JOIN forest_units f ON (f.organization_id,f.id)=(r.organization_id,r.unit_id)
JOIN organizations o ON o.id=r.organization_id
JOIN users u ON u.id=r.user_id AND u.organization_id=r.organization_id
WHERE r.organization_id=:org AND r.unit_id=:unit AND r.user_id=:actor
AND u.role=:role AND o.org_type='FOREST_DEPARTMENT'
AND r.active=true AND g.active=true AND f.active=true AND u.active=true'''
SCOPE = 'd.organization_id=:org AND d.unit_id=:unit AND d.submitted_by<>:actor AND d.review_requested_at IS NOT NULL'
JOIN = ' FROM forest_deployment_dossiers d LEFT JOIN forest_dossier_reviews r ON (r.organization_id,r.unit_id,r.dossier_id)=(d.organization_id,d.unit_id,d.id) '

class DossierReviewReceiptResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    reviewed_by: str
    digest: str
    decision: Literal['READY_FOR_SYNTHETIC_ASSESSMENT', 'RETURN_FOR_CORRECTION']
    reason: str
    reviewed_at: str
    dossier_id: str
    phase: Literal['DRAFT']
    simulated: Literal[True]
    physical_activation_authorized: Literal[False]


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    digest: str = Field(pattern=r'^[0-9a-f]{64}$')
    decision: Literal['READY_FOR_SYNTHETIC_ASSESSMENT','RETURN_FOR_CORRECTION']
    reason: str = Field(min_length=1,max_length=1000)


def integrity(row):
    if hashlib.sha256(row['payload'].encode()).hexdigest()!=row['digest']:
        raise HTTPException(409,'Dossier integrity check failed')


def make_dossier_review_router(engine, *, simulation: bool):
    router=APIRouter(prefix='/api/v1/forest/units/{unit_id}/dossier-review',tags=['dossier-review'])

    def authorize(c,unit,principal):
        if not simulation or not role_permits(principal.role, 'dossier:review'):
            raise HTTPException(403,'Synthetic review not permitted')
        if c.dialect.name not in {'sqlite','postgresql'}:
            raise HTTPException(503,'Unsupported database')
        if c.dialect.name=='sqlite':
            c.exec_driver_sql('BEGIN IMMEDIATE')
        p=dict(org=principal.organization_id,unit=unit,actor=principal.user_id,role=principal.role.value)
        lock=' FOR SHARE OF r,g,f,o,u' if c.dialect.name=='postgresql' else ''
        if not c.execute(text(AUTH+lock),p).first():
            raise HTTPException(404,'Review context not found')
        return p

    @router.get('', response_model=DossierPageResponse)
    def queue(unit_id:str,principal:Principal=Depends(current_forest_principal)):
        with engine.begin() as c:
            p=authorize(c,unit_id,principal)
            rows=c.execute(text('SELECT d.id,d.payload,d.digest,d.created_at,d.review_requested_at'+JOIN+'WHERE '+SCOPE+' AND r.dossier_id IS NULL ORDER BY d.review_requested_at,d.id LIMIT 101'),p).mappings().all()
            return {'items':[_receipt(row) for row in rows[:100]],'has_more':len(rows)>100,'simulated':True}

    @router.get('/{dossier_id}/engineering-export', response_model=EngineeringDossierExportResponse)
    def engineering_export(unit_id:str,dossier_id:str,response:Response,principal:Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        with engine.begin() as c:
            p=authorize(c,unit_id,principal)
            row=c.execute(text('SELECT d.id,d.payload,d.digest,d.submitted_by FROM forest_deployment_dossiers d WHERE '+SCOPE+' AND d.id=:id'),{**p,'id':dossier_id}).mappings().one_or_none()
            if row is None: raise HTTPException(404,'Review candidate not found')
            return export_snapshot(row,p['org'],unit_id)

    @router.post('/{dossier_id}',status_code=201,response_model=DossierReviewReceiptResponse)
    def decide(unit_id:str,dossier_id:str,payload:ReviewIn,response:Response,principal:Principal=Depends(current_forest_principal)):
        with engine.begin() as c:
            p=authorize(c,unit_id,principal)
            p.update(id=dossier_id,digest=payload.digest,decision=payload.decision,reason=payload.reason,now=datetime.now(timezone.utc).isoformat())
            lock=' FOR UPDATE OF d' if c.dialect.name=='postgresql' else ''
            row=c.execute(text('SELECT d.id,d.submitted_by,d.payload,d.digest FROM forest_deployment_dossiers d WHERE '+SCOPE+' AND d.id=:id'+lock),p).mappings().one_or_none()
            if row is None: raise HTTPException(404,'Review candidate not found')
            integrity(row)
            try:
                body=json.loads(row['payload'])
            except (ValueError,TypeError):
                raise HTTPException(409,'Dossier payload invalid') from None
            if not isinstance(body,dict):
                raise HTTPException(409,'Dossier payload invalid')
            if 'engineering' in body:
                export_snapshot(row,p['org'],unit_id)
            if row['digest']!=payload.digest: raise HTTPException(409,'Dossier digest not acknowledged')
            inserted=c.execute(text('''INSERT INTO forest_dossier_reviews
                (organization_id,unit_id,dossier_id,reviewed_by,digest,decision,reason,reviewed_at)
                VALUES (:org,:unit,:id,:actor,:digest,:decision,:reason,:now)
                ON CONFLICT (organization_id,unit_id,dossier_id) DO NOTHING'''),p).rowcount
            receipt=dict(c.execute(text('SELECT reviewed_by,digest,decision,reason,reviewed_at FROM forest_dossier_reviews WHERE organization_id=:org AND unit_id=:unit AND dossier_id=:id'),p).mappings().one())
            if tuple(receipt[k] for k in ('reviewed_by','digest','decision','reason'))!=(p['actor'],p['digest'],p['decision'],p['reason']):
                raise HTTPException(409,'Review already recorded')
            if inserted!=1: response.status_code=200
            return {**receipt,'dossier_id':dossier_id,'phase':'DRAFT','simulated':True,'physical_activation_authorized':False}
    return router
