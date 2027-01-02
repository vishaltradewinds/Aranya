"""Adversarial control-boundary tests for the synthetic forest dual-session review.

These tests exercise the pure reference contract only. They do not provision
accounts, mutate grants, issue tokens for real users, or authorise execution.
"""
from dataclasses import replace
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.auth import Role
from app.forest_identity_dual_session import review
from app.forest_identity_lifecycle import Action, Approval, Delegation, Proof, Request, Target
from app.managed_identity_token import CurrentIdentity, AUDIENCES, trust_snapshot

ISSUER = "https://forest-dual-control.example.test"
BINDING = "a" * 64


def build_case():
    now = int(time.time())
    key = Ed25519PrivateKey.generate()
    trust = trust_snapshot(ISSUER, "forest", {
        "fixture": key.public_key().public_bytes_raw().hex()
    })

    def token(user_id, epoch=1, **overrides):
        claims = dict(
            sub=user_id, org="synthetic-org", role=Role.FOREST_HEADQUARTERS.value,
            domain="forest", epoch=epoch, iat=now, exp=now + 120,
            iss=ISSUER, aud=AUDIENCES["forest"],
        )
        return jwt.encode(claims | overrides, key, algorithm="EdDSA",
                          headers={"kid": "fixture"})

    accounts = {
        "requester": CurrentIdentity("requester", "synthetic-org",
                                     Role.FOREST_HEADQUARTERS, "forest", 1, True),
        "approver": CurrentIdentity("approver", "synthetic-org",
                                    Role.FOREST_HEADQUARTERS, "forest", 4, True),
    }

    def resolve(user_id, organization_id, domain):
        return accounts.get(user_id)

    request = Request(
        "synthetic-request", "synthetic-org", "synthetic-target",
        Role.FOREST_FIELD, "requester", "authority-request",
        Action.ENROLL, None, BINDING, now - 20, now + 100,
    )
    initiator = Delegation(
        "requester", "synthetic-org", Role.FOREST_HEADQUARTERS,
        "authority-request", Action.ENROLL, Role.FOREST_FIELD,
        "REQUEST", now - 60, now + 180, True, True, "FOREST_DEPARTMENT",
    )
    approver = replace(
        initiator, actor_id="approver", authority_id="authority-approve",
        function="APPROVE",
    )
    approval = Approval("approver", "authority-approve", request.digest(), now - 10)
    target = Target("synthetic-target", "synthetic-org", "FOREST_DEPARTMENT",
                    Role.FOREST_FIELD, False, None, None)
    proof = Proof("synthetic-target", "synthetic-org", BINDING,
                  now - 30, now + 180, False)
    args = dict(
        request=request, approval=approval, initiator=initiator, approver=approver,
        target=target, proof=proof,
        initiator_token=token("requester"), approver_token=token("approver", 4),
        trust=trust, resolve_current=resolve, synthetic=True,
    )
    return args, accounts, token


def test_review_requires_explicit_synthetic_scope():
    args, _, _ = build_case()
    args["synthetic"] = False
    with pytest.raises(ValueError):
        review(**args)


def test_review_rejects_same_session_for_both_people():
    args, _, _ = build_case()
    args["approver_token"] = args["initiator_token"]
    with pytest.raises(ValueError):
        review(**args)


def test_review_rejects_target_as_approver():
    args, _, token = build_case()
    args["approval"] = replace(args["approval"], approver_id="synthetic-target")
    args["approver_token"] = token("requester")
    args["resolve_current"] = lambda user_id, org, domain: (
        CurrentIdentity("synthetic-target", org, Role.FOREST_HEADQUARTERS,
                        "forest", 1, True) if user_id == "synthetic-target" else
        CurrentIdentity("requester", org, Role.FOREST_HEADQUARTERS,
                        "forest", 1, True)
    )
    with pytest.raises(ValueError):
        review(**args)


def test_review_rechecks_requester_identity_after_second_session_lookup():
    args, accounts, _ = build_case()
    calls = {"requester": 0}

    def changing_resolver(user_id, organization_id, domain):
        if user_id == "requester":
            calls[user_id] += 1
            if calls[user_id] == 2:
                return replace(accounts[user_id], epoch=2)
        return accounts.get(user_id)

    args["resolve_current"] = changing_resolver
    with pytest.raises(ValueError):
        review(**args)
    assert calls["requester"] == 2


def test_review_rejects_expired_approver_session():
    args, _, token = build_case()
    now = int(time.time())
    args["approver_token"] = token(
        "approver", 4, iat=now - 120, exp=now - 1
    )
    with pytest.raises((ValueError, jwt.InvalidTokenError)):
        review(**args)


def test_review_receipt_never_claims_persisted_approval_or_execution():
    args, _, _ = build_case()
    result = review(**args)
    assert result["dual_current_sessions_reviewed"] is True
    assert result["persisted_approval_authenticated"] is False
    assert result["transaction_bound"] is False
    assert result["execution_authorized"] is False
    assert result["production_authorized"] is False
