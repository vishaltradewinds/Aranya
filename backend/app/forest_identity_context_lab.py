"""Isolated synthetic stakeholder context HTTP contract; never mounted in main.

Only an explicitly qualified restricted session lab may construct this app.
No account mutation, production issuer, statutory privilege or arbitrary
database query is exposed. Authorization and response construction share one
locked PostgreSQL transaction; no principal is cached between requests.
"""
import asyncio
import json
import time
import jwt
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from .auth import allowed
from .db import RUNTIME
from .db_security_probe import require,identity,expect_sqlstate,scalar
from .forest_identity_login_lab import RestrictedSessionLab
from .forest_identity_session_lab import ORG,TARGET

PATH="/fixture/forest/identity/context"
PERMISSION="forest:context:read"

def read_context(c,sessions,token,user,org):
    principal=sessions.principal(c,token,locked=True)
    if (user,org)!=(principal.user_id,principal.organization_id) or not allowed(principal,PERMISSION):
        raise PermissionError("Context scope denied")
    result=dict(user_id=principal.user_id,organization_id=principal.organization_id,
                role=principal.role.value,identity_epoch=principal.identity_epoch,
                synthetic=True,production_authorized=False,statutory_authority_verified=False)
    # Recheck current authority and credential expiry immediately before returning.
    if sessions.principal(c,token,locked=True)!=principal or principal.session_expires<=int(time.time()):
        raise ValueError("Current identity required")
    return result

def build_app(sessions):
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test",
            "Disposable lab required")
    require(isinstance(sessions,RestrictedSessionLab) and sessions.sealed_fixture
            and sessions.installed and sessions.reader is not None,"Qualified restricted reader required")
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    bearer=HTTPBearer(auto_error=False)
    @app.get(PATH)
    def context(user:str,organization:str,credentials:HTTPAuthorizationCredentials|None=Depends(bearer)):
        if credentials is None:
            raise HTTPException(401,"Authentication required",headers={"WWW-Authenticate":"Bearer","Cache-Control":"no-store"})
        try:
            with sessions.reader.begin() as c:
                result=read_context(c,sessions,credentials.credentials,user,organization)
        except PermissionError:
            raise HTTPException(403,"Context denied",headers={"Cache-Control":"no-store"}) from None
        except (ValueError,jwt.InvalidTokenError):
            raise HTTPException(401,"Current identity required",headers={"WWW-Authenticate":"Bearer","Cache-Control":"no-store"}) from None
        except (SQLAlchemyError,RuntimeError):
            raise HTTPException(503,"Identity verification unavailable",headers={"Cache-Control":"no-store"}) from None
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    return app

async def _asgi_request(app,token,user,org,method,*,path=PATH,query=None):
    # Direct ASGI protocol exchange; no HTTP client dependency, listening socket
    # or external network. FastAPI still runs the real endpoint/dependency stack.
    from urllib.parse import urlencode
    headers=[(b"host",b"fixture.invalid")]
    if token is not None:headers.append((b"authorization",("Bearer "+token).encode("ascii")))
    messages=[]
    async def receive():return {"type":"http.request","body":b"","more_body":False}
    async def send(message):messages.append(message)
    await app({"type":"http","asgi":{"version":"3.0","spec_version":"2.3"},"http_version":"1.1",
        "method":method,"scheme":"http","path":path,"raw_path":path.encode("ascii"),
        "query_string":urlencode({"user":user,"organization":org} if query is None else query).encode("ascii"),
        "root_path":"","headers":headers,"client":("127.0.0.1",1),"server":("fixture.invalid",80)},receive,send)
    starts=[m for m in messages if m["type"]=="http.response.start"]
    require(len(starts)==1,"Invalid fixture ASGI response")
    body=b"".join(m.get("body",b"") for m in messages if m["type"]=="http.response.body")
    return starts[0]["status"],dict(starts[0]["headers"]),json.loads(body)

def check_http(app,token,expected,*,user=TARGET,org=ORG,method="GET",epoch=None):
    status,headers,body=asyncio.run(_asgi_request(app,token,user,org,method))
    require(status==expected,"Unexpected context HTTP status")
    if expected!=405:require(headers.get(b"cache-control")==b"no-store","Context cache protection missing")
    if expected==200:
        require(body==dict(user_id=TARGET,organization_id=ORG,role="FOREST_FIELD",identity_epoch=epoch,
            synthetic=True,production_authorized=False,statutory_authority_verified=False),"Unexpected context projection")
    else:require("identity_epoch" not in body,"Identity leaked on rejection")

def qualify_locks(sessions,token,proof_id,epoch):
    require(proof_id in ("synthetic-fi-auth-login-enroll","synthetic-fi-auth-login-reactivate"),"Fixture proof required")
    with sessions.reader.begin() as c:
        result=read_context(c,sessions,token,TARGET,ORG)
        require(result["identity_epoch"]==epoch,"Wrong transaction-bound epoch")
        with sessions.admin.begin() as owner:
            identity(owner)
            for statement in (
                "SELECT 1 FROM public.organizations WHERE id='synthetic-fi-org' FOR UPDATE NOWAIT",
                "SELECT 1 FROM public.users WHERE id='synthetic-fi-target' FOR UPDATE NOWAIT",
                "SELECT 1 FROM public.forest_identity_epochs WHERE user_id='synthetic-fi-target' FOR UPDATE NOWAIT",
                f"SELECT 1 FROM public.forest_identity_proofs WHERE request_id='{proof_id}' FOR UPDATE NOWAIT"):
                expect_sqlstate(owner,statement,"55P03")
        require(read_context(c,sessions,token,TARGET,ORG)==result,"Context changed while locked")
    with sessions.admin.begin() as owner:
        identity(owner)
        require(scalar(owner,"SELECT 1 FROM public.organizations WHERE id='synthetic-fi-org' FOR UPDATE NOWAIT")==1,
                "Context locks not released")
    return 4
