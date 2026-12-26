import hashlib
import importlib.util
from pathlib import Path
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine,event,text
from sqlalchemy.pool import StaticPool
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.auth import Principal,Role,current_forest_principal
from app.dossier_review import make_dossier_review_router

BASE='/api/v1/forest/units/beat/dossier-review'
BODY='{"virtual_site":"VIRTUAL-DEMO"}'
DIGEST=hashlib.sha256(BODY.encode()).hexdigest()
PAYLOAD={'digest':DIGEST,'decision':'READY_FOR_SYNTHETIC_ASSESSMENT','reason':'Synthetic check'}

@pytest.fixture
def lab():
    e=create_engine('sqlite://',poolclass=StaticPool,connect_args={'check_same_thread':False})
    @event.listens_for(e,'connect')
    def fk(dbapi,_): dbapi.execute('PRAGMA foreign_keys=ON')
    with e.begin() as c:
        for stmt in ["CREATE TABLE organizations(id TEXT PRIMARY KEY,org_type TEXT)","CREATE TABLE users(id TEXT PRIMARY KEY,organization_id TEXT,role TEXT,active BOOLEAN)","CREATE TABLE forest_units(organization_id TEXT,id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,id))","CREATE TABLE forest_context_grants(organization_id TEXT,unit_id TEXT,user_id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,unit_id,user_id))","CREATE TABLE forest_deployment_dossiers(organization_id TEXT,unit_id TEXT,id TEXT,submitted_by TEXT,payload TEXT,digest TEXT,created_at TEXT NOT NULL,review_requested_at TEXT,PRIMARY KEY(organization_id,unit_id,id))","INSERT INTO organizations VALUES ('org','FOREST_DEPARTMENT'),('other','FOREST_DEPARTMENT')","INSERT INTO users VALUES ('reviewer','org','FOREST_SUPERVISOR',true),('other','other','FOREST_SUPERVISOR',true)","INSERT INTO forest_units VALUES ('org','beat',true),('other','beat',true)","INSERT INTO forest_context_grants VALUES ('org','beat','reviewer',true),('other','beat','other',true)"]:
            c.execute(text(stmt))
        path=Path(__file__).resolve().parents[1]/'alembic/versions/0007_dossier_review.py'
        spec=importlib.util.spec_from_file_location('review_migration',path); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        with Operations.context(MigrationContext.configure(c)): m.upgrade()
        c.execute(text("INSERT INTO forest_dossier_review_grants VALUES ('org','beat','reviewer',true),('other','beat','other',true)"))
        for i,owner,requested in [('one','submitter','now'),('self','reviewer','now'),('draft','submitter',None)]:
            c.execute(text("INSERT INTO forest_deployment_dossiers VALUES ('org','beat',:i,:o,:b,:d,'2026-12-24T00:00:00Z',:r)"),dict(i=i,o=owner,b=BODY,d=DIGEST,r=requested))
    app=FastAPI();app.include_router(make_dossier_review_router(e,simulation=True))
    app.dependency_overrides[current_forest_principal]=lambda:Principal('reviewer','org',Role.FOREST_SUPERVISOR)
    yield e,app,TestClient(app)
    e.dispose()


def test_queue_decide_replay(lab):
    _,_,c=lab
    assert [r['id'] for r in c.get(BASE).json()['items']]==['one']
    r=c.post(BASE+'/one',json=PAYLOAD);assert r.status_code==201,r.text
    assert r.json()['phase']=='DRAFT' and not r.json()['physical_activation_authorized']
    again=c.post(BASE+'/one',json=PAYLOAD);assert again.status_code==200 and again.json()==r.json()
    assert c.get(BASE).json()['items']==[]
    assert c.post(BASE+'/one',json={**PAYLOAD,'reason':'Changed'}).status_code==409

@pytest.mark.parametrize('candidate',['self','draft','missing'])
def test_ineligible(lab,candidate):
    _,_,c=lab;assert c.post(BASE+'/'+candidate,json=PAYLOAD).status_code==404

@pytest.mark.parametrize('table',['forest_dossier_review_grants','forest_context_grants','forest_units','users'])
def test_revoked(lab,table):
    e,_,c=lab
    with e.begin() as db: db.execute(text('UPDATE '+table+' SET active=false'))
    assert c.get(BASE).status_code==404 and c.post(BASE+'/one',json=PAYLOAD).status_code==404


def test_cross_org(lab):
    _,app,c=lab;app.dependency_overrides[current_forest_principal]=lambda:Principal('other','other',Role.FOREST_SUPERVISOR)
    assert c.get(BASE).json()['items']==[] and c.post(BASE+'/one',json=PAYLOAD).status_code==404


def test_tampering(lab):
    e,_,c=lab;assert c.post(BASE+'/one',json={**PAYLOAD,'digest':'a'*64}).status_code==409
    with e.begin() as db: db.execute(text("UPDATE forest_deployment_dossiers SET payload='{}' WHERE id='one'"))
    assert c.get(BASE).status_code==409 and c.post(BASE+'/one',json=PAYLOAD).status_code==409


def test_invalid_and_disabled(lab):
    e,_,c=lab;assert c.post(BASE+'/one',json={**PAYLOAD,'decision':'APPROVED'}).status_code==422
    app=FastAPI();app.include_router(make_dossier_review_router(e,simulation=False));app.dependency_overrides[current_forest_principal]=lambda:Principal('reviewer','org',Role.FOREST_SUPERVISOR)
    assert TestClient(app).get(BASE).status_code==403


def test_reviewer_engineering_export_and_decision(lab):
    import json
    from app.design_snapshot import input_digest,snapshot,canonical
    from app.hierarchy_bom import SiteDesign
    from test_site_design import inputs
    e,_,c=lab
    design=SiteDesign.model_validate(inputs())
    doc=dict(organization='org',unit='beat',submitter='submitter',virtual_site=design.site_reference,
        purpose='Synthetic engineering',virtual_sets=1,engineering=snapshot(design,
        input_digest(design,'org','beat','submitter'),'org','beat','submitter'))
    raw=canonical(doc);digest=hashlib.sha256(raw.encode()).hexdigest()
    with e.begin() as db:
        db.execute(text("UPDATE forest_deployment_dossiers SET payload=:raw,digest=:digest WHERE id='one'"),dict(raw=raw,digest=digest))
    r=c.get(BASE+'/one/engineering-export')
    assert r.status_code==200,r.text
    assert r.json()['engineering']==doc['engineering']
    assert c.get(BASE+'/self/engineering-export').status_code==404
    assert c.get(BASE+'/draft/engineering-export').status_code==404
    doc['engineering']['result']['battery_rated_ah']=999
    raw=canonical(doc);changed=hashlib.sha256(raw.encode()).hexdigest()
    with e.begin() as db:
        db.execute(text("UPDATE forest_deployment_dossiers SET payload=:raw,digest=:digest WHERE id='one'"),dict(raw=raw,digest=changed))
    assert c.get(BASE+'/one/engineering-export').status_code==409
    assert c.post(BASE+'/one',json={**PAYLOAD,'digest':changed}).status_code==409
    with e.begin() as db:db.execute(text('UPDATE forest_dossier_review_grants SET active=false'))
    assert c.get(BASE+'/one/engineering-export').status_code==404


def test_independent_diagnostic_review_rejects_forged_snapshot(lab):
    from app.design_snapshot import input_digest,snapshot,canonical
    from app.hierarchy_bom import SiteDesign
    from app.oem_qualification import QualificationIn,qualification_snapshot
    from app.dossier_diagnostics import diagnostic_snapshot
    from test_deployment_dossier import diagnostic_payload
    e,_,c=lab
    payload=diagnostic_payload()
    design=SiteDesign.model_validate(payload['engineering_input'])
    declared=QualificationIn.model_validate(payload['qualification_input'])
    digest=input_digest(design,'org','beat','submitter')
    engineering=snapshot(design,digest,'org','beat','submitter')
    qualification=qualification_snapshot(design,declared,digest,canonical)
    diagnostics=diagnostic_snapshot(design,declared,qualification,[0])
    doc=dict(organization='org',unit='beat',submitter='submitter',virtual_site=design.site_reference,
        purpose='Synthetic diagnostics',virtual_sets=1,engineering=engineering,
        qualification=qualification,diagnostics=diagnostics)
    def replace():
        raw=canonical(doc);checksum=hashlib.sha256(raw.encode()).hexdigest()
        with e.begin() as db:
            db.execute(text("UPDATE forest_deployment_dossiers SET payload=:raw,digest=:digest WHERE id='one'"),
                dict(raw=raw,digest=checksum))
        return checksum
    replace()
    result=c.get(BASE+'/one/engineering-export')
    assert result.status_code==200 and result.json()['diagnostics']==diagnostics
    doc['diagnostics']['candidate_links'][0]['declared_firmware_verified']=True
    tampered=replace()
    assert c.get(BASE+'/one/engineering-export').status_code==409
    assert c.post(BASE+'/one',json={**PAYLOAD,'digest':tampered}).status_code==409
    doc['diagnostics']['candidate_links'][0]['declared_firmware_verified']=False
    valid=replace()
    result=c.post(BASE+'/one',json={**PAYLOAD,'digest':valid})
    assert result.status_code==201 and result.json()['physical_activation_authorized'] is False


@pytest.mark.parametrize('mutation',['completion','candidate','warranty','date','authority','evidence','quantity'])
def test_independent_lifecycle_review_rebuilds_candidate_plan(lab,mutation):
    from copy import deepcopy
    from app.design_snapshot import input_digest,snapshot,canonical
    from app.hierarchy_bom import SiteDesign
    from app.oem_qualification import QualificationIn,qualification_snapshot
    from app.asset_lifecycle import LifecycleIn,lifecycle_snapshot
    from test_deployment_dossier import lifecycle_payload
    e,_,c=lab
    payload=lifecycle_payload()
    design=SiteDesign.model_validate(payload['engineering_input'])
    declaration=QualificationIn.model_validate(payload['qualification_input'])
    digest=input_digest(design,'org','beat','submitter')
    engineering=snapshot(design,digest,'org','beat','submitter')
    qualification=qualification_snapshot(design,declaration,digest,canonical)
    lifecycle=lifecycle_snapshot(declaration,qualification,LifecycleIn.model_validate(payload['lifecycle_input']),canonical)
    doc=dict(organization='org',unit='beat',submitter='submitter',virtual_site=design.site_reference,
        purpose='Synthetic lifecycle review',virtual_sets=1,engineering=engineering,
        qualification=qualification,lifecycle=deepcopy(lifecycle))
    def persist():
        raw=canonical(doc);checksum=hashlib.sha256(raw.encode()).hexdigest()
        with e.begin() as db:
            db.execute(text("UPDATE forest_deployment_dossiers SET payload=:raw,digest=:digest WHERE id='one'"),dict(raw=raw,digest=checksum))
        return checksum
    valid=persist()
    assert c.get(BASE+'/one/engineering-export').json()['lifecycle']==lifecycle
    assert c.get(BASE+'/self/engineering-export').status_code==404
    changed=doc['lifecycle'];candidate=changed['candidate_plans'][0];task=candidate['tasks'][0]
    if mutation=='completion':task['completion_verified']=True
    elif mutation=='candidate':candidate['candidate_sha256']='f'*64
    elif mutation=='warranty':candidate['warranty_validity_verified']=True
    elif mutation=='date':task['days_from_planning_date']=999
    elif mutation=='authority':changed['physical_activation_authorized']=True
    elif mutation=='evidence':task['evidence_sha256']='f'*64
    else:candidate['declared_quantity']=999
    changed['lifecycle_sha256']=hashlib.sha256(canonical({k:v for k,v in changed.items() if k!='lifecycle_sha256'}).encode('ascii')).hexdigest()
    invalid=persist()
    assert invalid!=valid
    assert c.get(BASE+'/one/engineering-export').status_code==409
    assert c.post(BASE+'/one',json={**PAYLOAD,'digest':invalid}).status_code==409
    with e.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_dossier_reviews')).scalar_one()==0
    doc['lifecycle']=lifecycle
    assert persist()==valid
    response=c.post(BASE+'/one',json={**PAYLOAD,'digest':valid})
    assert response.status_code==201 and response.json()['phase']=='DRAFT'
    assert response.json()['physical_activation_authorized'] is False


@pytest.mark.parametrize('mutation',['identity','calibration','acceptance','evidence','coverage'])
def test_independent_commissioning_review_rebuilds_instance_declarations(lab,mutation):
    from copy import deepcopy
    from app.design_snapshot import input_digest,snapshot,canonical
    from app.hierarchy_bom import SiteDesign
    from app.oem_qualification import QualificationIn,qualification_snapshot
    from app.asset_commissioning import CommissioningIn,commissioning_snapshot
    from test_deployment_dossier import commissioning_payload
    e,_,c=lab
    p=commissioning_payload()
    design=SiteDesign.model_validate(p['engineering_input'])
    declared=QualificationIn.model_validate(p['qualification_input'])
    digest=input_digest(design,'org','beat','submitter')
    qualification=qualification_snapshot(design,declared,digest,canonical)
    commissioning=commissioning_snapshot(declared,qualification,CommissioningIn.model_validate(p['commissioning_input']),canonical)
    doc=dict(organization='org',unit='beat',submitter='submitter',virtual_site=design.site_reference,
        purpose='Synthetic equipment declaration review',virtual_sets=1,
        engineering=snapshot(design,digest,'org','beat','submitter'),qualification=qualification,
        commissioning=deepcopy(commissioning))
    def persist():
        raw=canonical(doc);checksum=hashlib.sha256(raw.encode()).hexdigest()
        with e.begin() as db:
            db.execute(text("UPDATE forest_deployment_dossiers SET payload=:raw,digest=:digest WHERE id='one'"),dict(raw=raw,digest=checksum))
        return checksum
    valid=persist()
    response=c.get(BASE+'/one/engineering-export')
    assert response.status_code==200 and response.json()['commissioning']==commissioning
    assert c.get(BASE+'/self/engineering-export').status_code==404
    changed=doc['commissioning'];asset=changed['assets'][0]
    if mutation=='identity':asset['physical_identity_verified']=True
    elif mutation=='calibration':asset['calibration_verified']=True
    elif mutation=='acceptance':asset['independent_acceptance_verified']=True
    elif mutation=='evidence':asset['checks'][0]['evidence_reference_sha256']='f'*64
    else:changed['coverage'][0]['declared_instances']=99
    changed['commissioning_sha256']=hashlib.sha256(canonical({k:v for k,v in changed.items() if k!='commissioning_sha256'}).encode('ascii')).hexdigest()
    invalid=persist()
    assert invalid!=valid
    assert c.get(BASE+'/one/engineering-export').status_code==409
    assert c.post(BASE+'/one',json={**PAYLOAD,'digest':invalid}).status_code==409
    with e.connect() as db:assert db.execute(text('SELECT count(*) FROM forest_dossier_reviews')).scalar_one()==0
    doc['commissioning']=commissioning
    assert persist()==valid
    result=c.post(BASE+'/one',json={**PAYLOAD,'digest':valid})
    assert result.status_code==201 and result.json()['phase']=='DRAFT'
    assert result.json()['physical_activation_authorized'] is False
