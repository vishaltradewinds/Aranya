"""Independent actual restricted recording logins, three fixed lifecycle fixtures only.

The trusted owner gateway verifies signed sessions and seals the exact row and
consent in a private, short-lived one-use envelope. Actual stage logins cannot
create or inspect envelopes, submit arbitrary attestations, invoke the raw
recorders, or modify lifecycle state. This is a disposable test boundary,
not a production gateway, cross-session protocol or persistent secret store.
"""
from hashlib import sha256
from secrets import token_hex
import json
import time
import jwt
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .db import engine,RUNTIME
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .forest_identity_session_lab import guard
from .forest_identity_lifecycle import Request,Action
from .forest_identity_record_lab import A,B,ORG,TARGET,HQ,FIELD,fi,now,prepare_request,prepare_approval
from .forest_identity_consent_candidate import consent_values
from .forest_identity_record_probe import stage_administrators
from .forest_identity_restricted_record_lab import install as install_raw,remove as remove_raw,FUNCTIONS,ROLES,TABLES
from .managed_identity_token import trust_snapshot,AUDIENCES
from .forest_identity_login_lab import RestrictedSessionLab
from .forest_identity_session_lab import check_privileges
from .forest_identity_context_lab import build_app,check_http,qualify_locks
from .forest_identity_admin_lab import build_admin_app,check_admin_http,check_status_http,check_governed_status

STAGES=("REQUEST","APPROVE")
CALLERS={s:"aranya_fi_login_"+s.lower() for s in STAGES}
OWNER="aranya_fi_sealed_owner"
ENVELOPES="public.aranya_fixture_fi_record_envelopes"
WRAPPERS={s:"public.aranya_fixture_fi_consume_"+s.lower() for s in STAGES}
RID="synthetic-fi-auth-login-enroll"
REVOKE_RID="synthetic-fi-auth-login-revoke"
REACTIVATE_RID="synthetic-fi-auth-login-reactivate"
ISSUER="https://forest-record-fixture.example.test"

def body(stage):
    caller=CALLERS[stage]
    raw=FUNCTIONS[stage]
    suffix={"REQUEST":"-a","APPROVE":"-b"}[stage]
    prior_check="""IF NOT EXISTS (SELECT 1 FROM public.forest_identity_consents prior
         JOIN public.users u ON u.id=prior.actor_id
         JOIN public.forest_identity_epochs x ON x.user_id=u.id AND x.epoch=prior.actor_epoch AND x.last_request_id=prior.actor_receipt_id
         JOIN public.forest_identity_proofs p ON p.request_id=x.last_request_id
         JOIN public.forest_identity_authorities d ON d.id=prior.authority_id
         WHERE prior.request_id=(v->>'request_id') AND prior.stage='REQUEST'
          AND u.active AND u.role='FOREST_HEADQUARTERS' AND u.organization_id='synthetic-fi-org'
          AND NOT p.revoked AND p.verified_at<=t AND t<p.valid_until AND p.provider_evidence_sha256=prior.proof_sha256
          AND d.active AND d.valid_from<=t AND t<d.valid_until AND d.delegation_evidence_sha256=prior.delegation_sha256)
       THEN RAISE EXCEPTION 'Prior authorization denied' USING ERRCODE='42501'; END IF;""" if stage=="APPROVE" else ""
    return f"""DECLARE e public.aranya_fixture_fi_record_envelopes; t bigint; v jsonb; r jsonb; aid text;
    BEGIN
      IF session_user IS DISTINCT FROM '{caller}' OR current_setting('transaction_isolation')<>'read committed'
         OR p_secret IS NULL OR p_secret !~ '^[0-9a-f]{{64}}$'
      THEN RAISE EXCEPTION 'Envelope denied' USING ERRCODE='42501'; END IF;
      PERFORM 1 FROM public.organizations WHERE id='synthetic-fi-org' AND org_type='FOREST_DEPARTMENT' FOR SHARE;
      IF NOT FOUND THEN RAISE EXCEPTION 'Envelope denied' USING ERRCODE='42501'; END IF;
      PERFORM id FROM public.users WHERE organization_id='synthetic-fi-org'
        AND id IN ('synthetic-fi-hq-a','synthetic-fi-hq-b','synthetic-fi-target') ORDER BY id FOR SHARE;
      PERFORM user_id FROM public.forest_identity_epochs WHERE user_id IN ('synthetic-fi-hq-a','synthetic-fi-hq-b','synthetic-fi-target') ORDER BY user_id FOR SHARE;
      PERFORM p.request_id FROM public.forest_identity_proofs p JOIN public.forest_identity_epochs x
        ON x.last_request_id=p.request_id WHERE x.user_id IN ('synthetic-fi-hq-a','synthetic-fi-hq-b') ORDER BY p.request_id FOR SHARE OF p;
      PERFORM id FROM public.forest_identity_authorities WHERE id IN ('{RID}-a','{RID}-b','{REVOKE_RID}-a','{REVOKE_RID}-b','{REACTIVATE_RID}-a','{REACTIVATE_RID}-b') ORDER BY id FOR SHARE;
      DELETE FROM public.aranya_fixture_fi_record_envelopes
        WHERE stage='{stage}' AND secret_sha256=encode(sha256(convert_to(p_secret,'UTF8')),'hex')
        RETURNING * INTO e;
      IF NOT FOUND THEN RAISE EXCEPTION 'Envelope denied' USING ERRCODE='42501'; END IF;
      t:=floor(extract(epoch FROM clock_timestamp()))::bigint;
      v:=e.consent; r:=e.record_row;
      aid:=v->>'authority_id';
      IF e.expires_at<=t OR NOT (
           (v->>'request_id'='{RID}' AND v->>'action'='ENROLL')
           OR (v->>'request_id'='{REVOKE_RID}' AND v->>'action'='REVOKE')
           OR (v->>'request_id'='{REACTIVATE_RID}' AND v->>'action'='REACTIVATE'))
        OR v->>'stage' IS DISTINCT FROM '{stage}'
        OR aid IS DISTINCT FROM ((v->>'request_id')||'{suffix}')
        OR (v->>'session_expires')::bigint<=t
        OR NOT EXISTS (SELECT 1 FROM public.users u WHERE u.id='synthetic-fi-target'
             AND u.organization_id='synthetic-fi-org' AND u.role='FOREST_FIELD'
             AND u.active=(v->>'action'='REVOKE'))
        OR (v->>'action'='ENROLL' AND (EXISTS (SELECT 1 FROM public.forest_identity_epochs WHERE user_id='synthetic-fi-target')
          OR EXISTS (SELECT 1 FROM public.forest_identity_bindings WHERE user_id='synthetic-fi-target')
          OR EXISTS (SELECT 1 FROM public.forest_identity_receipts WHERE target_id='synthetic-fi-target')))
        OR (v->>'action'='REVOKE' AND (
          (SELECT count(*) FROM public.forest_identity_receipts WHERE target_id='synthetic-fi-target')<>1
          OR NOT EXISTS (SELECT 1 FROM public.forest_identity_epochs x
            JOIN public.forest_identity_bindings b ON b.user_id=x.user_id AND b.binding_sha256=x.binding_sha256
            JOIN public.forest_identity_receipts h ON h.request_id=x.last_request_id AND h.target_id=x.user_id
            WHERE x.user_id='synthetic-fi-target' AND x.epoch=0 AND h.after_epoch=0 AND h.action='ENROLL'
              AND h.request_id='{RID}' AND b.request_id='{RID}')))
        OR (v->>'action'='REACTIVATE' AND (
          (SELECT count(*) FROM public.forest_identity_receipts WHERE target_id='synthetic-fi-target')<>2
          OR NOT EXISTS (SELECT 1 FROM public.forest_identity_epochs x
            JOIN public.forest_identity_bindings b ON b.user_id=x.user_id AND b.binding_sha256=x.binding_sha256
            JOIN public.forest_identity_receipts h ON h.request_id=x.last_request_id AND h.target_id=x.user_id
            WHERE x.user_id='synthetic-fi-target' AND x.epoch=1 AND h.after_epoch=1 AND h.action='REVOKE'
              AND h.request_id='{REVOKE_RID}' AND b.request_id='{RID}')))
        OR NOT EXISTS (SELECT 1 FROM public.forest_identity_authorities d WHERE d.id=aid AND d.active
             AND d.valid_from<=t AND t<d.valid_until AND d.delegation_evidence_sha256=v->>'delegation_sha256')
        OR NOT EXISTS (SELECT 1 FROM public.users u JOIN public.forest_identity_epochs x ON x.user_id=u.id
             JOIN public.forest_identity_proofs p ON p.request_id=x.last_request_id
             WHERE u.id=v->>'actor_id' AND u.organization_id='synthetic-fi-org'
             AND u.role='FOREST_HEADQUARTERS' AND u.active AND x.epoch=(v->>'actor_epoch')::bigint
             AND x.last_request_id=v->>'actor_receipt_id' AND p.user_id=u.id AND p.binding_sha256=x.binding_sha256
             AND NOT p.revoked AND p.verified_at<=t AND t<p.valid_until
             AND p.provider_evidence_sha256=v->>'proof_sha256')
      THEN RAISE EXCEPTION 'Envelope denied' USING ERRCODE='42501'; END IF;
      {prior_check}
      RETURN {raw}(r,v);
    END;"""

def install(c,passwords):
    guard(c);identity(c)
    install_raw(c)
    for role in (OWNER,*CALLERS.values()):
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":role})==0,"Existing sealed recorder role")
        c.exec_driver_sql(f"CREATE ROLE {role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {role}")
    c.exec_driver_sql(f"""CREATE TABLE {ENVELOPES} (
        secret_sha256 text PRIMARY KEY CHECK(secret_sha256 ~ '^[0-9a-f]{{64}}$'),
        stage text NOT NULL CHECK(stage IN ('REQUEST','APPROVE')),
        expires_at bigint NOT NULL,record_row jsonb NOT NULL,consent jsonb NOT NULL)""")
    c.exec_driver_sql(f"REVOKE ALL ON {ENVELOPES} FROM PUBLIC")
    c.exec_driver_sql(f"GRANT SELECT,DELETE ON {ENVELOPES} TO {OWNER}")
    c.exec_driver_sql("GRANT SELECT ON "+",".join("public."+t for t in TABLES)+f" TO {OWNER}")
    # Row locking requires a column UPDATE privilege; only the non-login
    # definer holds these rights. The actual caller has none.
    for table,col in (("organizations","name"),("users","name"),("forest_identity_epochs","epoch"),
                      ("forest_identity_proofs","revoked"),("forest_identity_authorities","active")):
        c.exec_driver_sql(f"GRANT UPDATE({col}) ON public.{table} TO {OWNER}")
    c.exec_driver_sql(f"GRANT CREATE ON SCHEMA public TO {OWNER}")
    for stage in STAGES:
        caller=CALLERS[stage];raw=FUNCTIONS[stage];fn=WRAPPERS[stage]
        c.exec_driver_sql(f"ALTER ROLE {caller} LOGIN PASSWORD '{passwords[stage]}'")
        c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {caller}")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {raw}(jsonb,jsonb) TO {OWNER}")
        c.exec_driver_sql(f"""CREATE FUNCTION {fn}(p_secret text) RETURNS text
          LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $fi_sealed$ {body(stage)} $fi_sealed$""")
        c.exec_driver_sql(f"ALTER FUNCTION {fn}(text) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}(text) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}(text) TO {caller}")
    c.exec_driver_sql(f"REVOKE CREATE ON SCHEMA public FROM {OWNER}")

def seal(c,stage,r,token,trust):
    guard(c);identity(c)
    with c.begin_nested():
        if stage=="REQUEST":
            r,p,at,row=prepare_request(c,r,r.digest(),token,trust)
            aid=r.initiator_authority_id
        else:
            aid=r.request_id+"-b"
            r,p,at,row=prepare_approval(c,r.request_id,r.digest(),aid,token,trust)
        v=consent_values(c,r,stage,p,token,trust,aid,at)
        secret=token_hex(32)
        # No JWT or raw capability is persisted. Existing recorder has a
        # five-second recording freshness window, so consume immediately.
        c.execute(sa.text(f"""INSERT INTO {ENVELOPES}(secret_sha256,stage,expires_at,record_row,consent)
            VALUES(:h,:s,:expires,CAST(:r AS jsonb),CAST(:v AS jsonb))"""),
            dict(h=sha256(secret.encode("ascii")).hexdigest(),s=stage,expires=min(at+5,p.session_expires),
                 r=json.dumps(row),v=json.dumps(v)))
        return secret

def remove(c):
    guard(c);identity(c)
    for stage in STAGES:c.exec_driver_sql(f"DROP FUNCTION {WRAPPERS[stage]}(text)")
    c.exec_driver_sql(f"DROP TABLE {ENVELOPES}")
    for role in (OWNER,*CALLERS.values()):
        c.exec_driver_sql(f"DROP OWNED BY {role}")
        c.exec_driver_sql(f"DROP ROLE {role}")
    remove_raw(c)
    require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:o,:a,:b)",dict(o=OWNER,a=CALLERS["REQUEST"],b=CALLERS["APPROVE"]))==0,"Sealed roles retained")
    require(scalar(c,"SELECT to_regclass(:t) IS NULL",{"t":ENVELOPES}),"Envelope table retained")

def run(*,on_qualified=None,on_prepared=None):
    require(on_qualified is None or on_prepared is None,"Conflicting browser fixture modes")
    require(RUNTIME.integrated_lab and RUNTIME.simulation and RUNTIME.environment=="test","Disposable lab required")
    passwords={s:token_hex(32) for s in STAGES}
    readers={}
    sessions=None
    installed=False
    denials=0
    try:
        with engine.begin() as c:
            identity(c)
            require(scalar(c,"SELECT count(*) FROM organizations")==0 and scalar(c,"SELECT count(*) FROM users")==0,"Fresh database required")
            at,_,delegation=stage_administrators(c)
            delegation(RID+"-a",A,FIELD,"REQUEST");delegation(RID+"-b",B,FIELD,"APPROVE")
            install(c,passwords)
        installed=True
        for stage in STAGES:
            readers[stage]=sa.create_engine(engine.url.set(username=CALLERS[stage],password=passwords[stage]),poolclass=NullPool,hide_parameters=True)
        key=Ed25519PrivateKey.generate()
        trust=trust_snapshot(ISSUER,"forest",{"fixture":key.public_key().public_bytes_raw().hex()})
        def sign(user):
            t=int(time.time())
            return jwt.encode(dict(sub=user,org=ORG,role=HQ.value,domain="forest",epoch=0,iat=t,exp=t+120,iss=ISSUER,aud=AUDIENCES["forest"]),key,algorithm="EdDSA",headers={"kid":"fixture"})
        def login(c,stage):
            require(tuple(c.execute(sa.text("SELECT current_database(),current_user,session_user")).one())==("aranya_lab",CALLERS[stage],CALLERS[stage]),"Actual recording login required")
            require(scalar(c,"SELECT NOT rolsuper AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolbypassrls FROM pg_roles WHERE rolname=current_user"),"Elevated recording login")
        def invoke(c,stage,secret):
            login(c,stage)
            return scalar(c,f"SELECT {WRAPPERS[stage]}(:secret)",{"secret":secret})
        def deny(stage,secret):
            nonlocal denials
            with readers[stage].begin() as c:
                try:
                    with c.begin_nested():invoke(c,stage,secret)
                except DBAPIError as exc:require(getattr(exc.orig,"sqlstate",None)=="42501","Unexpected sealed denial")
                else:raise RuntimeError("Unauthorized envelope consumed")
            denials+=1
        def state(requests,approvals,consents,envelopes):
            with engine.connect() as c:
                identity(c)
                require(tuple(c.execute(sa.text("SELECT (SELECT count(*) FROM forest_identity_requests),(SELECT count(*) FROM forest_identity_approvals),(SELECT count(*) FROM forest_identity_consents),(SELECT count(*) FROM "+ENVELOPES+"),(SELECT count(*) FROM forest_identity_receipts),(SELECT active FROM users WHERE id='synthetic-fi-target')")).one())==(requests,approvals,consents,envelopes,2,False),"Unexpected sealed recording state")
        for stage in STAGES:
            with readers[stage].begin() as c:
                login(c,stage)
                for table in (*TABLES,ENVELOPES.split(".")[1]):
                    for stmt in (f"SELECT * FROM public.{table}",f"DELETE FROM public.{table} WHERE false"):
                        expect_sqlstate(c,stmt,"42501");denials+=1
                for stmt in (f"SET ROLE {OWNER}",f"SET ROLE {ROLES[stage][0]}",
                             "UPDATE public.users SET active=true WHERE false",
                             "UPDATE public.forest_identity_epochs SET epoch=0 WHERE false",
                             "INSERT INTO public.forest_identity_receipts DEFAULT VALUES",
                             f"SELECT {FUNCTIONS[stage]}('{{}}'::jsonb,'{{}}'::jsonb)",
                             f"SELECT {WRAPPERS['APPROVE' if stage=='REQUEST' else 'REQUEST']}('invalid')",
                             f"INSERT INTO {ENVELOPES} DEFAULT VALUES"):
                    expect_sqlstate(c,stmt,"42501");denials+=1
            deny(stage,"0"*64)
        with engine.begin() as c:
            r=Request(RID,ORG,TARGET,FIELD,A,RID+"-a",Action.ENROLL,None,"b"*64,now(c),at+300)
            token_a=sign(A)
            secret=seal(c,"REQUEST",r,token_a,trust)
        # Rollback consumes neither the prepared envelope nor canonical row.
        with readers["REQUEST"].connect() as c:
            tx=c.begin()
            try:require(invoke(c,"REQUEST",secret)==RID,"Request login failed")
            finally:tx.rollback()
        state(2,2,0,1)
        with readers["REQUEST"].begin() as c:require(invoke(c,"REQUEST",secret)==RID,"Committed request failed")
        deny("REQUEST",secret);state(3,2,1,0)
        with engine.begin() as c:
            token_b=sign(B)
            secret=seal(c,"APPROVE",r,token_b,trust)
            c.execute(fi("authorities").update().where(fi("authorities").c.id==RID+"-b").values(active=False))
        deny("APPROVE",secret);state(3,2,1,1)
        with engine.begin() as c:
            c.execute(sa.text(f"DELETE FROM {ENVELOPES}"))
            c.execute(fi("authorities").update().where(fi("authorities").c.id==RID+"-b").values(active=True))
            token_b=sign(B)
            secret=seal(c,"APPROVE",r,token_b,trust)
        deny("REQUEST",secret)
        with readers["APPROVE"].begin() as c:require(invoke(c,"APPROVE",secret)==RID,"Committed approval failed")
        deny("APPROVE",secret);state(3,3,2,0)
        from .forest_identity_sealed_execution_lab import qualify
        execution=qualify(engine,r,token_a,token_b,trust)
        # Reader uses a separate actual database login and independent signing
        # key. Keep the same signed epoch-0 token through all three transitions.
        sessions=RestrictedSessionLab(engine,sealed_fixture=True)
        sessions.__enter__()
        epoch0=sessions.token(0)
        epoch1=sessions.token(1)
        epoch2=sessions.token(2)
        with sessions.reader.begin() as c:
            sessions.login(c)
            check_privileges(c)
            expect_sqlstate(c,"SET ROLE aranya_lab","42501")
        session_checks=0
        def check_session(token,expected):
            nonlocal session_checks
            sessions.check(token,expected,locked=True)
            session_checks+=1
        check_session(epoch0,0)
        check_session(epoch1,None)
        check_session(epoch2,None)
        context_app=build_app(sessions)
        http_checks=0
        def http(token,expected,**kwargs):
            nonlocal http_checks
            check_http(context_app,token,expected,**kwargs)
            http_checks+=1
        http(epoch0,200,epoch=0)
        http(epoch1,401)
        http(epoch2,401)
        http(None,401)
        http("invalid",401)
        http(epoch0,403,user=A)
        http(epoch0,403,org="synthetic-other-org")
        http(epoch0,405,method="POST")
        lock_checks=qualify_locks(sessions,epoch0,RID,0)
        # Second fixed transition uses the same real request and approval logins.
        with engine.begin() as c:
            t=now(c)
            for actor_id,stage,suffix in ((A,"REQUEST","-a"),(B,"APPROVE","-b")):
                c.execute(fi("authorities").insert().values(id=REVOKE_RID+suffix,actor_id=actor_id,
                    organization_id=ORG,action="REVOKE",target_role=FIELD.value,function=stage,
                    delegation_evidence_sha256="a"*64,valid_from=t-1,valid_until=t+180,active=True))
            # A revoked target proof must not prevent security revocation.
            c.execute(fi("proofs").update().where(fi("proofs").c.request_id==RID).values(revoked=True))
            revoke=Request(REVOKE_RID,ORG,TARGET,FIELD,A,REVOKE_RID+"-a",Action.REVOKE,0,r.binding_sha256,t,t+120)
            ra=sign(A)
            rb=sign(B)
        admin_app=build_admin_app(engine,readers,trust,revoke)
        admin_checks=0
        def admin_http(app,request,stage,token,status,**kwargs):
            nonlocal admin_checks
            check_admin_http(app,request,stage,token,status,**kwargs)
            admin_checks+=1
        admin_http(admin_app,revoke,"REQUEST",ra,201)
        admin_http(admin_app,revoke,"REQUEST",ra,409)
        admin_http(admin_app,revoke,"APPROVE",rb,201)
        admin_http(admin_app,revoke,"APPROVE",rb,409)
        # Enrollment proof was revoked before lifecycle execution; the
        # old signed credential must already fail closed.
        check_session(epoch0,None)
        http(epoch0,401)
        revocation=qualify(engine,revoke,ra,rb,trust)
        check_session(epoch0,None)
        check_session(epoch1,None)
        check_session(epoch2,None)
        http(epoch0,401)
        http(epoch1,401)
        http(epoch2,401)
        # Third fixed transition preserves the original binding and uses a new proof.
        with engine.begin() as c:
            t=now(c)
            for actor_id,stage,suffix in ((A,"REQUEST","-a"),(B,"APPROVE","-b")):
                c.execute(fi("authorities").insert().values(id=REACTIVATE_RID+suffix,actor_id=actor_id,
                    organization_id=ORG,action="REACTIVATE",target_role=FIELD.value,function=stage,
                    delegation_evidence_sha256="a"*64,valid_from=t-1,valid_until=t+180,active=True))
            reactivate=Request(REACTIVATE_RID,ORG,TARGET,FIELD,A,REACTIVATE_RID+"-a",Action.REACTIVATE,1,r.binding_sha256,t,t+120)
            ca=sign(A)
            cb=sign(B)
        if on_prepared is not None:
            on_prepared(engine,readers,trust,reactivate,ca,cb,sign)
            with engine.connect() as c:
                identity(c)
                require(scalar(c,"SELECT count(*) FROM forest_identity_consents")==6,"Incomplete browser consent history")
                require(scalar(c,"SELECT count(*) FROM forest_identity_receipts")==4,"Browser recording executed lifecycle")
                require(scalar(c,"SELECT count(*) FROM "+ENVELOPES)==0,"Browser capability retained")
                require(scalar(c,"SELECT active FROM users WHERE id=:u",{"u":TARGET}) is False,"Browser recording activated target")
                require(scalar(c,"SELECT epoch FROM forest_identity_epochs WHERE user_id=:u",{"u":TARGET})==1,"Browser recording changed epoch")
            # The original exact administrator credentials are retained only in
            # memory, and the existing executor must verify those same consents.
            result=qualify(engine,reactivate,ca,cb,trust)
            require(result["restricted_reactivation"] is True,"Restricted browser follow-up failed")
            return dict(browser_recording_verified=True,restricted_execution=result,production_authorized=False)
        admin_app=build_admin_app(engine,readers,trust,reactivate)
        governed_app=build_admin_app(engine,readers,trust,reactivate,governed=True)
        governed_checks=0
        def governed_check(token,expected,**kwargs):
            nonlocal governed_checks
            check_governed_status(governed_app,reactivate,token,expected,**kwargs)
            governed_checks+=1
        governed_check(ca,200,state="PREPARED",stage="REQUEST",can_record=True)
        governed_check(cb,200,state="PREPARED",stage="APPROVE")
        governed_check(None,401)
        check_status_http(admin_app,reactivate,None,401)
        check_status_http(admin_app,reactivate,ca,403,org="synthetic-other-org")
        check_status_http(admin_app,reactivate,ca,200,state="PREPARED",epoch=1,active=False,history=2)
        admin_http(admin_app,reactivate,"REQUEST",None,401)
        admin_http(admin_app,reactivate,"REQUEST","invalid",401)
        admin_http(admin_app,reactivate,"REQUEST",cb,401)
        admin_http(admin_app,reactivate,"APPROVE",ca,401)
        admin_http(admin_app,reactivate,"REQUEST",ca,403,org="synthetic-other-org")
        admin_http(admin_app,reactivate,"REQUEST",ca,403,target=A)
        admin_http(admin_app,reactivate,"REQUEST",ca,403,request_id=REVOKE_RID)
        admin_http(admin_app,reactivate,"REQUEST",ca,409,digest="f"*64)
        admin_http(admin_app,reactivate,"APPROVE",cb,409)
        admin_http(admin_app,reactivate,"REQUEST",ca,405,method="GET")
        admin_http(admin_app,reactivate,"REQUEST",ca,201)
        governed_check(ca,200,state="RECORDED",stage="REQUEST")
        governed_check(cb,200,state="RECORDED",stage="APPROVE",can_approve=True)
        check_status_http(admin_app,reactivate,ca,200,state="RECORDED",epoch=1,active=False,history=2)
        admin_http(admin_app,reactivate,"REQUEST",ca,409)
        with engine.begin() as c:
            c.execute(fi("authorities").update().where(fi("authorities").c.id==REACTIVATE_RID+"-b").values(active=False))
        admin_http(admin_app,reactivate,"APPROVE",cb,409)
        governed_check(cb,403)
        with engine.begin() as c:
            c.execute(fi("authorities").update().where(fi("authorities").c.id==REACTIVATE_RID+"-b").values(active=True))
        governed_check(cb,200,state="RECORDED",stage="APPROVE",can_approve=True)
        admin_http(admin_app,reactivate,"APPROVE",cb,201)
        governed_check(ca,200,state="APPROVED",stage="REQUEST")
        governed_check(cb,200,state="APPROVED",stage="APPROVE")
        check_status_http(admin_app,reactivate,cb,200,state="APPROVED",epoch=1,active=False,history=2)
        admin_http(admin_app,reactivate,"APPROVE",cb,409)
        with engine.connect() as c:
            identity(c)
            require(scalar(c,"SELECT count(*) FROM "+ENVELOPES)==0,"Administrative capability retained")
            require(scalar(c,"SELECT count(*) FROM forest_identity_receipts")==4,"Recording executed lifecycle")
            require(scalar(c,"SELECT active FROM users WHERE id=:u",{"u":TARGET}) is False,"Recording activated target")
        require(admin_checks==19,"Incomplete administration HTTP inventory")
        reactivation=qualify(engine,reactivate,ca,cb,trust)
        governed_check(ca,200,state="EXECUTED",stage="REQUEST")
        governed_check(cb,200,state="EXECUTED",stage="APPROVE")
        require(governed_checks==11,"Incomplete governed eligibility inventory")
        check_status_http(admin_app,reactivate,cb,200,state="EXECUTED",epoch=2,active=True,history=3)
        check_session(epoch0,None)
        check_session(epoch1,None)
        check_session(epoch2,2)
        http(epoch0,401)
        http(epoch1,401)
        http(epoch2,200,epoch=2)
        lock_checks+=qualify_locks(sessions,epoch2,REACTIVATE_RID,2)
        # A further proof change after activation must deny the current epoch.
        with engine.begin() as c:
            identity(c)
            c.execute(fi("proofs").update().where(fi("proofs").c.request_id==REACTIVATE_RID).values(revoked=True))
        check_session(epoch2,None)
        http(epoch2,401)
        with engine.begin() as c:
            identity(c)
            c.execute(fi("proofs").update().where(fi("proofs").c.request_id==REACTIVATE_RID).values(revoked=False))
        check_session(epoch2,2)
        http(epoch2,200,epoch=2)
        require(http_checks==17 and lock_checks==8,"Incomplete context authorization inventory")
        require(session_checks==12,"Incomplete restricted session inventory")
        with engine.connect() as c:
            identity(c)
            require(scalar(c,"SELECT count(*) FROM forest_identity_consents")==6,"Incomplete lifecycle consent history")
            require(scalar(c,"SELECT count(*) FROM forest_identity_receipts")==5,"Incomplete lifecycle receipts")
            require(scalar(c,"SELECT count(*) FROM forest_identity_bindings WHERE user_id=:u AND request_id=:r",{"u":TARGET,"r":RID})==1,"Original binding changed")
            require(scalar(c,"SELECT revoked FROM forest_identity_proofs WHERE request_id=:r",{"r":RID}) is True,"Historical proof revocation lost")
        transitions=(execution,revocation,reactivation)
        race_totals={key:sum(v[key] for v in transitions) for key in
                     ("restricted_transaction_races","observed_executor_lock_waits","concurrent_capability_denials")}
        require(all(value==3 for value in race_totals.values()),"Incomplete restricted contention inventory")
        if on_qualified is not None:
            on_qualified(engine,readers,trust,reactivate,sign)
        return dict(actual_restricted_logins=2,denials=denials,request_recorded=3,approval_recorded=3,
                    one_use_envelopes=True,rollback_verified=True,revoked_authority_denied=True,
                    recording_activated_target=False,production_authorized=False,statutory_authority_verified=False,
                    restricted_execution=execution,restricted_revocation=revocation,restricted_reactivation=reactivation,
                    restricted_lifecycle_session_checks=session_checks,stale_session_rejected=True,
                    current_epoch_session_verified=True,independent_session_reader=True,
                    restricted_context_http_checks=http_checks,context_identity_lock_conflicts=lock_checks,
                    restricted_admin_http_checks=admin_checks,admin_status_http_checks=6,governed_eligibility_checks=governed_checks,admin_recording_only=True,**race_totals)
    finally:
        try:
            if sessions is not None:sessions.__exit__()
        finally:
            for reader in readers.values():reader.dispose()
            if installed:
                with engine.begin() as c:remove(c)

if __name__=="__main__":print(json.dumps(run(),sort_keys=True))
