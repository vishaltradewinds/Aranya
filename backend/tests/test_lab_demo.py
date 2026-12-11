import pytest
from contextlib import nullcontext
from app.mqtt_link import Binding, Bridge, make_transport
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool
from test_set_bound_telemetry import migrate
from app.lab_demo import seed_empty, demonstrate, USERS, ORG, UNIT, SET
from app.auth import Principal, issue_token
from app.device_provisioning import make_device_provision_router
from app.virtual_signed_intake import make_signed_router
from app.spatial_assessment import make_spatial_assessment_router
from app.wildfire_review import make_review_router
from app.forest_context import make_forest_router


@pytest.fixture
def empty():
    e=create_engine('sqlite://',poolclass=StaticPool,connect_args={'check_same_thread':False})
    @event.listens_for(e,'connect')
    def fk(db,_):db.execute('PRAGMA foreign_keys=ON')
    with e.begin() as c:
        c.execute(text('CREATE TABLE organizations(id TEXT PRIMARY KEY,name TEXT NOT NULL,org_type TEXT NOT NULL,created_at TIMESTAMP NOT NULL)'))
        c.execute(text('CREATE TABLE users(id TEXT PRIMARY KEY,organization_id TEXT NOT NULL REFERENCES organizations(id),name TEXT NOT NULL,role TEXT NOT NULL,active BOOLEAN NOT NULL,created_at TIMESTAMP NOT NULL)'))
        c.execute(text('CREATE TABLE forest_units(organization_id TEXT,id TEXT,name TEXT NOT NULL,kind TEXT NOT NULL,active BOOLEAN NOT NULL,PRIMARY KEY(organization_id,id))'))
        c.execute(text('CREATE TABLE forest_context_grants(organization_id TEXT,unit_id TEXT,user_id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,unit_id,user_id))'))
    for name in ('0003_wildfire_observation','0004_virtual_device_telemetry','0005_wildfire_review','0006_deployment_dossier','0007_dossier_review','0008_asu_sets','0009_set_device_binding','0010_device_provisioning','0011_device_reception','0012_synthetic_spatial','0013_evidence_guards'):migrate(e,name)
    yield e
    e.dispose()


@pytest.mark.parametrize("via_bridge",[False,True])
def test_seed_and_complete_demo(empty,via_bridge):
    with empty.begin() as c:
        seed_empty(c)
        assert c.execute(text('SELECT count(*) FROM virtual_device_keys')).scalar_one()==0
    app=FastAPI();app.include_router(make_forest_router(empty))
    for factory in (make_device_provision_router,make_signed_router,make_spatial_assessment_router,make_review_router):app.include_router(factory(empty,simulation=True))
    tokens={u:issue_token(Principal(u,ORG,r)) for u,r in USERS.items()}
    with TestClient(app) as client:
        def request(user,path,body=None):
            r=client.request('GET' if body is None else 'POST',path,json=body,headers={'Authorization':'Bearer '+tokens[user]})
            return r.status_code,r.json()
        def transport(keys,req):
            bindings=[Binding(ORG,UNIT,"field",SET,k.key_id,d,k.private_key.public_key().public_bytes_raw().hex()) for d,k in keys.items()]
            bridge=Bridge(bindings,lambda b,path,packet:req("field",path,packet))
            def exchange(b,raw):
                topic,receipt=bridge.receive(b.request_topic,raw)
                return topic,receipt,False
            return nullcontext(make_transport(bindings,exchange))
        assert demonstrate(request,transport=transport if via_bridge else None)=={'synthetic':True,'devices':3,'receipts':6,'replayed':5,'measurements':4,'reviews':3,'physical_activation_authorized':False}
    with empty.connect() as c:assert c.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==6
    with pytest.raises(RuntimeError,match='empty'):
        with empty.begin() as c:seed_empty(c)


def test_seed_refuses_existing_identity(empty):
    with empty.begin() as c:c.execute(text("INSERT INTO organizations VALUES ('existing','Existing','FOREST_DEPARTMENT','2026-01-01')"))
    with pytest.raises(RuntimeError,match='empty'):
        with empty.begin() as c:seed_empty(c)
    with empty.connect() as c:assert c.execute(text('SELECT count(*) FROM organizations')).scalar_one()==1
