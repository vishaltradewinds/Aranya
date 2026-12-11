"""Authenticated HTTP qualification for dedicated epoch writers.

Not mounted by main.py. No credential issuance, legacy fallback, production
grants. Commit mode is limited to an explicitly bound synthetic object. The service verifies the signed
principal before forwarding epoch/expiry to the actor-bound SQL routine.
"""
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from typing import Literal
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError,SQLAlchemyError
from .auth import Principal,allowed
from .commercial_identity_session_lab import make_epoch_principal
from .schema_readiness import check_runtime_role

PROFILES={
    "aranya_commercial_writer_a_epoch":("commercial-native-owner","commercial-native-a","PRODUCER","transition","work:update"),
    "aranya_probe_review_writer_b_epoch":("commercial-native-reviewer","commercial-native-b","COMPLIANCE","review","evidence:review"),
    "aranya_probe_handover_recipient_epoch":("commercial-native-receiver","commercial-native-a","PRODUCER","handover","transaction:accept"),
}
SQL={
    "transition":"SELECT public.aranya_probe_commercial_transition_epoch(:object_id,:state,:epoch,:expires)",
    "review":"SELECT public.aranya_probe_documentary_review_epoch(:object_id,:digest,:note,:epoch,:expires)",
    "handover":"SELECT public.aranya_probe_handover_ack_epoch(:object_id,:digest,:note,:epoch,:expires)",
}

class Body(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    operation:Literal["transition","review","handover"]
    object_id:str=Field(min_length=1,max_length=100)
    state:str|None=Field(default=None,min_length=2,max_length=50)
    digest:str|None=Field(default=None,pattern="^[a-f0-9]{64}$")
    note:str|None=Field(default=None,max_length=1000)

def make_router(engine,trust,*,commit_fixture_id=None):
    from .db import RUNTIME
    if not (RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and engine.dialect.name=="postgresql" and engine.url.database=="aranya_lab"
            and engine.url.username in PROFILES):
        raise RuntimeError("Dedicated disposable epoch writer required")
    if commit_fixture_id is not None and (not isinstance(commit_fixture_id,str) or not commit_fixture_id):
        raise RuntimeError("Explicit synthetic object required")
    role=engine.url.username
    actor,org,actor_role,operation,permission=PROFILES[role]
    router=APIRouter(prefix="/api/v1/qualification")
    dependency=make_epoch_principal(trust)
    @router.post("/epoch-write")
    def execute(body:Body,principal:Principal=Depends(dependency)):
        if ((principal.user_id,principal.organization_id,principal.role.value)!=(actor,org,actor_role)
                or not allowed(principal,permission) or body.operation!=operation):
            raise HTTPException(403,"Execution authority denied")
        if commit_fixture_id is not None and body.object_id!=commit_fixture_id:
            raise HTTPException(403,"Fixture scope denied")
        if operation=="transition":
            if body.state is None or body.digest is not None or body.note is not None:
                raise HTTPException(422,"Invalid transition request")
            expected=body.state
        else:
            if body.state is not None or body.digest is None or body.note is None:
                raise HTTPException(422,"Exact evidence request required")
            expected="DOCUMENTED" if operation=="review" else "ACCEPTED"
        params={**body.model_dump(),"epoch":principal.identity_epoch,"expires":principal.session_expires}
        try:
            with engine.connect() as c:
                tx=c.begin()
                try:
                    check_runtime_role(c)
                    if tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())!=("aranya_lab",role,role):
                        raise RuntimeError("Wrong dedicated login")
                    result=c.execute(text(SQL[operation]),params).scalar_one()
                    if result!=expected:
                        raise RuntimeError("Unexpected operation result")
                    if commit_fixture_id is not None:
                        tx.commit()
                finally:
                    if tx.is_active:
                        tx.rollback()
            return {"qualified_state":result,"committed":commit_fixture_id is not None,"production_authorized":False}
        except DBAPIError as exc:
            state=getattr(exc.orig,"sqlstate",None)
            if state=="42501":
                raise HTTPException(403,"Execution denied") from None
            if state=="23514":
                raise HTTPException(409,"Operation not qualified") from None
            raise HTTPException(503,"Execution unavailable") from None
        except (SQLAlchemyError,RuntimeError,ValueError):
            raise HTTPException(503,"Execution unavailable") from None
    return router

def qualify_http(engine,params,expected):
    import time,jwt
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
    from .commercial_identity_token import verification_keys,ISSUER,AUDIENCE
    from .department_token import KEY_ID
    from .db_security_probe import require
    actor,org,actor_role,operation,_=PROFILES[engine.url.username]
    key=Ed25519PrivateKey.generate()
    trust=verification_keys(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex())
    app=FastAPI()
    app.include_router(make_router(engine,trust))
    def headers(**overrides):
        now=int(time.time())
        claims=dict(sub=actor,org=org,role=actor_role,epoch=4,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCE)
        claims.update(overrides)
        return {"Authorization":"Bearer "+jwt.encode(claims,key,algorithm="EdDSA",headers={"kid":KEY_ID})}
    body={"operation":operation,"object_id":params["task" if operation=="transition" else ("outcome" if operation=="review" else "handover")]}
    if operation=="transition":
        body["state"]=params["target"]
    else:
        body.update(digest=params["digest"],note=params["note"])
    checks=0
    url="/api/v1/qualification/epoch-write"
    with TestClient(app) as client:
        for h,b,want in (
            ({},body,401),(headers(aud="foreign"),body,401),
            (headers(sub="other"),body,403),(headers(org="foreign"),body,403),
            (headers(role="ADMIN"),body,403),(headers(epoch=3),body,403),
            (headers(),{**body,"epoch":4},422),
            (headers(),{**body,"operation":"review" if operation=="transition" else "transition"},403),
        ):
            require(client.post(url,headers=h,json=b).status_code==want,"Epoch HTTP denial mismatch")
            checks+=1
        for _ in range(2):
            response=client.post(url,headers=headers(),json=body)
            require(response.status_code==200 and response.json()=={"qualified_state":expected,"committed":False,"production_authorized":False},"Epoch HTTP rollback qualification failed")
            checks+=1
    return checks


def qualify_commit(owner,engine,params,expected):
    """Commit a second, explicitly scoped synthetic object; verify durable result."""
    import time,jwt
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
    from .commercial_identity_token import verification_keys,ISSUER,AUDIENCE
    from .department_token import KEY_ID
    from .db_security_probe import identity,require,scalar
    actor,org,actor_role,operation,_=PROFILES[engine.url.username]
    object_id=params[{"transition":"task","review":"outcome","handover":"handover"}[operation]]
    key=Ed25519PrivateKey.generate()
    trust=verification_keys(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex())
    app=FastAPI()
    app.include_router(make_router(engine,trust,commit_fixture_id=object_id))
    def headers(epoch=4):
        now=int(time.time())
        return {"Authorization":"Bearer "+jwt.encode(
            dict(sub=actor,org=org,role=actor_role,epoch=epoch,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCE),
            key,algorithm="EdDSA",headers={"kid":KEY_ID})}
    body={"operation":operation,"object_id":object_id}
    if operation=="transition":
        body["state"]=params["target"]
        table="work_tasks"; initial="OPEN"; receipt_table=None; receipt_key=None
    elif operation=="review":
        body.update(digest=params["digest"],note=params["note"])
        table="work_outcomes"; initial="CLAIMED"; receipt_table="commercial_outcome_reviews"; receipt_key="outcome_id"
    else:
        body.update(digest=params["digest"],note=params["note"])
        table="handovers"; initial="PENDING_ACCEPTANCE"; receipt_table="commercial_handover_acknowledgements"; receipt_key="handover_id"
    def persisted(state,count):
        with owner.connect() as c:
            identity(c)
            require(scalar(c,f"SELECT state FROM public.{table} WHERE id=:id",{"id":object_id})==state,"Unexpected committed state")
            if receipt_table:
                require(scalar(c,f"SELECT count(*) FROM public.{receipt_table} WHERE {receipt_key}=:id",{"id":object_id})==count,"Unexpected receipt count")
    checks=0
    persisted(initial,0);checks+=1
    url="/api/v1/qualification/epoch-write"
    with TestClient(app) as client:
        require(client.post(url,headers=headers(3),json=body).status_code==403,"Stale token accepted");checks+=1
        require(client.post(url,headers=headers(),json={**body,"object_id":"unscoped-object"}).status_code==403,"Fixture scope bypass");checks+=1
        persisted(initial,0);checks+=1
        response=client.post(url,headers=headers(),json=body)
        require(response.status_code==200 and response.json()=={"qualified_state":expected,"committed":True,"production_authorized":False},"Committed HTTP qualification failed");checks+=1
        persisted(expected,1);checks+=1
        require(client.post(url,headers=headers(),json=body).status_code in (403,409),"Committed operation replay accepted");checks+=1
        persisted(expected,1);checks+=1
    return checks
