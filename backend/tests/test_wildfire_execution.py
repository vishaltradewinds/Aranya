"""Synthetic response execution declarations: assigned actor, digest and replay."""
import importlib.util
from pathlib import Path
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.auth import Role
from test_wildfire_response import db as response_db,client,opened,assign
from test_wildfire_review import db as review_db,headers
from test_wildfire_incident import db as incident_db

@pytest.fixture
def db(response_db):
    path=Path(__file__).resolve().parents[1]/'alembic/versions/0021_response_execution.py'
    spec=importlib.util.spec_from_file_location('execution_migration',path)
    migration=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with response_db.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            migration.upgrade()
    return response_db

def execute(c,obs='candidate',unit='beat',user='f',org='a',role=Role.FOREST_FIELD,**kw):
    return c.post(f'/api/v1/wildfire/units/{unit}/incidents/{obs}/record-synthetic-execution',
        headers=headers(user,org,role),json=dict(source_digest='a'*64,
        outcome='EXERCISE_COMPLETED',note='Synthetic declaration')|kw)

def assigned(c):
    opened(c)
    assert assign(c).status_code==201

def count(db):
    with db.connect() as c:
        return c.execute(text('SELECT count(*) FROM wildfire_synthetic_executions')).scalar_one()

def test_execution_and_exact_replay(db):
    c=client(db)
    assert execute(c).status_code==404
    opened(c)
    assert execute(c).status_code==404
    assert assign(c).status_code==201
    result=execute(c)
    assert result.status_code==201,result.text
    body=result.json()
    assert result.headers['Cache-Control']=='no-store'
    assert body['status']=='EXECUTION_DECLARED_SYNTHETIC' and body['executed_by']=='f'
    assert body['simulated'] is True and len(body['execution_digest'])==64
    assert all(body[k] is False for k in ('independently_verified','closure_authorized',
        'operational_incident','response_authorized','physical_activation_authorized'))
    again=execute(c)
    assert again.status_code==200 and again.json()==body
    assert execute(c,note='changed').status_code==409
    assert execute(c,outcome='EXERCISE_UNABLE_TO_COMPLETE').status_code==409
    assert count(db)==1

@pytest.mark.parametrize('kw,status',[
    (dict(user='s',role=Role.FOREST_CONTROL_ROOM),403),
    (dict(user='r',role=Role.FOREST_SUPERVISOR),403),
    (dict(user='s'),404),(dict(user='r'),404),
    (dict(org='b'),404),(dict(unit='other'),404),
    (dict(obs='missing'),404),(dict(source_digest='b'*64),409),
    (dict(outcome='ACTUAL_FIRE_EXTINGUISHED'),422),
    (dict(closure_authorized=True),422),(dict(note=' '),422)])
def test_execution_denials(db,kw,status):
    c=client(db)
    assigned(c)
    assert execute(c,**kw).status_code==status
    assert count(db)==0

@pytest.mark.parametrize('sql',[
    "UPDATE forest_context_grants SET active=false WHERE user_id='f'",
    "UPDATE users SET active=false WHERE id='f'",
    "UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'"])
def test_revocation_denies_replay(db,sql):
    c=client(db)
    assigned(c)
    assert execute(c).status_code==201
    with db.begin() as conn: conn.execute(text(sql))
    assert execute(c).status_code==404
    assert count(db)==1

def test_unable_to_complete_is_not_verified(db):
    c=client(db)
    assigned(c)
    result=execute(c,outcome='EXERCISE_UNABLE_TO_COMPLETE')
    assert result.status_code==201
    assert result.json()['closure_authorized'] is False
    assert result.json()['independently_verified'] is False

def test_immutable(db):
    c=client(db)
    assigned(c)
    assert execute(c).status_code==201
    for sql in ("UPDATE wildfire_synthetic_executions SET note='changed'",
                "DELETE FROM wildfire_synthetic_executions"):
        with pytest.raises(IntegrityError),db.begin() as conn:
            conn.execute(text(sql))
    assert count(db)==1

def test_disabled_and_anonymous(db):
    c=client(db,False)
    assert execute(c).status_code==403
    assert c.post('/api/v1/wildfire/units/beat/incidents/candidate/record-synthetic-execution',
        json=dict(source_digest='a'*64,outcome='EXERCISE_COMPLETED',note='test')).status_code==401
    assert count(db)==0
