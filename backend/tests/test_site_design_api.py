"""Preview reuses current dossier authority and never writes a dossier."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine,text
from sqlalchemy.pool import StaticPool
from app.auth import Principal,Role,current_forest_principal
from app.site_design_api import make_site_design_router
from test_site_design import inputs

BASE='/api/v1/forest/units/beat/site-design'

@pytest.fixture
def lab():
    e=create_engine('sqlite://',poolclass=StaticPool,connect_args={'check_same_thread':False})
    with e.begin() as c:
        for statement in (
            'CREATE TABLE organizations(id TEXT PRIMARY KEY, org_type TEXT)',
            'CREATE TABLE users(id TEXT PRIMARY KEY, organization_id TEXT, role TEXT, active BOOLEAN)',
            'CREATE TABLE forest_units(organization_id TEXT, id TEXT, active BOOLEAN)',
            'CREATE TABLE forest_context_grants(organization_id TEXT, unit_id TEXT, user_id TEXT, active BOOLEAN)',
            'CREATE TABLE forest_dossier_grants(organization_id TEXT, unit_id TEXT, user_id TEXT, active BOOLEAN)',
            "INSERT INTO organizations VALUES ('org','FOREST_DEPARTMENT')",
            "INSERT INTO users VALUES ('user','org','FOREST_FIELD',true)",
            "INSERT INTO forest_units VALUES ('org','beat',true)",
            "INSERT INTO forest_context_grants VALUES ('org','beat','user',true)",
            "INSERT INTO forest_dossier_grants VALUES ('org','beat','user',true)",
        ):
            c.execute(text(statement))
    app=FastAPI()
    app.include_router(make_site_design_router(e,simulation=True))
    def identity(role=Role.FOREST_FIELD,org='org'):
        app.dependency_overrides[current_forest_principal]=lambda:Principal('user',org,role)
    identity()
    with TestClient(app) as c:yield e,c,identity
    e.dispose()


def test_scoped_preview_and_digest(lab):
    _,c,_=lab
    r=c.post(BASE,json=inputs());assert r.status_code==200,r.text
    result=r.json()
    assert result['unit_id']=='beat' and result['persisted'] is False
    assert result['engineering_approval'] is False
    assert result['procurement_authorized_inr']==0
    assert result['physical_activation_authorized'] is False
    assert result['battery_rated_ah']==125
    assert r.headers['cache-control']=='no-store'
    assert c.post(BASE,json=inputs()).json()['input_sha256']==result['input_sha256']
    changed=inputs();changed['installation_inr']=600.0
    assert c.post(BASE,json=changed).json()['input_sha256']!=result['input_sha256']


@pytest.mark.parametrize('table',['forest_dossier_grants','forest_context_grants','forest_units','users'])
def test_current_grant_revocation(lab,table):
    e,c,_=lab
    assert c.post(BASE,json=inputs()).status_code==200
    with e.begin() as db:db.execute(text('UPDATE '+table+' SET active=false'))
    assert c.post(BASE,json=inputs()).status_code==404


def test_role_scope_and_forgery(lab):
    e,c,identity=lab
    assert c.post(BASE.replace('/beat/','/other/'),json=inputs()).status_code==404
    identity(org='other');assert c.post(BASE,json=inputs()).status_code==404
    identity(Role.FOREST_IT);assert c.post(BASE,json=inputs()).status_code==403
    identity()
    forged=inputs();forged['physical_activation_authorized']=True
    assert c.post(BASE,json=forged).status_code==422
    with e.begin() as db:db.execute(text("UPDATE users SET role='FOREST_IT'"))
    assert c.post(BASE,json=inputs()).status_code==404
