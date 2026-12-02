import importlib
import time

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials


@pytest.fixture
def auth(monkeypatch):
    key = "isolated-test-signing-key-only-0123456789"
    monkeypatch.setenv("ARANYA_JWT_SECRET", key)
    module = importlib.import_module("app.auth")
    monkeypatch.setattr(module, "JWT_SECRET", key)
    return module


def claims():
    now = int(time.time())
    return {"sub": "user-test", "org": "org-test", "role": "PRODUCER", "iat": now - 5, "exp": now + 300}


def credential(auth, payload, key=None):
    token = jwt.encode(payload, key or auth.JWT_SECRET, algorithm="HS256")
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def reject(auth, value):
    with pytest.raises(HTTPException) as exc:
        auth.current_principal(value)
    assert exc.value.status_code == 401


def test_issued_token_roundtrip(auth):
    principal = auth.Principal("user-test", "org-test", auth.Role.PRODUCER)
    token = auth.issue_token(principal)
    assert auth.current_principal(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)) == principal


@pytest.mark.parametrize("name", ["sub", "org", "role", "iat", "exp"])
def test_missing_claim(auth, name):
    payload = claims()
    del payload[name]
    reject(auth, credential(auth, payload))


@pytest.mark.parametrize("name,value", [
    ("sub", ""), ("sub", 123), ("sub", " user-test"),
    ("org", ""), ("org", 123), ("org", ["org-test"]), ("org", "org-test "),
    ("role", "UNKNOWN"), ("role", None), ("role", ["PRODUCER"]),
    ("iat", None), ("iat", []), ("iat", True), ("iat", "123"),
    ("exp", None), ("exp", []), ("exp", True), ("exp", 9999999999.5),
])
def test_invalid_claim(auth, name, value):
    payload = claims()
    payload[name] = value
    reject(auth, credential(auth, payload))


def test_expired_token(auth):
    payload = claims()
    payload["iat"] -= 60
    payload["exp"] = payload["iat"] + 1
    reject(auth, credential(auth, payload))


def test_future_issued_token(auth):
    payload = claims()
    payload["iat"] = int(time.time()) + 60
    reject(auth, credential(auth, payload))


def test_inverted_lifetime(auth):
    payload = claims()
    payload["iat"] = payload["exp"] + 1
    reject(auth, credential(auth, payload))


def test_wrong_signature(auth):
    reject(auth, credential(auth, claims(), "different-isolated-signing-key-0123456789"))


def test_no_credentials(auth):
    reject(auth, None)


def test_role_permissions_unchanged(auth):
    principal = auth.current_principal(credential(auth, claims()))
    assert auth.allowed(principal, "lot:create")
    assert not auth.allowed(principal, "evidence:review")
