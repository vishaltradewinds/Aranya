import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.auth import Principal, Role, issue_token
from app.wildfire_observation import make_observation_router
from test_forest_context import engine as base_engine


@pytest.fixture
def db(base_engine):
    path = Path(__file__).resolve().parents[1] / 'alembic/versions/0003_wildfire_observation.py'
    spec = importlib.util.spec_from_file_location('obs_migration', path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    with base_engine.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            m.upgrade()
        c.execute(text("INSERT INTO forest_observation_grants VALUES ('a','beat','u',true),('b','beat','w',true)"))
    return base_engine


def client(db, simulation=True):
    app = FastAPI()
    app.include_router(make_observation_router(db, simulation=simulation))
    return TestClient(app)


def submit(c, *, user='u', org='a', role=Role.FOREST_FIELD, unit='beat', **changes):
    p = {'client_event_id':'event-1','kind':'SMOKE','observed_at':'2026-12-02T18:00:00Z','simulated':True,'note':'Synthetic only'} | changes
    return c.post(f'/api/v1/wildfire/units/{unit}/observations', json=p, headers={'Authorization':'Bearer '+issue_token(Principal(user,org,role))})


def count(db):
    with db.connect() as c:
        return c.execute(text('SELECT count(*) FROM wildfire_observations')).scalar_one()


def test_create_and_replay(db):
    c = client(db)
    a = submit(c)
    assert a.status_code == 201, a.text
    assert a.json()['status'] == 'OBSERVATION_ONLY' and a.json()['simulated'] is True
    b = submit(c, observed_at='2026-12-02T23:30:00+05:30')
    assert b.status_code == 200 and b.json() == a.json()
    assert count(db) == 1


def test_conflict(db):
    c = client(db)
    assert submit(c).status_code == 201
    assert submit(c, note='changed').status_code == 409
    assert count(db) == 1


def test_tenant_event_ids_independent(db):
    c = client(db)
    a = submit(c)
    b = submit(c,user='w',org='b')
    assert a.status_code == b.status_code == 201 and a.json()['id'] != b.json()['id']
    assert count(db) == 2


@pytest.mark.parametrize('changes', [dict(user='v'),dict(org='b'),dict(unit='root'),dict(role=Role.FOREST_SUPERVISOR),dict(user='w'),dict(user='x',org='c')])
def test_scope_denied(db, changes):
    assert submit(client(db), **changes).status_code == 404
    assert count(db) == 0


@pytest.mark.parametrize('role', [Role.ADMIN,Role.FOREST_IT,Role.FOREST_HEADQUARTERS,Role.FOREST_SCIENCE])
def test_role_denied(db, role):
    assert submit(client(db), role=role).status_code == 403
    assert count(db) == 0


@pytest.mark.parametrize('changes', [dict(simulated=False),dict(kind='CONFIRMED'),dict(observed_at='2026-12-02T18:00:00'),dict(note='x'*1001),dict(organization_id='b'),dict(client_event_id='bad space')])
def test_payload_denied(db, changes):
    assert submit(client(db), **changes).status_code == 422
    assert count(db) == 0


@pytest.mark.parametrize('sql', ["UPDATE forest_observation_grants SET active=false WHERE user_id='u'", "UPDATE forest_context_grants SET active=false WHERE user_id='u'", "UPDATE users SET active=false WHERE id='u'", "UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'"])
def test_revocation_blocks_replay(db, sql):
    c = client(db)
    assert submit(c).status_code == 201
    with db.begin() as conn:
        conn.execute(text(sql))
    assert submit(c).status_code == 404
    assert count(db) == 1


def test_disabled(db):
    assert submit(client(db, False)).status_code == 403
    assert count(db) == 0


def test_no_auth(db):
    c = client(db)
    assert c.post('/api/v1/wildfire/units/beat/observations',json={'client_event_id':'x','kind':'SMOKE','observed_at':'2026-12-02T18:00:00Z','simulated':True}).status_code == 401
    assert count(db) == 0
