"""Virtual field-set to independent reviewer acceptance, isolated SQLite + actual JWT."""
import importlib.util
import os
from pathlib import Path
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

os.environ.setdefault('ARANYA_JWT_SECRET', 'synthetic-asu-integration-test-key-0123456789')
from app.auth import Principal, Role, issue_token
from app.virtual_edge import DEVICES, DeviceKey, ReceiptError, send_set
from app.virtual_signed_intake import make_signed_router
from app.wildfire_review import make_review_router
from app.deployment_dossier import make_dossier_router
from app.dossier_review import make_dossier_review_router

WILD = '/api/v1/wildfire/units/beat'
DOSSIERS = '/api/v1/forest/units/beat/dossiers'
REVIEWS = '/api/v1/forest/units/beat/dossier-review'


@pytest.fixture
def system():
    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread':False})
    @event.listens_for(engine,'connect')
    def foreign_keys(dbapi,_): dbapi.execute('PRAGMA foreign_keys=ON')
    keys = {d:DeviceKey(d,Ed25519PrivateKey.generate()) for d in DEVICES}
    with engine.begin() as c:
        for sql in (
            'CREATE TABLE organizations(id TEXT PRIMARY KEY,org_type TEXT)',
            'CREATE TABLE users(id TEXT PRIMARY KEY,organization_id TEXT,role TEXT,active BOOLEAN)',
            'CREATE TABLE forest_units(organization_id TEXT,id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,id))',
            'CREATE TABLE forest_context_grants(organization_id TEXT,unit_id TEXT,user_id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,unit_id,user_id))',
            "INSERT INTO organizations VALUES ('org','FOREST_DEPARTMENT')",
            "INSERT INTO users VALUES ('field','org','FOREST_FIELD',true),('reviewer','org','FOREST_SUPERVISOR',true)",
            "INSERT INTO forest_units VALUES ('org','beat',true)",
            "INSERT INTO forest_context_grants VALUES ('org','beat','field',true),('org','beat','reviewer',true)",
        ): c.execute(text(sql))
        root = Path(__file__).resolve().parents[1]/'alembic/versions'
        for name in ('0003_wildfire_observation','0004_virtual_device_telemetry','0005_wildfire_review','0006_deployment_dossier','0007_dossier_review'):
            spec=importlib.util.spec_from_file_location(name,root/(name+'.py'))
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            with Operations.context(MigrationContext.configure(c)): module.upgrade()
        for table,user in (('forest_observation_grants','field'),('forest_review_grants','reviewer'),('forest_dossier_grants','field'),('forest_dossier_review_grants','reviewer')):
            c.execute(text(f"INSERT INTO {table} VALUES ('org','beat',:user,true)"),{'user':user})
        for dev,key in keys.items():
            c.execute(text("INSERT INTO virtual_device_keys VALUES (:key,'org','beat','field',:dev,:pub,true)"),dict(key=key.key_id,dev=dev,pub=key.private_key.public_key().public_bytes_raw().hex()))
    app=FastAPI()
    for factory in (make_signed_router,make_review_router,make_dossier_router,make_dossier_review_router):
        app.include_router(factory(engine,simulation=True,legacy_fixture=True) if factory is make_signed_router else factory(engine,simulation=True))
    field={'Authorization':'Bearer '+issue_token(Principal('field','org',Role.FOREST_FIELD))}
    reviewer={'Authorization':'Bearer '+issue_token(Principal('reviewer','org',Role.FOREST_SUPERVISOR))}
    with TestClient(app) as client: yield engine,client,keys,field,reviewer
    engine.dispose()


def transmit(client,keys,headers):
    def send(path,packet):
        r=client.post(path,json=packet,headers=headers)
        return r.status_code,r.json()
    return send_set(run='asu-acceptance',organization='org',unit='beat',actor='field',keys=keys,send=send)


def test_full_virtual_journey(system):
    engine,c,keys,field,reviewer=system
    draft=c.post(DOSSIERS,headers=field,json={'request_key':'asu','virtual_site':'VIRTUAL-DEMO','purpose':'Synthetic wildfire bench','virtual_sets':1})
    assert draft.status_code==201,draft.text
    d=draft.json()
    assert c.post(DOSSIERS+'/'+d['id']+'/request-review',headers=field,json={'digest':d['digest']}).json()['review_requested']
    q=c.get(REVIEWS,headers=reviewer).json()['items'];assert [row['id'] for row in q]==[d['id']]
    review=c.post(REVIEWS+'/'+d['id'],headers=reviewer,json={'digest':d['digest'],'decision':'READY_FOR_SYNTHETIC_ASSESSMENT','reason':'Bench fixture only'})
    assert review.status_code==201 and not review.json()['physical_activation_authorized'] and review.json()['phase']=='DRAFT'
    first=transmit(c,keys,field);second=transmit(c,keys,field)
    assert [r['http_status'] for r in first['receipts']]==[201]*5
    assert [r['http_status'] for r in second['receipts']]==[200]*5
    observations={r['observation_id'] for r in first['receipts'] if r['observation_id']}
    assert len(observations)==3
    q=c.get(WILD+'/review-queue',headers=reviewer).json()['items']
    assert {r['id'] for r in q}==observations
    for row in q:
        result=c.post(WILD+'/observations/'+row['id']+'/review',headers=reviewer,json={'decision':'SIMULATED_FIRE_SUPPORTED','reason':'Injected scenario only','source_digest':row['payload_sha256']})
        assert result.status_code==201 and not result.json()['operational_incident']
    assert c.get(WILD+'/review-queue',headers=reviewer).json()['items']==[]
    assert c.get(REVIEWS,headers=reviewer).json()['items']==[]
    with engine.connect() as conn:
        for table,count in (('virtual_signed_events',5),('wildfire_observations',3),('wildfire_review_decisions',3),('forest_deployment_dossiers',1),('forest_dossier_reviews',1)):
            assert conn.execute(text(f'SELECT count(*) FROM {table}')).scalar_one()==count


def test_revocation_and_role_boundary(system):
    engine,c,keys,field,reviewer=system
    transmit(c,keys,field)
    assert c.get(WILD+'/review-queue',headers=field).status_code==403
    assert c.get(WILD+'/review-queue').status_code==401
    with engine.begin() as conn: conn.execute(text("UPDATE forest_observation_grants SET active=false WHERE user_id='field'"))
    with pytest.raises(ReceiptError): transmit(c,keys,field)
    with engine.connect() as conn: assert conn.execute(text('SELECT count(*) FROM virtual_signed_events')).scalar_one()==5
