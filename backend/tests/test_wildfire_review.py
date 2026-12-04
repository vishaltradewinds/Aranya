import importlib.util
import os
from pathlib import Path
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool
os.environ.setdefault('ARANYA_JWT_SECRET', 'synthetic-review-test-key-0123456789')
from app.auth import Principal, Role, issue_token
from app.wildfire_review import make_review_router


@pytest.fixture
def db():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    @event.listens_for(engine, 'connect')
    def fk(conn, _):
        conn.execute('PRAGMA foreign_keys=ON')
    path = Path(__file__).resolve().parents[1] / 'alembic/versions/0005_wildfire_review.py'
    spec = importlib.util.spec_from_file_location('review_migration', path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    with engine.begin() as c:
        for sql in (
            'CREATE TABLE organizations (id VARCHAR(40) PRIMARY KEY, org_type VARCHAR(80))',
            'CREATE TABLE users (id VARCHAR(40) PRIMARY KEY, organization_id VARCHAR(40), role VARCHAR(50), active BOOLEAN)',
            'CREATE TABLE forest_units (organization_id VARCHAR(40), id VARCHAR(40), active BOOLEAN, PRIMARY KEY (organization_id,id))',
            'CREATE TABLE forest_context_grants (organization_id VARCHAR(40), unit_id VARCHAR(40), user_id VARCHAR(40), active BOOLEAN, PRIMARY KEY (organization_id,unit_id,user_id))',
            'CREATE TABLE wildfire_observations (id VARCHAR(36) PRIMARY KEY, organization_id VARCHAR(40), unit_id VARCHAR(40), submitted_by VARCHAR(40), kind VARCHAR(30), observed_at VARCHAR(40), payload_sha256 VARCHAR(64), simulated BOOLEAN, note VARCHAR(1000))',
            "INSERT INTO organizations VALUES ('a','FOREST_DEPARTMENT'),('b','FOREST_DEPARTMENT')",
            "INSERT INTO users VALUES ('r','a','FOREST_SUPERVISOR',true),('s','a','FOREST_CONTROL_ROOM',true),('f','a','FOREST_FIELD',true),('b','b','FOREST_SUPERVISOR',true),('n','a','FOREST_SUPERVISOR',true)",
            "INSERT INTO forest_units VALUES ('a','beat',true),('b','beat',true),('a','other',true)",
            "INSERT INTO forest_context_grants VALUES ('a','beat','r',true),('a','beat','s',true),('a','beat','n',true),('b','beat','b',true)",
            "INSERT INTO wildfire_observations VALUES ('candidate','a','beat','f','SMOKE','2026-01-01','aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',true,'Synthetic smoke'),('own','a','beat','r','HEAT','2026-01-01','own',true,'Own'),('other-org','b','beat','b','HEAT','2026-01-01','other',true,'Other'),('other-unit','a','other','f','FLAME','2026-01-01','unit',true,'Other unit'),('other-kind','a','beat','f','OTHER','2026-01-01','kind',true,'Other kind'),('live','a','beat','f','SMOKE','2026-01-01','live',false,'Live')",
        ):
            c.execute(text(sql))
        with Operations.context(MigrationContext.configure(c)):
            m.upgrade()
        c.execute(text("INSERT INTO forest_review_grants VALUES ('a','beat','r',true),('a','beat','s',true),('b','beat','b',true)"))
        c.execute(text("INSERT INTO forest_review_grants (organization_id,unit_id,user_id) VALUES ('a','beat','n')"))
    yield engine
    engine.dispose()


def client(db, simulation=True):
    app = FastAPI()
    app.include_router(make_review_router(db, simulation=simulation))
    return TestClient(app)


def headers(user='r', org='a', role=Role.FOREST_SUPERVISOR):
    return {'Authorization': 'Bearer '+issue_token(Principal(user,org,role))}


def review(c, obs='candidate', unit='beat', user='r', org='a', role=Role.FOREST_SUPERVISOR, **changes):
    return c.post(f'/api/v1/wildfire/units/{unit}/observations/{obs}/review',
                  json={'decision':'SIMULATED_FIRE_SUPPORTED','reason':'Synthetic evidence reviewed','source_digest':'a'*64} | changes,
                  headers=headers(user,org,role))


def queue(c, **kw):
    return c.get('/api/v1/wildfire/units/beat/review-queue', headers=headers(**kw))


def count(db):
    with db.connect() as c:
        return c.execute(text('SELECT count(*) FROM wildfire_review_decisions')).scalar_one()


def test_queue_review_and_replay(db):
    with client(db) as c:
        assert [x['id'] for x in queue(c).json()['items']] == ['candidate']
        r = review(c)
        assert r.status_code == 201, r.text
        assert r.json()['source_digest'] == 'a'*64 and r.json()['operational_incident'] is False
        assert review(c).json() == r.json()
        assert review(c).status_code == 200
        assert queue(c).json()['items'] == []
    assert count(db) == 1


def test_stale_digest_before_review(db):
    assert review(client(db), source_digest='b'*64).status_code == 409
    assert count(db) == 0


def test_dismissal(db):
    with client(db) as c:
        assert review(c, decision='DISMISSED').status_code == 201
        assert review(c).status_code == 409
    assert count(db) == 1


@pytest.mark.parametrize('obs',['own','other-org','other-unit','other-kind','live','missing'])
def test_source_denied(db,obs):
    assert review(client(db),obs=obs).status_code == 404
    assert count(db)==0


@pytest.mark.parametrize('kwargs,expected',[(dict(user='n'),404),(dict(org='b'),404),(dict(unit='other'),404),(dict(role=Role.FOREST_CONTROL_ROOM),404),(dict(role=Role.ADMIN),403),(dict(role=Role.FOREST_FIELD),403)])
def test_authority(db,kwargs,expected):
    assert review(client(db),**kwargs).status_code==expected
    assert count(db)==0


@pytest.mark.parametrize('sql',["UPDATE forest_review_grants SET active=false WHERE user_id='r'","UPDATE forest_context_grants SET active=false WHERE user_id='r'","UPDATE users SET active=false WHERE id='r'","UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'"])
def test_revocation(db,sql):
    with client(db) as c:
        assert review(c).status_code==201
        with db.begin() as conn: conn.execute(text(sql))
        assert review(c).status_code==404
        assert queue(c).status_code==404
    assert count(db)==1


def test_second_reviewer_conflict(db):
    with client(db) as c:
        assert review(c).status_code==201
        assert review(c,user='s',role=Role.FOREST_CONTROL_ROOM).status_code==409
    assert count(db)==1


def test_changed_source_conflict(db):
    with client(db) as c:
        assert review(c).status_code==201
        with db.begin() as conn: conn.execute(text("UPDATE wildfire_observations SET payload_sha256='changed' WHERE id='candidate'"))
        assert review(c).status_code==409
    assert count(db)==1


@pytest.mark.parametrize('changes',[dict(decision='CONFIRMED'),dict(reason=' '),dict(reason='x'*1001),dict(operational_incident=True)])
def test_payload(db,changes):
    assert review(client(db),**changes).status_code==422
    assert count(db)==0


def test_disabled_and_anonymous(db):
    assert review(client(db,False)).status_code==403
    assert client(db).get('/api/v1/wildfire/units/beat/review-queue').status_code==401
    assert count(db)==0


def candidates(c,unit='beat',**kw):
    return c.get(f'/api/v1/wildfire/units/{unit}/reviewed-candidates',headers=headers(**kw))


def test_supported_review_handoff(db):
    c=client(db)
    assert candidates(c).json()['items']==[]
    assert review(c).status_code==201
    response=candidates(c)
    assert response.status_code==200 and response.headers['Cache-Control']=='no-store'
    body=response.json()
    assert body['unit_id']=='beat' and body['simulated'] is True
    assert body['operational_incident'] is False and body['response_authorized'] is False
    assert body['has_more'] is False
    assert len(body['items'])==1
    item=body['items'][0]
    assert item['observation_id']=='candidate' and item['source_digest']=='a'*64
    assert item['status']=='REVIEWED_SYNTHETIC_CANDIDATE'
    assert candidates(c,user='s',role=Role.FOREST_CONTROL_ROOM).json()['items']==[]
    assert candidates(c,user='b',org='b').json()['items']==[]


def test_dismissed_excluded_from_handoff(db):
    c=client(db)
    assert review(c,decision='DISMISSED').status_code==201
    assert candidates(c).json()['items']==[]


def test_handoff_changed_source_fails_closed(db):
    c=client(db)
    assert review(c).status_code==201
    with db.begin() as conn:
        conn.execute(text("UPDATE wildfire_observations SET payload_sha256='changed' WHERE id='candidate'"))
    assert candidates(c).status_code==409


@pytest.mark.parametrize('sql',["UPDATE forest_review_grants SET active=false WHERE user_id='r'",
                                 "UPDATE forest_context_grants SET active=false WHERE user_id='r'",
                                 "UPDATE users SET active=false WHERE id='r'",
                                 "UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'"])
def test_handoff_revocation(db,sql):
    c=client(db)
    assert review(c).status_code==201
    with db.begin() as conn:
        conn.execute(text(sql))
    assert candidates(c).status_code==404


def test_handoff_denials(db):
    c=client(db)
    assert c.get('/api/v1/wildfire/units/beat/reviewed-candidates').status_code==401
    assert candidates(c,unit='other').status_code==404
    assert candidates(c,user='n').status_code==404
    assert candidates(c,role=Role.FOREST_FIELD).status_code==403
    assert candidates(client(db,False)).status_code==403
