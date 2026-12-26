"""Synthetic ASU dossier intake. No statutory phase change or physical authorization."""
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator, StrictInt
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .forest_rbac import role_permits
from .hierarchy_bom import SiteDesign
from .design_snapshot import snapshot, export_snapshot, canonical
from .oem_qualification import QualificationIn, qualification_snapshot
from .dossier_diagnostics import diagnostic_snapshot
from .asset_lifecycle import LifecycleIn,lifecycle_snapshot
from .asset_commissioning import CommissioningIn,commissioning_snapshot

_AUTH = '''SELECT 1 FROM forest_dossier_grants d
JOIN forest_context_grants g ON g.organization_id=d.organization_id AND g.unit_id=d.unit_id AND g.user_id=d.user_id
JOIN forest_units f ON f.organization_id=d.organization_id AND f.id=d.unit_id
JOIN organizations o ON o.id=d.organization_id
JOIN users u ON u.id=d.user_id AND u.organization_id=d.organization_id
WHERE d.organization_id=:org AND d.unit_id=:unit AND d.user_id=:actor
AND u.role=:role AND o.org_type='FOREST_DEPARTMENT'
AND d.active=true AND g.active=true AND f.active=true AND u.active=true'''
_SCOPE = 'organization_id=:org AND unit_id=:unit AND submitted_by=:actor'
_FIELDS = 'id,payload,digest,created_at,review_requested_at'


class DraftIn(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    request_key: str = Field(min_length=1, max_length=80)
    virtual_site: str = Field(min_length=1, max_length=100, pattern=r'^VIRTUAL-[A-Za-z0-9_-]+$')
    purpose: str = Field(min_length=1, max_length=500)
    virtual_sets: int = Field(strict=True, ge=0, le=100)
    engineering_input: SiteDesign | None = None
    engineering_input_sha256: str | None = Field(default=None,pattern=r'^[0-9a-f]{64}$')

    qualification_input: QualificationIn | None = None
    diagnostic_candidate_indices: list[StrictInt] | None = Field(default=None,min_length=1,max_length=5)
    lifecycle_input: LifecycleIn | None = None
    commissioning_input: CommissioningIn | None = None

    @model_validator(mode='after')
    def engineering_pair(self):
        if (self.engineering_input is None)!=(self.engineering_input_sha256 is None):
            raise ValueError('Engineering input and digest required together')
        if self.engineering_input is not None and self.engineering_input.site_reference!=self.virtual_site:
            raise ValueError('Engineering site must match dossier')
        if self.qualification_input is not None and self.engineering_input is None:
            raise ValueError('Qualification requires engineering design')
        if self.diagnostic_candidate_indices is not None and self.qualification_input is None:
            raise ValueError('Diagnostics require qualification declarations')
        if self.lifecycle_input is not None and self.qualification_input is None:
            raise ValueError('Lifecycle plan requires qualification declarations')
        if self.commissioning_input is not None and self.qualification_input is None:
            raise ValueError('Commissioning declarations require qualification declarations')
        return self


class SubmitIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    digest: str = Field(pattern=r'^[0-9a-f]{64}$')


def _digest(payload):
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def _receipt(row):
    if _digest(row['payload']) != row['digest']:
        raise HTTPException(409, 'Dossier integrity check failed')
    return {**dict(row), 'payload': json.loads(row['payload']), 'phase': 'DRAFT',
            'review_requested': row['review_requested_at'] is not None,
            'simulated': True, 'physical_activation_authorized': False}


class DossierReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    payload: dict
    digest: str
    created_at: str
    review_requested_at: str | None
    phase: Literal['DRAFT']
    review_requested: bool
    simulated: Literal[True]
    physical_activation_authorized: Literal[False]


class DossierPageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[DossierReceiptResponse]
    has_more: bool
    simulated: bool


class EngineeringDossierExportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contract: str
    dossier_id: str
    dossier_sha256: str
    unit_id: str
    engineering: dict
    qualification: dict | None = None
    diagnostics: dict | None = None
    lifecycle: dict | None = None
    commissioning: dict | None = None
    simulated: bool
    procurement_authorized_inr: int
    physical_activation_authorized: bool


def make_dossier_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/forest/units/{unit_id}/dossiers', tags=['deployment-dossiers'])

    def authorize(c, unit, principal):
        if not simulation or not role_permits(principal.role, 'dossier:submit'):
            raise HTTPException(403, 'Synthetic dossier access not permitted')
        if c.dialect.name not in {'sqlite','postgresql'}:
            raise HTTPException(503, 'Unsupported database')
        if c.dialect.name == 'sqlite':
            c.exec_driver_sql('BEGIN IMMEDIATE')
        p = dict(org=principal.organization_id, unit=unit, actor=principal.user_id, role=principal.role.value)
        lock = ' FOR SHARE OF d,g,f,o,u' if c.dialect.name == 'postgresql' else ''
        if not c.execute(text(_AUTH+lock), p).first():
            raise HTTPException(404, 'Dossier context not found')
        return p

    @router.post('', status_code=201, response_model=DossierReceiptResponse)
    def create(payload: DraftIn, response: Response, unit_id: str = Path(min_length=1,max_length=40),
               principal: Principal = Depends(current_forest_principal)):
        with engine.begin() as c:
            p = authorize(c, unit_id, principal)
            document={'organization':p['org'],'unit':p['unit'],'submitter':p['actor'],
                **payload.model_dump(exclude={'request_key','engineering_input','engineering_input_sha256','qualification_input','diagnostic_candidate_indices','lifecycle_input','commissioning_input'})}
            if payload.engineering_input is not None:
                document['engineering']=snapshot(payload.engineering_input,payload.engineering_input_sha256,p['org'],p['unit'],p['actor'])
            if payload.qualification_input is not None:
                try:
                    document['qualification']=qualification_snapshot(payload.engineering_input,payload.qualification_input,
                        payload.engineering_input_sha256,canonical)
                except ValueError:
                    raise HTTPException(422,'Qualification quantities do not match engineering design') from None
            if payload.diagnostic_candidate_indices is not None:
                try:
                    document['diagnostics']=diagnostic_snapshot(payload.engineering_input,payload.qualification_input,
                        document['qualification'],payload.diagnostic_candidate_indices)
                except ValueError:
                    raise HTTPException(422,'Invalid offline diagnostic candidate selection') from None
            if payload.lifecycle_input is not None:
                try:
                    document['lifecycle']=lifecycle_snapshot(payload.qualification_input,document['qualification'],
                        payload.lifecycle_input,canonical)
                except ValueError:
                    raise HTTPException(422,'Invalid candidate lifecycle plan') from None
            if payload.commissioning_input is not None:
                try:
                    document['commissioning']=commissioning_snapshot(payload.qualification_input,document['qualification'],
                        payload.commissioning_input,canonical)
                except ValueError:
                    raise HTTPException(422,'Invalid equipment commissioning declarations') from None
            body=json.dumps(document,sort_keys=True,separators=(',',':'),ensure_ascii=True)
            p.update(id=str(uuid4()), key=payload.request_key, payload=body, digest=_digest(body),
                     now=datetime.now(timezone.utc).isoformat())
            inserted = c.execute(text('''INSERT INTO forest_deployment_dossiers
                (organization_id,unit_id,id,submitted_by,request_key,payload,digest,created_at)
                VALUES (:org,:unit,:id,:actor,:key,:payload,:digest,:now)
                ON CONFLICT (organization_id,unit_id,submitted_by,request_key) DO NOTHING'''),p).rowcount
            row = c.execute(text('SELECT '+_FIELDS+' FROM forest_deployment_dossiers WHERE '+_SCOPE+' AND request_key=:key'),p).mappings().one()
            if row['digest'] != p['digest'] or row['payload'] != body:
                raise HTTPException(409, 'Request key already used for different dossier')
            if inserted != 1:
                response.status_code = 200
            return _receipt(row)

    @router.get('', response_model=DossierPageResponse)
    def listing(unit_id: str = Path(min_length=1,max_length=40), principal: Principal = Depends(current_forest_principal)):
        with engine.begin() as c:
            p = authorize(c, unit_id, principal)
            rows = c.execute(text('SELECT '+_FIELDS+' FROM forest_deployment_dossiers WHERE '+_SCOPE+' ORDER BY created_at DESC,id LIMIT 101'),p).mappings().all()
            return {'items':[_receipt(r) for r in rows[:100]],'has_more':len(rows)>100,'simulated':True}

    @router.get('/{dossier_id}/engineering-export', response_model=EngineeringDossierExportResponse, response_model_exclude_none=True)
    def engineering_export(response: Response, unit_id: str, dossier_id: str=Path(min_length=1,max_length=36),
                           principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        with engine.begin() as c:
            p=authorize(c,unit_id,principal)
            row=c.execute(text('SELECT id,payload,digest,submitted_by FROM forest_deployment_dossiers WHERE '+_SCOPE+' AND id=:id'),{**p,'id':dossier_id}).mappings().one_or_none()
            if row is None: raise HTTPException(404,'Dossier not found')
            return export_snapshot(row,p['org'],unit_id)

    @router.post('/{dossier_id}/request-review', response_model=DossierReceiptResponse)
    def request_review(payload: SubmitIn, unit_id: str = Path(min_length=1,max_length=40),
                       dossier_id: str = Path(min_length=1,max_length=36), principal: Principal = Depends(current_forest_principal)):
        with engine.begin() as c:
            p = authorize(c, unit_id, principal)
            p.update(id=dossier_id, now=datetime.now(timezone.utc).isoformat())
            select = 'SELECT '+_FIELDS+' FROM forest_deployment_dossiers WHERE '+_SCOPE+' AND id=:id'
            lock = ' FOR UPDATE' if c.dialect.name == 'postgresql' else ''
            row = c.execute(text(select+lock),p).mappings().one_or_none()
            if row is None:
                raise HTTPException(404,'Dossier not found')
            if _receipt(row)['digest'] != payload.digest:
                raise HTTPException(409,'Dossier digest not acknowledged')
            c.execute(text('UPDATE forest_deployment_dossiers SET review_requested_at=:now WHERE '+_SCOPE+' AND id=:id AND review_requested_at IS NULL'),p)
            return _receipt(c.execute(text(select),p).mappings().one())

    return router
