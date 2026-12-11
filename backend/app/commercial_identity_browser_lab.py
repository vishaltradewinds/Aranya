"""Isolated HTTP server for actual browser-to-PostgreSQL read acceptance.

Never imported by main.py. Temporary DB, synthetic tokens, restricted reader
and tenant RLS. The single-use token file is removed by the browser harness.
"""
import json,os,time
from pathlib import Path
from secrets import token_hex
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
import jwt,uvicorn
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role
from .commercial_identity_admin_read import make_identity_read_router
from .commercial_identity_token import verification_keys,ISSUER,AUDIENCE
from .department_token import KEY_ID
from .commercial_identity_lifecycle import Request,Action

DB="aranya_identity_browser_fixture"
ROLE="aranya_identity_browser_reader"
ORG="browser-identity-org"
ACTOR="browser-identity-admin"
TARGET="browser-identity-target"
OTHER="browser-identity-approver"
TOKEN_FILE=Path("/tmp/aranya-identity-browser-tokens.json")

def fixture(c):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DB,"aranya_lab","aranya_lab"),"Wrong fixture")
    config=Config()
    config.set_main_option("script_location",str(Path(__file__).resolve().parents[1]/"alembic"))
    config.attributes["connection"]=c
    command.upgrade(config,"head")
    c.exec_driver_sql(f"REVOKE ALL ON DATABASE {DB} FROM PUBLIC")
    c.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
    password=token_hex(32)
    c.exec_driver_sql(f"CREATE ROLE {ROLE} LOGIN PASSWORD '{password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
    c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {DB} TO {ROLE}")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
    for org in (ORG,"browser-foreign-org"):
        c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:id,'Synthetic browser organization','COMMERCIAL',now())"),{"id":org})
    for uid,org,role,active in ((ACTOR,ORG,"ADMIN",True),(OTHER,ORG,"ADMIN",True),(TARGET,ORG,"PRODUCER",False),
                                ("browser-foreign-admin","browser-foreign-org","ADMIN",True),("browser-foreign-target","browser-foreign-org","PRODUCER",True)):
        c.execute(text("INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:id,:org,'Synthetic browser identity',:role,:active,now())"),
                  {"id":uid,"org":org,"role":role,"active":active})
        c.execute(text("INSERT INTO public.commercial_identity_epochs VALUES (:id,4)"),{"id":uid})
    for gid,uid,org,action,ref in (("reader-revoke",ACTOR,ORG,"REVOKE","fixture-authority"),
                                   ("reader-activate",ACTOR,ORG,"ACTIVATE","fixture-authority"),
                                   ("foreign-grant","browser-foreign-admin","browser-foreign-org","REVOKE","fixture-authority")):
        c.execute(text("""INSERT INTO public.commercial_identity_authorities
          (id,user_id,organization_id,authority_ref,scope,valid_from,valid_until,active)
          VALUES (:id,:uid,:org,:ref,:scope,now()-interval '1 hour',now()+interval '1 hour',true)"""),
          {"id":gid,"uid":uid,"org":org,"scope":action,"ref":ref})
    expires=int(time.time())+600
    for rid,org,initiator,target,action,epoch,ref in (
        ("browser-executed",ORG,ACTOR,TARGET,Action.REVOKE,3,"fixture-authority"),
        ("browser-pending",ORG,ACTOR,TARGET,Action.ACTIVATE,4,"fixture-authority"),
        ("browser-hidden",ORG,ACTOR,TARGET,Action.ACTIVATE,4,"other-authority"),
        ("browser-foreign","browser-foreign-org","browser-foreign-admin","browser-foreign-target",Action.REVOKE,4,"fixture-authority")):
        request=Request(rid,org,target,initiator,action,epoch,expires,ref)
        c.execute(text("""INSERT INTO public.commercial_identity_requests
          (id,organization_id,initiator_id,target_id,action,expected_epoch,authority_ref,request_digest,created_at,expires_at)
          VALUES (:id,:org,:actor,:target,:action,:epoch,:ref,:digest,now()-interval '1 minute',to_timestamp(:expires))"""),
          {"id":rid,"org":org,"actor":initiator,"target":target,"action":action.value,"epoch":epoch,"ref":ref,"digest":request.digest(),"expires":expires})
        if rid=="browser-executed":
            c.execute(text("INSERT INTO public.commercial_identity_approvals VALUES (:id,:actor,:digest,now()-interval '30 seconds')"),
                      {"id":rid,"actor":OTHER,"digest":request.digest()})
            c.execute(text("""INSERT INTO public.commercial_identity_execution_receipts
              (request_id,target_id,request_digest,result_digest,before_epoch,after_epoch,executed_at)
              VALUES (:id,:target,:digest,:result,3,4,now())"""),
              {"id":rid,"target":TARGET,"digest":request.digest(),"result":"b"*64})
    predicates={
        "organizations":f"id='{ORG}'",
        "users":f"organization_id='{ORG}'",
        "commercial_identity_epochs":f"EXISTS (SELECT 1 FROM public.users u WHERE u.id=user_id AND u.organization_id='{ORG}')",
        "commercial_identity_authorities":f"organization_id='{ORG}'",
        "commercial_identity_requests":f"organization_id='{ORG}'",
        "commercial_identity_approvals":f"EXISTS (SELECT 1 FROM public.commercial_identity_requests r WHERE r.id=request_id AND r.organization_id='{ORG}')",
        "commercial_identity_execution_receipts":f"EXISTS (SELECT 1 FROM public.commercial_identity_requests r WHERE r.id=request_id AND r.organization_id='{ORG}')",
    }
    for table,predicate in predicates.items():
        c.exec_driver_sql(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        c.exec_driver_sql(f"CREATE POLICY browser_fixture_read ON public.{table} FOR SELECT TO {ROLE} USING ({predicate})")
        c.exec_driver_sql(f"GRANT SELECT ON public.{table} TO {ROLE}")
    return password

def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test" and engine.dialect.name=="postgresql","Disposable lab required")
    with engine.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM pg_database WHERE datname=:db",{"db":DB})==0,"Fixture database exists")
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":ROLE})==0,"Fixture role exists")
    created=False
    role_created=False
    owner=None
    reader=None
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            identity(c)
            c.exec_driver_sql(f"CREATE DATABASE {DB} TEMPLATE template0")
        created=True
        owner=create_engine(engine.url.set(database=DB),poolclass=NullPool,hide_parameters=True)
        with owner.begin() as c:
            pw=fixture(c)
        role_created=True
        reader=create_engine(owner.url.set(username=ROLE,password=pw),poolclass=NullPool,hide_parameters=True)
        with reader.begin() as c:
            check_runtime_role(c)
            require(scalar(c,"SELECT count(*) FROM public.organizations")==1,"RLS tenant leak")
            require(scalar(c,"SELECT count(*) FROM public.commercial_identity_requests")==3,"RLS request leak")
            expect_sqlstate(c,"UPDATE public.users SET active=true WHERE false","42501")
            expect_sqlstate(c,"INSERT INTO public.commercial_identity_approvals SELECT * FROM public.commercial_identity_approvals WHERE false","42501")
            expect_sqlstate(c,"SET ROLE aranya_lab","42501")
        key=Ed25519PrivateKey.generate()
        trust=verification_keys(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex())
        def token(**overrides):
            now=int(time.time())
            claims=dict(sub=ACTOR,org=ORG,role="ADMIN",epoch=4,iat=now,exp=now+300,iss=ISSUER,aud=AUDIENCE)
            claims.update(overrides)
            return jwt.encode(claims,key,algorithm="EdDSA",headers={"kid":KEY_ID})
        tokens={"valid":token(),"stale":token(epoch=3),"foreign":token(sub="browser-foreign-admin",org="browser-foreign-org")}
        fd=os.open(TOKEN_FILE,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as output:
            json.dump(tokens,output)
        app=FastAPI()
        app.add_middleware(CORSMiddleware,allow_origins=["http://127.0.0.1:3000"],allow_methods=["GET"],allow_headers=["Authorization"])
        app.include_router(make_identity_read_router(reader,trust,snapshot_lab=True))
        @app.get("/health/ready")
        def ready():
            return {"ready":True}
        uvicorn.run(app,host="0.0.0.0",port=8000,access_log=False,log_level="warning")
    finally:
        TOKEN_FILE.unlink(missing_ok=True)
        if reader is not None: reader.dispose()
        if owner is not None: owner.dispose()
        if created:
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
                identity(c)
                c.exec_driver_sql(f"DROP DATABASE {DB}")
        if role_created:
            with engine.begin() as c:
                identity(c)
                c.exec_driver_sql(f"DROP ROLE {ROLE}")

if __name__=="__main__":
    main()
