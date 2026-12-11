import importlib.util
import os
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

os.environ.setdefault("ARANYA_JWT_SECRET", "isolated-forest-context-test-key-0123456789")
from app.auth import Principal, Role, issue_token
from app.forest_context import make_forest_router


@pytest.fixture
def engine():
    db = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(db, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    path = Path(__file__).resolve().parents[1] / "alembic/versions/0002_forest_context.py"
    spec = importlib.util.spec_from_file_location("forest_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with db.begin() as c:
        c.execute(text("CREATE TABLE organizations (id VARCHAR(40) PRIMARY KEY, org_type VARCHAR(80) NOT NULL)"))
        c.execute(text("CREATE TABLE users (id VARCHAR(40) PRIMARY KEY, organization_id VARCHAR(40) REFERENCES organizations(id), role VARCHAR(50) NOT NULL, active BOOLEAN NOT NULL)"))
        with Operations.context(MigrationContext.configure(c)):
            migration.upgrade()
        c.execute(text("INSERT INTO organizations VALUES ('a','FOREST_DEPARTMENT'),('b','FOREST_DEPARTMENT'),('c','COMMERCIAL')"))
        c.execute(text("INSERT INTO users VALUES ('u','a','FOREST_FIELD',true),('v','a','FOREST_FIELD',true),('w','b','FOREST_FIELD',true),('x','c','FOREST_FIELD',true)"))
        c.execute(text("INSERT INTO forest_units (organization_id,id,parent_id,name,kind,active) VALUES ('a','root',NULL,'Root','STATE',true),('a','beat','root','Beat A','BEAT',true),('b','beat',NULL,'Beat B','BEAT',true),('c','beat',NULL,'Commercial','BEAT',true)"))
        c.execute(text("INSERT INTO forest_context_grants VALUES ('a','beat','u',true),('b','beat','w',true),('c','beat','x',true)"))
    yield db
    db.dispose()


@pytest.fixture
def client(engine):
    app = FastAPI()
    app.include_router(make_forest_router(engine))
    with TestClient(app) as c:
        yield c


def read(client, user="u", org="a", role=Role.FOREST_FIELD, unit="beat"):
    token = issue_token(Principal(user, org, role))
    return client.get(f"/api/v1/forest/units/{unit}/context", headers={"Authorization": "Bearer " + token})


def test_direct_grant(client):
    assert read(client).json() == {"id": "beat", "name": "Beat A", "kind": "BEAT"}
    assert read(client, "w", "b").json()["name"] == "Beat B"


@pytest.mark.parametrize("user,org,role,unit", [
    ("v", "a", Role.FOREST_FIELD, "beat"),
    ("u", "b", Role.FOREST_FIELD, "beat"),
    ("w", "a", Role.FOREST_FIELD, "beat"),
    ("u", "a", Role.FOREST_SUPERVISOR, "beat"),
    ("u", "a", Role.FOREST_FIELD, "root"),
    ("u", "a", Role.FOREST_FIELD, "missing"),
    ("x", "c", Role.FOREST_FIELD, "beat"),
    ("absent", "a", Role.FOREST_FIELD, "beat"),
])
def test_denied_context(client, user, org, role, unit):
    assert read(client, user, org, role, unit).status_code == 404


@pytest.mark.parametrize("role", [Role.ADMIN, Role.PRODUCER, Role.GOVERNMENT])
def test_legacy_domain_denied(client, role):
    assert read(client, role=role).status_code == 403


def test_missing_token(client):
    assert client.get("/api/v1/forest/units/beat/context").status_code == 401


@pytest.mark.parametrize("sql", [
    "UPDATE users SET active=false WHERE id='u'",
    "UPDATE users SET role='FOREST_IT' WHERE id='u'",
    "UPDATE users SET organization_id='b' WHERE id='u'",
    "UPDATE forest_units SET active=false WHERE organization_id='a' AND id='beat'",
    "UPDATE forest_context_grants SET active=false WHERE organization_id='a' AND user_id='u'",
    "DELETE FROM forest_context_grants WHERE organization_id='a' AND user_id='u'",
])
def test_authority_changes_revalidated(client, engine, sql):
    assert read(client).status_code == 200
    with engine.begin() as c:
        c.execute(text(sql))
    assert read(client).status_code == 404


@pytest.mark.parametrize("sql", [
    "INSERT INTO forest_units (organization_id,id,parent_id,name,kind) VALUES ('b','bad','root','Bad','BEAT')",
    "INSERT INTO forest_units (organization_id,id,parent_id,name,kind) VALUES ('a','self','self','Bad','BEAT')",
    "INSERT INTO forest_context_grants (organization_id,unit_id,user_id) VALUES ('a','missing','u')",
])
def test_database_constraints(engine, sql):
    with pytest.raises(IntegrityError), engine.begin() as c:
        c.execute(text(sql))


def test_cross_org_grant_cannot_authorize(client, engine):
    with engine.begin() as c:
        c.execute(text("INSERT INTO forest_context_grants VALUES ('a','beat','w',true)"))
    assert read(client, "w", "a").status_code == 404


def test_default_grant_inactive(client, engine):
    with engine.begin() as c:
        c.execute(text("INSERT INTO forest_context_grants (organization_id,unit_id,user_id) VALUES ('a','beat','v')"))
    assert read(client, "v", "a").status_code == 404
