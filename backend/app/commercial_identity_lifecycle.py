"""Pure, fail-closed commercial lifecycle policy; not an execution authority.

No route, credential issuer, database mutation or grant is installed here.
Callers must obtain trusted snapshots under transaction locks before use.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from enum import Enum


class Action(str, Enum):
    REVOKE = "REVOKE"
    ACTIVATE = "ACTIVATE"


@dataclass(frozen=True)
class Request:
    request_id: str
    organization_id: str
    target_id: str
    initiator_id: str
    action: Action
    expected_version: int
    expires_at: int
    authority_ref: str

    def digest(self):
        return sha256(json.dumps({
            "schema": "aranya.identity.lifecycle.v1",
            "request_id": self.request_id,
            "organization_id": self.organization_id,
            "target_id": self.target_id,
            "initiator_id": self.initiator_id,
            "action": self.action.value,
            "expected_version": self.expected_version,
            "expires_at": self.expires_at,
            "authority_ref": self.authority_ref,
        }, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


@dataclass(frozen=True)
class AuthoritySnapshot:
    actor_id: str
    organization_id: str
    active: bool
    role: str
    domain: str
    explicitly_authorized: bool
    authority_ref: str


@dataclass(frozen=True)
class TargetSnapshot:
    actor_id: str
    organization_id: str
    domain: str
    role: str
    active: bool
    version: int


@dataclass(frozen=True)
class Approval:
    approver_id: str
    request_digest: str


def validate(request, approval, initiator, approver, target, *, now):
    """Return a bounded transition plan, never perform the transition."""
    def require(condition):
        if not condition:
            raise ValueError("Lifecycle authority denied")

    require(isinstance(request.action, Action))
    for value in (request.request_id, request.organization_id, request.target_id,
                  request.initiator_id, request.authority_ref, approval.approver_id):
        require(isinstance(value, str) and 0 < len(value) <= 256 and value == value.strip())
    require(type(now) is int and type(request.expires_at) is int and now < request.expires_at)
    require(type(request.expected_version) is int and request.expected_version >= 0)
    require(approval.request_digest == request.digest())
    require(len({request.initiator_id, approval.approver_id, request.target_id}) == 3)
    require(initiator.actor_id == request.initiator_id and approver.actor_id == approval.approver_id)
    for actor in (initiator, approver):
        require(actor.active is True and actor.explicitly_authorized is True)
        require(actor.role == "ADMIN" and actor.domain == "COMMERCIAL")
        require(actor.organization_id == request.organization_id)
        require(actor.authority_ref == request.authority_ref)
    require(target.actor_id == request.target_id and target.organization_id == request.organization_id)
    require(target.domain == "COMMERCIAL" and target.role in {
        "PRODUCER", "FPO", "AGGREGATOR", "PROCESSOR", "BUYER", "TRANSPORTER",
        "WAREHOUSE", "COMPLIANCE", "RESEARCH",
    })
    require(type(target.version) is int and target.version == request.expected_version)
    desired = request.action == Action.ACTIVATE
    require(type(target.active) is bool and target.active != desired)
    return {"target_id": target.actor_id, "organization_id": target.organization_id,
            "expected_version": target.version, "next_version": target.version + 1,
            "active": desired, "request_digest": request.digest(),
            "session_invalidation_required": True, "execution_authorized": False}
