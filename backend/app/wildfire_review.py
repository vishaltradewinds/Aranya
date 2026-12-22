"""Independent review of synthetic candidates; no operational fire confirmation."""
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from .auth import Principal, current_forest_principal
from .forest_rbac import role_permits

_AUTHORITY = '''SELECT 1 FROM forest_review_grants r
JOIN forest_context_grants g ON g.organization_id=r.organization_id AND g.unit_id=r.unit_id AND g.user_id=r.user_id
JOIN forest_units f ON f.organization_id=r.organization_id AND f.id=r.unit_id
JOIN organizations o ON o.id=r.organization_id
JOIN users u ON u.id=r.user_id AND u.organization_id=r.organization_id
WHERE r.organization_id=:org AND r.unit_id=:unit AND r.user_id=:actor
AND u.role=:role AND o.org_type='FOREST_DEPARTMENT'
AND r.active=true AND g.active=true AND f.active=true AND u.active=true'''
_ELIGIBLE = "o.organization_id=:org AND o.unit_id=:unit AND o.simulated=true AND o.kind IN ('SMOKE','FLAME','HEAT') AND o.submitted_by<>:actor"


class ReviewQueueItemResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str
    kind: Literal['SMOKE', 'FLAME', 'HEAT']
    observed_at: datetime
    note: str
    payload_sha256: str = Field(pattern=r'^[0-9a-f]{64}
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    decision: Literal['SIMULATED_FIRE_SUPPORTED', 'DISMISSED']
    reason: str = Field(min_length=1, max_length=1000)
    source_digest: str = Field(pattern=r'^[0-9a-f]{64}$')


def make_review_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/wildfire', tags=['wildfire-review'])

    def params(principal, unit):
        if not simulation or not role_permits(principal.role, 'wildfire:review'):
            raise HTTPException(403, 'Simulated review not permitted')
        return dict(org=principal.organization_id, unit=unit, actor=principal.user_id, role=principal.role.value)

    def authorize(c, p, write=False):
        if c.dialect.name not in {'sqlite', 'postgresql'}:
            raise HTTPException(503, 'Unsupported database')
        lock = ''
        if write and c.dialect.name == 'sqlite':
            c.exec_driver_sql('BEGIN IMMEDIATE')
        elif write:
            lock = ' FOR SHARE OF r,g,f,o,u'
        if not c.execute(text(_AUTHORITY + lock), p).first():
            raise HTTPException(404, 'Review context not found')

    @router.get('/units/{unit_id}/review-queue', response_model=ReviewQueueResponse)
    def queue(unit_id: str = Path(min_length=1, max_length=40),
              principal: Principal = Depends(current_forest_principal)):
        p = params(principal, unit_id)
        with engine.begin() as c:
            authorize(c, p, write=True)
            rows = c.execute(text('SELECT o.id, o.kind, o.observed_at, o.note, o.payload_sha256 FROM wildfire_observations o '
                'LEFT JOIN wildfire_review_decisions d ON d.observation_id=o.id WHERE ' + _ELIGIBLE +
                ' AND d.observation_id IS NULL ORDER BY o.observed_at,o.id LIMIT 101'), p).mappings().all()
        return {'simulated': True, 'items': [dict(row) for row in rows[:100]], 'has_more': len(rows) > 100}

    @router.get('/units/{unit_id}/reviewed-candidates', response_model=ReviewedCandidateResponse)
    def reviewed_candidates(response: Response, unit_id: str = Path(min_length=1,max_length=40),
                            principal: Principal = Depends(current_forest_principal)):
        """Read only the caller's supported synthetic reviews for a later handoff.

        This is not an incident register or authorization to dispatch a response.
        Revalidate the observation digest and current review scope; fail closed
        if the historical decision no longer matches the source.
        """
        response.headers['Cache-Control']='no-store'
        p=params(principal,unit_id)
        with engine.begin() as c:
            authorize(c,p,write=True)
            lock=' FOR SHARE OF o,d' if c.dialect.name=='postgresql' else ''
            rows=c.execute(text('''SELECT o.id AS observation_id,o.kind,o.observed_at,
                o.payload_sha256,d.source_digest,d.reviewed_at,d.reason
                FROM wildfire_observations o JOIN wildfire_review_decisions d ON d.observation_id=o.id
                WHERE '''+_ELIGIBLE+''' AND d.reviewed_by=:actor
                AND d.decision='SIMULATED_FIRE_SUPPORTED'
                ORDER BY d.reviewed_at DESC,o.id DESC LIMIT 101'''+lock),p).mappings().all()
            if any(r['source_digest']!=r['payload_sha256'] for r in rows):
                raise HTTPException(409,'Reviewed source integrity mismatch')
            items=[dict(observation_id=r['observation_id'],kind=r['kind'],
                        observed_at=r['observed_at'],reviewed_at=r['reviewed_at'],
                        source_digest=r['source_digest'],reason=r['reason'],
                        status='REVIEWED_SYNTHETIC_CANDIDATE') for r in rows[:100]]
        return dict(unit_id=unit_id,items=items,has_more=len(rows)>100,
                    simulated=True,operational_incident=False,response_authorized=False)

    @router.post('/units/{unit_id}/observations/{observation_id}/review', status_code=201, response_model=ReviewReceiptResponse)
    def review(payload: ReviewIn, response: Response,
               unit_id: str = Path(min_length=1, max_length=40),
               observation_id: str = Path(min_length=1, max_length=36),
               principal: Principal = Depends(current_forest_principal)):
        p = params(principal, unit_id)
        p.update(id=observation_id, decision=payload.decision, reason=payload.reason,
                 now=datetime.now(timezone.utc).isoformat())
        with engine.begin() as c:
            authorize(c, p, write=True)
            lock = ' FOR UPDATE OF o' if c.dialect.name == 'postgresql' else ''
            source = c.execute(text('SELECT o.payload_sha256 FROM wildfire_observations o WHERE o.id=:id AND ' + _ELIGIBLE + lock), p).scalar_one_or_none()
            if source is None:
                raise HTTPException(404, 'Review candidate not found')
            if source != payload.source_digest:
                raise HTTPException(409, 'Review source changed or not acknowledged')
            p['digest'] = source
            inserted = c.execute(text('''INSERT INTO wildfire_review_decisions
                (observation_id,reviewed_by,decision,reason,source_digest,reviewed_at)
                VALUES (:id,:actor,:decision,:reason,:digest,:now)
                ON CONFLICT (observation_id) DO NOTHING'''), p).rowcount
            row = dict(c.execute(text('SELECT * FROM wildfire_review_decisions WHERE observation_id=:id'), p).mappings().one())
            if (row['reviewed_by'], row['decision'], row['reason'], row['source_digest']) != (p['actor'], p['decision'], p['reason'], source):
                raise HTTPException(409, 'Review already recorded or source changed')
            if inserted != 1:
                response.status_code = 200
        return {**row, 'simulated': True, 'operational_incident': False}

    return router
)


class ReviewQueueResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    simulated: Literal[True]
    items: list[ReviewQueueItemResponse]
    has_more: bool


class ReviewedCandidateItemResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    observation_id: str
    kind: Literal['SMOKE', 'FLAME', 'HEAT']
    observed_at: datetime
    reviewed_at: datetime
    source_digest: str = Field(pattern=r'^[0-9a-f]{64}
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    decision: Literal['SIMULATED_FIRE_SUPPORTED', 'DISMISSED']
    reason: str = Field(min_length=1, max_length=1000)
    source_digest: str = Field(pattern=r'^[0-9a-f]{64}$')


def make_review_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/wildfire', tags=['wildfire-review'])

    def params(principal, unit):
        if not simulation or not role_permits(principal.role, 'wildfire:review'):
            raise HTTPException(403, 'Simulated review not permitted')
        return dict(org=principal.organization_id, unit=unit, actor=principal.user_id, role=principal.role.value)

    def authorize(c, p, write=False):
        if c.dialect.name not in {'sqlite', 'postgresql'}:
            raise HTTPException(503, 'Unsupported database')
        lock = ''
        if write and c.dialect.name == 'sqlite':
            c.exec_driver_sql('BEGIN IMMEDIATE')
        elif write:
            lock = ' FOR SHARE OF r,g,f,o,u'
        if not c.execute(text(_AUTHORITY + lock), p).first():
            raise HTTPException(404, 'Review context not found')

    @router.get('/units/{unit_id}/review-queue')
    def queue(unit_id: str = Path(min_length=1, max_length=40),
              principal: Principal = Depends(current_forest_principal)):
        p = params(principal, unit_id)
        with engine.begin() as c:
            authorize(c, p, write=True)
            rows = c.execute(text('SELECT o.id, o.kind, o.observed_at, o.note, o.payload_sha256 FROM wildfire_observations o '
                'LEFT JOIN wildfire_review_decisions d ON d.observation_id=o.id WHERE ' + _ELIGIBLE +
                ' AND d.observation_id IS NULL ORDER BY o.observed_at,o.id LIMIT 101'), p).mappings().all()
        return {'simulated': True, 'items': [dict(row) for row in rows[:100]], 'has_more': len(rows) > 100}

    @router.get('/units/{unit_id}/reviewed-candidates')
    def reviewed_candidates(response: Response, unit_id: str = Path(min_length=1,max_length=40),
                            principal: Principal = Depends(current_forest_principal)):
        """Read only the caller's supported synthetic reviews for a later handoff.

        This is not an incident register or authorization to dispatch a response.
        Revalidate the observation digest and current review scope; fail closed
        if the historical decision no longer matches the source.
        """
        response.headers['Cache-Control']='no-store'
        p=params(principal,unit_id)
        with engine.begin() as c:
            authorize(c,p,write=True)
            lock=' FOR SHARE OF o,d' if c.dialect.name=='postgresql' else ''
            rows=c.execute(text('''SELECT o.id AS observation_id,o.kind,o.observed_at,
                o.payload_sha256,d.source_digest,d.reviewed_at,d.reason
                FROM wildfire_observations o JOIN wildfire_review_decisions d ON d.observation_id=o.id
                WHERE '''+_ELIGIBLE+''' AND d.reviewed_by=:actor
                AND d.decision='SIMULATED_FIRE_SUPPORTED'
                ORDER BY d.reviewed_at DESC,o.id DESC LIMIT 101'''+lock),p).mappings().all()
            if any(r['source_digest']!=r['payload_sha256'] for r in rows):
                raise HTTPException(409,'Reviewed source integrity mismatch')
            items=[dict(observation_id=r['observation_id'],kind=r['kind'],
                        observed_at=r['observed_at'],reviewed_at=r['reviewed_at'],
                        source_digest=r['source_digest'],reason=r['reason'],
                        status='REVIEWED_SYNTHETIC_CANDIDATE') for r in rows[:100]]
        return dict(unit_id=unit_id,items=items,has_more=len(rows)>100,
                    simulated=True,operational_incident=False,response_authorized=False)

    @router.post('/units/{unit_id}/observations/{observation_id}/review', status_code=201)
    def review(payload: ReviewIn, response: Response,
               unit_id: str = Path(min_length=1, max_length=40),
               observation_id: str = Path(min_length=1, max_length=36),
               principal: Principal = Depends(current_forest_principal)):
        p = params(principal, unit_id)
        p.update(id=observation_id, decision=payload.decision, reason=payload.reason,
                 now=datetime.now(timezone.utc).isoformat())
        with engine.begin() as c:
            authorize(c, p, write=True)
            lock = ' FOR UPDATE OF o' if c.dialect.name == 'postgresql' else ''
            source = c.execute(text('SELECT o.payload_sha256 FROM wildfire_observations o WHERE o.id=:id AND ' + _ELIGIBLE + lock), p).scalar_one_or_none()
            if source is None:
                raise HTTPException(404, 'Review candidate not found')
            if source != payload.source_digest:
                raise HTTPException(409, 'Review source changed or not acknowledged')
            p['digest'] = source
            inserted = c.execute(text('''INSERT INTO wildfire_review_decisions
                (observation_id,reviewed_by,decision,reason,source_digest,reviewed_at)
                VALUES (:id,:actor,:decision,:reason,:digest,:now)
                ON CONFLICT (observation_id) DO NOTHING'''), p).rowcount
            row = dict(c.execute(text('SELECT * FROM wildfire_review_decisions WHERE observation_id=:id'), p).mappings().one())
            if (row['reviewed_by'], row['decision'], row['reason'], row['source_digest']) != (p['actor'], p['decision'], p['reason'], source):
                raise HTTPException(409, 'Review already recorded or source changed')
            if inserted != 1:
                response.status_code = 200
        return {**row, 'simulated': True, 'operational_incident': False}

    return router
)
    reason: str
    status: Literal['REVIEWED_SYNTHETIC_CANDIDATE']


class ReviewedCandidateResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    unit_id: str
    items: list[ReviewedCandidateItemResponse]
    has_more: bool
    simulated: Literal[True]
    operational_incident: Literal[False]
    response_authorized: Literal[False]


class ReviewReceiptResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    observation_id: str
    reviewed_by: str
    decision: Literal['SIMULATED_FIRE_SUPPORTED', 'DISMISSED']
    reason: str
    source_digest: str = Field(pattern=r'^[0-9a-f]{64}
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    decision: Literal['SIMULATED_FIRE_SUPPORTED', 'DISMISSED']
    reason: str = Field(min_length=1, max_length=1000)
    source_digest: str = Field(pattern=r'^[0-9a-f]{64}$')


def make_review_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/wildfire', tags=['wildfire-review'])

    def params(principal, unit):
        if not simulation or not role_permits(principal.role, 'wildfire:review'):
            raise HTTPException(403, 'Simulated review not permitted')
        return dict(org=principal.organization_id, unit=unit, actor=principal.user_id, role=principal.role.value)

    def authorize(c, p, write=False):
        if c.dialect.name not in {'sqlite', 'postgresql'}:
            raise HTTPException(503, 'Unsupported database')
        lock = ''
        if write and c.dialect.name == 'sqlite':
            c.exec_driver_sql('BEGIN IMMEDIATE')
        elif write:
            lock = ' FOR SHARE OF r,g,f,o,u'
        if not c.execute(text(_AUTHORITY + lock), p).first():
            raise HTTPException(404, 'Review context not found')

    @router.get('/units/{unit_id}/review-queue')
    def queue(unit_id: str = Path(min_length=1, max_length=40),
              principal: Principal = Depends(current_forest_principal)):
        p = params(principal, unit_id)
        with engine.begin() as c:
            authorize(c, p, write=True)
            rows = c.execute(text('SELECT o.id, o.kind, o.observed_at, o.note, o.payload_sha256 FROM wildfire_observations o '
                'LEFT JOIN wildfire_review_decisions d ON d.observation_id=o.id WHERE ' + _ELIGIBLE +
                ' AND d.observation_id IS NULL ORDER BY o.observed_at,o.id LIMIT 101'), p).mappings().all()
        return {'simulated': True, 'items': [dict(row) for row in rows[:100]], 'has_more': len(rows) > 100}

    @router.get('/units/{unit_id}/reviewed-candidates')
    def reviewed_candidates(response: Response, unit_id: str = Path(min_length=1,max_length=40),
                            principal: Principal = Depends(current_forest_principal)):
        """Read only the caller's supported synthetic reviews for a later handoff.

        This is not an incident register or authorization to dispatch a response.
        Revalidate the observation digest and current review scope; fail closed
        if the historical decision no longer matches the source.
        """
        response.headers['Cache-Control']='no-store'
        p=params(principal,unit_id)
        with engine.begin() as c:
            authorize(c,p,write=True)
            lock=' FOR SHARE OF o,d' if c.dialect.name=='postgresql' else ''
            rows=c.execute(text('''SELECT o.id AS observation_id,o.kind,o.observed_at,
                o.payload_sha256,d.source_digest,d.reviewed_at,d.reason
                FROM wildfire_observations o JOIN wildfire_review_decisions d ON d.observation_id=o.id
                WHERE '''+_ELIGIBLE+''' AND d.reviewed_by=:actor
                AND d.decision='SIMULATED_FIRE_SUPPORTED'
                ORDER BY d.reviewed_at DESC,o.id DESC LIMIT 101'''+lock),p).mappings().all()
            if any(r['source_digest']!=r['payload_sha256'] for r in rows):
                raise HTTPException(409,'Reviewed source integrity mismatch')
            items=[dict(observation_id=r['observation_id'],kind=r['kind'],
                        observed_at=r['observed_at'],reviewed_at=r['reviewed_at'],
                        source_digest=r['source_digest'],reason=r['reason'],
                        status='REVIEWED_SYNTHETIC_CANDIDATE') for r in rows[:100]]
        return dict(unit_id=unit_id,items=items,has_more=len(rows)>100,
                    simulated=True,operational_incident=False,response_authorized=False)

    @router.post('/units/{unit_id}/observations/{observation_id}/review', status_code=201)
    def review(payload: ReviewIn, response: Response,
               unit_id: str = Path(min_length=1, max_length=40),
               observation_id: str = Path(min_length=1, max_length=36),
               principal: Principal = Depends(current_forest_principal)):
        p = params(principal, unit_id)
        p.update(id=observation_id, decision=payload.decision, reason=payload.reason,
                 now=datetime.now(timezone.utc).isoformat())
        with engine.begin() as c:
            authorize(c, p, write=True)
            lock = ' FOR UPDATE OF o' if c.dialect.name == 'postgresql' else ''
            source = c.execute(text('SELECT o.payload_sha256 FROM wildfire_observations o WHERE o.id=:id AND ' + _ELIGIBLE + lock), p).scalar_one_or_none()
            if source is None:
                raise HTTPException(404, 'Review candidate not found')
            if source != payload.source_digest:
                raise HTTPException(409, 'Review source changed or not acknowledged')
            p['digest'] = source
            inserted = c.execute(text('''INSERT INTO wildfire_review_decisions
                (observation_id,reviewed_by,decision,reason,source_digest,reviewed_at)
                VALUES (:id,:actor,:decision,:reason,:digest,:now)
                ON CONFLICT (observation_id) DO NOTHING'''), p).rowcount
            row = dict(c.execute(text('SELECT * FROM wildfire_review_decisions WHERE observation_id=:id'), p).mappings().one())
            if (row['reviewed_by'], row['decision'], row['reason'], row['source_digest']) != (p['actor'], p['decision'], p['reason'], source):
                raise HTTPException(409, 'Review already recorded or source changed')
            if inserted != 1:
                response.status_code = 200
        return {**row, 'simulated': True, 'operational_incident': False}

    return router
)
    reviewed_at: datetime
    simulated: Literal[True]
    operational_incident: Literal[False]


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    decision: Literal['SIMULATED_FIRE_SUPPORTED', 'DISMISSED']
    reason: str = Field(min_length=1, max_length=1000)
    source_digest: str = Field(pattern=r'^[0-9a-f]{64}$')


def make_review_router(engine, *, simulation: bool):
    router = APIRouter(prefix='/api/v1/wildfire', tags=['wildfire-review'])

    def params(principal, unit):
        if not simulation or not role_permits(principal.role, 'wildfire:review'):
            raise HTTPException(403, 'Simulated review not permitted')
        return dict(org=principal.organization_id, unit=unit, actor=principal.user_id, role=principal.role.value)

    def authorize(c, p, write=False):
        if c.dialect.name not in {'sqlite', 'postgresql'}:
            raise HTTPException(503, 'Unsupported database')
        lock = ''
        if write and c.dialect.name == 'sqlite':
            c.exec_driver_sql('BEGIN IMMEDIATE')
        elif write:
            lock = ' FOR SHARE OF r,g,f,o,u'
        if not c.execute(text(_AUTHORITY + lock), p).first():
            raise HTTPException(404, 'Review context not found')

    @router.get('/units/{unit_id}/review-queue')
    def queue(unit_id: str = Path(min_length=1, max_length=40),
              principal: Principal = Depends(current_forest_principal)):
        p = params(principal, unit_id)
        with engine.begin() as c:
            authorize(c, p, write=True)
            rows = c.execute(text('SELECT o.id, o.kind, o.observed_at, o.note, o.payload_sha256 FROM wildfire_observations o '
                'LEFT JOIN wildfire_review_decisions d ON d.observation_id=o.id WHERE ' + _ELIGIBLE +
                ' AND d.observation_id IS NULL ORDER BY o.observed_at,o.id LIMIT 101'), p).mappings().all()
        return {'simulated': True, 'items': [dict(row) for row in rows[:100]], 'has_more': len(rows) > 100}

    @router.get('/units/{unit_id}/reviewed-candidates')
    def reviewed_candidates(response: Response, unit_id: str = Path(min_length=1,max_length=40),
                            principal: Principal = Depends(current_forest_principal)):
        """Read only the caller's supported synthetic reviews for a later handoff.

        This is not an incident register or authorization to dispatch a response.
        Revalidate the observation digest and current review scope; fail closed
        if the historical decision no longer matches the source.
        """
        response.headers['Cache-Control']='no-store'
        p=params(principal,unit_id)
        with engine.begin() as c:
            authorize(c,p,write=True)
            lock=' FOR SHARE OF o,d' if c.dialect.name=='postgresql' else ''
            rows=c.execute(text('''SELECT o.id AS observation_id,o.kind,o.observed_at,
                o.payload_sha256,d.source_digest,d.reviewed_at,d.reason
                FROM wildfire_observations o JOIN wildfire_review_decisions d ON d.observation_id=o.id
                WHERE '''+_ELIGIBLE+''' AND d.reviewed_by=:actor
                AND d.decision='SIMULATED_FIRE_SUPPORTED'
                ORDER BY d.reviewed_at DESC,o.id DESC LIMIT 101'''+lock),p).mappings().all()
            if any(r['source_digest']!=r['payload_sha256'] for r in rows):
                raise HTTPException(409,'Reviewed source integrity mismatch')
            items=[dict(observation_id=r['observation_id'],kind=r['kind'],
                        observed_at=r['observed_at'],reviewed_at=r['reviewed_at'],
                        source_digest=r['source_digest'],reason=r['reason'],
                        status='REVIEWED_SYNTHETIC_CANDIDATE') for r in rows[:100]]
        return dict(unit_id=unit_id,items=items,has_more=len(rows)>100,
                    simulated=True,operational_incident=False,response_authorized=False)

    @router.post('/units/{unit_id}/observations/{observation_id}/review', status_code=201)
    def review(payload: ReviewIn, response: Response,
               unit_id: str = Path(min_length=1, max_length=40),
               observation_id: str = Path(min_length=1, max_length=36),
               principal: Principal = Depends(current_forest_principal)):
        p = params(principal, unit_id)
        p.update(id=observation_id, decision=payload.decision, reason=payload.reason,
                 now=datetime.now(timezone.utc).isoformat())
        with engine.begin() as c:
            authorize(c, p, write=True)
            lock = ' FOR UPDATE OF o' if c.dialect.name == 'postgresql' else ''
            source = c.execute(text('SELECT o.payload_sha256 FROM wildfire_observations o WHERE o.id=:id AND ' + _ELIGIBLE + lock), p).scalar_one_or_none()
            if source is None:
                raise HTTPException(404, 'Review candidate not found')
            if source != payload.source_digest:
                raise HTTPException(409, 'Review source changed or not acknowledged')
            p['digest'] = source
            inserted = c.execute(text('''INSERT INTO wildfire_review_decisions
                (observation_id,reviewed_by,decision,reason,source_digest,reviewed_at)
                VALUES (:id,:actor,:decision,:reason,:digest,:now)
                ON CONFLICT (observation_id) DO NOTHING'''), p).rowcount
            row = dict(c.execute(text('SELECT * FROM wildfire_review_decisions WHERE observation_id=:id'), p).mappings().one())
            if (row['reviewed_by'], row['decision'], row['reason'], row['source_digest']) != (p['actor'], p['decision'], p['reason'], source):
                raise HTTPException(409, 'Review already recorded or source changed')
            if inserted != 1:
                response.status_code = 200
        return {**row, 'simulated': True, 'operational_incident': False}

    return router
