"""Policy-only acceptance; no claims about database execution."""
from dataclasses import replace
import pytest
from app.commercial_identity_lifecycle import (
    Action, Request, Approval, AuthoritySnapshot, TargetSnapshot, validate,
)


def fixture():
    request = Request("r", "org", "target", "a", Action.REVOKE, 3, 200, "authority")
    approval = Approval("b", request.digest())
    a = AuthoritySnapshot("a", "org", True, "ADMIN", "COMMERCIAL", True, "authority")
    b = replace(a, actor_id="b")
    target = TargetSnapshot("target", "org", "COMMERCIAL", "PRODUCER", True, 3)
    return request, approval, a, b, target


def test_revoke_plan():
    plan = validate(*fixture(), now=100)
    assert plan["active"] is False
    assert plan["next_version"] == 4
    assert plan["session_invalidation_required"] is True
    assert plan["execution_authorized"] is False


def test_activate_plan():
    r, _, a, b, t = fixture()
    r = replace(r, action=Action.ACTIVATE)
    assert validate(r, Approval("b", r.digest()), a, b, replace(t, active=False), now=100)["active"] is True


@pytest.mark.parametrize("index,changes", [
    (0, {"expires_at": 100}),
    (0, {"authority_ref": "changed"}),
    (0, {"expected_version": 4}),
    (0, {"action": "TRANSFER"}),
    (1, {"approver_id": "a"}),
    (1, {"approver_id": "target"}),
    (1, {"request_digest": "forged"}),
    (2, {"active": False}),
    (2, {"explicitly_authorized": False}),
    (2, {"role": "PRODUCER"}),
    (2, {"authority_ref": "other"}),
    (3, {"active": False}),
    (3, {"explicitly_authorized": False}),
    (3, {"organization_id": "other"}),
    (3, {"domain": "FOREST"}),
    (3, {"actor_id": "other"}),
    (4, {"actor_id": "other"}),
    (4, {"organization_id": "other"}),
    (4, {"domain": "FOREST"}),
    (4, {"role": "ADMIN"}),
    (4, {"role": "GOVERNMENT"}),
    (4, {"version": 4}),
    (4, {"active": False}),
])
def test_denied(index, changes):
    args = list(fixture())
    args[index] = replace(args[index], **changes)
    with pytest.raises(ValueError, match="Lifecycle authority denied"):
        validate(*args, now=100)
