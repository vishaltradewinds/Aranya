"""Closure requires completed execution, independent supervisor and exact evidence."""
import importlib.util
from pathlib import Path
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.auth import Role
from app.wildfire_review import make_review_router
from app.wildfire_incident import make_incident_router
from app.wildfire_response import make_response_router
from app.wildfire_closure import make_closure_router
from test_wildfire_review import db as review_db,headers
from test_wildfire_incident import db as incident_db
from test_wildfire_response import db as response_db
from test_wildfire_execution import db as execution_db,assigned,execute

@pytest.fixture
def db(execution_db):
    path=Path(__file__).resolve().parents[1]/'alembic/versions/0022_incident_closure.py'
    spec=importlib.util.spec_from_file_location('closure_migration',path)
    migration=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with execution_db.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            migration.upgrade()
        c.execute(text("INSERT INTO forest_closure_grants VALUES ('a','beat','r',true),('a','beat','n',true),('a','beat','s',true)"))
    return execution_db

def client(db,simulation=True):
    app=FastAPI()
    app.include_router(make_review_router(db,simulation=True))
    app.include_router(make_incident_router(db,simulation=True))
    app.include_router(make_response_router(db,simulation=True))
    app.include_router(make_closure_router(db,simulation=simulation))
    return TestClient(app)

def close(c,digest,obs='candidate',unit='beat',user='r',org='a',role=Role.FOREST_SUPERVISOR,**kw):
    return c.post(f'/api/v1/wildfire/units/{unit}/incidents/{obs}/close-synthetic-incident',
        headers=headers(user,org,role),json=dict(execution_digest=digest,reason='Independent exercise assessment')|kw)

def completed(c,**kw):
    assigned(c)
    result=execute(c,**kw)
    assert result.status_code==201,result.text
    return result.json()['execution_digest']

def count(db):
    with db.connect() as c:
        return c.execute(text('SELECT count(*) FROM wildfire_synthetic_closures')).scalar_one()

def test_close_and_exact_replay(db):
    c=client(db)
    assert close(c,'a'*64).status_code==404
    digest=completed(c)
    result=close(c,digest)
    assert result.status_code==201,result.text
    assert result.headers['Cache-Control']=='no-store'
    body=result.json()
    assert body['status']=='CLOSED_SYNTHETIC' and body['closed_by']=='r'
    assert body['execution_digest']==digest and body['execution_digest_verified'] is True
    assert body['simulated'] is True and all(body[k] is False for k in
        ('operational_incident','response_authorized','physical_activation_authorized','actual_fire_extinguished','recovery_verified'))
    again=close(c,digest)
    assert again.status_code==200 and again.json()==body
    assert close(c,digest,reason='changed').status_code==409
    assert count(db)==1

def test_incomplete_execution_cannot_close(db):
    c=client(db)
    digest=completed(c,outcome='EXERCISE_UNABLE_TO_COMPLETE')
    assert close(c,digest).status_code==409
    assert count(db)==0

@pytest.mark.parametrize('kw,status',[
    (dict(user='n'),404),(dict(user='s',role=Role.FOREST_CONTROL_ROOM),403),
    (dict(user='f',role=Role.FOREST_FIELD),403),
    (dict(user='s'),404),(dict(user='f'),404),
    (dict(org='b'),404),(dict(unit='other'),404),(dict(obs='missing'),404),
    (dict(actual_fire_extinguished=True),422),(dict(reason=' '),422)])
def test_denials(db,kw,status):
    c=client(db)
    digest=completed(c)
    assert close(c,digest,**kw).status_code==status
    assert count(db)==0

def test_stale_digest(db):
    c=client(db)
    completed(c)
    assert close(c,'0'*64).status_code==409
    assert count(db)==0

@pytest.mark.parametrize('sql',[
    "UPDATE forest_closure_grants SET active=false WHERE user_id='r'",
    "UPDATE forest_context_grants SET active=false WHERE user_id='r'",
    "UPDATE users SET active=false WHERE id='r'",
    "UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'"])
def test_revocation_denies_replay(db,sql):
    c=client(db)
    digest=completed(c)
    assert close(c,digest).status_code==201
    with db.begin() as conn: conn.execute(text(sql))
    assert close(c,digest).status_code==404
    assert count(db)==1

def test_immutable(db):
    c=client(db)
    digest=completed(c)
    assert close(c,digest).status_code==201
    for sql in ("UPDATE wildfire_synthetic_closures SET reason='changed'",
                "DELETE FROM wildfire_synthetic_closures"):
        with pytest.raises(IntegrityError),db.begin() as conn:
            conn.execute(text(sql))
    assert count(db)==1

def test_disabled_and_anonymous(db):
    c=client(db,False)
    assert close(c,'a'*64).status_code==403
    assert c.post('/api/v1/wildfire/units/beat/incidents/candidate/close-synthetic-incident',
        json=dict(execution_digest='a'*64,reason='test')).status_code==401
    assert count(db)==0
