"""Synthetic opening only: independent review, separate grant, immutable receipt."""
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
from app.wildfire_incident import make_incident_router
from app.wildfire_review import make_review_router
from test_wildfire_review import db as review_db, headers, review

@pytest.fixture
def db(review_db):
    path=Path(__file__).resolve().parents[1]/'alembic/versions/0019_incident_opening.py'
    spec=importlib.util.spec_from_file_location('incident_migration',path)
    migration=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with review_db.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            migration.upgrade()
        c.execute(text("INSERT INTO forest_incident_grants VALUES ('a','beat','n',true),('a','beat','r',true)"))
    return review_db

def client(db,simulation=True):
    app=FastAPI()
    app.include_router(make_review_router(db,simulation=True))
    app.include_router(make_incident_router(db,simulation=simulation))
    return TestClient(app)

def opening(c,obs='candidate',unit='beat',user='n',org='a',role=Role.FOREST_SUPERVISOR,**kw):
    return c.post(f'/api/v1/wildfire/units/{unit}/observations/{obs}/open-synthetic-incident',
        headers=headers(user,org,role),json={'source_digest':'a'*64,'reason':'Synthetic exercise only'}|kw)

def count(db):
    with db.connect() as c:
        return c.execute(text('SELECT count(*) FROM wildfire_synthetic_incidents')).scalar_one()

def test_opening_requires_separate_supported_review(db):
    c=client(db)
    assert opening(c).status_code==404
    assert review(c).status_code==201
    assert opening(c,user='r').status_code==404
    result=opening(c)
    assert result.status_code==201,result.text
    body=result.json()
    assert result.headers['Cache-Control']=='no-store'
    assert body['opened_by']=='n' and body['observation_id']=='candidate'
    assert body['status']=='OPEN_SYNTHETIC' and body['simulated'] is True
    assert all(body[k] is False for k in ('operational_incident','response_authorized','physical_activation_authorized'))
    again=opening(c)
    assert again.status_code==200 and again.json()==body
    assert opening(c,reason='Changed').status_code==409
    assert count(db)==1

def test_dismissal_not_eligible(db):
    c=client(db)
    assert review(c,decision='DISMISSED').status_code==201
    assert opening(c).status_code==404
    assert count(db)==0

@pytest.mark.parametrize('kw,status',[
    (dict(source_digest='b'*64),409),(dict(unit='other'),404),
    (dict(org='b'),404),(dict(user='s',role=Role.FOREST_CONTROL_ROOM),403),
    (dict(user='f',role=Role.FOREST_FIELD),403),(dict(obs='missing'),404),
    (dict(operational_incident=True),422),(dict(reason=' '),422)])
def test_denied_openings(db,kw,status):
    c=client(db)
    assert review(c).status_code==201
    assert opening(c,**kw).status_code==status
    assert count(db)==0

@pytest.mark.parametrize('sql',[
    "UPDATE forest_incident_grants SET active=false WHERE user_id='n'",
    "UPDATE forest_context_grants SET active=false WHERE user_id='n'",
    "UPDATE users SET active=false WHERE id='n'",
    "UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'"])
def test_revocation_denies_replay(db,sql):
    c=client(db)
    assert review(c).status_code==201
    assert opening(c).status_code==201
    with db.begin() as conn:
        conn.execute(text(sql))
    assert opening(c).status_code==404
    assert count(db)==1

def test_immutable_and_scope_bound(db):
    c=client(db)
    assert review(c).status_code==201
    assert opening(c).status_code==201
    for sql in ("UPDATE wildfire_synthetic_incidents SET reason='changed'",
                "DELETE FROM wildfire_synthetic_incidents"):
        with pytest.raises(IntegrityError),db.begin() as conn:
            conn.execute(text(sql))
    assert count(db)==1

def test_disabled_and_anonymous(db):
    c=client(db,False)
    assert opening(c).status_code==403
    assert c.post('/api/v1/wildfire/units/beat/observations/candidate/open-synthetic-incident',
        json={'source_digest':'a'*64,'reason':'Synthetic'}).status_code==401
    assert count(db)==0
