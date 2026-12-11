"""Isolated departmental recording API for exact synthetic lifecycle requests.

Never mounted in the main application. The trusted verifier uses the guarded
disposable owner connection; only the existing independent restricted logins
consume the one-use envelopes. HTTP callers never receive the capability,
bearer fingerprint, evidence payload, credentials or execution authority.
"""
import asyncio
from hashlib import sha256
import jwt
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from .db import RUNTIME
from .db_security_probe import identity,require,scalar
from .forest_identity_record_lab import start,actor,authority,now,fi,A,B,ORG,TARGET,FIELD,prepare_request,prepare_approval
from .forest_identity_lifecycle import Request,Action,valid_digest
from .managed_identity_token import ManagedTrust
from .forest_identity_context_lab import _asgi_request

BASE="/fixture/forest/administration"
SCOPES={"synthetic-fi-auth-login-enroll":Action.ENROLL,
        "synthetic-fi-auth-login-revoke":Action.REVOKE,
        "synthetic-fi-auth-login-reactivate":Action.REACTIVATE}

def valid_fixture(r):
    return isinstance(r,Request) and SCOPES.get(r.request_id) is r.action and r.organization_id==ORG and r.target_id==TARGET and r.target_role is FIELD and r.initiator_id==A and r.initiator_authority_id==r.request_id+"-a"

def denied(status,detail):
    headers={"Cache-Control":"no-store"}
    if status==401:headers["WWW-Authenticate"]="Bearer"
    return HTTPException(status,detail,headers=headers)

def administration_snapshot(c,r):
    """Exact fixed-scope canonical history; called under existing owner locks."""
    require(valid_fixture(r),"Invalid administration fixture")
    q=fi("requests");a=fi("approvals");h=fi("receipts");e=fi("epochs")
    recorded=c.execute(sa.select(q).where(q.c.id==r.request_id)).mappings().one_or_none()
    approved=c.execute(sa.select(a).where(a.c.request_id==r.request_id)).mappings().one_or_none()
    history=c.execute(sa.select(h).where(h.c.target_id==r.target_id).order_by(h.c.after_epoch)).mappings().all()
    require(len(history)<=3,"Unexpected lifecycle history")
    rows=[]
    for item in history:
        linked=c.execute(sa.select(q).where(q.c.id==item["request_id"])).mappings().one()
        require(linked["organization_id"]==ORG and linked["target_id"]==TARGET
                and linked["request_digest"]==item["request_digest"] and linked["action"]==item["action"]
                and valid_digest(item["request_digest"]) and valid_digest(item["result_digest"])
                and SCOPES.get(item["request_id"])==Action(item["action"]),"Receipt linkage denied")
        require(item["after_epoch"]==len(rows) and item["before_epoch"]==(len(rows)-1 if rows else None),"Receipt chronology denied")
        rows.append({k:item[k] for k in ("request_id","action","request_digest","result_digest","before_epoch","after_epoch","executed_at")})
    executed=next((x for x in rows if x["request_id"]==r.request_id),None)
    require(recorded is None or recorded["request_digest"]==r.digest(),"Request linkage denied")
    require(approved is None or (recorded is not None and approved["request_digest"]==r.digest()),"Approval linkage denied")
    require(executed is None or (approved is not None and executed["request_digest"]==r.digest()),"Execution linkage denied")
    epoch=c.execute(sa.select(e.c.epoch).where(e.c.user_id==TARGET)).scalar_one_or_none()
    active=scalar(c,"SELECT active FROM public.users WHERE id=:u",{"u":TARGET})
    require(epoch==(rows[-1]["after_epoch"] if rows else None) and active==(bool(rows) and rows[-1]["action"]!="REVOKE"),"Identity state mismatch")
    return dict(request_id=r.request_id,request_digest=r.digest(),organization_id=ORG,target_id=TARGET,
                target_role=FIELD.value,action=r.action.value,expected_epoch=r.expected_epoch,
                current_epoch=epoch,active=active,state="EXECUTED" if executed else "APPROVED" if approved else "RECORDED" if recorded else "PREPARED",
                history=rows,mutation_enabled=False,execution_authorized=False,
                synthetic=True,production_authorized=False)


def check_status_http(app,r,token,status,*,state=None,epoch=None,active=None,history=None,org=ORG):
    actual,headers,body=asyncio.run(_asgi_request(app,token,TARGET,ORG,"GET",path=BASE+"/"+r.request_id+"/status",
        query={"organization":org,"target":TARGET}))
    require(actual==status and headers.get(b"cache-control")==b"no-store","Unexpected status HTTP response")
    if status==200:
        require(body["request_id"]==r.request_id and body["request_digest"]==r.digest()
                and body["state"]==state and body["current_epoch"]==epoch and body["active"] is active
                and len(body["history"])==history and body["mutation_enabled"] is False
                and body["execution_authorized"] is False,"Unexpected canonical administration status")
    else:require("history" not in body,"Historical data leaked")


def governed_profile(c,r,principal,token,trust,state):
    """Advisory stage eligibility only; POST must repeat all checks.
    
    No capability is created, persisted or returned by this projection.
    """
    stage="REQUEST" if principal.user_id==A else "APPROVE"
    eligible=False
    if (stage,state) in (("REQUEST","PREPARED"),("APPROVE","RECORDED")):
        try:
            if stage=="REQUEST":
                prepare_request(c,r,r.digest(),token,trust)
            else:
                prepare_approval(c,r.request_id,r.digest(),r.request_id+"-b",token,trust)
        except (ValueError,jwt.InvalidTokenError):
            pass
        else:
            eligible=True
    return dict(access_profile="GOVERNED_FOREST_RECORDING_LAB",actor_id=principal.user_id,
                stage=stage,session_expires=principal.session_expires,
                can_record=eligible and stage=="REQUEST",can_approve=eligible and stage=="APPROVE",
                can_execute=False)


def check_governed_status(app,r,token,expected,*,state=None,stage=None,can_record=False,can_approve=False):
    actual,headers,body=asyncio.run(_asgi_request(app,token,TARGET,ORG,"GET",
        path=BASE+"/"+r.request_id+"/status",query={"organization":ORG,"target":TARGET}))
    require(actual==expected and headers.get(b"cache-control")==b"no-store","Unexpected governed status")
    if expected==200:
        require(body["request_id"]==r.request_id and body["request_digest"]==r.digest()
            and body["state"]==state and body["access_profile"]=="GOVERNED_FOREST_RECORDING_LAB"
            and body["actor_id"]==(A if stage=="REQUEST" else B) and body["stage"]==stage
            and body["can_record"] is can_record and body["can_approve"] is can_approve
            and body["can_execute"] is False and body["execution_authorized"] is False
            and body["mutation_enabled"] is True and body["production_authorized"] is False
            and type(body["session_expires"]) is int,"Unexpected governed stage eligibility")
    else:require("history" not in body and "access_profile" not in body,"Governed scope leaked")


def build_admin_app(admin,readers,trust,r,*,status_only=False,governed=False):
    # Local import avoids a module cycle when the probe runs with -m.
    from .forest_identity_sealed_login_lab import seal,ENVELOPES,WRAPPERS,CALLERS
    require(type(status_only) is bool and type(governed) is bool and not (status_only and governed),
            "Conflicting administration modes")
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test",
            "Disposable lab required")
    require(valid_fixture(r) and isinstance(trust,ManagedTrust) and trust.domain=="forest",
            "Exact synthetic request and trust required")
    require(set(readers)=={"REQUEST","APPROVE"},"Separate stage readers required")
    with admin.begin() as c:
        start(c)
        require(scalar(c,"SELECT to_regclass(:t) IS NOT NULL",{"t":ENVELOPES}),"Sealed recording not installed")
    for stage,reader in readers.items():
        with reader.begin() as c:
            require(tuple(c.execute(sa.text("SELECT current_database(),current_user,session_user")).one())==
                    ("aranya_lab",CALLERS[stage],CALLERS[stage]),"Actual stage login required")
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    bearer=HTTPBearer(auto_error=False)

    def record(stage,request_id,organization,target,digest,credentials):
        if credentials is None:raise denied(401,"Authentication required")
        token=credentials.credentials
        secret=None
        try:
            with admin.begin() as c:
                start(c)
                try:actor(c,token,trust,A if stage=="REQUEST" else B)
                except (ValueError,jwt.InvalidTokenError):
                    raise denied(401,"Current administrator required") from None
                if (request_id,organization,target)!=(r.request_id,r.organization_id,r.target_id):
                    raise denied(403,"Administration scope denied")
                if not valid_digest(digest) or digest!=r.digest():
                    raise denied(409,"Request confirmation mismatch")
                try:secret=seal(c,stage,r,token,trust)
                except (ValueError,jwt.InvalidTokenError):
                    raise denied(409,"Recording state or delegation denied") from None
            # Do not return or expose the capability. The actual stage login
            # independently revalidates canonical state before committing.
            with readers[stage].begin() as c:
                require(tuple(c.execute(sa.text("SELECT current_database(),current_user,session_user")).one())==
                        ("aranya_lab",CALLERS[stage],CALLERS[stage]),"Actual stage login required")
                require(scalar(c,f"SELECT {WRAPPERS[stage]}(:secret)",{"secret":secret})==r.request_id,
                        "Recording receipt mismatch")
        except HTTPException:raise
        except DBAPIError as exc:
            if getattr(exc.orig,"sqlstate",None) in ("42501","23505","23514"):
                raise denied(409,"Recording state changed") from None
            raise denied(503,"Recording unavailable") from None
        except (SQLAlchemyError,RuntimeError):
            raise denied(503,"Recording unavailable") from None
        finally:
            if secret is not None:
                # Successful consumption already deleted this row. On failure,
                # remove only this exact unconsumed capability, never other work.
                with admin.begin() as c:
                    identity(c)
                    c.execute(sa.text(f"DELETE FROM {ENVELOPES} WHERE secret_sha256=:h"),
                              {"h":sha256(secret.encode("ascii")).hexdigest()})
        return JSONResponse(dict(request_id=r.request_id,request_digest=r.digest(),stage=stage,
            recorded=True,execution_authorized=False,synthetic=True,production_authorized=False),
            status_code=201,headers={"Cache-Control":"no-store"})

    @app.get(BASE+"/{request_id}/status")
    def status(request_id:str,organization:str,target:str,
               credentials:HTTPAuthorizationCredentials|None=Depends(bearer)):
        if credentials is None:raise denied(401,"Authentication required")
        try:
            with admin.begin() as c:
                start(c)
                token=credentials.credentials
                try:
                    principal=actor(c,token,trust,A)
                except (ValueError,jwt.InvalidTokenError):
                    try:principal=actor(c,token,trust,B)
                    except (ValueError,jwt.InvalidTokenError):raise denied(401,"Current administrator required") from None
                if (request_id,organization,target)!=(r.request_id,r.organization_id,r.target_id):
                    raise denied(403,"Administration scope denied")
                stage="REQUEST" if principal.user_id==A else "APPROVE"
                aid=r.request_id+("-a" if stage=="REQUEST" else "-b")
                at=now(c)
                try:authority(c,r,principal.user_id,aid,stage,at,at)
                except ValueError:raise denied(403,"Current delegation required") from None
                result=administration_snapshot(c,r)
                if governed:
                    result.update(governed_profile(c,r,principal,token,trust,result["state"]))
                    result["mutation_enabled"]=True
                if actor(c,token,trust,principal.user_id)!=principal:
                    raise denied(401,"Current administrator required")
        except HTTPException:raise
        except (ValueError,jwt.InvalidTokenError):raise denied(401,"Current administrator required") from None
        except (SQLAlchemyError,RuntimeError):raise denied(503,"Status unavailable") from None
        return JSONResponse(result,headers={"Cache-Control":"no-store"})

    if not status_only:
        @app.post(BASE+"/{request_id}/request")
        def request(request_id:str,organization:str,target:str,digest:str,
                    credentials:HTTPAuthorizationCredentials|None=Depends(bearer)):
            return record("REQUEST",request_id,organization,target,digest,credentials)
    
        @app.post(BASE+"/{request_id}/approve")
        def approve(request_id:str,organization:str,target:str,digest:str,
                    credentials:HTTPAuthorizationCredentials|None=Depends(bearer)):
            return record("APPROVE",request_id,organization,target,digest,credentials)
    return app

def check_admin_http(app,r,stage,token,status,*,request_id=None,org=ORG,target=TARGET,digest=None,method="POST"):
    path=BASE+"/"+(r.request_id if request_id is None else request_id)+"/"+("request" if stage=="REQUEST" else "approve")
    actual,headers,body=asyncio.run(_asgi_request(app,token,TARGET,ORG,method,path=path,
        query={"organization":org,"target":target,"digest":r.digest() if digest is None else digest}))
    require(actual==status,"Unexpected administrative HTTP status")
    if status!=405:require(headers.get(b"cache-control")==b"no-store","Administration cache protection missing")
    if status==201:
        require(body==dict(request_id=r.request_id,request_digest=r.digest(),stage=stage,
            recorded=True,execution_authorized=False,synthetic=True,production_authorized=False),
            "Unexpected administrative receipt")
    else:require("request_digest" not in body and "recorded" not in body,"Administrative data leaked")
