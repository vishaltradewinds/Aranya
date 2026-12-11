"""Independent fixed lifecycle executor qualification, fresh disposable lab only.

The trusted owner verifies both exact JWTs via rollback-only reference execution
and seals its expected result digest. The restricted LOGIN can consume only a
private one-use capability. SQL independently checks canonical authorization,
current evidence and target state. No general service, production authority or
database signature verifier is installed.
"""
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from hashlib import sha256
import time
from secrets import token_hex
import sqlalchemy as sa
from sqlalchemy.pool import NullPool
from sqlalchemy.exc import DBAPIError
from .db_security_probe import identity,require,scalar,expect_sqlstate
from .forest_identity_session_lab import guard
from .forest_identity_confirmed_execution_lab import execute_confirmed
from .forest_identity_record_lab import start

RID="synthetic-fi-auth-login-enroll"
REVOKE_RID="synthetic-fi-auth-login-revoke"
REACTIVATE_RID="synthetic-fi-auth-login-reactivate"
ROLE="aranya_fi_execute_login"
OWNER="aranya_fi_execute_owner"
TABLE="public.aranya_fixture_fi_execution_envelope"
FN="public.aranya_fixture_fi_execute_enrollment"
TABLES=("organizations","users","forest_identity_authorities","forest_identity_requests",
        "forest_identity_approvals","forest_identity_receipts","forest_identity_bindings",
        "forest_identity_proofs","forest_identity_epochs","forest_identity_consents")

SQL="""
DECLARE e public.aranya_fixture_fi_execution_envelope;
 q public.forest_identity_requests; a public.forest_identity_approvals;
 t bigint; n bigint; calculated text; obj jsonb;
BEGIN
 IF session_user IS DISTINCT FROM 'aranya_fi_execute_login'
    OR current_setting('transaction_isolation')<>'read committed'
    OR p_secret IS NULL OR p_secret !~ '^[0-9a-f]{64}$'
 THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
 PERFORM 1 FROM public.organizations WHERE id='synthetic-fi-org' AND org_type='FOREST_DEPARTMENT' FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
 SELECT * INTO q FROM public.forest_identity_requests WHERE id='synthetic-fi-auth-login-enroll';
 IF NOT FOUND THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
 SELECT * INTO a FROM public.forest_identity_approvals WHERE request_id=q.id;
 IF NOT FOUND THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
 PERFORM id FROM public.users WHERE organization_id=q.organization_id
   AND id IN(q.target_id,q.initiator_id,a.approver_id) ORDER BY id FOR UPDATE;
 PERFORM id FROM public.forest_identity_authorities WHERE id IN(q.initiator_authority_id,a.authority_id) ORDER BY id FOR SHARE;
 PERFORM user_id FROM public.forest_identity_epochs WHERE user_id IN(q.target_id,q.initiator_id,a.approver_id) ORDER BY user_id FOR SHARE;
 PERFORM p.request_id FROM public.forest_identity_proofs p WHERE p.request_id=q.id OR p.request_id IN
   (SELECT last_request_id FROM public.forest_identity_epochs WHERE user_id IN(q.initiator_id,a.approver_id))
   ORDER BY p.request_id FOR SHARE;
 DELETE FROM public.aranya_fixture_fi_execution_envelope
 WHERE secret_sha256=encode(sha256(convert_to(p_secret,'UTF8')),'hex') RETURNING * INTO e;
 IF NOT FOUND THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
 t:=floor(extract(epoch FROM clock_timestamp()))::bigint;
 IF e.expires_at<=t OR q.organization_id<>'synthetic-fi-org' OR q.target_id<>'synthetic-fi-target'
    OR q.target_role<>'FOREST_FIELD' OR q.action<>'ENROLL' OR q.expected_epoch IS NOT NULL
    OR q.initiator_id<>'synthetic-fi-hq-a' OR a.approver_id<>'synthetic-fi-hq-b'
    OR q.initiator_authority_id<>'synthetic-fi-auth-login-enroll-a' OR a.authority_id<>'synthetic-fi-auth-login-enroll-b'
    OR q.request_digest<>e.request_digest OR a.request_digest<>q.request_digest
    OR q.created_at>a.approved_at OR a.approved_at>t OR q.expires_at<=t OR q.created_at<t-120
    OR q.expires_at-q.created_at>900 OR q.binding_sha256 !~ '^[0-9a-f]{64}$'
    OR NOT EXISTS(SELECT 1 FROM public.users WHERE id=q.target_id AND organization_id=q.organization_id
         AND role=q.target_role AND NOT active)
    OR EXISTS(SELECT 1 FROM public.forest_identity_receipts WHERE target_id=q.target_id)
    OR EXISTS(SELECT 1 FROM public.forest_identity_bindings WHERE user_id=q.target_id)
    OR EXISTS(SELECT 1 FROM public.forest_identity_epochs WHERE user_id=q.target_id)
    OR NOT EXISTS(SELECT 1 FROM public.forest_identity_proofs p WHERE p.request_id=q.id AND p.user_id=q.target_id
        AND p.action='ENROLL' AND p.binding_sha256=q.binding_sha256 AND NOT p.revoked
        AND p.verified_at<=t AND t<p.valid_until AND p.provider_evidence_sha256=e.target_proof_sha256)
 THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
 SELECT count(*) INTO n FROM public.forest_identity_consents c
 JOIN public.users u ON u.id=c.actor_id
 JOIN public.forest_identity_epochs x ON x.user_id=u.id AND x.epoch=c.actor_epoch AND x.last_request_id=c.actor_receipt_id
 JOIN public.forest_identity_proofs p ON p.request_id=x.last_request_id
 JOIN public.forest_identity_authorities d ON d.id=c.authority_id
 WHERE c.request_id=q.id AND c.request_digest=q.request_digest AND c.organization_id=q.organization_id
 AND c.target_id=q.target_id AND c.target_role=q.target_role AND c.action=q.action
 AND u.active AND u.organization_id=q.organization_id AND u.role='FOREST_HEADQUARTERS'
 AND p.user_id=u.id AND p.binding_sha256=x.binding_sha256 AND NOT p.revoked AND p.verified_at<=t AND t<p.valid_until
 AND p.provider_evidence_sha256=c.proof_sha256
 AND d.active AND d.actor_id=u.id AND d.organization_id=q.organization_id AND d.action=q.action
 AND d.target_role=q.target_role AND d.function=c.stage AND d.valid_from<=c.recorded_at AND t<d.valid_until
 AND d.delegation_evidence_sha256=c.delegation_sha256
 AND q.created_at<=c.recorded_at AND c.recorded_at<=t AND t<c.session_expires
 AND ((c.stage='REQUEST' AND c.actor_id=q.initiator_id AND c.authority_id=q.initiator_authority_id
       AND c.session_sha256=e.initiator_session_sha256 AND d.valid_from<=q.created_at)
   OR (c.stage='APPROVE' AND c.actor_id=a.approver_id AND c.authority_id=a.authority_id
       AND c.recorded_at=a.approved_at AND c.session_sha256=e.approver_session_sha256));
 IF n<>2 THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
 obj:=jsonb_build_object('contract','ARANYA-FOREST-IDENTITY-LIFECYCLE/1','request_id',q.id,
 'organization_id',q.organization_id,'target_id',q.target_id,'target_role',q.target_role,
 'initiator_id',q.initiator_id,'initiator_authority_id',q.initiator_authority_id,'action',q.action,
 'expected_epoch',q.expected_epoch,'binding_sha256',q.binding_sha256,'created_at',q.created_at,'expires_at',q.expires_at);
 SELECT encode(sha256(convert_to('{'||string_agg(to_json(key)::text||':'||value::text,',' ORDER BY key COLLATE "C")||'}','UTF8')),'hex') INTO calculated FROM jsonb_each(obj);
 IF calculated IS DISTINCT FROM q.request_digest THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
 obj:=jsonb_build_object('contract','ARANYA-FOREST-IDENTITY-PLAN/1','request_digest',q.request_digest,
 'target_id',q.target_id,'organization_id',q.organization_id,'role',q.target_role,'expected_epoch',NULL::bigint,
 'next_epoch',0,'active',true,'binding_sha256',q.binding_sha256,'invalidate_prior_sessions',true,
 'simulated',true,'execution_authorized',false,'statutory_authority_verified',false,'grants_changed',false,'token_issued',false);
 SELECT encode(sha256(convert_to('{'||string_agg(to_json(key)::text||':'||value::text,',' ORDER BY key COLLATE "C")||'}','UTF8')),'hex') INTO calculated FROM jsonb_each(obj);
 IF calculated IS DISTINCT FROM e.result_digest THEN RAISE EXCEPTION 'Execution denied' USING ERRCODE='42501'; END IF;
 INSERT INTO public.forest_identity_receipts(request_id,target_id,action,request_digest,result_digest,before_epoch,after_epoch,executed_at)
 VALUES(q.id,q.target_id,q.action,q.request_digest,calculated,NULL,0,t);
 INSERT INTO public.forest_identity_bindings(user_id,binding_sha256,request_id,action,bound_at)
 VALUES(q.target_id,q.binding_sha256,q.id,'ENROLL',t);
 INSERT INTO public.forest_identity_epochs(user_id,epoch,last_request_id,binding_sha256) VALUES(q.target_id,0,q.id,q.binding_sha256);
 UPDATE public.users SET active=true WHERE id=q.target_id AND organization_id=q.organization_id AND role=q.target_role AND NOT active;
 GET DIAGNOSTICS n=ROW_COUNT;
 IF n<>1 THEN RAISE EXCEPTION 'Execution conflict' USING ERRCODE='42501'; END IF;
 RETURN calculated;
END;
"""

# Fixed second transition; reuse the exact consent, lock and digest checks.
def revocation_sql():
    sql=SQL.replace(RID,REVOKE_RID)
    sql=sql.replace("q.action<>'ENROLL' OR q.expected_epoch IS NOT NULL",
                    "q.action<>'REVOKE' OR q.expected_epoch IS DISTINCT FROM 0::bigint")
    start=sql.index("    OR NOT EXISTS(SELECT 1 FROM public.users WHERE id=q.target_id")
    end=sql.index(" THEN RAISE EXCEPTION 'Execution denied'",start)
    sql=sql[:start]+"""    OR NOT EXISTS(SELECT 1 FROM public.users WHERE id=q.target_id AND organization_id=q.organization_id
         AND role=q.target_role AND active)
    OR EXISTS(SELECT 1 FROM public.forest_identity_receipts WHERE request_id=q.id)
    OR (SELECT count(*) FROM public.forest_identity_receipts WHERE target_id=q.target_id)<>1
    OR NOT EXISTS(SELECT 1 FROM public.forest_identity_epochs x
         JOIN public.forest_identity_bindings b ON b.user_id=x.user_id AND b.binding_sha256=x.binding_sha256
         JOIN public.forest_identity_receipts h ON h.request_id=x.last_request_id AND h.target_id=x.user_id
         WHERE x.user_id=q.target_id AND x.epoch=0 AND x.binding_sha256=q.binding_sha256
           AND h.after_epoch=0 AND h.action='ENROLL' AND h.request_id='synthetic-fi-auth-login-enroll'
           AND b.request_id=h.request_id)
    OR e.target_proof_sha256<>'not-required'
"""+sql[end:]
    sql=sql.replace("'expected_epoch',NULL::bigint,\n 'next_epoch',0,'active',true",
                    "'expected_epoch',0,\n 'next_epoch',1,'active',false")
    sql=sql.replace("VALUES(q.id,q.target_id,q.action,q.request_digest,calculated,NULL,0,t);",
                    "VALUES(q.id,q.target_id,q.action,q.request_digest,calculated,0,1,t);")
    start=sql.index(" INSERT INTO public.forest_identity_bindings(")
    end=sql.index(" GET DIAGNOSTICS n=ROW_COUNT;",start)
    sql=sql[:start]+""" UPDATE public.forest_identity_epochs SET epoch=1,last_request_id=q.id
 WHERE user_id=q.target_id AND epoch=0 AND last_request_id='synthetic-fi-auth-login-enroll'
   AND binding_sha256=q.binding_sha256;
 GET DIAGNOSTICS n=ROW_COUNT;
 IF n<>1 THEN RAISE EXCEPTION 'Execution conflict' USING ERRCODE='42501'; END IF;
 UPDATE public.users SET active=false WHERE id=q.target_id AND organization_id=q.organization_id AND role=q.target_role AND active;
"""+sql[end:]
    return sql


def reactivation_sql():
    sql=revocation_sql().replace(REVOKE_RID,REACTIVATE_RID)
    sql=sql.replace("q.action<>'REVOKE' OR q.expected_epoch IS DISTINCT FROM 0::bigint",
                    "q.action<>'REACTIVATE' OR q.expected_epoch IS DISTINCT FROM 1::bigint")
    sql=sql.replace("AND role=q.target_role AND active)","AND role=q.target_role AND NOT active)")
    sql=sql.replace("WHERE target_id=q.target_id)<>1","WHERE target_id=q.target_id)<>2")
    sql=sql.replace("x.epoch=0 AND x.binding_sha256=q.binding_sha256","x.epoch=1 AND x.binding_sha256=q.binding_sha256")
    sql=sql.replace("h.after_epoch=0 AND h.action='ENROLL' AND h.request_id='synthetic-fi-auth-login-enroll'",
                    "h.after_epoch=1 AND h.action='REVOKE' AND h.request_id='synthetic-fi-auth-login-revoke'")
    sql=sql.replace("AND b.request_id=h.request_id)","AND b.request_id='synthetic-fi-auth-login-enroll')")
    sql=sql.replace("OR e.target_proof_sha256<>'not-required'", """OR NOT EXISTS(SELECT 1 FROM public.forest_identity_proofs p WHERE p.request_id=q.id AND p.user_id=q.target_id
        AND p.action='REACTIVATE' AND p.binding_sha256=q.binding_sha256 AND NOT p.revoked
        AND p.verified_at>=q.created_at AND p.verified_at<=t AND t<p.valid_until
        AND p.provider_evidence_sha256=e.target_proof_sha256
        AND NOT EXISTS(SELECT 1 FROM public.forest_identity_proofs old
           WHERE old.request_id='synthetic-fi-auth-login-enroll' AND old.provider_evidence_sha256=p.provider_evidence_sha256))""")
    sql=sql.replace("'expected_epoch',0,\n 'next_epoch',1,'active',false",
                    "'expected_epoch',1,\n 'next_epoch',2,'active',true")
    sql=sql.replace("calculated,0,1,t);","calculated,1,2,t);")
    sql=sql.replace("SET epoch=1,last_request_id=q.id","SET epoch=2,last_request_id=q.id")
    sql=sql.replace("AND epoch=0 AND last_request_id='synthetic-fi-auth-login-enroll'",
                    "AND epoch=1 AND last_request_id='synthetic-fi-auth-login-revoke'")
    sql=sql.replace("UPDATE public.users SET active=false WHERE id=q.target_id AND organization_id=q.organization_id AND role=q.target_role AND active;",
                    "UPDATE public.users SET active=true WHERE id=q.target_id AND organization_id=q.organization_id AND role=q.target_role AND NOT active;")
    return sql


def install(c,password,*,revocation=False,reactivation=False):
    guard(c);identity(c)
    for name in (OWNER,ROLE):
        require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname=:r",{"r":name})==0,"Existing executor role")
        c.exec_driver_sql(f"CREATE ROLE {name} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {name}")
    c.exec_driver_sql(f"ALTER ROLE {ROLE} LOGIN PASSWORD '{password}'")
    c.exec_driver_sql(f"GRANT CONNECT ON DATABASE aranya_lab TO {ROLE}")
    c.exec_driver_sql(f"""CREATE TABLE {TABLE} (
      secret_sha256 text PRIMARY KEY,expires_at bigint NOT NULL,request_digest text NOT NULL,
      result_digest text NOT NULL,initiator_session_sha256 text NOT NULL,approver_session_sha256 text NOT NULL,
      target_proof_sha256 text NOT NULL)""")
    c.exec_driver_sql(f"REVOKE ALL ON {TABLE} FROM PUBLIC")
    c.exec_driver_sql(f"GRANT SELECT,DELETE ON {TABLE} TO {OWNER}")
    c.exec_driver_sql("GRANT SELECT ON "+",".join("public."+t for t in TABLES)+f" TO {OWNER}")
    for table,col in (("organizations","name"),("users","active"),("forest_identity_authorities","active"),
                      ("forest_identity_epochs","epoch"),("forest_identity_proofs","revoked")):
        c.exec_driver_sql(f"GRANT UPDATE({col}) ON public.{table} TO {OWNER}")
    if revocation or reactivation:
        c.exec_driver_sql(f"GRANT INSERT ON public.forest_identity_receipts TO {OWNER}")
        c.exec_driver_sql(f"GRANT UPDATE(last_request_id) ON public.forest_identity_epochs TO {OWNER}")
    else:
        c.exec_driver_sql(f"GRANT INSERT ON public.forest_identity_receipts,public.forest_identity_bindings,public.forest_identity_epochs TO {OWNER}")
    body=reactivation_sql() if reactivation else revocation_sql() if revocation else SQL
    c.exec_driver_sql(f"GRANT CREATE ON SCHEMA public TO {OWNER}")
    c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_secret text) RETURNS text
      LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $fi_exec$ {body} $fi_exec$""")
    c.exec_driver_sql(f"ALTER FUNCTION {FN}(text) OWNER TO {OWNER}")
    c.exec_driver_sql(f"REVOKE CREATE ON SCHEMA public FROM {OWNER}")
    c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {FN}(text) FROM PUBLIC")
    c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {FN}(text) TO {ROLE}")

def seal(c,r,ta,tb,trust):
    guard(c);identity(c)
    start(c)
    proof="not-required" if r.request_id==REVOKE_RID else scalar(c,"SELECT provider_evidence_sha256 FROM public.forest_identity_proofs WHERE request_id=:r FOR SHARE",{"r":r.request_id})
    sp=c.begin_nested()
    try:expected=execute_confirmed(c,r.request_id,r.digest(),ta,tb,trust)["result_digest"]
    finally:sp.rollback()
    # Reference savepoint rollback releases its own locks; the outer scope
    # and proof locks remain. Consumption independently revalidates live evidence.
    secret=token_hex(32)
    c.execute(sa.text(f"""INSERT INTO {TABLE} VALUES(:h,
      floor(extract(epoch FROM clock_timestamp()))::bigint+5,:q,:v,:a,:b,:p)"""),
      dict(h=sha256(secret.encode("ascii")).hexdigest(),q=r.digest(),v=expected,
           a=sha256(ta.encode("ascii")).hexdigest(),b=sha256(tb.encode("ascii")).hexdigest(),p=proof))
    return secret,expected

def qualify_contention(admin,reader,call,secret,expected):
    """Observe a real lock wait between two actual restricted executor logins."""
    pids=Queue()
    def competing():
        with reader.begin() as c:
            c.exec_driver_sql("SET LOCAL lock_timeout='10s'")
            c.exec_driver_sql("SET LOCAL statement_timeout='15s'")
            pids.put(scalar(c,"SELECT pg_backend_pid()"))
            try:
                with c.begin_nested():call(c,secret)
            except DBAPIError as exc:
                require(getattr(exc.orig,"sqlstate",None)=="42501",
                        "Unexpected competing execution rejection")
                return "CONSUMED"
            raise RuntimeError("Competing authorization unexpectedly succeeded")
    with ThreadPoolExecutor(max_workers=1) as pool:
        with reader.begin() as winner:
            winner.exec_driver_sql("SET LOCAL statement_timeout='15s'")
            winner_pid=scalar(winner,"SELECT pg_backend_pid()")
            require(call(winner,secret)==expected,"Restricted winner digest mismatch")
            future=pool.submit(competing)
            loser_pid=pids.get(timeout=5)
            require(winner_pid!=loser_pid,"Independent executor connections required")
            deadline=time.monotonic()+3
            blocked=False
            with admin.connect() as observer:
                identity(observer)
                while time.monotonic()<deadline:
                    blocked=scalar(observer,"SELECT :winner = ANY(pg_blocking_pids(:loser))",
                                   {"winner":winner_pid,"loser":loser_pid})
                    if blocked:break
                    time.sleep(.025)
            require(blocked,"Restricted executor lock wait not observed")
        # Only after the winner commits may the competing transaction continue.
        require(future.result(timeout=20)=="CONSUMED","Competing capability not rejected")
    return dict(restricted_transaction_races=1,observed_executor_lock_waits=1,
                concurrent_capability_denials=1)


def qualify(admin,r,ta,tb,trust):
    require(r.request_id in (RID,REVOKE_RID,REACTIVATE_RID),"Wrong fixture request")
    revocation=r.request_id==REVOKE_RID
    reactivation=r.request_id==REACTIVATE_RID
    initial=4 if reactivation else 3 if revocation else 2
    identity_count=3 if revocation or reactivation else 2
    password=token_hex(32);reader=None;installed=False;denials=0
    try:
        with admin.begin() as c:
            identity(c)
            require(scalar(c,"SELECT count(*) FROM public.forest_identity_receipts")==initial,"Wrong initial fixture history")
            if not revocation:
                c.execute(sa.text("""INSERT INTO public.forest_identity_proofs(request_id,user_id,binding_sha256,
                     provider_evidence_sha256,action,verified_at,valid_until,revoked)
                     VALUES(:r,:u,:b,:p,:action,floor(extract(epoch FROM clock_timestamp()))::bigint,
                       floor(extract(epoch FROM clock_timestamp()))::bigint+180,false)"""),
                     dict(r=r.request_id,u=r.target_id,b=r.binding_sha256,p=("e" if reactivation else "d")*64,action=r.action.value))
            install(c,password,revocation=revocation,reactivation=reactivation)
        installed=True
        reader=sa.create_engine(admin.url.set(username=ROLE,password=password),poolclass=NullPool,hide_parameters=True)
        def login(c):
            require(tuple(c.execute(sa.text("SELECT current_database(),current_user,session_user")).one())==
                    ("aranya_lab",ROLE,ROLE),"Actual executor login required")
        def call(c,secret):
            login(c);return scalar(c,f"SELECT {FN}(:secret)",{"secret":secret})
        def deny(secret):
            nonlocal denials
            with reader.begin() as c:
                try:
                    with c.begin_nested():call(c,secret)
                except DBAPIError as exc:require(getattr(exc.orig,"sqlstate",None)=="42501","Unexpected execution rejection")
                else:raise RuntimeError("Unauthorized execution")
            denials+=1
        def state(receipts,epochs,bindings,active,envelopes):
            with admin.connect() as c:
                identity(c)
                row=c.execute(sa.text(f"""SELECT (SELECT count(*) FROM forest_identity_receipts),
                   (SELECT count(*) FROM forest_identity_epochs),(SELECT count(*) FROM forest_identity_bindings),
                   (SELECT active FROM users WHERE id='synthetic-fi-target'),(SELECT count(*) FROM {TABLE})""")).one()
                require(tuple(row)==(receipts,epochs,bindings,active,envelopes),"Unexpected execution state")
        with reader.begin() as c:
            login(c)
            for table in (*TABLES,TABLE.split(".")[1]):
                for stmt in (f"SELECT * FROM public.{table}",f"DELETE FROM public.{table} WHERE false"):
                    expect_sqlstate(c,stmt,"42501");denials+=1
            for stmt in (f"SET ROLE {OWNER}","UPDATE public.users SET active=true WHERE false",
                         "INSERT INTO public.forest_identity_receipts DEFAULT VALUES",
                         "INSERT INTO public.forest_identity_bindings DEFAULT VALUES",
                         "INSERT INTO public.forest_identity_epochs DEFAULT VALUES",
                         f"INSERT INTO {TABLE} DEFAULT VALUES"):
                expect_sqlstate(c,stmt,"42501");denials+=1
        deny("0"*64)
        with admin.begin() as c:
            secret,expected=seal(c,r,ta,tb,trust)
            if revocation:
                c.execute(sa.text("UPDATE forest_identity_authorities SET active=false WHERE id=:r"),{"r":REVOKE_RID+"-b"})
            else:
                c.execute(sa.text("UPDATE forest_identity_proofs SET revoked=true WHERE request_id=:r"),{"r":r.request_id})
        deny(secret);state(initial,identity_count,identity_count,revocation,1)
        with admin.begin() as c:
            c.execute(sa.text(f"DELETE FROM {TABLE}"))
            if revocation:
                c.execute(sa.text("UPDATE forest_identity_authorities SET active=true WHERE id=:r"),{"r":REVOKE_RID+"-b"})
            else:
                c.execute(sa.text("UPDATE forest_identity_proofs SET revoked=false WHERE request_id=:r"),{"r":r.request_id})
            secret,expected=seal(c,r,ta,tb,trust)
        with reader.connect() as c:
            tx=c.begin()
            try:require(call(c,secret)==expected,"Reference digest mismatch")
            finally:tx.rollback()
        state(initial,identity_count,identity_count,revocation,1)
        race=qualify_contention(admin,reader,call,secret,expected)
        deny(secret);state(initial+1,3,3,not revocation,0)
        with admin.connect() as c:
            identity(c)
            require(scalar(c,"SELECT result_digest FROM forest_identity_receipts WHERE request_id=:r",{"r":r.request_id})==expected,"Committed digest mismatch")
            require(scalar(c,"SELECT epoch FROM forest_identity_epochs WHERE user_id=:u",{"u":r.target_id})==(2 if reactivation else 1 if revocation else 0),"Wrong committed epoch")
        return dict(actual_restricted_executor_login=True,restricted_execution_denials=denials,
                    restricted_enrollment=not revocation and not reactivation,restricted_revocation=revocation,
                    restricted_reactivation=reactivation,
                    execution_rollback_verified=True,execution_digest_parity=True,
                    production_authorized=False,**race)
    finally:
        if reader is not None:reader.dispose()
        if installed:
            with admin.begin() as c:
                identity(c)
                c.exec_driver_sql(f"DROP FUNCTION {FN}(text)")
                c.exec_driver_sql(f"DROP TABLE {TABLE}")
                for name in (OWNER,ROLE):
                    c.exec_driver_sql(f"DROP OWNED BY {name}")
                    c.exec_driver_sql(f"DROP ROLE {name}")
                require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:a,:b)",{"a":OWNER,"b":ROLE})==0,"Executor roles retained")
