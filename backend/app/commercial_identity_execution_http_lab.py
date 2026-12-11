"""Isolated HTTP executor; not installed in the main application.

Only the disposable canonical PostgreSQL fixture and its restricted login
are accepted. The service validates Ed25519 claims; the database trusts the
service to forward those claims, then rechecks current actor and request state.
"""
import jwt
from fastapi import APIRouter,Depends,HTTPException
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError,SQLAlchemyError
from .commercial_identity_token import verify

DATABASE="aranya_canonical_identity_fixture"
ROLE="aranya_canonical_identity_http"
bearer=HTTPBearer(auto_error=False)

class ExecutionBody(BaseModel):
    model_config=ConfigDict(extra="forbid")
    request_digest:str=Field(pattern="^[0-9a-f]{64}$")

def make_execution_router(engine,trust,*,enrollment_lab=False):
    from .db import RUNTIME
    if not (RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql" and engine.url.database==DATABASE
            and engine.url.username==ROLE):
        raise RuntimeError("Disposable restricted execution fixture required")
    router=APIRouter(prefix="/api/v1/identity")
    def claims(credentials:HTTPAuthorizationCredentials=Depends(bearer)):
        if credentials is None:
            raise HTTPException(401,"Authentication required")
        try:
            token=verify(credentials.credentials,trust)
        except (ValueError,TypeError,OverflowError,jwt.InvalidTokenError):
            raise HTTPException(401,"Invalid identity token") from None
        if token["role"]!="ADMIN":
            raise HTTPException(403,"Execution denied")
        return token
    @router.post("/requests/{request_id}/execution")
    def execute(request_id:str,body:ExecutionBody,token=Depends(claims)):
        if not 1<=len(request_id)<=40:
            raise HTTPException(403,"Execution denied")
        try:
            with engine.begin() as c:
                identity=tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())
                if identity!=(DATABASE,ROLE,ROLE):
                    raise HTTPException(503,"Execution unavailable")
                routine=("aranya_canonical_identity_probe.execute_governed_request" if enrollment_lab
                         else "aranya_canonical_identity_probe.execute_http")
                epoch=c.execute(text(f"SELECT {routine}(:id,:actor,:org,:epoch,:exp,:digest)"),
                    {"id":request_id,"actor":token["sub"],"org":token["org"],"epoch":token["epoch"],
                     "exp":token["exp"],"digest":body.request_digest}).scalar_one()
            return {"state":"EXECUTED","next_epoch":epoch,"production_authorized":False}
        except DBAPIError as exc:
            if getattr(exc.orig,"sqlstate",None)=="42501":
                raise HTTPException(403,"Execution denied") from None
            raise HTTPException(503,"Execution unavailable") from None
        except SQLAlchemyError:
            raise HTTPException(503,"Execution unavailable") from None
    return router
