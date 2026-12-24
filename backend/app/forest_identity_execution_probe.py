"""Rollback-only synthetic transition acceptance on canonical migrated tables."""
import json
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
import time
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .managed_identity_token import trust_snapshot, verify_session, AUDIENCES
from .forest_identity_session_lab import install, resolve, check_privileges, ROLE as SESSION_ROLE
from .db import Base, engine, RUNTIME
from .auth import Role
from .forest_identity_lifecycle import Request, Action
from .forest_identity_executor_lab import execute, ORG, PREFIX
from .db_security_probe import identity, require


def stage_fixture(c):
    def t(name):return Base.metadata.tables[name]
    def fi(name):return t("forest_identity_"+name)
    def add(name,**v):c.execute(t(name).insert().values(**v))
    def count(name):return c.execute(sa.select(sa.func.count()).select_from(fi(name))).scalar_one()
    require(all(count(n)==0 for n in ("authorities","requests","approvals","receipts","bindings","proofs","epochs")),"Existing forest identity data")
    now=c.execute(sa.text("SELECT floor(extract(epoch FROM clock_timestamp()))::bigint")).scalar_one()
    c.execute(sa.text("INSERT INTO organizations(id,name,org_type,created_at) VALUES (:id,'Synthetic identity fixture','FOREST_DEPARTMENT',now())"),{"id":ORG})
    a,b,target=(PREFIX+x for x in ("hq-a","hq-b","target"))
    for user,role,active in ((a,"FOREST_HEADQUARTERS",True),(b,"FOREST_HEADQUARTERS",True),(target,"FOREST_FIELD",False)):
        c.execute(sa.text("INSERT INTO users(id,organization_id,name,role,active,created_at) VALUES (:u,:o,'Synthetic fixture',:r,:a,now())"),dict(u=user,o=ORG,r=role,a=active))
    def stage(action,expected,suffix):
        key=PREFIX+suffix
        ids=[key+"-a",key+"-b"]
        for ident,actor,function in zip(ids,(a,b),("REQUEST","APPROVE")):
            add("forest_identity_authorities",id=ident,actor_id=actor,organization_id=ORG,action=action.value,
                target_role="FOREST_FIELD",function=function,delegation_evidence_sha256="a"*64,
                valid_from=now-60,valid_until=now+600,active=True)
        req=Request(key,ORG,target,Role.FOREST_FIELD,a,ids[0],action,expected,"b"*64,now-20,now+300)
        add("forest_identity_requests",id=key,organization_id=ORG,target_id=target,initiator_id=a,
            initiator_authority_id=ids[0],action=action.value,target_role="FOREST_FIELD",expected_epoch=expected,
            binding_sha256=req.binding_sha256,request_digest=req.digest(),created_at=req.created_at,expires_at=req.expires_at)
        add("forest_identity_approvals",request_id=key,organization_id=ORG,target_id=target,initiator_id=a,
            initiator_authority_id=ids[0],approver_id=b,authority_id=ids[1],action=action.value,
            target_role="FOREST_FIELD",request_digest=req.digest(),approved_at=now-10)
        if action is not Action.REVOKE:
            add("forest_identity_proofs",request_id=key,user_id=target,binding_sha256="b"*64,
                provider_evidence_sha256="c"*64,action=action.value,verified_at=now-30,valid_until=now+300,revoked=False)
        return key,ids[1]
    return stage,count,target,fi


def run():
    """Run the authenticated, consent-backed lifecycle qualification.

    The former direct-executor smoke path created requests and approvals by
    hand and then called execute() without recording immutable consent. Keep
    stage_fixture() as the shared disposable schema fixture, but route the
    native acceptance entry point through the canonical recording probe.
    """
    from .forest_identity_record_probe import run as authenticated_recording_probe
    report=authenticated_recording_probe()
    require(report.get("authenticated_requests",0)>=1
            and report.get("independent_approvals",0)>=1
            and report.get("consent_records",0)>=2
            and report.get("confirmed_execution_rollback_only") is True
            and report.get("production_authorized") is False,
            "Authenticated dual-consent qualification incomplete")
    return dict(report,probe="authenticated_dual_consent_lifecycle",
                production_authorized=False)


if __name__=="__main__":print(json.dumps(run(),sort_keys=True))
