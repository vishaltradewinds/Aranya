import os

import pytest
from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient

os.environ.setdefault("ARANYA_JWT_SECRET", "isolated-forest-domain-test-key-0123456789")
from app.auth import (FOREST_ROLES, Role, Principal, allowed, current_principal,
                      current_forest_principal, issue_token, require_permission)


@pytest.mark.parametrize("role", sorted(FOREST_ROLES, key=lambda r: r.value))
def test_forest_role_context_only(role):
    p = Principal("user", "org", role)
    assert allowed(p, "forest:context:read")
    for permission in ("lot:read", "journey:create", "work:update",
                       "transaction:settlement", "evidence:review", "network:read",
                       "forest:incident:confirm", "forest:admin", "*"):
        assert not allowed(p, permission)


@pytest.mark.parametrize("role", [r for r in Role if r not in FOREST_ROLES])
def test_legacy_roles_cannot_access_forest(role):
    p = Principal("user", "org", role)
    assert not allowed(p, "forest:context:read")
    assert not allowed(p, "forest:incident:confirm")


@pytest.fixture
def client():
    app = FastAPI()

    @app.get("/legacy")
    def legacy(p=Depends(current_principal)):
        return {"role": p.role.value}

    @app.get("/legacy/work")
    def work(p: Principal=require_permission("work:create")):
        return {"role": p.role.value}

    @app.get("/forest")
    def forest(p=Depends(current_forest_principal)):
        return {"role": p.role.value}

    return TestClient(app)


@pytest.mark.parametrize("role", list(Role))
def test_http_domain_separation(client, role):
    h = {"Authorization": "Bearer " + issue_token(Principal("user", "org", role))}
    assert client.get("/forest", headers=h).status_code == (200 if role in FOREST_ROLES else 403)
    assert client.get("/legacy", headers=h).status_code == (403 if role in FOREST_ROLES else 200)
    assert client.get("/legacy/work", headers=h).status_code == (403 if role in FOREST_ROLES else 200)


@pytest.mark.parametrize("path", ["/legacy", "/legacy/work", "/forest"])
def test_unauthenticated(client, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_legacy_permissions_preserved():
    p = Principal("user", "org", Role.PRODUCER)
    assert allowed(p, "work:create") and allowed(p, "transaction:settlement")
    assert not allowed(p, "evidence:review")
    assert allowed(Principal("admin", "org", Role.ADMIN), "lot:read")
