"""Disposable dual-administrator browser fixture for canonical enrollment."""
import os,json,time
from pathlib import Path
from hashlib import sha256
import jwt,uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text,create_engine
from sqlalchemy.pool import NullPool
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from .commercial_identity_canonical_probe import DATABASE,OWNER,EXEC,HTTP_ROLE,ORG,A,B,T,setup,setup_http
from .commercial_identity_request_native_lab import install as install_requests,make_router
from .commercial_identity_enrollment_native_lab import install as install_enrollment,install_invitation_workflow
from .commercial_identity_dashboard_native_lab import install as install_dashboard
from .commercial_identity_execution_http_lab import make_execution_router
from .commercial_identity_token import verification_keys,ISSUER,AUDIENCE
from .department_token import KEY_ID
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role

TOKEN_FILE=Path("/tmp/aranya-governed-admin-browser.json")
TARGET="canonical-browser-enrollment"
BINDING=sha256(b"canonical-browser-synthetic-proof").hexdigest()

def fixture_engine():
    from .db import RUNTIME,engine
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Disposable lab required")
    with engine.connect() as c:identity(c)
    return create_engine(engine.url.set(database=DATABASE),poolclass=NullPool,hide_parameters=True)

def proof():
    """Separate synthetic verifier; not an HTTP administrator endpoint."""
    owner=fixture_engine()
    try:
        with owner.begin() as c:
            require(scalar(c,"SELECT current_database()")==DATABASE,"Wrong fixture")
            rid=c.execute(text("""SELECT id FROM public.commercial_identity_requests
              WHERE target_id=:target AND action='INVITE' AND identity_binding=:binding
              AND organization_id=:org AND initiator_id=:actor"""),{"target":TARGET,"binding":BINDING,"org":ORG,"actor":A}).scalar_one()
            c.execute(text("""INSERT INTO public.commercial_identity_enrollment_proofs
              (request_id,binding,provider_reference,verified_at,valid_until,revoked)
              VALUES (:rid,:binding,'synthetic-browser-proof',now(),now()+interval '1 hour',false)"""),{"rid":rid,"binding":BINDING})
    finally:owner.dispose()

def state(active,epoch,receipts):
    owner=fixture_engine()
    try:
        with owner.begin() as c:
            require(tuple(c.execute(text("""SELECT u.active,e.epoch,u.role,
              (SELECT count(*) FROM public.commercial_identity_execution_receipts WHERE target_id=u.id),
              (SELECT count(*) FROM public.commercial_identity_bindings WHERE user_id=u.id)
              FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id
              WHERE u.id=:id"""),{"id":TARGET}).one())==(active,epoch,"FPO",receipts,1),"Browser lifecycle mismatch")
            for sql in ("UPDATE public.commercial_identity_execution_receipts SET executed_at=executed_at WHERE target_id='"+TARGET+"'",
                        "DELETE FROM public.commercial_identity_execution_receipts WHERE target_id='"+TARGET+"'"):
                expect_sqlstate(c,sql,"23514")
    finally:owner.dispose()

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Disposable lab required")
    with engine.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM pg_database WHERE datname=:db",{"db":DATABASE})==0,"Existing database")
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:o,:e,:h)",{"o":OWNER,"e":EXEC,"h":HTTP_ROLE})==0,"Existing role")
    created=False;roles=False;owner=None;service=None
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            identity(c);c.exec_driver_sql(f"CREATE DATABASE {DATABASE} TEMPLATE template0")
        created=True
        owner=fixture_engine()
        with owner.begin() as c:
            c.exec_driver_sql(f"REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC")
            c.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            config=Config();config.set_main_option("script_location",str(Path(__file__).resolve().parents[1]/"alembic"))
            config.attributes["connection"]=c
            command.upgrade(config,"head")
            setup(c,direct=True)
            password,_=setup_http(c)
            install_requests(c);install_enrollment(c);install_invitation_workflow(c);install_dashboard(c)
            for actor in (A,B):
                for action in ("INVITE","ACTIVATE"):
                    c.execute(text("""INSERT INTO public.commercial_identity_authorities
                      (id,user_id,organization_id,authority_ref,scope,valid_from,valid_until,active)
                      VALUES (:id,:actor,:org,'fixture-authority',:action,now()-interval '1 hour',now()+interval '1 hour',true)"""),
                      {"id":actor+"-"+action.lower(),"actor":actor,"org":ORG,"action":action})
        roles=True
        service=create_engine(owner.url.set(username=HTTP_ROLE,password=password),poolclass=NullPool,hide_parameters=True)
        with service.begin() as c:
            check_runtime_role(c)
            expect_sqlstate(c,"SELECT * FROM public.commercial_identity_requests","42501")
            expect_sqlstate(c,"UPDATE public.users SET active=true WHERE false","42501")
            expect_sqlstate(c,"INSERT INTO public.commercial_identity_enrollment_proofs SELECT * FROM public.commercial_identity_enrollment_proofs WHERE false","42501")
        key=Ed25519PrivateKey.generate()
        trust=verification_keys(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex())
        def token(actor,epoch=2,org=ORG):
            now=int(time.time())
            return jwt.encode(dict(sub=actor,org=org,role="ADMIN",epoch=epoch,iat=now,exp=now+300,iss=ISSUER,aud=AUDIENCE),key,algorithm="EdDSA",headers={"kid":KEY_ID})
        fd=os.open(TOKEN_FILE,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:json.dump({"a":token(A),"b":token(B),"stale":token(A,1),"foreign":token(A,org="foreign"),"target":TARGET,"binding":BINDING},f)
        del key
        app=FastAPI()
        app.add_middleware(CORSMiddleware,allow_origins=["http://127.0.0.1:3000"],allow_methods=["GET","POST"],allow_headers=["Authorization","Content-Type"])
        app.include_router(make_router(service,trust,enrollment_lab=True))
        app.include_router(make_execution_router(service,trust,enrollment_lab=True))
        @app.get("/health/ready")
        def ready():return {"ready":True}
        uvicorn.run(app,host="0.0.0.0",port=8000,access_log=False,log_level="warning")
    finally:
        TOKEN_FILE.unlink(missing_ok=True)
        if service is not None:service.dispose()
        if owner is not None:owner.dispose()
        if created:
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
                identity(c);c.exec_driver_sql(f"DROP DATABASE {DATABASE}")
        if roles:
            with engine.begin() as c:
                identity(c)
                for role in (HTTP_ROLE,EXEC,OWNER):c.exec_driver_sql(f"DROP ROLE {role}")
if __name__=="__main__":main()
