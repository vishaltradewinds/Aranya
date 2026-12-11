"""Unmounted authenticated request/approval recording for the fixed forest lab.

The owner transaction is a qualification harness, not a restricted service
login. Initial root fixture actors are NOT managed identities or a real
bootstrap authority. No grant or lifecycle execution is exposed here.
"""
import sqlalchemy as sa
from .db import Base
from .auth import Role
from .db_security_probe import identity
from .forest_identity_session_lab import guard, SQL as PROJECTION
from .forest_identity_lifecycle import Request,Action,valid_id,valid_digest,instant,require
from .managed_identity_token import CurrentIdentity, ManagedTrust, verify_session
from .forest_identity_consent_candidate import record as record_consent

ORG="synthetic-fi-org"
A="synthetic-fi-hq-a"
B="synthetic-fi-hq-b"
TARGET="synthetic-fi-target"
HQ=Role.FOREST_HEADQUARTERS
FIELD=Role.FOREST_FIELD
# Reuse the exact canonical projection for the two enrolled fixture HQ actors.
HQ_PROJECTION=sa.text(PROJECTION.replace("p_user='synthetic-fi-target' AND p_org='synthetic-fi-org'",
    ":user IN ('synthetic-fi-hq-a','synthetic-fi-hq-b') AND :org='synthetic-fi-org'")
    .replace("u.id=p_user AND u.organization_id=p_org","u.id=:user AND u.organization_id=:org"))

def table(name):return Base.metadata.tables[name]
def fi(name):return table("forest_identity_"+name)

def lock(c,t,predicate,optional=False):
    row=c.execute(sa.select(t).where(predicate).with_for_update()).mappings().one_or_none()
    require(optional or row is not None)
    return row

def now(c):
    return c.execute(sa.text("SELECT floor(extract(epoch FROM clock_timestamp()))::bigint")).scalar_one()

def start(c):
    guard(c);identity(c)
    require(c.execute(sa.text("SHOW transaction_isolation")).scalar_one()=="read committed")
    o=table("organizations");row=lock(c,o,o.c.id==ORG)
    require(row["org_type"]=="FOREST_DEPARTMENT")
    u=table("users")
    for actor in sorted((A,B,TARGET)):
        lock(c,u,sa.and_(u.c.id==actor,u.c.organization_id==ORG))

def current(c,user,org,domain):
    if user not in (A,B) or org!=ORG or domain!="forest":return None
    e=fi("epochs");epoch=lock(c,e,e.c.user_id==user,optional=True)
    if epoch is None:return None
    p=fi("proofs");lock(c,p,p.c.request_id==epoch["last_request_id"],optional=True)
    row=c.execute(HQ_PROJECTION,{"user":user,"org":org}).mappings().one_or_none()
    if row is None or row["role"]!=HQ.value or type(row["epoch"]) is not int:return None
    return CurrentIdentity(user,org,HQ,domain,row["epoch"],True)

def actor(c,token,trust,want):
    require(isinstance(trust,ManagedTrust) and trust.domain=="forest")
    p=verify_session(token,trust,lambda u,o,d:current(c,u,o,d))
    require(p.user_id==want and p.organization_id==ORG and p.role is HQ)
    require(p.session_expires>now(c))
    return p

def authority(c,request,actor_id,authority_id,function,acted_at,at):
    d=fi("authorities");row=lock(c,d,d.c.id==authority_id)
    require(row["actor_id"]==actor_id and row["organization_id"]==ORG and row["active"] is True
        and row["action"]==request.action.value and row["target_role"]==request.target_role.value
        and row["function"]==function and valid_digest(row["delegation_evidence_sha256"])
        and row["valid_from"]<=acted_at<=at<row["valid_until"])

def check_target(c,r):
    u=table("users");t=lock(c,u,u.c.id==TARGET)
    e=fi("epochs");v=lock(c,e,e.c.user_id==TARGET,optional=True)
    b=fi("bindings");binding=lock(c,b,b.c.user_id==TARGET,optional=True)
    rec=fi("receipts")
    highest=c.execute(sa.select(sa.func.max(rec.c.after_epoch)).where(rec.c.target_id==TARGET)).scalar_one()
    require(t["organization_id"]==ORG and t["role"]==FIELD.value and (v is None)==(binding is None))
    if r.action is Action.ENROLL:
        require(t["active"] is False and v is None and highest is None and r.expected_epoch is None)
    else:
        require(v is not None and highest==v["epoch"]==r.expected_epoch
            and type(r.expected_epoch) is int and 0<=r.expected_epoch<2147483647
            and v["binding_sha256"]==binding["binding_sha256"]==r.binding_sha256
            and t["active"] is (r.action is Action.REVOKE))

def check_request(r,digest,at):
    require(isinstance(r,Request) and isinstance(r.action,Action)
        and r.organization_id==ORG and r.target_id==TARGET and r.target_role is FIELD
        and r.initiator_id==A and valid_id(r.request_id) and r.request_id.startswith("synthetic-fi-auth-")
        and valid_id(r.initiator_authority_id) and valid_digest(r.binding_sha256)
        and instant(r.created_at) and instant(r.expires_at)
        and r.created_at<=at<r.expires_at and at-r.created_at<=120 and r.expires_at-r.created_at<=900
        and valid_digest(digest) and r.digest()==digest)

def prepare_request(c,r,confirmed_digest,token,trust):
    start(c)
    session=actor(c,token,trust,A)
    at=now(c);check_request(r,confirmed_digest,at);check_target(c,r)
    authority(c,r,A,r.initiator_authority_id,"REQUEST",r.created_at,at)
    require(session.session_expires>now(c))
    q=fi("requests")
    require(lock(c,q,q.c.id==r.request_id,optional=True) is None)
    record_row=dict(id=r.request_id,organization_id=ORG,target_id=TARGET,
      initiator_id=A,initiator_authority_id=r.initiator_authority_id,action=r.action.value,
      target_role=FIELD.value,authority_function="REQUEST",expected_epoch=r.expected_epoch,
      binding_sha256=r.binding_sha256,request_digest=confirmed_digest,created_at=r.created_at,expires_at=r.expires_at)
    return r,session,at,record_row

def create_request(c,r,confirmed_digest,token,trust):
    with c.begin_nested():
        r,session,at,record_row=prepare_request(c,r,confirmed_digest,token,trust)
        consent=record_consent(c,r,"REQUEST",session,token,trust,r.initiator_authority_id,at,record_row)
        return dict(request_id=r.request_id,request_digest=confirmed_digest,
                    session_epoch=session.identity_epoch,consent=consent,simulated=True,production_authorized=False)

def prepare_approval(c,request_id,confirmed_digest,authority_id,token,trust):
    start(c)
    session=actor(c,token,trust,B)
    require(valid_id(request_id) and valid_id(authority_id))
    q=fi("requests");row=lock(c,q,q.c.id==request_id)
    r=Request(row["id"],row["organization_id"],row["target_id"],Role(row["target_role"]),
      row["initiator_id"],row["initiator_authority_id"],Action(row["action"]),row["expected_epoch"],
      row["binding_sha256"],row["created_at"],row["expires_at"])
    at=now(c);check_request(r,confirmed_digest,at);check_target(c,r)
    require(row["request_digest"]==confirmed_digest and authority_id!=r.initiator_authority_id)
    require(current(c,A,ORG,"forest") is not None)
    authority(c,r,A,r.initiator_authority_id,"REQUEST",r.created_at,at)
    authority(c,r,B,authority_id,"APPROVE",at,at)
    a=fi("approvals")
    require(lock(c,a,a.c.request_id==request_id,optional=True) is None)
    require(session.session_expires>now(c))
    record_row=dict(request_id=request_id,organization_id=ORG,target_id=TARGET,
        initiator_id=A,initiator_authority_id=r.initiator_authority_id,approver_id=B,
        authority_id=authority_id,action=r.action.value,target_role=FIELD.value,authority_function="APPROVE",
        request_digest=confirmed_digest,approved_at=at)
    return r,session,at,record_row

def approve_request(c,request_id,confirmed_digest,authority_id,token,trust):
    with c.begin_nested():
        r,session,at,record_row=prepare_approval(c,request_id,confirmed_digest,authority_id,token,trust)
        consent=record_consent(c,r,"APPROVE",session,token,trust,authority_id,at,record_row)
        return dict(request_id=request_id,request_digest=confirmed_digest,
                    session_epoch=session.identity_epoch,consent=consent,simulated=True,production_authorized=False)
