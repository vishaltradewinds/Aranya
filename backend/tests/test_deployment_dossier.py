from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool
import pytest
from app.auth import Principal, Role, current_forest_principal
from app.deployment_dossier import make_dossier_router

BASE='/api/v1/forest/units/beat/dossiers'
PAYLOAD=dict(request_key='one',virtual_site='VIRTUAL-DEMO',purpose='fire monitoring',virtual_sets=1)

@pytest.fixture
def lab():
    import importlib.util
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    path=root/'alembic/versions/0006_deployment_dossier.py'
    spec=importlib.util.spec_from_file_location('dossier_migration',path)
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    e=create_engine('sqlite://',poolclass=StaticPool,connect_args={'check_same_thread':False})
    @event.listens_for(e,'connect')
    def fk(dbapi, _):
        dbapi.execute('PRAGMA foreign_keys=ON')
    with e.begin() as c:
        for stmt in ["CREATE TABLE organizations(id TEXT PRIMARY KEY,org_type TEXT)",
          "CREATE TABLE users(id TEXT PRIMARY KEY,organization_id TEXT,role TEXT,active BOOLEAN)",
          "CREATE TABLE forest_units(organization_id TEXT,id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,id))",
          "CREATE TABLE forest_context_grants(organization_id TEXT,unit_id TEXT,user_id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,unit_id,user_id))",
          "INSERT INTO organizations VALUES ('org','FOREST_DEPARTMENT'),('other','FOREST_DEPARTMENT')",
          "INSERT INTO users VALUES ('alice','org','FOREST_FIELD',true),('bob','org','FOREST_FIELD',true),('eve','other','FOREST_FIELD',true)",
          "INSERT INTO forest_units VALUES ('org','beat',true),('other','beat',true)",
          "INSERT INTO forest_context_grants VALUES ('org','beat','alice',true),('org','beat','bob',true),('other','beat','eve',true)"]:
            c.execute(text(stmt))
        with Operations.context(MigrationContext.configure(c)):
            m.upgrade()
        c.execute(text("INSERT INTO forest_dossier_grants VALUES ('org','beat','alice',true),('org','beat','bob',true),('other','beat','eve',true)"))
    app=FastAPI(); app.include_router(make_dossier_router(e,simulation=True))
    app.dependency_overrides[current_forest_principal]=lambda:Principal('alice','org',Role.FOREST_FIELD)
    yield e,app,TestClient(app)
    e.dispose()


def create(c):
    r=c.post(BASE,json=PAYLOAD); assert r.status_code==201,r.text
    return r.json()


def test_create_list_and_review(lab):
    _,_,c=lab; d=create(c)
    assert d['phase']=='DRAFT' and not d['physical_activation_authorized']
    assert c.get(BASE).json()['items']==[d]
    url=BASE+'/'+d['id']+'/request-review'
    r=c.post(url,json={'digest':d['digest']}); assert r.status_code==200,r.text
    assert r.json()['review_requested'] and r.json()['phase']=='DRAFT'
    assert not r.json()['physical_activation_authorized']
    assert c.post(url,json={'digest':d['digest']}).json()==r.json()


def test_replay_conflict(lab):
    _,_,c=lab; d=create(c)
    r=c.post(BASE,json=PAYLOAD); assert r.status_code==200 and r.json()==d
    assert c.post(BASE,json={**PAYLOAD,'virtual_sets':2}).status_code==409

@pytest.mark.parametrize('user,org',[('bob','org'),('eve','other')])
def test_scope(lab,user,org):
    _,app,c=lab; d=create(c)
    app.dependency_overrides[current_forest_principal]=lambda:Principal(user,org,Role.FOREST_FIELD)
    assert c.get(BASE).json()['items']==[]
    assert c.post(BASE+'/'+d['id']+'/request-review',json={'digest':d['digest']}).status_code==404

@pytest.mark.parametrize('table',['forest_dossier_grants','forest_context_grants','users','forest_units'])
def test_revocation(lab,table):
    e,_,c=lab; d=create(c)
    with e.begin() as db: db.execute(text('UPDATE '+table+' SET active=false'))
    assert c.get(BASE).status_code==404
    assert c.post(BASE+'/'+d['id']+'/request-review',json={'digest':d['digest']}).status_code==404


def test_digest_and_tampering(lab):
    e,_,c=lab; d=create(c); url=BASE+'/'+d['id']+'/request-review'
    assert c.post(url,json={'digest':'a'*64}).status_code==409
    with e.begin() as db: db.execute(text("UPDATE forest_deployment_dossiers SET payload='{}'"))
    assert c.get(BASE).status_code==409
    assert c.post(url,json={'digest':d['digest']}).status_code==409

@pytest.mark.parametrize('extra',[{'virtual_site':'REAL'},{'virtual_sets':True},{'phase':'APPROVED_FOR_DEFINED_WORK'},{'organization':'other'}])
def test_validation(lab,extra):
    _,_,c=lab; assert c.post(BASE,json={**PAYLOAD,**extra}).status_code==422


def test_disabled(lab):
    e,_,_=lab; app=FastAPI(); app.include_router(make_dossier_router(e,simulation=False))
    app.dependency_overrides[current_forest_principal]=lambda:Principal('alice','org',Role.FOREST_FIELD)
    assert TestClient(app).post(BASE,json=PAYLOAD).status_code==403
