"""Reviewer grant lifecycle policy. No route or production authority.

Proposed cross-organization dual control, with task-specific explicit authority
on both sides. Snapshots must be obtained from a trusted transaction.
"""
from dataclasses import dataclass,asdict
from enum import Enum
from hashlib import sha256
import json

class Action(str,Enum):
    ISSUE="ISSUE"
    REVOKE="REVOKE"

def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()).hexdigest()

@dataclass(frozen=True)
class GrantRequest:
    request_id:str
    task_id:str
    task_org:str
    reviewer_id:str
    reviewer_org:str
    initiator_id:str
    action:Action
    expected_version:int
    expected_grant_digest:str
    authority_ref:str
    expires_at:int

    def digest(self):
        return digest({"schema":"aranya.review-grant.lifecycle.v1",**asdict(self)})

@dataclass(frozen=True)
class Actor:
    actor_id:str
    organization_id:str
    role:str
    domain:str
    active:bool
    task_id:str
    action:Action
    authority_ref:str
    explicitly_authorized:bool

@dataclass(frozen=True)
class Task:
    task_id:str
    owner_id:str
    organization_id:str
    domain:str
    scope_valid:bool

@dataclass(frozen=True)
class Reviewer:
    reviewer_id:str
    organization_id:str
    role:str
    domain:str
    active:bool

@dataclass(frozen=True)
class Grant:
    task_id:str
    reviewer_id:str
    reviewer_org:str
    active:bool
    authority_ref:str
    version:int
    exists:bool

    def digest(self):
        return digest({"schema":"aranya.review-grant.snapshot.v1",**asdict(self)})

@dataclass(frozen=True)
class Approval:
    approver_id:str
    request_digest:str

def validate(req,approval,initiator,approver,task,reviewer,grant,*,now):
    def require(ok):
        if not ok:raise ValueError("Reviewer grant authority denied")
    require(isinstance(req.action,Action))
    for value in (req.request_id,req.task_id,req.task_org,req.reviewer_id,req.reviewer_org,
                  req.initiator_id,approval.approver_id,task.owner_id):
        require(isinstance(value,str) and 0<len(value)<=40 and value==value.strip())
    require(isinstance(req.authority_ref,str) and 0<len(req.authority_ref)<=500 and req.authority_ref==req.authority_ref.strip())
    require(type(now) is int and type(req.expires_at) is int and now<req.expires_at)
    require(type(req.expected_version) is int and 0<=req.expected_version<2147483647)
    require(type(grant.version) is int and grant.version==req.expected_version)
    require(req.expected_grant_digest==grant.digest() and approval.request_digest==req.digest())
    require(req.task_org!=req.reviewer_org and len({req.initiator_id,approval.approver_id,req.reviewer_id,task.owner_id})==4)
    for actor,uid,org in ((initiator,req.initiator_id,req.task_org),(approver,approval.approver_id,req.reviewer_org)):
        require(actor.actor_id==uid and actor.organization_id==org and actor.role=="ADMIN" and actor.domain=="COMMERCIAL")
        require(actor.active is True and actor.explicitly_authorized is True and actor.task_id==req.task_id)
        require(actor.action==req.action and actor.authority_ref==req.authority_ref)
    require(task.task_id==req.task_id and task.organization_id==req.task_org and task.domain=="COMMERCIAL" and task.scope_valid is True)
    require(reviewer.reviewer_id==req.reviewer_id)
    require(grant.task_id==req.task_id and grant.reviewer_id==req.reviewer_id and grant.reviewer_org==req.reviewer_org)
    require(type(grant.exists) is bool and type(grant.active) is bool)
    if not grant.exists:
        require(grant.active is False and grant.version==0 and grant.authority_ref=="")
    if req.action==Action.ISSUE:
        require(reviewer.active is True and reviewer.role=="COMPLIANCE" and reviewer.domain=="COMMERCIAL")
        require(reviewer.organization_id==req.reviewer_org and grant.active is False)
    else:
        # Revocation must remain possible for an inactive or role-changed reviewer.
        # Invalid task/organization scope is a separate escalation, not a bypass.
        require(grant.exists is True and grant.active is True)
    return {"request_digest":req.digest(),"before_digest":grant.digest(),
            "expected_version":grant.version,"next_version":grant.version+1,
            "active":req.action==Action.ISSUE,"authority_ref":req.authority_ref if req.action==Action.ISSUE else grant.authority_ref,
            "execution_authorized":False,"production_authorized":False}
