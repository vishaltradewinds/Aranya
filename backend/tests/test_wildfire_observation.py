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


def history(c, *, user='u', org='a', role=Role.FOREST_FIELD, unit='beat'):
    return c.get(f'/api/v1/wildfire/units/{unit}/observations',
                 headers={'Authorization':'Bearer '+issue_token(Principal(user,org,role))})


def test_own_history_is_scoped_and_no_store(db):
    c=client(db)
    own=submit(c).json()
    other=submit(c,user='w',org='b').json()
    result=history(c)
    assert result.status_code==200 and result.headers['Cache-Control']=='no-store'
    body=result.json()
    assert body['unit_id']=='beat' and body['simulated'] is True
    assert body['operational_incident'] is False and body['has_more'] is False
    assert [row['id'] for row in body['items']]==[own['id']]
    assert body['items'][0]['payload_sha256']==own['payload_sha256']
    assert body['items'][0]['note']=='Synthetic only'
    assert [row['id'] for row in history(c,user='w',org='b').json()['items']]==[other['id']]


def test_history_excludes_signed_frames(db):
    c=client(db)
    assert submit(c).status_code==201
    with db.begin() as conn:
        conn.execute(text("UPDATE wildfire_observations SET client_event_id='signed:fixture'"))
    assert history(c).json()['items']==[]


@pytest.mark.parametrize('sql', ["UPDATE forest_observation_grants SET active=false WHERE user_id='u'",
                                  "UPDATE forest_context_grants SET active=false WHERE user_id='u'",
                                  "UPDATE users SET active=false WHERE id='u'",
                                  "UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'"])
def test_history_revocation(db,sql):
    c=client(db)
    assert submit(c).status_code==201
    with db.begin() as conn:
        conn.execute(text(sql))
    assert history(c).status_code==404


def test_history_denials(db):
    c=client(db)
    assert c.get('/api/v1/wildfire/units/beat/observations').status_code==401
    assert history(c,unit='root').status_code==404
    assert history(c,org='b').status_code==404
    assert history(c,role=Role.FOREST_IT).status_code==403
    assert history(client(db,False)).status_code==403


def test_history_bounded(db):
    c=client(db)
    for i in range(101):
        assert submit(c,client_event_id=f'event-{i}').status_code==201
    body=history(c).json()
    assert len(body['items'])==100 and body['has_more'] is True
    assert len({row['id'] for row in body['items']})==100


def test_draft_scope_bound_to_authenticated_history(db):
    from hashlib import sha256
    import json
    c=client(db)
    first=history(c).json()
    scope=first['draft_scope_sha256']
    expected={'contract':'ARANYA-OBSERVATION-DRAFT-SCOPE/1','organization_id':'a',
              'unit_id':'beat','actor_id':'u','role':'FOREST_FIELD'}
    assert scope==sha256(json.dumps(expected,sort_keys=True,separators=(',',':'),
                                    ensure_ascii=True).encode('ascii')).hexdigest()
    assert history(c).json()['draft_scope_sha256']==scope
    assert history(c,user='w',org='b').json()['draft_scope_sha256']!=scope
    assert count(db)==0
    with db.begin() as conn:
        conn.execute(text("UPDATE forest_observation_grants SET active=false WHERE user_id='u'"))
    assert history(c).status_code==404
