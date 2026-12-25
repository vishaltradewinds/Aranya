"""Live restricted grant service for disposable Chromium qualification only."""
import os,json,time
from pathlib import Path
from secrets import token_hex
import jwt,uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine,text
from sqlalchemy.pool import NullPool
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .commercial_identity_canonical_probe import setup,OWNER as ID_OWNER,EXEC as ID_EXEC
from .commercial_review_grant_native_lab import DATABASE,OWNER,EXEC,REVIEW,A,ORG,B,BORG,R,REF,install as install_reference
from .commercial_review_grant_canonical_execution_lab import install as install_canonical,FIRST,NEW,AUTH,VER,REC,FN,seed_request
from .commercial_review_grant_admin_http_lab import ROLE,install as install_admin,make_router
from .commercial_identity_token import verification_keys,ISSUER,AUDIENCE
from .department_token import KEY_ID
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role

TOKEN_FILE=Path("/tmp/aranya-reviewer-grant-browser.json")
ROLES=(ROLE,REVIEW,EXEC,OWNER,ID_EXEC,ID_OWNER)

def fixture_engine():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Disposable lab required")
    with engine.connect() as c:identity(c)
    return create_engine(engine.url.set(database=DATABASE),poolclass=NullPool,hide_parameters=True)

def authority(active):
    require(type(active) is bool,"Boolean fixture state required")
    owner=fixture_engine()
    try:
        with owner.begin() as c:
            require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
            require(c.execute(text(f"UPDATE {AUTH} SET active=:active WHERE actor_id=:actor AND task_id=:task"),
                    {"active":active,"actor":B,"task":FIRST}).rowcount==2,"Fixture authority missing")
    finally:owner.dispose()

def state(active,version):
    owner=fixture_engine()
    try:
        with owner.connect() as c:
            require(tuple(c.execute(text(f"""SELECT g.active,v.version,(SELECT count(*) FROM {REC} r WHERE r.task_id=g.task_id AND r.reviewer_id=g.reviewer_id)
                FROM public.commercial_task_review_grants g JOIN {VER} v USING(task_id,reviewer_id)
                WHERE g.task_id=:t AND g.reviewer_id=:r"""),{"t":FIRST,"r":R}).one())==(active,version,version),"Grant browser state mismatch")
    finally:owner.dispose()

def prepare_documentary_history(owner,executor,reviewer):
    """Actual committed synthetic issue, documentary review, then revocation."""
    from .commercial_review_grant_interlock_lab import install as install_review,LINK
    from .commercial_review_grant_lifecycle import Action,Grant
    from .commercial_review_grant_native_lab import SCHEMA
    doc=SCHEMA+".browser_documentary_review"
    outcome="browser-history-outcome"
    with owner.begin() as c:
        digest=install_review(c,TASK=NEW,DOC=doc,PACKET=SCHEMA+".browser_documentary_packet",
            OUTCOME=outcome,EVIDENCE=("browser-history-document","browser-history-photo"),canonical=True)
    seed_request(owner,"browser-history-issue",Action.ISSUE,0,False)
    with executor.begin() as c:
        require(scalar(c,f"SELECT {FN}('browser-history-issue')")==1,"Historical issue failed")
    with reviewer.begin() as c:
        check_runtime_role(c)
        require(scalar(c,f"SELECT {doc}(:o,:d,'Synthetic browser review')",{"o":outcome,"d":digest})=="DOCUMENTED","Documentary review failed")
    seed_request(owner,"browser-history-revoke",Action.REVOKE,1,True)
    with executor.begin() as c:
        require(scalar(c,f"SELECT {FN}('browser-history-revoke')")==2,"Historical revocation failed")
    with owner.connect() as c:
        require(tuple(c.execute(text(f"""SELECT l.grant_version,l.grant_digest,v.version,g.active
            FROM {LINK} l JOIN {VER} v USING(task_id,reviewer_id)
            JOIN public.commercial_task_review_grants g USING(task_id,reviewer_id)
            WHERE l.outcome_id=:o"""),{"o":outcome}).one())==
            (1,Grant(NEW,R,BORG,True,REF,1,True).digest(),2,False),"Historical browser fixture mismatch")

def main(*,governed_dashboard=False):
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Disposable lab required")
    with engine.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM pg_database WHERE datname=:db",{"db":DATABASE})==0,"Existing database")
        for role in ROLES:
            require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Existing role")
    created=False;roles=False;owner=None;service=None;executor=None
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            identity(c);c.exec_driver_sql(f"CREATE DATABASE {DATABASE} TEMPLATE template0")
        created=True
        owner=fixture_engine()
        ep,rp,sp=(token_hex(32) for _ in range(3))
        with owner.begin() as c:
            c.exec_driver_sql(f"REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC")
            c.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            cfg=Config();cfg.set_main_option("script_location",str(Path(__file__).resolve().parents[1]/"alembic"))
            cfg.attributes["connection"]=c;command.upgrade(cfg,"head")
            setup(c,direct=True)
            c.execute(text("INSERT INTO public.commercial_identity_epochs VALUES (:actor,2)"),{"actor":A})
            install_reference(c,ep,rp)
            install_canonical(c)
        roles=True
        executor=create_engine(owner.url.set(username=EXEC,password=ep),poolclass=NullPool,hide_parameters=True)
        if not governed_dashboard:
            reviewer=create_engine(owner.url.set(username=REVIEW,password=rp),poolclass=NullPool,hide_parameters=True)
            try:prepare_documentary_history(owner,executor,reviewer)
            finally:reviewer.dispose()
        with owner.begin() as c:install_admin(c,sp)
        service=create_engine(owner.url.set(username=ROLE,password=sp),poolclass=NullPool,hide_parameters=True)
        with service.begin() as c:
            check_runtime_role(c)
            expect_sqlstate(c,"SELECT * FROM public.commercial_review_grant_requests","42501")
            expect_sqlstate(c,"UPDATE public.commercial_task_review_grants SET active=true WHERE false","42501")
        with executor.begin() as c:
            check_runtime_role(c)
            expect_sqlstate(c,"SELECT * FROM public.commercial_review_grant_receipts","42501")
        key=Ed25519PrivateKey.generate()
        trust=verification_keys(key.public_key().public_bytes_raw().hex())
        def token(actor,org,epoch=2):
            now=int(time.time())
            return jwt.encode(dict(sub=actor,org=org,role="ADMIN",epoch=epoch,iat=now,exp=now+300,iss=ISSUER,aud=AUDIENCE),
                              key,algorithm="EdDSA",headers={"kid":KEY_ID})
        fd=os.open(TOKEN_FILE,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:json.dump(dict(a=token(A,ORG),b=token(B,BORG),stale=token(A,ORG,1),
             foreign=token(A,"foreign"),task=FIRST,history_task=NEW,reviewer=R,ref=REF),f)
        del key
        app=FastAPI()
        app.add_middleware(CORSMiddleware,allow_origins=["http://127.0.0.1:3000"],allow_methods=["GET","POST"],allow_headers=["Authorization","Content-Type"])
        app.include_router(make_router(service,trust,executor,governed_dashboard=governed_dashboard))
        @app.get("/api/v1/platform/capabilities")
        def lab_capabilities():
            # The browser lab is an isolated synthetic fixture. Advertise only
            # the UI capabilities needed to render its qualification panels;
            # this response is not an authorization grant.
            def available(reason):
                return {"available":True,"mode":"simulation","reason":reason}
            def unavailable(reason):
                return {"available":False,"mode":"unavailable","reason":reason}
            features={name:unavailable("Not mounted in this isolated reviewer-grant fixture.") for name in (
                "forest_context","forest_observations","forest_advanced_workspaces",
                "credential_challenge_exchange")}
            features["reviewer_grant_administration"]=available("Synthetic reviewer-grant browser fixture; rendering only, not an authorization grant.")
            features["economy_workflows"]=available("Synthetic reviewer-grant browser fixture.")
            features["economy_identity_administration"]=available("Synthetic reviewer-grant browser fixture.")
            return {
                "contract":"ARANYA-CAPABILITIES/1","api_version":"0.6.0",
                "runtime":{"environment":"test","application_domain":"combined_lab","simulation":True,"release_state":"HOLD"},
                "domains":{"forest":True,"economy":True},"features":features,
                "authorization_notice":"Synthetic fixture only; capabilities do not grant authorization."
            }
        @app.get("/health/ready")
        def ready():return {"ready":True}
        uvicorn.run(app,host="0.0.0.0",port=8000,access_log=False,log_level="warning")
    finally:
        TOKEN_FILE.unlink(missing_ok=True)
        for conn in (executor,service,owner):
            if conn is not None:conn.dispose()
        if created:
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
                identity(c);c.exec_driver_sql(f"DROP DATABASE {DATABASE}")
        if roles:
            with engine.begin() as c:
                identity(c)
                # Preflight required all fixture roles absent. A failed
                # startup may roll back admin-role installation; still clean
                # up the other committed roles without masking the failure.
                for role in ROLES:c.exec_driver_sql(f"DROP ROLE IF EXISTS {role}")
                for role in ROLES:
                    require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Fixture role cleanup failed")
if __name__=="__main__":
    import sys
    require(sys.argv[1:] in ([],["--governed"]),"Unexpected browser mode")
    main(governed_dashboard=sys.argv[1:]==["--governed"])
