"""Independent synthetic recovery declaration with immutable closure linkage."""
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
from app.wildfire_recovery import make_recovery_router
from test_wildfire_review import db as review_db,headers
from test_wildfire_incident import db as incident_db
from test_wildfire_response import db as response_db
from test_wildfire_execution import db as execution_db
from test_wildfire_closure import db as closure_db,completed,close

@pytest.fixture
def db(closure_db):
    path=Path(__file__).resolve().parents[1]/'alembic/versions/0023_recovery_assessment.py'
    spec=importlib.util.spec_from_file_location('recovery_migration',path)
    migration=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with closure_db.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            migration.upgrade()
        c.execute(text("INSERT INTO users VALUES ('science','a','FOREST_SCIENCE',true),('science2','a','FOREST_SCIENCE',true)"))
        c.execute(text("INSERT INTO forest_context_grants VALUES ('a','beat','science',true),('a','beat','science2',true)"))
        c.execute(text("INSERT INTO forest_recovery_grants VALUES ('a','beat','science',true),('a','beat','science2',true),('a','beat','r',true)"))
    return closure_db

def client(db,simulation=True):
    app=FastAPI()
    for factory in (make_review_router,make_incident_router,make_response_router,make_closure_router):
        app.include_router(factory(db,simulation=True))
    app.include_router(make_recovery_router(db,simulation=simulation))
    return TestClient(app)

def assess(c,digest,obs='candidate',unit='beat',user='science',org='a',role=Role.FOREST_SCIENCE,**kw):
    return c.post(f'/api/v1/wildfire/units/{unit}/incidents/{obs}/assess-synthetic-recovery',
        headers=headers(user,org,role),json=dict(execution_digest=digest,
        assessment_kind='BASELINE_REQUIRED',note='Synthetic baseline planning only')|kw)

def closed(c):
    digest=completed(c)
    assert close(c,digest).status_code==201
    return digest

def count(db):
    with db.connect() as c:
        return c.execute(text('SELECT count(*) FROM wildfire_synthetic_recovery')).scalar_one()

def test_assessment_and_exact_replay(db):
    c=client(db)
    assert assess(c,'a'*64).status_code==404
    digest=closed(c)
    result=assess(c,digest)
    assert result.status_code==201,result.text
    assert result.headers['Cache-Control']=='no-store'
    body=result.json()
    assert body['status']=='RECOVERY_ASSESSMENT_DECLARED_SYNTHETIC'
    assert body['assessed_by']=='science' and body['closed_by']=='r'
    assert body['execution_digest']==digest and len(body['assessment_digest'])==64
    assert body['simulated'] is True and all(body[k] is False for k in
        ('recovery_verified','ecological_outcome_verified','actual_fire_extinguished',
         'operational_incident','response_authorized','physical_activation_authorized'))
    again=assess(c,digest)
    assert again.status_code==200 and again.json()==body
    assert assess(c,digest,note='changed').status_code==409
    assert assess(c,digest,user='science2').status_code==409
    assert count(db)==1

@pytest.mark.parametrize('kw,status',[
    (dict(user='r',role=Role.FOREST_SUPERVISOR),403),
    (dict(user='r'),404),(dict(user='f'),404),
    (dict(org='b'),404),(dict(unit='other'),404),(dict(obs='missing'),404),
    (dict(assessment_kind='RECOVERED'),422),(dict(note=' '),422),
    (dict(ecological_outcome_verified=True),422)])
def test_denials(db,kw,status):
    c=client(db)
    digest=closed(c)
    assert assess(c,digest,**kw).status_code==status
    assert count(db)==0

def test_wrong_digest(db):
    c=client(db)
    closed(c)
    assert assess(c,'0'*64).status_code==409
    assert count(db)==0

@pytest.mark.parametrize('sql',[
    "UPDATE forest_recovery_grants SET active=false WHERE user_id='science'",
    "UPDATE forest_context_grants SET active=false WHERE user_id='science'",
    "UPDATE users SET active=false WHERE id='science'",
    "UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'"])
def test_revocation(db,sql):
    c=client(db)
    digest=closed(c)
    assert assess(c,digest).status_code==201
    with db.begin() as conn: conn.execute(text(sql))
    assert assess(c,digest).status_code==404
    assert count(db)==1

def test_closer_role_change_does_not_permit_self_assessment(db):
    c=client(db)
    digest=closed(c)
    with db.begin() as conn:
        conn.execute(text("UPDATE users SET role='FOREST_SCIENCE' WHERE id='r'"))
    assert assess(c,digest,user='r').status_code==404
    assert count(db)==0

def test_immutable(db):
    c=client(db)
    assert assess(c,closed(c)).status_code==201
    for sql in ("UPDATE wildfire_synthetic_recovery SET note='changed'",
                "DELETE FROM wildfire_synthetic_recovery"):
        with pytest.raises(IntegrityError),db.begin() as conn:
            conn.execute(text(sql))
    assert count(db)==1

def test_disabled_and_anonymous(db):
    c=client(db,False)
    assert assess(c,'a'*64).status_code==403
    assert c.post('/api/v1/wildfire/units/beat/incidents/candidate/assess-synthetic-recovery',
        json=dict(execution_digest='a'*64,assessment_kind='BASELINE_REQUIRED',note='test')).status_code==401
    assert count(db)==0
