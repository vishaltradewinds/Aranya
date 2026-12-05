"""Exercise the actual dossier router with injected identities and current grants."""
import os
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool
os.environ.setdefault('ARANYA_JWT_SECRET', 'synthetic-rbac-test-key-0123456789')
from app.auth import Principal, Role, current_forest_principal
from app.deployment_dossier import make_dossier_router

BASE = '/api/v1/forest/units/beat/dossiers'
PAYLOAD = dict(request_key='one', virtual_site='VIRTUAL-DEMO', purpose='Synthetic', virtual_sets=1)


@pytest.fixture
def lab():
    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    with engine.begin() as c:
        for sql in (
            'CREATE TABLE organizations(id TEXT PRIMARY KEY, org_type TEXT)',
            'CREATE TABLE users(id TEXT PRIMARY KEY, organization_id TEXT, role TEXT, active BOOLEAN)',
            'CREATE TABLE forest_units(organization_id TEXT, id TEXT, active BOOLEAN)',
            'CREATE TABLE forest_context_grants(organization_id TEXT, unit_id TEXT, user_id TEXT, active BOOLEAN)',
            'CREATE TABLE forest_dossier_grants(organization_id TEXT, unit_id TEXT, user_id TEXT, active BOOLEAN)',
            'CREATE TABLE forest_deployment_dossiers(organization_id TEXT, unit_id TEXT, id TEXT, submitted_by TEXT, request_key TEXT, payload TEXT, digest TEXT, created_at TEXT, review_requested_at TEXT, UNIQUE(organization_id,unit_id,submitted_by,request_key))',
            "INSERT INTO organizations VALUES ('org','FOREST_DEPARTMENT')",
            "INSERT INTO users VALUES ('user','org','FOREST_FIELD',true)",
            "INSERT INTO forest_units VALUES ('org','beat',true)",
            "INSERT INTO forest_context_grants VALUES ('org','beat','user',true)",
            "INSERT INTO forest_dossier_grants VALUES ('org','beat','user',true)",
        ): c.execute(text(sql))
    app = FastAPI()
    app.include_router(make_dossier_router(engine, simulation=True))
    def identity(role, org='org'):
        app.dependency_overrides[current_forest_principal] = lambda: Principal('user', org, role)
    identity(Role.FOREST_FIELD)
    with TestClient(app) as client:
        yield engine, client, identity
    engine.dispose()


@pytest.mark.parametrize('role',[Role.FOREST_IT, Role.FOREST_SCIENCE, Role.FOREST_HEADQUARTERS])
def test_role_cannot_be_overridden_by_direct_grant(lab, role):
    engine, client, identity = lab
    d = client.post(BASE, json=PAYLOAD).json()
    with engine.begin() as c:
        c.execute(text('UPDATE users SET role=:role'), {'role': role.value})
    identity(role)
    assert client.get(BASE).status_code == 403
    assert client.post(BASE, json=PAYLOAD).status_code == 403
    assert client.post(BASE+'/'+d['id']+'/request-review', json={'digest':d['digest']}).status_code == 403


def test_allowed_role_and_revoked_grant(lab):
    engine, client, _ = lab
    d = client.post(BASE, json=PAYLOAD)
    assert d.status_code == 201 and d.json()['physical_activation_authorized'] is False
    with engine.begin() as c:
        c.execute(text('UPDATE forest_dossier_grants SET active=false'))
    assert client.get(BASE).status_code == 404
    assert client.post(BASE, json=PAYLOAD).status_code == 404


def test_stale_role(lab):
    engine, client, _ = lab
    with engine.begin() as c:
        c.execute(text("UPDATE users SET role='FOREST_IT'"))
    assert client.get(BASE).status_code == 404


def test_wrong_unit_and_org(lab):
    _, client, identity = lab
    assert client.get(BASE.replace('/beat/', '/other/')).status_code == 404
    identity(Role.FOREST_FIELD, 'other')
    assert client.get(BASE).status_code == 404
