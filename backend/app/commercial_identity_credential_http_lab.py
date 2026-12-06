"""Unmounted native credential HTTP candidate, restricted disposable issuer only."""
from hashlib import sha256
from secrets import token_hex
import time
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey,Ed25519PrivateKey
from fastapi import APIRouter,HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError,SQLAlchemyError
from .commercial_identity_canonical_probe import DATABASE
from .commercial_identity_credential_native_lab import ROLE,CREATE,CONSUME
from .commercial_identity_credential_lab import verify_provider
from .commercial_identity_token import ISSUER,AUDIENCE
from .department_token import KEY_ID,MAX_LIFETIME

class ChallengeBody(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)

class ExchangeBody(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    assertion:str=Field(min_length=1,max_length=8192)

def make_router(engine,provider_key,session_key):
    from .db import RUNTIME
    if not (RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test"
            and RUNTIME.application_domain=="combined_lab" and engine.dialect.name=="postgresql"
            and engine.url.database==DATABASE and engine.url.username==ROLE):
        raise RuntimeError("Disposable credential issuer required")
    if (not isinstance(provider_key,Ed25519PublicKey) or not isinstance(session_key,Ed25519PrivateKey)
        or provider_key.public_bytes_raw()==session_key.public_key().public_bytes_raw()):
        raise RuntimeError("Separate provider and issuer keys required")
    router=APIRouter(prefix="/api/v1/identity/credential")
    def check(c):
        if tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())!=(DATABASE,ROLE,ROLE):
            raise HTTPException(503,"Credential service unavailable")
    def failure(exc):
        if isinstance(exc,DBAPIError) and getattr(exc.orig,"sqlstate",None)=="42501":
            raise HTTPException(403,"Credential exchange denied") from None
        raise HTTPException(503,"Credential service unavailable") from None
    def response(body,status=200):
        return JSONResponse(body,status_code=status,headers={"Cache-Control":"no-store","Pragma":"no-cache","X-Content-Type-Options":"nosniff"})
    @router.post("/challenge",status_code=201)
    def challenge(body:ChallengeBody):
        nonce=token_hex(32)
        try:
            with engine.begin() as c:
                check(c)
                expires=c.execute(text(f"SELECT {CREATE}(:h)"),{"h":sha256(nonce.encode()).hexdigest()}).scalar_one()
        except SQLAlchemyError as exc:failure(exc)
        return response({"nonce":nonce,"expires_at":expires,"production_authorized":False},201)
    @router.post("/exchange")
    def exchange(body:ExchangeBody):
        try:
            claims=verify_provider(body.assertion,provider_key,now=int(time.time()))
        except (ValueError,TypeError,KeyError,OverflowError,jwt.InvalidTokenError):
            raise HTTPException(401,"Invalid provider assertion") from None
        try:
            with engine.begin() as c:
                check(c)
                account=c.execute(text(f"SELECT {CONSUME}(:h,:s,:b,:exp)"),
                    {"h":sha256(claims["nonce"].encode()).hexdigest(),"s":claims["sub"],
                     "b":claims["binding"],"exp":claims["exp"]}).scalar_one()
                now=int(time.time())
                if now>=claims["exp"]:raise HTTPException(403,"Provider assertion expired")
                token=jwt.encode(dict(**account,iat=now,exp=now+MAX_LIFETIME,iss=ISSUER,aud=AUDIENCE),
                    session_key,algorithm="EdDSA",headers={"kid":KEY_ID})
            # Only deliver the signed credential after challenge consumption commits.
            return response({"access_token":token,"expires_at":now+MAX_LIFETIME,"production_authorized":False})
        except SQLAlchemyError as exc:failure(exc)
    return router

def qualify(admin,engine,provider,signer,assertion):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from .commercial_identity_token import verify,verification_keys
    from .db_security_probe import require
    from unittest.mock import patch
    from .auth import current_principal
    from .ai_api import commercial_session
    from .commercial_identity_session_lab import make_epoch_principal
    from .commercial_identity_enrollment_native_lab import NEW
    app=FastAPI()
    app.include_router(make_router(engine,provider.public_key(),signer))
    trust=verification_keys(signer.public_key().public_bytes_raw().hex())
    # Reuse only the existing GET session handler and shared identity dependency.
    # The owner connection is a fixture read bridge, not production read authority.
    app.add_api_route("/api/v1/ai/session",commercial_session,methods=["GET"])
    app.dependency_overrides[current_principal]=make_epoch_principal(trust)
    base="/api/v1/identity/credential"
    checks=0
    with patch("app.db.engine",admin),TestClient(app) as client:
        def post(path,body,status):
            nonlocal checks
            r=client.post(base+path,json=body)
            require(r.status_code==status,f"Credential HTTP expected {status}, got {r.status_code}")
            checks+=1
            return r
        post("/challenge",{"user_id":"other"},422)
        post("/exchange",{"assertion":"invalid"},401)
        challenge=post("/challenge",{},201)
        require(challenge.headers["cache-control"]=="no-store","Challenge cache policy");checks+=1
        nonce=challenge.json()["nonce"]
        signed=assertion(nonce)
        post("/exchange",{"assertion":signed,"role":"ADMIN"},422)
        post("/exchange",{"assertion":assertion(nonce,aud="foreign")},401)
        post("/exchange",{"assertion":assertion(nonce,sub="foreign")},403)
        issued=post("/exchange",{"assertion":signed},200)
        require(issued.headers["cache-control"]=="no-store" and issued.json()["production_authorized"] is False,"Session response policy");checks+=1
        claims=verify(issued.json()["access_token"],trust)
        require(claims["epoch"]==3 and claims["role"]=="PRODUCER","HTTP canonical identity mismatch");checks+=1
        post("/exchange",{"assertion":signed},403)
        session="/api/v1/ai/session"
        headers={"Authorization":"Bearer "+issued.json()["access_token"]}
        require(client.get(session).status_code==401,"Missing credential accepted");checks+=1
        result=client.get(session,headers=headers)
        require(result.status_code==200 and result.json()["user_id"]==NEW and result.json()["access_profile"]=="EPOCH_READ_ONLY" and result.json()["mutation_enabled"] is False,"Issued credential session mismatch");checks+=1
        with admin.begin() as c:
            c.execute(text("UPDATE public.users SET active=false WHERE id=:id"),{"id":NEW})
            c.execute(text("UPDATE public.commercial_identity_epochs SET epoch=4 WHERE user_id=:id"),{"id":NEW})
        require(client.get(session,headers=headers).status_code==403,"Revoked issued credential accepted");checks+=1
        with admin.begin() as c:
            c.execute(text("UPDATE public.users SET active=true WHERE id=:id"),{"id":NEW})
            c.execute(text("UPDATE public.commercial_identity_epochs SET epoch=5 WHERE user_id=:id"),{"id":NEW})
        require(client.get(session,headers=headers).status_code==403,"Old credential accepted after reactivation");checks+=1
        fresh=post("/challenge",{},201).json()
        token=post("/exchange",{"assertion":assertion(fresh["nonce"])},200).json()["access_token"]
        require(verify(token,trust)["epoch"]==5,"Fresh credential epoch mismatch");checks+=1
        require(client.get(session,headers={"Authorization":"Bearer "+token}).status_code==200,"Fresh credential rejected");checks+=1
    return checks
