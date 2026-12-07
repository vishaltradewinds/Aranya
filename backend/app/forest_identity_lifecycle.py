"""Proposed synthetic forest enrollment/revocation policy, never an executor.

Snapshots must eventually come from independently authorized, locked canonical
storage. This pure reference contract neither authenticates the snapshots nor
provisions an account, changes grants, issues a token, or confers statutory power.
"""
from dataclasses import dataclass, asdict
from hashlib import sha256
from enum import Enum
import json
import re

from .auth import Role, FOREST_ROLES

MAX_EPOCH = 2147483647
MAX_REQUEST_AGE = 900
HEX = re.compile(r"[0-9a-f]{64}")


class Action(str, Enum):
    ENROLL = "ENROLL"
    REVOKE = "REVOKE"
    REACTIVATE = "REACTIVATE"


@dataclass(frozen=True)
class Request:
    request_id: str
    organization_id: str
    target_id: str
    target_role: Role
    initiator_id: str
    initiator_authority_id: str
    action: Action
    expected_epoch: int | None
    binding_sha256: str
    created_at: int
    expires_at: int

    def digest(self):
        value = {"contract": "ARANYA-FOREST-IDENTITY-LIFECYCLE/1", **asdict(self)}
        return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                 ensure_ascii=True).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Delegation:
    actor_id: str
    organization_id: str
    role: Role
    authority_id: str
    action: Action
    target_role: Role
    function: str
    valid_from: int
    valid_until: int
    active: bool
    actor_active: bool
    organization_type: str


@dataclass(frozen=True)
class Approval:
    approver_id: str
    authority_id: str
    request_digest: str
    approved_at: int


@dataclass(frozen=True)
class Target:
    user_id: str
    organization_id: str
    organization_type: str
    role: Role
    active: bool
    epoch: int | None
    binding_sha256: str | None


@dataclass(frozen=True)
class Proof:
    user_id: str
    organization_id: str
    binding_sha256: str
    verified_at: int
    valid_until: int
    revoked: bool


def require(ok):
    if not ok:
        raise ValueError("Forest identity lifecycle denied")


def valid_id(v):
    return isinstance(v, str) and 1 <= len(v) <= 40 and v.strip() == v and v.isascii() and all(c.isalnum() or c in "_-." for c in v)


def valid_digest(v):
    return isinstance(v, str) and HEX.fullmatch(v) is not None


def instant(v):
    return type(v) is int and 0 <= v <= 253402300799


def plan(request, approval, initiator, approver, target, proof, *, now, synthetic=False):
    require(synthetic is True)
    require(isinstance(request, Request) and isinstance(approval, Approval)
            and isinstance(initiator, Delegation) and isinstance(approver, Delegation)
            and isinstance(target, Target))
    require(isinstance(request.action, Action) and isinstance(request.target_role, Role)
            and request.target_role in FOREST_ROLES)
    require(all(valid_id(v) for v in (request.request_id, request.organization_id,
            request.target_id, request.initiator_id, request.initiator_authority_id,
            approval.approver_id, approval.authority_id)))
    require(len({request.target_id, request.initiator_id, approval.approver_id}) == 3
            and request.initiator_authority_id != approval.authority_id)
    require(all(instant(v) for v in (now, request.created_at, request.expires_at, approval.approved_at)))
    require(request.created_at <= approval.approved_at <= now < request.expires_at
            and 0 < request.expires_at-request.created_at <= MAX_REQUEST_AGE)
    require(valid_digest(request.binding_sha256))
    require(request.expected_epoch is None or (type(request.expected_epoch) is int
            and 0 <= request.expected_epoch < MAX_EPOCH))
    require(valid_digest(approval.request_digest) and approval.request_digest == request.digest())
    for authority, actor_id, authority_id, function, acted_at in (
            (initiator,request.initiator_id,request.initiator_authority_id,"REQUEST",request.created_at),
            (approver,approval.approver_id,approval.authority_id,"APPROVE",approval.approved_at)):
        # HQ is a conservative fictional role restriction, not a statutory delegation.
        require(authority.actor_id == actor_id and authority.authority_id == authority_id
                and authority.organization_id == request.organization_id
                and authority.organization_type == "FOREST_DEPARTMENT"
                and authority.role is Role.FOREST_HEADQUARTERS
                and authority.active is True and authority.actor_active is True
                and authority.action is request.action and authority.target_role is request.target_role
                and authority.function == function
                and instant(authority.valid_from) and instant(authority.valid_until)
                and authority.valid_from <= acted_at <= now < authority.valid_until)
    require(target.user_id == request.target_id and target.organization_id == request.organization_id
            and target.organization_type == "FOREST_DEPARTMENT" and target.role is request.target_role
            and type(target.active) is bool)
    require(target.epoch is None or (type(target.epoch) is int and 0 <= target.epoch <= MAX_EPOCH))
    require(target.epoch == request.expected_epoch)
    if request.action is Action.ENROLL:
        require(target.active is False and target.epoch is None and target.binding_sha256 is None)
        next_epoch = 0
    else:
        require(type(target.epoch) is int and target.epoch < MAX_EPOCH
                and target.binding_sha256 == request.binding_sha256)
        require(target.active is (request.action is Action.REVOKE))
        next_epoch = target.epoch + 1
    if request.action is not Action.REVOKE:
        require(isinstance(proof, Proof) and proof.user_id == target.user_id
                and proof.organization_id == target.organization_id
                and proof.binding_sha256 == request.binding_sha256 and proof.revoked is False
                and instant(proof.verified_at) and instant(proof.valid_until)
                and proof.verified_at <= now < proof.valid_until)
    # Revocation must not depend on a currently valid enrollment proof.
    return dict(contract="ARANYA-FOREST-IDENTITY-PLAN/1",request_digest=request.digest(),
                target_id=target.user_id,organization_id=target.organization_id,
                role=target.role.value,expected_epoch=target.epoch,next_epoch=next_epoch,
                active=request.action is not Action.REVOKE,binding_sha256=request.binding_sha256,
                invalidate_prior_sessions=True,simulated=True,execution_authorized=False,
                statutory_authority_verified=False,grants_changed=False,token_issued=False)
