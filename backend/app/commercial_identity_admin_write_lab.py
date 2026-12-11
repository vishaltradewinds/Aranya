"""Disposable SQLite-only request and approval HTTP contract.

No account changes, proof issuance, activation execution or production grants.
"""
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4
from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from .commercial_identity_lifecycle import Action, Request, Approval, AuthoritySnapshot, TargetSnapshot, validate

ROLES={"PRODUCER","FPO","AGGREGATOR","PROCESSOR","BUYER","TRANSPORTER","WAREHOUSE","COMPLIANCE","RESEARCH"}

class RequestBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    target_id: str=Field(min_length=1,max_length=40)
    action: Literal["ACTIVATE","REVOKE"]
    expected_epoch: StrictInt=Field(ge=0,lt=2147483647)
    authority_ref: str=Field(min_length=1,max_length=256)

class ApprovalBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    request_digest: str=Field(pattern="^[0-9a-f]{64}$")

def stamp(seconds):
    return datetime.fromtimestamp(seconds,timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

def actor(c,uid,org,action,ref,now):
    row=c.execute(text("""SELECT u.id FROM users u
        JOIN organizations o ON o.id=u.organization_id
        JOIN commercial_identity_authorities a ON a.user_id=u.id
          AND a.organization_id=u.organization_id
        WHERE u.id=:uid AND u.organization_id=:org AND u.role='ADMIN' AND u.active=true
          AND o.org_type<>'FOREST_DEPARTMENT' AND a.active=true
          AND a.scope=:action AND a.authority_ref=:ref
          AND a.valid_from<=:now AND a.valid_until>:now"""),
        {"uid":uid,"org":org,"action":action,"ref":ref,"now":stamp(now)}).first()
    if row is None:
        raise HTTPException(403,"Current scoped administration authority required")
    return AuthoritySnapshot(uid,org,True,"ADMIN","COMMERCIAL",True,ref)

def target(c,uid,org):
    row=c.execute(text("""SELECT u.id,u.organization_id,u.role,u.active,e.epoch
        FROM users u JOIN organizations o ON o.id=u.organization_id
        JOIN commercial_identity_epochs e ON e.user_id=u.id
        WHERE u.id=:id AND u.organization_id=:org AND o.org_type<>'FOREST_DEPARTMENT'"""),
        {"id":uid,"org":org}).mappings().one_or_none()
    if row is None or row["role"] not in ROLES:
        raise HTTPException(404,"Target unavailable")
    return TargetSnapshot(row["id"],row["organization_id"],"COMMERCIAL",row["role"],bool(row["active"]),row["epoch"])

def register(router,engine,claims,validate_reader):
    if engine.dialect.name!="sqlite" or engine.url.database not in (None,":memory:") or engine.url.query:
        raise RuntimeError("Disposable in-memory administration lab required")

    @router.post("/requests",status_code=201)
    def create_request(body: RequestBody,token=Depends(claims)):
        try:
            with engine.begin() as c:
                c.exec_driver_sql("BEGIN IMMEDIATE")
                validate_reader(c,token)
                now=int(datetime.now(timezone.utc).timestamp())
                if token["exp"]<=now:
                    raise HTTPException(401,"Expired token")
                if body.target_id==token["sub"] or body.target_id.strip()!=body.target_id or body.authority_ref.strip()!=body.authority_ref:
                    raise HTTPException(403,"Invalid administration target")
                actor(c,token["sub"],token["org"],body.action,body.authority_ref,now)
                current=target(c,body.target_id,token["org"])
                if current.version!=body.expected_epoch or current.active==(body.action=="ACTIVATE"):
                    raise HTTPException(409,"Target state changed or transition unavailable")
                request=Request(uuid4().hex,token["org"],body.target_id,token["sub"],
                    Action(body.action),body.expected_epoch,now+300,body.authority_ref)
                digest=request.digest()
                c.execute(text("""INSERT INTO commercial_identity_requests
                    (id,organization_id,initiator_id,target_id,action,expected_epoch,
                     authority_ref,request_digest,created_at,expires_at)
                    VALUES (:id,:org,:initiator,:target,:action,:epoch,:ref,:digest,:created,:expires)"""),
                    {"id":request.request_id,"org":request.organization_id,"initiator":request.initiator_id,
                     "target":request.target_id,"action":request.action.value,"epoch":request.expected_version,
                     "ref":request.authority_ref,"digest":digest,"created":stamp(now),"expires":stamp(request.expires_at)})
                return {"id":request.request_id,"request_digest":digest,"state":"PENDING","execution_enabled":False}
        except IntegrityError:
            raise HTTPException(409,"Request conflict") from None
        except SQLAlchemyError:
            raise HTTPException(503,"Administration records unavailable") from None

    @router.post("/requests/{request_id}/approval",status_code=201)
    def approve(request_id: str,body: ApprovalBody,token=Depends(claims)):
        try:
            with engine.begin() as c:
                c.exec_driver_sql("BEGIN IMMEDIATE")
                validate_reader(c,token)
                now=int(datetime.now(timezone.utc).timestamp())
                if token["exp"]<=now:
                    raise HTTPException(401,"Expired token")
                row=c.execute(text("""SELECT * FROM commercial_identity_requests
                    WHERE id=:id AND organization_id=:org AND action IN ('ACTIVATE','REVOKE')"""),
                    {"id":request_id,"org":token["org"]}).mappings().one_or_none()
                if row is None:
                    raise HTTPException(404,"Request unavailable")
                if token["sub"] in (row["initiator_id"],row["target_id"]):
                    raise HTTPException(403,"Independent approval required")
                actor(c,token["sub"],token["org"],row["action"],row["authority_ref"],now)
                initiator=actor(c,row["initiator_id"],token["org"],row["action"],row["authority_ref"],now)
                current=target(c,row["target_id"],token["org"])
                expires=int(datetime.fromisoformat(str(row["expires_at"])).replace(tzinfo=timezone.utc).timestamp())
                request=Request(row["id"],row["organization_id"],row["target_id"],row["initiator_id"],
                    Action(row["action"]),row["expected_epoch"],expires,row["authority_ref"])
                if body.request_digest!=row["request_digest"] or request.digest()!=row["request_digest"]:
                    raise HTTPException(409,"Request digest mismatch")
                try:
                    validate(request,Approval(token["sub"],body.request_digest),initiator,
                        actor(c,token["sub"],token["org"],row["action"],row["authority_ref"],now),
                        current,now=now)
                except ValueError:
                    raise HTTPException(409,"Request no longer eligible") from None
                c.execute(text("""INSERT INTO commercial_identity_approvals
                    (request_id,approver_id,request_digest,approved_at) VALUES (:id,:uid,:digest,:now)"""),
                    {"id":request_id,"uid":token["sub"],"digest":body.request_digest,"now":stamp(now)})
                return {"id":request_id,"state":"APPROVED","execution_enabled":False}
        except IntegrityError:
            raise HTTPException(409,"Approval conflict") from None
        except SQLAlchemyError:
            raise HTTPException(503,"Administration records unavailable") from None
