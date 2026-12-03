"""Synthetic ASU dossier intake. No statutory phase change or physical authorization."""
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .forest_rbac import role_permits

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

    @router.post('', status_code=201)
    def create(payload: DraftIn, response: Response, unit_id: str = Path(min_length=1,max_length=40),
               principal: Principal = Depends(current_forest_principal)):
        with engine.begin() as c:
            p = authorize(c, unit_id, principal)
            body = json.dumps({'organization':p['org'],'unit':p['unit'],'submitter':p['actor'],
                **payload.model_dump(exclude={'request_key'})}, sort_keys=True, separators=(',',':'), ensure_ascii=True)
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

    @router.get('')
    def listing(unit_id: str = Path(min_length=1,max_length=40), principal: Principal = Depends(current_forest_principal)):
        with engine.begin() as c:
            p = authorize(c, unit_id, principal)
            rows = c.execute(text('SELECT '+_FIELDS+' FROM forest_deployment_dossiers WHERE '+_SCOPE+' ORDER BY created_at DESC,id LIMIT 101'),p).mappings().all()
            return {'items':[_receipt(r) for r in rows[:100]],'has_more':len(rows)>100,'simulated':True}

    @router.post('/{dossier_id}/request-review')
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
