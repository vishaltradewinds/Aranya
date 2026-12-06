"""Disposable dual-administrator browser fixture for canonical enrollment."""
import os,json,time
from secrets import token_hex
from pathlib import Path
from hashlib import sha256
import jwt,uvicorn
from fastapi import FastAPI,Depends,HTTPException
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
from .commercial_identity_credential_native_lab import install as install_credential,ROLE as ISSUER_ROLE,SUBJECT
from .commercial_identity_credential_http_lab import make_router as make_credential_router
from .commercial_identity_credential_lab import PROVIDER_ISSUER,PROVIDER_AUDIENCE,PROVIDER_KID,TTL,binding_valid
from .commercial_identity_session_lab import make_epoch_principal
from .commercial_identity import active_commercial_principal,assert_current_commercial_identity
from .ai_api import commercial_session
from .auth import Principal
from sqlalchemy.exc import SQLAlchemyError

TOKEN_FILE=Path("/tmp/aranya-governed-admin-browser.json")
TARGET="canonical-browser-enrollment"
BINDING=sha256(b"canonical-browser-synthetic-proof").hexdigest()
SESSION_READER="aranya_governed_browser_session_reader"
PROVIDER_FILE=Path("/tmp/aranya-governed-synthetic-provider.key")

def assertion(nonce):
    """Local test operator only, never a signing endpoint or real provider."""
    from .db import RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test" and binding_valid(nonce),"Synthetic provider only")
    owner=fixture_engine()
    try:
        from .commercial_identity_credential_native_lab import CHALLENGE
        with owner.connect() as c:
            require(scalar(c,f"SELECT count(*) FROM {CHALLENGE} WHERE nonce_hash=:h AND consumed_at IS NULL AND expires_at>clock_timestamp()",{"h":sha256(nonce.encode()).hexdigest()})==1,"Unknown or expired challenge")
    finally:owner.dispose()
    key=Ed25519PrivateKey.from_private_bytes(PROVIDER_FILE.read_bytes())
    now=int(time.time())
    return jwt.encode(dict(iss=PROVIDER_ISSUER,aud=PROVIDER_AUDIENCE,sub=SUBJECT,binding=BINDING,
        nonce=nonce,iat=now,exp=now+TTL,purpose="SESSION_EXCHANGE"),key,algorithm="EdDSA",headers={"kid":PROVIDER_KID})

def install_reader(c,password):
    c.exec_driver_sql(f"CREATE ROLE {SESSION_READER} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
    c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {DATABASE} TO {SESSION_READER}")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {SESSION_READER}")
    for table,columns,predicate in (
        ("users","id,organization_id,role,active",f"id='{TARGET}' AND organization_id='{ORG}'"),
        ("organizations","id,org_type",f"id='{ORG}'"),
        ("commercial_identity_epochs","user_id,epoch",f"user_id='{TARGET}'")):
        c.exec_driver_sql(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        c.exec_driver_sql(f"CREATE POLICY credential_browser_read ON public.{table} FOR SELECT TO {SESSION_READER} USING ({predicate})")
        c.exec_driver_sql(f"GRANT SELECT({columns}) ON public.{table} TO {SESSION_READER}")
        # Existing non-login canonical owner must retain its scoped routine
        # visibility after enabling RLS for the separate read login.
        c.exec_driver_sql(f"CREATE POLICY credential_browser_owner ON public.{table} TO {OWNER} USING (true) WITH CHECK (true)")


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
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:o,:e,:h,:i,:r)",{"o":OWNER,"e":EXEC,"h":HTTP_ROLE,"i":ISSUER_ROLE,"r":SESSION_READER})==0,"Existing role")
    created=False;roles=False;owner=None;service=None;issuer=None;reader=None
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
            issuer_password=token_hex(32);reader_password=token_hex(32)
            install_credential(c,issuer_password,fixture_binding=BINDING)
            install_reader(c,reader_password)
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
        issuer=create_engine(owner.url.set(username=ISSUER_ROLE,password=issuer_password),poolclass=NullPool,hide_parameters=True)
        reader=create_engine(owner.url.set(username=SESSION_READER,password=reader_password),poolclass=NullPool,hide_parameters=True)
        with reader.begin() as c:
            check_runtime_role(c)
            require(scalar(c,"SELECT count(id) FROM public.users")==0,"Unenrolled reader has visible users")
            expect_sqlstate(c,"UPDATE public.users SET active=true WHERE false","42501")
            expect_sqlstate(c,"SELECT * FROM public.commercial_identity_bindings","42501")
        with issuer.begin() as c:
            check_runtime_role(c)
            expect_sqlstate(c,"SELECT * FROM public.users","42501")
        provider=Ed25519PrivateKey.generate()
        provider_public=provider.public_key()
        fd=os.open(PROVIDER_FILE,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as f:f.write(provider.private_bytes_raw())
        del provider
        signer=Ed25519PrivateKey.generate()
        stakeholder_trust=verification_keys(signer.public_key().public_bytes_raw().hex())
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
        app.include_router(make_credential_router(issuer,provider_public,signer))
        verifier=make_epoch_principal(stakeholder_trust)
        def current_stakeholder(principal:Principal=Depends(verifier)):
            try:
                with reader.connect() as c:
                    assert_current_commercial_identity(c,principal)
            except SQLAlchemyError:
                raise HTTPException(503,"Identity unavailable") from None
            return principal
        app.dependency_overrides[active_commercial_principal]=current_stakeholder
        app.add_api_route("/api/v1/ai/session",commercial_session,methods=["GET"])
        @app.get("/health/ready")
        def ready():return {"ready":True}
        uvicorn.run(app,host="0.0.0.0",port=8000,access_log=False,log_level="warning")
    finally:
        TOKEN_FILE.unlink(missing_ok=True);PROVIDER_FILE.unlink(missing_ok=True)
        if issuer is not None:issuer.dispose()
        if reader is not None:reader.dispose()
        if service is not None:service.dispose()
        if owner is not None:owner.dispose()
        if created:
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
                identity(c);c.exec_driver_sql(f"DROP DATABASE {DATABASE}")
        if roles:
            with engine.begin() as c:
                identity(c)
                for role in (ISSUER_ROLE,SESSION_READER,HTTP_ROLE,EXEC,OWNER):c.exec_driver_sql(f"DROP ROLE {role}")
if __name__=="__main__":main()
