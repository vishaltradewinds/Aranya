"""Native restricted grant lifecycle proof in the existing canonical test DB.

Task-scoped cross-organization synthetic authority; no production migration or
API. Review lock probe reproduces the writer's user -> task -> grant lock order,
not the complete documentary review/evidence transaction.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from secrets import token_hex
from dataclasses import asdict
import json,time
from sqlalchemy import text,create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool
from .commercial_identity_canonical_probe import DATABASE,SCHEMA,ORG,A,T
from .commercial_review_grant_lifecycle import Grant,GrantRequest,Action
from .db_security_probe import require,scalar,expect_sqlstate
from .schema_readiness import check_runtime_role

OWNER="aranya_grant_probe_owner"
EXEC="aranya_grant_probe_exec"
REVIEW="aranya_grant_probe_review"
BORG="grant-probe-review-org"
B="grant-probe-review-admin"
R="grant-probe-reviewer"
TASK="grant-probe-task"
J="grant-probe-journey"
AUTH=SCHEMA+".review_grant_authority"
REQUEST=SCHEMA+".review_grant_request"
VERSION=SCHEMA+".review_grant_version"
RECEIPT=SCHEMA+".review_grant_receipt"
HASH=SCHEMA+".review_grant_hash"
FN=SCHEMA+".execute_review_grant"
LOCK=SCHEMA+".lock_review_grant"
REF="synthetic-grant-authority"

def install(c,pw,rpw):
    require(tuple(c.execute(text("SELECT current_database(),current_user,session_user")).one())==(DATABASE,"aranya_lab","aranya_lab"),"Wrong fixture")
    require(scalar(c,"SELECT count(*) FROM pg_roles WHERE rolname IN (:o,:e,:r)",{"o":OWNER,"e":EXEC,"r":REVIEW})==0,"Existing probe roles")
    for role,password in ((OWNER,None),(EXEC,pw),(REVIEW,rpw)):
        login="NOLOGIN" if password is None else f"LOGIN PASSWORD '{password}'"
        c.exec_driver_sql(f"CREATE ROLE {role} {login} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS")
        c.exec_driver_sql(f"GRANT USAGE ON SCHEMA {SCHEMA} TO {role}")
        if password:c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {DATABASE} TO {role}")
    c.exec_driver_sql(f"GRANT USAGE ON SCHEMA public TO {OWNER}")
    c.execute(text("INSERT INTO public.organizations(id,name,org_type,created_at) VALUES (:id,'Synthetic reviewer org','COMMERCIAL',now())"),{"id":BORG})
    for uid,role in ((B,"ADMIN"),(R,"COMPLIANCE")):
        c.execute(text("INSERT INTO public.users(id,organization_id,name,role,active,created_at) VALUES (:id,:org,'Synthetic grant probe',:role,true,now())"),{"id":uid,"org":BORG,"role":role})
    c.execute(text("INSERT INTO public.journeys(id,stakeholder_id,intent_type,journey_key,state,intent_payload,next_action,created_at,updated_at) VALUES (:j,:u,'have','grant-fixture','INTENT_CONFIRMED','{}','synthetic',now(),now())"),{"j":J,"u":T})
    c.execute(text("INSERT INTO public.commercial_journey_scope VALUES (:j,:o,:u,now())"),{"j":J,"o":ORG,"u":T})
    c.execute(text("INSERT INTO public.work_tasks(id,journey_id,task_type,title,state,evidence_required,created_at,updated_at) VALUES (:t,:j,'SERVICE','Synthetic grant fixture','EVIDENCE_PENDING','[]',now(),now())"),{"t":TASK,"j":J})
    c.exec_driver_sql(f"""CREATE TABLE {AUTH}(actor text,org text,task text,action text,ref text,active boolean NOT NULL,
       valid_from timestamptz NOT NULL,valid_until timestamptz NOT NULL,PRIMARY KEY(actor,task,action,ref))""")
    c.exec_driver_sql(f"""CREATE TABLE {REQUEST}(id text PRIMARY KEY,payload jsonb NOT NULL,digest text NOT NULL,approver text NOT NULL,approval_digest text NOT NULL,created_at timestamptz NOT NULL,approved_at timestamptz NOT NULL)""")
    c.exec_driver_sql(f"""CREATE TABLE {VERSION}(task text,reviewer text,version bigint NOT NULL CHECK(version BETWEEN 1 AND 2147483647),PRIMARY KEY(task,reviewer))""")
    c.exec_driver_sql(f"""CREATE TABLE {RECEIPT}(id text PRIMARY KEY REFERENCES {REQUEST}(id),request_digest text NOT NULL,before_digest text NOT NULL,after_digest text NOT NULL,
       version bigint NOT NULL,initiator text NOT NULL,approver text NOT NULL,executed_at timestamptz NOT NULL)""")
    # Canonical JSON hash for bounded ASCII fixture data; JSONB object keys are
    # explicitly sorted, with no whitespace. No general Unicode JCS claim.
    c.exec_driver_sql(f"""CREATE FUNCTION {HASH}(p jsonb) RETURNS text LANGUAGE sql IMMUTABLE SET search_path=pg_catalog AS $hash$
        SELECT encode(sha256(convert_to('{{'||string_agg(to_json(key)::text||':'||value::text,',' ORDER BY key COLLATE "C")||'}}','UTF8')),'hex') FROM jsonb_each(p)
    $hash$""")
    guard=SCHEMA+".protect_grant_decision"
    c.exec_driver_sql(f"""CREATE FUNCTION {guard}() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $guard$
        BEGIN RAISE EXCEPTION 'Immutable grant decision' USING ERRCODE='23514'; END $guard$""")
    for table in (REQUEST,RECEIPT):
        c.exec_driver_sql(f"CREATE TRIGGER protect_row BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION {guard}()")
        c.exec_driver_sql(f"CREATE TRIGGER protect_truncate BEFORE TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION {guard}()")
    for table in (AUTH,REQUEST,VERSION,RECEIPT):
        c.exec_driver_sql(f"REVOKE ALL ON {table} FROM PUBLIC")
        c.exec_driver_sql(f"ALTER TABLE {table} OWNER TO {OWNER}")
    for fn,sig in ((HASH,"jsonb"),(guard,"")):
        c.exec_driver_sql(f"ALTER FUNCTION {fn}({sig}) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({sig}) FROM PUBLIC")
    for actor,org in ((A,ORG),(B,BORG)):
        for action in ("ISSUE","REVOKE"):
            c.execute(text(f"INSERT INTO {AUTH} VALUES (:a,:o,:t,:action,:ref,true,now()-interval '1 hour',now()+interval '1 hour')"),{"a":actor,"o":org,"t":TASK,"action":action,"ref":REF})
    c.exec_driver_sql(f"GRANT SELECT ON public.users,public.organizations,public.work_tasks,public.journeys,public.commercial_journey_scope,public.commercial_task_review_grants TO {OWNER}")
    for table,col in (("users","active"),("organizations","org_type"),("work_tasks","state"),("journeys","state"),("commercial_journey_scope","owner_id")):
        c.exec_driver_sql(f"GRANT UPDATE({col}) ON public.{table} TO {OWNER}")
    c.exec_driver_sql(f"GRANT INSERT,UPDATE(active,authority_ref) ON public.commercial_task_review_grants TO {OWNER}")
    c.exec_driver_sql(f"""CREATE FUNCTION {FN}(p_id text) RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $grant$
      DECLARE q record; p jsonb; g record; v bigint; before jsonb; after jsonb; present boolean; current_active boolean; old_ref text; new_ref text; desired boolean;
      BEGIN
        IF session_user<>'{EXEC}' THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        SELECT * INTO q FROM {REQUEST} WHERE id=p_id;
        IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        p:=q.payload;
        IF p->>'schema'<>'aranya.review-grant.lifecycle.v1' OR p->>'request_id'<>p_id
          OR p->>'task_id'<>'{TASK}' OR p->>'task_org'<>'{ORG}' OR p->>'reviewer_id'<>'{R}' OR p->>'reviewer_org'<>'{BORG}'
          OR p->>'initiator_id'<>'{A}' OR q.approver<>'{B}' OR p->>'authority_ref'<>'{REF}'
          OR p->>'action' NOT IN ('ISSUE','REVOKE') OR q.digest<>{HASH}(p) OR q.approval_digest<>q.digest
          OR (p->>'expires_at')::bigint<=extract(epoch FROM clock_timestamp())
          THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        -- Same order as the review writer: identities, task, grant. Advisory
        -- lock also serializes absent-grant issuance for this exact pair.
        PERFORM id FROM public.users WHERE id IN ('{A}','{B}','{R}','{T}') ORDER BY id FOR SHARE;
        PERFORM id FROM public.organizations WHERE id IN ('{ORG}','{BORG}') ORDER BY id FOR SHARE;
        PERFORM t.id FROM public.work_tasks t JOIN public.journeys j ON j.id=t.journey_id
          JOIN public.commercial_journey_scope s ON s.journey_id=j.id
          WHERE t.id='{TASK}' AND s.owner_id='{T}' AND s.organization_id='{ORG}' AND j.stakeholder_id=s.owner_id FOR UPDATE OF t;
        IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        PERFORM j.id FROM public.journeys j JOIN public.commercial_journey_scope s ON s.journey_id=j.id
          WHERE j.id='{J}' AND j.stakeholder_id=s.owner_id AND s.owner_id='{T}' AND s.organization_id='{ORG}' FOR SHARE OF j,s;
        IF NOT FOUND THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        PERFORM pg_advisory_xact_lock(hashtextextended('{TASK}:{R}',5));
        IF EXISTS(SELECT 1 FROM {RECEIPT} WHERE id=p_id) THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        PERFORM actor FROM {AUTH} WHERE task='{TASK}' AND action=p->>'action' AND ref='{REF}' ORDER BY actor FOR SHARE;
        IF (SELECT count(DISTINCT a.actor) FROM {AUTH} a JOIN public.users u ON u.id=a.actor AND u.organization_id=a.org
          JOIN public.organizations o ON o.id=a.org WHERE a.task='{TASK}' AND a.action=p->>'action' AND a.ref='{REF}' AND a.active
          AND a.valid_from<=clock_timestamp() AND a.valid_until>clock_timestamp() AND u.active AND u.role='ADMIN' AND o.org_type='COMMERCIAL'
          AND ((a.actor='{A}' AND a.org='{ORG}') OR (a.actor='{B}' AND a.org='{BORG}')) )<>2
          THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        desired:=p->>'action'='ISSUE';
        IF desired AND NOT EXISTS(SELECT 1 FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
          WHERE u.id='{R}' AND u.active AND u.role='COMPLIANCE' AND o.id='{BORG}' AND o.org_type='COMMERCIAL')
          THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        SELECT * INTO g FROM public.commercial_task_review_grants WHERE task_id='{TASK}' AND reviewer_id='{R}' FOR UPDATE;
        present:=FOUND;
        SELECT version INTO v FROM {VERSION} WHERE task='{TASK}' AND reviewer='{R}' FOR UPDATE;
        IF present<>FOUND OR (present AND g.reviewer_org_id<>'{BORG}') THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        v:=coalesce(v,0);current_active:=CASE WHEN present THEN g.active ELSE false END;
        old_ref:=CASE WHEN present THEN g.authority_ref ELSE '' END;
        before:=jsonb_build_object('schema','aranya.review-grant.snapshot.v1','task_id','{TASK}','reviewer_id','{R}','reviewer_org','{BORG}',
          'active',current_active,'authority_ref',old_ref,'version',v,'exists',present);
        IF v<>(p->>'expected_version')::bigint OR v>=2147483647 OR {HASH}(before)<>p->>'expected_grant_digest'
          OR desired=current_active OR (NOT desired AND NOT present) OR (p->>'expires_at')::bigint<=extract(epoch FROM clock_timestamp())
          THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        new_ref:=CASE WHEN desired THEN '{REF}' ELSE old_ref END;
        IF present THEN
          UPDATE public.commercial_task_review_grants SET active=desired,authority_ref=new_ref WHERE task_id='{TASK}' AND reviewer_id='{R}';
          UPDATE {VERSION} SET version=v+1 WHERE task='{TASK}' AND reviewer='{R}' AND version=v;
        ELSE
          INSERT INTO public.commercial_task_review_grants VALUES('{TASK}','{R}','{BORG}',true,new_ref);
          INSERT INTO {VERSION} VALUES('{TASK}','{R}',1);
        END IF;
        after:=jsonb_build_object('schema','aranya.review-grant.snapshot.v1','task_id','{TASK}','reviewer_id','{R}','reviewer_org','{BORG}',
          'active',desired,'authority_ref',new_ref,'version',v+1,'exists',true);
        INSERT INTO {RECEIPT} VALUES(p_id,q.digest,{HASH}(before),{HASH}(after),v+1,'{A}','{B}',clock_timestamp());
        RETURN v+1;
      END $grant$""")
    c.exec_driver_sql(f"""CREATE FUNCTION {LOCK}() RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $review$
      BEGIN
        IF session_user<>'{REVIEW}' THEN RAISE EXCEPTION 'Denied' USING ERRCODE='42501'; END IF;
        PERFORM u.id FROM public.users u JOIN public.organizations o ON o.id=u.organization_id
          WHERE u.id='{R}' AND u.active AND u.role='COMPLIANCE' AND o.id='{BORG}' FOR SHARE OF u,o;
        IF NOT FOUND THEN RETURN false; END IF;
        PERFORM id FROM public.work_tasks WHERE id='{TASK}' FOR UPDATE;
        PERFORM task_id FROM public.commercial_task_review_grants WHERE task_id='{TASK}' AND reviewer_id='{R}' AND reviewer_org_id='{BORG}' AND active FOR SHARE;
        RETURN FOUND;
      END $review$""")
    for fn,sig,role in ((FN,"text",EXEC),(LOCK,"",REVIEW)):
        c.exec_driver_sql(f"ALTER FUNCTION {fn}({sig}) OWNER TO {OWNER}")
        c.exec_driver_sql(f"REVOKE ALL ON FUNCTION {fn}({sig}) FROM PUBLIC")
        c.exec_driver_sql(f"GRANT EXECUTE ON FUNCTION {fn}({sig}) TO {role}")

def qualify(admin):
    pw,rpw=token_hex(32),token_hex(32)
    with admin.begin() as c:install(c,pw,rpw)
    executor=create_engine(admin.url.set(username=EXEC,password=pw),poolclass=NullPool,hide_parameters=True)
    reviewer=create_engine(admin.url.set(username=REVIEW,password=rpw),poolclass=NullPool,hide_parameters=True)
    checks=0
    def seed(rid,action,version,active,*,approver=B,forged=False,expired=False):
        snapshot=Grant(TASK,R,BORG,active,REF if version else "",version,version>0)
        req=GrantRequest(rid,TASK,ORG,R,BORG,A,action,version,snapshot.digest(),REF,int(time.time())+(-1 if expired else 300))
        payload={"schema":"aranya.review-grant.lifecycle.v1",**asdict(req)}
        with admin.begin() as c:
            c.execute(text(f"INSERT INTO {REQUEST} VALUES (:id,CAST(:payload AS jsonb),:d,:a,:ad,clock_timestamp(),clock_timestamp())"),{"id":rid,"payload":json.dumps(payload),"d":req.digest(),"a":approver,"ad":"a"*64 if forged else req.digest()})
        return req
    def execute(rid,expected):
        with executor.begin() as c:
            require(scalar(c,f"SELECT {FN}(:id)",{"id":rid})==expected,"Version mismatch")
    def deny(rid):
        with executor.begin() as c:expect_sqlstate(c,f"SELECT {FN}('{rid}')","42501")
    try:
        with executor.begin() as c:
            check_runtime_role(c)
            for sql in ("SELECT * FROM public.commercial_task_review_grants","UPDATE public.commercial_task_review_grants SET active=false WHERE false",
                        f"SELECT * FROM {REQUEST}",f"UPDATE {VERSION} SET version=1 WHERE false",f"INSERT INTO {RECEIPT} SELECT * FROM {RECEIPT} WHERE false",
                        "DELETE FROM public.commercial_outcome_reviews WHERE false",f"SELECT {LOCK}()",f"SET ROLE {OWNER}"):
                expect_sqlstate(c,sql,"42501");checks+=1
        with reviewer.begin() as c:
            check_runtime_role(c);expect_sqlstate(c,f"SELECT {FN}('issue')","42501");checks+=1
            require(scalar(c,f"SELECT {LOCK}()") is False,"Absent grant visible");checks+=1
        seed("forged",Action.ISSUE,0,False,forged=True);deny("forged");checks+=1
        seed("self",Action.ISSUE,0,False,approver=A);deny("self");checks+=1
        seed("expired",Action.ISSUE,0,False,expired=True);deny("expired");checks+=1
        issue=seed("issue",Action.ISSUE,0,False)
        seed("stale",Action.ISSUE,0,False)
        with admin.begin() as c:c.execute(text(f"UPDATE {AUTH} SET active=false WHERE actor=:a"),{"a":B})
        deny("issue");checks+=1
        with admin.begin() as c:c.execute(text(f"UPDATE {AUTH} SET active=true WHERE actor=:a"),{"a":B})
        with executor.connect() as c:
            tx=c.begin();require(scalar(c,f"SELECT {FN}('issue')")==1,"Rollback issue failed");tx.rollback()
        with admin.connect() as c:
            require(scalar(c,f"SELECT count(*) FROM {RECEIPT}")==0 and scalar(c,"SELECT count(*) FROM public.commercial_task_review_grants WHERE task_id=:t",{"t":TASK})==0,"Rollback leaked state");checks+=1
        barrier=Barrier(2,timeout=10)
        def race():
            barrier.wait()
            try:execute("issue",1);return "committed"
            except DBAPIError as exc:
                require(getattr(exc.orig,"sqlstate",None)=="42501","Unexpected race error");return "denied"
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:race(),range(2)))
        require(sorted(results)==["committed","denied"],"Issue race failed");checks+=2
        deny("stale");checks+=1
        with admin.connect() as c:
            expected=Grant(TASK,R,BORG,True,REF,1,True)
            require(tuple(c.execute(text(f"SELECT request_digest,before_digest,after_digest FROM {RECEIPT} WHERE id='issue'")).one())==(issue.digest(),issue.expected_grant_digest,expected.digest()),"Canonical digest mismatch");checks+=1
        seed("revoke",Action.REVOKE,1,True)
        # Actual PostgreSQL contention with same task/grant lock order.
        with reviewer.begin() as c:
            require(scalar(c,f"SELECT {LOCK}()") is True,"Active reviewer denied");checks+=1
            with executor.begin() as writer:
                writer.exec_driver_sql("SET LOCAL lock_timeout='250ms'")
                expect_sqlstate(writer,f"SELECT {FN}('revoke')","55P03");checks+=1
        execute("revoke",2);checks+=1
        with reviewer.begin() as c:require(scalar(c,f"SELECT {LOCK}()") is False,"Revoked reviewer accepted");checks+=1
        deny("stale");checks+=1
        seed("reissue",Action.ISSUE,2,False);execute("reissue",3);checks+=1
        with admin.begin() as c:
            require(scalar(c,f"SELECT count(*) FROM {RECEIPT}")==3,"Receipt count mismatch");checks+=1
            for table in (REQUEST,RECEIPT):
                for sql in (f"UPDATE {table} SET id=id",f"DELETE FROM {table}"):
                    expect_sqlstate(c,sql,"23514");checks+=1
            expect_sqlstate(c,f"TRUNCATE {REQUEST}","0A000");checks+=1
            expect_sqlstate(c,f"TRUNCATE {REQUEST},{RECEIPT}","23514");checks+=1
            expect_sqlstate(c,f"TRUNCATE {RECEIPT}","23514");checks+=1
        from .commercial_review_grant_interlock_lab import qualify as qualify_interlock
        interlock=qualify_interlock(admin,executor,reviewer,seed)
        print(json.dumps({"documentary_grant_interlock_checks":interlock,"production_authorized":False}),flush=True)
        from .commercial_review_grant_persistence_native_lab import qualify as qualify_persistence
        persistence=qualify_persistence(admin,executor,reviewer)
        print(json.dumps({"native_review_grant_persistence_checks":persistence,"production_authorized":False}),flush=True)
        from .commercial_review_grant_recovery_lab import prepare as prepare_recovery
        print(json.dumps({"review_grant_recovery_source":prepare_recovery(admin),"production_authorized":False}),flush=True)
        from .commercial_review_grant_canonical_execution_lab import qualify as qualify_canonical_execution
        print(json.dumps({"canonical_review_grant_execution_checks":qualify_canonical_execution(admin,executor,reviewer),"production_authorized":False}),flush=True)
        return checks
    finally:
        executor.dispose();reviewer.dispose()
        with admin.begin() as c:
            for role in (EXEC,REVIEW,OWNER):
                c.exec_driver_sql(f"DROP OWNED BY {role} CASCADE")
                c.exec_driver_sql(f"DROP ROLE {role}")
