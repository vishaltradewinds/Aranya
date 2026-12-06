"""Disposable canonical 0029 lifecycle execution qualification.

Rollback-only role probe and isolated direct-login database. Synthetic authority
only; no production routine, enrollment, API mount or grant is installed.
"""
import json
from pathlib import Path
from secrets import token_hex
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor
from alembic import command
from alembic.config import Config
from sqlalchemy import text,create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from .schema_readiness import check_runtime_role
from .db_security_probe import identity, require, scalar, expect_sqlstate
from .commercial_identity_lifecycle import Request, Action

SCHEMA="aranya_canonical_identity_probe"
OWNER="aranya_canonical_identity_owner"
EXEC="aranya_canonical_identity_exec"
ORG="canonical-probe-org"
A,B,T="canonical-probe-a","canonical-probe-b","canonical-probe-target"
FN=SCHEMA+".execute_transition"
DATABASE="aranya_canonical_identity_fixture"
HTTP_ROLE="aranya_canonical_identity_http"
HTTP_FN=SCHEMA+".execute_http"

def setup(c, *, direct=False):
    if direct:
        require(tuple(c.execute(text('SELECT current_database(),current_user,session_user')).one())==(DATABASE,'aranya_lab','aranya_lab'),'Wrong disposable identity database')
        require(160000<=int(scalar(c,'SHOW server_version_num'))<170000,'PostgreSQL 16 required')
    else:
        identity(c)
    require(scalar(c,"SELECT to_regnamespace(:s) IS NULL",{"s":SCHEMA}),"Probe schema exists")
    for role in (OWNER,EXEC):
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Probe role exists")
        c.exec_driver_sql(f"CREATE ROLE {role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
    c.exec_driver_sql(f"CREATE SCHEMA {SCHEMA} AUTHORIZATION {OWNER}")
    c.exec_driver_sql(f"REVOKE ALL ON SCHEMA {SCHEMA} FROM PUBLIC")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {EXEC}")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {OWNER}")
    c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:org,'Synthetic canonical probe','COMMERCIAL',now())"),{"org":ORG})
    for uid,role in ((A,"ADMIN"),(B,"ADMIN"),(T,"PRODUCER")):
        c.execute(text("INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:id,:org,'Synthetic canonical probe',:role,true,now())"),{"id":uid,"org":ORG,"role":role})
    c.execute(text("INSERT INTO public.commercial_identity_epochs VALUES (:id,3)"),{"id":T})
    for uid in (A,B):
        c.execute(text("""INSERT INTO public.commercial_identity_authorities
            (id,user_id,organization_id,authority_ref,scope,valid_from,valid_until,active)
            VALUES (:id,:uid,:org,'fixture-authority','REVOKE',now()-interval '1 hour',now()+interval '1 hour',true)"""),
            {"id":uid+"-grant","uid":uid,"org":ORG})
    expires=int(scalar(c,"SELECT floor(extract(epoch FROM clock_timestamp()))::bigint"))+300
    for rid,approver,digest_ok in (("canonical-probe-r",B,True),("canonical-probe-self",A,True),
                                   ("canonical-probe-forged",B,False),("canonical-probe-unapproved",None,True)):
        req=Request(rid,ORG,T,A,Action.REVOKE,3,expires,"fixture-authority")
        digest=req.digest() if digest_ok else "a"*64
        c.execute(text("""INSERT INTO public.commercial_identity_requests
            (id,organization_id,initiator_id,target_id,action,expected_epoch,authority_ref,request_digest,created_at,expires_at)
            VALUES (:id,:org,:a,:target,'REVOKE',3,'fixture-authority',:digest,now(),to_timestamp(:expires))"""),
            {"id":rid,"org":ORG,"a":A,"target":T,"digest":digest,"expires":expires})
        if approver:
            c.execute(text("""INSERT INTO public.commercial_identity_approvals
                (request_id,approver_id,request_digest,approved_at)
                VALUES (:id,:b,:digest,clock_timestamp())"""),{"id":rid,"b":approver,"digest":digest})
    # FOR UPDATE/SHARE row locking requires UPDATE privilege on a column.
    # The non-login owner receives no request/approval mutation privileges.
    c.exec_driver_sql(f"GRANT SELECT ON public.users,public.organizations,public.commercial_identity_epochs,public.commercial_identity_authorities,public.commercial_identity_requests,public.commercial_identity_approvals,public.commercial_identity_execution_receipts TO {OWNER}")
    c.exec_driver_sql(f"GRANT UPDATE(active) ON public.users,public.commercial_identity_authorities TO {OWNER}")
    c.exec_driver_sql(f"GRANT UPDATE(epoch) ON public.commercial_identity_epochs TO {OWNER}")
    c.exec_driver_sql(f"GRANT UPDATE(org_type) ON public.organizations TO {OWNER}")
    c.exec_driver_sql(f"GRANT INSERT ON public.commercial_identity_execution_receipts TO {OWNER}")
    c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_id text) RETURNS bigint
        LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $canonical_body$
        DECLARE q record; a record; n integer; canonical text; next_epoch bigint; result_hash text;
        BEGIN
          PERFORM pg_advisory_xact_lock(hashtextextended(p_id,0));
          SELECT * INTO q FROM public.commercial_identity_requests WHERE id=p_id AND organization_id='{ORG}';
          IF NOT FOUND OR q.action NOT IN ('ACTIVATE','REVOKE') OR q.expected_epoch IS NULL
             OR q.expires_at<=clock_timestamp() OR q.created_at>clock_timestamp()
             OR EXISTS(SELECT 1 FROM public.commercial_identity_execution_receipts WHERE request_id=p_id)
             THEN RAISE EXCEPTION 'Request unavailable' USING ERRCODE='42501'; END IF;
          -- Restrict this digest proof to ASCII synthetic IDs and references.
          IF q.id !~ '^[a-z0-9-]+$' OR q.organization_id !~ '^[a-z0-9-]+$'
             OR q.target_id !~ '^[a-z0-9-]+$' OR q.initiator_id !~ '^[a-z0-9-]+$'
             OR q.authority_ref !~ '^[a-z0-9-]+$'
             OR extract(epoch FROM q.expires_at)<>floor(extract(epoch FROM q.expires_at))
             THEN RAISE EXCEPTION 'Unsupported fixture digest' USING ERRCODE='42501'; END IF;
          canonical := '{{"action":'||to_json(q.action)::text||',"authority_ref":'||to_json(q.authority_ref)::text||
             ',"expected_version":'||q.expected_epoch::text||',"expires_at":'||extract(epoch FROM q.expires_at)::bigint::text||
             ',"initiator_id":'||to_json(q.initiator_id)::text||',"organization_id":'||to_json(q.organization_id)::text||
             ',"request_id":'||to_json(q.id)::text||',"schema":"aranya.identity.lifecycle.v1","target_id":'||to_json(q.target_id)::text||'}}';
          IF encode(sha256(convert_to(canonical,'UTF8')),'hex')<>q.request_digest
             THEN RAISE EXCEPTION 'Digest mismatch' USING ERRCODE='42501'; END IF;
          SELECT * INTO a FROM public.commercial_identity_approvals WHERE request_id=p_id AND request_digest=q.request_digest;
          IF NOT FOUND OR a.approver_id IN (q.initiator_id,q.target_id)
             OR a.approved_at<q.created_at OR a.approved_at>=q.expires_at OR a.approved_at>clock_timestamp()
             THEN RAISE EXCEPTION 'Independent approval required' USING ERRCODE='42501'; END IF;
          PERFORM id FROM public.users WHERE id IN(q.initiator_id,a.approver_id,q.target_id) ORDER BY id FOR UPDATE;
          PERFORM id FROM public.organizations WHERE id=q.organization_id AND org_type<>'FOREST_DEPARTMENT' FOR SHARE;
          IF NOT FOUND THEN RAISE EXCEPTION 'Invalid organization' USING ERRCODE='42501'; END IF;
          PERFORM id FROM public.commercial_identity_authorities WHERE user_id IN(q.initiator_id,a.approver_id)
             AND organization_id=q.organization_id ORDER BY id FOR SHARE;
          SELECT count(DISTINCT u.id) INTO n FROM public.users u
             JOIN public.commercial_identity_authorities g ON g.user_id=u.id AND g.organization_id=u.organization_id
             WHERE u.id IN(q.initiator_id,a.approver_id) AND u.active AND u.role='ADMIN'
             AND u.organization_id=q.organization_id AND g.active AND g.scope=q.action AND g.authority_ref=q.authority_ref
             AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp();
          IF n<>2 OR q.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'Authority invalid' USING ERRCODE='42501'; END IF;
          UPDATE public.commercial_identity_epochs SET epoch=epoch+1 WHERE user_id=q.target_id AND epoch=q.expected_epoch
             AND epoch<2147483647 RETURNING epoch INTO next_epoch;
          IF NOT FOUND THEN RAISE EXCEPTION 'Stale epoch' USING ERRCODE='42501'; END IF;
          UPDATE public.users SET active=(q.action='ACTIVATE') WHERE id=q.target_id AND organization_id=q.organization_id
             AND active=(q.action='REVOKE') AND role IN ('PRODUCER','FPO','AGGREGATOR','PROCESSOR','BUYER','TRANSPORTER','WAREHOUSE','COMPLIANCE','RESEARCH');
          IF NOT FOUND THEN RAISE EXCEPTION 'Invalid target' USING ERRCODE='42501'; END IF;
          result_hash:=encode(sha256(convert_to(q.request_digest||':'||next_epoch::text||':'||q.action,'UTF8')),'hex');
          INSERT INTO public.commercial_identity_execution_receipts(request_id,target_id,request_digest,result_digest,before_epoch,after_epoch,executed_at)
             VALUES(p_id,q.target_id,q.request_digest,result_hash,q.expected_epoch,next_epoch,clock_timestamp());
          RETURN next_epoch;
        END $canonical_body$""")
    c.exec_driver_sql(f"ALTER FUNCTION {FN}(text) OWNER TO {OWNER}")
    c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {FN}(text) FROM PUBLIC")
    c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {FN}(text) TO {EXEC}")

def run(engine):
    checks=0
    with engine.connect() as c:
        tx=c.begin()
        try:
            setup(c)
            def state():
                return tuple(c.execute(text("""SELECT
                    (SELECT active FROM public.users WHERE id=:t),
                    (SELECT epoch FROM public.commercial_identity_epochs WHERE user_id=:t),
                    (SELECT count(*) FROM public.commercial_identity_execution_receipts WHERE target_id=:t)"""),{"t":T}).one())
            def restricted():
                c.exec_driver_sql(f"SET LOCAL ROLE {EXEC}")
            def reset():
                c.exec_driver_sql("RESET ROLE")
            restricted()
            require(scalar(c,"SELECT current_user")==EXEC,"Wrong execution role")
            checks+=1
            for sql in (
                "SELECT * FROM public.users",
                "UPDATE public.users SET active=false WHERE false",
                "UPDATE public.commercial_identity_epochs SET epoch=0 WHERE false",
                "UPDATE public.commercial_identity_authorities SET active=true WHERE false",
                "INSERT INTO public.commercial_identity_approvals SELECT * FROM public.commercial_identity_approvals WHERE false",
                "INSERT INTO public.commercial_identity_execution_receipts SELECT * FROM public.commercial_identity_execution_receipts WHERE false",
                "DELETE FROM public.commercial_identity_requests WHERE false",
                f"SET ROLE {OWNER}",
                f"SELECT {FN}('unknown')",
                f"SELECT {FN}('canonical-probe-self')",
                f"SELECT {FN}('canonical-probe-forged')",
                f"SELECT {FN}('canonical-probe-unapproved')",
            ):
                # SET ROLE can succeed from superuser session even after SET ROLE;
                # exclude that test in rollback-only profile.
                if sql.startswith("SET ROLE "):
                    continue
                expect_sqlstate(c,sql,"42501")
                checks+=1
            reset()
            require(state()==(True,3,0),"Denied transition changed state")
            checks+=1
            for sql in (
                f"UPDATE public.users SET active=false WHERE id='{B}'",
                f"UPDATE public.commercial_identity_authorities SET active=false WHERE user_id='{A}'",
                f"UPDATE public.commercial_identity_epochs SET epoch=4 WHERE user_id='{T}'",
            ):
                nested=c.begin_nested()
                c.exec_driver_sql(sql)
                restricted()
                expect_sqlstate(c,f"SELECT {FN}('canonical-probe-r')","42501")
                reset()
                nested.rollback()
                require(state()==(True,3,0),"Denied transition leaked state")
                checks+=1
            nested=c.begin_nested()
            restricted()
            require(scalar(c,f"SELECT {FN}('canonical-probe-r')")==4,"Canonical execution failed")
            reset()
            require(state()==(False,4,1),"Canonical execution not atomic")
            nested.rollback()
            require(state()==(True,3,0),"Rollback failed")
            checks+=3
            restricted()
            require(scalar(c,f"SELECT {FN}('canonical-probe-r')")==4,"Canonical execution failed")
            expect_sqlstate(c,f"SELECT {FN}('canonical-probe-r')","42501")
            reset()
            require(state()==(False,4,1),"Replay changed state")
            checks+=3
        finally:
            tx.rollback()
    with engine.connect() as c:
        identity(c)
        require(scalar(c,"SELECT to_regnamespace(:s) IS NULL",{"s":SCHEMA}),"Schema leaked")
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:o,:e)",{"o":OWNER,"e":EXEC})==0,"Roles leaked")
        require(scalar(c,"SELECT count(*) FROM public.users WHERE organization_id=:org",{"org":ORG})==0,"Users leaked")
        require(scalar(c,"SELECT count(*) FROM public.commercial_identity_requests WHERE organization_id=:org",{"org":ORG})==0,"Requests leaked")
        checks+=4
    return {"canonical_identity_execution_checks":checks,"rollback_only":True,"direct_login_qualified":False,"production_authorized":False}

def setup_http(c):
    """Dedicated HTTP service login; only its actor-bound wrapper is granted."""
    pw=token_hex(32)
    c.exec_driver_sql(f"CREATE ROLE {HTTP_ROLE} LOGIN PASSWORD '{pw}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
    c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {DATABASE} TO {HTTP_ROLE}")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {HTTP_ROLE}")
    for uid in (A,B):
        c.execute(text("INSERT INTO public.commercial_identity_epochs VALUES (:id,2)"),{"id":uid})
    expires=int(scalar(c,"SELECT floor(extract(epoch FROM clock_timestamp()))::bigint"))+300
    req=Request("canonical-http-revoke",ORG,T,A,Action.REVOKE,5,expires,"fixture-authority")
    c.execute(text("""INSERT INTO public.commercial_identity_requests
        (id,organization_id,initiator_id,target_id,action,expected_epoch,authority_ref,request_digest,created_at,expires_at)
        VALUES (:id,:org,:a,:target,'REVOKE',5,'fixture-authority',:digest,now(),to_timestamp(:expires))"""),
        {"id":req.request_id,"org":ORG,"a":A,"target":T,"digest":req.digest(),"expires":expires})
    c.execute(text("""INSERT INTO public.commercial_identity_approvals
        (request_id,approver_id,request_digest,approved_at) VALUES (:id,:b,:digest,clock_timestamp())"""),
        {"id":req.request_id,"b":B,"digest":req.digest()})
    c.exec_driver_sql(f"""CREATE FUNCTION {HTTP_FN}(p_id text,p_actor text,p_org text,p_epoch bigint,p_exp bigint,p_digest text)
        RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $http_identity$
        DECLARE q record; a record;
        BEGIN
          IF session_user<>'{HTTP_ROLE}' OR p_org<>'{ORG}' OR p_exp<=extract(epoch FROM clock_timestamp())
             THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
          PERFORM pg_advisory_xact_lock(hashtextextended(p_id,0));
          SELECT * INTO q FROM public.commercial_identity_requests WHERE id=p_id AND organization_id=p_org
             AND initiator_id=p_actor AND request_digest=p_digest;
          IF NOT FOUND THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
          SELECT * INTO a FROM public.commercial_identity_approvals WHERE request_id=p_id AND request_digest=p_digest;
          IF NOT FOUND THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
          PERFORM id FROM public.users WHERE id IN(q.initiator_id,a.approver_id,q.target_id) ORDER BY id FOR UPDATE;
          PERFORM user_id FROM public.commercial_identity_epochs WHERE user_id=p_actor AND epoch=p_epoch FOR SHARE;
          IF NOT FOUND OR p_exp<=extract(epoch FROM clock_timestamp())
             THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
          RETURN {FN}(p_id);
        END $http_identity$""")
    c.exec_driver_sql(f"ALTER FUNCTION {HTTP_FN}(text,text,text,bigint,bigint,text) OWNER TO {OWNER}")
    c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {HTTP_FN}(text,text,text,bigint,bigint,text) FROM PUBLIC")
    c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {HTTP_FN}(text,text,text,bigint,bigint,text) TO {HTTP_ROLE}")
    return pw,req.digest()


def qualify_http(admin):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import jwt,time
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
    from .commercial_identity_token import verification_keys,ISSUER,AUDIENCE
    from .department_token import KEY_ID
    from .commercial_identity_execution_http_lab import make_execution_router
    with admin.begin() as c:
        pw,digest=setup_http(c)
    engine=create_engine(admin.url.set(username=HTTP_ROLE,password=pw),poolclass=NullPool,hide_parameters=True)
    checks=0
    try:
        with engine.begin() as c:
            check_runtime_role(c)
            require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,HTTP_ROLE,HTTP_ROLE),"Wrong HTTP login")
            checks+=1
            for sql in (f"SET ROLE {OWNER}",f"SET ROLE {EXEC}",f"SELECT {FN}('canonical-http-revoke')",
                        "SELECT * FROM public.commercial_identity_requests",
                        "UPDATE public.users SET active=false WHERE false",
                        "INSERT INTO public.commercial_identity_execution_receipts SELECT * FROM public.commercial_identity_execution_receipts WHERE false"):
                expect_sqlstate(c,sql,"42501")
                checks+=1
        key=Ed25519PrivateKey.generate()
        trust=verification_keys(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex())
        app=FastAPI()
        app.include_router(make_execution_router(engine,trust))
        def headers(**changes):
            now=int(time.time())
            claims=dict(sub=A,org=ORG,role="ADMIN",epoch=2,iat=now,exp=now+120,iss=ISSUER,aud=AUDIENCE)
            claims.update(changes)
            return {"Authorization":"Bearer "+jwt.encode(claims,key,algorithm="EdDSA",headers={"kid":KEY_ID})}
        url="/api/v1/identity/requests/canonical-http-revoke/execution"
        body={"request_digest":digest}
        with TestClient(app) as client:
            for h,b,status in (
                ({},body,401),(headers(role="PRODUCER"),body,403),
                (headers(org="foreign"),body,403),(headers(sub=B),body,403),
                (headers(epoch=1),body,403),(headers(aud="foreign"),body,401),
                (headers(),{"request_digest":"a"*64},403),
                (headers(),{**body,"actor":A},422),
            ):
                require(client.post(url,headers=h,json=b).status_code==status,"HTTP denial mismatch")
                checks+=1
            with admin.connect() as c:
                require(scalar(c,"SELECT epoch FROM public.commercial_identity_epochs WHERE user_id=:id",{"id":T})==5,"Denied HTTP mutated epoch")
                checks+=1
            result=client.post(url,headers=headers(),json=body)
            require(result.status_code==200 and result.json()["next_epoch"]==6,"HTTP execution failed")
            checks+=1
            require(client.post(url,headers=headers(),json=body).status_code==403,"HTTP replay accepted")
            checks+=1
        with admin.connect() as c:
            require(tuple(c.execute(text("""SELECT u.active,e.epoch,
                (SELECT count(*) FROM public.commercial_identity_execution_receipts WHERE target_id=u.id)
                FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id WHERE u.id=:id"""),{"id":T}).one())==(False,6,3),"HTTP receipt or state mismatch")
            checks+=1
        from .commercial_identity_request_native_lab import qualify
        request_checks=qualify(admin,engine,trust,headers)
        from .commercial_identity_enrollment_native_lab import qualify as qualify_enrollment
        enrollment_checks=qualify_enrollment(admin,engine,trust,headers)
        print(json.dumps({"canonical_enrollment_http_checks":enrollment_checks,"production_authorized":False},sort_keys=True))
        from .commercial_identity_credential_native_lab import qualify as qualify_credentials
        credential_checks=qualify_credentials(admin)
        print(json.dumps({"canonical_credential_exchange_checks":credential_checks,"production_authorized":False},sort_keys=True))
        return checks,request_checks
    finally:
        engine.dispose()


def run_direct(lab):
    """Create isolated DB, migrate, commit synthetic transitions, drop database."""
    with lab.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM pg_database WHERE datname=:db",{"db":DATABASE})==0,"Fixture database exists")
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:o,:e,:h)",{"o":OWNER,"e":EXEC,"h":HTTP_ROLE})==0,"Fixture roles exist")
    created=False
    roles_created=False
    admin=None
    executor=None
    checks=0
    try:
        with lab.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            identity(c)
            c.exec_driver_sql(f"CREATE DATABASE {DATABASE} TEMPLATE template0")
        created=True
        admin=create_engine(lab.url.set(database=DATABASE),poolclass=NullPool,hide_parameters=True)
        pw=token_hex(32)
        with admin.begin() as c:
            require(scalar(c,"SELECT current_database()")==DATABASE,"Wrong fixture database")
            c.exec_driver_sql(f"REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC")
            c.exec_driver_sql("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            config=Config()
            config.set_main_option("script_location",str(Path(__file__).resolve().parents[1]/"alembic"))
            config.attributes["connection"]=c
            command.upgrade(config,"head")
            command.upgrade(config,"head")
            setup(c,direct=True)
            c.exec_driver_sql(f"ALTER ROLE {EXEC} LOGIN PASSWORD '{pw}'")
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {DATABASE} TO {EXEC}")
            expires=int(scalar(c,"SELECT floor(extract(epoch FROM clock_timestamp()))::bigint"))+300
            req=Request("canonical-probe-activate",ORG,T,A,Action.ACTIVATE,4,expires,"fixture-authority")
            for uid in (A,B):
                c.execute(text("""INSERT INTO public.commercial_identity_authorities
                    (id,user_id,organization_id,authority_ref,scope,valid_from,valid_until,active)
                    VALUES (:id,:uid,:org,'fixture-authority','ACTIVATE',now()-interval '1 hour',now()+interval '1 hour',true)"""),
                    {"id":uid+"-activate","uid":uid,"org":ORG})
            c.execute(text("""INSERT INTO public.commercial_identity_requests
                (id,organization_id,initiator_id,target_id,action,expected_epoch,authority_ref,request_digest,created_at,expires_at)
                VALUES (:id,:org,:a,:target,'ACTIVATE',4,'fixture-authority',:digest,now(),to_timestamp(:expires))"""),
                {"id":req.request_id,"org":ORG,"a":A,"target":T,"digest":req.digest(),"expires":expires})
            c.execute(text("""INSERT INTO public.commercial_identity_approvals
                (request_id,approver_id,request_digest,approved_at) VALUES (:id,:b,:digest,clock_timestamp())"""),
                {"id":req.request_id,"b":B,"digest":req.digest()})
        roles_created=True
        executor=create_engine(admin.url.set(username=EXEC,password=pw),poolclass=NullPool,hide_parameters=True)
        with executor.begin() as c:
            check_runtime_role(c)
            require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,EXEC,EXEC),"Wrong executor login")
            checks+=1
            for sql in (
                f"SET ROLE {OWNER}", "SET ROLE aranya_lab",
                "SELECT * FROM public.users",
                "UPDATE public.users SET active=false WHERE false",
                "UPDATE public.commercial_identity_epochs SET epoch=0 WHERE false",
                "UPDATE public.commercial_identity_authorities SET active=true WHERE false",
                "INSERT INTO public.commercial_identity_approvals SELECT * FROM public.commercial_identity_approvals WHERE false",
                "INSERT INTO public.commercial_identity_execution_receipts SELECT * FROM public.commercial_identity_execution_receipts WHERE false",
                "DELETE FROM public.commercial_identity_requests WHERE false",
                f"SELECT {FN}('canonical-probe-self')",
                f"SELECT {FN}('canonical-probe-forged')",
                f"SELECT {FN}('canonical-probe-unapproved')",
                f"SELECT {FN}('canonical-probe-activate')",
            ):
                expect_sqlstate(c,sql,"42501")
                checks+=1
        barrier=Barrier(2,timeout=15)
        def execute():
            try:
                with executor.begin() as c:
                    c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
                    barrier.wait()
                    require(scalar(c,f"SELECT {FN}('canonical-probe-r')")==4,"Incorrect epoch")
                return "committed"
            except DBAPIError as exc:
                if getattr(exc.orig,"sqlstate",None)!="42501":
                    raise
                return "denied"
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks=[pool.submit(execute) for _ in range(2)]
            outcomes=sorted(t.result(timeout=30) for t in tasks)
        require(outcomes==["committed","denied"],"Canonical execution concurrency failed")
        checks+=2
        def state(c):
            return tuple(c.execute(text("""SELECT u.active,e.epoch,
                (SELECT count(*) FROM public.commercial_identity_execution_receipts WHERE target_id=u.id)
                FROM public.users u JOIN public.commercial_identity_epochs e ON e.user_id=u.id
                WHERE u.id=:id"""),{"id":T}).one())
        with admin.connect() as c:
            require(state(c)==(False,4,1),"Revocation not atomic")
            checks+=1
        with executor.begin() as c:
            expect_sqlstate(c,f"SELECT {FN}('canonical-probe-r')","42501")
            require(scalar(c,f"SELECT {FN}('canonical-probe-activate')")==5,"Activation failed")
            expect_sqlstate(c,f"SELECT {FN}('canonical-probe-activate')","42501")
            checks+=3
        with admin.connect() as c:
            require(state(c)==(True,5,2),"Activation not atomic")
            require(scalar(c,"SELECT count(*) FROM public.commercial_identity_execution_receipts WHERE target_id=:id AND length(result_digest)=64",{"id":T})==2,"Receipts missing")
            checks+=2
        http_checks,request_checks=qualify_http(admin)
        from .commercial_review_grant_native_lab import qualify as qualify_review_grants
        print(json.dumps({"native_review_grant_checks":qualify_review_grants(admin),"production_authorized":False},sort_keys=True),flush=True)
    finally:
        if executor is not None:
            executor.dispose()
        if admin is not None:
            admin.dispose()
        if created:
            with lab.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
                identity(c)
                c.exec_driver_sql(f"DROP DATABASE {DATABASE}")
        if roles_created:
            with lab.begin() as c:
                identity(c)
                c.exec_driver_sql(f"DROP ROLE IF EXISTS {HTTP_ROLE}")
                c.exec_driver_sql(f"DROP ROLE {EXEC}")
                c.exec_driver_sql(f"DROP ROLE {OWNER}")
    with lab.connect() as c:
        identity(c)
        require(scalar(c,"SELECT count(*) FROM pg_database WHERE datname=:db",{"db":DATABASE})==0,"Fixture database leaked")
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:o,:e,:h)",{"o":OWNER,"e":EXEC,"h":HTTP_ROLE})==0,"Fixture roles leaked")
        require(scalar(c,"SELECT count(*) FROM public.users WHERE organization_id=:org",{"org":ORG})==0,"Source database changed")
        checks+=3
    return {"canonical_direct_login_checks":checks,"concurrent_commits":1,"concurrent_rejections":1,
            "canonical_http_execution_checks":http_checks,"canonical_request_approval_http_checks":request_checks,"production_authorized":False,"populated_backup_restore_qualified":False}


def main():
    from .db import engine,RUNTIME
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test" and engine.dialect.name=="postgresql","Disposable native lab required")
    print(json.dumps(run(engine),sort_keys=True))
    print(json.dumps(run_direct(engine),sort_keys=True))

if __name__=="__main__":
    main()
