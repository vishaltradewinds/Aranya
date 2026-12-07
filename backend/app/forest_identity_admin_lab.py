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
from .forest_identity_record_lab import start,actor,A,B,ORG,TARGET,FIELD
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

def build_admin_app(admin,readers,trust,r):
    # Local import avoids a module cycle when the probe runs with -m.
    from .forest_identity_sealed_login_lab import seal,ENVELOPES,WRAPPERS,CALLERS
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
