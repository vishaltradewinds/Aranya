import importlib.util
from pathlib import Path
from enum import Enum
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool
from sqlalchemy.exc import IntegrityError
from app.auth import Principal, current_forest_principal
from app.asu_sets import make_asu_sets_router

BASE='/api/v1/forest/units/beat/asu-sets'

class FixtureRole(str, Enum):
    FIELD='FOREST_FIELD'
    IT='FOREST_IT'
    ADMIN='ADMIN'

@pytest.fixture
def lab():
    e=create_engine('sqlite://',poolclass=StaticPool,connect_args={'check_same_thread':False})
    @event.listens_for(e,'connect')
    def fk(dbapi,_): dbapi.execute('PRAGMA foreign_keys=ON')
    with e.begin() as c:
        for sql in ('CREATE TABLE organizations(id TEXT PRIMARY KEY,org_type TEXT)',
            'CREATE TABLE users(id TEXT PRIMARY KEY,organization_id TEXT,role TEXT,active BOOLEAN)',
            'CREATE TABLE forest_units(organization_id TEXT,id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,id))',
            'CREATE TABLE forest_context_grants(organization_id TEXT,unit_id TEXT,user_id TEXT,active BOOLEAN,PRIMARY KEY(organization_id,unit_id,user_id))',
            "INSERT INTO organizations VALUES ('org','FOREST_DEPARTMENT'),('other','FOREST_DEPARTMENT')",
            "INSERT INTO users VALUES ('field','org','FOREST_FIELD',true),('other','other','FOREST_FIELD',true)",
            "INSERT INTO forest_units VALUES ('org','beat',true),('org','another',true),('other','beat',true)",
            "INSERT INTO forest_context_grants VALUES ('org','beat','field',true),('org','another','field',true),('other','beat','other',true)"):
            c.execute(text(sql))
        path=Path(__file__).resolve().parents[1]/'alembic/versions/0008_asu_sets.py'
        spec=importlib.util.spec_from_file_location('asu_migration',path)
        m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        with Operations.context(MigrationContext.configure(c)): m.upgrade()
        c.execute(text("INSERT INTO forest_asu_sets VALUES ('org','beat','a','Set A',true),('org','beat','b','Set B',true),('org','beat','c','Set C',true),('org','another','a','Other beat',true),('other','beat','a','Other org',true)"))
        c.execute(text("INSERT INTO forest_asu_set_grants VALUES ('org','beat','a','field',true),('org','beat','b','field',true),('other','beat','a','other',true)"))
    app=FastAPI();app.include_router(make_asu_sets_router(e,simulation=True))
    def identity(user='field',org='org',role=FixtureRole.FIELD):
        app.dependency_overrides[current_forest_principal]=lambda:Principal(user,org,role)
    identity()
    with TestClient(app) as client: yield e,client,identity
    e.dispose()


def test_two_sets_one_beat(lab):
    _,c,_=lab;r=c.get(BASE);assert r.status_code==200,r.text
    assert [x['id'] for x in r.json()['items']]==['a','b']
    assert r.json()['physical_activation_authorized'] is False

@pytest.mark.parametrize('table',['forest_asu_sets','forest_asu_set_grants','forest_context_grants','forest_units','users'])
def test_revocation(lab,table):
    e,c,_=lab
    with e.begin() as db: db.execute(text('UPDATE '+table+' SET active=false'))
    assert c.get(BASE).json()['items']==[]


def test_scope(lab):
    _,c,identity=lab
    assert c.get(BASE.replace('/beat/','/another/')).json()['items']==[]
    identity('other','other');assert c.get(BASE).json()['items']==[{'id':'a','label':'Other org'}]
    identity('field','other');assert c.get(BASE).json()['items']==[]

@pytest.mark.parametrize('role',[FixtureRole.IT,FixtureRole.ADMIN])
def test_role_denied(lab,role):
    e,c,identity=lab
    with e.begin() as db: db.execute(text('UPDATE users SET role=:role'),{'role':role.value})
    identity(role=role);assert c.get(BASE).status_code==403


def test_default_inactive_and_fk(lab):
    e,c,_=lab
    with e.begin() as db:
        db.execute(text("INSERT INTO forest_asu_set_grants(organization_id,unit_id,set_id,user_id) VALUES ('org','beat','c','field')"))
    assert [x['id'] for x in c.get(BASE).json()['items']]==['a','b']
    with pytest.raises(IntegrityError):
        with e.begin() as db: db.execute(text("INSERT INTO forest_asu_set_grants VALUES ('org','beat','missing','field',true)"))
