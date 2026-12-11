"""Governed invitation policy for commercial stakeholder onboarding.

Policy only: no public registration endpoint, identity proofing provider,
database mutation, credential issuance or statutory authority.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from .commercial_identity_lifecycle import Approval, AuthoritySnapshot

ONBOARDING_ROLES = frozenset({
    "PRODUCER", "FPO", "AGGREGATOR", "PROCESSOR", "BUYER", "TRANSPORTER",
    "WAREHOUSE", "RESEARCH",
})


@dataclass(frozen=True)
class Invitation:
    invitation_id: str
    organization_id: str
    target_id: str
    initiator_id: str
    target_role: str
    identity_binding: str
    authority_ref: str
    expires_at: int

    def digest(self):
        return sha256(json.dumps({
            "schema": "aranya.identity.invitation.v1",
            **self.__dict__,
        }, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


@dataclass(frozen=True)
class EnrollmentSnapshot:
    """Trusted, externally obtained evidence; never populate from client claims."""
    target_id: str
    identity_binding: str
    identity_verified: bool
    identity_exists: bool
    binding_already_registered: bool
    invitation_consumed: bool
    organization_id: str
    organization_active: bool
    organization_domain: str


def validate(invitation, approval, initiator, approver, enrollment, *, now):
    def require(condition):
        if not condition:
            raise ValueError("Invitation authority denied")

    for value in (invitation.invitation_id, invitation.organization_id,
                  invitation.target_id, invitation.initiator_id,
                  invitation.authority_ref, approval.approver_id):
        require(isinstance(value,str) and 0<len(value)<=256 and value==value.strip())
    require(isinstance(invitation.identity_binding,str)
            and len(invitation.identity_binding)==64
            and all(c in "0123456789abcdef" for c in invitation.identity_binding))
    require(invitation.target_role in ONBOARDING_ROLES)
    require(type(now) is int and type(invitation.expires_at) is int
            and now<invitation.expires_at)
    require(approval.request_digest==invitation.digest())
    require(len({invitation.initiator_id,approval.approver_id,invitation.target_id})==3)
    require(initiator.actor_id==invitation.initiator_id
            and approver.actor_id==approval.approver_id)
    for actor in (initiator,approver):
        require(isinstance(actor,AuthoritySnapshot))
        require(actor.active is True and actor.explicitly_authorized is True
                and actor.role=="ADMIN" and actor.domain=="COMMERCIAL")
        require(actor.organization_id==invitation.organization_id
                and actor.authority_ref==invitation.authority_ref)
    require(enrollment.target_id==invitation.target_id
            and enrollment.identity_binding==invitation.identity_binding)
    require(enrollment.identity_verified is True and enrollment.identity_exists is False
            and enrollment.binding_already_registered is False
            and enrollment.invitation_consumed is False)
    require(enrollment.organization_id==invitation.organization_id
            and enrollment.organization_active is True
            and enrollment.organization_domain=="COMMERCIAL")
    return {"target_id":invitation.target_id,"organization_id":invitation.organization_id,
            "role":invitation.target_role,"active":False,"initial_epoch":0,
            "invitation_digest":invitation.digest(),
            "consume_invitation_required":True,"separate_activation_required":True,
            "execution_authorized":False,"credential_issuance_authorized":False}
