"""Jurisdiction-scoped, non-persistent ASU design preview."""
from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy import text
from dataclasses import asdict
from hashlib import sha256
from threading import BoundedSemaphore
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from .auth import Principal,current_forest_principal
from .forest_rbac import role_permits
from .deployment_dossier import _AUTH
from .hierarchy_bom import SiteDesign,site_design
from .design_snapshot import input_digest, canonical
from .preparedness_wildfire_planner import demo_inputs, plan
from .ecological_research import demo_fixture, review_fixture


class SiteDesignPreviewResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    standard: str
    mode: Literal['SITE_PLANNING_ONLY']
    site_reference: str
    input_basis: Literal['SYNTHETIC_SCENARIO', 'UNVERIFIED_PLANNING_INPUT']
    equipment: list[dict]
    missing_equipment_functions: list[str]
    daily_load_wh: float | None
    daily_source_wh: float | None
    battery_usable_wh: float | None
    battery_rated_wh: float | None
    battery_rated_ah: float | None
    pv_minimum_model_wp: float | None
    telemetry_daily_bytes: float | None
    telemetry_outage_storage_bytes: float | None
    video_daily_bytes: float | None
    video_retention_storage_bytes: float | None
    combined_daily_transmitted_bytes: float | None
    average_transmitted_bps: float | None
    peak_link_capacity_bps: None
    peak_power_w: None
    incremental_capex_inr: float | None
    annual_opex_inr: float | None
    undiscounted_partial_lifecycle_cost_inr: float | None
    cost_exclusions: list[str]
    engineering_approval: Literal[False]
    procurement_authorized_inr: Literal[0]
    physical_activation_authorized: Literal[False]
    field_activation: Literal['HOLD_PENDING_EXTERNAL_QUALIFICATION']
    unit_id: str
    input_sha256: str
    simulated: Literal[True]
    persisted: Literal[False]
    offline_interoperability: dict


class PreparednessPreviewResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    contract: Literal['ARANYA-SYNTHETIC-PREPAREDNESS/1']
    unit_id: str
    profile: Literal['central-dry', 'steep-remote', 'community-mosaic']
    budget_inr: int
    fixture_sha256: str
    input_sha256: str
    result_sha256: str
    source_basis: Literal['SERVER_OWNED_FICTIONAL_FIXTURE']
    independently_verified: Literal[False]
    simulated: Literal[True]
    persisted: Literal[False]
    engineering_approval: Literal[False]
    procurement_authorized_inr: Literal[0]
    physical_activation_authorized: Literal[False]
    result: dict


class EcologyPreviewResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    contract: Literal['ARANYA-SYNTHETIC-ECOLOGY-PREVIEW/1']
    unit_id: str
    fixture: Literal['soil-stock', 'flux-complete', 'flux-incomplete']
    scope_sha256: str
    fixture_basis: Literal['SERVER_OWNED_FICTIONAL_FIXTURE']
    simulated: Literal[True]
    persisted: Literal[False]
    external_transfer_authorized: Literal[False]
    physical_activation_authorized: Literal[False]
    report: dict


PREPAREDNESS_CONTRACT = 'ARANYA-SYNTHETIC-PREPAREDNESS/1'
_PREPAREDNESS_SLOT = BoundedSemaphore(1)

class PreparednessPreview(BaseModel):
    model_config = ConfigDict(extra='forbid')
    profile: Literal['central-dry', 'steep-remote', 'community-mosaic']
    budget_inr: int = Field(strict=True, ge=0, le=3000000)

def _hash(value):
    return sha256(canonical(value).encode('ascii')).hexdigest()

def _preparedness_preview(payload, params):
    z,c,required,policy,resources,scenarios = demo_inputs(payload.profile)
    fixture = {'contract': PREPAREDNESS_CONTRACT, 'profile': payload.profile,
               'zones': [asdict(x) for x in z], 'candidates': [asdict(x) for x in c],
               'required': required, 'policy': asdict(policy),
               'resources': [asdict(x) for x in resources], 'scenarios': [asdict(x) for x in scenarios]}
    fixture_digest = _hash(fixture)
    request_digest = _hash({'organization_id':params['org'],'unit_id':params['unit'],
                            'actor_id':params['actor'],'role':params['role'],
                            'request':payload.model_dump(mode='json'),'fixture_sha256':fixture_digest})
    result = plan(z,c,payload.budget_inr,required,policy,resources,scenarios,
                  profile=payload.profile,evidence_ref=fixture_digest,synthetic=True)
    return {'contract':PREPAREDNESS_CONTRACT,'unit_id':params['unit'],
            'profile':payload.profile,'budget_inr':payload.budget_inr,
            'fixture_sha256':fixture_digest,'input_sha256':request_digest,
            'result_sha256':_hash({'input_sha256':request_digest,'result':result}),
            'source_basis':'SERVER_OWNED_FICTIONAL_FIXTURE','independently_verified':False,
            'simulated':True,'persisted':False,'engineering_approval':False,
            'procurement_authorized_inr':0,'physical_activation_authorized':False,
            'result':result}

ECOLOGY_PREVIEW_CONTRACT = 'ARANYA-SYNTHETIC-ECOLOGY-PREVIEW/1'

class EcologyPreview(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    fixture: Literal['soil-stock','flux-complete','flux-incomplete']

def _ecology_preview(payload, params):
    report = review_fixture(demo_fixture(payload.fixture))
    scoped = {'contract': ECOLOGY_PREVIEW_CONTRACT, 'organization_id': params['org'],
              'unit_id': params['unit'], 'actor_id': params['actor'], 'role': params['role'],
              'fixture': payload.fixture, 'source_sha256': report['source_sha256'],
              'content_sha256': report['content_sha256']}
    return {'contract': ECOLOGY_PREVIEW_CONTRACT, 'unit_id': params['unit'],
            'fixture': payload.fixture, 'scope_sha256': _hash(scoped),
            'fixture_basis': 'SERVER_OWNED_FICTIONAL_FIXTURE', 'report': report,
            'simulated': True, 'persisted': False, 'external_transfer_authorized': False,
            'physical_activation_authorized': False}

from .oem_interoperability import catalog

def make_site_design_router(engine, *, simulation: bool):
    router=APIRouter(prefix='/api/v1/forest/units/{unit_id}/site-design',tags=['synthetic-site-design'])

    @router.post('', response_model=SiteDesignPreviewResponse)
    def preview(payload: SiteDesign,response: Response,
                unit_id: str=Path(min_length=1,max_length=40),
                principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        # Same authority as preparation of a synthetic deployment dossier.
        # Calculation is not a mutation or a grant of statutory authority.
        if not simulation or not role_permits(principal.role,'dossier:submit'):
            raise HTTPException(403,'Site planning not permitted')
        params=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite':
                c.exec_driver_sql('BEGIN')
                lock=''
            elif c.dialect.name=='postgresql':
                lock=' FOR SHARE OF d,g,f,o,u'
            else:
                raise HTTPException(503,'Unsupported database')
            if not c.execute(text(_AUTH+lock),params).first():
                raise HTTPException(404,'Site planning context not found')
            result=site_design(payload)
            return {**result,'unit_id':unit_id,'input_sha256':input_digest(payload,params['org'],unit_id,params['actor']),
                    'simulated':True,'persisted':False,'offline_interoperability':catalog()}

    @router.post('/preparedness', response_model=PreparednessPreviewResponse)
    def preparedness(payload: PreparednessPreview,response: Response,
                     unit_id: str=Path(min_length=1,max_length=40),
                     principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not role_permits(principal.role,'dossier:submit'):
            raise HTTPException(403,'Site planning not permitted')
        params=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value)
        # Single process-local calculation slot; no user-controlled solver graph.
        if not _PREPAREDNESS_SLOT.acquire(blocking=False):
            raise HTTPException(503,'Preparedness preview busy')
        try:
            with engine.begin() as c:
                if c.dialect.name=='sqlite':
                    c.exec_driver_sql('BEGIN')
                    lock=''
                elif c.dialect.name=='postgresql':
                    lock=' FOR SHARE OF d,g,f,o,u'
                else:
                    raise HTTPException(503,'Unsupported database')
                if not c.execute(text(_AUTH+lock),params).first():
                    raise HTTPException(404,'Site planning context not found')
                return _preparedness_preview(payload,params)
        finally:
            _PREPAREDNESS_SLOT.release()

    @router.post('/ecology', response_model=EcologyPreviewResponse)
    def ecology(payload: EcologyPreview,response: Response,
                unit_id: str=Path(min_length=1,max_length=40),
                principal: Principal=Depends(current_forest_principal)):
        response.headers['Cache-Control']='no-store'
        if not simulation or not role_permits(principal.role,'dossier:submit'):
            raise HTTPException(403,'Synthetic research preview not permitted')
        params=dict(org=principal.organization_id,unit=unit_id,actor=principal.user_id,role=principal.role.value)
        with engine.begin() as c:
            if c.dialect.name=='sqlite':
                c.exec_driver_sql('BEGIN')
                lock=''
            elif c.dialect.name=='postgresql':
                lock=' FOR SHARE OF d,g,f,o,u'
            else:
                raise HTTPException(503,'Unsupported database')
            if not c.execute(text(_AUTH+lock),params).first():
                raise HTTPException(404,'Site planning context not found')
            return _ecology_preview(payload,params)
    return router
