"""Separate response grant, active assignee and immutable synthetic assignment."""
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
from test_wildfire_review import db as review_db,headers,review
from test_wildfire_incident import db as incident_db,opening

@pytest.fixture
def db(incident_db):
    path=Path(__file__).resolve().parents[1]/'alembic/versions/0020_response_assignment.py'
    spec=importlib.util.spec_from_file_location('response_migration',path)
    migration=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with incident_db.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            migration.upgrade()
        c.execute(text("INSERT INTO forest_context_grants VALUES ('a','beat','f',true)"))
        c.execute(text("INSERT INTO forest_response_grants VALUES ('a','beat','s',true)"))
    return incident_db

def client(db,simulation=True):
    app=FastAPI()
    app.include_router(make_review_router(db,simulation=True))
    app.include_router(make_incident_router(db,simulation=True))
    app.include_router(make_response_router(db,simulation=simulation))
    return TestClient(app)

def assign(c,obs='candidate',unit='beat',user='s',org='a',role=Role.FOREST_CONTROL_ROOM,**kw):
    return c.post(f'/api/v1/wildfire/units/{unit}/incidents/{obs}/assign-synthetic-response',
        headers=headers(user,org,role),json=dict(source_digest='a'*64,assigned_to='f',
        assignment_kind='SYNTHETIC_FIELD_CHECK',reason='Synthetic exercise')|kw)

def opened(c):
    assert review(c).status_code==201
    assert opening(c).status_code==201

def count(db):
    with db.connect() as c:
        return c.execute(text('SELECT count(*) FROM wildfire_synthetic_responses')).scalar_one()

def test_assignment_and_exact_replay(db):
    c=client(db)
    assert assign(c).status_code==404
    opened(c)
    result=assign(c)
    assert result.status_code==201,result.text
    body=result.json()
    assert result.headers['Cache-Control']=='no-store'
    assert body['status']=='ASSIGNED_SYNTHETIC' and body['assigned_to']=='f'
    assert body['assigned_by']=='s' and body['source_digest']=='a'*64
    assert body['simulated'] is True and all(body[k] is False for k in
        ('operational_incident','response_authorized','physical_activation_authorized'))
    again=assign(c)
    assert again.status_code==200 and again.json()==body
    assert assign(c,reason='changed').status_code==409
    assert assign(c,assignment_kind='SYNTHETIC_RESOURCE_REVIEW').status_code==409
    assert count(db)==1

@pytest.mark.parametrize('kw,status',[
    (dict(user='n',role=Role.FOREST_SUPERVISOR),404),
    (dict(user='r',role=Role.FOREST_SUPERVISOR),404),
    (dict(user='f',role=Role.FOREST_FIELD),403),
    (dict(user='b',org='b',role=Role.FOREST_SUPERVISOR),404),
    (dict(unit='other'),404),(dict(obs='missing'),404),
    (dict(source_digest='b'*64),409),(dict(assigned_to='s'),404),
    (dict(assigned_to='b'),404),(dict(assigned_to='r'),404),
    (dict(assigned_to='unknown'),404),(dict(assignment_kind='DISPATCH'),422),
    (dict(response_authorized=True),422),(dict(reason=' '),422)])
def test_assignment_denials(db,kw,status):
    c=client(db)
    opened(c)
    assert assign(c,**kw).status_code==status
    assert count(db)==0

@pytest.mark.parametrize('sql',[
    "UPDATE forest_response_grants SET active=false WHERE user_id='s'",
    "UPDATE forest_context_grants SET active=false WHERE user_id='s'",
    "UPDATE users SET active=false WHERE id='s'",
    "UPDATE forest_context_grants SET active=false WHERE user_id='f'",
    "UPDATE users SET active=false WHERE id='f'",
    "UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'"])
def test_revocation_denies_replay(db,sql):
    c=client(db)
    opened(c)
    assert assign(c).status_code==201
    with db.begin() as conn: conn.execute(text(sql))
    assert assign(c).status_code==404
    assert count(db)==1

def test_immutable(db):
    c=client(db)
    opened(c)
    assert assign(c).status_code==201
    for sql in ("UPDATE wildfire_synthetic_responses SET reason='changed'",
                "DELETE FROM wildfire_synthetic_responses"):
        with pytest.raises(IntegrityError),db.begin() as conn:
            conn.execute(text(sql))
    assert count(db)==1

def test_disabled_and_anonymous(db):
    c=client(db,False)
    assert assign(c).status_code==403
    assert c.post('/api/v1/wildfire/units/beat/incidents/candidate/assign-synthetic-response',
        json=dict(source_digest='a'*64,assigned_to='f',assignment_kind='SYNTHETIC_FIELD_CHECK',reason='test')).status_code==401
    assert count(db)==0
