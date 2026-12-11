"""Preview reuses current dossier authority and never writes a dossier."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine,text
from sqlalchemy.pool import StaticPool
from app.auth import Principal,Role,current_forest_principal
from app.site_design_api import make_site_design_router
from test_site_design import inputs

BASE='/api/v1/forest/units/beat/site-design'

@pytest.fixture
def lab():
    e=create_engine('sqlite://',poolclass=StaticPool,connect_args={'check_same_thread':False})
    with e.begin() as c:
        for statement in (
            'CREATE TABLE organizations(id TEXT PRIMARY KEY, org_type TEXT)',
            'CREATE TABLE users(id TEXT PRIMARY KEY, organization_id TEXT, role TEXT, active BOOLEAN)',
            'CREATE TABLE forest_units(organization_id TEXT, id TEXT, active BOOLEAN)',
            'CREATE TABLE forest_context_grants(organization_id TEXT, unit_id TEXT, user_id TEXT, active BOOLEAN)',
            'CREATE TABLE forest_dossier_grants(organization_id TEXT, unit_id TEXT, user_id TEXT, active BOOLEAN)',
            "INSERT INTO organizations VALUES ('org','FOREST_DEPARTMENT')",
            "INSERT INTO users VALUES ('user','org','FOREST_FIELD',true)",
            "INSERT INTO forest_units VALUES ('org','beat',true)",
            "INSERT INTO forest_context_grants VALUES ('org','beat','user',true)",
            "INSERT INTO forest_dossier_grants VALUES ('org','beat','user',true)",
        ):
            c.execute(text(statement))
    app=FastAPI()
    app.include_router(make_site_design_router(e,simulation=True))
    def identity(role=Role.FOREST_FIELD,org='org'):
        app.dependency_overrides[current_forest_principal]=lambda:Principal('user',org,role)
    identity()
    with TestClient(app) as c:yield e,c,identity
    e.dispose()


def test_scoped_preview_and_digest(lab):
    _,c,_=lab
    r=c.post(BASE,json=inputs());assert r.status_code==200,r.text
    result=r.json()
    assert result['unit_id']=='beat' and result['persisted'] is False
    assert result['engineering_approval'] is False
    assert result['procurement_authorized_inr']==0
    assert result['physical_activation_authorized'] is False
    assert result['battery_rated_ah']==125
    assert r.headers['cache-control']=='no-store'
    assert c.post(BASE,json=inputs()).json()['input_sha256']==result['input_sha256']
    changed=inputs();changed['installation_inr']=600.0
    assert c.post(BASE,json=changed).json()['input_sha256']!=result['input_sha256']


@pytest.mark.parametrize('table',['forest_dossier_grants','forest_context_grants','forest_units','users'])
def test_current_grant_revocation(lab,table):
    e,c,_=lab
    assert c.post(BASE,json=inputs()).status_code==200
    with e.begin() as db:db.execute(text('UPDATE '+table+' SET active=false'))
    assert c.post(BASE,json=inputs()).status_code==404


def test_role_scope_and_forgery(lab):
    e,c,identity=lab
    assert c.post(BASE.replace('/beat/','/other/'),json=inputs()).status_code==404
    identity(org='other');assert c.post(BASE,json=inputs()).status_code==404
    identity(Role.FOREST_IT);assert c.post(BASE,json=inputs()).status_code==403
    identity()
    forged=inputs();forged['physical_activation_authorized']=True
    assert c.post(BASE,json=forged).status_code==422
    with e.begin() as db:db.execute(text("UPDATE users SET role='FOREST_IT'"))
    assert c.post(BASE,json=inputs()).status_code==404


PREP=BASE+'/preparedness'
PREP_INPUT={'profile':'central-dry','budget_inr':2200000}

def test_preparedness_fixture_and_digests(lab):
    from app.design_snapshot import canonical
    from hashlib import sha256
    _,c,_=lab
    r=c.post(PREP,json=PREP_INPUT)
    assert r.status_code==200,r.text
    v=r.json()
    assert r.headers['cache-control']=='no-store'
    assert v['contract']=='ARANYA-SYNTHETIC-PREPAREDNESS/1'
    assert v['unit_id']=='beat' and v['source_basis']=='SERVER_OWNED_FICTIONAL_FIXTURE'
    assert v['simulated'] is True and v['persisted'] is False
    assert v['independently_verified'] is False and v['engineering_approval'] is False
    assert v['procurement_authorized_inr']==0 and v['physical_activation_authorized'] is False
    assert v['result']['status']=='OPTIMAL_WITHIN_MODEL'
    assert v['result']['cost_inr']==2000000
    assert v['result']['scenario_assessment']['worst_case_basis_points']==8000
    assert all(v['result'][k] is False for k in ('authorises_dispatch','authorises_procurement','authorises_operations','authorises_conservation_claims'))
    assert v['result']['planning_evidence_ref']==v['fixture_sha256']
    assert v['result_sha256']==sha256(canonical({'input_sha256':v['input_sha256'],'result':v['result']}).encode('ascii')).hexdigest()
    assert c.post(PREP,json=PREP_INPUT).json()==v
    other=c.post(PREP,json={**PREP_INPUT,'budget_inr':1000000}).json()
    assert other['fixture_sha256']==v['fixture_sha256']
    assert other['input_sha256']!=v['input_sha256']
    assert other['result']['status']=='INFEASIBLE'
    assert 'selected' not in other['result']

@pytest.mark.parametrize('table',['forest_dossier_grants','forest_context_grants','forest_units','users'])
def test_preparedness_revocation(lab,table):
    e,c,_=lab
    assert c.post(PREP,json=PREP_INPUT).status_code==200
    with e.begin() as db:db.execute(text('UPDATE '+table+' SET active=false'))
    assert c.post(PREP,json=PREP_INPUT).status_code==404

@pytest.mark.parametrize('payload',[
    {'profile':'actual-reserve','budget_inr':1000000},
    {'profile':'central-dry','budget_inr':True},
    {'profile':'central-dry','budget_inr':'1000000'},
    {'profile':'central-dry','budget_inr':3000001},
    {'profile':'central-dry','budget_inr':-1},
    {**PREP_INPUT,'candidates':[]},
    {**PREP_INPUT,'evidence_ref':'forged'},
    {**PREP_INPUT,'synthetic':False},
    {**PREP_INPUT,'authorises_dispatch':True},
])
def test_preparedness_rejects_untrusted_graph_and_inputs(lab,payload):
    _,c,_=lab
    assert c.post(PREP,json=payload).status_code==422

def test_preparedness_scope_and_capacity(lab):
    from app.site_design_api import _PREPAREDNESS_SLOT
    _,c,identity=lab
    assert c.post(PREP.replace('/beat/','/other/'),json=PREP_INPUT).status_code==404
    identity(org='other')
    assert c.post(PREP,json=PREP_INPUT).status_code==404
    identity(Role.FOREST_IT)
    assert c.post(PREP,json=PREP_INPUT).status_code==403
    identity()
    assert _PREPAREDNESS_SLOT.acquire(blocking=False)
    try:
        assert c.post(PREP,json=PREP_INPUT).status_code==503
    finally:
        _PREPAREDNESS_SLOT.release()
    assert c.post(PREP,json=PREP_INPUT).status_code==200

def test_preparedness_disabled_without_simulation(lab):
    e,_,_=lab
    app=FastAPI()
    app.include_router(make_site_design_router(e,simulation=False))
    app.dependency_overrides[current_forest_principal]=lambda:Principal('user','org',Role.FOREST_FIELD)
    with TestClient(app) as c:
        assert c.post(PREP,json=PREP_INPUT).status_code==403


ECO=BASE+'/ecology'

@pytest.mark.parametrize('name,kind',[('soil-stock','soil_stock'),('flux-complete','flux_review'),('flux-incomplete','flux_review')])
def test_ecology_fixture_preview(lab,name,kind):
    from app.ecological_research import demo_fixture, review_fixture
    _,c,_=lab
    payload={'fixture':name}
    response=c.post(ECO,json=payload)
    assert response.status_code==200,response.text
    v=response.json()
    assert response.headers['cache-control']=='no-store'
    assert v['unit_id']=='beat' and v['fixture']==name and v['simulated'] is True and v['persisted'] is False
    assert v['fixture_basis']=='SERVER_OWNED_FICTIONAL_FIXTURE'
    assert v['external_transfer_authorized'] is False and v['physical_activation_authorized'] is False
    assert v['report']==review_fixture(demo_fixture(name))
    assert v['report']['kind']==kind and v['report']['method_status']=='HOLD_NO_APPROVED_METHOD'
    assert v['report']['credit_eligible'] is False and v['report']['issuance_authorized'] is False
    assert c.post(ECO,json=payload).json()==v
    other=c.post(ECO,json={'fixture':'flux-incomplete' if name!='flux-incomplete' else 'soil-stock'}).json()
    assert other['scope_sha256']!=v['scope_sha256']
    if name=='soil-stock': assert v['report']['result']['stock_tC_per_ha']==pytest.approx(42.12)
    elif name=='flux-complete': assert v['report']['result']['coverage_fraction']==1
    else:
        assert v['report']['result']['coverage_fraction']==.5
        assert v['report']['result']['period_integral_gC_m2'] is None

@pytest.mark.parametrize('table',['forest_dossier_grants','forest_context_grants','forest_units','users'])
def test_ecology_revocation(lab,table):
    e,c,_=lab
    assert c.post(ECO,json={'fixture':'soil-stock'}).status_code==200
    with e.begin() as db: db.execute(text('UPDATE '+table+' SET active=false'))
    assert c.post(ECO,json={'fixture':'soil-stock'}).status_code==404

@pytest.mark.parametrize('payload',[{}, {'fixture':'real-site'}, {'fixture':True},
    {'fixture':'soil-stock','source_base64':'AAAA'}, {'fixture':'soil-stock','result':{}},
    {'fixture':'soil-stock','credit_eligible':True}, {'fixture':'soil-stock','external_transfer_authorized':True}])
def test_ecology_forgery(lab,payload):
    _,c,_=lab
    assert c.post(ECO,json=payload).status_code==422

def test_ecology_scope_and_simulation(lab):
    e,c,identity=lab
    payload={'fixture':'soil-stock'}
    assert c.post(ECO.replace('/beat/','/other/'),json=payload).status_code==404
    identity(org='other')
    assert c.post(ECO,json=payload).status_code==404
    identity(Role.FOREST_IT)
    assert c.post(ECO,json=payload).status_code==403
    app=FastAPI()
    app.include_router(make_site_design_router(e,simulation=False))
    app.dependency_overrides[current_forest_principal]=lambda:Principal('user','org',Role.FOREST_FIELD)
    with TestClient(app) as denied:
        assert denied.post(ECO,json=payload).status_code==403
